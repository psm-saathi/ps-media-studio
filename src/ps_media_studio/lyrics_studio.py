from pathlib import Path
import json, re, math
from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QShortcut, QKeySequence
from PySide6.QtWidgets import QWidget, QComboBox, QFontComboBox, QCheckBox, QScrollArea
from timeline_studio import WaveWorker
from PySide6.QtCore import QUrl, Qt
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QTextEdit,QTableWidget,QTableWidgetItem,QHeaderView,QSlider,QFileDialog,QMessageBox)
from assembly_engine import probe
from lyrics_model import audio_id,estimate,validate,save,srt,parse_srt,parse_lrc,lrc

class LyricTrack(QWidget):
    seek=Signal(float); trim=Signal(int,int,float)
    def __init__(self,duration):
        super().__init__(); self.duration=duration; self.rows=[]; self.wave=[]; self.pos=0; self.drag=None; self.setMinimumHeight(115)
    def x(self,t): return int(t/max(.001,self.duration)*max(1,self.width()-2))
    def time(self,e): return max(0,min(self.duration,e.position().x()/max(1,self.width()-2)*self.duration))
    def paintEvent(self,e):
        p=QPainter(self); p.fillRect(self.rect(),QColor('#142235'))
        for i,r in enumerate(self.rows):
            a,b=r['start'],r['end']; x=self.x(a); w=max(1,self.x(b)-x)
            p.fillRect(x,22,w,34,QColor('#376f60')); p.setPen(QColor('white')); p.drawText(x+2,42,str(i+1)) if w>p.fontMetrics().horizontalAdvance(str(i+1))+6 else None
        p.setPen(QColor('#83b9e5'))
        for i,v in enumerate(self.wave):
            x=int(i*max(1,self.width()-2)/max(1,len(self.wave)-1)); h=int(v*24); p.drawLine(x,85-h,x,85+h)
        p.setPen(QColor('white'))
        for t in range(0,math.ceil(self.duration),max(1,math.ceil(self.duration/10))): p.drawText(self.x(t),15,f'{t//60}:{t%60:02}')
        p.setPen(QPen(QColor('#ffc65c'),2)); p.drawLine(self.x(self.pos),18,self.x(self.pos),114)
    def mousePressEvent(self,e):
        if e.button()!=Qt.MouseButton.LeftButton:return
        if 22<=e.position().y()<=56:
            edges=[(abs(self.x(r[k])-e.position().x()),i,j) for i,r in enumerate(self.rows) for j,k in enumerate(('start','end'))]
            if edges:
                d,i,j=min(edges)
                if d<=6:self.drag=(i,j); return
        self.seek.emit(self.time(e))
    def mouseMoveEvent(self,e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            if self.drag:self.pos=self.time(e); self.update()
            else:self.seek.emit(self.time(e))
    def mouseReleaseEvent(self,e):
        if self.drag:
            i,j=self.drag; self.drag=None; self.trim.emit(i,j,self.time(e))

class LyricsStudio(QDialog):
    def __init__(self,context,parent=None):
        super().__init__(parent)
        self.setWindowTitle('PS Media Studio | Lyrics v0.6.8 Phase 5.5.1'); self.resize(1200,850)
        self.audio=context.audio_path()
        if not self.audio: raise ValueError('Open a saved project with audio first')
        self.info=probe(self.audio); self.duration=float(self.info['format']['duration']); self.identity=audio_id(self.audio)
        self.target=context.path.parent/'lyrics'/'timed_lyrics_v1.json'
        self.dirty=False; self.loading=False; self.undo_stack=[]; self.redo_stack=[]; self.previous=[]; self.wave_worker=None
        v=QVBoxLayout(self); v.addWidget(QLabel('MULTILINGUAL LYRICS | Manual synchronization | UTF-8'))
        self.raw=QTextEdit(); self.raw.setPlainText(context.data.get('lyrics','')); self.raw.setMaximumHeight(90); v.addWidget(self.raw)
        self.bar(v,[('Import MP3 lyrics',self.metadata),('Import text file',self.import_text),('Create estimated timing',self.generate),('Reload saved timing',self.reload)])
        self.player=QMediaPlayer(self); self.output=QAudioOutput(self); self.player.setAudioOutput(self.output); self.player.setSource(QUrl.fromLocalFile(str(self.audio)))
        self.clock=QLabel('0.000 s'); self.seek=QSlider(Qt.Orientation.Horizontal); self.seek.setRange(0,round(self.duration*1000)); self.seek.sliderMoved.connect(self.player.setPosition); self.player.positionChanged.connect(self.position)
        self.player.errorOccurred.connect(lambda e,msg:self.clock.setText(msg)); v.addWidget(self.clock); v.addWidget(self.seek)
        self.bar(v,[('Play',self.player.play),('Pause',self.player.pause),('Stop',self.player.stop),('Seek selected start',self.seek_row),('Mark start',lambda:self.mark(0)),('Mark end',lambda:self.mark(1))])
        self.table=QTableWidget(0,4); self.table.setHorizontalHeaderLabels(['Start (s)','End (s)','Lyrics','Translation (optional)']); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.table.itemChanged.connect(self.changed); v.addWidget(self.table,1)
        self.bar(v,[('Add row',self.add),('Delete row',self.remove),('Validate',self.check),('Save timing',self.store),('Export SRT',self.export)])
        self.status=QLabel('Estimated timing is not speech recognition. Listen and adjust every line.'); self.status.setWordWrap(True); v.addWidget(self.status)
        self.track=LyricTrack(self.duration); self.track_scroll=QScrollArea(); self.track_scroll.setWidgetResizable(True); self.track_scroll.setWidget(self.track); self.track_scroll.setMinimumHeight(145); v.insertWidget(3,self.track_scroll); self.track.seek.connect(lambda t:self.player.setPosition(round(t*1000))); self.track.trim.connect(self.trim)
        self.preview=QLabel(''); self.preview.setTextFormat(Qt.TextFormat.PlainText); self.preview.setMinimumHeight(48); self.preview.setWordWrap(True); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); v.insertWidget(4,self.preview)
        controls=QHBoxLayout(); v.insertLayout(5,controls)
        self.speed=QComboBox(); self.speed.addItems(['0.5','0.75','1.0','1.25','1.5']); self.speed.setCurrentText('1.0'); self.speed.currentTextChanged.connect(lambda x:self.player.setPlaybackRate(float(x))); controls.addWidget(QLabel('Speed')); controls.addWidget(self.speed)
        font=QFontComboBox(); font.currentFontChanged.connect(self.preview.setFont); font.currentFontChanged.connect(self.table.setFont); controls.addWidget(font)
        self.advance=QCheckBox('Next after mark end'); self.advance.setChecked(True); controls.addWidget(self.advance)
        zoom=QComboBox(); zoom.addItems(['1x','2x','4x','8x']); controls.addWidget(zoom); zoom.currentTextChanged.connect(lambda x:self.track.setMinimumWidth(int(x[:-1])*max(600,self.track_scroll.viewport().width())))
        designer=QPushButton('Subtitle designer'); designer.clicked.connect(self.design); controls.addWidget(designer)
        self.bar(v,[('Undo',self.undo),('Redo',self.redo),('Previous',lambda:self.navigate(-1)),('Next',lambda:self.navigate(1)),('Import SRT/LRC',self.import_sub),('Export LRC',self.export_lrc),('Recover backup',self.recover)])
        for key,fn in [('F5',lambda:self.mark(0)),('F6',lambda:self.mark(1)),('F7',lambda:self.navigate(-1)),('F8',lambda:self.navigate(1)),('Ctrl+S',self.store),('Ctrl+Z',self.undo),('Ctrl+Y',self.redo)]:
            shortcut=QShortcut(QKeySequence(key),self); shortcut.activated.connect(fn)
        self.recovery=self.target.with_name('timed_lyrics_recovery.json')
        if self.recovery.exists():
            import shutil
            from datetime import datetime
            shutil.copy2(self.recovery,self.recovery.with_name('timed_lyrics_recovery_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json'))
        if self.target.exists(): self.reload()
        self.previous=self.snapshot(); self.refresh()
        self.timer=QTimer(self); self.timer.setInterval(5000); self.timer.timeout.connect(self.backup); self.timer.start()
        self.wave_worker=WaveWorker(self.audio,self); self.wave_worker.ready.connect(self.wave_ready); self.wave_worker.finished.connect(self.wave_finished); self.wave_worker.start()
        if self.recovery.exists():self.status.setText('Recovery backup available. Use Recover backup if needed.')
    def design(self):
        from subtitle_designer import SubtitleDesigner
        try:
            rows=validate(self.rows(),self.duration); self.player.pause(); SubtitleDesigner(rows,self.target,self,audio=self.audio).exec()
        except Exception as e:self.error(e)
    def wave_ready(self,wave,error):
        self.track.wave=wave; self.track.update()
        if error:self.status.setText('Waveform unavailable: '+error)
    def wave_finished(self):
        self.wave_worker.deleteLater(); self.wave_worker=None
    def snapshot(self):
        return [[self.table.item(i,j).text() if self.table.item(i,j) else '' for j in range(4)] for i in range(self.table.rowCount())]
    def restore(self,data):
        self.loading=True
        try:
            self.table.setRowCount(len(data))
            for i,row in enumerate(data):
                for j,x in enumerate(row):self.table.setItem(i,j,QTableWidgetItem(x))
        finally:self.loading=False
        self.previous=self.snapshot(); self.dirty=True; self.refresh()
    def record(self):
        now=self.snapshot()
        if now!=self.previous:
            self.undo_stack.append(self.previous); self.undo_stack=self.undo_stack[-100:]; self.redo_stack.clear(); self.previous=now
        self.dirty=True; self.refresh()
    def undo(self):
        if self.undo_stack:self.redo_stack.append(self.snapshot()); self.restore(self.undo_stack.pop())
    def redo(self):
        if self.redo_stack:self.undo_stack.append(self.snapshot()); self.restore(self.redo_stack.pop())
    def refresh(self):
        try:
            rows=self.rows(); self.track.rows=rows if all(math.isfinite(r[k]) and 0<=r[k]<=self.duration+.001 for r in rows for k in ('start','end')) else []
        except Exception:self.track.rows=[]
        self.track.update(); self.position(self.player.position())
    def navigate(self,delta):
        if self.table.rowCount():self.table.selectRow(max(0,min(self.table.rowCount()-1,self.table.currentRow()+delta)))
    def trim(self,i,j,t):
        self.table.selectRow(i); self.table.setItem(i,j,QTableWidgetItem(f'{t:.3f}'))
    def backup(self):
        if not self.dirty:return
        try:
            self.recovery.parent.mkdir(parents=True,exist_ok=True); tmp=self.recovery.with_suffix('.tmp'); tmp.write_text(json.dumps({'audio_sha256':self.identity,'cells':self.snapshot()},ensure_ascii=False),encoding='utf-8'); tmp.replace(self.recovery)
        except Exception as e:self.status.setText('Recovery backup failed: '+str(e))
    def recover(self):
        if not self.confirm():return
        try:
            d=json.loads(self.recovery.read_text(encoding='utf-8'))
            if d['audio_sha256']!=self.identity:raise ValueError('Recovery belongs to different audio')
            self.restore(d['cells']); self.undo_stack.clear(); self.redo_stack.clear()
        except Exception as e:self.error(e)
    def import_sub(self):
        p,_=QFileDialog.getOpenFileName(self,'Import subtitles','','Subtitles (*.srt *.lrc)')
        if not p:return
        if self.table.rowCount() and QMessageBox.question(self,'Replace timing','Replace current rows with imported subtitles?')!=QMessageBox.StandardButton.Yes:return
        self.backup()
        try:
            data=Path(p).read_text(encoding='utf-8-sig'); rows=parse_lrc(data,self.duration) if p.lower().endswith('.lrc') else parse_srt(data); validate(rows,self.duration); self.fill(rows); self.record()
        except Exception as e:self.error(e)
    def export_lrc(self):
        try:
            data=lrc(self.rows(),self.duration); p,_=QFileDialog.getSaveFileName(self,'Export LRC',str(self.target.parent/'lyrics.lrc'),'LRC (*.lrc)')
            if p:Path(p).write_text(data,encoding='utf-8'); self.status.setText('Exported: '+p)
        except Exception as e:self.error(e)
    def bar(self,v,items):
        h=QHBoxLayout(); v.addLayout(h)
        for label,fn in items:
            b=QPushButton(label); b.clicked.connect(fn); h.addWidget(b)
    def changed(self,*args):
        if not self.loading:self.record()
    def position(self,p):
        if not self.seek.isSliderDown():self.seek.setValue(p)
        if hasattr(self,'track'):
            self.track.pos=p/1000; self.track.update(); r=next((r for r in self.track.rows if r['start']<=p/1000<r['end']),None); self.preview.setText((r['text']+'\n'+r.get('translation','')).strip() if r else '')
        self.clock.setText(f'{p/1000:.3f} / {self.duration:.3f} s')
    def metadata(self):
        for obj in [self.info.get('format',{}),*self.info.get('streams',[])]:
            for k,val in obj.get('tags',{}).items():
                if k.lower().startswith(('lyrics','unsyncedlyrics','uslt')) and val.strip():self.raw.setPlainText(val); return
        self.status.setText('No embedded lyrics found. Paste lyrics or import a text file.')
    def import_text(self):
        p,_=QFileDialog.getOpenFileName(self,'Import UTF-8 lyrics','','Text (*.txt);;All files (*)')
        if p:
            try:self.raw.setPlainText(Path(p).read_text(encoding='utf-8-sig'))
            except Exception as e:self.error(e)
    def confirm(self):
        return not self.dirty or QMessageBox.question(self,'Unsaved timing','Discard unsaved timing changes?')==QMessageBox.StandardButton.Yes
    def fill(self,rows):
        self.loading=True
        try:
            self.table.setRowCount(len(rows))
            for i,r in enumerate(rows):
                for j,val in enumerate([f"{r['start']:.3f}",f"{r['end']:.3f}",r['text'],r.get('translation','')]):self.table.setItem(i,j,QTableWidgetItem(val))
        finally:self.loading=False
    def generate(self):
        if self.table.rowCount() and QMessageBox.question(self,'Replace timing','Replace all current lyric timings with estimates?')!=QMessageBox.StandardButton.Yes:return
        self.backup(); self.fill(estimate(self.raw.toPlainText(),self.duration)); self.record()
    def reload(self):
        if not self.confirm():return
        try:
            d=json.loads(self.target.read_text(encoding='utf-8')); 
            if d['audio_sha256']!=self.identity:raise ValueError('Saved timing belongs to different audio')
            self.fill(validate(d['rows'],self.duration)); self.dirty=False; self.previous=self.snapshot(); self.undo_stack.clear(); self.redo_stack.clear(); self.refresh(); self.status.setText('Saved lyrics loaded')
        except Exception as e:self.error(e)
    def rows(self):
        def cell(i,j):
            item=self.table.item(i,j); return item.text() if item else ''
        rows=[]
        for i in range(self.table.rowCount()):
            try:rows.append(dict(start=float(cell(i,0)),end=float(cell(i,1)),text=cell(i,2),translation=cell(i,3)))
            except ValueError:raise ValueError(f'Line {i+1}: enter numeric start and end times')
        return rows
    def add(self):
        self.loading=True; i=self.table.rowCount(); self.table.insertRow(i); p=self.player.position()/1000
        for j,x in enumerate([f'{p:.3f}',f'{min(p+2,self.duration):.3f}','','']):self.table.setItem(i,j,QTableWidgetItem(x))
        self.table.selectRow(i); self.loading=False; self.record()
    def remove(self):
        i=self.table.currentRow()
        if i>=0:self.table.removeRow(i); self.record()
    def mark(self,j):
        i=self.table.currentRow()
        if i>=0:
            self.table.setItem(i,j,QTableWidgetItem(f'{self.player.position()/1000:.3f}'))
            if j==1 and self.advance.isChecked():self.navigate(1)
    def seek_row(self):
        try:
            i=self.table.currentRow()
            if i>=0:self.player.setPosition(round(float(self.table.item(i,0).text())*1000))
        except Exception as e:self.error(e)
    def error(self,e):
        self.status.setText(str(e)); m=re.search(r'Line (\d+)',str(e))
        if m:self.table.selectRow(int(m[1])-1)
        QMessageBox.warning(self,'Lyrics Studio',str(e))
    def check(self):
        try:validate(self.rows(),self.duration); self.status.setText('Timing valid')
        except Exception as e:self.error(e)
    def store(self):
        try:
            validate(self.rows(),self.duration)
            if self.target.exists():
                import shutil
                shutil.copy2(self.target,self.target.with_name('timed_lyrics_previous.json'))
            save(self.target,self.rows(),self.duration,self.identity); self.dirty=False; self.recovery.unlink(missing_ok=True); self.status.setText('Saved: '+str(self.target))
        except Exception as e:self.error(e)
    def export(self):
        try:
            data=srt(self.rows(),self.duration); p,_=QFileDialog.getSaveFileName(self,'Export subtitles',str(self.target.parent/'lyrics.srt'),'SubRip (*.srt)')
            if p:Path(p).write_text(data,encoding='utf-8-sig'); self.status.setText('Exported: '+p)
        except Exception as e:self.error(e)
    def reject(self):
        if self.wave_worker is not None:self.status.setText('Wait for waveform analysis to finish.'); return
        if self.confirm():self.backup(); self.dirty=False; self.timer.stop(); self.player.stop(); self.player.setSource(QUrl()); super().reject()
    def closeEvent(self,event):
        self.reject()
        if self.isVisible():event.ignore()
        else:event.accept()
