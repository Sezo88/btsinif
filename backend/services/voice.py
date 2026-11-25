"""Yerel Yapay Zeka (Ollama LLM) + Sesli Sohbet + Yoklama & Kamera Bilinci.

Tüm sorulara ve muhabbete öncelikle yerel yapay zeka (Ollama) cevap verir:
- Kameranın önünde kim olduğunu (öğretmen mi, hangi öğrenci mi),
- Bugünkü yoklama özetini (gelenler, gelmeyenler),
- Ders programında şu an hangi ders olduğunu
canlı sistem bağlamı olarak modele verir. Böylece basmakalıp cümleler yerine
sorulan her soruyu gerçekten anlayan, öğretmene "kralım/sultanım" diye yağ çeken,
öğrencilerle esprili muhabbet eden gerçek bir yapay zeka deneyimi sunar.
"""
import datetime as dt
import json
import logging
import queue
import random
import re
import shutil
import subprocess
import threading
import time
import urllib.request

from ..config import DEFAULT_LLM_PROMPT, VOSK_MODEL
from .schedule import DAYS_TR, current_lesson
from .util import first_name, today, tr_lower, tr_title

log = logging.getLogger("btsinif.voice")

WORD_NUMS = {
    "bir": "1", "iki": "2", "üç": "3", "dört": "4",
    "beş": "5", "altı": "6", "yedi": "7", "sekiz": "8",
    "dokuz": "9", "on": "10", "onbir": "11", "oniki": "12",
}
WORD_LETTERS = {
    "a": "A", "be": "B", "b": "B", "ce": "C", "c": "C",
    "çe": "Ç", "de": "D", "d": "D", "e": "E", "fe": "F", "f": "F",
}


