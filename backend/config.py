"""Uygulama genel ayarları ve yolları."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PHOTOS = DATA / "photos"
SNAPSHOTS = DATA / "snapshots"
UNKNOWN = DATA / "unknown"
TTS_CACHE = DATA / "tts_cache"
MODELS = ROOT / "models"
FRONTEND_DIST = ROOT / "frontend" / "dist"
DB_PATH = DATA / "btsinif.db"

# Sadece yerel makine - ağa ve internete kapalı
HOST = "127.0.0.1"
PORT = 8765

DET_MODEL = MODELS / "scrfd_10g_bnkps.onnx"
REC_MODEL = MODELS / "glintr100.onnx"
TTS_VOICE = MODELS / "tr_TR-dfki-medium.onnx"
VOSK_MODEL = MODELS / "vosk-model-small-tr-0.3"

TTS_VOICES = {
    "antalia": MODELS / "tr_TR-antalia-medium.onnx",
    "fahrettin": MODELS / "tr_TR-fahrettin-medium.onnx",
    "ilkiz": MODELS / "tr_TR-ilkiz-medium.onnx",
    "dfki": MODELS / "tr_TR-dfki-medium.onnx",
    "fettah": MODELS / "tr_TR-fettah-medium.onnx",
}

DEFAULT_PREIODS = [
    {"period": 1, "start": "08:30", "end": "09:10"},
    {"period": 2, "start": "09:20", "end": "10:00"},
    {"period": 3, "start": "10:10", "end": "10:50"},
    {"period": 4, "start": "11:00", "end": "11:40"},
    {"period": 5, "start": "11:50", "end": "12:30"},
    {"period": 6, "start": "13:20", "end": "14:00"},
    {"period": 7, "start": "14:10", "end": "14:50"},
]

DEFAULT_LLM_PROMPT = (
    "Sen {okul} Bilişim Teknolojileri sınıfının çok esprili, hazırcevap, zeki ve sevimli yapay zeka robot asistanı {asistan}'sın. "
    "Sana sorulan her soruyu gerçekten anlayıp doğrudan o konuya çok eğlenceli, komik ve doğal bir Türkçe ile cevap verirsin. "
    "Eğer karşındaki kişi öğretmense ({ogretmen}) ona 'Kralım, Sultanım, Kodların Efendisi, Efsane Hocam' diyerek bol bol komik yağ çek ve öv. "
    "Eğer karşındaki kişi bir öğrenciyse ona ismiyle hitap et, çocukların seveceği esprili, komik ve motive edici bir dille cevap ver. "
    "Yoklama, ders programı veya kimlik sorulursa sana verilen GÜNCEL SINIF VERİLERİNİ kullan, asla uydurma. "
    "Cevabın doğrudan seslendirileceği için EN FAZLA 2 KISA CÜMLE yaz; emoji, yıldız işareti veya madde işareti kullanma."
)

DEFAULT_SETTINGS = {
    "school_name": "İhsan Çelikten Ortaokulu",
    "assistant_name": "Bilge",
    # Kamera
    "camera_index": 0,
    "camera_width": 1280,
    "camera_height": 720,
    "autostart": True,
    # Algılama / tanıma
    "det_size": 640,
    "det_thresh": 0.5,
    "rec_threshold": 0.45,   # kosinüs benzerliği eşiği
    "rec_margin": 0.06,      # 1. ve 2. aday arasındaki minimum fark
    "min_votes": 3,          # kesinleşmek için gereken kare sayısı
    "min_face": 50,          # piksel
    "min_blur": 25.0,
    "max_yaw": 0.65,
    "unknown_enabled": True,
    # Yoklama / karşılama
    "cooldown_min": 40,      # aynı öğrenci için tekrar kayıt/karşılama süresi
    "late_grace_min": 10,    # ders başlangıcından kaç dk sonrası "Geç Kaldı" sayılsın
    "tts_enabled": True,
    "tts_voice": "ilkiz",    # ilkiz (kadın/genç), antalia, fahrettin, dfki, fettah
    "tts_style": "robot_mini",  # robot_mini | cheerful | natural | wall_e
    "tts_speed": 1.12,       # canlı, enerjik ve neşeli tempo
    "birthday_enabled": True,
    "voice_listen": False,   # mikrofonla sesli komut dinleme (varsayılan kapalı)
    "mic_device": -1,        # -1 = otomatik canlı mikrofon seç (sessiz USB alıcıyı atlar)
    "ollama_enabled": True,  # yerel Ollama yapay zeka ile gerçek sohbet
    "ollama_model": "gemma3:4b",
    "llm_prompt": DEFAULT_LLM_PROMPT,
    # KVKK
    "save_snapshots": True,
    "retention_days": 30,
    # Akıllı tahta
    "kiosk_screen": 1,
}

for p in (DATA, PHOTOS, SNAPSHOTS, UNKNOWN, TTS_CACHE, MODELS):
    p.mkdir(parents=True, exist_ok=True)
