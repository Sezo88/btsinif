"""FastAPI uygulaması - yalnızca 127.0.0.1 üzerinden erişilir."""
import asyncio
import datetime as dt
import io
import logging
import shutil
import time
import uuid
from contextlib import asynccontextmanager

import cv2
import numpy as np
import openpyxl
from fastapi import FastAPI, File, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openpyxl.styles import Alignment, Font, PatternFill

from .config import DATA, FRONTEND_DIST
from .db import DB
from .engine.gallery import Gallery
from .engine.pipeline import Engine
from .services.arrivals import ArrivalService
from .services.schedule import current_lesson, get_periods, get_timetable, import_schedule_xlsx, save_periods, save_timetable
from .services.students import EnrollError, add_photo, delete_photo, delete_student, import_xlsx
from .services.tts import TTS
from .services.util import Bus, first_name, media_url, remove_media, today
from .services.voice import VoiceAssistant

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("btsinif.api")

db = DB()
bus = Bus()
gallery = Gallery(db)
engine = Engine(db, gallery, bus)
tts = TTS(db, bus)
voice = VoiceAssistant(db, bus, tts, engine)
arrivals = ArrivalService(db, gallery, bus, tts)
engine.on_confirm = arrivals.on_confirm
engine.on_unknown = arrivals.on_unknown


@asynccontextmanager
async def lifespan(app):
    bus.attach(asyncio.get_running_loop())
    try:
        arrivals.purge_old()
    except Exception:
        log.exception("Temizlik hatası")
    s = db.get_settings()
    if s["autostart"]:
        engine.start()
    if s.get("voice_listen"):
        voice.start()
    yield
    voice.stop()
    engine.stop()


app = FastAPI(title="BT Sınıf Asistanı", lifespan=lifespan)


def _err(msg, code=400):
    raise HTTPException(status_code=code, detail=msg)


# ------------------------------------------------------------------ durum
@app.get("/api/status")
def status():
    return {**engine.status(), "tts": tts.available, "tts_error": tts.error, "voice": voice.status()}


@app.get("/api/stats")
def stats():
    day = today()
    return {
        "students": db.one("SELECT COUNT(*) n FROM students WHERE active=1")["n"],
        "enrolled": db.one("SELECT COUNT(DISTINCT student_id) n FROM embeddings")["n"],
        "classes": db.one("SELECT COUNT(DISTINCT class_name) n FROM students WHERE active=1")["n"],
        "today": db.one("SELECT COUNT(DISTINCT student_id) n FROM arrivals WHERE day=?", (day,))["n"],
        "unknowns": db.one("SELECT COUNT(*) n FROM unknowns")["n"],
        "recent": recent_arrivals(15),
        "lesson": current_lesson(db),
    }


# ------------------------------------------------------------------ ders programı & saatler
@app.get("/api/schedule")
def schedule_get():
    return {
        "periods": get_periods(db),
        "timetable": get_timetable(db),
        "current": current_lesson(db),
        "classes": [r["class_name"] for r in db.q("SELECT DISTINCT class_name FROM students WHERE active=1 ORDER BY class_name")],
    }


@app.put("/api/schedule/periods")
async def schedule_put_periods(request: Request):
    b = await request.json()
    return {"periods": save_periods(db, b.get("periods") or []), "current": current_lesson(db)}


@app.put("/api/schedule/timetable")
async def schedule_put_timetable(request: Request):
    b = await request.json()
    return {"timetable": save_timetable(db, b.get("timetable") or []), "current": current_lesson(db)}


@app.post("/api/schedule/import")
async def schedule_import(file: UploadFile = File(...)):
    try:
        res = import_schedule_xlsx(db, await file.read())
    except ValueError as e:
        _err(str(e))
    return {**res, "timetable": get_timetable(db), "current": current_lesson(db)}


