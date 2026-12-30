"""Review and edit a complete plan before applying any prompts."""
import json
import hashlib
import shutil
from datetime import datetime
from pathlib import Path
from copy import deepcopy
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QLineEdit,QDoubleSpinBox,QPushButton,QLabel,QPlainTextEdit,QMessageBox,QComboBox,QFileDialog,QCheckBox,QScrollArea,QWidget,QGridLayout,QTabWidget,QHBoxLayout)
from ai_director_engine import generate_plan, validate, FIELDS

class Worker(QThread):
    result=Signal(object); failed=Signal(str)
    def __init__(self,args): super().__init__(); self.args=args
    def run(self):
        try: self.result.emit(generate_plan(*self.args))
        except Exception as e: self.failed.emit(str(e))

class AIDirectorDialog(QDialog):
    def __init__(self,project,scenes,character,parent=None, *, root, protected=(), existing=()):
        super().__init__(parent)
        self.setWindowTitle('AI Cinematic Director | v0.6.5 Phase 3.2')
        self.project=project; self.scenes=scenes; self.character=character; self.worker=None; self.plan=None; self.usage={}; self.rows=[]; self.index=-1
        self.saved_snapshot=None
        self.existing=deepcopy(list(existing)); self.protected=set(protected); self.fingerprint=hashlib.sha256(json.dumps(scenes,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        self.path=Path(root)/"storyboard"/"cinematic_plan.json"
        outer=QVBoxLayout(self)
        outer.addWidget(QLabel(f'Plan {len(scenes)} scenes together. No images are generated.'))
        self.tabs=QTabWidget(); outer.addWidget(self.tabs,1)
        review=QWidget(); l=QVBoxLayout(review); self.tabs.addTab(review,'Scene review')
        settings=QWidget(); f=QFormLayout(settings); self.tabs.addTab(settings,'AI settings / budget')
        self.model=QLineEdit('gpt-6.3-astra'); f.addRow('Text model ID',self.model)
        self.style=QLineEdit('Cinematic photorealism, culturally authentic'); f.addRow('Visual style',self.style)
        self.bible=QLineEdit(); f.addRow('Bible context (optional)',self.bible)
        self.cost=QDoubleSpinBox(); self.cost.setRange(0,1000); self.cost.setDecimals(2); f.addRow('Estimated INR for whole plan',self.cost)
        self.limit=QDoubleSpinBox(); self.limit.setRange(1,100000); self.limit.setValue(750); f.addRow('Shared monthly estimated INR limit',self.limit)
        warning=QLabel('Enter current estimated cost including taxes. Failed requests reserve estimated cost. Lyrics and character descriptions are sent to OpenAI.'); warning.setWordWrap(True); f.addRow(warning)
        self.go=QPushButton('Generate full-song plan (paid)'); self.go.clicked.connect(self.start); f.addRow(self.go)
        self.story=QPlainTextEdit(); self.story.setReadOnly(True); self.story.setMaximumHeight(100); l.addWidget(QLabel('Story and continuity')); l.addWidget(self.story)
        nav=QHBoxLayout(); l.addLayout(nav)
        self.search=QLineEdit(); self.search.setPlaceholderText('Find scene number or prompt text'); nav.addWidget(self.search,2)
        find=QPushButton('Find next'); find.clicked.connect(self.find_scene); nav.addWidget(find); self.search.returnPressed.connect(self.find_scene)
        self.select=QComboBox(); self.select.currentIndexChanged.connect(self.show_row); nav.addWidget(self.select,1)
        self.details=QPlainTextEdit(); self.details.setReadOnly(True); self.details.setMaximumHeight(95); l.addWidget(self.details)
        editors=QTabWidget(); l.addWidget(editors,1)
        self.prompt=QPlainTextEdit(); editors.addTab(self.prompt,'Image prompt')
        self.motion=QPlainTextEdit(); editors.addTab(self.motion,'Motion prompt')
        self.motion_key=next((k for k in FIELDS if k in ('motion_prompt','video_prompt','motion')),None)
        self.motion.setEnabled(bool(self.motion_key)); self.motion.setPlaceholderText('Motion field is not supported by the current engine.' if not self.motion_key else 'Describe camera and subject movement.')
        self.keep=QCheckBox('Protect scenes with final images'); self.keep.setChecked(True); outer.addWidget(self.keep)
        self.note=QLabel('Load or recover an existing plan for free.'); self.note.setWordWrap(True); outer.addWidget(self.note)
        toolbar=QGridLayout(); outer.addLayout(toolbar)
        for i,(attr,label,callback) in enumerate((('save','Save draft',self.save_draft),('load','Reload draft',self.load_draft),('recover','Recover prompts (free)',self.recover_plan),('export','Export JSON',self.export_plan),('import_button','Import JSON',self.import_plan))):
            button=QPushButton(label); setattr(self,attr,button); button.clicked.connect(callback); toolbar.addWidget(button,i//3,i%3)
        self.apply=QPushButton('Approve and apply all scene prompts'); self.apply.setEnabled(False); self.apply.clicked.connect(self.approve); outer.addWidget(self.apply)
        cancel=QPushButton('Cancel'); cancel.clicked.connect(self.reject); outer.addWidget(cancel)
        area=self.screen().availableGeometry(); self.resize(min(1100,area.width()-40),min(850,area.height()-80))
        if self.path.exists(): self.load_draft()

    def snapshot(self):
        self.save_row()
        return json.dumps(self.plan,sort_keys=True,ensure_ascii=False)

    def dirty(self):
        return self.plan is not None and self.snapshot()!=self.saved_snapshot

    def find_scene(self):
        if self.busy(): return
        self.save_row(); q=self.search.text().strip().casefold()
        if not q or not self.rows: return
        for offset in range(1,len(self.rows)+1):
            i=(self.index+offset)%len(self.rows); r=self.rows[i]
            if q in f"scene {r['scene']:03} {r['scene']} {r.get('image_prompt','')}".casefold():
                self.select.setCurrentIndex(i); return
        self.note.setText('No matching scene.')

    def busy(self):
        return bool(self.worker and self.worker.isRunning())
    def write_plan(self,path):
        self.save_row()
        validate(self.plan,[s['scene'] for s in self.scenes])
        payload={'schema_version':1,'fingerprint':self.fingerprint,'plan':self.plan,'usage':self.usage}
        path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
        if path.resolve()==self.path.resolve() and path.is_file():
            backup=path.parent/'cinematic_backups'; backup.mkdir(exist_ok=True)
            shutil.copy2(path,backup/('cinematic_plan_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json'))
        tmp=path.with_name(path.name+'.tmp'); tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(path)
        if path.resolve()==self.path.resolve(): self.saved_snapshot=self.snapshot()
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
        self.saved_snapshot=self.snapshot() if Path(path).resolve()==self.path.resolve() else None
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
        if self.dirty() and QMessageBox.question(self,'Replace draft','Discard unsaved edits if generation succeeds?')!=QMessageBox.Yes: return
        if self.cost.value()<=0: QMessageBox.warning(self,'Cost required','Enter an estimated cost first.'); return
        if QMessageBox.question(self,'Paid request',f'Send song and character descriptions to OpenAI? Estimated INR {self.cost.value():.2f}. No automatic retry.')!=QMessageBox.Yes: return
        self.go.setEnabled(False); self.apply.setEnabled(False); self.prompt.setReadOnly(True); self.motion.setReadOnly(True); self.select.setEnabled(False); self.search.setEnabled(False); self.note.setText('Planning full song. Please wait...')
        self.worker=Worker((self.project,self.scenes,self.character,self.model.text(),self.cost.value(),self.limit.value(),self.style.text(),self.bible.text()))
        self.worker.result.connect(self.success); self.worker.failed.connect(self.failure); self.worker.start()
    def success(self,result):
        self.worker.wait(); self.prompt.setReadOnly(False); self.motion.setReadOnly(False); self.select.setEnabled(True); self.search.setEnabled(True); self.display_plan(*result); self.save_draft()
        self.note.setText(self.note.text()+" | API token usage: "+json.dumps(self.usage))
    def display_plan(self,plan,usage):
        self.saved_snapshot=None; self.plan=plan; self.usage=usage; self.rows=self.plan['scenes']; self.index=-1
        self.story.setPlainText(self.plan['story']+'\n\nContinuity: '+self.plan['continuity'])
        self.select.blockSignals(True); self.select.clear(); self.select.addItems([f"Scene {r['scene']:03}" for r in self.rows]); self.select.setCurrentIndex(0); self.select.blockSignals(False); self.show_row(0); self.tabs.setCurrentIndex(0)
        self.note.setText('Review every scene. API token usage: '+json.dumps(self.usage)); self.go.setEnabled(True); self.apply.setEnabled(True)
    def failure(self,error):
        self.worker.wait(); self.prompt.setReadOnly(False); self.motion.setReadOnly(False); self.select.setEnabled(True); self.search.setEnabled(True); self.go.setEnabled(True); self.apply.setEnabled(bool(self.rows)); self.note.setText('Request failed. No automatic retry.'); QMessageBox.warning(self,'Director failed',error)
    def save_row(self):
        if 0<=self.index<len(self.rows):
            self.rows[self.index]['image_prompt']=self.prompt.toPlainText().strip()
            if self.motion_key: self.rows[self.index][self.motion_key]=self.motion.toPlainText().strip()
    def show_row(self,index):
        self.save_row(); self.index=index
        if 0<=index<len(self.rows):
            r=self.rows[index]; self.details.setPlainText('\n'.join(f'{k}: {v}' for k,v in r.items() if k!='image_prompt')); self.prompt.setPlainText(r['image_prompt']); self.motion.setPlainText(str(r.get(self.motion_key,'') or ''))
    def approve(self):
        self.save_row()
        try: validate(self.plan,[s['scene'] for s in self.scenes])
        except ValueError as e: QMessageBox.warning(self,'Invalid plan',str(e)); return
        if QMessageBox.question(self,'Apply prompts','Apply plan to eligible scenes? Existing images and final selections will remain.')==QMessageBox.Yes:
            try: self.write_plan(self.path)
            except Exception as e: QMessageBox.warning(self,'Save failed',str(e)); return
            self.accept()
    def reject(self):
        if self.busy(): return
        if self.dirty():
            answer=QMessageBox.question(self,'Unsaved draft','Save changes before closing?',QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
            if answer==QMessageBox.Cancel: return
            if answer==QMessageBox.Save:
                try: self.write_plan(self.path)
                except Exception as e: QMessageBox.warning(self,'Save failed',str(e)); return
        super().reject()
    def closeEvent(self,event):
        event.ignore()
        self.reject()
