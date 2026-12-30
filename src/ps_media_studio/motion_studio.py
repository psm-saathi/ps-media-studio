from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QPixmap, QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QListWidget,QLabel,QComboBox,QDoubleSpinBox,QPlainTextEdit,QPushButton,QMessageBox,QProgressBar)
from motion_engine import render
from motion_presets import PRESETS
import uuid

class Worker(QThread):
    progress=Signal(int,str)
    clip_started=Signal(str)
    def __init__(self,jobs,settings,parent):
        super().__init__(parent); self.jobs=jobs; self.settings=settings
    def run(self):
        for i,(image,out,duration,prompt) in enumerate(self.jobs):
            if self.isInterruptionRequested(): break
            self.clip_started.emit(f"Rendering {out.name} ({duration:.3f}s)...")
            try:
                render(image,out,duration,prompt=prompt,**self.settings)
                msg=f'Saved: {out.name}'
            except Exception as e: msg=f'FAILED {out.name}: {e}'
            self.progress.emit(i+1,msg)

class MotionStudio(QDialog):
    def __init__(self,studio,key):
        super().__init__(studio); self.setWindowTitle('Motion Studio | v0.6.7 Phase 1.1'); self.resize(1000,720)
        self.worker=None; self.jobs=[]; self.folder=studio.root/'videos'/'motion'; self.outputs={}
        l=QVBoxLayout(self); l.addWidget(QLabel('OFFLINE CINEMATIC MOTION | Approved images only | No API charges'))
        h=QHBoxLayout(); l.addLayout(h,1); self.list=QListWidget(); h.addWidget(self.list,1)
        self.preview=QLabel('Select scene'); self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumSize(400,220); h.addWidget(self.preview,2)
        for s in studio.scenes:
            d=studio.records.get(key(s),{}); final=d.get('final')
            if not final: continue
            p=studio.image_path(final)
            if not p.is_file(): continue
            prompt=d.get('ai_direction',{}).get('motion_prompt') or d.get('cinematic_direction',{}).get('motion_prompt') or s.get('video_prompt','')
            duration=float(s['end'])-float(s['start']); self.jobs.append((s['scene'],p,duration,str(prompt)))
            self.list.addItem(f"{s['scene']:03} | {s.get('section','')} | {duration:.2f}s")
        f=QFormLayout(); l.addLayout(f); self.preset=QComboBox(); self.preset.addItems(PRESETS); f.addRow('Motion preset',self.preset)
        self.duration=QDoubleSpinBox(); self.duration.setRange(.04,600); self.duration.setDecimals(3); f.addRow('Selected scene duration (seconds)',self.duration)
        self.res=QComboBox(); self.res.addItems(['Full HD','4K']); f.addRow('Resolution',self.res)
        self.fps=QComboBox(); self.fps.addItems(['24','25','30']); self.fps.setCurrentText('30'); f.addRow('FPS',self.fps)
        self.prompt=QPlainTextEdit(); self.prompt.setReadOnly(True); self.prompt.setMaximumHeight(85); f.addRow('Director motion guidance',self.prompt)
        self.log=QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(100); l.addWidget(self.log)
        self.bar=QProgressBar(); l.addWidget(self.bar)
        self.controls=[]
        for label,fn in [('Render selected scene',lambda:self.start(False)),('Batch render approved scenes',lambda:self.start(True)),('Play latest selected clip',self.play),('Open rendered video folder',self.open_folder),('Stop after current clip',self.stop)]:
            b=QPushButton(label); b.clicked.connect(fn); l.addWidget(b); self.controls.append(b)
        self.controls[-1].setEnabled(False); self.list.currentRowChanged.connect(self.select); self.list.setCurrentRow(0)
    def select(self,i):
        if not 0<=i<len(self.jobs): return
        _,p,d,prompt=self.jobs[i]; self.duration.setValue(d); self.prompt.setPlainText(prompt); self.preview.setPixmap(QPixmap(str(p)).scaled(600,320,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def start(self,batch):
        if self.worker and self.worker.isRunning(): return
        i=self.list.currentRow()
        if not self.jobs or (not batch and i<0): return
        import shutil
        if not shutil.which('ffmpeg'): QMessageBox.warning(self,'FFmpeg','FFmpeg not found on PATH'); return
        rows=self.jobs if batch else [self.jobs[i]]; jobs=[]
        for number,p,d,prompt in rows:
            out=self.folder/f'scene_{number:03}_{uuid.uuid4().hex[:10]}.mp4'; jobs.append((p,out,d if batch else self.duration.value(),prompt))
        self.pending={out.name:(number,out) for (number,*_),(_,out,_,_) in zip(rows,jobs)}
        self.bar.setRange(0,len(jobs)); self.bar.setValue(0)
        for b in self.controls[:2]: b.setEnabled(False)
        self.controls[-1].setEnabled(True)
        self.worker=Worker(jobs,dict(preset=self.preset.currentText(),resolution=(1920,1080) if self.res.currentIndex()==0 else (3840,2160),fps=int(self.fps.currentText())),self)
        self.worker.clip_started.connect(self.log.appendPlainText); self.worker.progress.connect(self.progress); self.worker.finished.connect(self.on_render_finished); self.log.appendPlainText(f"Starting render: {len(jobs)} clip(s), {self.res.currentText()}, {self.fps.currentText()} FPS"); self.worker.start()
    def progress(self,i,msg):
        self.bar.setValue(i); self.log.appendPlainText(msg)
        if msg.startswith('Saved: '):
            n,p=self.pending[msg[7:]]; self.outputs[n]=p
    def on_render_finished(self):
        for b in self.controls[:2]: b.setEnabled(True)
        self.controls[-1].setEnabled(False); self.log.appendPlainText('Queue ended. Check results above.')
    def stop(self):
        if self.worker: self.worker.requestInterruption(); self.log.appendPlainText('Stopping after current clip.')
    def play(self):
        i=self.list.currentRow()
        if i<0: return
        n=self.jobs[i][0]; p=self.outputs.get(n)
        if not p: QMessageBox.information(self,'Preview','Render this scene first in this session.'); return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
    def open_folder(self):
        self.folder.mkdir(parents=True,exist_ok=True); QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder)))
    def reject(self):
        if self.worker and self.worker.isRunning(): QMessageBox.information(self,'Rendering','Stop and wait for the current clip before closing.'); return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning(): event.ignore()
        else: super().closeEvent(event)