@app.get("/api/arrivals/recent")
def recent_arrivals(limit: int = 30):
    rows = db.q(
        "SELECT a.id, a.student_id, a.ts, a.similarity, a.snapshot, s.full_name, s.class_name, "
        "(SELECT face_path FROM photos p WHERE p.student_id=s.id ORDER BY p.id LIMIT 1) face "
        "FROM arrivals a JOIN students s ON s.id=a.student_id WHERE a.day=? ORDER BY a.ts DESC LIMIT ?",
        (today(), limit),
    )
    for r in rows:
        r["snapshot"] = media_url(r["snapshot"])
        r["face"] = media_url(r["face"])
        r["first_name"] = first_name(r["full_name"])
    return rows


# ------------------------------------------------------------------ motor
@app.post("/api/engine/start")
def engine_start():
    engine.start()
    return engine.status()


@app.post("/api/engine/stop")
def engine_stop():
    engine.stop()
    return engine.status()


@app.post("/api/engine/pause")
def engine_pause(value: bool = True):
    engine.paused = value
    engine._publish_status()
    return engine.status()


@app.get("/api/cameras")
def cameras():
    found = []
    current = int(db.get_settings()["camera_index"])
    for i in range(5):
        if engine.running and i == current:
            found.append({"index": i, "name": f"Kamera {i} (kullanımda)"})
            continue
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            ok, _ = cap.read()
            if ok:
                found.append({"index": i, "name": f"Kamera {i}"})
        cap.release()
    return found


@app.get("/api/stream")
async def stream():
    async def gen():
        engine.viewers += 1
        last = -1
        try:
            while True:
                if engine.preview is not None and engine.preview_id != last:
                    last = engine.preview_id
                    frame = engine.preview
                    yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n"
                await asyncio.sleep(0.04)
        finally:
            engine.viewers -= 1
    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})


# ------------------------------------------------------------------ ayarlar
@app.get("/api/settings")
def get_settings():
    return db.get_settings()


@app.put("/api/settings")
async def put_settings(request: Request):
    body = await request.json()
    before = db.get_settings()
    after = db.set_settings(body)
    cam_keys = ("camera_index", "camera_width", "camera_height")
    if engine.running and any(before[k] != after[k] for k in cam_keys):
        await asyncio.to_thread(engine.restart)
    if voice.listening and before.get("mic_device") != after.get("mic_device"):
        voice.stop()
        voice.start()
    return after


# ------------------------------------------------------------------ öğrenciler
@app.post("/api/import")
async def import_students(file: UploadFile = File(...)):
    try:
        res = import_xlsx(db, await file.read())
    except ValueError as e:
        _err(str(e))
    gallery.reload()
    return res


@app.get("/api/classes")
def classes():
    return db.q(
        "SELECT s.class_name name, MAX(s.role) role, COUNT(*) total, "
        "SUM(CASE WHEN EXISTS(SELECT 1 FROM embeddings e WHERE e.student_id=s.id) THEN 1 ELSE 0 END) enrolled "
        "FROM students s WHERE s.active=1 GROUP BY s.class_name "
        "ORDER BY CASE WHEN MAX(s.role)='teacher' THEN 0 ELSE 1 END, s.class_name"
    )


@app.get("/api/students")
def students(class_name: str | None = None):
    sql = "SELECT * FROM students WHERE active=1"
    params = ()
    if class_name:
        sql += " AND class_name=?"
        params = (class_name,)
    rows = db.q(sql + " ORDER BY CASE WHEN role='teacher' THEN 0 ELSE 1 END, class_name, CAST(school_no AS INTEGER)", params)
    photos = db.q("SELECT id, student_id, path, face_path, quality, source FROM photos ORDER BY id")
    by = {}
    for p in photos:
        p["url"] = media_url(p["path"])
        p["face_url"] = media_url(p["face_path"])
        by.setdefault(p["student_id"], []).append(p)
    for r in rows:
        r["photos"] = by.get(r["id"], [])
    return rows


