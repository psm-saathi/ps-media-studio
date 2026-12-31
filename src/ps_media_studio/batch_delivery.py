from pathlib import Path
import uuid
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QComboBox,QListWidget,QFileDialog,QLabel,QProgressBar,QMessageBox
from pro_export import PRESETS,encode

class BatchWorker(QThread):
    update=Signal(int,str); progress=Signal(int)
    def __init__(self,jobs,parent): super().__init__(parent); self.jobs=jobs
    def run(self):
        for i,(source,preset) in enumerate(self.jobs):
            if self.isInterruptionRequested(): break
            w,h,b=PRESETS[preset]; output=source.with_name('batch_'+uuid.uuid4().hex[:12]+'.mp4')
            try:
                self.update.emit(i,'Encoding'); encode(source,output,w,h,30,b,320,'libx264',cancel=self.isInterruptionRequested,progress=self.progress.emit); self.update.emit(i,'Saved: '+str(output))
            except InterruptedError: self.update.emit(i,'Cancelled'); break
            except Exception as e: self.update.emit(i,'Failed: '+str(e))

class BatchDelivery(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent); self.setWindowTitle('Batch delivery | Phase 6.3'); self.resize(850,500); self.jobs=[]; self.worker=None
        l=QVBoxLayout(self); l.addWidget(QLabel('Sequential CPU H.264 | 30 FPS | 320 kbps | full source, padded framing'))
        self.preset=QComboBox(); self.preset.addItems([p for p in PRESETS if p!='Custom']); l.addWidget(self.preset)
        self.items=QListWidget(); l.addWidget(self.items); self.bar=QProgressBar(); l.addWidget(self.bar)
        self.buttons=[]
        for name,fn in [('Add source MP4 files',self.add),('Remove selected',self.remove),('Run queue',self.start),('Cancel queue',self.cancel)]:
            b=QPushButton(name); b.clicked.connect(fn); l.addWidget(b); self.buttons.append(b)
        self.buttons[-1].setEnabled(False)
    def add(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Choose completed videos','','MP4 (*.mp4)')
        for p in paths:
            job=(Path(p),self.preset.currentText()); self.jobs.append(job); self.items.addItem(f'{job[0]} | {job[1]} | Pending')
    def remove(self):
        i=self.items.currentRow()
        if i>=0: self.jobs.pop(i); self.items.takeItem(i)
    def start(self):
        if not self.jobs or self.worker:return
        for i in range(len(self.jobs)): self.set_job_status(i,'Pending')
        self.worker=BatchWorker(list(self.jobs),self); self.worker.update.connect(self.set_job_status); self.worker.progress.connect(self.bar.setValue); self.worker.finished.connect(self.finish)
        for b in self.buttons[:-1]: b.setEnabled(False)
        self.buttons[-1].setEnabled(True); self.worker.start()
    def set_job_status(self,i,status):
        p,preset=self.jobs[i]; self.items.item(i).setText(f'{p} | {preset} | {status}')
        if status=='Encoding':self.bar.setValue(0)
    def finish(self):
        self.worker.deleteLater(); self.worker=None
        for b in self.buttons[:-1]: b.setEnabled(True)
        self.buttons[-1].setEnabled(False)
    def cancel(self):
        if self.worker:self.worker.requestInterruption()
    def reject(self):
        if self.worker:self.cancel();return
        super().reject()
    def closeEvent(self,event):
        if self.worker:self.cancel();event.ignore();return
        super().closeEvent(event)
