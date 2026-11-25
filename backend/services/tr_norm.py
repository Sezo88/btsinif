"""Türkçe TTS (Piper) için gelişmiş konuşma metni normalleştirici.

Amaç: Sayıları, saatleri, sınıf adlarını (6/A), kısaltmaları (BT, AI, GB)
ve noktalama işaretlerini Türkçe seslendirme modellerinin en doğal, akıcı ve
hatasız okuyacağı biçime dönüştürmek.
"""
import re

ONES = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
TENS = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]

LETTER_SPOKEN = {
    "A": "A", "B": "Be", "C": "Ce", "Ç": "Çe", "D": "De", "E": "E",
    "F": "Fe", "G": "Ge", "H": "He", "I": "I", "İ": "İ", "K": "Ke",
    "L": "Le", "M": "Me", "N": "Ne", "O": "O", "Ö": "Ö", "P": "Pe",
    "R": "Re", "S": "Se", "Ş": "Şe", "T": "Te", "U": "U", "Ü": "Ü",
    "V": "Ve", "Y": "Ye", "Z": "Ze",
}

ABBR = {
    r"\bBT\b": "Bilişim Teknolojileri",
    r"\bB\.T\.\b": "Bilişim Teknolojileri",
    r"\bKVKK\b": "Kişisel Verileri Koruma Kanunu",
    r"\bAI\b": "yapay zeka",
    r"\bUSB\b": "yu es bi",
    r"\bGPU\b": "ekran kartı",
    r"\bCPU\b": "işlemci",
    r"\bRAM\b": "rem",
    r"\bGB\b": "gigabayt",
    r"\bMB\b": "megabayt",
    r"\bFPS\b": "kare hızı",
    r"\bNo\b": "numara",
    r"\bdk\.?\b": "dakika",
    r"\bsn\.?\b": "saniye",
}


def int_to_tr(n: int) -> str:
    if n < 0:
        return "eksi " + int_to_tr(-n)
    if n == 0:
        return "sıfır"
    parts = []
    if n >= 1000:
        th = n // 1000
        parts.append("bin" if th == 1 else f"{int_to_tr(th)} bin")
        n %= 1000
    if n >= 100:
        hu = n // 100
        parts.append("yüz" if hu == 1 else f"{ONES[hu]} yüz")
        n %= 100
    if n >= 10:
        parts.append(TENS[n // 10])
        n %= 10
    if n > 0:
        parts.append(ONES[n])
    return " ".join(parts)


def normalize_tr_speech(text: str) -> str:
    if not text:
        return ""
    s = text.strip()

    # 1) Emoji ve özel sembolleri temizle
    s = re.sub(r"[🤖🛸✨🎙️🎂🔥🎉💡★✓✗•·“”\"'()\[\]{}]", " ", s)

    # 2) Sınıf adları: "6/A", "6-A", "10/B" -> "altı A", "on Be"
    def repl_class(m):
        grade = int(m.group(1))
        branch = m.group(2).upper()
        return f"{int_to_tr(grade)} {LETTER_SPOKEN.get(branch, branch)}"

    s = re.sub(r"\b(\d{1,2})\s*[/\-]\s*([A-ZÇĞİÖŞÜa-zçğıöşü])\b", repl_class, s)

    # 3) Saatler: "08:30", "13:00" -> "sekiz otuz", "on üç"
    def repl_time(m):
        h, mn = int(m.group(1)), int(m.group(2))
        if mn == 0:
            return int_to_tr(h)
        return f"{int_to_tr(h)} {int_to_tr(mn)}"

    s = re.sub(r"\b(\d{1,2}):(\d{2})\b", repl_time, s)

    # 4) Yüzde: "%95" -> "yüzde doksan beş"
    s = re.sub(r"%\s*(\d+)", lambda m: f"yüzde {int_to_tr(int(m.group(1)))}", s)

    # 5) Kesir / oran: "12 / 23" veya "12/23" -> "23 öğrenciden 12" yerine "on iki bölü yirmi üç"
    s = re.sub(r"\b(\d+)\s*/\s*(\d+)\b", lambda m: f"{int_to_tr(int(m.group(1)))}, toplam {int_to_tr(int(m.group(2)))}", s)

    # 6) Sıra sayıları: "1.", "2." -> "birinci", "ikinci"
    ORDINAL = {
        1: "birinci", 2: "ikinci", 3: "üçüncü", 4: "dördüncü", 5: "beşinci",
        6: "altıncı", 7: "yedinci", 8: "sekizinci", 9: "dokuzuncu", 10: "onuncu",
    }
    s = re.sub(r"\b(\d{1,2})\.(?=\s|$)", lambda m: ORDINAL.get(int(m.group(1)), int_to_tr(int(m.group(1)))), s)

    # 7) Kısaltmalar
    for pat, rep in ABBR.items():
        s = re.sub(pat, rep, s, flags=re.IGNORECASE)

    # 8) Kalan tam sayılar (1-9999 arası)
    s = re.sub(r"\b(\d{1,4})\b", lambda m: int_to_tr(int(m.group(1))), s)

    # 9) Fazla boşlukları ve ardışık noktalamaları düzelt
    s = re.sub(r"\s*[,;:]\s*", ", ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if s and s[-1] not in ".!?":
        s += "."
    return s
