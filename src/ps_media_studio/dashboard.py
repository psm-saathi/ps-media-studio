import sys
from pathlib import Path
from PySide6.QtCore import Qt
from project_context import ProjectContext
from animation_workspace import AnimationWorkspace
from timeline_studio import TimelineStudio
from pro_export_studio import ProExportStudio
from publishing_studio import PublishingStudio
from lyrics_studio import LyricsStudio
from image_studio import ImageStudio
from character_library import CharacterLibrary
from project_manager import ProjectManager
from audio_workspace import AudioWorkspace
from storyboard_workspace import StoryboardWorkspace
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QGridLayout, QLabel, QPushButton, QFrame, QMessageBox, QScrollArea)

HERE = Path(__file__).resolve().parent
BRAND = HERE.parents[1] / 'assets' / 'branding'
MODULES = [
    ('Projects & Lyrics', 'Create, open and save projects, audio and lyrics.', 'project_manager.py'),
    ('Audio Studio', 'Play audio, view waveform and detect beats.', 'audio_workspace.py'),
    ('Storyboard', 'Plan scenes from song lyrics.', 'storyboard_workspace.py'),
    ('Character Library', 'Manage consistent visual characters.', 'character_library.py'),
    ('Animation Studio', 'Plan character shots and reference images.', 'animation_workspace.py'),
    ('Image Studio', 'Create and organize scene images.', 'image_studio.py'),
    ('Lyrics Studio', 'Import, synchronize and export multilingual subtitles.', 'lyrics_studio.py'),
    ('Timeline / Assembly', 'Edit scene timing, view waveform and assemble offline.', 'assembly_studio.py'),
    ('Publishing', 'Prepare SEO, credits, chapters and thumbnails.', 'publishing_studio.py'),
    ('Export', 'Professional delivery presets and watermark.', 'pro_export_studio.py'),
]

class Dashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.context = ProjectContext(self)
        self.characters = CharacterLibrary()
        self.manager = ProjectManager(self.context)
        self.audio = AudioWorkspace(context=self.context)
        self.storyboard = StoryboardWorkspace(self.context)
        self.images = ImageStudio(self.context)
        self.setWindowTitle('PS Media Studio | Unified Dashboard v0.6.9 Phase 1')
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
        nav.addWidget(QLabel('Prosikhyono Saathi\nVersion 0.6.9 Phase 1'))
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
        content.addWidget(QLabel('10 available modules', objectName='gold'))
        self.active = QLabel("No active project. Open or create a project.")
        self.active.setWordWrap(True)
        self.active.setTextFormat(Qt.TextFormat.PlainText)
        content.addWidget(self.active)
        self.context.changed.connect(self.refresh_project)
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

    def refresh_project(self):
        data = self.context.data
        self.active.setText(f"Active project: {data.get('title', '')} | Language: {data.get('language', '')} | Audio: {'Ready' if self.context.audio_path() else 'Not available'}")

    def launch(self, script):
        if script == 'animation_workspace.py':
            try: AnimationWorkspace(self.context,self).exec()
            except Exception as e: QMessageBox.warning(self, 'Animation Studio', str(e))
            return
        if script == 'publishing_studio.py':
            PublishingStudio(self.context,self).exec()
            return
        if script == 'pro_export_studio.py':
            ProExportStudio(self.context,self).exec()
            return
        if script == 'lyrics_studio.py':
            try: LyricsStudio(self.context, self).exec()
            except Exception as e: QMessageBox.warning(self, 'Lyrics Studio', str(e))
            return
        if script == 'assembly_studio.py':
            TimelineStudio(self.context, self).exec()
            return
        window = {'character_library.py': self.characters, 'project_manager.py': self.manager, 'audio_workspace.py': self.audio, 'storyboard_workspace.py': self.storyboard, 'image_studio.py': self.images}[script]
        if script == 'image_studio.py' and not window.isVisible():
            window.refresh()
        window.show()
        window.raise_()
        window.activateWindow()

    def closeEvent(self, event):
        if self.audio.worker and self.audio.worker.isRunning():
            QMessageBox.information(self, 'Analysis running', 'Wait for audio analysis to finish.')
            event.ignore()
            return
        if not self.characters.close():
            event.ignore()
            return
        if not self.storyboard.close():
            event.ignore()
            return
        if not self.manager.close():
            event.ignore()
            return
        if not self.images.close() or not self.audio.close():
            event.ignore()
            return
        event.accept()

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = Dashboard()
    window.show()
    sys.exit(app.exec())
