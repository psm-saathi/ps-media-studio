"""PS Media Studio v0.6.4 image generation dialog."""
from PySide6.QtCore import QThread, Signal, QSettings
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QComboBox, QLineEdit, QDoubleSpinBox,
    QPushButton, QLabel, QFileDialog, QMessageBox
)
from ai_image_engine import (
    generate, PROVIDERS, DEFAULT_WORKFLOW, NEGATIVE, SIZES,
    server_ready, api, key, DEFAULT_OPENAI_MODEL, OPENAI_MODELS
)


class Worker(QThread):
    result = Signal(bytes)
    failed = Signal(str)

    def __init__(self, args):
        super().__init__()
        self.args = args

    def run(self):
        try:
            self.result.emit(generate(*self.args))
        except Exception as exc:
            self.failed.emit(str(exc))


class ConnectionWorker(QThread):
    result = Signal(str)
    failed = Signal(str)

    def __init__(self, provider, model):
        super().__init__()
        self.provider = provider
        self.model = model

    def run(self):
        try:
            if self.provider == 'ComfyUI':
                if not server_ready():
                    raise ConnectionError('Start ComfyUI on port 8188.')
                message = 'ComfyUI connected.'
            else:
                response = api('https://api.openai.com/v1/models', headers={
                    'Authorization': 'Bearer ' + key('OPENAI_API_KEY')
                })
                ids = {item['id'] for item in response['data']}
                if self.model not in ids:
                    raise ValueError('API connected, but selected model is not listed.')
                message = 'API connected; model listed. Generation not yet tested.'
            self.result.emit(message)
        except Exception as exc:
            self.failed.emit(str(exc))