@app.post("/api/students")
async def create_student(request: Request):
    b = await request.json()
    role = "teacher" if b.get("role") == "teacher" else "student"
    full_name = (b.get("full_name") or "").strip().upper()
    if not full_name:
        _err("Ad soyad zorunlu")
    if role == "teacher":
        school_no = str(b.get("school_no") or f"OGRT-{int(time.time()) % 10000}").strip()
        class_name = "ÖĞRETMEN"
        title = (b.get("title") or "Bilişim Teknolojileri Öğretmeni").strip()
    else:
        school_no = str(b.get("school_no") or "").strip()
        class_name = (b.get("class_name") or "").strip().upper()
        title = None
        if not school_no or not class_name:
            _err("Okul no ve sınıf zorunlu")
    if db.one("SELECT id FROM students WHERE school_no=?", (school_no,)):
        _err("Bu numara/kod zaten kayıtlı")
    sid = db.ex(
        "INSERT INTO students(school_no, full_name, class_name, birth_date, role, title, created_at) VALUES(?,?,?,?,?,?,?)",
        (school_no, full_name, class_name, b.get("birth_date"), role, title, time.time()),
    )
    gallery.reload()
    return {"id": sid, "class_name": class_name, "role": role}


@app.patch("/api/students/{sid}")
async def update_student(sid: int, request: Request):
    b = await request.json()
    if "consent" in b:
        db.ex("UPDATE students SET consent=? WHERE id=?", (1 if b["consent"] else 0, sid))
    if "role" in b:
        new_role = "teacher" if b["role"] == "teacher" else "student"
        new_cls = "ÖĞRETMEN" if new_role == "teacher" else (b.get("class_name") or "6/A")
        db.ex("UPDATE students SET role=?, class_name=?, title=? WHERE id=?",
              (new_role, new_cls, b.get("title") or ("Bilişim Teknolojileri Öğretmeni" if new_role == "teacher" else None), sid))
    gallery.reload()
    return db.one("SELECT * FROM students WHERE id=?", (sid,))


@app.delete("/api/students/{sid}")
def remove_student(sid: int):
    delete_student(db, gallery, sid)
    return {"ok": True}


@app.post("/api/students/{sid}/photos")
async def upload_photos(sid: int, files: list[UploadFile] = File(...)):
    results = []
    for f in files:
        data = await f.read()
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        try:
            r = await asyncio.to_thread(add_photo, db, engine, gallery, sid, img, "file")
            r["url"], r["face_url"] = media_url(r["path"]), media_url(r["face_path"])
            results.append({"file": f.filename, "ok": True, **r})
        except EnrollError as e:
            results.append({"file": f.filename, "ok": False, "error": str(e)})
        except Exception as e:
            log.exception("Fotoğraf eklenemedi")
            results.append({"file": f.filename, "ok": False, "error": f"Hata: {e}"})
    return results


@app.post("/api/students/{sid}/capture")
async def capture_photo(sid: int):
    frame = engine.latest_frame()
    if frame is None:
        _err("Kamera çalışmıyor")
    try:
        r = await asyncio.to_thread(add_photo, db, engine, gallery, sid, frame, "camera")
    except EnrollError as e:
        _err(str(e))
    except Exception as e:
        log.exception("Kameradan fotoğraf eklenemedi")
        _err(f"Fotoğraf işlenemedi: {e}")
    r["url"], r["face_url"] = media_url(r["path"]), media_url(r["face_path"])
    return r


@app.delete("/api/photos/{pid}")
def remove_photo(pid: int):
    if not delete_photo(db, gallery, pid):
        _err("Fotoğraf bulunamadı", 404)
    return {"ok": True}


