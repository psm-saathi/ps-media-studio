import sys
from pathlib import Path
from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QGridLayout, QLabel, QPushButton, QFrame, QMessageBox, QScrollArea)

HERE = Path(__file__).resolve().parent
BRAND = HERE.parents[1] / 'assets' / 'branding'
MODULES = [
    ('Projects & Lyrics', 'Choose a song, enter lyrics and save a project.', 'main.py'),
    ('Audio Studio', 'Play audio, view waveform and detect beats.', 'audio_workspace.py'),
    ('Storyboard', 'Plan scenes from song lyrics.', None),
    ('Character Library', 'Manage consistent visual characters.', None),
    ('Image Studio', 'Create and organize scene images.', None),
    ('Video Studio', 'Prepare video clips for each scene.', None),
    ('Timeline', 'Arrange scenes and synchronize lyrics.', None),
    ('Export', 'Render and export your music video.', None),
]

class Dashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.processes = {}
        self.setWindowTitle('PS Media Studio | Unified Dashboard v0.2.2')
        self.resize(1150, 800)
        self.setMinimumSize(780, 550)
        self.setWindowIcon(QIcon(str(BRAND / 'ps-media-studio-app-icon.ico')))
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(18)
        sidebar = QFrame(objectName='panel')
        sidebar.setFixedWidth(205)
        nav = QVBoxLayout(sidebar)
        nav.setSpacing(8)
        logo = QLabel()
        pix = QPixmap(str(BRAND / 'ps-media-studio-app-icon.png'))
        if not pix.isNull():
            logo.setPixmap(pix.scaled(90, 90, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nav.addWidget(logo)
        name = QLabel('PS MEDIA STUDIO', objectName='gold')
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nav.addWidget(name)
        home = QPushButton('Dashboard')
        home.clicked.connect(lambda: self.statusBar().showMessage('Dashboard ready'))
        nav.addWidget(home)
        for title, desc, script in MODULES:
            b = QPushButton(title)
            b.setEnabled(script is not None)
            if script:
                b.clicked.connect(lambda checked=False, s=script: self.launch(s))
            nav.addWidget(b)
        nav.addStretch()
        nav.addWidget(QLabel('Prosikhyono Saathi\nVersion 0.2.2'))
        layout.addWidget(sidebar)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        content = QVBoxLayout(body)
        content.setContentsMargins(8, 8, 8, 8)
        content.setSpacing(16)
        content.addWidget(QLabel('CREATIVE WORKSPACE', objectName='heading'))
        tagline = QLabel('Create with Purpose. Communicate with Creativity. Serve with Love.')
        tagline.setWordWrap(True)
        content.addWidget(tagline)
        content.addWidget(QLabel('2 available modules  |  6 planned modules', objectName='gold'))
        grid = QGridLayout()
        grid.setSpacing(14)
        for i, (title, desc, script) in enumerate(MODULES):
            card = QFrame(objectName='panel')
            v = QVBoxLayout(card)
            v.setContentsMargins(18, 16, 18, 16)
            v.addWidget(QLabel(title, objectName='gold'))
            detail = QLabel(desc)
            detail.setWordWrap(True)
            v.addWidget(detail)
            v.addStretch()
            button = QPushButton('Open module' if script else 'Coming soon')
            button.setEnabled(script is not None)
            if script:
                button.clicked.connect(lambda checked=False, s=script: self.launch(s))
            v.addWidget(button)
            grid.addWidget(card, i // 2, i % 2)
        content.addLayout(grid)
        content.addStretch()
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        self.statusBar().showMessage('Ready | PS Media Studio')
        self.setStyleSheet('''
            QWidget { background: #111927; color: #e6edf7; font-family: Segoe UI; font-size: 14px; }
            QFrame#panel { background: #1b2738; border: 1px solid #344356; border-radius: 12px; }
            QLabel { background: transparent; }
            QLabel#heading { color: #f2c75c; font-size: 27px; font-weight: bold; }
            QLabel#gold { color: #f2c75c; font-size: 16px; font-weight: bold; }
            QPushButton { background: #d5a62e; color: #111927; padding: 10px; border: none; border-radius: 7px; font-weight: bold; }
            QPushButton:hover { background: #f2c75c; }
            QPushButton:disabled { background: #303e50; color: #a5b2c3; }
        ''')

    def launch(self, script):
        if script in self.processes:
            self.statusBar().showMessage('Module already running: ' + script)
            return
        path = HERE / script
        if not path.is_file():
            QMessageBox.warning(self, 'Missing module', str(path))
            return
        p = QProcess(self)
        p.setProgram(sys.executable)
        p.setArguments([str(path)])
        p.setWorkingDirectory(str(HERE.parents[1]))
        p.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedChannels)
        self.processes[script] = p
        p.finished.connect(lambda code, status: self.finished(script, code))
        p.errorOccurred.connect(lambda error: self.failed(script, p.errorString()))
        p.start()
        self.statusBar().showMessage('Opening ' + script)

    def finished(self, script, code):
        p = self.processes.pop(script, None)
        if p:
            p.deleteLater()
        self.statusBar().showMessage(f'{script} closed (exit code {code})')

    def failed(self, script, message):
        self.statusBar().showMessage(message)
        p = self.processes.get(script)
        if p and p.state() == QProcess.ProcessState.NotRunning:
            self.finished(script, -1)
        QMessageBox.warning(self, 'Module error', message)

    def closeEvent(self, event):
        if self.processes:
            QMessageBox.information(self, 'Modules open', 'Close the open module windows before closing the dashboard.')
            event.ignore()
        else:
            event.accept()

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = Dashboard()
    window.show()
    sys.exit(app.exec())
