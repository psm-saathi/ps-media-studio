"""Phase 1: sequential production using the existing provider worker."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QLabel, QPushButton, QProgressBar, QMessageBox,
                               QListWidget, QListWidgetItem, QAbstractItemView, QCheckBox,
                               QWidget, QVBoxLayout, QHBoxLayout, QTabWidget, QFormLayout,
                               QScrollArea, QLineEdit, QPlainTextEdit)
from ai_image_dialog import GenerationDialog, Worker
from ai_image_engine import HOME
from batch_image_engine import budget_check


class BatchDialog(GenerationDialog):
    def __init__(self, jobs, save_image, references=(), extra='', parent=None):
        super().__init__('Batch', parent, references)
        self.jobs = jobs
        self.save_image = save_image
        self.extra = extra
        self.active = False
        self.paused = False
        self.stopping = False
        self.queue = []
        self.completed = 0
        self.total = 0
        self.setWindowTitle('Batch Image Production | v0.6.6 Phase 2')
        self.resize(1000, 720)
        self.states = {j[0]: 'Pending' for j in jobs}
        self.previews = {}
        self.scenes = QListWidget()
        self.scenes.setSelectionMode(QAbstractItemView.MultiSelection)
        for _, number, _ in jobs:
            item = QListWidgetItem(f'Scene {number:03} | Pending')
            self.scenes.addItem(item); item.setSelected(True)
        # Move the inherited form into a scrollable settings tab.
        f = self.layout()
        settings = QWidget(); sf = QFormLayout(settings)
        while f.rowCount():
            row = f.takeRow(0)
            label = row.labelItem.widget() if row.labelItem else None
            field = row.fieldItem.widget() if row.fieldItem else None
            if field is not None and field not in (self.go, self.note):
                if label is not None: sf.addRow(label, field)
                else: sf.addRow(field)
            elif label is not None: label.deleteLater()
        tabs = QTabWidget(); f.addRow(tabs)
        production = QWidget(); layout = QVBoxLayout(production)
        tabs.addTab(production, 'Production')
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(settings)
        tabs.addTab(scroll, 'Provider / budget')
        self.search = QLineEdit(); self.search.setPlaceholderText('Filter by scene number or status')
        layout.addWidget(self.search)
        self.search.textChanged.connect(self.filter_scenes)
        buttons = QHBoxLayout(); layout.addLayout(buttons)
        for name, action in [('Select visible', True), ('Deselect visible', False)]:
            button = QPushButton(name); buttons.addWidget(button)
            button.clicked.connect(lambda checked=False, value=action: self.select_visible(value))
        self.selection_buttons = [buttons.itemAt(i).widget() for i in range(buttons.count())]
        body = QHBoxLayout(); layout.addLayout(body, 1); body.addWidget(self.scenes, 1)
        self.preview = QLabel('Latest saved image'); self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(300, 170); body.addWidget(self.preview, 2)
        self.summary = QLabel(); layout.addWidget(self.summary)
        self.bar = QProgressBar(); layout.addWidget(self.bar)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); tabs.addTab(self.log, 'Production log')
        f.addRow(self.note)
        self.go.setText('Start selected scenes'); f.addRow(self.go)
        self.pause = QPushButton('Pause after current image'); self.pause.setEnabled(False)
        self.pause.clicked.connect(self.toggle_pause); f.addRow(self.pause)
        self.stop = QPushButton('Stop after current image'); self.stop.setEnabled(False)
        self.stop.clicked.connect(self.stop_batch); f.addRow(self.stop)
        self.retry = QPushButton('Retry failed scene'); self.retry.setEnabled(False)
        self.retry.clicked.connect(self.retry_failed); f.addRow(self.retry)
        self.scenes.itemSelectionChanged.connect(self.update_summary)
        self.cost.valueChanged.connect(self.update_summary)
        self.provider.currentTextChanged.connect(self.update_summary)
        self.note.setText('Images remain unapproved. Pause and stop take effect after the current request.')
        self.update_summary()

    def filter_scenes(self, *_):
        query = self.search.text().strip().lower()
        for i in range(self.scenes.count()):
            item = self.scenes.item(i); item.setHidden(query not in item.text().lower())

    def select_visible(self, selected):
        for i in range(self.scenes.count()):
            item = self.scenes.item(i)
            if not item.isHidden() and self.states[self.jobs[i][0]] != 'Saved': item.setSelected(selected)

    def update_summary(self, *_):
        count = sum(self.states[self.jobs[self.scenes.row(i)][0]] != 'Saved' for i in self.scenes.selectedItems())
        cost = 0 if self.provider.currentText() == 'ComfyUI' else count*self.cost.value()
        self.summary.setText(f'{count} selected (including hidden) | Estimated API cost INR {cost:.2f}')

    def mark(self, job, status):
        k, number, _ = job; self.states[k] = status
        i = next(i for i,j in enumerate(self.jobs) if j[0] == k)
        self.scenes.item(i).setText(f'Scene {number:03} | {status}')
        self.log.appendPlainText(f'Scene {number:03}: {status}')
        self.filter_scenes(); self.update_summary()

    def retry_failed(self):
        if self.active or self.busy(): return
        for i,j in enumerate(self.jobs): self.scenes.item(i).setSelected(self.states[j[0]] == 'Failed')
        self.start()

    def start(self):
        if self.active or self.busy(): return
        selected = [self.jobs[self.scenes.row(i)] for i in self.scenes.selectedItems() if self.states[self.jobs[self.scenes.row(i)][0]] != 'Saved']
        if not selected:
            QMessageBox.warning(self, 'Select scenes', 'Select at least one scene.'); return
        provider = self.provider.currentText()
        if self.references and provider != 'OpenAI':
            QMessageBox.warning(self, 'References', 'Selected references require OpenAI.'); return
        try:
            total = 0 if provider == 'ComfyUI' else budget_check(HOME, self.cost.value(), self.limit.value(), len(selected))
        except Exception as e:
            QMessageBox.warning(self, 'Budget', str(e)); return
        if QMessageBox.question(self, 'Confirm batch', f'Generate {len(selected)} images? Estimated API cost INR {total:.2f}. Actual charges may differ. {len(self.references)} common references per request. Images remain unapproved.') != QMessageBox.Yes: return
        self.settings.setValue('provider_v063', provider)
        self.settings.setValue('workflow', self.workflow.text())
        self.args = (self.model.currentText().strip(), self.workflow.text(), self.cost.value(), self.limit.value(), self.aspect.currentText(), self.negative.text(), self.quality.currentText(), self.references)
        self.batch_provider = provider
        self.queue = selected; self.total = len(selected); self.completed = 0
        self.active = True; self.paused = False; self.stopping = False
        self.bar.setRange(0, self.total); self.bar.setValue(0)
        self.lock_controls(True); self.scenes.setEnabled(False)
        self.pause.setEnabled(True); self.stop.setEnabled(True)
        self.retry.setEnabled(False)
        for button in self.selection_buttons: button.setEnabled(False)
        self.next_job()

    def next_job(self):
        if not self.active: return
        if self.stopping or not self.queue:
            self.finish_batch('Stopped' if self.stopping else 'Completed'); return
        if self.paused:
            self.note.setText('Paused. Resume to continue.'); return
        self.job = self.queue.pop(0)
        _, number, prompt = self.job
        self.mark(self.job, 'Generating')
        self.note.setText(f'Generating scene {number:03} ({self.completed+1}/{self.total})')
        self.worker = Worker((self.batch_provider, prompt+'\n'+self.extra, *self.args))
        self.worker.result.connect(self.success); self.worker.failed.connect(self.failure)
        self.worker.start()

    def success(self, data):
        self.worker.wait()
        try:
            self.save_image(self.job, data)
        except Exception as e:
            self.failure(str(e)); return
        self.mark(self.job, 'Saved')
        pix = QPixmap(); pix.loadFromData(data)
        if not pix.isNull(): self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.completed += 1; self.bar.setValue(self.completed)
        self.scenes.item(next(i for i,j in enumerate(self.jobs) if j[0] == self.job[0])).setSelected(False)
        QTimer.singleShot(0, self.next_job)

    def failure(self, error):
        self.worker.wait()
        self.mark(self.job, 'Failed')
        self.finish_batch('Failed; review provider and budget')
        QMessageBox.warning(self, 'Batch stopped', error+'\nNo automatic retry. Review budget before retrying.')

    def finish_batch(self, message):
        self.active = False; self.paused = False
        self.pause.setEnabled(False); self.stop.setEnabled(False)
        self.pause.setText('Pause after current image')
        self.note.setText(f'{message}. Saved {self.completed}/{self.total} in this run.')
        self.lock_controls(False); self.scenes.setEnabled(True)
        for button in self.selection_buttons: button.setEnabled(True)
        self.retry.setEnabled(any(v == 'Failed' for v in self.states.values()))
        self.update_summary()

    def toggle_pause(self):
        self.paused = not self.paused
        self.pause.setText('Resume' if self.paused else 'Pause after current image')
        if not self.paused and not self.busy(): self.next_job()

    def stop_batch(self):
        self.stopping = True
        if not self.busy(): self.next_job()

    def reject(self):
        if not self.active: super().reject()

    def closeEvent(self, event):
        if self.active: event.ignore()
        else: super().closeEvent(event)
