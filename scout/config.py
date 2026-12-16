from scout.runenv import env, offline
import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

def load_settings() -> dict[str, Any]:
    load_dotenv(ROOT / '.env')
    with (ROOT / 'config.yaml').open(encoding='utf-8') as file:
        data = yaml.safe_load(file)
    if env('SCOUT_PROVIDER_OVERRIDE') == 'mock':
        data['tiers'] = {tier: [{'provider': 'mock', 'model': 'mock'}] for tier in data['tiers']}
    return data

settings = load_settings()
