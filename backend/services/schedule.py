"""Ders saatleri (ziller) ve haftalık ders programı yönetimi."""
import datetime as dt
import io
import re

import openpyxl

from .util import tr_lower

DAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

DAY_MAP = {
    "pazartesi": 0, "pzt": 0,
    "salı": 1, "sali": 1, "sal": 1,
    "çarşamba": 2, "carsamba": 2, "çrş": 2, "crs": 2,
    "perşembe": 3, "persembe": 3, "prş": 3, "prs": 3,
    "cuma": 4, "cum": 4,
    "cumartesi": 5, "cmt": 5,
    "pazar": 6, "paz": 6,
}


def _to_min(hhmm: str) -> int:
    try:
        h, m = hhmm.strip().split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return -1


def get_periods(db) -> list[dict]:
    return db.q("SELECT period, start_time, end_time FROM periods ORDER BY period")


def save_periods(db, items: list[dict]):
    with db.lock:
        db.conn.execute("DELETE FROM periods")
        for it in items:
            p = int(it["period"])
            s = str(it["start_time"]).strip()
            e = str(it["end_time"]).strip()
            if _to_min(s) >= 0 and _to_min(e) > _to_min(s):
                db.conn.execute("INSERT INTO periods(period, start_time, end_time) VALUES(?,?,?)", (p, s, e))
    return get_periods(db)


def get_timetable(db) -> list[dict]:
    return db.q("SELECT day_of_week, period, class_name, subject FROM timetable ORDER BY day_of_week, period")


def save_timetable(db, items: list[dict]):
    with db.lock:
        db.conn.execute("DELETE FROM timetable")
        for it in items:
            cls = str(it.get("class_name") or "").strip().upper()
            if not cls:
                continue
            d = int(it["day_of_week"])
            p = int(it["period"])
            subj = str(it.get("subject") or "Bilişim Teknolojileri").strip()
            db.conn.execute(
                "INSERT OR REPLACE INTO timetable(day_of_week, period, class_name, subject) VALUES(?,?,?,?)",
                (d, p, cls, subj),
            )
    return get_timetable(db)


def current_lesson(db, now: dt.datetime | None = None) -> dict:
    """Şu anki ders saatini, aktif sınıfı, teneffüs durumunu ve sıradaki dersi döner."""
    now = now or dt.datetime.now()
    dow = now.weekday()  # 0=Pazartesi .. 6=Pazar
    cur_min = now.hour * 60 + now.minute
    periods = get_periods(db)
    tt = {(r["day_of_week"], r["period"]): r for r in get_timetable(db)}

    active_period = None
    next_period = None
    for p in periods:
        s_min = _to_min(p["start_time"])
        e_min = _to_min(p["end_time"])
        # Ders başlamadan 10 dk önceki teneffüsten ders bitimine kadar bu dersi aktif kabul et
        if s_min - 10 <= cur_min <= e_min:
            active_period = {**p, "in_break": cur_min < s_min, "minutes_into": max(0, cur_min - s_min),
                             "minutes_left": max(0, e_min - cur_min)}
            break
        if s_min > cur_min and next_period is None:
            next_period = {**p, "starts_in": s_min - cur_min}

    active_slot = tt.get((dow, active_period["period"])) if active_period else None
    next_slot = None
    if next_period:
        next_slot = tt.get((dow, next_period["period"]))
    else:
        # Bugün kalan derslerde ilk dolu dersi bul
        for p in periods:
            if _to_min(p["start_time"]) > cur_min and (dow, p["period"]) in tt:
                next_period = {**p, "starts_in": _to_min(p["start_time"]) - cur_min}
                next_slot = tt[(dow, p["period"])]
                break

    today_schedule = []
    for p in periods:
        slot = tt.get((dow, p["period"]))
        today_schedule.append({
            "period": p["period"],
            "start_time": p["start_time"],
            "end_time": p["end_time"],
            "class_name": slot["class_name"] if slot else None,
            "subject": slot["subject"] if slot else None,
        })

    return {
        "day_of_week": dow,
        "day_name": DAYS_TR[dow],
        "time": now.strftime("%H:%M"),
        "active_period": active_period,
        "active_class": active_slot["class_name"] if active_slot else None,
        "active_subject": active_slot["subject"] if active_slot else None,
        "next_period": next_period,
        "next_class": next_slot["class_name"] if next_slot else None,
        "today_schedule": today_schedule,
    }


def import_schedule_xlsx(db, data: bytes) -> dict:
    """Excel'den haftalık ders programı içe aktarır.
    İki formatı da destekler:
      Format A (Matris): Satırlar Gün (Pazartesi..Cuma), Sütunlar 1. Ders, 2. Ders... (veya tam tersi)
      Format B (Liste): Gün | Ders Saati (1, 2..) | Sınıf (6/A) | Ders Adı
    """
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    ws = wb.active
    rows = [[str(c).strip() if c is not None else "" for c in r] for r in ws.iter_rows(values_only=True)]
    if not rows:
        raise ValueError("Excel dosyası boş")

    entries = []
    class_re = re.compile(r"\b(\d{1,2}\s*[/\-]\s*[A-ZÇĞİÖŞÜa-zçğıöşü])\b")

    # Önce satırlarda gün adı olan matris mi kontrol et
    for r in rows:
        if not r or not any(r):
            continue
        first_key = re.sub(r"[^a-zçğıöşü]", "", tr_lower(r[0]))
        if first_key in DAY_MAP:
            dow = DAY_MAP[first_key]
            # Sütunlar ya doğrudan 1..N ders ya da Liste formatında (Gün, Saat, Sınıf)
            if len(r) >= 3 and r[1].isdigit() and class_re.search(r[2]):
                m = class_re.search(r[2])
                cls = re.sub(r"\s+", "", m.group(1)).replace("-", "/").upper()
                subj = r[3] if len(r) > 3 and r[3] else "Bilişim Teknolojileri"
                entries.append({"day_of_week": dow, "period": int(r[1]), "class_name": cls, "subject": subj})
            else:
                for idx, cell in enumerate(r[1:], start=1):
                    m = class_re.search(cell)
                    if m:
                        cls = re.sub(r"\s+", "", m.group(1)).replace("-", "/").upper()
                        entries.append({"day_of_week": dow, "period": idx, "class_name": cls, "subject": "Bilişim Teknolojileri"})

    if not entries:
        raise ValueError("Excel içinde gün (Pazartesi..Cuma) ve sınıf (örn. 6/A) eşleşmesi bulunamadı.")

    with db.lock:
        for it in entries:
            db.conn.execute(
                "INSERT OR REPLACE INTO timetable(day_of_week, period, class_name, subject) VALUES(?,?,?,?)",
                (it["day_of_week"], it["period"], it["class_name"], it["subject"]),
            )
    return {"imported": len(entries)}
