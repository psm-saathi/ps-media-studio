from pathlib import Path
import hashlib, json, shutil, threading, time, uuid
from PySide6.QtCore import Qt, QThread, Signal, QUrl, QSize
from PySide6.QtGui import QPixmap, QDesktopServices, QIcon
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QListWidget,QLabel,QComboBox,QDoubleSpinBox,QPlainTextEdit,QPushButton,QMessageBox,QProgressBar,QTabWidget,QWidget,QCheckBox)
from motion_engine import render
from motion_presets import PRESETS

class Worker(QThread):
    update=Signal(int,int,str)
    result=Signal(int,str,str)
    def __init__(self,jobs,parent):
        super().__init__(parent); self.jobs=jobs; self.gate=threading.Event(); self.gate.set()
    def run(self):
        for i,(number,image,out,duration,prompt,settings,signature) in enumerate(self.jobs):
            self.gate.wait()
            if self.isInterruptionRequested(): break
            self.update.emit(i,0,f'Rendering scene {number:03}')
            try:
                render(image,out,duration,prompt=prompt,progress=lambda p:self.update.emit(i,p,''),**settings)
                self.result.emit(number,str(out),signature)
            except Exception as e: self.result.emit(number,'',str(e))
            self.update.emit(i,100,'')

class MotionStudio(QDialog):
    def __init__(self,studio,key):
        super().__init__(studio); self.setWindowTitle('Motion Studio | v0.6.7 Phase 2.2'); self.resize(1050,720)
        self.worker=None; self.jobs=[]; self.folder=studio.root/'videos'/'motion'; self.history_path=self.folder/'motion_history.json'; self.history={}; self.overrides={}; self.current=-1; self.failed=set(); self.close_pending=False
        try:
            if self.history_path.exists(): self.history=json.loads(self.history_path.read_text(encoding='utf-8'))
            if not isinstance(self.history,dict): raise ValueError('Invalid history')
        except Exception as e:
            QMessageBox.warning(self,'History',str(e)); self.history={}
        l=QVBoxLayout(self); l.addWidget(QLabel('OFFLINE MOTION PRODUCTION | Approved images only | No API charges'))
        tabs=QTabWidget(); l.addWidget(tabs,1); page=QWidget(); tabs.addTab(page,'Production'); body=QVBoxLayout(page)
        h=QHBoxLayout(); body.addLayout(h,1); self.list=QListWidget(); self.list.setIconSize(QSize(88,50)); h.addWidget(self.list,1)
        previews=QTabWidget(); h.addWidget(previews,2); self.preview=QLabel('Select scene'); self.preview.setAlignment(Qt.AlignCenter); previews.addTab(self.preview,'Image')
        for s in studio.scenes:
            d=studio.records.get(key(s),{}); final=d.get('final')
            if not final: continue
            p=studio.image_path(final)
            if not p.is_file(): continue
            prompt=d.get('ai_direction',{}).get('motion_prompt') or d.get('cinematic_direction',{}).get('motion_prompt') or s.get('video_prompt','')
            duration=float(s['end'])-float(s['start']); self.jobs.append((s['scene'],p,duration,str(prompt),s.get('section',''))); self.list.addItem(''); self.list.item(self.list.count()-1).setIcon(QIcon(str(p)))
        f=QFormLayout(); body.addLayout(f); self.preset=QComboBox(); self.preset.addItems(PRESETS); f.addRow('Scene motion preset',self.preset)
        self.duration=QDoubleSpinBox(); self.duration.setRange(.04,600); self.duration.setDecimals(3); f.addRow('Scene duration (seconds)',self.duration)
        self.prompt=QPlainTextEdit(); self.prompt.setMaximumHeight(65); f.addRow('Motion guidance',self.prompt)
        settings=QWidget(); tabs.addTab(settings,'Render settings'); sf=QFormLayout(settings)
        self.res=QComboBox(); self.res.addItems(['Full HD','4K']); sf.addRow('Resolution',self.res)
        self.fps=QComboBox(); self.fps.addItems(['24','25','30']); self.fps.setCurrentText('30'); sf.addRow('FPS',self.fps)
        self.encoder=QComboBox(); self.encoder.addItems(['libx264','h264_nvenc','h264_qsv','h264_amf']); sf.addRow('Encoder (CPU default)',self.encoder)
        sf.addRow(QLabel('GPU encoders require compatible hardware and drivers.'))
        self.skip=QCheckBox('Skip matching validated clips in batch'); self.skip.setChecked(True); sf.addRow(self.skip)
        self.log=QPlainTextEdit(); self.log.setReadOnly(True); tabs.addTab(self.log,'Production log')
        self.status=QLabel('Ready'); l.addWidget(self.status); self.bar=QProgressBar(); l.addWidget(self.bar); self.queuebar=QProgressBar(); l.addWidget(self.queuebar)
        self.controls=[]
        for labels in [[('Render selected',lambda:self.start('one')),('Render approved batch',lambda:self.start('all')),('Retry failed',lambda:self.start('failed'))],[('Pause / resume queue',self.pause),('Stop after current clip',self.stop),('Play clip externally',self.play),('Open folder',self.open_folder)]]:
            row=QHBoxLayout(); l.addLayout(row)
            for label,fn in labels:
                b=QPushButton(label); b.clicked.connect(fn); row.addWidget(b); self.controls.append(b)
        self.controls[3].setEnabled(False); self.controls[4].setEnabled(False); self.list.currentRowChanged.connect(self.select); self.refresh(); self.list.setCurrentRow(0)
    def refresh(self):
        for i,(n,p,d,_,section) in enumerate(self.jobs):
            state='Failed' if n in self.failed else 'Rendered' if self.latest(n) else 'Pending'
            self.list.item(i).setText(f'{n:03} | {section} | {d:.2f}s | {state}')
    def latest(self,n):
        entry=self.history.get(str(n),{}); name=entry.get('file','') if isinstance(entry,dict) else ''
        p=self.folder/Path(name).name
        if name and p.is_file(): return p
        files=sorted(self.folder.glob(f'scene_{n:03}_*.mp4'),key=lambda x:x.stat().st_mtime,reverse=True)
        return files[0] if files else None
    def remember(self):
        if self.current>=0: self.overrides[self.jobs[self.current][0]]=(self.duration.value(),self.preset.currentText(),self.prompt.toPlainText())
    def select(self,i):
        self.remember(); self.current=i
        if not 0<=i<len(self.jobs): return
        n,p,d,prompt,_=self.jobs[i]; d,preset,prompt=self.overrides.get(n,(d,'Auto',prompt)); self.duration.setValue(d); self.preset.setCurrentText(preset); self.prompt.setPlainText(prompt); self.preview.setPixmap(QPixmap(str(p)).scaled(540,300,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def start(self,mode):
        if self.close_pending or self.worker is not None: return
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'): QMessageBox.warning(self,'Tools','FFmpeg and FFprobe must be on PATH'); return
        self.remember(); jobs=[]; settings=dict(resolution=(1920,1080) if self.res.currentIndex()==0 else (3840,2160),fps=int(self.fps.currentText()),encoder=self.encoder.currentText())
        for i,(n,p,d,prompt,_) in enumerate(self.jobs):
            if mode=='one' and i!=self.current or mode=='failed' and n not in self.failed: continue
            d,preset,prompt=self.overrides.get(n,(d,'Auto',prompt)); opts=dict(settings,preset=preset)
            sig=hashlib.sha256(p.read_bytes()+json.dumps([d,prompt,opts],sort_keys=True).encode()).hexdigest(); entry=self.history.get(str(n),{})
            if mode=='all' and self.skip.isChecked() and isinstance(entry,dict) and entry.get('signature')==sig and (self.folder/Path(entry.get('file','')).name).is_file(): continue
            out=self.folder/f'scene_{n:03}_{uuid.uuid4().hex[:10]}.mp4'; jobs.append((n,p,out,d,prompt,opts,sig))
        if not jobs: self.status.setText('No matching scenes need rendering'); return
        self.started=time.monotonic(); self.total=len(jobs); self.completed_count=0; self.success=0; self.errors=0; self.bar.setValue(0); self.queuebar.setValue(0)
        for b in self.controls[:3]: b.setEnabled(False)
        for b in self.controls[3:5]: b.setEnabled(True)
        self.worker=Worker(jobs,self); self.worker.update.connect(self.progress); self.worker.result.connect(self.result); self.worker.finished.connect(self.on_render_finished); self.worker.start()
    def progress(self,i,p,msg):
        self.bar.setValue(p); fraction=(i+p/100)/self.total; self.queuebar.setValue(int(fraction*100)); elapsed=time.monotonic()-self.started; eta=f'{elapsed*(1-fraction)/fraction:.0f}s' if fraction else 'estimating'; self.status.setText(f'Clip {i+1}/{self.total} | {p}% | ETA ~{eta}');
        if self.close_pending: self.status.setText('Closing after current clip. Please wait...')
        if msg: self.log.appendPlainText(msg)
    def result(self,n,path,detail):
        self.completed_count+=1
        if path:
            self.success+=1; self.failed.discard(n); self.history[str(n)]={'file':Path(path).name,'signature':detail}; self.log.appendPlainText(f'Saved: {path}')
            try:
                tmp=self.history_path.with_suffix('.tmp'); tmp.write_text(json.dumps(self.history,indent=2),encoding='utf-8'); tmp.replace(self.history_path)
            except OSError as e: self.log.appendPlainText(f'History save failed: {e}')
        else: self.errors+=1; self.failed.add(n); self.log.appendPlainText(f'FAILED scene {n:03}: {detail}')
        self.refresh()
    def on_render_finished(self):
        worker=self.worker; self.worker=None
        if worker is not None: worker.deleteLater()
        for b in self.controls[:3]: b.setEnabled(True)
        for b in self.controls[3:5]: b.setEnabled(False)
        self.status.setText(f'Queue ended: {self.success} saved, {self.errors} failed, {self.total-self.completed_count} not attempted')
        if self.close_pending: super().reject()
    def pause(self):
        if self.worker is None or self.close_pending: return
        if self.worker.gate.is_set(): self.worker.gate.clear(); self.log.appendPlainText('Pause requested after current clip')
        else: self.worker.gate.set(); self.log.appendPlainText('Queue resumed')
    def stop(self):
        if self.worker: self.worker.requestInterruption(); self.worker.gate.set(); self.log.appendPlainText('Stop requested after current clip')
    def play(self):
        if self.current<0: return
        p=self.latest(self.jobs[self.current][0])
        if not p: QMessageBox.information(self,'Preview','No rendered clip'); return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(p.resolve()))):
            QMessageBox.warning(self,'Playback','Could not open the default video player. Use Open folder to play the MP4 manually.')
    def open_folder(self):
        self.folder.mkdir(parents=True,exist_ok=True); QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder)))
    def request_close(self):
        if self.worker is None: return True
        if not self.close_pending:
            self.close_pending=True
            self.stop()
            for b in self.controls[:5]: b.setEnabled(False)
            self.status.setText('Closing after current clip. Please wait...')
        return False
    def reject(self):
        if self.request_close(): super().reject()
    def closeEvent(self,event):
        if self.request_close(): super().closeEvent(event)
        else: event.ignore()
