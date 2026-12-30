"""Project-scoped scene image management. No external API required."""
import json
import hashlib
import shutil
import uuid
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QBuffer, QIODevice
from PySide6.QtGui import QPixmap, QIcon, QImageReader
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QPushButton, QListWidget, QListWidgetItem, QPlainTextEdit,
    QFileDialog, QMessageBox, QSplitter, QDialog)
from character_library import ROOT
from ai_image_dialog import GenerationDialog
from batch_image_dialog import BatchDialog
from image_review_dialog import ReviewDialog
from batch_image_engine import select_jobs
from cinematic_director import DirectorDialog
from ai_director_dialog import AIDirectorDialog
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QInputDialog, QComboBox, QLineEdit, QFormLayout, QDialogButtonBox, QAbstractItemView


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def scene_key(scene):
    # Avoid silently attaching old images to different regenerated scenes.
    return hashlib.sha256(json.dumps(scene, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class ImageStudio(QMainWindow):
    def __init__(self, context):
        super().__init__()
        self.context = context
        self.root = None
        self.scenes = []
        self.records = {}
        self.current = None
        self.setWindowTitle('PS Media Studio | Image Studio v0.6.7 Phase 1')
        self.resize(1250, 820)
        base = QWidget(); self.setCentralWidget(base); layout = QVBoxLayout(base)
        layout.addWidget(QLabel('IMAGE STUDIO | Scene visual production', objectName='heading'))
        self.info = QLabel(); self.info.setTextFormat(Qt.PlainText); layout.addWidget(self.info)
        self.progress = QLabel(); layout.addWidget(self.progress)
        split = QSplitter(); layout.addWidget(split, 1)
        left = QWidget(); l = QVBoxLayout(left); split.addWidget(left)
        l.addWidget(QLabel('Storyboard scenes'))
        self.scene_list = QListWidget(); l.addWidget(self.scene_list)
        self.button(l, 'Reload saved storyboard', self.refresh)
        middle = QWidget(); m = QVBoxLayout(middle); split.addWidget(middle)
        m.addWidget(QLabel('Lyrics and concept'))
        self.lyrics = QPlainTextEdit(); self.lyrics.setReadOnly(True); m.addWidget(self.lyrics, 1)
        m.addWidget(QLabel('Image prompt (editable)'))
        self.prompt = QPlainTextEdit(); m.addWidget(self.prompt, 2)
        self.button(m, 'Save prompt', self.save_prompt)
        self.button(m, 'Copy prompt', lambda: QApplication.clipboard().setText(self.prompt.toPlainText()))
        self.button(m, 'Character references', self.references)
        self.button(m, 'Cinematic Director', self.open_director)
        self.button(m, 'AI Director - full song', self.open_ai_director)
        self.button(m, 'Generate AI image', self.generate_ai)
        self.button(l, 'Batch image production', self.open_batch)
        self.button(l, 'Image review / quality control', self.open_review)
        self.button(l, 'Motion Studio / offline video', self.open_motion)
        right = QWidget(); r = QVBoxLayout(right); split.addWidget(right)
        self.preview = QLabel('Select an image'); self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumSize(280, 240); r.addWidget(self.preview, 2)
        self.variants = QListWidget(); self.variants.setIconSize(QSize(80, 60)); r.addWidget(self.variants, 1)
        self.button(r, 'Import image variations', self.import_images)
        self.button(r, 'Set as final image', self.select_final)
        self.button(r, 'Remove variation', self.remove_image)
        self.button(r, 'Export final HD / 4K', self.export_final)
        split.setSizes([230, 420, 520])
        self.scene_list.currentRowChanged.connect(self.show_scene)
        self.variants.currentRowChanged.connect(self.show_preview)
        self.prompt.textChanged.connect(self.prompt_changed)
        self.setStyleSheet('QWidget{background:#111927;color:#e6edf7;font-size:14px;} QLabel#heading{color:#f2c75c;font-size:24px;font-weight:bold;} QListWidget,QPlainTextEdit{background:#1b2738;border:1px solid #344356;} QPushButton{background:#d5a62e;color:#111927;padding:10px;font-weight:bold;border-radius:5px;} QListWidget::item:selected{background:#344b65;}')
        context.changed.connect(self.refresh)
        self.refresh()

    def button(self, layout, name, action):
        b = QPushButton(name); b.clicked.connect(action); layout.addWidget(b)

    def error(self, e):
        QMessageBox.warning(self, 'Image Studio', str(e))

    def persist(self):
        p = self.root / 'images' / 'image_manifest.json'
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix('.tmp')
        tmp.write_text(json.dumps({'schema_version':1, 'scenes':self.records}, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(p)

    def refresh(self):
        self.scene_list.blockSignals(True); self.variants.blockSignals(True); self.prompt.blockSignals(True)
        self.current = None; self.root = None; self.scenes = []; self.records = {}
        self.scene_list.clear(); self.variants.clear(); self.lyrics.clear(); self.prompt.clear(); self.preview.setText('Select an image')
        self.scene_list.blockSignals(False); self.variants.blockSignals(False); self.prompt.blockSignals(False)
        self.info.setText('Open a saved project and save its storyboard first.')
        self.progress.setText('0 scenes')
        if not self.context.path: return
        try:
            root = self.context.path.parent
            scenes = read_json(root/'storyboard'/'storyboard.json')['scenes']
            manifest = root/'images'/'image_manifest.json'
            records = read_json(manifest)['scenes'] if manifest.exists() else {}
            if not isinstance(records, dict) or not isinstance(scenes, list): raise ValueError('Invalid project image data')
            self.root = root; self.scenes = scenes; self.records = records
            self.info.setText(f"Active project: {self.context.data.get('title','')} | {self.context.data.get('language','')}")
            self.update_labels()
            if scenes: self.scene_list.setCurrentRow(0)
        except FileNotFoundError: pass
        except Exception as e: self.error(e)

    def record(self):
        if self.root is None:
            raise ValueError('Open a saved project first.')
        if self.current is None:
            raise ValueError('Select a storyboard scene first.')
        if not 0 <= self.current < len(self.scenes):
            raise ValueError('Invalid storyboard scene.')
        s = self.scenes[self.current]
        return self.records.setdefault(
            scene_key(s),
            {
                'scene': s['scene'],
                'prompt': s.get('image_prompt', ''),
                'variations': [],
                'final': None
            }
        )

    def image_path(self, value):
        p = (self.root / value).resolve()
        if not p.is_relative_to((self.root/'images').resolve()): raise ValueError('Invalid image path')
        return p

    def update_labels(self):
        row = self.scene_list.currentRow(); self.scene_list.blockSignals(True); self.scene_list.clear(); done = 0
        for s in self.scenes:
            d = self.records.get(scene_key(s), {}); final = d.get('final')
            ready = bool(final and self.image_path(final).is_file()); done += ready
            self.scene_list.addItem(f"{s['scene']:03} | {s.get('section','')} | {'Ready' if ready else 'Pending'}")
        self.scene_list.setCurrentRow(row); self.scene_list.blockSignals(False)
        self.progress.setText(f'{done} / {len(self.scenes)} scenes ready')

    def show_scene(self, row):
        self.current = row if 0 <= row < len(self.scenes) else None
        if self.current is None: return
        s = self.scenes[row]; d = self.record()
        self.lyrics.setPlainText(str(s.get('lyrics',''))+'\n\n'+str(s.get('concept','')))
        self.prompt.blockSignals(True); self.prompt.setPlainText(d['prompt']); self.prompt.blockSignals(False)
        self.load_variants()

    def prompt_changed(self):
        if self.current is None: return
        self.record()['prompt'] = self.prompt.toPlainText()
        self.statusBar().showMessage('Prompt edited. Click Save prompt to keep changes.')

    def save_prompt(self):
        try: self.record(); self.persist(); self.statusBar().showMessage('Prompt saved', 3000)
        except Exception as e: self.error(e)

    def load_variants(self):
        self.variants.clear(); self.preview.setText('Select an image'); d = self.record()
        for value in d['variations']:
            p = self.image_path(value); item = QListWidgetItem(('FINAL | ' if value == d['final'] else '')+p.name)
            item.setData(Qt.UserRole, value)
            reader = QImageReader(str(p)); reader.setScaledSize(QSize(80,60)); pix = QPixmap.fromImage(reader.read())
            if not pix.isNull(): item.setIcon(QIcon(pix))
            self.variants.addItem(item)
        if self.variants.count(): self.variants.setCurrentRow(0)

    def show_preview(self, row):
        item = self.variants.item(row) if row >= 0 else None
        if self.root is None or not item: self.preview.setText('Select an image'); return
        pix = QPixmap(str(self.image_path(item.data(Qt.UserRole))))
        if pix.isNull(): self.preview.setText('Image missing or unreadable'); return
        self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def import_images(self):
        try:
            d = self.record(); paths,_ = QFileDialog.getOpenFileNames(self,'Import scene images','','Images (*.png *.jpg *.jpeg *.webp)')
            if not paths: return
            folder = self.root/'images'/f"scene_{d['scene']:03}"; folder.mkdir(parents=True,exist_ok=True)
            for value in paths:
                p = Path(value)
                if QPixmap(str(p)).isNull(): self.error(f'Unreadable image: {p.name}'); continue
                dest = folder/(uuid.uuid4().hex[:12]+p.suffix.lower()); shutil.copy2(p,dest)
                d['variations'].append(dest.relative_to(self.root).as_posix())
            self.persist(); self.load_variants(); self.update_labels()
        except Exception as e: self.error(e)

    def select_final(self):
        try:
            d = self.record(); item = self.variants.currentItem()
            if not item: raise ValueError('Select an image variation first.')
            value = item.data(Qt.UserRole)
            if QPixmap(str(self.image_path(value))).isNull(): raise ValueError('Image is unreadable.')
            d['final'] = value; self.persist(); self.load_variants(); self.update_labels()
        except Exception as e: self.error(e)

    def remove_image(self):
        try:
            d = self.record(); item = self.variants.currentItem()
            if not item: return
            if QMessageBox.question(self,'Remove variation','Remove from this scene? The copied file will be retained.') != QMessageBox.Yes: return
            value = item.data(Qt.UserRole); d['variations'].remove(value)
            if d['final'] == value: d['final'] = None
            self.persist(); self.load_variants(); self.update_labels()
        except Exception as e: self.error(e)

    def references(self):
        dialog = QDialog(self); dialog.setWindowTitle('Project character references'); dialog.resize(650,500); layout = QVBoxLayout(dialog)
        text = QPlainTextEdit(self.context.character_prompt()); text.setReadOnly(True); layout.addWidget(text)
        refs = QListWidget(); refs.setIconSize(QSize(100,100)); layout.addWidget(refs)
        for p in self.context.data.get('characters', []):
            ident = str(p.get('id',''))
            if not ident or Path(ident).name != ident or ident in ('.','..'): continue
            for file in sorted((ROOT/ident/'images').glob('*')):
                if not file.is_file(): continue
                pix = QPixmap(str(file))
                if pix.isNull(): continue
                item = QListWidgetItem(QIcon(pix.scaled(100,100,Qt.KeepAspectRatio)), f"{p.get('name','')} | {file.name}"); item.setData(Qt.UserRole,str(file)); refs.addItem(item)
        self.button(layout,'Copy selected reference path',lambda: QApplication.clipboard().setText(refs.currentItem().data(Qt.UserRole)) if refs.currentItem() else None)
        dialog.exec()

    def scene_character_options(self, record):
        dialog = QDialog(self)
        dialog.setWindowTitle('Scene character direction')
        dialog.resize(700, 600)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel('Select reference images for this scene only (maximum 8).'))
        refs = QListWidget()
        refs.setIconSize(QSize(80, 80))
        refs.setSelectionMode(QAbstractItemView.MultiSelection)
        layout.addWidget(refs)
        previous = record.get('character_direction', {})
        selected = previous.get('references', [])
        for profile in self.context.data.get('characters', []):
            if not isinstance(profile, dict): continue
            ident = str(profile.get('id', ''))
            if not ident or Path(ident).name != ident or ident in ('.', '..'): continue
            folder = ROOT / ident
            try:
                live = read_json(folder / 'profile.json')
            except (OSError, ValueError):
                continue
            for name in live.get('images', []):
                if not isinstance(name, str) or Path(name).name != name: continue
                path = (folder / 'images' / name).resolve()
                if not path.is_relative_to((folder / 'images').resolve()): continue
                pix = QPixmap(str(path))
                if pix.isNull(): continue
                item = QListWidgetItem(QIcon(pix), f"{live.get('name', ident)} | {name}")
                item.setData(Qt.UserRole, (ident, name, str(path), live))
                refs.addItem(item)
                item.setSelected([ident, name] in selected)
        if not refs.count():
            layout.addWidget(QLabel('No saved references found. Add characters to the project first.'))
        form = QFormLayout(); layout.addLayout(form)
        expression = QComboBox(); expression.addItems(['Natural', 'Prayerful', 'Joyful', 'Worshipful', 'Sad', 'Peaceful'])
        shot = QComboBox(); shot.addItems(['Follow scene prompt', 'Wide shot', 'Medium shot', 'Close-up', 'Full body', 'Over the shoulder'])
        costume = QLineEdit(previous.get('costume', '')); costume.setPlaceholderText('Blank = preserve reference clothing')
        expression.setCurrentText(previous.get('expression', 'Natural'))
        shot.setCurrentText(previous.get('shot', 'Follow scene prompt'))
        form.addRow('Expression', expression); form.addRow('Camera shot', shot); form.addRow('Costume override', costume)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        if not dialog.exec(): return None
        items = refs.selectedItems()
        if len(items) > 8: raise ValueError('Select at most eight reference images.')
        blobs = []; descriptions = []; ids = []
        for i, item in enumerate(items, 1):
            ident, name, path, profile = item.data(Qt.UserRole)
            image = QImage(path)
            if image.isNull(): raise ValueError('Reference image is unreadable.')
            image = image.scaled(1024, 1024, Qt.KeepAspectRatio, Qt.SmoothTransformation) if max(image.width(), image.height()) > 1024 else image
            buffer = QBuffer(); buffer.open(QIODevice.WriteOnly)
            if not image.save(buffer, 'PNG'): raise ValueError('Cannot encode reference.')
            blobs.append(bytes(buffer.data())); ids.append([ident, name])
            descriptions.append(f"Reference {i}: {profile.get('name', ident)}. {profile.get('appearance', '')}. {profile.get('clothing', '')}")
        direction = {'references': ids, 'expression': expression.currentText(), 'shot': shot.currentText(), 'costume': costume.text().strip()}
        extra = '\n'.join(descriptions)
        if blobs:
            extra += '\nCreate a new scene, not a collage. Preserve the identity, facial features and hairstyle of each selected character. Multiple references of the same named character depict one person.'
        extra += '\nExpression: ' + direction['expression']
        if direction['shot'] != 'Follow scene prompt': extra += '\nCamera: ' + direction['shot']
        extra += '\nCostume: ' + (direction['costume'] or 'Preserve reference clothing when supplied.')
        return direction, extra, blobs

    def open_director(self):
        try:
            d = self.record()
            dialog = DirectorDialog(self.scenes[self.current], d.get('cinematic_direction', {}), self.context.character_prompt(), self)
            if not dialog.exec(): return
            if QMessageBox.question(self, 'Apply cinematic prompt', 'Replace the current scene prompt? Existing images will be kept.') != QMessageBox.Yes: return
            d['cinematic_direction'] = dialog.values
            self.prompt.setPlainText(dialog.prompt)
            self.persist()
            self.statusBar().showMessage('Cinematic direction saved', 3000)
        except Exception as e: self.error(e)

    def open_ai_director(self):
        try:
            self.record()
            root = self.root
            keys = [scene_key(s) for s in self.scenes]
            dialog = AIDirectorDialog(dict(self.context.data), list(self.scenes), self.context.character_prompt(), self, root=root, existing=[self.records.get(scene_key(s),{}) for s in self.scenes], protected=[s['scene'] for s in self.scenes if self.records.get(scene_key(s),{}).get('final')])
            if not dialog.exec(): return
            if root != self.root or keys != [scene_key(s) for s in self.scenes]:
                raise ValueError('Project or storyboard changed. Reopen director.')
            import copy
            old = self.records
            updated = copy.deepcopy(old)
            for s, row in zip(self.scenes, dialog.plan['scenes']):
                d = updated.setdefault(scene_key(s), {'scene':s['scene'],'variations':[],'final':None})
                if dialog.keep.isChecked() and d.get('final'): continue
                d['prompt'] = row['image_prompt']
                d['ai_direction'] = dict(row, story=dialog.plan['story'], continuity=dialog.plan['continuity'], usage=dialog.usage)
            self.records = updated
            try: self.persist()
            except Exception:
                self.records = old
                raise
            self.show_scene(self.current)
            self.statusBar().showMessage('AI director prompts saved. Existing images retained.', 5000)
        except Exception as e: self.error(e)

    def open_motion(self):
        try:
            self.record(); self.persist()
            from motion_studio import MotionStudio
            MotionStudio(self, scene_key).exec()
        except Exception as e: self.error(e)

    def open_review(self):
        try:
            self.record(); self.persist()
            ReviewDialog(self, scene_key).exec()
            self.update_labels(); self.show_scene(self.current if self.current is not None else -1)
        except Exception as e: self.error(e)

    def open_batch(self):
        try:
            self.record()
            self.persist()
            jobs = select_jobs(self.scenes, self.records, scene_key)
            if not jobs:
                QMessageBox.information(self, 'Batch', 'No scenes without existing images. Review existing variations first.')
                return
            if QMessageBox.question(self, 'Common references', 'Choose common reference images for ALL selected scenes? Select only scenes that should use these references. Scene-specific reference settings are not used in this phase.') != QMessageBox.Yes:
                return
            options = self.scene_character_options({})
            if options is None: return
            direction, extra, blobs = options
            root = self.root
            def save_image(job, data):
                k, number, prompt = job
                if self.root != root: raise ValueError('Project changed during production.')
                manifest = root/'images'/'image_manifest.json'
                disk = read_json(manifest)['scenes']
                if disk != self.records: raise ValueError('Image manifest changed externally. Reload before continuing.')
                d = self.records.get(k, {})
                if d.get('final') or d.get('variations'): raise ValueError('Scene already has images. Batch stopped to protect them.')
                image = QImage.fromData(data)
                if image.isNull(): raise ValueError('Provider returned unreadable image.')
                folder = root/'images'/f'scene_{number:03}'
                folder.mkdir(parents=True, exist_ok=True)
                dest = folder/(uuid.uuid4().hex[:12]+'.png')
                if not image.save(str(dest), 'PNG'): raise IOError('Cannot save generated image.')
                old = self.records.get(k)
                self.records[k] = dict(d, scene=number, prompt=prompt, final=None, variations=[dest.relative_to(root).as_posix()], character_direction=direction)
                try: self.persist()
                except Exception:
                    if old is None: self.records.pop(k, None)
                    else: self.records[k] = old
                    raise
            dialog = BatchDialog(jobs, save_image, blobs, extra, self)
            dialog.exec()
            self.update_labels()
            self.show_scene(self.current if self.current is not None else -1)
        except Exception as e: self.error(e)

    def generate_ai(self):
        try:
            d = self.record(); prompt = self.prompt.toPlainText().strip()
            if not prompt: raise ValueError('Enter a scene prompt first.')
            options = self.scene_character_options(d)
            if options is None: return
            direction, extra, blobs = options
            d['character_direction'] = direction
            self.persist()
            dialog = GenerationDialog(prompt + '\n' + extra, self, references=blobs)
            if not dialog.exec(): return
            image = QImage.fromData(dialog.data)
            if image.isNull(): raise ValueError('Provider returned unreadable image')
            folder = self.root/'images'/f"scene_{d['scene']:03}"; folder.mkdir(parents=True, exist_ok=True)
            dest = folder/(uuid.uuid4().hex[:12]+'.png')
            if not image.save(str(dest)): raise IOError('Cannot save generated image')
            d['variations'].append(dest.relative_to(self.root).as_posix())
            self.persist(); self.load_variants(); self.update_labels()
        except Exception as e: self.error(e)

    def export_final(self):
        try:
            d=self.record()
            if not d['final']: raise ValueError('Set a final image first.')
            choice, ok=QInputDialog.getItem(self,'Export size','Output size (may upscale)', ['1920 x 1080','3840 x 2160'],0,False)
            if not ok: return
            w,h=map(int,choice.split(' x ')); im=QImage(str(self.image_path(d['final'])))
            if im.isNull(): raise ValueError('Final image unreadable')
            mode, ok = QInputDialog.getItem(self,'Framing','Choose framing', ['Fit (preserve full image)','Fill (crop edges)','Blur background'],0,False)
            if not ok: return
            if mode.startswith('Fill'):
                im=im.scaled(w,h,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation)
                im=im.copy((im.width()-w)//2,(im.height()-h)//2,w,h)
            else:
                canvas=QImage(w,h,QImage.Format_RGB32); canvas.fill(QColor('#111927'))
                painter=QPainter(canvas)
                if mode.startswith('Blur'):
                    bg=im.scaled(w,h,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation)
                    bg=bg.copy((bg.width()-w)//2,(bg.height()-h)//2,w,h)
                    bg=bg.scaled(24,14,Qt.IgnoreAspectRatio,Qt.SmoothTransformation).scaled(w,h,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                    painter.drawImage(0,0,bg)
                fg=im.scaled(w,h,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                painter.drawImage((w-fg.width())//2,(h-fg.height())//2,fg); painter.end(); im=canvas
            path,_=QFileDialog.getSaveFileName(self,'Export image',f'scene_{d["scene"]:03}_{w}.png','PNG (*.png)')
            if path and not im.save(path,'PNG'): raise IOError('Export failed')
        except Exception as e: self.error(e)
