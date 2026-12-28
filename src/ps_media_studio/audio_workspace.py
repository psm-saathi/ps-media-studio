import sys
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QUrl, QThread, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFileDialog, QSlider, QMessageBox)


class AnalysisWorker(QThread):
    result = Signal(object)
    failed = Signal(str)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path

    def run(self):
        try:
            import librosa
            y, sr = librosa.load(self.path, sr=22050, mono=True)
            if not len(y):
                raise ValueError('Empty audio file')
            tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
            step = max(1, int(np.ceil(len(y) / 2500)))
            starts = np.arange(0, len(y), step)
            self.result.emit(dict(times=starts / sr,
                low=np.minimum.reduceat(y, starts),
                high=np.maximum.reduceat(y, starts),
                bpm=float(np.asarray(tempo).reshape(-1)[0]),
                beats=librosa.frames_to_time(beats, sr=sr),
                duration=len(y) / sr))
        except Exception as exc:
            self.failed.emit(str(exc))


def clock(ms):
    seconds = max(0, int(ms) // 1000)
    return f'{seconds // 60:02d}:{seconds % 60:02d}'


class AudioWorkspace(QWidget):
    def __init__(self, parent=None, context=None):
        super().__init__(parent)
        self.context = context
        self.path = ''
        self.worker = None
        self.setWindowTitle('PS Media Studio | Audio Workspace v0.3.1')
        self.resize(1050, 650)
        icon = Path(__file__).resolve().parents[2] / 'assets/branding/ps-media-studio-app-icon.ico'
        if icon.exists():
            from PySide6.QtGui import QIcon
            self.setWindowIcon(QIcon(str(icon)))
        self.player = QMediaPlayer(self)
        self.output = QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.output.setVolume(0.7)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        title = QLabel('PS MEDIA STUDIO | AUDIO WORKSPACE')
        title.setObjectName('title')
        layout.addWidget(title)
        layout.addWidget(QLabel('Create with Purpose. Communicate with Creativity. Serve with Love.'))
        self.file_label = QLabel('No audio selected')
        layout.addWidget(self.file_label)
        self.choose = QPushButton('Choose Audio File')
        self.choose.clicked.connect(self.open_audio)
        if context:
            self.choose.setText("Use audio imported in Project Manager")
            self.choose.setEnabled(False)
        layout.addWidget(self.choose)
        self.plot = pg.PlotWidget(background='#111927')
        self.plot.setLabel('bottom', 'Time', units='s')
        self.plot.setLabel('left', 'Amplitude')
        self.plot.showGrid(x=True, y=True, alpha=0.2)
        self.plot.setYRange(-1, 1)
        layout.addWidget(self.plot, 1)
        self.cursor = pg.InfiniteLine(pos=0, angle=90, pen=pg.mkPen('w', width=2))
        self.plot.addItem(self.cursor)
        self.plot.scene().sigMouseClicked.connect(self.seek_plot)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.sliderMoved.connect(self.player.setPosition)
        layout.addWidget(self.slider)
        self.time_label = QLabel('00:00 / 00:00')
        layout.addWidget(self.time_label)
        controls = QHBoxLayout()
        for name, callback in [('Play', self.player.play), ('Pause', self.player.pause), ('Stop', self.player.stop)]:
            button = QPushButton(name)
            button.clicked.connect(callback)
            controls.addWidget(button)
        controls.addWidget(QLabel('Volume'))
        volume = QSlider(Qt.Orientation.Horizontal)
        volume.setRange(0, 100)
        volume.setValue(70)
        volume.valueChanged.connect(lambda v: self.output.setVolume(v / 100))
        controls.addWidget(volume)
        layout.addLayout(controls)
        self.stats = QLabel('Duration: --    |    Estimated BPM: --    |    Beats: --')
        layout.addWidget(self.stats)
        self.analyze = QPushButton('Analyze Audio')
        self.analyze.setEnabled(False)
        self.analyze.clicked.connect(self.start_analysis)
        layout.addWidget(self.analyze)
        self.status = QLabel('Ready')
        layout.addWidget(self.status)
        self.player.positionChanged.connect(self.update_position)
        self.player.durationChanged.connect(self.update_duration)
        self.player.errorOccurred.connect(lambda error, message: self.status.setText('Playback error: ' + message))
        self.setStyleSheet('''QWidget {background:#111927;color:#e5edf7;font-size:15px;}
            QLabel#title {color:#e4b53e;font-size:25px;font-weight:bold;}
            QPushButton {background:#d4a72c;color:#111927;border:0;border-radius:6px;padding:12px;font-weight:bold;}
            QPushButton:disabled {background:#344154;color:#9ba9ba;}
            QSlider::groove:horizontal {height:6px;background:#344154;border-radius:3px;}
            QSlider::handle:horizontal {background:#e4b53e;width:15px;margin:-5px 0;border-radius:7px;}''')

        if context:
            context.changed.connect(self.sync_project)
            self.sync_project()

    def sync_project(self):
        if self.worker and self.worker.isRunning():
            self.status.setText("Project changed; waiting for current analysis to finish.")
            return
        path = self.context.audio_path()
        if path and str(path) == self.path:
            return
        if path:
            self.load_audio(str(path))
        else:
            self.player.stop()
            self.player.setSource(QUrl())
            self.path = ""
            self.plot.clear()
            self.plot.addItem(self.cursor)
            self.cursor.setValue(0)
            self.file_label.setText("No project audio available. Import and save in Project Manager.")
            self.stats.setText("Duration: -- | Estimated BPM: -- | Beats: --")
            self.analyze.setEnabled(False)

    def open_audio(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Choose Audio', '', 'Audio (*.mp3 *.wav)')
        if not path:
            return
        self.load_audio(path)

    def load_audio(self, path):
        self.player.stop()
        self.path = path
        self.player.setSource(QUrl.fromLocalFile(path))
        self.file_label.setText(Path(path).name)
        self.plot.clear()
        self.plot.addItem(self.cursor)
        self.cursor.setValue(0)
        self.stats.setText('Duration: --    |    Estimated BPM: --    |    Beats: --')
        self.analyze.setEnabled(True)
        self.status.setText('Audio loaded. Press Analyze Audio to generate waveform.')

    def update_position(self, position):
        if not self.slider.isSliderDown():
            self.slider.setValue(position)
        self.cursor.setValue(position / 1000)
        self.time_label.setText(f'{clock(position)} / {clock(self.player.duration())}')

    def update_duration(self, duration):
        self.slider.setRange(0, duration)
        if duration > 0:
            self.plot.setXRange(0, duration / 1000, padding=0)
        self.update_position(self.player.position())

    def seek_plot(self, event):
        if self.player.isSeekable() and self.plot.plotItem.vb.sceneBoundingRect().contains(event.scenePos()):
            seconds = self.plot.plotItem.vb.mapSceneToView(event.scenePos()).x()
            self.player.setPosition(max(0, min(self.player.duration(), int(seconds * 1000))))

    def start_analysis(self):
        if not self.path or (self.worker and self.worker.isRunning()):
            return
        self.choose.setEnabled(False)
        self.analyze.setEnabled(False)
        self.status.setText('Analyzing audio. Please wait...')
        self.worker = AnalysisWorker(self.path, self)
        self.worker.result.connect(self.show_analysis)
        self.worker.failed.connect(self.analysis_failed)
        self.worker.finished.connect(self.analysis_finished)
        self.worker.start()

    def show_analysis(self, data):
        if self.context and str(self.context.audio_path()) != self.path:
            return
        self.plot.clear()
        upper = self.plot.plot(data['times'], data['high'], pen='#e4b53e')
        lower = self.plot.plot(data['times'], data['low'], pen='#e4b53e')
        self.plot.addItem(pg.FillBetweenItem(upper, lower, brush=(228,181,62,100)))
        for beat in data['beats']:
            self.plot.addItem(pg.InfiniteLine(pos=float(beat), angle=90, pen=pg.mkPen((100,160,220,65))))
        self.plot.addItem(self.cursor)
        self.plot.setXRange(0, data['duration'], padding=0)
        self.stats.setText(f"Duration: {clock(data['duration'] * 1000)}    |    Estimated BPM: {data['bpm']:.2f}    |    Beats: {len(data['beats'])}")
        self.status.setText('Analysis complete. Gold: waveform. Blue: estimated beats.')
        if self.context:
            try:
                self.context.save_analysis(data)
                self.status.setText('Analysis complete and saved in project audio folder.')
            except Exception as exc:
                self.status.setText('Analysis complete, but save failed: ' + str(exc))

    def analysis_failed(self, message):
        self.status.setText('Analysis failed: ' + message)

    def analysis_finished(self):
        self.choose.setEnabled(self.context is None)
        self.analyze.setEnabled(bool(self.path))
        if self.context:
            self.sync_project()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, 'Analysis running', 'Please wait for audio analysis to finish before closing.')
            event.ignore()
            return
        self.player.stop()
        super().closeEvent(event)


if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = AudioWorkspace()
    window.show()
    sys.exit(app.exec())
