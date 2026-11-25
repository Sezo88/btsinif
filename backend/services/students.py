"""Öğrenci listesi içe aktarma ve fotoğraf kaydı."""
import datetime as dt
import io
import re
import shutil
import time
import uuid

import cv2
import numpy as np
import openpyxl

from ..config import DATA
from ..engine.pipeline import crop_face
from .util import save_jpg, tr_lower

HEADER_MAP = {
    "okulno": "school_no", "no": "school_no", "öğrencino": "school_no",
    "adısoyadı": "full_name", "adsoyad": "full_name", "adısoyad": "full_name",
    "sınıfı": "class_name", "sınıf": "class_name", "sınıfşube": "class_name",
    "doğumtarihi": "birth_date",
}


def _norm(v):
    return re.sub(r"[^a-zçğıöşü]", "", tr_lower(str(v or "")))


def import_xlsx(db, data: bytes):
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    header_idx, cols = None, {}
    for i, row in enumerate(rows[:30]):
        m = {}
        for j, v in enumerate(row):
            key = HEADER_MAP.get(_norm(v))
            if key and key not in m:
                m[key] = j
        if "school_no" in m and "full_name" in m and "class_name" in m:
            header_idx, cols = i, m
            break
    if header_idx is None:
        raise ValueError("Başlık satırı bulunamadı (Okul No, Adı Soyadı, Sınıfı sütunları gerekli)")

    added = updated = 0
    classes = set()
    now = time.time()
    for row in rows[header_idx + 1:]:
        def get(k):
            j = cols.get(k)
            return row[j] if j is not None and j < len(row) else None
        no, name, cls = get("school_no"), get("full_name"), get("class_name")
        if no is None or not name or not cls:
            continue
        if isinstance(no, float) and no.is_integer():
            no = int(no)
        no, name, cls = str(no).strip(), " ".join(str(name).split()), str(cls).strip().upper()
        birth = get("birth_date")
        if isinstance(birth, (dt.date, dt.datetime)):
            birth = birth.strftime("%d.%m.%Y")
        birth = str(birth).strip() if birth else None
        exists = db.one("SELECT id FROM students WHERE school_no=?", (no,))
        if exists:
            db.ex("UPDATE students SET full_name=?, class_name=?, birth_date=?, active=1 WHERE id=?",
                  (name, cls, birth, exists["id"]))
            updated += 1
        else:
            db.ex("INSERT INTO students(school_no, full_name, class_name, birth_date, created_at) VALUES(?,?,?,?,?)",
                  (no, name, cls, birth, now))
            added += 1
        classes.add(cls)
    return {"added": added, "updated": updated, "classes": sorted(classes)}


class EnrollError(Exception):
    pass


def add_photo(db, engine, gallery, student_id: int, img, source="file"):
    """Fotoğraftaki yüzü kontrol eder, programın klasörüne kopyalar ve imzasını kaydeder."""
    st = db.one("SELECT * FROM students WHERE id=?", (student_id,))
    if not st:
        raise EnrollError("Öğrenci bulunamadı")
    if img is None:
        raise EnrollError("Görüntü okunamadı")
    h, w = img.shape[:2]
    if max(h, w) > 1600:
        s = 1600 / max(h, w)
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)

    faces = engine.analyze(img)
    if not faces:
        raise EnrollError("Fotoğrafta yüz bulunamadı")
    f = faces[0]
    warnings = []
    if len(faces) > 1 and faces[1].area > 0.5 * f.area:
        raise EnrollError("Fotoğrafta birden fazla belirgin yüz var. Tek kişilik fotoğraf seçin.")
    if len(faces) > 1:
        warnings.append("Fotoğrafta başka küçük yüzler de var, en büyük yüz kullanıldı.")
    q = f.quality
    if q["size"] < 70:
        warnings.append("Yüz çok küçük, daha yakın çekilmiş fotoğraf doğruluğu artırır.")
    if q["blur"] < 30:
        warnings.append("Fotoğraf bulanık görünüyor.")
    if abs(q["yaw"]) > 0.5:
        warnings.append("Yüz çok yana dönük, karşıdan çekilmiş fotoğraf daha iyidir.")

    emb = engine.embed_robust(f.aligned)
    s = db.get_settings()
    m = gallery.match(emb[None])[0]
    if m[0] is not None and m[0] != student_id and m[1] >= s["rec_threshold"]:
        other = gallery.students.get(m[0])
        if other:
            warnings.append(
                f"Dikkat: Bu yüz {other['full_name']} ({other['class_name']}) öğrencisine çok benziyor "
                f"(%{int(m[1] * 100)}). Doğru öğrenciyi seçtiğinizden emin olun."
            )

    key = uuid.uuid4().hex[:12]
    path = save_jpg(img, f"photos/{student_id}/{key}.jpg", 92)
    face = crop_face(img, f.bbox, expand=0.5, out=256)
    face_path = save_jpg(face, f"photos/{student_id}/{key}_face.jpg", 90)
    score = round(min(1.0, q["size"] / 150) * min(1.0, q["blur"] / 100) * (1 - min(1.0, abs(q["yaw"]))), 3)
    now = time.time()
    pid = db.ex("INSERT INTO photos(student_id, path, face_path, source, quality, created_at) VALUES(?,?,?,?,?,?)",
                (student_id, path, face_path, source, score, now))
    db.ex("INSERT INTO embeddings(student_id, photo_id, vector, created_at) VALUES(?,?,?,?)",
          (student_id, pid, emb.astype(np.float32).tobytes(), now))
    gallery.reload()
    return {"id": pid, "path": path, "face_path": face_path, "quality": score, "warnings": warnings}


def delete_photo(db, gallery, photo_id):
    p = db.one("SELECT * FROM photos WHERE id=?", (photo_id,))
    if not p:
        return False
    for rel in (p["path"], p["face_path"]):
        if rel:
            (DATA / rel).unlink(missing_ok=True)
    db.ex("DELETE FROM photos WHERE id=?", (photo_id,))
    gallery.reload()
    return True


def delete_student(db, gallery, sid):
    """KVKK: öğrencinin tüm fotoğraf, imza ve kayıtlarını siler."""
    for r in db.q("SELECT snapshot FROM arrivals WHERE student_id=? AND snapshot IS NOT NULL", (sid,)):
        (DATA / r["snapshot"]).unlink(missing_ok=True)
    shutil.rmtree(DATA / "photos" / str(sid), ignore_errors=True)
    db.ex("DELETE FROM students WHERE id=?", (sid,))
    gallery.reload()
