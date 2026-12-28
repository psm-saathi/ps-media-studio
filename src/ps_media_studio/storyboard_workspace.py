import csv
import json
import math
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QLineEdit, QDoubleSpinBox, QTableWidget, QTableWidgetItem, QMessageBox, QFileDialog, QHeaderView, QPlainTextEdit, QSplitter)
from PySide6.QtCore import Qt
from storyboard_engine import generate, STYLES

FIELDS = ('scene','start','end','section','lyrics','mood','concept','image_prompt','video_prompt')

class StoryboardWorkspace(QMainWindow):
    def __init__(self, context):
        super().__init__()
        self.context = context
        self.key = None
        self.dirty = False
        self.setWindowTitle('PS Media Studio | Storyboard v0.5.1')
        self.resize(1300, 780)
        root = QWidget(); self.setCentralWidget(root); layout = QVBoxLayout(root)
        layout.addWidget(QLabel('STORYBOARD | Estimated scene planner'))
        self.info = QLabel(); self.info.setTextFormat(Qt.TextFormat.PlainText); layout.addWidget(self.info)
        self.cast = QLabel(); self.cast.setWordWrap(True); self.cast.setTextFormat(Qt.PlainText); layout.addWidget(self.cast)
        controls = QHBoxLayout(); layout.addLayout(controls)
        self.style = QComboBox(); self.style.addItems(STYLES); controls.addWidget(self.style)
        self.character = QLineEdit(); self.character.setPlaceholderText('Character identity / clothing (optional)'); controls.addWidget(self.character)
        controls.addWidget(QLabel('Duration (s)'))
        self.duration = QDoubleSpinBox(); self.duration.setRange(0, 86400); self.duration.setDecimals(3); self.duration.setKeyboardTracking(False); self.duration.setMinimumWidth(130); controls.addWidget(self.duration)
        self.table = QTableWidget(0,len(FIELDS)); self.table.setHorizontalHeaderLabels(FIELDS); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive); self.table.setWordWrap(False); self.table.verticalHeader().setDefaultSectionSize(44); layout.addWidget(self.table, 3)
        for c,w in enumerate((65,90,90,120,250,100,250,300,300)): self.table.setColumnWidth(c,w)
        layout.addWidget(QLabel("Selected cell | Full text (editable)"))
        self.detail=QPlainTextEdit(); layout.addWidget(self.detail,1)
        self.table.currentCellChanged.connect(self.show_detail)
        self.detail.textChanged.connect(self.edit_detail)
        self.table.itemChanged.connect(self.mark_dirty)
        self.table.itemChanged.connect(lambda item: self.show_detail(item.row(),item.column()) if item==self.table.currentItem() else None)
        buttons = QHBoxLayout(); layout.addLayout(buttons)
        for name, action in [('Generate scenes',self.build),('Save storyboard',self.save),('Export CSV',self.export)]:
            b=QPushButton(name); b.clicked.connect(action); buttons.addWidget(b)
        layout.addWidget(QLabel('Timings are estimates, not detected lyric timestamps. Edit cells before saving.'))
        self.setStyleSheet('QWidget {background:#111927;color:#e6edf7;font-size:14px;} QPushButton {background:#d5a62e;color:#111927;padding:10px;font-weight:bold;} QHeaderView::section {background:#253449;color:#f2c75c;padding:6px;} QLineEdit,QComboBox,QDoubleSpinBox,QTableWidget {background:#1b2738;}')
        context.changed.connect(self.refresh)
        self.refresh()
    def show_detail(self,r,c,*args):
        item=self.table.item(r,c) if r>=0 and c>=0 else None
        self.detail.blockSignals(True)
        self.detail.setPlainText(item.text() if item else '')
        self.detail.setReadOnly(item is None)
        self.detail.blockSignals(False)
    def edit_detail(self):
        item=self.table.currentItem()
        if item and item.text()!=self.detail.toPlainText():
            self.table.blockSignals(True)
            item.setText(self.detail.toPlainText())
            self.table.blockSignals(False)
            self.dirty=True
    def detected_duration(self):
        try:
            import soundfile as sf
            audio=self.context.audio_path()
            if audio:
                value=float(sf.info(str(audio)).duration)
                if math.isfinite(value) and value>0: return value
        except Exception: pass
        try:
            data=json.loads((self.key.parent/'audio'/'audio_analysis.json').read_text(encoding='utf-8'))
            if data.get('audio')==self.context.data.get('audio'):
                value=float(data['duration'])
                if math.isfinite(value) and value>0: return value
        except Exception: pass
        return 0
    def mark_dirty(self,*args): self.dirty=True
    def target(self): return self.key.parent/'storyboard'/'storyboard.json'
    def refresh(self):
        self.cast.setText("Project cast: " + (", ".join(p.get("name", "") for p in self.context.data.get("characters", []) if isinstance(p,dict)) or "None"))
        path=self.context.path
        self.info.setText(f"Active project: {self.context.data.get('title','None')} | {self.context.data.get('language','')}")
        if path == self.key:
            if path and not self.table.rowCount(): self.duration.setValue(self.detected_duration())
            return
        if self.dirty:
            QMessageBox.warning(self,'Project changed','Unsaved storyboard edits were not saved. Save before switching projects.')
        self.key=path; self.character.clear(); self.fill([]); self.duration.setValue(0)
        if not path: return
        self.duration.setValue(self.detected_duration())
        try:
            saved=json.loads(self.target().read_text(encoding='utf-8')); self.fill(saved['scenes']); self.duration.setValue(self.detected_duration() or saved['duration']); self.style.setCurrentText(saved['style']); self.character.setText(saved.get('character',''))
        except FileNotFoundError: pass
        except Exception as e: QMessageBox.warning(self,'Cannot load storyboard',str(e))
    def fill(self, scenes):
        self.table.blockSignals(True)
        try:
            self.table.setRowCount(len(scenes))
            for r,scene in enumerate(scenes):
                for c,k in enumerate(FIELDS): self.table.setItem(r,c,QTableWidgetItem(str(scene.get(k,''))))
            self.table.clearSelection(); self.table.setCurrentCell(-1,-1)
        finally: self.table.blockSignals(False)
        self.show_detail(-1,-1)
        self.dirty=False
    def build(self):
        if not self.key: return QMessageBox.warning(self,'No project','Open a saved project first.')
        detected=self.detected_duration()
        if detected and abs(detected-self.duration.value())>1:
            if QMessageBox.question(self,'Duration mismatch',f'Audio duration is {detected:.3f} seconds. Use detected duration?')==QMessageBox.StandardButton.Yes: self.duration.setValue(detected)
            else: return
        if self.table.rowCount() and QMessageBox.question(self,'Replace scenes','Replace the current storyboard?') != QMessageBox.StandardButton.Yes: return
        try:
            self.fill(generate(self.context.data.get('lyrics',''),self.duration.value(),self.style.currentText(),"\n".join(filter(None,[self.context.character_prompt(),self.character.text()])),self.context.data.get('language',''),self.context.data.get('format',''))); self.dirty=True
        except Exception as e: QMessageBox.warning(self,'Cannot generate',str(e))
    def rows(self):
        if not self.key or not self.table.rowCount(): raise ValueError('Generate scenes first.')
        rows=[]; previous=0
        for r in range(self.table.rowCount()):
            d={k:self.table.item(r,c).text() for c,k in enumerate(FIELDS)}
            d['scene']=r+1; d['start']=float(d['start']); d['end']=float(d['end'])
            if not all(math.isfinite(d[k]) for k in ('start','end')) or d['start']<previous or d['end']<=d['start'] or d['end']>self.duration.value()+0.001: raise ValueError(f'Invalid timing in scene {r+1}')
            previous=d['end']; rows.append(d)
        return rows
    def save(self):
        try:
            payload=dict(schema_version=1,timing='estimated',duration=self.duration.value(),style=self.style.currentText(),character=self.character.text(),scenes=self.rows())
            p=self.target(); p.parent.mkdir(exist_ok=True); tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p); self.dirty=False; self.statusBar().showMessage('Storyboard saved',5000); return True
        except Exception as e: QMessageBox.warning(self,'Cannot save',str(e)); return False
    def export(self):
        try:
            rows=self.rows(); path,_=QFileDialog.getSaveFileName(self,'Export storyboard',str(self.key.parent/'storyboard.csv'),'CSV (*.csv)')
            if path:
                with open(path,'w',encoding='utf-8-sig',newline='') as f:
                    w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
        except Exception as e: QMessageBox.warning(self,'Cannot export',str(e))
    def closeEvent(self,event):
        if self.dirty:
            answer=QMessageBox.question(self,'Unsaved storyboard','Save storyboard before closing?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No|QMessageBox.StandardButton.Cancel)
            if answer==QMessageBox.StandardButton.Cancel or (answer==QMessageBox.StandardButton.Yes and not self.save()): event.ignore(); return
        event.accept()
