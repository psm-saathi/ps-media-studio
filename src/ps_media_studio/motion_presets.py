PRESETS = ('Auto', 'Static', 'Zoom in', 'Zoom out', 'Pan left', 'Pan right', 'Pan up', 'Pan down')

def choose(prompt):
    p = prompt.lower()
    for words, preset in [(('pull back','zoom out','dolly out'),'Zoom out'),(('pan left','track left'),'Pan left'),(('pan right','track right'),'Pan right'),(('tilt up','pan up'),'Pan up'),(('tilt down','pan down'),'Pan down'),(('static','locked','hold still'),'Static')]:
        if any(w in p for w in words): return preset
    return 'Zoom in'
