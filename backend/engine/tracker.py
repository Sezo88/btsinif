"""Basit IoU tabanlı yüz takipçisi + çok kareli oylama."""
import itertools
from collections import Counter, deque

import numpy as np

_ids = itertools.count(1)


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


class Track:
    def __init__(self, bbox, now):
        self.id = next(_ids)
        self.bbox = bbox
        self.last_seen = now
        self.created = now
        self.votes = deque(maxlen=8)
        self.confirmed_sid = None
        self.confirmed_sim = 0.0
        self.quality_frames = 0
        self.best_crop = None
        self.best_score = -1.0
        self.embs = []
        self.unknown = False
        self.last_top = (None, 0.0)

    def add_vote(self, sid, sim):
        self.votes.append((sid, sim))

    def decide(self, min_votes):
        valid = [(s, v) for s, v in self.votes if s is not None]
        if not valid:
            return None, 0.0
        sid, cnt = Counter(s for s, _ in valid).most_common(1)[0]
        # aynı pencerede başka bir öğrenciye oy varsa daha temkinli ol
        others = len(valid) - cnt
        if cnt >= min_votes and cnt >= 2 * others:
            sims = [v for s, v in valid if s == sid]
            return sid, float(np.mean(sims))
        return None, 0.0


class Tracker:
    def __init__(self, max_age=1.5, iou_thresh=0.25):
        self.tracks = []
        self.max_age = max_age
        self.iou_thresh = iou_thresh

    def update(self, faces, now):
        pairs = []
        unmatched = list(range(len(faces)))
        cands = []
        for ti, t in enumerate(self.tracks):
            for fi in unmatched:
                v = iou(t.bbox, faces[fi].bbox)
                if v >= self.iou_thresh:
                    cands.append((v, ti, fi))
        cands.sort(reverse=True)
        used_t, used_f = set(), set()
        for v, ti, fi in cands:
            if ti in used_t or fi in used_f:
                continue
            used_t.add(ti)
            used_f.add(fi)
            t = self.tracks[ti]
            t.bbox = faces[fi].bbox
            t.last_seen = now
            pairs.append((t, faces[fi]))
        for fi in range(len(faces)):
            if fi not in used_f:
                t = Track(faces[fi].bbox, now)
                self.tracks.append(t)
                pairs.append((t, faces[fi]))
        self.tracks = [t for t in self.tracks if now - t.last_seen <= self.max_age]
        return pairs
