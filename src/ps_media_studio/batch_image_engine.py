"""Sequential batch planning; no network calls in this module."""
import json
from datetime import date
from pathlib import Path
from decimal import Decimal


def select_jobs(scenes, records, key_fn, selected=None, skip_variations=True):
    jobs = []
    for s in scenes:
        k = key_fn(s)
        d = records.get(k, {})
        if selected is not None and s['scene'] not in selected:
            continue
        if d.get('final') or (skip_variations and d.get('variations')):
            continue
        prompt = str(d.get('prompt', s.get('image_prompt', '')) or '').strip()
        if not prompt:
            raise ValueError(f"Scene {s['scene']} has no image prompt.")
        jobs.append((k, s['scene'], prompt))
    return jobs


def budget_check(home, cost, limit, count):
    amount = round(Decimal(str(cost))*100)
    ceiling = round(Decimal(str(limit))*100)
    if amount <= 0 or count <= 0:
        raise ValueError('Enter a positive cost and select scenes.')
    p = Path(home)/'image_budget.json'
    used = int(json.loads(p.read_text()).get(date.today().strftime('%Y-%m'), 0)) if p.exists() else 0
    if used + amount*count > ceiling:
        raise ValueError(f'Batch exceeds estimated remaining monthly budget: INR {max(0, ceiling-used)/100:.2f}.')
    return amount*count/100
