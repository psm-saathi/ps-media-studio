"""Visual timing editor using the existing offline assembly exporter."""
import array, math, subprocess, sys, hashlib, json
from PySide6.QtCore import Qt, Signal, QThread, QUrl
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QDesktopServices, QShortcut, QKeySequence
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtWidgets import (QWidget,QScrollArea,QHBoxLayout,QVBoxLayout,QLabel,QPushButton,QDoubleSpinBox,QComboBox,QMessageBox,QAbstractItemView)
from assembly_studio import AssemblyStudio
from assembly_engine import FLAGS, TRANSITIONS
from timeline_model import identity, apply, load_edit, save_edit, instance_rows, operation, rebuild

class WaveWorker(QThread):
    ready=Signal(object,str)
    def __init__(self,audio,parent): super().__init__(parent); self.audio=audio
    def run(self):
        try:
            r=subprocess.run(['ffmpeg','-v','error','-nostdin','-i',str(self.audio),'-map','0:a:0','-ac','1','-ar','4000','-f','s16le','-'],capture_output=True,timeout=60,creationflags=FLAGS)
            if r.returncode: raise ValueError(r.stderr.decode('utf-8','replace'))
            a=array.array('h'); a.frombytes(r.stdout)
            if sys.byteorder!='little': a.byteswap()
            step=max(1,math.ceil(len(a)/2400)); self.ready.emit([max(abs(x) for x in a[i:i+step])/32768 for i in range(0,len(a),step)],'')
        except Exception as e: self.ready.emit([],str(e))

class Track(QWidget):
    picked=Signal(float)
    moved=Signal(int,int)
    trimmed=Signal(int,float)
    def __init__(self):
        super().__init__(); self.drag=None; self.enabled_edit=True; self.rows=[]; self.wave=[]; self.position=0.; self.zoom=1; self.setMinimumHeight(155); self.setMinimumWidth(700)
    def update_size(self):
        self.setMinimumWidth(max(700,int(900*self.zoom))); self.update()
    def paintEvent(self,event):
        p=QPainter(self); p.fillRect(self.rect(),QColor('#142235'))
        if not self.rows: return
        duration=self.rows[-1]['end']; w=self.width()-2
        def x(t): return int(t/duration*w)
        p.setPen(QColor('#cbd5e1')); tick=max(1,math.ceil(duration/(w/85)))
        for t in range(0,math.ceil(duration),tick):
            p.drawText(x(t)+3,17,f'{t//60}:{t%60:02}'); p.drawLine(x(t),22,x(t),145)
        for r in self.rows:
            left=x(r['start']); width=max(1,x(r['end'])-left-1)
            p.fillRect(left,30,width,47,QColor({'Motion':'#376f60','Image':'#92732b','Placeholder':'#783e46'}[r['kind']]))
            if width>24: p.setPen(QColor('white')); p.drawText(left+3,49,str(r['scene']));
            if width>80: p.drawText(left+3,67,str(r['section'])[:12])
        p.setPen(QColor('#83b9e5'))
        for i,v in enumerate(self.wave):
            xx=int(i*w/max(1,len(self.wave)-1)); h=int(v*28); p.drawLine(xx,112-h,xx,112+h)
        if not self.wave: p.drawText(8,115,'Audio waveform loading / unavailable')
        p.setPen(QPen(QColor('#ffb85c'),2)); p.drawLine(x(self.position),22,x(self.position),150)
    def time_at(self,event):
        return max(0,min(1,event.position().x()/max(1,self.width()-2)))*self.rows[-1]['end']
    def mousePressEvent(self,event):
        if not self.rows or event.button()!=Qt.LeftButton: return
        t=self.time_at(event); y=event.position().y(); self.drag=None
        if self.enabled_edit and 30<=y<=77:
            scale=(self.width()-2)/self.rows[-1]['end']
            for i,r in enumerate(self.rows[:-1]):
                if abs(t-r['end'])*scale<=5:
                    self.drag=('trim',i,event.position().x()); return
            for i,r in enumerate(self.rows):
                if r['start']<=t<r['end']:
                    self.drag=('move',i,event.position().x()); break
        self.picked.emit(t)
    def mouseMoveEvent(self,event):
        if self.rows and event.buttons() & Qt.LeftButton:
            if self.drag is None: self.picked.emit(self.time_at(event))
            else: self.position=self.time_at(event); self.update()
    def mouseReleaseEvent(self,event):
        drag=self.drag; self.drag=None
        if not drag or not self.rows or not self.enabled_edit: return
        mode,i,x=drag; t=self.time_at(event)
        if abs(event.position().x()-x)<5: self.picked.emit(t); return
        if mode=='trim': self.trimmed.emit(i,t)
        else:
            j=next((j for j,r in enumerate(self.rows) if r['start']<=t<r['end']),len(self.rows)-1)
            self.moved.emit(i,j)

