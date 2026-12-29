"""Review and edit a complete plan before applying any prompts."""
import json
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QLineEdit,QDoubleSpinBox,QPushButton,QLabel,QPlainTextEdit,QMessageBox,QComboBox)
from ai_director_engine import generate_plan, validate

class Worker(QThread):
    result=Signal(object); failed=Signal(str)
    def __init__(self,args): super().__init__(); self.args=args
    def run(self):
        try: self.result.emit(generate_plan(*self.args))
        except Exception as e: self.failed.emit(str(e))

class AIDirectorDialog(QDialog):
    def __init__(self,project,scenes,character,parent=None):
        super().__init__(parent); self.setWindowTitle('AI Cinematic Director | v0.6.5 Phase 2'); self.resize(850,780)
        self.project=project; self.scenes=scenes; self.character=character; self.worker=None; self.plan=None; self.usage={}; self.rows=[]; self.index=-1
        l=QVBoxLayout(self); l.addWidget(QLabel(f'Plan {len(scenes)} scenes together. No images are generated.'))
        f=QFormLayout(); l.addLayout(f)
        self.model=QLineEdit('gpt-6.3-astra'); f.addRow('Text model ID',self.model)
        self.style=QLineEdit('Cinematic photorealism, culturally authentic'); f.addRow('Visual style',self.style)
        self.bible=QLineEdit(); f.addRow('Bible context (optional)',self.bible)
        self.cost=QDoubleSpinBox(); self.cost.setRange(0,1000); self.cost.setDecimals(2); f.addRow('Estimated INR for whole plan',self.cost)
        self.limit=QDoubleSpinBox(); self.limit.setRange(1,100000); self.limit.setValue(750); f.addRow('Shared monthly estimated INR limit',self.limit)
        self.note=QLabel('Enter current estimated cost including taxes. Shares image budget; failed requests reserve cost. Lyrics and character descriptions are sent to OpenAI.'); self.note.setWordWrap(True); l.addWidget(self.note)
        self.go=QPushButton('Generate full-song plan (paid)'); self.go.clicked.connect(self.start); l.addWidget(self.go)
        self.story=QPlainTextEdit(); self.story.setReadOnly(True); self.story.setMaximumHeight(140); l.addWidget(self.story)
        self.select=QComboBox(); self.select.currentIndexChanged.connect(self.show_row); l.addWidget(self.select)
        self.details=QPlainTextEdit(); self.details.setReadOnly(True); l.addWidget(self.details,1)
        l.addWidget(QLabel('Editable image prompt for selected scene'))
        self.prompt=QPlainTextEdit(); l.addWidget(self.prompt,1)
        self.apply=QPushButton('Approve and apply all scene prompts'); self.apply.setEnabled(False); self.apply.clicked.connect(self.approve); l.addWidget(self.apply)
        cancel=QPushButton('Cancel'); cancel.clicked.connect(self.reject); l.addWidget(cancel)
    def start(self):
        if self.worker and self.worker.isRunning(): return
        if self.cost.value()<=0: QMessageBox.warning(self,'Cost required','Enter an estimated cost first.'); return
        if QMessageBox.question(self,'Paid request',f'Send song and character descriptions to OpenAI? Estimated ₹{self.cost.value():.2f}. No automatic retry.')!=QMessageBox.Yes: return
        self.go.setEnabled(False); self.apply.setEnabled(False); self.note.setText('Planning full song. Please wait...')
        self.worker=Worker((self.project,self.scenes,self.character,self.model.text(),self.cost.value(),self.limit.value(),self.style.text(),self.bible.text()))
        self.worker.result.connect(self.success); self.worker.failed.connect(self.failure); self.worker.start()
    def success(self,result):
        self.worker.wait(); self.plan,self.usage=result; self.rows=self.plan['scenes']; self.index=-1
        self.story.setPlainText(self.plan['story']+'\n\nContinuity: '+self.plan['continuity'])
        self.select.blockSignals(True); self.select.clear(); self.select.addItems([f"Scene {r['scene']:03}" for r in self.rows]); self.select.blockSignals(False); self.show_row(0)
        self.note.setText('Review every scene. API token usage: '+json.dumps(self.usage)); self.go.setEnabled(True); self.apply.setEnabled(True)
    def failure(self,error):
        self.worker.wait(); self.go.setEnabled(True); self.apply.setEnabled(bool(self.rows)); self.note.setText('Request failed. No automatic retry.'); QMessageBox.warning(self,'Director failed',error)
    def save_row(self):
        if 0<=self.index<len(self.rows): self.rows[self.index]['image_prompt']=self.prompt.toPlainText().strip()
    def show_row(self,index):
        self.save_row(); self.index=index
        if 0<=index<len(self.rows):
            r=self.rows[index]; self.details.setPlainText('\n'.join(f'{k}: {v}' for k,v in r.items() if k!='image_prompt')); self.prompt.setPlainText(r['image_prompt'])
    def approve(self):
        self.save_row()
        try: validate(self.plan,[s['scene'] for s in self.scenes])
        except ValueError as e: QMessageBox.warning(self,'Invalid plan',str(e)); return
        if QMessageBox.question(self,'Apply all prompts','Replace all scene prompts? Existing images and final selections will remain.')==QMessageBox.Yes: self.accept()
    def reject(self):
        if not (self.worker and self.worker.isRunning()): super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning(): event.ignore()
        else: super().closeEvent(event)
