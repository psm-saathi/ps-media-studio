"""PS Media Studio local project manager v0.3.1."""
import json
import shutil
import sys
import uuid
from pathlib import Path
from datetime import datetime, timezone
from PySide6.QtCore import QTimer, QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit, QComboBox, QTextEdit, QPushButton, QFileDialog, QMessageBox, QDialog, QListWidget, QListWidgetItem, QDialogButtonBox)
from character_library import ROOT, FIELDS

FOLDERS = ('audio','lyrics','storyboard','characters','images','videos','timeline','exports','backups')
FORMATS = {'YouTube 16:9': [(1280,720),(1920,1080),(3840,2160)], 'Shorts / Reels 9:16': [(720,1280),(1080,1920),(2160,3840)], 'Square 1:1': [(720,720),(1080,1080),(2160,2160)]}

def write_json(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)

class ProjectManager(QMainWindow):
    def __init__(self, context=None):
        super().__init__()
        self.context = context
        self.path = None
        self.data = {}
        self.dirty = False
        self.settings = QSettings('PS Media', 'Project Manager')
        self.setWindowTitle('PS Media Studio | Project Manager v0.3.1')
        icon = Path(__file__).resolve().parents[2] / 'assets/branding/ps-media-studio-app-icon.ico'
        if icon.exists(): self.setWindowIcon(QIcon(str(icon)))
        self.resize(1000, 760)
        root = QWidget(); self.setCentralWidget(root)
        layout = QVBoxLayout(root); layout.setContentsMargins(28,24,28,24)
        title = QLabel('PS MEDIA STUDIO | PROJECT MANAGER'); title.setObjectName('title'); layout.addWidget(title)
        layout.addWidget(QLabel('Create with Purpose. Communicate with Creativity. Serve with Love.'))
        bar = QHBoxLayout(); layout.addLayout(bar)
        for label, fn in [('New',self.new),('Open',self.open),('Save',self.save),('Duplicate',self.duplicate),('Recover',self.recover)]:
            b = QPushButton(label); b.clicked.connect(fn); bar.addWidget(b)
        self.recent = QComboBox(); layout.addWidget(self.recent); self.refresh_recent(); self.recent.activated.connect(self.open_recent)
        self.location = QLabel('No project open'); self.location.setWordWrap(True); layout.addWidget(self.location)
        self.editor = QWidget(); layout.addWidget(self.editor,1); form = QFormLayout(self.editor)
        self.name = QLineEdit(); self.artist = QLineEdit(); self.language = QComboBox(); self.language.setEditable(True); self.language.addItems(['English','Odia','Tamil','Hindi','Telugu','Other'])
        self.format = QComboBox(); self.format.addItems(FORMATS); self.resolution = QComboBox(); self.format.currentTextChanged.connect(self.update_resolution); self.update_resolution()
        for label, widget in [('Song / project title',self.name),('Artist',self.artist),('Language',self.language),('Video format',self.format),('Resolution',self.resolution)]: form.addRow(label,widget)
        self.audio = QLabel('No audio'); self.audio.setWordWrap(True); b = QPushButton('Import MP3 / WAV'); b.clicked.connect(self.import_audio); form.addRow(b,self.audio)
        self.cast = QLabel("No characters assigned"); self.cast.setWordWrap(True); self.cast.setTextFormat(Qt.PlainText)
        b = QPushButton("Select characters"); b.clicked.connect(self.select_characters); form.addRow(b,self.cast)
        self.lyrics = QTextEdit(); self.lyrics.setPlaceholderText('Enter song lyrics in any language'); form.addRow('Lyrics',self.lyrics)
        for signal in [self.name.textChanged,self.artist.textChanged,self.language.currentTextChanged,self.format.currentTextChanged,self.resolution.currentTextChanged,self.lyrics.textChanged]: signal.connect(self.changed)
        self.editor.setEnabled(False)
        self.timer = QTimer(self); self.timer.timeout.connect(self.autosave); self.timer.start(30000)
        self.setStyleSheet('QWidget{background:#111927;color:#e3ebf5;font-size:15px} QLabel#title{color:#e7b83f;font-size:25px;font-weight:bold} QLineEdit,QComboBox,QTextEdit{background:#1b2738;border:1px solid #405064;border-radius:5px;padding:7px} QPushButton{background:#d4a72c;color:#111927;padding:10px;border-radius:5px;font-weight:bold} QPushButton:disabled{background:#344254;color:#aab5c4}')
    def error(self,e): QMessageBox.critical(self,'Project Manager',str(e))
    def changed(self,*args): self.dirty = True
    def update_resolution(self,*args):
        self.resolution.clear(); self.resolution.addItems([f'{w} x {h}' for w,h in FORMATS[self.format.currentText()]])
        self.resolution.setCurrentIndex(1)
    def confirm(self):
        if not self.dirty: return True
        result = QMessageBox.question(self,'Unsaved changes','Save changes before continuing?', QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        return self.save() if result == QMessageBox.StandardButton.Save else result == QMessageBox.StandardButton.Discard
    def destination(self):
        value,_ = QFileDialog.getSaveFileName(self,'Choose a NEW project folder name',str(Path.home()/'My_Gospel_Song'),'Project folder (*)')
        if not value: return None
        p = Path(value)
        if p.exists(): raise ValueError('Choose a new folder name that does not already exist.')
        return p
    def new(self):
        if not self.confirm(): return
        try:
            p = self.destination()
            if not p: return
            p.mkdir(parents=True)
            for folder in FOLDERS: (p/folder).mkdir()
            data = dict(schema_version=1,id=str(uuid.uuid4()),title=p.name,artist='',language='Odia',format='YouTube 16:9',resolution='1920 x 1080',audio='',lyrics='')
            write_json(p/'project.psms',data); self.load(p/'project.psms')
        except Exception as e: self.error(e)
    def open(self):
        if not self.confirm(): return
        value,_ = QFileDialog.getOpenFileName(self,'Open project','','PS Media project (*.psms)')
        if value: self.try_load(Path(value))
    def try_load(self,p):
        try: self.load(p)
        except Exception as e: self.error(e)
    def load(self,p):
        data = json.loads(p.read_text(encoding='utf-8'))
        if data.get('schema_version') != 1 or data.get('format') not in FORMATS: raise ValueError('Unsupported project format. Older .psms files are not yet supported.')
        self.path=p; self.data=data; self.editor.setEnabled(True); self.location.setText(str(p))
        self.name.setText(data.get('title','')); self.artist.setText(data.get('artist','')); self.language.setCurrentText(data.get('language','Odia')); self.format.setCurrentText(data['format']); self.resolution.setCurrentText(data.get('resolution','1920 x 1080')); self.lyrics.setPlainText(data.get('lyrics','')); self.audio.setText(data.get('audio') or 'No audio'); self.dirty=False
        self.refresh_cast()
        recent=self.settings.value('recent',[],type=list); self.settings.setValue('recent',([str(p)]+[x for x in recent if x!=str(p)])[:10]); self.refresh_recent()
        if self.context: self.context.publish(self.path, self.data)
    def refresh_cast(self):
        self.cast.setText(', '.join(p.get('name','') for p in self.data.get('characters',[]) if isinstance(p,dict)) or 'No characters assigned')
    def select_characters(self):
        if not self.path: return
        dialog=QDialog(self); dialog.setWindowTitle('Assign project characters'); layout=QVBoxLayout(dialog)
        layout.addWidget(QLabel('Select characters, then save the project.'))
        items=QListWidget(); layout.addWidget(items)
        old={p['id']:p for p in self.data.get('characters',[]) if isinstance(p,dict) and 'id' in p}
        profiles=dict(old)
        for file in sorted(ROOT.glob('*/profile.json')):
            try:
                d=json.loads(file.read_text(encoding='utf-8')); ident=file.parent.name
                prompt=d.get('prompt') or '; '.join(f'{k}: {d.get(k, "")}' for k in FIELDS)
                profiles[ident]={'id':ident,'name':d['name'],'prompt':prompt}
            except Exception: continue
        for ident,d in profiles.items():
            item=QListWidgetItem(d['name']); item.setData(Qt.UserRole,ident); item.setFlags(item.flags()|Qt.ItemIsUserCheckable); item.setCheckState(Qt.Checked if ident in old else Qt.Unchecked); items.addItem(item)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        if dialog.exec()==QDialog.Accepted:
            self.data['characters']=[profiles[items.item(i).data(Qt.UserRole)] for i in range(items.count()) if items.item(i).checkState()==Qt.Checked]; self.refresh_cast(); self.dirty=True
    def refresh_recent(self):
        self.recent.clear(); self.recent.addItem('Recent projects...'); self.recent.addItems(self.settings.value('recent',[],type=list))
    def open_recent(self,index):
        if index and self.confirm(): self.try_load(Path(self.recent.itemText(index)))
    def snapshot(self):
        return dict(self.data,title=self.name.text(),artist=self.artist.text(),language=self.language.currentText(),format=self.format.currentText(),resolution=self.resolution.currentText(),lyrics=self.lyrics.toPlainText(),updated=datetime.now(timezone.utc).isoformat())
    def save(self):
        if not self.path: return False
        try:
            data=self.snapshot(); write_json(self.path,data); self.data=data; self.dirty=False
            recovery=self.path.parent/'backups/autosave.json'; recovery.unlink(missing_ok=True)
            if self.context: self.context.publish(self.path, self.data)
            self.statusBar().showMessage('Project saved',5000); return True
        except Exception as e: self.error(e); return False
    def autosave(self):
        if self.path and self.dirty:
            try: write_json(self.path.parent/'backups/autosave.json',self.snapshot()); self.statusBar().showMessage('Recovery snapshot saved',5000)
            except Exception as e: self.statusBar().showMessage(str(e))
    def recover(self):
        if not self.path: return
        try:
            p=self.path.parent/'backups/autosave.json'; data=json.loads(p.read_text(encoding='utf-8'))
            if QMessageBox.question(self,'Recover','Restore last automatic snapshot?') != QMessageBox.StandardButton.Yes: return
            write_json(self.path,data); self.load(self.path); p.unlink(missing_ok=True)
        except FileNotFoundError: self.statusBar().showMessage('No recovery snapshot available',5000)
        except Exception as e: self.error(e)
    def import_audio(self):
        if not self.path: return
        value,_=QFileDialog.getOpenFileName(self,'Import audio','','Audio (*.mp3 *.wav)')
        if not value: return
        try:
            source=Path(value); dest=self.path.parent/'audio'/f'{uuid.uuid4().hex[:8]}_{source.name}'; shutil.copy2(source,dest); self.data['audio']=dest.relative_to(self.path.parent).as_posix(); self.audio.setText(self.data['audio']); self.dirty=True
        except Exception as e: self.error(e)
    def duplicate(self):
        if not self.path or not self.save(): return
        try:
            p=self.destination()
            if not p: return
            if self.path.parent.resolve() in p.resolve().parents: raise ValueError('Choose a folder outside the current project.')
            shutil.copytree(self.path.parent,p); data=dict(self.data,id=str(uuid.uuid4()),title=p.name); write_json(p/'project.psms',data); self.load(p/'project.psms')
        except Exception as e: self.error(e)
    def closeEvent(self,event):
        if self.confirm():
            if self.context and self.dirty and self.path:
                self.load(self.path)
            event.accept()
        else: event.ignore()

if __name__=='__main__':
    app=QApplication(sys.argv); window=ProjectManager(); window.show(); sys.exit(app.exec())
