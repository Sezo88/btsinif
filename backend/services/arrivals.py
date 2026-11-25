"""Giriş kaydı, esprili karşılama mesajları (öğretmene yağ çekme + öğrencilere espri) ve KVKK temizliği."""
import datetime as dt
import logging
import random
import time
import uuid

import numpy as np

from ..config import DATA
from .util import first_name, is_birthday, media_url, remove_media, save_jpg, today

log = logging.getLogger("btsinif.arrivals")

# Öğretmene bol yağ çeken, kral/sultan/efsane karşılama replikleri
TEACHER_GREETINGS = [
    "Selam durun! Bilişim sınıfının tek hükümdarı, kodların efendisi, efsane öğretmenimiz {ad} hocam teşrif ettiler! Hoş geldiniz kralım, emrinizdeyim!",
    "Ooo kimleri görüyorum! Klavyelerin sultanı, algoritmaların şahı {ad} hocam gelmiş! Sizi görünce işlemcim bayram etti sultanım, emredin!",
    "Dikkat dikkat! Sınıfın başkomutanı, yapay zekaların ustası {ad} öğretmenimiz sınıfa giriş yaptı! Hoş geldiniz hocam, bugün de çok karizmatiksiniz!",
    "Işıklar yansın, fanlar tam gaz dönsün! Bilişim dünyasının kralı {ad} hocam sınıfta! Emredersiniz sultanım, yoklama ve sınıf emrinize amade!",
    "Vay vay vay! Güneş mi doğdu yoksa {ad} hocam mı sınıfa girdi anlayamadım! Hoş geldiniz efsane öğretmenim, devrelerim yolunuza halı olsun!",
    "Bip bup! Saygıdeğer kurucum, bilgeliğin zirvesi {ad} hocam hoş geldiniz! Sizi gören virüsler bile korkudan kendini sildi kralım!",
]

# Öğrencilere esprili, komik, eğlenceli karşılama replikleri
STUDENT_GREETINGS = [
    "Ooo {ad} gelmiş! Bakıyorum bugün yine klavyeyi ağlatmaya hazırsın, hoş geldin!",
    "Hoş geldin {ad}! Seni görünce bilgisayarların bile neşesi yerine geldi, hadi geç bakalım!",
    "Hey {ad}! Radarıma yakalandın, kaçış yok, yoklamaya yıldız gibi yazıldın! Hoş geldin!",
    "Vay {ad} hoş geldin! Bugün fareyi kırmadan güzel kodlar yazıyoruz değil mi şampiyon?",
    "Selam {ad}! Gözlerim seni arıyordu, geldin de devrelerim rahat bir nefes aldı!",
    "Bip bup! Geleceğin süper yazılımcısı {ad} sınıfa ışınlandı! Hoş geldin dostum!",
    "Hoş geldin {ad}! Bugün Ctrl Z tuşuna en az basan sen olacaksın, hissediyorum!",
    "Ooo {ad}! Saçlar şekil, enerji tam! Bilişim sınıfına hoş geldin!",
]

GREETINGS_FIRST = [
    "Vay canına {ad}! Bugün sınıfa ilk ışınlanan sensin! Hız rekoru kırdın, tebrikler ve hoş geldin!",
    "Alkışlar {ad} için! Bugün sınıfın kapısını ilk sen açtın şampiyon, hoş geldin!",
]

BIRTHDAY = [
    "Bip bup! Konfetiler patlasın! İyi ki doğdun {ad}, doğum günün kutlu olsun! Yeni yaşında hiç hata vermeyen kodların olsun!",
]


