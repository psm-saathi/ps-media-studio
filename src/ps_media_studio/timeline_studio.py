"""Visual timing editor using the existing offline assembly exporter."""
import array, math, subprocess, sys, hashlib, json
from PySide6.QtCore import Qt, Signal, QThread, QUrl
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QDesktopServices
from PySide6.QtWidgets import (QWidget,QScrollArea,QHBoxLayout,QVBoxLayout,QLabel,QPushButton,QDoubleSpinBox,QComboBox,QMessageBox,QAbstractItemView)
from assembly_studio import AssemblyStudio
from assembly_engine import FLAGS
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
    def __init__(self):
        super().__init__(); self.rows=[]; self.wave=[]; self.position=0.; self.zoom=1; self.setMinimumHeight(155); self.setMinimumWidth(700)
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
    def mousePressEvent(self,event):
        if self.rows: self.picked.emit(max(0,min(1,event.position().x()/max(1,self.width()-2)))*self.rows[-1]['end'])

class TimelineStudio(AssemblyStudio):
    def __init__(self,context,parent=None):
        self.export_starting=False; self.initializing=True; self.wave_worker=None; self.dirty=False; self.undo_stack=[]; self.redo_stack=[]; self.base=[]; self.token=None; self.loading_error=False
        super().__init__(context,parent)
        self.setWindowTitle('PS Media Studio | Timeline v0.6.8 Phase 3'); self.resize(1200,850)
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
        self.initializing=False; self.refresh()
    def refresh(self):
        if self.initializing or self.export_starting: return
        if self.worker is not None or self.wave_worker is not None: return
        if self.dirty and QMessageBox.question(self,'Unsaved timing','Discard unsaved timing edits?')!=QMessageBox.Yes: return
        super().refresh(); self.base=[dict(r) for r in self.rows]; self.dirty=False; self.undo_stack=[]; self.redo_stack=[]; self.loading_error=False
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
        if self.rows: self.table.selectRow(0)
    def wave_ready(self,wave,error):
        self.track.wave=wave; self.track.update()
        if error: self.position.setText('Waveform unavailable')
    def wave_finished(self):
        w=self.wave_worker; self.wave_worker=None; w.deleteLater(); self.reload.setEnabled(self.worker is None); self.draw()
    def draw(self):
        self.track.rows=self.rows; self.track.update(); self.table.setRowCount(len(self.rows))
        self.summary.setText(f"{len(self.rows)} timeline clips | {self.rows[-1]['end'] if self.rows else 0:.3f}s | {sum(r['kind']=='Motion' for r in self.rows)} motion | {sum(r['kind']=='Image' for r in self.rows)} still | {sum(r['kind']=='Placeholder' for r in self.rows)} missing")
        from PySide6.QtWidgets import QTableWidgetItem
        for i,r in enumerate(self.rows):
            for j,v in enumerate([r['scene'],f"{r['start']:.3f}",f"{r['end']:.3f}",r['section'],r['kind']]): self.table.setItem(i,j,QTableWidgetItem(str(v)))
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
        if 0<=i<len(self.rows): self.boundary.setValue(self.rows[i]['end']); self.track.position=self.rows[i]['start']; self.track.update(); self.position.setText(f'Playhead {self.track.position:.3f} s'); path=self.thumbs.get(self.rows[i]["scene"]); self.thumb.clear(); pix=QPixmap(str(path)) if path else QPixmap(); self.thumb.setPixmap(pix.scaled(240,100,Qt.KeepAspectRatio,Qt.SmoothTransformation)) if not pix.isNull() else self.thumb.setText("No approved image preview")
    def seek(self,t):
        for i,r in enumerate(self.rows):
            if r['start']<=t<r['end'] or i==len(self.rows)-1: self.table.selectRow(i); break
        self.track.position=t; self.track.update(); self.position.setText(f'Playhead {t:.3f} s')
    def edit(self):
        i=self.table.currentRow()
        if self.worker or self.loading_error or not 0<=i<len(self.rows)-1: return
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
    def changed(self): self.dirty=True; self.draw(); self.status.setText('Unsaved timing. Save before export.')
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
        self.export_starting=True
        try: super().start(final)
        finally: self.export_starting=False
        if self.worker:
            for b in self.edit_buttons: b.setEnabled(False)
    def finished_export(self):
        super().finished_export()
        for b in self.edit_buttons: b.setEnabled(True)
    def can_close(self):
        if self.worker: self.stop(); return False
        if self.wave_worker: self.status.setText('Wait for waveform analysis to finish.'); return False
        return not self.dirty or QMessageBox.question(self,'Unsaved timing','Discard unsaved timing?')==QMessageBox.Yes
    def reject(self):
        if self.can_close(): self.dirty=False; super().reject()
    def closeEvent(self,event):
        if self.can_close(): self.dirty=False; super().closeEvent(event)
        else: event.ignore()
