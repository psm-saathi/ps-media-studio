from pathlib import Path
import json
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QFontComboBox,QSpinBox,QColorDialog,QFileDialog,QMessageBox,QCheckBox,QWidget)

DEFAULT=dict(font='Segoe UI',size=48,color='#ffffff',outline='#000000',stroke=3,shadow=3,background=0,opacity=100,position='Bottom',bilingual=True)

class Canvas(QWidget):
    def __init__(self, owner):
        super().__init__(); self.owner=owner; self.setMinimumSize(480,270); self.image=QPixmap()
    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.fillRect(self.rect(),QColor('#111927'))
        w=min(self.width(),self.height()*16/9); h=w*9/16; p.translate((self.width()-w)/2,(self.height()-h)/2); p.scale(w/1920,h/1080)
        p.fillRect(0,0,1920,1080,QColor('#283b50'))
        if not self.image.isNull():
            im=self.image.scaled(1920,1080,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation); p.drawPixmap((1920-im.width())//2,(1080-im.height())//2,im)
        s=self.owner.settings(); row=self.owner.row(); lines=[row.get('text','')]
        if s['bilingual'] and row.get('translation'):lines.append(row['translation'])
        font=QFont(s['font']); font.setPixelSize(s['size']); p.setFont(font); fm=p.fontMetrics(); lineh=fm.height()+12
        y={'Top':80,'Middle':(1080-lenh(lines,lineh))/2,'Bottom':1000-lenh(lines,lineh)}[s['position']]
        p.setOpacity(s['opacity']/100)
        for line in lines:
            width=fm.horizontalAdvance(line); scale=min(1,1760/max(1,width)); p.save(); p.translate(960,y); p.scale(scale,scale)
            if s['background']:p.fillRect(QRectF(-width/2-18,0,width+36,lineh),QColor(0,0,0,round(s['background']*2.55)))
            # Native Qt text drawing retains Indic shaping; offset passes simulate outline.
            rect=QRectF(-width/2-5,0,width+10,lineh); flags=Qt.AlignmentFlag.AlignCenter
            if s['shadow']:
                p.setPen(QColor(0,0,0,160)); p.drawText(rect.translated(s['shadow'],s['shadow']),flags,line)
            p.setPen(QColor(s['outline'])); n=s['stroke']
            if n:
                for dx,dy in [(-n,0),(n,0),(0,-n),(0,n),(-n,-n),(n,n),(-n,n),(n,-n)]:p.drawText(rect.translated(dx,dy),flags,line)
            p.setPen(QColor(s['color'])); p.drawText(rect,flags,line); p.restore(); y+=lineh

def lenh(lines,lineh):return len(lines)*lineh

class SubtitleDesigner(QDialog):
    def __init__(self,rows,target,parent=None):
        super().__init__(parent); self.rows=rows; self.target=Path(target).with_name('subtitle_style_v1.json'); self.colors={k:DEFAULT[k] for k in ('color','outline')}; self.setWindowTitle('Subtitle Designer | Phase 5.3'); self.resize(1000,760)
        v=QVBoxLayout(self); self.select=QComboBox(); self.select.addItems([f'{i+1}: {r["text"][:60]}' for i,r in enumerate(rows)]); v.addWidget(self.select)
        self.canvas=Canvas(self); v.addWidget(self.canvas,1); self.select.currentIndexChanged.connect(lambda *args:self.canvas.update())
        h=QHBoxLayout(); v.addLayout(h); self.font=QFontComboBox(); h.addWidget(self.font); self.font.currentFontChanged.connect(lambda *args:self.canvas.update())
        self.spins={}
        for key,lo,hi in [('size',16,120),('stroke',0,12),('shadow',0,20),('background',0,100),('opacity',0,100)]:
            h.addWidget(QLabel(key.title())); spin=QSpinBox(); spin.setRange(lo,hi); h.addWidget(spin); self.spins[key]=spin; spin.valueChanged.connect(lambda *args:self.canvas.update())
        h=QHBoxLayout(); v.addLayout(h); self.position=QComboBox(); self.position.addItems(['Top','Middle','Bottom']); h.addWidget(self.position); self.position.currentIndexChanged.connect(lambda *args:self.canvas.update())
        self.bilingual=QCheckBox('Show translation'); h.addWidget(self.bilingual); self.bilingual.toggled.connect(lambda *args:self.canvas.update())
        for label,fn in [('Text colour',lambda:self.pick('color')),('Outline colour',lambda:self.pick('outline')),('Open image',self.open_image),('Full screen',self.fullscreen)]:
            b=QPushButton(label); h.addWidget(b); b.clicked.connect(fn)
        h=QHBoxLayout(); v.addLayout(h)
        for label,fn in [('Reset style',lambda:self.load_style(DEFAULT)),('Save project style',lambda:self.save(self.target)),('Export preset',self.export),('Import preset',self.load),('Close',self.accept)]:
            b=QPushButton(label); h.addWidget(b); b.clicked.connect(fn)
        self.load_style(DEFAULT)
        if self.target.exists():self.read(self.target)
    def row(self):return self.rows[self.select.currentIndex()] if self.rows and self.select.currentIndex()>=0 else {}
    def settings(self):return dict(font=self.font.currentFont().family(),**{k:v.value() for k,v in self.spins.items()},**self.colors,position=self.position.currentText(),bilingual=self.bilingual.isChecked())
    def load_style(self,s):
        s={**DEFAULT,**s}; self.font.setCurrentFont(QFont(str(s['font'])));
        for k,v in self.spins.items():v.setValue(int(s[k]))
        for k in self.colors:
            if QColor(str(s[k])).isValid():self.colors[k]=str(s[k])
        self.position.setCurrentText(s['position']); self.bilingual.setChecked(bool(s['bilingual'])); self.canvas.update()
    def pick(self,k):
        c=QColorDialog.getColor(QColor(self.colors[k]),self)
        if c.isValid():self.colors[k]=c.name(); self.canvas.update()
    def open_image(self):
        f,_=QFileDialog.getOpenFileName(self,'Preview image','','Images (*.png *.jpg *.jpeg *.webp)')
        if f:
            im=QPixmap(f)
            if im.isNull():QMessageBox.warning(self,'Preview','Cannot read image'); return
            self.canvas.image=im; self.canvas.update()
    def fullscreen(self):
        if self.isFullScreen():self.showNormal()
        else:self.showFullScreen()
    def save(self,p):
        try:
            p=Path(p); p.parent.mkdir(parents=True,exist_ok=True); tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(self.settings(),ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p); QMessageBox.information(self,'Style','Saved: '+str(p))
        except Exception as e:QMessageBox.warning(self,'Style',str(e))
    def read(self,p):
        try:self.load_style(json.loads(Path(p).read_text(encoding='utf-8')))
        except Exception as e:QMessageBox.warning(self,'Style',str(e))
    def export(self):
        f,_=QFileDialog.getSaveFileName(self,'Export preset','','JSON (*.json)')
        if f:self.save(f)
    def load(self):
        f,_=QFileDialog.getOpenFileName(self,'Import preset','','JSON (*.json)')
        if f:self.read(f)