class TimelineStudio(AssemblyStudio):
    def __init__(self,context,parent=None):
        self.player=None; self.syncing=False; self.export_starting=False; self.initializing=True; self.wave_worker=None; self.dirty=False; self.undo_stack=[]; self.redo_stack=[]; self.base=[]; self.token=None; self.loading_error=False
        super().__init__(context,parent)
        self.setWindowTitle('PS Media Studio | Timeline v0.6.8 Phase 5.6'); self.resize(1200,850)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.track=Track(); scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(self.track); scroll.setFixedHeight(180)
        self.layout().insertWidget(2,scroll)
        controls=QHBoxLayout(); self.layout().insertLayout(3,controls)
        self.position=QLabel('Playhead 0.000 s'); controls.addWidget(self.position)
        self.zoom=QComboBox(); self.zoom.addItems(['1x','2x','4x','8x']); controls.addWidget(self.zoom); self.zoom.currentTextChanged.connect(self.change_zoom)
        self.boundary=QDoubleSpinBox(); self.boundary.setDecimals(3); self.boundary.setRange(0,86400); self.boundary.setSuffix(' s'); controls.addWidget(QLabel('Selected scene end')); controls.addWidget(self.boundary)
        self.edit_buttons=[]
        for label,fn in [('Apply boundary',self.edit),('Undo',self.undo),('Redo',self.redo),('Save timing',self.save_timing),('Reset timing',self.reset),('Preview source',self.preview)]:
            b=QPushButton(label); b.clicked.connect(fn); controls.addWidget(b); self.edit_buttons.append(b)
        editrow=QHBoxLayout(); self.layout().insertLayout(4,editrow)
        for label,action in [('Move left','left'),('Move right','right'),('Split at playhead','split'),('Duplicate (half)','duplicate'),('Insert slate','insert'),('Delete','delete'),('Merge pieces','merge')]:
            b=QPushButton(label); b.clicked.connect(lambda checked=False,a=action:self.structural(a)); editrow.addWidget(b); self.edit_buttons.append(b)
        self.thumb=QLabel("Select a scene for image preview"); self.thumb.setAlignment(Qt.AlignCenter); self.thumb.setMinimumHeight(100); self.layout().insertWidget(5,self.thumb)
        self.table.currentCellChanged.connect(self.selected); self.track.picked.connect(self.seek)
        self.player=QMediaPlayer(self); self.audio_output=QAudioOutput(self); self.player.setAudioOutput(self.audio_output); self.audio_output.setVolume(.75)
        transport=QHBoxLayout(); self.layout().insertLayout(5,transport)
        self.transport=[]
        for label,fn in [('Play audio',self.play_audio),('Pause',self.player.pause),('Stop',self.stop_audio)]:
            b=QPushButton(label); b.clicked.connect(fn); transport.addWidget(b); self.transport.append(b)
        self.clock=QLabel('00:00.000'); transport.addWidget(self.clock)
        self.snap=QComboBox(); self.snap.addItems(['Snap off','0.1 s grid','0.5 s grid','1 s grid']); transport.addWidget(self.snap)
        self.player.positionChanged.connect(self.audio_position); self.player.errorOccurred.connect(self.audio_error)
        self.track.moved.connect(self.drag_move); self.track.trimmed.connect(self.drag_trim)
        self.shortcuts=[]
        for key,fn in [('Space',self.toggle_audio),('Ctrl+Z',self.undo),('Ctrl+Y',self.redo),('Ctrl+S',self.save_timing)]:
            sc=QShortcut(QKeySequence(key),self); sc.activated.connect(fn); self.shortcuts.append(sc)
        self.transition_type=QComboBox()
        for key,label in TRANSITIONS.items(): self.transition_type.addItem(label,key)
        self.transition_duration=QDoubleSpinBox(); self.transition_duration.setRange(.1,3); self.transition_duration.setSingleStep(.1); self.transition_duration.setValue(.5); self.transition_duration.setSuffix(' s')
        tr=QHBoxLayout(); self.layout().insertLayout(6,tr); tr.addWidget(QLabel('Incoming transition')); tr.addWidget(self.transition_type); tr.addWidget(self.transition_duration)
        for label,all_clips in [('Apply transition',False),('Apply to all',True)]:
            b=QPushButton(label); b.clicked.connect(lambda checked=False,a=all_clips:self.set_transition(a)); tr.addWidget(b); self.edit_buttons.append(b)
        self.initializing=False; self.refresh()
    def refresh(self):
        if self.initializing or self.export_starting: return
        if self.worker is not None or self.wave_worker is not None: return
        if self.dirty and QMessageBox.question(self,'Unsaved timing','Discard unsaved timing edits?')!=QMessageBox.Yes: return
        self.player.stop(); self.player.setSource(QUrl()); super().refresh(); self.base=[dict(r) for r in self.rows]; self.dirty=False; self.undo_stack=[]; self.redo_stack=[]; self.loading_error=False
        self.track.wave=[]; self.token=None; self.thumbs={}
        if self.rows:
            try:
                self.token=identity(self.root,self.audio); self.rows=load_edit(self.root,self.token,self.base)
                self.load_thumbs()
            except Exception as e:
                self.loading_error=True; self.status.setText(str(e))
            if self.wave_worker is None:
                self.wave_worker=WaveWorker(self.audio,self); self.wave_worker.ready.connect(self.wave_ready); self.wave_worker.finished.connect(self.wave_finished); self.wave_worker.start(); self.reload.setEnabled(False)
        self.draw()
        if self.rows:
            self.player.setSource(QUrl.fromLocalFile(str(self.audio))); self.table.selectRow(0)
    def set_transition(self,all_clips):
        if self.worker or self.wave_worker or self.loading_error or not self.rows: return
        i=self.table.currentRow()
        if not all_clips and i<=0: QMessageBox.information(self,'Transition','Select clip 2 or later. Transitions enter from the previous clip.'); return
        self.undo_stack.append(self.rows); self.redo_stack.clear()
        self.rows=[dict(r,transition=self.transition_type.currentData(),transition_duration=self.transition_duration.value()) if j>0 and (all_clips or j==i) else dict(r) for j,r in enumerate(self.rows)]
        self.changed(); self.table.selectRow(max(0,i))
    def wave_ready(self,wave,error):
        self.track.wave=wave; self.track.update()
        if error: self.position.setText('Waveform unavailable')
    def wave_finished(self):
        w=self.wave_worker; self.wave_worker=None; w.deleteLater(); self.reload.setEnabled(self.worker is None); self.draw()
    def draw(self):
        self.track.rows=self.rows; self.track.enabled_edit=not (self.worker or self.wave_worker or self.loading_error); self.track.update(); self.table.setRowCount(len(self.rows)); self.table.setColumnCount(6); self.table.setHorizontalHeaderLabels(["Scene","Start (s)","End (s)","Section","Source","Transition"])
        self.summary.setText(f"{len(self.rows)} timeline clips | {self.rows[-1]['end'] if self.rows else 0:.3f}s | {sum(r['kind']=='Motion' for r in self.rows)} motion | {sum(r['kind']=='Image' for r in self.rows)} still | {sum(r['kind']=='Placeholder' for r in self.rows)} missing")
        from PySide6.QtWidgets import QTableWidgetItem
        for i,r in enumerate(self.rows):
            for j,v in enumerate([r['scene'],f"{r['start']:.3f}",f"{r['end']:.3f}",r['section'],r['kind'],(TRANSITIONS.get(r.get('transition','cut'),'Unknown')+f" {r.get('transition_duration',.5):.1f}s") if i and r.get('transition','cut')!='cut' else 'Cut']): self.table.setItem(i,j,QTableWidgetItem(str(v)))
        self.draft.setEnabled(bool(self.rows) and not self.loading_error and not self.dirty and self.worker is None and self.wave_worker is None)
        self.final.setEnabled(self.draft.isEnabled() and all(r['kind']=='Motion' for r in self.rows))
        self.selected(self.table.currentRow())
    def load_thumbs(self):
        from assembly_engine import read
        manifest=self.root/"images/image_manifest.json"
        if not manifest.exists(): return
        records=read(manifest)["scenes"]
        for scene in read(self.root/"storyboard/storyboard.json")["scenes"]:
            key=hashlib.sha256(json.dumps(scene,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            final=records.get(key,{}).get("final")
            if final:
                p=(self.root/final).resolve()
                if p.is_relative_to((self.root/"images").resolve()) and p.is_file(): self.thumbs[int(scene["scene"])]=p
    def change_zoom(self,t): self.track.zoom=int(t[:-1]); self.track.update_size()
    def selected(self,i,*args):
        if hasattr(self,'transition_type') and 0<=i<len(self.rows):
            r=self.rows[i]; self.transition_type.setCurrentIndex(max(0,self.transition_type.findData(r.get('transition','cut')))); self.transition_duration.setValue(r.get('transition_duration',.5))
        if 0<=i<len(self.rows): self.boundary.setValue(self.rows[i]['end']); self.track.position=self.track.position if self.syncing else self.rows[i]['start']; self.track.update(); self.position.setText(f'Playhead {self.track.position:.3f} s'); path=self.thumbs.get(self.rows[i]["scene"]); self.thumb.clear(); pix=QPixmap(str(path)) if path else QPixmap(); self.thumb.setPixmap(pix.scaled(240,100,Qt.KeepAspectRatio,Qt.SmoothTransformation)) if not pix.isNull() else self.thumb.setText("No approved image preview")
    def play_audio(self):
        if self.rows and not self.worker:
            self.player.setPosition(round(self.track.position*1000)); self.player.play()
    def toggle_audio(self):
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState: self.player.pause()
        else: self.play_audio()
    def stop_audio(self):
        self.player.stop(); self.seek(0.)
    def audio_error(self,error,message):
        self.status.setText('Audio playback: '+message)
    def audio_position(self,ms):
        if not self.rows: return
        self.syncing=True
        try: self.show_position(min(ms/1000,self.rows[-1]['end']))
        finally: self.syncing=False
    def seek(self,t):
        self.syncing=True
        try: self.show_position(t)
        finally: self.syncing=False
        if self.player: self.player.setPosition(round(t*1000))
    def show_position(self,t):
        for i,r in enumerate(self.rows):
            if r['start']<=t<r['end'] or i==len(self.rows)-1: 
                if self.table.currentRow()!=i: self.table.selectRow(i)
                break
        self.track.position=t; self.track.update(); self.position.setText(f'Playhead {t:.3f} s'); self.clock.setText(f'{int(t)//60:02}:{t%60:06.3f}')
    def drag_move(self,i,j):
        if self.worker or self.wave_worker or self.loading_error or i==j: return
        self.player.pause(); new=list(self.rows); new.insert(j,new.pop(i))
        self.undo_stack.append(self.rows); self.redo_stack.clear(); self.rows=rebuild(new,self.rows[-1]['end']); self.changed(); self.table.selectRow(j)
    def drag_trim(self,i,t):
        if self.worker or self.wave_worker or self.loading_error: return
        self.player.pause(); self.table.selectRow(i)
        grid=[0,.1,.5,1][self.snap.currentIndex()]
        if grid: t=round(t/grid)*grid
        self.boundary.setValue(t); self.edit()
    def edit(self):
        i=self.table.currentRow()
        if self.worker or self.wave_worker or self.loading_error or not 0<=i<len(self.rows)-1: return
        ends=[r['end'] for r in self.rows]; ends[i]=self.boundary.value()
        try: new=apply(self.rows,ends)
        except ValueError as e: QMessageBox.warning(self,'Timing',str(e)); return
        self.undo_stack.append(self.rows); self.redo_stack.clear(); self.rows=new; self.changed()
    def structural(self,action):
        if self.worker or self.loading_error or self.wave_worker: return
        i=self.table.currentRow()
        if action=='delete' and QMessageBox.question(self,'Delete clip','Remove clip from timeline and give its duration to an adjacent clip? Source files stay unchanged.')!=QMessageBox.Yes: return
        try: new=operation(self.rows,i,action,self.track.position)
        except (ValueError,KeyError) as e: QMessageBox.warning(self,'Timeline edit',str(e)); return
        self.undo_stack.append(self.rows); self.redo_stack.clear(); self.rows=new; self.changed()
    def changed(self): self.player.pause(); self.dirty=True; self.draw(); self.status.setText('Unsaved timing. Save before export.')
    def undo(self):
        if not self.worker and self.undo_stack: self.redo_stack.append(self.rows); self.rows=self.undo_stack.pop(); self.changed()
    def redo(self):
        if not self.worker and self.redo_stack: self.undo_stack.append(self.rows); self.rows=self.redo_stack.pop(); self.changed()
    def reset(self):
        if self.worker or not self.base or not self.token: return
        if QMessageBox.question(self,'Reset','Restore original storyboard timing? Save to replace saved timing.')!=QMessageBox.Yes: return
        self.undo_stack.append(self.rows); self.redo_stack.clear(); self.rows=instance_rows(self.base); self.loading_error=False; self.changed()
    def save_timing(self):
        if self.worker or not self.rows or self.loading_error: return
        try:
            if identity(self.root,self.audio)!=self.token: raise ValueError('Source changed. Reload project.')
            save_edit(self.root,self.token,self.rows); self.dirty=False; self.draw(); self.status.setText('Timing saved. Original storyboard unchanged.')
        except Exception as e: QMessageBox.warning(self,'Save timing',str(e))
    def preview(self):
        i=self.table.currentRow()
        if 0<=i<len(self.rows) and self.rows[i]['path']: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.rows[i]['path'])))
    def start(self,final):
        if self.dirty or self.loading_error or self.wave_worker: return
        try:
            if identity(self.root,self.audio)!=self.token: raise ValueError("Source changed. Reload project.")
        except Exception as e: QMessageBox.warning(self,"Export",str(e)); return
        self.player.pause(); self.export_starting=True
        try: super().start(final)
        finally: self.export_starting=False
        if self.worker:
            self.track.enabled_edit=False
            for b in self.edit_buttons+self.transport: b.setEnabled(False)
    def finished_export(self):
        super().finished_export()
        for b in self.edit_buttons+self.transport: b.setEnabled(True)
    def can_close(self):
        if self.worker: self.stop(); return False
        if self.wave_worker: self.status.setText('Wait for waveform analysis to finish.'); return False
        return not self.dirty or QMessageBox.question(self,'Unsaved timing','Discard unsaved timing?')==QMessageBox.Yes
    def reject(self):
        if self.can_close(): self.dirty=False; self.player.stop(); self.player.setSource(QUrl()); super().reject()
    def closeEvent(self,event):
        if self.can_close(): self.dirty=False; self.player.stop(); self.player.setSource(QUrl()); super().closeEvent(event)
        else: event.ignore()