# ------------------------------------------------------------------ yoklama
def _attendance(day, class_name):
    return db.q(
        "SELECT s.id, s.school_no, s.full_name, s.class_name, s.consent, a.first_ts, a.cnt, "
        "(SELECT face_path FROM photos p WHERE p.student_id=s.id ORDER BY p.id LIMIT 1) face "
        "FROM students s LEFT JOIN (SELECT student_id, MIN(ts) first_ts, COUNT(*) cnt FROM arrivals "
        "WHERE day=? GROUP BY student_id) a ON a.student_id=s.id "
        "WHERE s.active=1 AND s.role='student' AND s.class_name=? ORDER BY CAST(s.school_no AS INTEGER)",
        (day, class_name),
    )


@app.get("/api/attendance")
def attendance(class_name: str, day: str | None = None):
    rows = _attendance(day or today(), class_name)
    for r in rows:
        r["face"] = media_url(r["face"])
    return rows


@app.post("/api/attendance/mark")
async def mark_attendance(request: Request):
    b = await request.json()
    sid, day, present = int(b["student_id"]), b.get("day") or today(), bool(b["present"])
    if present:
        d = dt.date.fromisoformat(day)
        ts = time.time() if day == today() else dt.datetime.combine(d, dt.time(8, 0)).timestamp()
        db.ex("INSERT INTO arrivals(student_id, ts, day, similarity) VALUES(?,?,?,NULL)", (sid, ts, day))
    else:
        for r in db.q("SELECT snapshot FROM arrivals WHERE student_id=? AND day=?", (sid, day)):
            remove_media(r["snapshot"])
        db.ex("DELETE FROM arrivals WHERE student_id=? AND day=?", (sid, day))
    return {"ok": True}


@app.get("/api/attendance/export")
def export_attendance(class_name: str, day: str | None = None):
    day = day or today()
    rows = _attendance(day, class_name)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Yoklama"
    s = db.get_settings()
    ws.append([f"{s['school_name']} - Bilişim Sınıfı Yoklama"])
    ws.append([f"Sınıf: {class_name}   Tarih: {dt.date.fromisoformat(day).strftime('%d.%m.%Y')}"])
    ws.append([])
    ws.append(["Okul No", "Adı Soyadı", "Durum", "Giriş Saati"])
    for c in ws[4]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="4F46E5")
    present = 0
    for r in rows:
        ok = r["first_ts"] is not None
        present += ok
        ws.append([r["school_no"], r["full_name"], "Geldi" if ok else "Gelmedi",
                   dt.datetime.fromtimestamp(r["first_ts"]).strftime("%H:%M") if ok else ""])
    ws.append([])
    ws.append([f"Toplam: {len(rows)}  Gelen: {present}  Gelmeyen: {len(rows) - present}"])
    ws["A1"].font = Font(bold=True, size=14)
    for col, wdt in zip("ABCD", (10, 32, 12, 12)):
        ws.column_dimensions[col].width = wdt
    for row in ws.iter_rows(min_row=5):
        for c in row:
            c.alignment = Alignment(vertical="center")
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"yoklama_{class_name.replace('/', '-')}_{day}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


# ------------------------------------------------------------------ bilinmeyenler
@app.get("/api/unknowns")
def unknowns():
    rows = db.q("SELECT u.id, u.ts, u.snapshot, u.best_student_id, u.best_sim, s.full_name best_name, "
                "s.class_name best_class FROM unknowns u LEFT JOIN students s ON s.id=u.best_student_id "
                "ORDER BY u.ts DESC LIMIT 200")
    for r in rows:
        r["snapshot"] = media_url(r["snapshot"])
    return rows


