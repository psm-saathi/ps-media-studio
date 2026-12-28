
"""
PS Media Studio
Audio Intelligence Engine
Version 0.2.0
"""

import json
import argparse
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf


class AudioEngine:

    def __init__(self):
        self.audio = None
        self.sample_rate = None
        self.file_path = None

    def load_audio(self, file_path):
        path = Path(file_path)

        if not path.is_file():
            raise FileNotFoundError(
                f"Audio file not found: {path}"
            )

        self.audio, self.sample_rate = librosa.load(
            str(path),
            sr=None,
            mono=True
        )

        if self.audio.size == 0:
            raise ValueError("Audio file is empty.")

        self.file_path = str(path)

        return True

    def get_duration(self):
        return float(
            librosa.get_duration(
                y=self.audio,
                sr=self.sample_rate
            )
        )

    def get_bpm(self):
        tempo, beats = librosa.beat.beat_track(
            y=self.audio,
            sr=self.sample_rate
        )

        bpm = float(np.asarray(tempo).reshape(-1)[0])

        beat_times = librosa.frames_to_time(
            beats,
            sr=self.sample_rate
        )

        return {
            "bpm": round(bpm, 2),
            "beat_count": len(beats),
            "beat_times": beat_times.tolist()
        }

    def get_waveform(self, points=2000):
        if points <= 0:
            raise ValueError("Points must be positive.")

        step = max(
            1,
            int(np.ceil(len(self.audio) / points))
        )

        starts = np.arange(0, len(self.audio), step)

        peaks = np.maximum.reduceat(
            np.abs(self.audio),
            starts
        )

        return {
            "time": (
                starts / self.sample_rate
            ).tolist(),
            "amplitude": peaks.tolist()
        }

    def get_energy(self):
        rms = librosa.feature.rms(
            y=self.audio
        )[0]

        return {
            "average_energy": float(np.mean(rms)),
            "maximum_energy": float(np.max(rms)),
            "energy_curve": rms.tolist(),
            "time": librosa.frames_to_time(
                np.arange(len(rms)),
                sr=self.sample_rate
            ).tolist()
        }

    def detect_silence(self, top_db=35):
        duration = self.get_duration()

        if np.max(np.abs(self.audio)) == 0:
            return [{
                "start": 0.0,
                "end": round(duration, 3)
            }]

        intervals = librosa.effects.split(
            self.audio,
            top_db=top_db
        )

        silence = []
        previous_end = 0

        for start, end in intervals:

            if start > previous_end:
                silence.append({
                    "start": round(
                        previous_end / self.sample_rate, 3
                    ),
                    "end": round(
                        start / self.sample_rate, 3
                    )
                })

            previous_end = end

        if previous_end < len(self.audio):
            silence.append({
                "start": round(
                    previous_end / self.sample_rate, 3
                ),
                "end": round(duration, 3)
            })

        return silence

    def analyze(self, file_path):

        self.load_audio(file_path)

        duration = self.get_duration()
        rhythm = self.get_bpm()

        try:
            channels = sf.info(file_path).channels
        except Exception:
            channels = None

        return {
            "file_name": Path(file_path).name,
            "duration_seconds": round(duration, 2),
            "sample_rate": self.sample_rate,
            "original_channels": channels,
            "bpm": rhythm["bpm"],
            "beat_count": rhythm["beat_count"],
            "beat_times": rhythm["beat_times"],
            "waveform": self.get_waveform(),
            "energy": self.get_energy(),
            "silence": self.detect_silence()
        }


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="PS Media Studio Audio Engine"
    )

    parser.add_argument("audio_file")

    parser.add_argument(
        "--output",
        default="audio_analysis.json"
    )

    args = parser.parse_args()

    print("PS Media Studio Audio Engine")
    print("Analyzing audio. Please wait...")

    engine = AudioEngine()

    try:
        result = engine.analyze(args.audio_file)

        print("\nAnalysis completed!")
        print("------------------------------")
        print("File:", result["file_name"])
        print("Duration:", result["duration_seconds"], "seconds")
        print("Sample rate:", result["sample_rate"], "Hz")
        print("Channels:", result["original_channels"])
        print("Estimated BPM:", result["bpm"])
        print("Detected beats:", result["beat_count"])
        print("Silent sections:", len(result["silence"]))

        with open(
            args.output,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                result,
                file,
                indent=4,
                ensure_ascii=False
            )

        print("\nAnalysis saved to:", args.output)

    except Exception as error:
        print("Audio analysis failed:", error)
        raise SystemExit(1)
