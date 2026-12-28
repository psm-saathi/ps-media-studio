
import sys
import json
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QComboBox,
    QFileDialog,
    QMessageBox,
    QFrame,
)
from PySide6.QtCore import Qt


APP_NAME = "PS Media Studio"
APP_VERSION = "0.1.1"


class PSMediaStudio(QMainWindow):

    def __init__(self):
        super().__init__()
        project_root = Path(__file__).resolve().parents[2]
        icon_path = project_root / "assets" / "branding" / "ps-media-studio-app-icon.ico"
        self.setWindowIcon(QIcon(str(icon_path)))
        self.audio_file = ""
        self.project_file = ""

        self.setWindowTitle(
            f"{APP_NAME} - AI Music Video Assistant"
        )
        self.resize(1100, 720)
        self.setMinimumSize(850, 550)

        self.setup_ui()

    def setup_ui(self):

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(28, 24, 28, 24)
        main_layout.setSpacing(18)

        # Header
        header = QHBoxLayout()
        logo_path = Path(__file__).resolve().parents[2] / "assets" / "branding" / "ps-media-studio-app-icon.png"

        logo_label = QLabel()
        pixmap = QPixmap(str(logo_path))

        logo_label.setPixmap(
            pixmap.scaled(
                80, 80,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
        )

        header.addWidget(logo_label)
        title = QLabel("PS MEDIA STUDIO")
        title.setObjectName("mainTitle")

        version = QLabel(f"Version {APP_VERSION}")
        version.setObjectName("version")

        header.addWidget(title)
        header.addStretch()
        header.addWidget(version)

        main_layout.addLayout(header)

        subtitle = QLabel(
            "Create with Purpose. Communicate with Creativity. Serve with Love."
        )
        subtitle.setObjectName("subtitle")
        main_layout.addWidget(subtitle)

        # Audio section
        audio_card = QFrame()
        audio_card.setObjectName("card")

        audio_layout = QVBoxLayout(audio_card)

        audio_title = QLabel("1. SONG AUDIO")
        audio_title.setObjectName("sectionTitle")

        self.audio_label = QLabel(
            "No audio selected. Upload an MP3 or WAV file."
        )
        self.audio_label.setWordWrap(True)

        upload_button = QPushButton("Choose Audio File")
        upload_button.clicked.connect(self.upload_audio)

        audio_layout.addWidget(audio_title)
        audio_layout.addWidget(self.audio_label)
        audio_layout.addWidget(upload_button)

        main_layout.addWidget(audio_card)

        # Language section
        language_card = QFrame()
        language_card.setObjectName("card")

        language_layout = QVBoxLayout(language_card)

        language_title = QLabel("2. SONG LANGUAGE")
        language_title.setObjectName("sectionTitle")

        self.language_box = QComboBox()

        self.language_box.addItems([
            "English",
            "Odia",
            "Tamil",
            "Hindi",
            "Telugu",
            "Malayalam",
            "Kannada",
            "Bengali",
            "Marathi",
            "Punjabi",
            "Other"
        ])

        language_layout.addWidget(language_title)
        language_layout.addWidget(self.language_box)

        main_layout.addWidget(language_card)

        # Lyrics section
        lyrics_card = QFrame()
        lyrics_card.setObjectName("card")

        lyrics_layout = QVBoxLayout(lyrics_card)

        lyrics_title = QLabel("3. SONG LYRICS")
        lyrics_title.setObjectName("sectionTitle")

        self.lyrics_input = QTextEdit()
        self.lyrics_input.setPlaceholderText(
            "Paste your complete song lyrics here...\n\n"
            "[Verse 1]\n"
            "Write your lyrics...\n\n"
            "[Chorus]\n"
            "Write your chorus..."
        )

        lyrics_layout.addWidget(lyrics_title)
        lyrics_layout.addWidget(self.lyrics_input)

        main_layout.addWidget(lyrics_card, 1)

        # Action buttons
        actions = QHBoxLayout()

        save_button = QPushButton("Save Project")
        save_button.clicked.connect(self.save_project)

        clear_button = QPushButton("Clear Lyrics")
        clear_button.setObjectName("secondaryButton")
        clear_button.clicked.connect(self.clear_lyrics)

        actions.addWidget(clear_button)
        actions.addStretch()
        actions.addWidget(save_button)

        main_layout.addLayout(actions)

        # Status
        self.statusBar().showMessage(
            "Ready | PS Media Studio"
        )

        self.apply_styles()

    def upload_audio(self):

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Song Audio",
            "",
            "Audio Files (*.mp3 *.wav *.m4a *.flac)"
        )

        if file_path:
            self.audio_file = file_path

            self.audio_label.setText(
                f"Selected audio: {Path(file_path).name}"
            )

            self.statusBar().showMessage(
                "Audio file selected successfully."
            )

    def clear_lyrics(self):

        self.lyrics_input.clear()

        self.statusBar().showMessage(
            "Lyrics cleared."
        )

    def save_project(self):

        lyrics = self.lyrics_input.toPlainText()

        if not self.audio_file and not lyrics.strip():
            QMessageBox.warning(
                self,
                "Empty Project",
                "Please upload audio or enter song lyrics."
            )
            return

        if not self.project_file:

            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "Save PS Media Project",
                "My_Gospel_Song.psms",
                "PS Media Project (*.psms)"
            )

            if not file_path:
                return

            self.project_file = file_path

        project_data = {
            "application": APP_NAME,
            "version": APP_VERSION,
            "audio_file": self.audio_file,
            "language": self.language_box.currentText(),
            "lyrics": lyrics
        }

        try:
            with open(
                self.project_file,
                "w",
                encoding="utf-8"
            ) as file:
                json.dump(
                    project_data,
                    file,
                    ensure_ascii=False,
                    indent=4
                )

            self.statusBar().showMessage(
                "Project saved successfully."
            )

            QMessageBox.information(
                self,
                "Project Saved",
                "Your PS Media project was saved successfully."
            )

        except OSError as error:

            QMessageBox.critical(
                self,
                "Save Error",
                str(error)
            )

    def apply_styles(self):

        self.setStyleSheet("""
            QMainWindow {
                background-color: #101827;
            }

            QWidget {
                color: #F1F5F9;
                font-family: Segoe UI;
                font-size: 14px;
            }

            #mainTitle {
                font-size: 26px;
                font-weight: bold;
                color: #F5C451;
            }

            #version {
                color: #94A3B8;
            }

            #subtitle {
                color: #AFC0D5;
                font-size: 16px;
            }

            #card {
                background-color: #1D293B;
                border: 1px solid #344256;
                border-radius: 10px;
                padding: 10px;
            }

            #sectionTitle {
                color: #F5C451;
                font-weight: bold;
                font-size: 14px;
            }

            QPushButton {
                background-color: #D9A52E;
                color: #172033;
                font-weight: bold;
                padding: 11px 18px;
                border: none;
                border-radius: 6px;
            }

            QPushButton:hover {
                background-color: #F0BC45;
            }

            #secondaryButton {
                background-color: #344256;
                color: white;
            }

            QComboBox, QTextEdit {
                background-color: #111C2C;
                color: white;
                border: 1px solid #40516A;
                border-radius: 5px;
                padding: 9px;
            }

            QStatusBar {
                color: #AFC0D5;
                background-color: #0B1220;
            }
        """)


if __name__ == "__main__":

    app = QApplication(sys.argv)

    window = PSMediaStudio()
    window.show()

    sys.exit(app.exec())
