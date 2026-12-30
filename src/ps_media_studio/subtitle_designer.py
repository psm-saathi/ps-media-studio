from pathlib import Path
import json
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QTextLayout, QTextCharFormat
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QFontComboBox,QSpinBox,QColorDialog,QFileDialog,QMessageBox,QCheckBox,QWidget,QSlider)
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from PySide6.QtCore import QUrl
from karaoke_model import progress, active_index

DEFAULT=dict(font='Segoe UI',size=48,color='#ffffff',outline='#000000',stroke=3,shadow=3,background=0,opacity=100,position='Bottom',bilingual=True,layout="Original first",translation_color="#ffffff",translation_size=36,karaoke="Off",highlight="#ffd54f")

class Canvas(QWidget):
    def __init__(self, owner):
        super().__init__(); self.owner=owner; self.setMinimumSize(480,270); self.image=QPixmap()
    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.fillRect(self.rect(),QColor('#111927'))
        w=min(self.width(),self.height()*16/9); h=w*9/16; p.translate((self.width()-w)/2,(self.height()-h)/2); p.scale(w/1920,h/1080)
        p.fillRect(0,0,1920,1080,QColor('#283b50'))
        if not self.image.isNull():
            im=self.image.scaled(1920,1080,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation); p.drawPixmap((1920-im.width())//2,(1080-im.height())//2,im)
        s=self.owner.settings(); row=self.owner.row(); lines=[(row.get('text',''),False)]
        if s['bilingual'] and row.get('translation'):lines.append((row['translation'],True))
        if s['layout']=='Translation first':lines.reverse()
        if s['layout']=='Translation only':lines=[(row.get('translation',''),True)]
        font=QFont(s['font']); font.setPixelSize(s['size']); p.setFont(font); fm=p.fontMetrics(); lineh=fm.height()+12
        y={'Top':80,'Middle':(1080-lenh(lines,lineh))/2,'Bottom':1000-lenh(lines,lineh)}[s['position']]
        p.setOpacity(s['opacity']/100)
        for line,translated in lines:
            font.setPixelSize(s['translation_size'] if translated else s['size']); p.setFont(font); fm=p.fontMetrics()
            width=fm.horizontalAdvance(line); scale=min(1,1760/max(1,width)); p.save(); p.translate(960,y); p.scale(scale,scale)
            if s['background']:p.fillRect(QRectF(-width/2-18,0,width+36,lineh),QColor(0,0,0,round(s['background']*2.55)))
            # Native Qt text drawing retains Indic shaping; offset passes simulate outline.
            rect=QRectF(-width/2-5,0,width+10,lineh); flags=Qt.AlignmentFlag.AlignCenter
            if s['shadow']:
                p.setPen(QColor(0,0,0,160)); p.drawText(rect.translated(s['shadow'],s['shadow']),flags,line)
            p.setPen(QColor(s['outline'])); n=s['stroke']
            if n:
                for dx,dy in [(-n,0),(n,0),(0,-n),(0,n),(-n,-n),(n,n),(-n,n),(n,-n)]:p.drawText(rect.translated(dx,dy),flags,line)
            p.setPen(QColor(s['translation_color'] if translated else s['color'])); p.drawText(rect,flags,line)
            if not translated and s['karaoke']!='Off' and line:
                fraction=progress(row,self.owner.player.position()/1000)
                if s['karaoke']=='Whole line':fraction=float(fraction>0)
                layout=QTextLayout(line,font); layout.beginLayout(); tl=layout.createLine(); tl.setLineWidth(max(1,width+10)); layout.endLayout()
                if s['karaoke']=='Estimated words':
                    import re
                    words=list(re.finditer(r'\S+',line)); count=min(len(words),int(fraction*len(words))+int(fraction>0)); end=words[count-1].end() if count else 0
                    if end:
                        fmt=QTextCharFormat(); fmt.setForeground(QColor(s['highlight'])); fr=QTextLayout.FormatRange(); fr.start=0; fr.length=len(line[:end].encode('utf-16-le'))//2; fr.format=fmt
                        p.setPen(QColor(s['color'])); layout.draw(p,rect.topLeft()+QPointF(5,(lineh-tl.height())/2),[fr])
                else:
                    p.save(); p.setClipRect(QRectF(rect.x(),rect.y(),rect.width()*fraction,rect.height())); p.setPen(QColor(s['highlight'])); p.drawText(rect,flags,line); p.restore()
            p.restore(); y+=lineh

def lenh(lines,lineh):return len(lines)*lineh

class SubtitleDesigner(QDialog):
    def __init__(self,rows,target,parent=None,audio=None):
        super().__init__(parent); self.rows=rows; self.target=Path(target).with_name('subtitle_style_v1.json'); self.colors={k:DEFAULT[k] for k in ('color','outline','translation_color','highlight')}; self.setWindowTitle('Subtitle Designer | Phase 5.5.1'); self.resize(1000,760)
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
        h=QHBoxLayout(); v.addLayout(h)
        self.layout_mode=QComboBox(); self.layout_mode.addItems(['Original first','Translation first','Translation only']); h.addWidget(self.layout_mode)
        self.karaoke=QComboBox(); self.karaoke.addItems(['Off','Whole line','Sweep','Estimated words']); h.addWidget(self.karaoke)
        self.spins['translation_size']=QSpinBox(); self.spins['translation_size'].setRange(16,120); h.addWidget(QLabel('Translation size')); h.addWidget(self.spins['translation_size'])
        for control in (self.layout_mode,self.karaoke):control.currentIndexChanged.connect(lambda *_:self.canvas.update())
        self.spins['translation_size'].valueChanged.connect(lambda *_:self.canvas.update())
        for label,key in [('Translation colour','translation_color'),('Highlight colour','highlight')]:
            b=QPushButton(label); h.addWidget(b); b.clicked.connect(lambda checked=False,k=key:self.pick(k))
        self.player=QMediaPlayer(self); self.output=QAudioOutput(self); self.player.setAudioOutput(self.output)
        if audio:self.player.setSource(QUrl.fromLocalFile(str(Path(audio).resolve())))
        h=QHBoxLayout(); v.addLayout(h); self.seek=QSlider(Qt.Orientation.Horizontal); h.addWidget(self.seek,1); self.clock=QLabel('0.000 s'); h.addWidget(self.clock)
        self.player.durationChanged.connect(lambda n:self.seek.setRange(0,n)); self.player.positionChanged.connect(self.position_changed); self.seek.sliderMoved.connect(self.player.setPosition)
        for label,fn in [('Play song',self.player.play),('Pause',self.player.pause),('Stop',self.player.stop),('Seek lyric',self.seek_lyric)]:
            b=QPushButton(label); h.addWidget(b); b.clicked.connect(fn)
        b=QPushButton('Burn subtitles into MP4'); v.addWidget(b); b.clicked.connect(self.burn)
        self.audio=audio
        self.finished.connect(lambda *_:self.player.stop())
        self.load_style(DEFAULT)
        if self.target.exists():self.read(self.target)
    def burn(self):
        from subtitle_export_dialog import SubtitleExport
        from subtitle_render import probe
        try:
            self.player.pause()
            duration=float(probe(self.audio)['format']['duration'])
            SubtitleExport(self.rows,self.settings(),duration,self).exec()
        except Exception as e:QMessageBox.warning(self,'Subtitle export',str(e))
    def seek_lyric(self):
        self.player.setPosition(round(self.row().get('start',0)*1000))
    def position_changed(self,n):
        if not self.seek.isSliderDown():self.seek.setValue(n)
        self.clock.setText(f'{n/1000:.3f} s'); i=active_index(self.rows,n/1000)
        if i>=0 and self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.select.setCurrentIndex(i)
        self.canvas.update()
    def row(self):
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState and active_index(self.rows,self.player.position()/1000)<0:return {}
        return self.rows[self.select.currentIndex()] if self.rows and self.select.currentIndex()>=0 else {}
    def settings(self):return dict(font=self.font.currentFont().family(),**{k:v.value() for k,v in self.spins.items()},**self.colors,position=self.position.currentText(),bilingual=self.bilingual.isChecked(),layout=self.layout_mode.currentText(),karaoke=self.karaoke.currentText())
    def load_style(self,s):
        s={**DEFAULT,**s}; self.font.setCurrentFont(QFont(str(s['font'])));
        for k,v in self.spins.items():v.setValue(int(s[k]))
        for k in self.colors:
            if QColor(str(s[k])).isValid():self.colors[k]=str(s[k])
        self.layout_mode.setCurrentText(s['layout']); self.karaoke.setCurrentText(s['karaoke']); self.position.setCurrentText(s['position']); self.bilingual.setChecked(bool(s['bilingual'])); self.canvas.update()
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
