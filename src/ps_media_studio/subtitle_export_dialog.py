from pathlib import Path
from threading import Event
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QPushButton,QFileDialog,QProgressBar,QMessageBox
from subtitle_render import render

class Worker(QThread):
    progress=Signal(int); result=Signal(str,bool)
    def __init__(self,args,parent):
        super().__init__(parent); self.args=args; self.cancel=Event()
    def run(self):
        try:render(*self.args,self.cancel,self.progress.emit); self.result.emit('Saved: '+str(self.args[1]),True)
        except Exception as e:self.result.emit(str(e),False)

class SubtitleExport(QDialog):
    def __init__(self,rows,style,duration,parent=None):
        super().__init__(parent); self.rows=rows; self.style=style; self.duration=duration; self.worker=None; self.source=''; self.setWindowTitle('Burn subtitles | Phase 5.5.1'); self.resize(650,220)
        v=QVBoxLayout(self); self.status=QLabel('Choose the matching assembled MP4 (draft or final).'); self.status.setWordWrap(True); v.addWidget(self.status)
        self.pick=QPushButton('Choose source MP4'); self.pick.clicked.connect(self.choose); v.addWidget(self.pick)
        self.start=QPushButton('Export subtitled MP4'); self.start.clicked.connect(self.export); self.start.setEnabled(False); v.addWidget(self.start)
        self.bar=QProgressBar(); v.addWidget(self.bar); self.stop=QPushButton('Cancel export'); self.stop.setEnabled(False); self.stop.clicked.connect(self.cancel); v.addWidget(self.stop)
    def choose(self):
        f,_=QFileDialog.getOpenFileName(self,'Choose assembled video','','MP4 (*.mp4)')
        if f:self.source=f; self.status.setText(f); self.start.setEnabled(True)
    def export(self):
        f,_=QFileDialog.getSaveFileName(self,'Save new subtitled video',str(Path(self.source).with_name(Path(self.source).stem+'_subtitled.mp4')),'MP4 (*.mp4)')
        if not f:return
        if not f.lower().endswith('.mp4'):f+='.mp4'
        self.worker=Worker((self.source,f,self.rows,self.style,self.duration),self); self.worker.progress.connect(self.bar.setValue); self.worker.result.connect(self.report); self.worker.finished.connect(self.cleanup); self.pick.setEnabled(False); self.start.setEnabled(False); self.stop.setEnabled(True); self.bar.setValue(0); self.status.setText('Rendering subtitles...'); self.worker.start()
    def report(self,msg,ok):self.status.setText(msg)
    def cleanup(self):
        self.worker.deleteLater(); self.worker=None; self.pick.setEnabled(True); self.start.setEnabled(True); self.stop.setEnabled(False)
    def cancel(self):
        if self.worker:self.worker.cancel.set(); self.status.setText('Cancelling...')
    def reject(self):
        if self.worker:self.cancel(); return
        super().reject()
    def closeEvent(self,event):
        if self.worker:self.cancel();event.ignore();return
        super().closeEvent(event)
