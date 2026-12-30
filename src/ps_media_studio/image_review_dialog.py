"""Offline review of existing scene variations; never deletes image files."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QIcon, QImageReader
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QListWidget,
    QListWidgetItem,QPushButton,QComboBox,QLineEdit,QMessageBox,QFileDialog,QSplitter,QWidget,QAbstractItemView)
import copy, json
from pathlib import Path

class ReviewDialog(QDialog):
    def __init__(self, studio, key):
        super().__init__(studio); self.studio=studio; self.key=key; self.root=studio.root
        self.keys=[key(s) for s in studio.scenes]; self.setWindowTitle('Image Review | v0.6.6 Phase 3'); self.resize(1200,760)
        l=QVBoxLayout(self); self.summary=QLabel(); l.addWidget(self.summary)
        bar=QHBoxLayout(); l.addLayout(bar); self.search=QLineEdit(); self.search.setPlaceholderText('Find scene or section'); bar.addWidget(self.search)
        self.filter=QComboBox(); self.filter.addItems(['All','Approved','Review','Missing','Rejected']); bar.addWidget(self.filter)
        split=QSplitter(); l.addWidget(split,1); self.gallery=QListWidget(); self.gallery.setIconSize(QSize(110,70)); self.gallery.setSelectionMode(QAbstractItemView.ExtendedSelection); split.addWidget(self.gallery)
        pane=QWidget(); p=QVBoxLayout(pane); split.addWidget(pane); self.details=QLabel(); self.details.setWordWrap(True); p.addWidget(self.details)
        previews=QHBoxLayout(); p.addLayout(previews,1); self.a=QLabel(); self.b=QLabel();
        for label in (self.a,self.b): label.setAlignment(Qt.AlignCenter); label.setMinimumSize(220,180); previews.addWidget(label,1)
        picks=QHBoxLayout(); p.addLayout(picks); self.left=QComboBox(); self.right=QComboBox(); picks.addWidget(self.left,1); picks.addWidget(self.right,1)
        self.note=QLabel('Compare candidate (left) with final or another variation (right).'); p.addWidget(self.note)
        actions=QHBoxLayout(); p.addLayout(actions)
        for name,fn in [('Approve candidate',self.approve),('Reject candidate',self.reject),('Generate replacement',self.regenerate),('Character references',studio.references)]: self.button(actions,name,fn)
        footer=QHBoxLayout(); l.addLayout(footer)
        for name,fn in [('Bulk approve selected',self.bulk),('Export readiness JSON',self.export),('Refresh',self.reload),('Close',self.accept)]: self.button(footer,name,fn)
        self.search.textChanged.connect(self.reload); self.filter.currentTextChanged.connect(self.reload); self.gallery.currentItemChanged.connect(self.show); self.left.currentIndexChanged.connect(self.preview); self.right.currentIndexChanged.connect(self.preview); split.setSizes([330,850]); self.reload()
    def button(self,l,name,fn):
        b=QPushButton(name); b.clicked.connect(fn); l.addWidget(b)
    def rec(self,i): return self.studio.records.get(self.keys[i],{})
    def valid(self,v):
        try: return bool(v and QImageReader(str(self.studio.image_path(v))).canRead())
        except Exception: return False
    def candidates(self,i):
        d=self.rec(i); return [v for v in d.get('variations',[]) if self.valid(v) and v not in d.get('rejected_variations',[])]
    def status(self,i):
        d=self.rec(i)
        if self.valid(d.get('final')) and d['final'] not in d.get('rejected_variations',[]): return 'Approved'
        if self.candidates(i): return 'Review'
        if any(self.valid(v) for v in d.get('rejected_variations',[])): return 'Rejected'
        return 'Missing'
    def reload(self,*args):
        old=self.index(); self.gallery.clear(); counts={s:0 for s in ['Approved','Review','Missing','Rejected']}; target=None
        for i,s in enumerate(self.studio.scenes):
            status=self.status(i); counts[status]+=1; title=f"{s['scene']:03} | {s.get('section','')} | {status}"
            if self.filter.currentText() not in ('All',status) or self.search.text().lower() not in title.lower(): continue
            item=QListWidgetItem(title); item.setData(Qt.UserRole,i); d=self.rec(i); v=d.get('final') or next(iter(self.candidates(i)),None)
            if self.valid(v):
                reader=QImageReader(str(self.studio.image_path(v))); size=reader.size(); size.scale(110,70,Qt.KeepAspectRatio); reader.setScaledSize(size); item.setIcon(QIcon(QPixmap.fromImage(reader.read())))
            self.gallery.addItem(item)
            if i==old: target=item
        self.summary.setText(' | '.join(f'{k}: {v}' for k,v in counts.items())+f' | Total: {len(self.keys)}')
        if target: self.gallery.setCurrentItem(target)
        elif self.gallery.count(): self.gallery.setCurrentRow(0)
        else: self.show()
    def index(self):
        item=self.gallery.currentItem(); return item.data(Qt.UserRole) if item else None
    def show(self,*args):
        i=self.index(); self.left.clear(); self.right.clear()
        if i is None: self.details.setText('No matching scenes'); self.preview(); return
        d=self.rec(i); s=self.studio.scenes[i]; self.details.setText(f"Scene {s['scene']:03} | {s.get('lyrics','')}\n{d.get('prompt',s.get('image_prompt',''))[:400]}")
        for v in d.get('variations',[]):
            title=('FINAL | ' if v==d.get('final') else '')+('REJECTED | ' if v in d.get('rejected_variations',[]) else '')+Path(v).name
            self.left.addItem(title,v); self.right.addItem(title,v)
        j=self.right.findData(d.get('final')); self.right.setCurrentIndex(j if j>=0 else min(1,self.right.count()-1)); self.preview()
    def preview(self,*args):
        for label,combo in [(self.a,self.left),(self.b,self.right)]:
            v=combo.currentData(); pix=QPixmap(str(self.studio.image_path(v))) if self.valid(v) else QPixmap()
            if pix.isNull(): label.setText('No readable image')
            else: label.setPixmap(pix.scaled(label.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def guard(self):
        if self.root!=self.studio.root or self.keys!=[self.key(s) for s in self.studio.scenes]: raise ValueError('Project changed. Reopen review.')
        p=self.root/'images'/'image_manifest.json'
        if json.loads(p.read_text(encoding='utf-8-sig'))['scenes']!=self.studio.records: raise ValueError('Manifest changed externally. Reopen review.')
    def change(self,fn):
        try:
            self.guard(); old=copy.deepcopy(self.studio.records)
            try: fn(); self.studio.persist()
            except Exception: self.studio.records=old; raise
            self.reload()
        except Exception as e: QMessageBox.warning(self,'Review',str(e))
    def approve(self):
        i=self.index(); v=self.left.currentData()
        if i is None or not self.valid(v): return
        if QMessageBox.question(self,'Approve','Set candidate as final image?')!=QMessageBox.Yes: return
        def action():
            d=self.rec(i); d['final']=v; d['rejected_variations']=[x for x in d.get('rejected_variations',[]) if x!=v]
        self.change(action)
    def reject(self):
        i=self.index(); v=self.left.currentData()
        if i is None or not v: return
        if QMessageBox.question(self,'Reject','Mark candidate rejected? File is retained. If final, approval will be cleared.')!=QMessageBox.Yes: return
        def action():
            d=self.rec(i); d['rejected_variations']=list(dict.fromkeys(d.get('rejected_variations',[])+[v]));
            if d.get('final')==v: d['final']=None
        self.change(action)
    def bulk(self):
        jobs=[]
        for item in self.gallery.selectedItems():
            i=item.data(Qt.UserRole); c=self.candidates(i)
            if self.status(i)=='Review' and len(c)==1: jobs.append((i,c[0]))
        if not jobs: QMessageBox.information(self,'Bulk approval','Select review scenes with exactly one eligible candidate.'); return
        if QMessageBox.question(self,'Bulk approval',f'Approve {len(jobs)} single-candidate scenes? Existing finals and ambiguous scenes are skipped.')!=QMessageBox.Yes: return
        def action():
            for i,v in jobs: self.rec(i)['final']=v
        self.change(action)
    def regenerate(self):
        i=self.index()
        if i is None: return
        try:
            self.guard(); self.studio.scene_list.setCurrentRow(i); self.studio.show_scene(i); self.studio.generate_ai(); self.reload()
        except Exception as e: QMessageBox.warning(self,'Review',str(e))
    def export(self):
        rows=[{'scene':s['scene'],'status':self.status(i),'final':self.rec(i).get('final')} for i,s in enumerate(self.studio.scenes)]
        path,_=QFileDialog.getSaveFileName(self,'Export readiness',str(self.root/'images'/'readiness_report.json'),'JSON (*.json)')
        if path:
            try:
                if Path(path).resolve()==(self.root/'images'/'image_manifest.json').resolve(): raise ValueError('Choose a different file.')
                Path(path).write_text(json.dumps({'ready':all(r['status']=='Approved' for r in rows),'scenes':rows},indent=2),encoding='utf-8')
            except Exception as e: QMessageBox.warning(self,'Export',str(e))
