"""Phase 1: sequential production using the existing provider worker."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QLabel, QPushButton, QProgressBar, QMessageBox,
                               QListWidget, QListWidgetItem, QAbstractItemView, QCheckBox)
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
        self.setWindowTitle('Batch Image Production | v0.6.6 Phase 1')
        self.resize(760, 800)
        f = self.layout()
        self.scenes = QListWidget()
        self.scenes.setSelectionMode(QAbstractItemView.MultiSelection)
        self.scenes.setMaximumHeight(150)
        for _, number, _ in jobs:
            item = QListWidgetItem(f'Scene {number:03}')
            self.scenes.addItem(item); item.setSelected(True)
        f.insertRow(0, 'Scenes (select or deselect)', self.scenes)
        self.go.setText('Start selected scenes')
        self.bar = QProgressBar(); f.addRow(self.bar)
        self.pause = QPushButton('Pause after current image'); self.pause.setEnabled(False)
        self.pause.clicked.connect(self.toggle_pause); f.addRow(self.pause)
        self.stop = QPushButton('Stop after current image'); self.stop.setEnabled(False)
        self.stop.clicked.connect(self.stop_batch); f.addRow(self.stop)
        self.note.setText('One image per selected scene. Existing final images are protected. Stop or pause takes effect after the current request. Failed paid requests may consume budget.')

    def start(self):
        if self.active or self.busy(): return
        selected = [self.jobs[self.scenes.row(i)] for i in self.scenes.selectedItems()]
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
        self.next_job()

    def next_job(self):
        if not self.active: return
        if self.stopping or not self.queue:
            self.finish_batch('Stopped' if self.stopping else 'Completed'); return
        if self.paused:
            self.note.setText('Paused. Resume to continue.'); return
        self.job = self.queue.pop(0)
        _, number, prompt = self.job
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
        self.completed += 1; self.bar.setValue(self.completed)
        self.scenes.item(next(i for i,j in enumerate(self.jobs) if j[0] == self.job[0])).setSelected(False)
        QTimer.singleShot(0, self.next_job)

    def failure(self, error):
        self.worker.wait()
        self.finish_batch('Failed: '+error)
        QMessageBox.warning(self, 'Batch stopped', error+'\nNo automatic retry. Review budget before retrying.')

    def finish_batch(self, message):
        self.active = False; self.paused = False
        self.pause.setEnabled(False); self.stop.setEnabled(False)
        self.pause.setText('Pause after current image')
        self.note.setText(f'{message}. Saved {self.completed}/{self.total}. Close and reopen batch to retry remaining scenes.')
        # One run per dialog; reopening refreshes the manifest and prevents duplicate requests.
        self.go.setEnabled(False)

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
