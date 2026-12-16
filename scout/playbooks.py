from pathlib import Path
from typing import Any
import yaml

def load_playbooks(dir: str = 'playbooks', extra_dirs: list[str] | None = None) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for folder in reversed([dir] + (extra_dirs if extra_dirs is not None else ['tests/fixtures/playbooks'])):
        for path in sorted(Path(folder).glob('*.yaml')):
            if path.name.startswith('_'):
                continue
            with path.open(encoding='utf-8') as file:
                data = yaml.safe_load(file)
            if isinstance(data, dict) and data.get('sector'):
                result[data['sector']] = data
    return result

def match_playbooks(text: str, playbooks: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    return [pb for pb in (playbooks if playbooks is not None else load_playbooks()).values() if any(str(word).lower() in text.lower() for word in pb.get('match_keywords', []))]

def render_playbook(pb: dict[str, Any]) -> str:
    return yaml.safe_dump(pb, allow_unicode=True, sort_keys=False).strip()
