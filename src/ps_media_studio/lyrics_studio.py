from pathlib import Path
import json
from PySide6.QtCore import QUrl, Qt
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QTextEdit,QTableWidget,QTableWidgetItem,QHeaderView,QSlider,QFileDialog,QMessageBox)
from assembly_engine import probe
from lyrics_model import audio_id,estimate,validate,save,srt

class LyricsStudio(QDialog):
    def __init__(self,context,parent=None):
        super().__init__(parent)
        self.setWindowTitle('PS Media Studio | Lyrics v0.6.8 Phase 5.1'); self.resize(1100,750)
        self.audio=context.audio_path()
        if not self.audio: raise ValueError('Open a saved project with audio first')
        self.info=probe(self.audio); self.duration=float(self.info['format']['duration']); self.identity=audio_id(self.audio)
        self.target=context.path.parent/'lyrics'/'timed_lyrics_v1.json'
        self.dirty=False; self.loading=False
        v=QVBoxLayout(self); v.addWidget(QLabel('MULTILINGUAL LYRICS | Manual synchronization | UTF-8'))
        self.raw=QTextEdit(); self.raw.setPlainText(context.data.get('lyrics','')); self.raw.setMaximumHeight(140); v.addWidget(self.raw)
        self.bar(v,[('Import MP3 lyrics',self.metadata),('Import text file',self.import_text),('Create estimated timing',self.generate),('Reload saved timing',self.reload)])
        self.player=QMediaPlayer(self); self.output=QAudioOutput(self); self.player.setAudioOutput(self.output); self.player.setSource(QUrl.fromLocalFile(str(self.audio)))
        self.clock=QLabel('0.000 s'); self.seek=QSlider(Qt.Orientation.Horizontal); self.seek.setRange(0,round(self.duration*1000)); self.seek.sliderMoved.connect(self.player.setPosition); self.player.positionChanged.connect(self.position)
        self.player.errorOccurred.connect(lambda e,msg:self.clock.setText(msg)); v.addWidget(self.clock); v.addWidget(self.seek)
        self.bar(v,[('Play',self.player.play),('Pause',self.player.pause),('Stop',self.player.stop),('Seek selected start',self.seek_row),('Mark start',lambda:self.mark(0)),('Mark end',lambda:self.mark(1))])
        self.table=QTableWidget(0,4); self.table.setHorizontalHeaderLabels(['Start (s)','End (s)','Lyrics','Translation (optional)']); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.table.itemChanged.connect(self.changed); v.addWidget(self.table,1)
        self.bar(v,[('Add row',self.add),('Delete row',self.remove),('Validate',self.check),('Save timing',self.store),('Export SRT',self.export)])
        self.status=QLabel('Estimated timing is not speech recognition. Listen and adjust every line.'); self.status.setWordWrap(True); v.addWidget(self.status)
        if self.target.exists(): self.reload()
    def bar(self,v,items):
        h=QHBoxLayout(); v.addLayout(h)
        for label,fn in items:
            b=QPushButton(label); b.clicked.connect(fn); h.addWidget(b)
    def changed(self,*args):
        if not self.loading:self.dirty=True
    def position(self,p):
        if not self.seek.isSliderDown():self.seek.setValue(p)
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
        if self.confirm():self.fill(estimate(self.raw.toPlainText(),self.duration)); self.dirty=True
    def reload(self):
        if not self.confirm():return
        try:
            d=json.loads(self.target.read_text(encoding='utf-8')); 
            if d['audio_sha256']!=self.identity:raise ValueError('Saved timing belongs to different audio')
            self.fill(validate(d['rows'],self.duration)); self.dirty=False; self.status.setText('Saved lyrics loaded')
        except Exception as e:self.error(e)
    def rows(self):
        def cell(i,j):
            item=self.table.item(i,j); return item.text() if item else ''
        return [dict(start=float(cell(i,0)),end=float(cell(i,1)),text=cell(i,2),translation=cell(i,3)) for i in range(self.table.rowCount())]
    def add(self):
        i=self.table.rowCount(); self.table.insertRow(i); p=self.player.position()/1000
        for j,x in enumerate([f'{p:.3f}',f'{min(p+2,self.duration):.3f}','','']):self.table.setItem(i,j,QTableWidgetItem(x))
        self.table.selectRow(i); self.dirty=True
    def remove(self):
        i=self.table.currentRow()
        if i>=0:self.table.removeRow(i); self.dirty=True
    def mark(self,j):
        i=self.table.currentRow()
        if i>=0:self.table.setItem(i,j,QTableWidgetItem(f'{self.player.position()/1000:.3f}'))
    def seek_row(self):
        try:
            i=self.table.currentRow()
            if i>=0:self.player.setPosition(round(float(self.table.item(i,0).text())*1000))
        except Exception as e:self.error(e)
    def error(self,e):self.status.setText(str(e)); QMessageBox.warning(self,'Lyrics Studio',str(e))
    def check(self):
        try:validate(self.rows(),self.duration); self.status.setText('Timing valid')
        except Exception as e:self.error(e)
    def store(self):
        try:save(self.target,self.rows(),self.duration,self.identity); self.dirty=False; self.status.setText('Saved: '+str(self.target))
        except Exception as e:self.error(e)
    def export(self):
        try:
            data=srt(self.rows(),self.duration); p,_=QFileDialog.getSaveFileName(self,'Export subtitles',str(self.target.parent/'lyrics.srt'),'SubRip (*.srt)')
            if p:Path(p).write_text(data,encoding='utf-8-sig'); self.status.setText('Exported: '+p)
        except Exception as e:self.error(e)
    def reject(self):
        if self.confirm():self.player.stop(); self.player.setSource(QUrl()); super().reject()
