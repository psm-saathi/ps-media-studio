from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog,QFormLayout,QComboBox,QLineEdit,QDoubleSpinBox,QPushButton,QLabel,QFileDialog,QMessageBox)
from ai_image_engine import generate, PROVIDERS

class Worker(QThread):
    result=Signal(bytes); failed=Signal(str)
    def __init__(self,args): super().__init__(); self.args=args
    def run(self):
        try: self.result.emit(generate(*self.args))
        except Exception as e: self.failed.emit(str(e))

class GenerationDialog(QDialog):
    def __init__(self,prompt,parent=None):
        super().__init__(parent); self.prompt=prompt; self.data=None; self.worker=None
        self.setWindowTitle('AI Image Generator | v0.6.1'); self.resize(560,350)
        f=QFormLayout(self); self.provider=QComboBox(); self.provider.addItems(PROVIDERS); f.addRow('Provider',self.provider)
        self.model=QLineEdit(); f.addRow('Model / endpoint ID',self.model)
        self.workflow=QLineEdit(); f.addRow('ComfyUI API workflow',self.workflow)
        browse=QPushButton('Browse workflow'); browse.clicked.connect(lambda:self.workflow.setText(QFileDialog.getOpenFileName(self,'API workflow','','JSON (*.json)')[0])); f.addRow(browse)
        self.cost=QDoubleSpinBox(); self.cost.setRange(0,1000); self.cost.setDecimals(2); f.addRow('Estimated INR per request',self.cost)
        self.limit=QDoubleSpinBox(); self.limit.setRange(500,1000); self.limit.setValue(750); f.addRow('Monthly estimated limit (INR)',self.limit)
        self.note=QLabel('Enter current provider cost including taxes. Requests are reserved even if they fail.'); self.note.setWordWrap(True); f.addRow(self.note)
        self.go=QPushButton('Generate one image'); self.go.clicked.connect(self.start); f.addRow(self.go)
        self.provider.currentIndexChanged.connect(self.defaults); self.defaults()
    def defaults(self,*args):
        self.model.setText(['gpt-image-1','imagen-4.0-generate-001','fal-ai/flux/dev',''][self.provider.currentIndex()]); self.cost.setValue(0)
    def start(self):
        if self.worker and self.worker.isRunning(): return
        if self.provider.currentIndex()!=3 and self.cost.value()<=0:
            QMessageBox.warning(self,'Cost required','Enter the current estimated cost first.'); return
        self.go.setEnabled(False); self.note.setText('Generating. Please wait...')
        self.worker=Worker((self.provider.currentText(),self.prompt,self.model.text(),self.workflow.text(),self.cost.value(),self.limit.value()))
        self.worker.result.connect(self.success); self.worker.failed.connect(self.failure); self.worker.start()
    def success(self,data):
        self.worker.wait(); self.data=data; self.accept()
    def failure(self,error):
        self.worker.wait(); self.note.setText('Generation failed. Check settings before retrying.'); self.go.setEnabled(True); QMessageBox.warning(self,'Generation failed',error)
    def reject(self):
        if self.worker and self.worker.isRunning(): return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning(): event.ignore()
        else: super().closeEvent(event)
