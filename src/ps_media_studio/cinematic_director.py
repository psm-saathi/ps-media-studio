"""Offline, editable cinematic prompt composer. No network or billing."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QLineEdit,
    QComboBox, QPlainTextEdit, QPushButton, QDialogButtonBox, QLabel)

FIELDS = {
    'style': ('Visual style', 'Cinematic photorealism'),
    'action': ('Visual action / lyric meaning', ''),
    'character': ('Character identity', ''),
    'costume': ('Costume continuity', ''),
    'location': ('Location continuity', ''),
    'lighting': ('Lighting', 'Natural golden light'),
    'emotion': ('Emotion', 'Hope and faith'),
    'camera': ('Camera', 'Medium wide shot'),
    'scripture': ('Bible context (optional)', ''),
}

def compose(values):
    if not values.get('action','').strip():
        raise ValueError('Enter a concrete visual action or lyric interpretation.')
    lines = ['Create one coherent Christian music video frame.']
    for key, (label, _) in FIELDS.items():
        value = values.get(key, '').strip()
        if value: lines.append(f'{label}: {value}.')
    lines += ['Preserve the specified identity, costume and location when references are supplied.',
              'Landscape 16:9 composition. Keep important subjects inside safe framing. No text, no watermark.']
    return '\n'.join(lines)

class DirectorDialog(QDialog):
    def __init__(self, scene, previous, character, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Cinematic Director | v0.6.5'); self.resize(760, 740)
        self.values = None; self.prompt = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Review the lyric and describe the action in English or your preferred language.'))
        lyric = QPlainTextEdit(str(scene.get('lyrics',''))); lyric.setReadOnly(True); lyric.setMaximumHeight(85); layout.addWidget(lyric)
        form = QFormLayout(); layout.addLayout(form); self.fields = {}
        for key, (label, default) in FIELDS.items():
            if key == 'character': default = character
            if key == 'action': default = str(scene.get('concept',''))
            field = QLineEdit(str(previous.get(key, default))); self.fields[key] = field; form.addRow(label, field)
        self.preview = QPlainTextEdit(); layout.addWidget(self.preview, 1)
        self.note = QLabel('Offline composer. No API charges. Reference images are selected during image generation.'); self.note.setWordWrap(True); layout.addWidget(self.note)
        button = QPushButton('Build prompt preview'); button.clicked.connect(self.build); layout.addWidget(button)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); buttons.accepted.connect(self.apply); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
        self.build()
    def build(self):
        try: self.preview.setPlainText(compose({k:v.text() for k,v in self.fields.items()}))
        except ValueError as e: self.note.setText(str(e))
    def apply(self):
        self.values = {k:v.text().strip() for k,v in self.fields.items()}
        try: compose(self.values)
        except ValueError as e: self.note.setText(str(e)); return
        self.prompt = self.preview.toPlainText().strip()
        if not self.prompt: self.note.setText('Build or enter a prompt first.'); return
        self.accept()
