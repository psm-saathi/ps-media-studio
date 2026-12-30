from pathlib import Path
from datetime import datetime
import uuid
from PySide6.QtCore import QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog,QVBoxLayout,QFormLayout,QLabel,QPushButton,QComboBox,QSpinBox,QFileDialog,QProgressBar,QMessageBox
from pro_export import PRESETS,ENCODERS,encode
class Worker(QThread):
    progress=Signal(int); result=Signal(bool,str)
    def __init__(self,args,parent): super().__init__(parent); self.args=args
    def run(self):
        try: self.result.emit(True,str(encode(*self.args,cancel=self.isInterruptionRequested,progress=self.progress.emit)))
        except Exception as e: self.result.emit(False,str(e))
class ProExportStudio(QDialog):
    def __init__(self,context,parent=None):
        super().__init__(parent); self.context=context; self.worker=None; self.source=None; self.logo=None; self.output=None
        self.setWindowTitle('PS Media Studio | Professional Export Phase 6'); self.resize(760,600)
        l=QVBoxLayout(self); l.addWidget(QLabel('Delivery export | Choose a completed timeline MP4 (clean or subtitled).'))
        self.source_label=QLabel('No source selected'); self.source_label.setWordWrap(True); l.addWidget(self.source_label)
        self.pick=QPushButton('Choose source MP4'); self.pick.clicked.connect(self.choose); l.addWidget(self.pick)
        f=QFormLayout(); l.addLayout(f)
        self.preset=QComboBox(); self.preset.addItems(PRESETS); f.addRow('Preset',self.preset)
        self.w=QSpinBox(); self.h=QSpinBox(); self.rate=QSpinBox()
        for s in (self.w,self.h): s.setRange(64,4096); s.setSingleStep(2)
        self.rate.setRange(1,100); f.addRow('Width',self.w); f.addRow('Height',self.h); f.addRow('Video bitrate (Mbps)',self.rate)
        self.fps=QComboBox(); self.fps.addItems(['24','25','30','50','60']); self.fps.setCurrentText('30'); f.addRow('FPS',self.fps)
        self.audio=QComboBox(); self.audio.addItems(['128','192','256','320']); self.audio.setCurrentText('192'); f.addRow('Audio kbps',self.audio)
        self.encoder=QComboBox(); self.encoder.addItems(ENCODERS); f.addRow('Encoder (GPU requires compatible hardware)',self.encoder)
        self.preset.currentTextChanged.connect(self.apply); self.apply(self.preset.currentText())
        self.logo_button=QPushButton('Choose optional PNG watermark'); self.logo_button.clicked.connect(self.choose_logo); l.addWidget(self.logo_button)
        self.clear=QPushButton('Remove watermark'); self.clear.clicked.connect(self.clear_logo); l.addWidget(self.clear)
        self.start_button=QPushButton('Export delivery MP4'); self.start_button.clicked.connect(self.start); l.addWidget(self.start_button)
        self.cancel_button=QPushButton('Cancel'); self.cancel_button.clicked.connect(self.cancel); self.cancel_button.setEnabled(False); l.addWidget(self.cancel_button)
        self.play=QPushButton('Play output'); self.play.clicked.connect(self.open_output); self.play.setEnabled(False); l.addWidget(self.play)
        self.bar=QProgressBar(); l.addWidget(self.bar); self.status=QLabel('Ready. Vertical output preserves the full frame with padding.'); self.status.setWordWrap(True); l.addWidget(self.status)
        self.controls=(self.pick,self.preset,self.w,self.h,self.rate,self.fps,self.audio,self.encoder,self.logo_button,self.clear,self.start_button)
    def apply(self,name):
        w,h,b=PRESETS[name]; self.w.setValue(w); self.h.setValue(h); self.rate.setValue(b)
    def choose(self):
        start=str(self.context.path.parent/'videos'/'exports') if self.context.path else ''
        p,_=QFileDialog.getOpenFileName(self,'Source MP4',start,'MP4 (*.mp4)')
        if p: self.source=Path(p); self.source_label.setText(p)
    def choose_logo(self):
        p,_=QFileDialog.getOpenFileName(self,'Watermark','','PNG (*.png)')
        if p: self.logo=Path(p); self.logo_button.setText(self.logo.name)
    def clear_logo(self): self.logo=None; self.logo_button.setText('Choose optional PNG watermark')
    def start(self):
        if self.worker or not self.source: return
        output=self.source.parent/f'delivery_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}.mp4'
        self.output=None; self.play.setEnabled(False); self.bar.setValue(0)
        for c in self.controls: c.setEnabled(False)
        self.cancel_button.setEnabled(True); self.status.setText('Encoding...')
        self.worker=Worker((self.source,output,self.w.value(),self.h.value(),int(self.fps.currentText()),self.rate.value(),int(self.audio.currentText()),ENCODERS[self.encoder.currentText()],self.logo),self)
        self.worker.progress.connect(self.bar.setValue); self.worker.result.connect(self.receive); self.worker.finished.connect(self.finish); self.worker.start()
    def receive(self,ok,msg):
        self.status.setText(('Saved: ' if ok else 'Stopped: ')+msg)
        if ok: self.output=Path(msg)
    def finish(self):
        self.worker.deleteLater(); self.worker=None
        for c in self.controls: c.setEnabled(True)
        self.cancel_button.setEnabled(False); self.play.setEnabled(self.output is not None)
    def cancel(self):
        if self.worker: self.worker.requestInterruption(); self.status.setText('Cancelling...')
    def open_output(self):
        if self.output: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output)))
    def reject(self):
        if self.worker: self.cancel(); return
        super().reject()
    def closeEvent(self,event):
        if self.worker: self.cancel(); event.ignore(); return
        super().closeEvent(event)
