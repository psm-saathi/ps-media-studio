import json
import os
import shutil
import sys
import uuid
from pathlib import Path
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QFormLayout, QLabel, QPushButton, QListWidget, QLineEdit,
    QTextEdit, QFileDialog, QMessageBox, QSplitter, QInputDialog)

ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'PSMediaStudio' / 'characters'
FIELDS = ('name', 'age', 'gender', 'culture', 'appearance', 'clothing', 'personality')

class CharacterLibrary(QMainWindow):
    def __init__(self):
        super().__init__()
        ROOT.mkdir(parents=True, exist_ok=True)
        self.current = None
        self.setWindowTitle('PS Media Studio | Character Library v0.5.1')
        self.resize(1150, 800)
        icon = Path(__file__).resolve().parents[2] / 'assets/branding/ps-media-studio-app-icon.ico'
        if icon.exists(): self.setWindowIcon(QIcon(str(icon)))
        base = QWidget(); self.setCentralWidget(base); layout = QVBoxLayout(base)
        title = QLabel('PS MEDIA STUDIO | CHARACTER LIBRARY'); title.setStyleSheet('font-size:24px;font-weight:bold;color:#e8bd50'); layout.addWidget(title)
        layout.addWidget(QLabel('Create with Purpose. Communicate with Creativity. Serve with Love.'))
        split = QSplitter(); layout.addWidget(split, 1)
        left = QWidget(); ll = QVBoxLayout(left); self.items = QListWidget(); ll.addWidget(self.items)
        for label, fn in [('New character', self.new), ('Import profile', self.import_profile), ('Duplicate', self.duplicate), ('Delete', self.delete)]:
            b = QPushButton(label); b.clicked.connect(fn); ll.addWidget(b)
        split.addWidget(left)
        right = QWidget(); rl = QVBoxLayout(right); form = QFormLayout(); rl.addLayout(form)
        self.fields = {}
        for key in FIELDS:
            w = QLineEdit(); self.fields[key] = w; form.addRow(key.title(), w)
        self.refs = QListWidget(); self.refs.setMaximumHeight(160); self.refs.setIconSize(QSize(64,64)); rl.addWidget(QLabel('Reference images')); rl.addWidget(self.refs)
        self.preview = QLabel('Select a reference image'); self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumHeight(150); rl.addWidget(self.preview, 1)
        self.refs.currentTextChanged.connect(self.show_image)
        buttons = QHBoxLayout(); rl.addLayout(buttons)
        for label, fn in [('Add images', self.add_images), ('Remove reference', self.remove_image), ('Generate prompt', self.generate), ('Copy prompt', self.copy_prompt), ('Save', self.save), ('Export profile', self.export_profile)]:
            b = QPushButton(label); b.clicked.connect(fn); buttons.addWidget(b)
        self.prompt = QTextEdit(); self.prompt.setPlaceholderText('Reusable character prompt'); self.prompt.setMaximumHeight(110); rl.addWidget(self.prompt)
        split.addWidget(right); split.setSizes([240, 900]); self.items.itemClicked.connect(lambda item: self.load(item.data(Qt.UserRole)))
        self.setStyleSheet('QWidget{background:#111b28;color:#e8edf5;font-size:14px} QLineEdit,QTextEdit,QListWidget{background:#1b2939;border:1px solid #34465a;border-radius:5px;padding:5px} QPushButton{background:#d4a72c;color:#111b28;font-weight:bold;padding:9px;border-radius:5px} QPushButton:hover{background:#efc75b}')
        self.refresh()
    def error(self, e): QMessageBox.warning(self, 'Character Library', str(e))
    def refresh(self):
        self.items.clear()
        for p in sorted(ROOT.glob('*/profile.json')):
            try:
                d=json.loads(p.read_text(encoding='utf-8')); self.items.addItem(d['name']); self.items.item(self.items.count()-1).setData(Qt.UserRole,p.parent.name)
            except Exception: continue
    def data(self):
        return {**{k:w.text().strip() for k,w in self.fields.items()}, 'id':self.current, 'prompt':self.prompt.toPlainText(), 'images':[self.refs.item(i).text() for i in range(self.refs.count())]}
    def save(self):
        if not self.current: self.error('Create or select a character first.'); return False
        d=self.data()
        if not d['name']: self.error('Enter a character name.'); return False
        try:
            p=ROOT/self.current/'profile.json'; tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p); self.refresh(); self.statusBar().showMessage('Character saved',4000); return True
        except Exception as e: self.error(e); return False
    def confirm(self):
        if not self.current: return True
        p=ROOT/self.current/'profile.json'
        try:
            if p.exists() and json.loads(p.read_text(encoding='utf-8'))==self.data(): return True
        except Exception: pass
        choice=QMessageBox.question(self,'Unsaved changes','Save current character before continuing?',QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel)
        return self.save() if choice==QMessageBox.Save else choice==QMessageBox.Discard
    def load(self, ident, check=True):
        if check and not self.confirm(): return
        try:
            d=json.loads((ROOT/ident/'profile.json').read_text(encoding='utf-8')); self.current=ident
            for k,w in self.fields.items(): w.setText(str(d.get(k,'')))
            self.prompt.setPlainText(d.get('prompt','')); self.refs.clear(); self.refs.addItems(d.get('images',[])); self.preview.clear(); self.refresh_thumbnails()
        except Exception as e: self.error(e)
    def create(self,d):
        ident=uuid.uuid4().hex; p=ROOT/ident; (p/'images').mkdir(parents=True); d=dict(d,id=ident); (p/'profile.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8'); return ident
    def new(self):
        if not self.confirm(): return
        name,ok=QInputDialog.getText(self,'New character','Character name:')
        if ok and name.strip():
            try: ident=self.create({'name':name.strip(),'images':[],'prompt':'',**{k:'' for k in FIELDS if k!='name'}}); self.refresh(); self.load(ident,False)
            except Exception as e: self.error(e)
    def add_images(self):
        if not self.current: self.error('Create a character first.'); return
        paths,_=QFileDialog.getOpenFileNames(self,'Reference images','','Images (*.png *.jpg *.jpeg *.webp *.bmp)')
        for value in paths:
            try:
                p=Path(value)
                if QPixmap(str(p)).isNull(): raise ValueError('Invalid image: '+p.name)
                name=uuid.uuid4().hex[:8]+'_'+p.name; shutil.copy2(p,ROOT/self.current/'images'/name); self.refs.addItem(name); self.refresh_thumbnails()
            except Exception as e: self.error(e)
    def refresh_thumbnails(self):
        for i in range(self.refs.count()):
            item=self.refs.item(i); pix=QPixmap(str(ROOT/self.current/'images'/Path(item.text()).name))
            if not pix.isNull(): item.setIcon(QIcon(pix))
        if self.refs.count(): self.refs.setCurrentRow(0)
    def show_image(self,name):
        if not self.current or not name: self.preview.clear(); return
        pix=QPixmap(str(ROOT/self.current/'images'/Path(name).name)); self.preview.setPixmap(pix.scaled(480,180,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def remove_image(self):
        row=self.refs.currentRow()
        if row>=0: self.refs.takeItem(row)
    def generate(self):
        self.prompt.setPlainText('; '.join(f'{k}: {w.text().strip()}' for k,w in self.fields.items() if w.text().strip())+'; preserve facial features, hairstyle and clothing continuity across scenes.')
    def copy_prompt(self): QApplication.clipboard().setText(self.prompt.toPlainText())
    def duplicate(self):
        if not self.current or not self.save(): return
        try:
            d=self.data(); d['name']+=' (copy)'; ident=self.create(d); shutil.copytree(ROOT/self.current/'images',ROOT/ident/'images',dirs_exist_ok=True); self.refresh(); self.load(ident,False)
        except Exception as e: self.error(e)
    def delete(self):
        if not self.current: return
        if QMessageBox.question(self,'Delete character','Permanently delete this local character and its copied images?')!=QMessageBox.Yes: return
        try:
            shutil.rmtree(ROOT/self.current); self.current=None; self.refs.clear(); self.preview.clear(); self.prompt.clear()
            for w in self.fields.values(): w.clear()
            self.refresh()
        except Exception as e: self.error(e)
    def export_profile(self):
        if not self.save(): return
        folder=QFileDialog.getExistingDirectory(self,'Export to folder')
        if not folder: return
        try:
            dest=Path(folder)/('character_'+self.current); shutil.copytree(ROOT/self.current,dest); self.statusBar().showMessage('Exported to '+str(dest),6000)
        except Exception as e: self.error(e)
    def import_profile(self):
        if not self.confirm(): return
        value,_=QFileDialog.getOpenFileName(self,'Import exported profile','','JSON (*.json)')
        if not value: return
        try:
            p=Path(value); raw=json.loads(p.read_text(encoding='utf-8')); d={k:str(raw.get(k,'')) for k in FIELDS}; d['prompt']=str(raw.get('prompt','')); d['images']=[]
            if not d['name'].strip(): raise ValueError('Missing character name')
            ident=self.create(d)
            for name in raw.get('images',[]):
                if not isinstance(name,str) or Path(name).name!=name: continue
                src=p.parent/'images'/name
                if src.is_file() and not QPixmap(str(src)).isNull(): shutil.copy2(src,ROOT/ident/'images'/name); d['images'].append(name)
            d['id']=ident; (ROOT/ident/'profile.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8'); self.refresh(); self.load(ident,False)
        except Exception as e: self.error(e)
    def closeEvent(self,event):
        if self.confirm(): event.accept()
        else: event.ignore()

if __name__=='__main__':
    app=QApplication(sys.argv); window=CharacterLibrary(); window.show(); sys.exit(app.exec())
