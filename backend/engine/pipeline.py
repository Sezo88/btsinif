"""Kamera + algılama + tanıma motoru (arka plan iş parçacıkları)."""
import logging
import threading
import time

import cv2
import numpy as np

from ..config import DET_MODEL, REC_MODEL
from .detector import SCRFD
from .recognizer import ArcFace, align, quality
from .tracker import Tracker

log = logging.getLogger("btsinif.engine")


def crop_face(img, bbox, expand=0.45, out=256):
    """Yüzü çevresiyle kare olarak kırp (küçük resim için)."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = bbox
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    s = max(x2 - x1, y2 - y1) * (1 + expand)
    a, b = int(max(0, cx - s / 2)), int(max(0, cy - s / 2))
    c, d = int(min(w, cx + s / 2)), int(min(h, cy + s / 2))
    crop = img[b:d, a:c]
    if crop.size == 0:
        return None
    return cv2.resize(crop, (out, out)) if out else crop


class Engine:
    def __init__(self, db, gallery, bus):
        self.db = db
        self.gallery = gallery
        self.bus = bus
        self.det = None
        self.rec = None
        self.model_lock = threading.Lock()
        self.on_confirm = None   # callback(sid, sim, crop)
        self.on_unknown = None   # callback(emb, crop, best_sid, best_sim)

        self.running = False
        self.cap = None
        self._frame = None
        self._frame_id = 0
        self._frame_lock = threading.Lock()
        self.preview = None
        self.preview_id = 0
        self.viewers = 0
        self.fps = 0.0
        self.latency_ms = 0.0
        self.error = None
        self.state = "stopped"   # stopped | loading | running | error
        self.tracker = Tracker()
        self._threads = []
        self._last_tracks_pub = 0.0
        self.paused = False      # gizlilik modu
        self.last_seen_person = None   # (ts, student_dict, sim) -> "ben kimim" için kameradaki son kişi
        self.active_people = []        # şu an kamerada görünen tanıdık kişiler listesi

    # ---------- modeller ----------
    def ensure_models(self):
        with self.model_lock:
            if self.det is None:
                self.det = SCRFD(DET_MODEL)
                self.rec = ArcFace(REC_MODEL)
                dummy = np.zeros((480, 640, 3), np.uint8)
                self.det.detect(dummy)
                self.rec.embed([np.zeros((112, 112, 3), np.uint8)])
        return self.det, self.rec

    @property
    def provider(self):
        return self.det.provider if self.det else None

    def analyze(self, img, min_size=0):
        """Tek görüntüde tüm yüzleri bul, hizala, kalite ölç (kayıt için)."""
        det, _ = self.ensure_models()
        s = self.db.get_settings()
        faces = det.detect(img, thresh=0.45, size=640)
        out = []
        for f in faces:
            if f.kps is None:
                continue
            f.aligned = align(img, f.kps)
            if f.aligned is None:
                continue
            f.quality = quality(f)
            if f.quality["size"] >= min_size:
                out.append(f)
        out.sort(key=lambda f: f.area, reverse=True)
        return out

    def embed_robust(self, aligned):
        _, rec = self.ensure_models()
        return rec.embed_robust(aligned)

    # ---------- kamera ----------
    def latest_frame(self):
        with self._frame_lock:
            return None if self._frame is None else self._frame.copy()

    def start(self):
        if self.running:
            return
        self.running = True
        self.error = None
        self.state = "loading"
        t = threading.Thread(target=self._boot, daemon=True)
        t.start()

    def _boot(self):
        try:
            self.ensure_models()
            s = self.db.get_settings()
            cap = cv2.VideoCapture(int(s["camera_index"]), cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap = cv2.VideoCapture(int(s["camera_index"]))
            if not cap.isOpened():
                raise RuntimeError(f"Kamera açılamadı (index {s['camera_index']})")
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(s["camera_width"]))
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(s["camera_height"]))
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.cap = cap
            self.state = "running"
            self._threads = [
                threading.Thread(target=self._capture_loop, daemon=True),
                threading.Thread(target=self._process_loop, daemon=True),
            ]
            for t in self._threads:
                t.start()
            self._publish_status()
        except Exception as e:
            log.exception("Motor başlatılamadı")
            self.error = str(e)
            self.state = "error"
            self.running = False
            self._publish_status()

    def stop(self):
        self.running = False
        for t in self._threads:
            t.join(timeout=2)
        self._threads = []
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        with self._frame_lock:
            self._frame = None
        self.preview = None
        self.tracker = Tracker()
        if self.state != "error":
            self.state = "stopped"
        self._publish_status()

    def restart(self):
        self.stop()
        self.start()

    def status(self):
        return {
            "state": self.state,
            "error": self.error,
            "provider": self.provider,
            "fps": round(self.fps, 1),
            "latency_ms": round(self.latency_ms, 1),
            "gallery": self.gallery.size,
            "paused": self.paused,
        }

    def _publish_status(self):
        self.bus.publish({"type": "status", "data": self.status()})

    def _capture_loop(self):
        fails = 0
        while self.running:
            ok, frame = self.cap.read()
            if not ok:
                fails += 1
                if fails > 50:
                    self.error = "Kameradan görüntü alınamıyor"
                    self.state = "error"
                    self.running = False
                    self._publish_status()
                    break
                time.sleep(0.02)
                continue
            fails = 0
            with self._frame_lock:
                self._frame = frame
                self._frame_id += 1

    def _process_loop(self):
        last_id = -1
        s = self.db.get_settings()
        s_time = time.time()
        fps_t, fps_n = time.time(), 0
        while self.running:
            with self._frame_lock:
                fid = self._frame_id
                frame = self._frame
            if frame is None or fid == last_id:
                time.sleep(0.003)
                continue
            last_id = fid
            now = time.time()
            if now - s_time > 2:
                s, s_time = self.db.get_settings(), now

            if self.paused:
                self.tracker = Tracker()
                self._make_preview(frame, blank=True)
                time.sleep(0.05)
                continue

            t0 = time.perf_counter()
            try:
                self._process_frame(frame, s, now)
            except Exception:
                log.exception("Kare işleme hatası")
            self.latency_ms = self.latency_ms * 0.9 + (time.perf_counter() - t0) * 1000 * 0.1

            fps_n += 1
            if now - fps_t >= 1:
                self.fps = fps_n / (now - fps_t)
                fps_t, fps_n = now, 0
                self._publish_status()

    def _process_frame(self, frame, s, now):
        faces = self.det.detect(frame, thresh=float(s["det_thresh"]), size=int(s["det_size"]))
        good = []
        for f in faces:
            if f.kps is None:
                continue
            f.aligned = align(frame, f.kps)
            if f.aligned is None:
                continue
            f.quality = quality(f)
            q = f.quality
            f.ok = q["size"] >= s["min_face"] and q["blur"] >= s["min_blur"] and abs(q["yaw"]) <= s["max_yaw"]
            if f.ok:
                good.append(f)
        if good:
            embs = self.rec.embed([f.aligned for f in good])
            matches = self.gallery.match(embs)
            for f, e, m in zip(good, embs, matches):
                f.emb = e
                f.match = m

        thr, margin = float(s["rec_threshold"]), float(s["rec_margin"])
        pairs = self.tracker.update(faces, now)
        for t, f in pairs:
            if not f.ok or f.emb is None:
                continue
            sid1, sim1, sid2, sim2 = f.match
            t.last_top = (sid1, sim1)
            t.quality_frames += 1
            vote = sid1 if (sid1 is not None and sim1 >= thr and (sim1 - sim2) >= margin) else None
            t.add_vote(vote, sim1)
            score = f.quality["size"] * min(1.0, f.quality["blur"] / 100) * (1 - min(1.0, abs(f.quality["yaw"])))
            if score > t.best_score:
                t.best_score = score
                t.best_crop = crop_face(frame, f.bbox)
            if len(t.embs) < 12:
                t.embs.append(f.emb)

            if t.confirmed_sid is None:
                sid, sim = t.decide(int(s["min_votes"]))
                if sid is not None:
                    t.confirmed_sid, t.confirmed_sim = sid, sim
                    t.unknown = False
                    if self.on_confirm:
                        self.on_confirm(sid, sim, crop_face(frame, f.bbox))
                elif (s["unknown_enabled"] and not t.unknown and t.quality_frames >= 15
                      and max(v for _, v in t.votes) < thr - 0.05):
                    t.unknown = True
                    if self.on_unknown and t.embs:
                        mean = np.mean(t.embs, axis=0)
                        mean /= np.linalg.norm(mean) + 1e-9
                        self.on_unknown(mean.astype(np.float32), t.best_crop, sid1, sim1)

        self._publish_tracks(frame, pairs, now)
        self._make_preview(frame)

    def _publish_tracks(self, frame, pairs, now):
        if now - self._last_tracks_pub < 0.066:
            return
        self._last_tracks_pub = now
        h, w = frame.shape[:2]
        items = []
        now_people = []
        for t, f in pairs:
            x1, y1, x2, y2 = (float(v) for v in f.bbox)
            name = None
            sid = t.confirmed_sid
            st = self.gallery.students.get(sid) if sid else None
            if st:
                name = st["full_name"]
                now_people.append({**st, "sim": round(t.confirmed_sim, 3)})
                self.last_seen_person = (now, st, round(t.confirmed_sim, 3))
            elif t.last_top[0] and t.last_top[1] >= 0.38:
                cand = self.gallery.students.get(t.last_top[0])
                if cand and (not self.last_seen_person or now - self.last_seen_person[0] > 3.0):
                    self.last_seen_person = (now, cand, round(t.last_top[1], 3))
            state = "known" if sid else ("unknown" if t.unknown else ("lowq" if not f.ok else "analyzing"))
            top_sid, top_sim = t.last_top
            items.append({
                "id": t.id,
                "box": [x1 / w, y1 / h, x2 / w, y2 / h],
                "state": state,
                "name": name,
                "role": st.get("role", "student") if st else None,
                "class_name": st["class_name"] if st else None,
                "sim": round(t.confirmed_sim if sid else top_sim, 3),
                "q": {k: round(v, 2) for k, v in f.quality.items()} if f.quality else None,
            })
        self.active_people = now_people
        self.bus.publish({"type": "tracks", "data": {"w": w, "h": h, "items": items}})

    def _make_preview(self, frame, blank=False):
        if self.viewers <= 0:
            return
        h, w = frame.shape[:2]
        scale = 960 / w if w > 960 else 1.0
        img = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale != 1.0 else frame
        if blank:
            img = cv2.GaussianBlur(img, (0, 0), 25) // 3
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])
        if ok:
            self.preview = buf.tobytes()
            self.preview_id += 1
