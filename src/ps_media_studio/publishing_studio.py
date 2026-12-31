from pathlib import Path
import json
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage,QPainter,QFont,QColor
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,QPlainTextEdit,QPushButton,QLabel,QFileDialog,QMessageBox,QScrollArea,QWidget,QCheckBox,QApplication,QComboBox,QFontDialog,QColorDialog)
from publishing_advanced import timeline_chapters,write_profile,history
from batch_delivery import BatchDelivery
from publishing_engine import generate,chapters,save_package

class PublishingStudio(QDialog):
    def __init__(self,context,parent=None):
        super().__init__(parent); self.context=context; self.setWindowTitle('PS Media Studio | Publishing Phase 6.3.1'); self.resize(900,750)
        outer=QVBoxLayout(self); scroll=QScrollArea(); scroll.setWidgetResizable(True); outer.addWidget(scroll); body=QWidget(); scroll.setWidget(body); layout=QVBoxLayout(body); form=QFormLayout(); layout.addLayout(form)
        self.fields={}; self.font=QFont("Segoe UI",42,QFont.Weight.Bold); self.colour=QColor("white")
        for key,label,value,multi in [('song','Song title',str(context.data.get('title') or ''),False),('language','Language',str(context.data.get('language') or 'Odia'),False),('channel','Channel','PS Media : Saathi',False),('summary','Song message / translated description','',True),('keywords','Keywords (comma separated)','',False),('credits','Credits and rights / AI disclosure notes','',True),('chapters','Chapters (00:00 Intro)','',True),('title','YouTube title','',False),('description','YouTube description','',True),('tags','Tags','',False),('hashtags','Hashtags','',False),('social','Social post','',True),('thumbnail_text','Thumbnail headline','',False)]:
            w=QPlainTextEdit() if multi else QLineEdit(); (w.setPlainText if multi else w.setText)(value); self.fields[key]=w; form.addRow(label,w)
            if multi: w.setFixedHeight(85)
        self.checks=[]
        for label in ['Video reviewed','Lyrics and credits checked','Music and image rights checked','AI disclosure reviewed','Thumbnail and metadata reviewed']:
            c=QCheckBox(label); self.checks.append(c); layout.addWidget(c)
        for label,fn in [('Generate editable SEO draft',self.make),('Validate and copy YouTube text',self.copy),('Save publishing package',self.save),('Reload metadata JSON',self.load),('Create thumbnail from image',self.thumbnail)]:
            b=QPushButton(label); b.clicked.connect(fn); layout.addWidget(b)
        for label,fn in [('Generate chapters from saved timeline',self.auto_chapters),('Save channel profile',self.save_profile),('Load channel profile',self.load_profile),('Thumbnail font',self.choose_font),('Thumbnail colour',self.choose_colour),('Publishing history',self.show_history),('Batch delivery queue',self.batch)]:
            b=QPushButton(label); b.clicked.connect(fn); layout.addWidget(b)
        self.template=QComboBox(); self.template.addItems(['Bottom band','Top band','Center band']); form.addRow('Thumbnail template',self.template)
        self.status=QLabel('Offline drafts. Review before publishing.'); self.status.setWordWrap(True); layout.addWidget(self.status)
    def get(self,k):
        w=self.fields[k]; return w.toPlainText() if isinstance(w,QPlainTextEdit) else w.text()
    def put(self,k,v):
        w=self.fields[k]; (w.setPlainText if isinstance(w,QPlainTextEdit) else w.setText)(str(v))
    def make(self):
        try:
            for k,v in generate(*(self.get(k) for k in ('song','language','channel','summary','keywords','credits'))).items(): self.put(k,v)
            self.status.setText('Draft generated. Edit and verify all claims.')
        except Exception as e: QMessageBox.warning(self,'Publishing',str(e))
    def data(self):
        d={k:self.get(k) for k in self.fields}; chapters(d['chapters']);
        if not d['title'].strip() or len(d['title'])>100: raise ValueError('Title must contain 1–100 characters')
        if len(d['description']+'\n'+d['chapters']+'\n'+d['hashtags'])>5000 or len(d['tags'])>500: raise ValueError('Shorten description or tags')
        d['checklist']=[c.isChecked() for c in self.checks]; return d
    def copy(self):
        try:
            d=self.data(); QApplication.clipboard().setText(d['title']+'\n\n'+d['description']+'\n\n'+d['chapters']+'\n'+d['hashtags']+'\n\nTags: '+d['tags']); self.status.setText('Copied metadata')
        except Exception as e: QMessageBox.warning(self,'Publishing',str(e))
    def save(self):
        try:
            d=self.data(); p=QFileDialog.getExistingDirectory(self,'Choose publishing output folder',str(self.context.path.parent) if self.context.path else '')
            if p: self.status.setText(str(save_package(p,d)))
        except Exception as e: QMessageBox.warning(self,'Publishing',str(e))
    def load(self):
        p,_=QFileDialog.getOpenFileName(self,'Metadata','','JSON (*.json)')
        if not p:return
        try:
            d=json.loads(Path(p).read_text(encoding='utf-8')); 
            if not isinstance(d,dict): raise ValueError('Invalid metadata')
            for k in self.fields:
                if k in d:self.put(k,d[k])
            for i,c in enumerate(self.checks): c.setChecked(bool(d.get('checklist',[])[i]) if i<len(d.get('checklist',[])) else False)
        except Exception as e: QMessageBox.warning(self,'Publishing',str(e))
    def thumbnail(self):
        p,_=QFileDialog.getOpenFileName(self,'Choose background','','Images (*.png *.jpg *.jpeg *.webp)')
        if not p:return
        try:
            im=QImage(p)
            if im.isNull():raise ValueError('Cannot read image')
            im=im.scaled(1280,720,Qt.AspectRatioMode.KeepAspectRatioByExpanding,Qt.TransformationMode.SmoothTransformation); im=im.copy((im.width()-1280)//2,(im.height()-720)//2,1280,720)
            painter=QPainter(im); y={"Bottom band":480,"Top band":0,"Center band":240}[self.template.currentText()]; painter.fillRect(0,y,1280,240,QColor(0,0,0,170)); painter.setPen(self.colour); painter.setFont(self.font); painter.drawText(40,y+10,1200,210,Qt.AlignmentFlag.AlignCenter|Qt.TextFlag.TextWordWrap,self.get('thumbnail_text') or self.get('song')); painter.end()
            out,_=QFileDialog.getSaveFileName(self,'Save new thumbnail','','JPEG (*.jpg)')
            if out:
                if Path(out).exists(): raise ValueError('Choose a new filename')
                if not im.save(out,'JPEG',88):raise ValueError('Cannot save thumbnail')
                self.status.setText('Thumbnail saved: '+out)
        except Exception as e: QMessageBox.warning(self,'Publishing',str(e))

    def auto_chapters(self):
        try:
            from assembly_engine import plan
            from timeline_model import identity,load_edit
            project=self.context.path
            if project is None:
                raise ValueError('Open a saved project in Project Manager first, then reopen Publishing Studio.')
            audio=self.context.audio_path()
            if audio is None:
                raise ValueError('The active project has no available audio. Open the correct saved project and check its audio file.')
            root=Path(project).parent
            rows,_=plan(root,audio)
            rows=load_edit(root,identity(root,audio),rows)
            text=timeline_chapters(rows)
            if self.get('chapters').strip() and QMessageBox.question(self,'Chapters','Replace current chapter text?')!=QMessageBox.Yes:return
            self.put('chapters',text); self.status.setText('Generated from saved timeline. Review against final video.')
        except Exception as e: QMessageBox.warning(self,'Chapters',str(e))
    def save_profile(self):
        p,_=QFileDialog.getSaveFileName(self,'New channel profile','','JSON (*.json)')
        if p:
            try:write_profile(p,{k:self.get(k) for k in ('channel','language','keywords','credits')}); self.status.setText('Profile saved')
            except Exception as e: QMessageBox.warning(self,'Profile',str(e))
    def load_profile(self):
        p,_=QFileDialog.getOpenFileName(self,'Channel profile','','JSON (*.json)')
        if p:
            try:
                d=json.loads(Path(p).read_text(encoding='utf-8')); keys=('channel','language','keywords','credits')
                if not isinstance(d,dict) or not all(isinstance(d.get(k),str) for k in keys):raise ValueError('Invalid channel profile')
                for k in keys:self.put(k,d[k])
                self.status.setText('Profile loaded; review rights for this song')
            except Exception as e: QMessageBox.warning(self,'Profile',str(e))
    def choose_font(self):
        ok,font=QFontDialog.getFont(self.font,self)
        if ok:self.font=font
    def choose_colour(self):
        c=QColorDialog.getColor(self.colour,self)
        if c.isValid():self.colour=c
    def show_history(self):
        p=QFileDialog.getExistingDirectory(self,'Choose publishing package parent')
        if p: QMessageBox.information(self,'Publishing history','\n'.join(str(x.parent.name) for x in history(p)[:50]) or 'No packages found')
    def batch(self): BatchDelivery(self).exec()
