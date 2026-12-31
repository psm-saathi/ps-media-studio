"""Phase 1: project-local character shot planning and reference management."""
import json, math, shutil, uuid
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QLineEdit,QPlainTextEdit,QDoubleSpinBox,QComboBox,QPushButton,QFileDialog,QMessageBox,QListWidget,QScrollArea,QWidget)

class AnimationWorkspace(QDialog):
    def __init__(self, context, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Character Animation | v0.6.9 Phase 1')
        self.resize(900,720)
        if not context.path:
            raise ValueError('Open or save a project first.')
        self.root=Path(context.path).parent/'animation'
        self.root.mkdir(exist_ok=True)
        self.file=self.root/'shots.json'
        self.shots=[]; self.reference=None
        outer=QVBoxLayout(self); scroll=QScrollArea(); scroll.setWidgetResizable(True); outer.addWidget(scroll)
        body=QWidget(); scroll.setWidget(body); layout=QVBoxLayout(body)
        layout.addWidget(QLabel('CHARACTER SHOT PLANNER | Offline | No AI rendering yet'))
        self.list=QListWidget(); layout.addWidget(self.list)
        form=QFormLayout(); layout.addLayout(form)
        self.name=QLineEdit(); self.scene=QLineEdit(); self.prompt=QPlainTextEdit(); self.prompt.setMaximumHeight(110)
        self.duration=QDoubleSpinBox(); self.duration.setRange(0.5,60); self.duration.setValue(5)
        self.expression=QComboBox(); self.expression.addItems(['Neutral','Joyful','Prayerful','Sad','Determined','Custom'])
        for label,w in [('Character',self.name),('Scene ID',self.scene),('Duration (seconds)',self.duration),('Expression',self.expression),('Motion / dialogue instructions',self.prompt)]: form.addRow(label,w)
        self.preview=QLabel('No reference selected'); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); layout.addWidget(self.preview)
        for label,fn in [('Choose reference image',self.choose),('Add shot',self.add),('Update selected shot',self.update),('Remove selected shot',self.remove),('Save shot plan',self.save),('Reload saved plan',self.reload)]:
            b=QPushButton(label); b.clicked.connect(fn); layout.addWidget(b)
        self.status=QLabel(); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.list.currentRowChanged.connect(self.select)
        self.reload()
    def show_ref(self):
        pix=QPixmap(str(self.reference)) if self.reference else QPixmap()
        if pix.isNull(): self.preview.clear(); self.preview.setText('No valid reference selected')
        else: self.preview.setPixmap(pix.scaled(420,240,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    def choose(self):
        p,_=QFileDialog.getOpenFileName(self,'Choose character reference','','Images (*.png *.jpg *.jpeg *.webp)')
        if not p: return
        if QPixmap(p).isNull(): QMessageBox.warning(self,'Reference','Invalid image'); return
        try:
            dest=self.root/'references'; dest.mkdir(exist_ok=True)
            self.reference=dest/(uuid.uuid4().hex+Path(p).suffix.lower()); shutil.copy2(p,self.reference); self.show_ref()
        except OSError as e: QMessageBox.warning(self,'Reference',str(e))
    def record(self):
        if not self.name.text().strip() or not self.scene.text().strip() or not self.reference or not self.reference.is_file(): raise ValueError('Character, scene ID and valid reference are required.')
        return dict(character=self.name.text().strip(),scene=self.scene.text().strip(),duration=self.duration.value(),expression=self.expression.currentText(),instructions=self.prompt.toPlainText(),reference=self.reference.relative_to(self.root).as_posix())
    def refresh(self,index=-1):
        self.list.blockSignals(True); self.list.clear()
        for s in self.shots: self.list.addItem(f"{s['scene']} | {s['character']} | {s['duration']} s | {s['expression']}")
        self.list.setCurrentRow(index); self.list.blockSignals(False)
    def add(self):
        try: self.shots.append(self.record()); self.refresh(len(self.shots)-1); self.status.setText('Shot added. Save shot plan to keep changes.')
        except Exception as e: QMessageBox.warning(self,'Shot',str(e))
    def update(self):
        i=self.list.currentRow()
        if i<0: return
        try: self.shots[i]=self.record(); self.refresh(i); self.status.setText('Shot updated. Save shot plan.')
        except Exception as e: QMessageBox.warning(self,'Shot',str(e))
    def remove(self):
        i=self.list.currentRow()
        if i>=0 and QMessageBox.question(self,'Remove shot','Remove selected shot from plan?')==QMessageBox.StandardButton.Yes:
            self.shots.pop(i); self.refresh(); self.status.setText('Shot removed. Reference file retained. Save shot plan.')
    def select(self,i):
        if not 0<=i<len(self.shots): return
        s=self.shots[i]; self.name.setText(s['character']); self.scene.setText(s['scene']); self.duration.setValue(s['duration']); self.expression.setCurrentText(s['expression']); self.prompt.setPlainText(s['instructions']); self.reference=self.root/s['reference']; self.show_ref()
    def save(self):
        try:
            temp=self.file.with_suffix('.tmp'); temp.write_text(json.dumps({'version':1,'shots':self.shots},ensure_ascii=False,indent=2),encoding='utf-8'); temp.replace(self.file); self.status.setText('Saved: '+str(self.file))
        except Exception as e: QMessageBox.warning(self,'Save',str(e))
    def reload(self):
        if not self.file.exists(): return
        try:
            data=json.loads(self.file.read_text(encoding='utf-8')); rows=data['shots']
            if not isinstance(rows,list): raise ValueError('Invalid shot list')
            for s in rows:
                for k in ('character','scene','expression','instructions','reference'):
                    if not isinstance(s[k],str): raise ValueError('Invalid shot field')
                if not 0.5<=float(s['duration'])<=60 or not (self.root/s['reference']).resolve().is_relative_to(self.root.resolve()): raise ValueError('Invalid shot duration or reference')
                s['duration']=float(s['duration'])
            self.shots=rows; self.refresh(); self.status.setText('Loaded saved shot plan.')
        except Exception as e: QMessageBox.warning(self,'Reload',str(e))
