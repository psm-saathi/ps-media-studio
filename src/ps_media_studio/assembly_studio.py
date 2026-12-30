from pathlib import Path
from datetime import datetime
import uuid
from PySide6.QtCore import QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QTableWidget,QTableWidgetItem,QProgressBar,QMessageBox,QHeaderView)
from assembly_engine import plan
from integrated_export import export, load_settings
from PySide6.QtWidgets import QCheckBox

class ExportWorker(QThread):
    progress=Signal(int,str)
    outcome=Signal(bool,str)
    def __init__(self,args,parent,settings=None):
        super().__init__(parent); self.args=args; self.settings=settings
    def run(self):
        try:
            p=export(self.args,self.settings,self.progress.emit,self.isInterruptionRequested)
            self.outcome.emit(True,str(p))
        except Exception as e: self.outcome.emit(False,str(e))

class AssemblyStudio(QDialog):
    def __init__(self,context,parent=None):
        super().__init__(parent); self.context=context; self.worker=None; self.rows=[]; self.output=None; self.root=None; self.audio=None
        self.setWindowTitle('PS Media Studio | Assembly v0.6.8 Phase 1.1'); self.resize(1000,650)
        l=QVBoxLayout(self); l.addWidget(QLabel('AUTOMATIC MUSIC VIDEO ASSEMBLY | Offline'))
        self.summary=QLabel(); self.summary.setWordWrap(True); l.addWidget(self.summary)
        self.table=QTableWidget(0,5); self.table.setHorizontalHeaderLabels(['Scene','Start (s)','End (s)','Section','Source']); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.table.setEditTriggers(QTableWidget.NoEditTriggers); l.addWidget(self.table)
        h=QHBoxLayout(); l.addLayout(h); self.res=QComboBox(); self.res.addItems(['Full HD','4K']); h.addWidget(self.res); self.fps=QComboBox(); self.fps.addItems(['24','25','30']); self.fps.setCurrentText('30'); h.addWidget(self.fps)
        self.reload=QPushButton('Reload project'); self.reload.clicked.connect(self.refresh); h.addWidget(self.reload)
        self.draft=QPushButton('Export draft'); self.draft.clicked.connect(lambda:self.start(False)); h.addWidget(self.draft)
        self.final=QPushButton('Export final'); self.final.clicked.connect(lambda:self.start(True)); h.addWidget(self.final)
        self.cancel=QPushButton('Cancel export'); self.cancel.clicked.connect(self.stop); self.cancel.setEnabled(False); h.addWidget(self.cancel)
        self.play=QPushButton('Play exported video'); self.play.clicked.connect(self.open_video); self.play.setEnabled(False); h.addWidget(self.play)
        self.bar=QProgressBar(); l.addWidget(self.bar); self.status=QLabel('Ready'); self.status.setWordWrap(True); l.addWidget(self.status)
        self.with_lyrics=QCheckBox("Burn saved lyrics into export"); l.insertWidget(l.count()-2,self.with_lyrics)
        self.refresh()
    def refresh(self):
        if self.worker is not None: return
        self.rows=[]; self.table.setRowCount(0); self.draft.setEnabled(False); self.final.setEnabled(False)
        try:
            if not self.context.path or not self.context.audio_path(): raise ValueError('Open a saved project with audio first')
            self.root=self.context.path.parent; self.audio=self.context.audio_path(); self.rows,duration=plan(self.root,self.audio)
            self.table.setRowCount(len(self.rows))
            for i,r in enumerate(self.rows):
                for j,v in enumerate([r['scene'],f"{r['start']:.3f}",f"{r['end']:.3f}",r['section'],r['kind']]): self.table.setItem(i,j,QTableWidgetItem(str(v)))
            counts={k:sum(r['kind']==k for r in self.rows) for k in ('Motion','Image','Placeholder')}
            self.summary.setText(f"{len(self.rows)} scenes | {duration:.3f}s audio | {counts['Motion']} motion | {counts['Image']} still | {counts['Placeholder']} missing. Review clip identity before final export.")
            self.draft.setEnabled(True); self.final.setEnabled(counts['Motion']==len(self.rows))
        except Exception as e: self.summary.setText(str(e))
    def start(self,final):
        if self.worker is not None: return
        self.refresh()
        if not self.rows or (final and not self.final.isEnabled()): return
        if final and QMessageBox.question(self,'Confirm clips','Confirm that all listed motion clips match the current storyboard and approved images. Older motion history cannot verify this automatically.')!=QMessageBox.Yes: return
        settings=None
        if self.with_lyrics.isChecked():
            try: settings=load_settings(self.root,self.audio,self.rows[-1]['end'])
            except Exception as e:
                QMessageBox.warning(self,'Subtitle preflight',str(e)+'\nSave validated lyrics and project style in Lyrics Studio first.'); return
        output=self.root/'videos'/'exports'/f"{'final' if final else 'draft'}{'_subtitled' if settings else ''}_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}.mp4"
        self.output=None; self.play.setEnabled(False); self.bar.setValue(0)
        for b in (self.reload,self.draft,self.final,self.res,self.fps,self.with_lyrics): b.setEnabled(False)
        self.cancel.setEnabled(True)
        self.worker=ExportWorker((self.rows,self.audio,output,(1920,1080) if self.res.currentIndex()==0 else (3840,2160),int(self.fps.currentText()),final),self,settings)
        self.worker.progress.connect(self.update_progress); self.worker.outcome.connect(self.receive); self.worker.finished.connect(self.finished_export); self.worker.start()
    def update_progress(self,n,msg): self.bar.setValue(n); self.status.setText(msg)
    def receive(self,ok,msg):
        self.status.setText(('Saved: ' if ok else 'Export stopped: ')+msg)
        if ok: self.output=Path(msg)
    def finished_export(self):
        w=self.worker; self.worker=None; w.deleteLater(); self.cancel.setEnabled(False)
        for b in (self.reload,self.res,self.fps,self.with_lyrics): b.setEnabled(True)
        self.play.setEnabled(self.output is not None); self.refresh()
    def stop(self):
        if self.worker: self.worker.requestInterruption(); self.status.setText('Cancelling...')
    def reject(self):
        if self.worker is not None: self.stop(); return
        super().reject()
    def closeEvent(self,event):
        if self.worker is not None: self.stop(); event.ignore(); return
        super().closeEvent(event)
    def open_video(self):
        if self.output: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output)))