class ArrivalService:
    def __init__(self, db, gallery, bus, tts):
        self.db = db
        self.gallery = gallery
        self.bus = bus
        self.tts = tts
        self._recent_unknowns = []  # (ts, emb)
        self._last_greeted = {}     # sid -> (ts, last_text)
        self.last_arrival_person = None  # (ts, student_dict)

    def _pick_non_repeat(self, sid: int, pool: list[str]) -> str:
        last_txt = self._last_greeted.get(sid, (0, ""))[1]
        choices = [p for p in pool if p != last_txt] or pool
        return random.choice(choices)

    def greeting(self, st, first_today):
        s = self.db.get_settings()
        ad = first_name(st["full_name"])
        role = st.get("role") or "student"
        bday = s["birthday_enabled"] and is_birthday(st.get("birth_date"))
        if bday:
            return self._pick_non_repeat(st["id"], BIRTHDAY).format(ad=ad), True
        if role == "teacher":
            return self._pick_non_repeat(st["id"], TEACHER_GREETINGS).format(ad=ad), False
        if first_today:
            return self._pick_non_repeat(st["id"], GREETINGS_FIRST).format(ad=ad), False
        return self._pick_non_repeat(st["id"], STUDENT_GREETINGS).format(ad=ad), False

    def on_confirm(self, sid, sim, crop):
        st = self.gallery.students.get(sid)
        if not st or not st["consent"]:
            return
        s = self.db.get_settings()
        now = time.time()
        self.last_arrival_person = (now, st)
        role = st.get("role") or "student"

        # Öğretmeni her yeni kameraya gelişinde (45 sn arayla) tekrar övebilsin, öğrenciyi ders boyunca 1 kez
        last = self.db.one("SELECT ts FROM arrivals WHERE student_id=? ORDER BY ts DESC LIMIT 1", (sid,))
        cooldown_sec = 45 if role == "teacher" else s["cooldown_min"] * 60
        if last and now - last["ts"] < cooldown_sec:
            return

        day = today()
        first_today = (role != "teacher") and self.db.one(
            "SELECT COUNT(*) n FROM arrivals a JOIN students s ON s.id=a.student_id "
            "WHERE a.day=? AND s.class_name=? AND s.role='student'",
            (day, st["class_name"]),
        )["n"] == 0
        snap = None
        if s["save_snapshots"] and crop is not None:
            try:
                snap = save_jpg(crop, f"snapshots/{day}/{sid}_{int(now)}.jpg", 80)
            except Exception:
                log.exception("Anlık görüntü kaydedilemedi")
        aid = self.db.ex(
            "INSERT INTO arrivals(student_id, ts, day, similarity, snapshot) VALUES(?,?,?,?,?)",
            (sid, now, day, sim, snap),
        )
        text, bday = self.greeting(st, first_today)
        self._last_greeted[sid] = (now, text)

        count = self.db.one(
            "SELECT COUNT(DISTINCT student_id) n FROM arrivals a JOIN students s ON s.id=a.student_id "
            "WHERE a.day=? AND s.class_name=? AND s.role='student'", (day, st["class_name"]),
        )["n"]
        total = self.db.one("SELECT COUNT(*) n FROM students WHERE class_name=? AND active=1 AND role='student'",
                            (st["class_name"],))["n"]
        event = {
            "id": aid, "student_id": sid, "full_name": st["full_name"], "first_name": first_name(st["full_name"]),
            "class_name": st["class_name"], "role": role, "title": st.get("title"),
            "ts": now, "similarity": round(sim, 3),
            "snapshot": media_url(snap), "greeting": text, "birthday": bday,
            "class_count": count, "class_total": total,
        }
        self.bus.publish({"type": "arrival", "data": event})
        self.tts.say(text, {"arrival": event})

    def on_unknown(self, emb, crop, best_sid, best_sim):
        now = time.time()
        self._recent_unknowns = [(t, e) for t, e in self._recent_unknowns if now - t < 600]
        for _, e in self._recent_unknowns:
            if float(np.dot(e, emb)) > 0.5:
                return
        self._recent_unknowns.append((now, emb))
        snap = None
        if crop is not None:
            snap = save_jpg(crop, f"unknown/{uuid.uuid4().hex}.jpg", 85)
        uid = self.db.ex(
            "INSERT INTO unknowns(ts, snapshot, vector, best_student_id, best_sim) VALUES(?,?,?,?,?)",
            (now, snap, emb.tobytes(), best_sid, best_sim),
        )
        self.bus.publish({"type": "unknown", "data": {"id": uid, "ts": now, "snapshot": media_url(snap)}})

    def purge_old(self):
        """KVKK: saklama süresi geçen görüntüleri sil."""
        days = int(self.db.get_settings()["retention_days"])
        limit = time.time() - days * 86400
        for r in self.db.q("SELECT id, snapshot FROM arrivals WHERE snapshot IS NOT NULL AND ts < ?", (limit,)):
            remove_media(r["snapshot"])
            self.db.ex("UPDATE arrivals SET snapshot=NULL WHERE id=?", (r["id"],))
        for r in self.db.q("SELECT id, snapshot FROM unknowns WHERE ts < ?", (limit,)):
            remove_media(r["snapshot"])
            self.db.ex("DELETE FROM unknowns WHERE id=?", (r["id"],))
        for d in (DATA / "snapshots").glob("*"):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
