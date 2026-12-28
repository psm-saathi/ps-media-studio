"""Local, deterministic storyboard planning; timings are estimates."""
import re
import math

STYLES = ('Odia rural Christian', 'Biblical historical', 'Modern Indian worship', 'Cinematic nature')

def generate(lyrics, duration, style=STYLES[0], character='', language='Odia', aspect='YouTube 16:9'):
    duration = float(duration)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError('A positive audio duration is required.')
    lines = []
    section = 'Verse'
    for raw in lyrics.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.fullmatch(r'\[.+\]', line):
            section = line[1:-1].strip()
            continue
        if re.fullmatch(r'\(.+\)', line):
            continue
        lines.append((section, line))
    if not lines:
        raise ValueError('Save song lyrics before generating scenes.')
    # Group adjacent lines within each section, targeting roughly 6–12 seconds.
    group_size = max(1, round(len(lines) * 9 / duration))
    groups = []
    for sec, line in lines:
        if not groups or groups[-1][0] != sec or len(groups[-1][1]) >= group_size:
            groups.append((sec, []))
        groups[-1][1].append(line)
    total = sum(len(g[1]) for g in groups)
    elapsed = 0
    scenes = []
    for i, (sec, parts) in enumerate(groups):
        start = duration * elapsed / total
        elapsed += len(parts)
        end = duration * elapsed / total
        lyric = '\n'.join(parts)
        mood = 'uplifting' if 'chorus' in sec.lower() else 'reflective'
        camera = ('wide establishing shot', 'medium shot', 'close-up', 'slow tracking shot')[i % 4]
        concept = f'{style}; {mood} visual interpretation of the lyric; {camera}'
        identity = f' Maintain character identity: {character}.' if character else ''
        image = f'{concept}. Language: {language}. Format: {aspect}. Lyric context: {lyric}.{identity} No text overlay.'
        video = f'{camera}, gentle natural motion, consistent lighting and identity. {concept}. Lyric context: {lyric}.{identity}'
        scenes.append(dict(scene=i+1, start=round(start,3), end=round(end,3), section=sec, lyrics=lyric, mood=mood, concept=concept, image_prompt=image, video_prompt=video))
    return scenes