class GenerationDialog(QDialog):
    def __init__(self, prompt, parent=None, references=()):
        super().__init__(parent)
        self.prompt = prompt
        self.references = tuple(references)
        self.data = None
        self.worker = None
        self.check_worker = None
        self.settings = QSettings('PS Media', 'Image Studio')
        self.setWindowTitle('AI Image Generator | v0.6.4')
        self.resize(650, 460)
        f = QFormLayout(self)
        self.provider = QComboBox()
        self.provider.addItems(PROVIDERS)
        f.addRow('Provider', self.provider)
        f.addRow('Reference images', QLabel(f'{len(self.references)} selected; uploaded only with OpenAI generation'))
        self.model = QComboBox()
        self.model.setEditable(True)
        f.addRow('Model / endpoint ID', self.model)
        self.workflow = QLineEdit(self.settings.value('workflow', DEFAULT_WORKFLOW, type=str))
        f.addRow('ComfyUI API workflow', self.workflow)
        self.browse = QPushButton('Browse workflow')
        self.browse.clicked.connect(self.browse_workflow)
        f.addRow(self.browse)
        self.aspect = QComboBox()
        self.aspect.addItems(list(SIZES))
        f.addRow('Image format', self.aspect)
        self.quality = QComboBox()
        f.addRow('OpenAI quality', self.quality)
        self.negative = QLineEdit(NEGATIVE)
        f.addRow('Negative prompt (local)', self.negative)
        self.connection = QLabel('Not tested')
        self.connection.setWordWrap(True)
        f.addRow('Connection', self.connection)
        self.check = QPushButton('Test connection')
        self.check.clicked.connect(self.check_server)
        f.addRow(self.check)
        self.cost = QDoubleSpinBox()
        self.cost.setRange(0, 1000)
        self.cost.setDecimals(2)
        f.addRow('Estimated INR per request', self.cost)
        self.limit = QDoubleSpinBox()
        self.limit.setRange(500, 1000)
        self.limit.setValue(750)
        f.addRow('Monthly estimated limit (INR)', self.limit)
        self.note = QLabel('Enter current estimated cost including taxes. Failed requests also reserve budget.')
        self.note.setWordWrap(True)
        f.addRow(self.note)
        self.go = QPushButton('Generate one image')
        self.go.clicked.connect(self.start)
        f.addRow(self.go)
        saved = self.settings.value('provider_v063', 'OpenAI', type=str)
        self.provider.setCurrentText(saved if saved in PROVIDERS else 'OpenAI')
        self.provider.currentIndexChanged.connect(self.defaults)
        self.model.currentTextChanged.connect(self.update_quality)
        self.quality.currentTextChanged.connect(self.invalidate_cost)
        self.aspect.currentTextChanged.connect(self.invalidate_cost)
        self.defaults()

    def browse_workflow(self):
        path, _ = QFileDialog.getOpenFileName(self, 'API workflow', '', 'JSON (*.json)')
        if path:
            self.workflow.setText(path)

    def invalidate_cost(self, *_):
        self.cost.setValue(0)

    def defaults(self, *_):
        provider = self.provider.currentText()
        local = provider == 'ComfyUI'
        openai = provider == 'OpenAI'
        self.model.blockSignals(True)
        self.model.clear()
        models = {'ComfyUI': [''], 'OpenAI': OPENAI_MODELS,
                  'Google Imagen': ['imagen-4.0-generate-001'],
                  'FLUX (fal.ai)': ['fal-ai/flux/dev']}[provider]
        self.model.addItems(models)
        self.model.setCurrentText(DEFAULT_OPENAI_MODEL if openai else models[0])
        self.model.blockSignals(False)
        self.model.setEnabled(not local)
        self.workflow.setEnabled(local)
        self.browse.setEnabled(local)
        self.negative.setEnabled(local)
        self.quality.setEnabled(openai)
        self.cost.setEnabled(not local)
        self.limit.setEnabled(not local)
        self.check.setEnabled(local or openai)
        self.connection.setText('Not tested' if local or openai else 'Connection test not available')
        self.update_quality()

    def update_quality(self, *_):
        previous = self.quality.currentText() or 'medium'
        values = ['low', 'medium', 'high', 'auto']
        if self.model.currentText() in OPENAI_MODELS and self.model.currentText() != 'gpt-image-2':
            values = ['low', 'medium', 'high', 'xhigh', 'max', 'auto']
        self.quality.blockSignals(True)
        self.quality.clear()
        self.quality.addItems(values)
        self.quality.setCurrentText(previous if previous in values else 'medium')
        self.quality.blockSignals(False)
        self.connection.setText('Not tested' if self.provider.currentText() in ('OpenAI', 'ComfyUI') else 'Connection test not available')
        self.invalidate_cost()

    def busy(self):
        return any(w is not None and w.isRunning() for w in (self.worker, self.check_worker))

    def lock_controls(self, locked):
        for widget in (self.provider, self.model, self.workflow, self.browse,
                       self.aspect, self.quality, self.negative, self.check,
                       self.cost, self.limit, self.go):
            widget.setEnabled(not locked)
        if not locked:
            local = self.provider.currentText() == 'ComfyUI'
            openai = self.provider.currentText() == 'OpenAI'
            for widget in (self.workflow, self.browse, self.negative):
                widget.setEnabled(local)
            for widget in (self.model, self.cost, self.limit):
                widget.setEnabled(not local)
            self.quality.setEnabled(openai)
            self.check.setEnabled(local or openai)

    def check_server(self):
        if self.busy():
            return
        self.lock_controls(True)
        self.connection.setText('Checking...')
        self.check_worker = ConnectionWorker(self.provider.currentText(), self.model.currentText().strip())
        self.check_worker.result.connect(self.connection_done)
        self.check_worker.failed.connect(self.connection_done)
        self.check_worker.start()

    def connection_done(self, message):
        self.check_worker.wait()
        self.connection.setText(message)
        self.lock_controls(False)

    def start(self):
        if self.busy():
            return
        provider = self.provider.currentText()
        if self.references and provider != 'OpenAI':
            QMessageBox.warning(self, 'Reference mode', 'Choose OpenAI or reopen without references.')
            return
        if provider != 'ComfyUI' and self.cost.value() <= 0:
            QMessageBox.warning(self, 'Cost required', 'Enter the current estimated cost first.')
            return
        if not self.prompt.strip():
            QMessageBox.warning(self, 'Prompt required', 'Enter an image prompt first.')
            return
        if provider != 'ComfyUI' and QMessageBox.question(self, 'Confirm paid request', f'Generate one image? Estimated INR {self.cost.value():.2f}. {len(self.references)} reference images will be sent. Actual charges may differ.') != QMessageBox.Yes:
            return
        self.settings.setValue('provider_v063', provider)
        self.settings.setValue('workflow', self.workflow.text())
        self.lock_controls(True)
        self.note.setText('Generating one image. Please wait...')
        self.worker = Worker((provider, self.prompt, self.model.currentText().strip(),
                              self.workflow.text(), self.cost.value(), self.limit.value(),
                              self.aspect.currentText(), self.negative.text(), self.quality.currentText(), self.references))
        self.worker.result.connect(self.success)
        self.worker.failed.connect(self.failure)
        self.worker.start()

    def success(self, data):
        self.worker.wait()
        self.data = data
        self.accept()

    def failure(self, error):
        self.worker.wait()
        self.note.setText('Generation failed. Check settings and budget before retrying.')
        self.lock_controls(False)
        QMessageBox.warning(self, 'Generation failed', error)

    def reject(self):
        if not self.busy():
            super().reject()

    def closeEvent(self, event):
        if self.busy():
            event.ignore()
        else:
            super().closeEvent(event)
