"""Yardımcılar: Türkçe metin, olay yolu (bus), dosya kaydetme."""
import asyncio
import datetime as dt
from pathlib import Path

import cv2

from ..config import DATA

_LOWER = str.maketrans({"I": "ı", "İ": "i"})
_UPPER = str.maketrans({"i": "İ", "ı": "I"})


def tr_lower(s: str) -> str:
    return s.translate(_LOWER).lower()


def tr_title(s: str) -> str:
    out = []
    for w in s.split():
        w = tr_lower(w)
        out.append(w[:1].translate(_UPPER).upper() + w[1:])
    return " ".join(out)


def first_name(full: str) -> str:
    parts = full.split()
    return tr_title(" ".join(parts[:-1]) if len(parts) > 1 else full)


def today() -> str:
    return dt.date.today().isoformat()


def is_birthday(birth: str) -> bool:
    if not birth:
        return False
    try:
        d, m, _ = birth.split(".")
        t = dt.date.today()
        return int(d) == t.day and int(m) == t.month
    except Exception:
        return False


def media_url(rel):
    return f"/media/{rel}" if rel else None


def save_jpg(img, rel: str, quality=88) -> str:
    """data/ altına kaydeder, göreli yolu döner (unicode yol güvenli)."""
    path = DATA / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("Görüntü kodlanamadı")
    path.write_bytes(buf.tobytes())
    return rel.replace("\\", "/")


def remove_media(rel):
    if rel:
        try:
            (DATA / rel).unlink(missing_ok=True)
        except Exception:
            pass


class Bus:
    """Thread'lerden asyncio WebSocket istemcilerine olay dağıtımı."""

    def __init__(self):
        self.loop = None
        self.subs = set()

    def attach(self, loop):
        self.loop = loop

    def publish(self, msg):
        if self.loop is not None and self.subs:
            self.loop.call_soon_threadsafe(self._fan, msg)

    def _fan(self, msg):
        for q in list(self.subs):
            if q.qsize() < 300:
                q.put_nowait(msg)

    def subscribe(self):
        q = asyncio.Queue()
        self.subs.add(q)
        return q

    def unsubscribe(self, q):
        self.subs.discard(q)
