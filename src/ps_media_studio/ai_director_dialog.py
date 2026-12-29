"""Review and edit a complete plan before applying any prompts."""
import json
import hashlib
from pathlib import Path
from copy import deepcopy
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QLineEdit,QDoubleSpinBox,QPushButton,QLabel,QPlainTextEdit,QMessageBox,QComboBox,QFileDialog,QCheckBox,QScrollArea,QWidget)
from ai_director_engine import generate_plan, validate, FIELDS

class Worker(QThread):
    result=Signal(object); failed=Signal(str)
    def __init__(self,args): super().__init__(); self.args=args
    def run(self):
        try: self.result.emit(generate_plan(*self.args))
        except Exception as e: self.failed.emit(str(e))

class AIDirectorDialog(QDialog):
    def __init__(self,project,scenes,character,parent=None, *, root, protected=(), existing=()):
        super().__init__(parent); self.setWindowTitle('AI Cinematic Director | v0.6.5 Phase 3.1'); self.resize(850,780)
        self.project=project; self.scenes=scenes; self.character=character; self.worker=None; self.plan=None; self.usage={}; self.rows=[]; self.index=-1
        self.existing=deepcopy(list(existing)); self.protected=set(protected); self.fingerprint=hashlib.sha256(json.dumps(scenes,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        self.path=Path(root)/"storyboard"/"cinematic_plan.json"
        outer=QVBoxLayout(self); scroll=QScrollArea(); scroll.setWidgetResizable(True); outer.addWidget(scroll,1); content=QWidget(); scroll.setWidget(content); l=QVBoxLayout(content); l.addWidget(QLabel(f'Plan {len(scenes)} scenes together. No images are generated.'))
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
        self.details=QPlainTextEdit(); self.details.setReadOnly(True); self.details.setMinimumHeight(110); l.addWidget(self.details,1)
        l.addWidget(QLabel('Editable image prompt for selected scene'))
        self.prompt=QPlainTextEdit(); self.prompt.setMinimumHeight(140); l.addWidget(self.prompt,1)
        self.keep=QCheckBox('Protect scenes with final images'); self.keep.setChecked(True); l.addWidget(self.keep)
        self.save=QPushButton('Save draft locally'); self.save.clicked.connect(self.save_draft); l.addWidget(self.save)
        self.load=QPushButton('Reload saved draft'); self.load.clicked.connect(self.load_draft); l.addWidget(self.load)
        self.export=QPushButton('Export plan JSON'); self.export.clicked.connect(self.export_plan); l.addWidget(self.export)
        self.import_button=QPushButton('Import plan JSON'); self.import_button.clicked.connect(self.import_plan); l.addWidget(self.import_button)
        self.recover=QPushButton('Recover existing scene prompts (free)'); self.recover.clicked.connect(self.recover_plan); l.addWidget(self.recover)
        self.apply=QPushButton('Approve and apply all scene prompts'); self.apply.setEnabled(False); self.apply.clicked.connect(self.approve); outer.addWidget(self.apply)
        cancel=QPushButton('Cancel'); cancel.clicked.connect(self.reject); outer.addWidget(cancel)
        area=self.screen().availableGeometry(); self.resize(min(850,area.width()-40),min(780,area.height()-80))
        if self.path.exists(): self.load_draft()
    def busy(self):
        return bool(self.worker and self.worker.isRunning())
    def write_plan(self,path):
        self.save_row()
        validate(self.plan,[s['scene'] for s in self.scenes])
        payload={'schema_version':1,'fingerprint':self.fingerprint,'plan':self.plan,'usage':self.usage}
        path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_name(path.name+'.tmp'); tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(path)
    def save_draft(self):
        if self.busy(): return
        try: self.write_plan(self.path); self.note.setText('Draft saved locally. No API charge.')
        except Exception as e: QMessageBox.warning(self,'Save failed',str(e))
    def read_plan(self,path):
        if Path(path).stat().st_size>10*1024*1024: raise ValueError('Plan file too large')
        data=json.loads(Path(path).read_text(encoding='utf-8-sig'))
        if data.get('schema_version')!=1 or data.get('fingerprint')!=self.fingerprint: raise ValueError('Plan belongs to a different storyboard or version.')
        plan=validate(data['plan'],[s['scene'] for s in self.scenes])
        usage=data.get('usage',{})
        if not isinstance(usage,dict): raise ValueError('Invalid usage data')
        self.display_plan(plan,usage)
    def load_draft(self):
        if self.busy(): return
        if not self.path.is_file():
            QMessageBox.information(self,'No saved draft','No saved draft yet. Use Recover existing scene prompts (free).'); return
        if self.plan and QMessageBox.question(self,'Reload','Replace current draft edits?')!=QMessageBox.Yes: return
        try: self.read_plan(self.path); self.note.setText('Saved draft loaded. No API charge.')
        except Exception as e: QMessageBox.warning(self,'Load failed',str(e))
    def recover_plan(self):
        if self.busy(): return
        if self.plan and QMessageBox.question(self,'Recover','Replace current draft edits with existing scene prompts?')!=QMessageBox.Yes: return
        try:
            rows=[]; stories=[]; continuity=[]; missing=[]
            for scene, record in zip(self.scenes,self.existing):
                direction=record.get('ai_direction',{}) or {}
                row={k:direction.get(k,'') for k in FIELDS}
                row['scene']=scene['scene']
                row['image_prompt']=record.get('prompt') or scene.get('image_prompt','')
                if not row['image_prompt'].strip(): missing.append(str(scene['scene']))
                if direction.get('story'): stories.append(direction['story'])
                if direction.get('continuity'): continuity.append(direction['continuity'])
                rows.append(row)
            if len(rows)!=len(self.scenes) or missing: raise ValueError('Missing existing prompts: '+', '.join(missing))
            plan=validate({'story':stories[0] if stories else 'Recovered existing scene prompts; original story unavailable.', 'continuity':continuity[0] if continuity else 'Review continuity manually; original notes unavailable.', 'scenes':rows},[s['scene'] for s in self.scenes])
            self.display_plan(plan,{})
            self.write_plan(self.path)
            self.note.setText('Recovered and saved existing prompts. No API charge. Review missing scene details before applying.')
        except Exception as e: QMessageBox.warning(self,'Recovery failed',str(e))
    def export_plan(self):
        if self.busy(): return
        path,_=QFileDialog.getSaveFileName(self,'Export plan','cinematic_plan.json','JSON (*.json)')
        if path:
            try: self.write_plan(path)
            except Exception as e: QMessageBox.warning(self,'Export failed',str(e))
    def import_plan(self):
        if self.busy(): return
        path,_=QFileDialog.getOpenFileName(self,'Import plan','','JSON (*.json)')
        if path:
            if self.plan and QMessageBox.question(self,'Import','Replace current draft edits?')!=QMessageBox.Yes: return
            try: self.read_plan(path); self.save_draft()
            except Exception as e: QMessageBox.warning(self,'Import failed',str(e))
    def start(self):
        if self.worker and self.worker.isRunning(): return
        if self.cost.value()<=0: QMessageBox.warning(self,'Cost required','Enter an estimated cost first.'); return
        if QMessageBox.question(self,'Paid request',f'Send song and character descriptions to OpenAI? Estimated ₹{self.cost.value():.2f}. No automatic retry.')!=QMessageBox.Yes: return
        self.go.setEnabled(False); self.apply.setEnabled(False); self.prompt.setReadOnly(True); self.note.setText('Planning full song. Please wait...')
        self.worker=Worker((self.project,self.scenes,self.character,self.model.text(),self.cost.value(),self.limit.value(),self.style.text(),self.bible.text()))
        self.worker.result.connect(self.success); self.worker.failed.connect(self.failure); self.worker.start()
    def success(self,result):
        self.worker.wait(); self.prompt.setReadOnly(False); self.display_plan(*result); self.save_draft()
        self.note.setText(self.note.text()+" | API token usage: "+json.dumps(self.usage))
    def display_plan(self,plan,usage):
        self.plan=plan; self.usage=usage; self.rows=self.plan['scenes']; self.index=-1
        self.story.setPlainText(self.plan['story']+'\n\nContinuity: '+self.plan['continuity'])
        self.select.blockSignals(True); self.select.clear(); self.select.addItems([f"Scene {r['scene']:03}" for r in self.rows]); self.select.blockSignals(False); self.show_row(0)
        self.note.setText('Review every scene. API token usage: '+json.dumps(self.usage)); self.go.setEnabled(True); self.apply.setEnabled(True)
    def failure(self,error):
        self.worker.wait(); self.prompt.setReadOnly(False); self.go.setEnabled(True); self.apply.setEnabled(bool(self.rows)); self.note.setText('Request failed. No automatic retry.'); QMessageBox.warning(self,'Director failed',error)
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
        if QMessageBox.question(self,'Apply prompts','Apply plan to eligible scenes? Existing images and final selections will remain.')==QMessageBox.Yes:
            try: self.write_plan(self.path)
            except Exception as e: QMessageBox.warning(self,'Save failed',str(e)); return
            self.accept()
    def reject(self):
        if not (self.worker and self.worker.isRunning()): super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning(): event.ignore()
        else: super().closeEvent(event)