@app.post("/api/unknowns/{uid}/assign")
async def assign_unknown(uid: int, request: Request):
    b = await request.json()
    sid = int(b["student_id"])
    u = db.one("SELECT * FROM unknowns WHERE id=?", (uid,))
    st = db.one("SELECT id FROM students WHERE id=?", (sid,))
    if not u or not st:
        _err("Kayıt bulunamadı", 404)
    now = time.time()
    rel = None
    if u["snapshot"] and (DATA / u["snapshot"]).exists():
        rel = f"photos/{sid}/{uuid.uuid4().hex[:12]}_cam.jpg"
        (DATA / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(DATA / u["snapshot"]), str(DATA / rel))
    pid = db.ex("INSERT INTO photos(student_id, path, face_path, source, quality, created_at) VALUES(?,?,?,?,?,?)",
                (sid, rel or "", rel, "camera", None, now))
    db.ex("INSERT INTO embeddings(student_id, photo_id, vector, created_at) VALUES(?,?,?,?)",
          (sid, pid, u["vector"], now))
    db.ex("DELETE FROM unknowns WHERE id=?", (uid,))
    gallery.reload()
    return {"ok": True}


@app.delete("/api/unknowns/{uid}")
def delete_unknown(uid: int):
    u = db.one("SELECT snapshot FROM unknowns WHERE id=?", (uid,))
    if u:
        remove_media(u["snapshot"])
        db.ex("DELETE FROM unknowns WHERE id=?", (uid,))
    return {"ok": True}


@app.delete("/api/unknowns")
def clear_unknowns():
    for u in db.q("SELECT snapshot FROM unknowns"):
        remove_media(u["snapshot"])
    db.ex("DELETE FROM unknowns")
    return {"ok": True}


# ------------------------------------------------------------------ asistan
@app.post("/api/assistant/say")
async def assistant_say(request: Request):
    b = await request.json()
    text = (b.get("text") or "").strip()
    if not text:
        _err("Metin boş")
    tts.say(text[:400])
    return {"ok": True}


@app.post("/api/assistant/ask")
async def assistant_ask(request: Request):
    b = await request.json()
    text = (b.get("text") or "").strip()
    cls = b.get("class_name")
    if not text:
        _err("Soru boş")
    return voice.handle_query(text, class_hint=cls, source="ui")


@app.get("/api/voice/status")
def voice_status():
    return voice.status()


@app.get("/api/mics")
def mics():
    return voice.list_mics()


@app.get("/api/ollama/models")
def ollama_models():
    voice.ensure_ollama()
    return {"ready": voice.ollama_ready, "active": voice.ollama_active_model, "models": voice.list_ollama_models()}


@app.post("/api/voice/listen")
async def voice_listen(request: Request):
    b = await request.json()
    return voice.toggle(b.get("enable"))


@app.post("/api/assistant/test")
def assistant_test():
    st = db.one("SELECT * FROM students WHERE active=1 ORDER BY RANDOM() LIMIT 1")
    name = first_name(st["full_name"]) if st else "Dostum"
    event = {"id": 0, "student_id": st["id"] if st else 0, "full_name": st["full_name"] if st else "Test",
             "first_name": name, "class_name": st["class_name"] if st else "", "ts": time.time(),
             "similarity": 1.0, "snapshot": None, "greeting": f"Merhaba {name}, hoş geldin! Bu bir denemedir.",
             "birthday": False, "class_count": 0, "class_total": 0, "test": True}
    bus.publish({"type": "arrival", "data": event})
    tts.say(event["greeting"], {"arrival": event})
    return {"ok": True}


# ------------------------------------------------------------------ websocket
@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    q = bus.subscribe()
    try:
        await websocket.send_json({"type": "status", "data": engine.status()})
        while True:
            msg = await q.get()
            await websocket.send_json(msg)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        bus.unsubscribe(q)


# ------------------------------------------------------------------ statik dosyalar
for sub in ("photos", "snapshots", "unknown"):
    (DATA / sub).mkdir(parents=True, exist_ok=True)
    app.mount(f"/media/{sub}", StaticFiles(directory=DATA / sub), name=f"media-{sub}")

if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = FRONTEND_DIST / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(FRONTEND_DIST / "index.html")
else:
    @app.get("/")
    def no_ui():
        return JSONResponse({"error": "Arayüz derlenmemiş: frontend klasöründe 'npm run build' çalıştırın."})
