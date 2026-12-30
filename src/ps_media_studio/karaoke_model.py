"""Timing helpers; word timing is estimated, not speech recognition."""
def progress(row, seconds):
    start=float(row.get('start',0)); end=float(row.get('end',0))
    return max(0.,min(1.,(seconds-start)/(end-start))) if end>start else 0.

def active_index(rows,seconds):
    return next((i for i,r in enumerate(rows) if r['start']<=seconds<r['end']),-1)
