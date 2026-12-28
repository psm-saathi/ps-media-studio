"""Shared saved-project state for the unified dashboard."""
import json
from pathlib import Path
from PySide6.QtCore import QObject, Signal

class ProjectContext(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path = None
        self.data = {}

    def publish(self, path, data):
        self.path = Path(path).resolve()
        self.data = dict(data)
        self.changed.emit()

    def audio_path(self):
        if not self.path or not self.data.get('audio'):
            return None
        root = self.path.parent
        path = (root / self.data['audio']).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            return None
        return path

    def save_analysis(self, data):
        if not self.path:
            return
        target = self.path.parent / 'audio' / 'audio_analysis.json'
        target.parent.mkdir(exist_ok=True)
        payload = {k: v.tolist() if hasattr(v, 'tolist') else v for k, v in data.items()}
        payload['audio'] = self.data.get('audio')
        temp = target.with_suffix('.tmp')
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(target)

    def character_prompt(self):
        profiles = self.data.get('characters', [])
        return '\n'.join(f"Character {i+1}: {p.get('prompt') or p.get('name','')}" for i,p in enumerate(profiles) if isinstance(p,dict))