class VoiceAssistant:
    def __init__(self, db, bus, tts, engine=None):
        self.db = db
        self.bus = bus
        self.tts = tts
        self.engine = engine
        self.model = None
        self.model_lock = threading.Lock()
        self.listening = False
        self.state = "off"       # off | loading | ready | hearing | thinking | speaking
        self.partial = ""
        self.level = 0.0
        self.mic_name = None
        self.ollama_ready = False
        self.ollama_active_model = None
        self.error = None
        self.last_heard = None
        self.last_reply = None
        self.history = []
        self._used_replies = []
        self._thread = None
        self._ollama_lock = threading.Lock()
        threading.Thread(target=self.ensure_ollama, daemon=True).start()

    # ---------------- Ollama Yerel Yapay Zeka Yönetimi ----------------
    @staticmethod
    def list_ollama_models() -> list[str]:
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return [m["name"] for m in data.get("models", [])]
        except Exception:
            return []

    def ensure_ollama(self) -> bool:
        """Ollama yerel servisi kapalıysa arka planda otomatik başlatır ve modeli GPU belleğine ısıtır."""
        with self._ollama_lock:
            models = self.list_ollama_models()
            if not models:
                exe = shutil.which("ollama")
                if exe:
                    try:
                        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                        subprocess.Popen([exe, "serve"], creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
                        for _ in range(12):
                            time.sleep(0.5)
                            models = self.list_ollama_models()
                            if models:
                                break
                    except Exception as e:
                        log.warning("Ollama otomatik başlatılamadı: %s", e)

            if not models:
                self.ollama_ready = False
                return False

            self.ollama_ready = True
            s = self.db.get_settings()
            pref = s.get("ollama_model", "gemma3:4b")
            if pref in models:
                self.ollama_active_model = pref
            else:
                for cand in ("gemma3:4b", "gemma3:latest", "qwen2.5-coder:7b"):
                    if cand in models:
                        self.ollama_active_model = cand
                        break
                else:
                    small = [m for m in models if "30b" not in m]
                    self.ollama_active_model = small[0] if small else models[0]
            log.info("Ollama yerel yapay zeka hazır: %s", self.ollama_active_model)
            return True

    # ---------------- Mikrofon Yönetimi ----------------
    @staticmethod
    def list_mics() -> list[dict]:
        try:
            import sounddevice as sd
            hostapis = sd.query_hostapis()
            mme_idx = next((i for i, h in enumerate(hostapis) if "MME" in h["name"]), 0)
            out = []
            for i, d in enumerate(sd.query_devices()):
                if d["max_input_channels"] > 0 and d["hostapi"] == mme_idx and i != 0:
                    out.append({"index": i, "name": d["name"].strip()})
            return out
        except Exception:
            return []

    def _pick_working_mic(self) -> tuple[int | None, str]:
        import numpy as np
        import sounddevice as sd

        s = self.db.get_settings()
        pref = int(s.get("mic_device", -1))
        mics = self.list_mics()
        if pref >= 0:
            for m in mics:
                if m["index"] == pref:
                    return pref, m["name"]

        candidates = []
        def_in = sd.default.device[0]
        if isinstance(def_in, int) and def_in >= 0:
            candidates.append(def_in)
        for m in mics:
            if m["index"] not in candidates:
                candidates.append(m["index"])

        best_idx, best_rms, best_name = None, -1.0, "Varsayılan Mikrofon"
        for idx in candidates[:5]:
            try:
                dev = sd.query_devices(idx)
                name = dev["name"].strip()
                if "Stereo" in name or "Hoparlör" in name:
                    continue
                buf = []
                with sd.RawInputStream(
                    device=idx, samplerate=16000, blocksize=1600, dtype="int16", channels=1,
                    callback=lambda indata, f, t, st: buf.append(np.frombuffer(bytes(indata), np.int16)),
                ):
                    time.sleep(0.22)
                arr = np.concatenate(buf) if buf else np.zeros(1, np.int16)
                rms = float(np.sqrt(np.mean(arr.astype(np.float32) ** 2)))
                peak = int(np.max(np.abs(arr)))
                score = rms if peak > 3 else -0.5
                if score > best_rms:
                    best_rms, best_idx, best_name = score, idx, name
            except Exception:
                continue
        return best_idx, best_name

    def _current_speaker(self) -> tuple[dict | None, str]:
        now = time.time()
        if self.engine is not None:
            if getattr(self.engine, "active_people", None):
                teachers = [p for p in self.engine.active_people if p.get("role") == "teacher"]
                return (teachers[0] if teachers else self.engine.active_people[0]), "camera_now"
            lsp = getattr(self.engine, "last_seen_person", None)
            if lsp and (now - lsp[0] <= 45):
                return lsp[1], "camera_recent"

        rec = self.db.one(
            "SELECT s.* FROM arrivals a JOIN students s ON s.id=a.student_id WHERE a.ts > ? ORDER BY a.ts DESC LIMIT 1",
            (now - 120,),
        )
        if rec:
            return rec, "camera_recent"

        teacher = self.db.one("SELECT * FROM students WHERE active=1 AND role='teacher' ORDER BY id LIMIT 1")
        if teacher:
            return teacher, "teacher_db"
        return None, "none"

    @property
    def available(self):
        return VOSK_MODEL.exists()

    def status(self):
        state = "speaking" if (self.listening and self.tts.speaking) else (self.state if self.listening else "off")
        return {
            "available": self.available,
            "listening": self.listening,
            "state": state,
            "partial": self.partial,
            "level": round(self.level, 2),
            "mic": self.mic_name,
            "ollama_ready": self.ollama_ready,
            "ollama_model": self.ollama_active_model,
            "error": self.error,
            "last_heard": self.last_heard,
            "last_reply": self.last_reply,
            "history": self.history[-12:],
        }

    def _publish(self):
        self.bus.publish({"type": "voice", "data": self.status()})

    def _ensure_model(self):
        with self.model_lock:
            if self.model is None:
                from vosk import Model, SetLogLevel
                SetLogLevel(-1)
                self.model = Model(str(VOSK_MODEL))
        return self.model

    def start(self):
        if self.listening:
            return self.status()
        if not self.available:
            self.error = "Türkçe ses tanıma modeli bulunamadı"
            self._publish()
            return self.status()
        self.listening = True
        self.state = "loading"
        self.partial = ""
        self.error = None
        self.db.set_settings({"voice_listen": True})
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self._publish()
        return self.status()

    def stop(self):
        self.listening = False
        self.state = "off"
        self.partial = ""
        self.level = 0.0
        self.db.set_settings({"voice_listen": False})
        self._publish()
        return self.status()

    def toggle(self, enable: bool | None = None):
        target = (not self.listening) if enable is None else bool(enable)
        return self.start() if target else self.stop()

    def _loop(self):
        try:
            import numpy as np
            import sounddevice as sd
            from vosk import KaldiRecognizer

            model = self._ensure_model()
            rec = KaldiRecognizer(model, 16000)
            q: queue.Queue[bytes] = queue.Queue()

            def cb(indata, frames, time_info, status):
                if not self.tts.speaking:
                    q.put(bytes(indata))

            mic_idx, mic_name = self._pick_working_mic()
            self.mic_name = mic_name
            log.info("Aktif mikrofon seçildi: [%s] %s", mic_idx, mic_name)

            last_pub = 0.0
            with sd.RawInputStream(device=mic_idx, samplerate=16000, blocksize=3200, dtype="int16", channels=1, callback=cb):
                self.state = "ready"
                self._publish()
                while self.listening:
                    try:
                        data = q.get(timeout=0.25)
                    except queue.Empty:
                        if self.tts.speaking and self.state != "speaking":
                            self.state = "speaking"
                            self.partial = ""
                            self._publish()
                        elif not self.tts.speaking and self.state == "speaking":
                            self.state = "ready"
                            self._publish()
                        continue

                    if self.tts.speaking:
                        rec.Reset()
                        if self.state != "speaking":
                            self.state = "speaking"
                            self.partial = ""
                            self._publish()
                        continue

                    arr = np.frombuffer(data, dtype=np.int16).astype(np.float32)
                    rms = float(np.sqrt(np.mean(arr * arr))) if len(arr) else 0.0
                    self.level = min(1.0, rms / 1800.0)

                    if rec.AcceptWaveform(data):
                        res = json.loads(rec.Result())
                        txt = (res.get("text") or "").strip()
                        self.partial = ""
                        if len(txt) >= 2:
                            self.state = "thinking"
                            self._publish()
                            self.handle_query(txt, source="mic")
                        else:
                            self.state = "ready"
                            self._publish()
                    else:
                        part = (json.loads(rec.PartialResult()).get("partial") or "").strip()
                        new_state = "hearing" if part else "ready"
                        now = time.time()
                        if part != self.partial or new_state != self.state or (now - last_pub > 0.35 and self.level > 0.08):
                            self.partial = part
                            self.state = new_state
                            last_pub = now
                            self._publish()
        except Exception as e:
            log.exception("Mikrofon dinleme hatası")
            self.error = f"Mikrofon açılamadı: {e}"
            self.listening = False
            self.state = "off"
            self._publish()

    # ---------------- Sınıf & Yoklama Bağlamı ----------------
    def _detect_class(self, t: str, default_cls: str | None = None) -> str | None:
        classes = [
            r["class_name"] for r in self.db.q(
                "SELECT DISTINCT class_name FROM students WHERE active=1 AND role='student' ORDER BY class_name"
            )
        ]
        if not classes:
            return None
        for c in classes:
            cl = tr_lower(c)
            compact = re.sub(r"[^a-z0-9çğıöşü]", "", cl)
            if cl in t or compact in re.sub(r"\s+", "", t):
                return c
        words = t.split()
        for i, w in enumerate(words):
            num = WORD_NUMS.get(w, w if w.isdigit() else None)
            if num and i + 1 < len(words):
                let = WORD_LETTERS.get(words[i + 1])
                if let and f"{num}/{let}" in classes:
                    return f"{num}/{let}"
            if num:
                for c in classes:
                    if c.startswith(f"{num}/"):
                        return c
        if default_cls and default_cls in classes:
            return default_cls
        cur = current_lesson(self.db)
        if cur["active_class"] and cur["active_class"] in classes:
            return cur["active_class"]
        last = self.db.one(
            "SELECT s.class_name FROM arrivals a JOIN students s ON s.id=a.student_id "
            "WHERE a.day=? AND s.role='student' ORDER BY a.ts DESC LIMIT 1",
            (today(),),
        )
        return last["class_name"] if last else classes[0]

    def _attendance_summary(self, cls: str):
        day = today()
        rows = self.db.q(
            "SELECT s.id, s.school_no, s.full_name, a.first_ts "
            "FROM students s LEFT JOIN (SELECT student_id, MIN(ts) first_ts FROM arrivals WHERE day=? GROUP BY student_id) a "
            "ON a.student_id=s.id WHERE s.active=1 AND s.role='student' AND s.class_name=? ORDER BY CAST(s.school_no AS INTEGER)",
            (day, cls),
        )
        present = [r for r in rows if r["first_ts"] is not None]
        absent = [r for r in rows if r["first_ts"] is None]
        return rows, present, absent

    def _build_live_context(self, text: str, class_hint: str | None = None) -> dict:
        """Yerel yapay zekaya (LLM) verilecek canlı kamera, öğretmen, öğrenci, yoklama ve ders programı özeti."""
        t = tr_lower(text)
        s = self.db.get_settings()
        cur = current_lesson(self.db)
        cls = self._detect_class(t, class_hint)
        speaker, sp_src = self._current_speaker()
        teacher = self.db.one("SELECT * FROM students WHERE active=1 AND role='teacher' ORDER BY id LIMIT 1")
        teacher_name = tr_title(teacher["full_name"]) if teacher else "Sezai Kaya"

        if speaker:
            sp_full = tr_title(speaker["full_name"])
            sp_first = first_name(speaker["full_name"])
            sp_role = speaker.get("role") or "student"
            if sp_role == "teacher":
                speaker_desc = f"{sp_full} (Bilişim Teknolojileri Öğretmeni - Sınıfın Kralı ve Sultanı)"
            else:
                speaker_desc = f"{sp_full} ({speaker['class_name']} sınıfı öğrencisi, Okul No: {speaker['school_no']})"
        else:
            sp_full = teacher_name
            sp_first = first_name(teacher_name)
            sp_role = "teacher"
            speaker_desc = f"{teacher_name} (Bilişim Teknolojileri Öğretmeni)"

        # Yoklama bilgisi
        att_desc = "Kayıtlı sınıf yok."
        if cls:
            rows, present, absent = self._attendance_summary(cls)
            p_names = ", ".join(tr_title(r["full_name"]) for r in present[:8]) or "Henüz kimse gelmedi"
            a_names = ", ".join(tr_title(r["full_name"]) for r in absent[:6]) or "Eksik yok, herkes sınıfta"
            if len(absent) > 6:
                a_names += f" ve {len(absent) - 6} öğrenci daha"
            att_desc = (
                f"{cls} sınıfı TOPLAM MEVCUT: {len(rows)} öğrenci. "
                f"BUGÜN GELEN SAYISI: {len(present)} kişi ({p_names}). "
                f"BUGÜN GELMEYEN TOPLAM SAYISI: {len(absent)} kişi (İlk birkaç isim: {a_names})."
            )

        # Cümlede adı geçen özel bir öğrenci varsa onun durumunu da ekle
        mentioned_note = ""
        for st in self.db.q("SELECT id, full_name, class_name, school_no, role FROM students WHERE active=1"):
            fn = tr_lower(st["full_name"])
            first = tr_lower(first_name(st["full_name"]))
            if fn in t or (len(first) >= 3 and re.search(rf"\b{re.escape(first)}\b", t)):
                arr = self.db.one("SELECT MIN(ts) ts FROM arrivals WHERE student_id=? AND day=?", (st["id"], today()))
                nm = tr_title(st["full_name"])
                if arr and arr["ts"]:
                    saat = dt.datetime.fromtimestamp(arr["ts"]).strftime("%H:%M")
                    mentioned_note = f"Sorulan kişi: {nm} ({st['class_name']}) bugün saat {saat}'de sınıfa GELDİ."
                else:
                    mentioned_note = f"Sorulan kişi: {nm} ({st['class_name']}) bugün henüz sınıfa GELMEDİ."
                break

        # Ders programı özeti
        if cur["active_period"]:
            p = cur["active_period"]
            lesson_desc = f"Şu an {p['period']}. ders ({p['start_time']}-{p['end_time']}), aktif sınıf: {cur['active_class'] or 'Atanmamış'}."
        elif cur["next_period"] and cur["next_class"]:
            lesson_desc = f"Şu an ders arası. Sıradaki ders: {cur['next_period']['period']}. ders saat {cur['next_period']['start_time']}'da {cur['next_class']} sınıfı."
        else:
            lesson_desc = "Şu an ders saatleri dışındayız."

        return {
            "settings": s,
            "cls": cls,
            "cur": cur,
            "speaker": speaker,
            "sp_src": sp_src,
            "sp_full": sp_full,
            "sp_first": sp_first,
            "sp_role": sp_role,
            "teacher_name": teacher_name,
            "speaker_desc": speaker_desc,
            "att_desc": att_desc,
            "mentioned_note": mentioned_note,
            "lesson_desc": lesson_desc,
        }

    def _ask_ollama(self, text: str, ctx: dict) -> str | None:
        """Tüm konuşmaları yerel Ollama LLM üzerinden esprili kişilikle cevaplar."""
        s = ctx["settings"]
        if not s.get("ollama_enabled", True):
            return None
        if not self.ollama_ready and not self.ensure_ollama():
            return None

        # Kullanıcının seçtiği model indirildiyse ona geç
        models = self.list_ollama_models()
        pref = s.get("ollama_model", "gemma3:4b")
        if pref in models:
            model_to_use = pref
        elif "gemma3:4b" in models:
            model_to_use = "gemma3:4b"
        elif "qwen2.5-coder:7b" in models:
            model_to_use = "qwen2.5-coder:7b"
        else:
            small = [m for m in models if "30b" not in m]
            model_to_use = small[0] if small else (models[0] if models else pref)
        self.ollama_active_model = model_to_use

        custom_prompt = (s.get("llm_prompt") or DEFAULT_LLM_PROMPT).format(
            okul=s.get("school_name", "Bilişim Sınıfı"),
            asistan=s.get("assistant_name", "Bilge"),
            ogretmen=ctx["teacher_name"],
        )

        sys_prompt = (
            f"{custom_prompt}\n\n"
            f"KESİN KURALLAR:\n"
            f"1) Yoklama veya öğrenci sayısı sorulursa AŞAĞIDAKİ VERİYİ BİREBİR SÖYLE, asla kafandan sayı uydurma.\n"
            f"2) 'Ben kimim' diye sorulursa karşındaki kişinin adını ve ünvanını aşağıdan bakıp söyle.\n"
            f"3) Günlük muhabbet sorulursa (yemek, futbol, hava, teknoloji, espri) doğrudan sorulan konuya çok komik ve zekice cevap ver, öğretmene 'Kralım, Sultanım, Efsane Hocam' diye yağ çek.\n"
            f"4) Cevabın EN FAZLA 2 CÜMLE olsun, emoji kullanma.\n\n"
            f"--- GÜNCEL SINIF VE KAMERA VERİLERİ ---\n"
            f"• Karşındaki / Konuşan Kişi: {ctx['speaker_desc']}\n"
            f"• Sınıfın Öğretmeni (Kral/Sultan): {ctx['teacher_name']}\n"
            f"• Tarih ve Saat: {ctx['cur']['day_name']}, {dt.datetime.now().strftime('%H:%M')}\n"
            f"• Ders Durumu: {ctx['lesson_desc']}\n"
            f"• Bugünkü Yoklama ({ctx['cls'] or 'Genel'}): {ctx['att_desc']}\n"
            + (f"• Özel Öğrenci Sorgusu: {ctx['mentioned_note']}\n" if ctx["mentioned_note"] else "")
        )

        try:
            with self._ollama_lock:
                payload = json.dumps({
                    "model": model_to_use,
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        *[{"role": m["role"], "content": m["text"]} for m in self.history[-6:]],
                        {"role": "user", "content": text},
                    ],
                    "stream": False,
                    "keep_alive": "5m",
                    "options": {"temperature": 0.75, "num_predict": 110},
                }).encode("utf-8")
                req = urllib.request.Request(
                    "http://127.0.0.1:11434/api/chat",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=45.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    ans = ((data.get("message") or {}).get("content") or "").strip()
                    ans = re.sub(r"[*#_`~]+", "", ans).strip()
                    return ans if len(ans) > 2 else None
        except Exception as e:
            log.warning("Ollama yanıt hatası: %s", e)
            return None

    # ---------------- Ana Konuşma Beyni ----------------
    def answer(self, text: str, class_hint: str | None = None) -> str:
        ctx = self._build_live_context(text, class_hint)
        t = tr_lower(text.strip())

        # 1) ÖNCE GERÇEK YEREL YAPAY ZEKA (OLLAMA):
        # Hem yoklama/ders/kimlik verilerini bilir hem de sorulan her muhabbet sorusuna
        # basmakalıp olmadan, esprili ve yağ çeken üslupla doğrudan cevap üretir.
        llm_reply = self._ask_ollama(text, ctx)
        if llm_reply:
            return llm_reply

        # 2) YEDEK (Eğer Ollama kapalıysa devreye giren kural tabanlı cevaplar):
        cls = ctx["cls"]
        sp_name = ctx["sp_first"]
        sp_full = ctx["sp_full"]
        sp_role = ctx["sp_role"]

        if any(k in t for k in ("ben kimim", "beni tanıdın", "adım ne", "kimim ben")):
            if sp_role == "teacher":
                return f"Siz bu bilişim sınıfının tek hükümdarı, kodların imparatoru efsane öğretmenimiz {sp_full} hocamsınız! Emredersiniz kralım!"
            return f"Sen {ctx['speaker']['class_name'] if ctx['speaker'] else '6/A'} sınıfının parlayan yıldızı {sp_full} arkadaşımızsın!"

        if any(k in t for k in ("gelmeyen", "gelmedi", "kim yok", "eksik", "yoklama")):
            return f"Emredersiniz sultanım! {ctx['att_desc']}"

        if ctx["mentioned_note"]:
            return ctx["mentioned_note"]

        return f"Kralım {sp_name} hocam, yerel yapay zeka servisim şu an uyuyor ama ben her zaman emrinizdeyim sultanım!"

    def handle_query(self, text: str, class_hint: str | None = None, source: str = "ui") -> dict:
        reply = self.answer(text, class_hint)
        self.last_heard = text
        self.last_reply = reply
        now = dt.datetime.now().strftime("%H:%M")
        self.history.append({"role": "user", "text": text, "time": now, "source": source})
        self.history.append({"role": "assistant", "text": reply, "time": now, "source": source})
        self.history = self.history[-20:]
        self._publish()
        self.tts.say(reply, {"query": text, "source": source})
        return {"query": text, "reply": reply, "history": self.history[-12:]}
