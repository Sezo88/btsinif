"""BT Sınıf Asistanı - masaüstü başlatıcı.

Kullanım:
    python app.py            -> masaüstü penceresi
    python app.py --server   -> sadece yerel sunucu (tarayıcıdan http://127.0.0.1:8765)
"""
import os
import sys
import threading
import time
import urllib.request

import uvicorn

from backend.config import HOST, PORT

URL = f"http://{HOST}:{PORT}"


def run_server():
    from backend.api import app
    config = uvicorn.Config(app, host=HOST, port=PORT, log_level="warning", ws_ping_interval=20)
    server = uvicorn.Server(config)
    server.run()


def wait_ready(timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            urllib.request.urlopen(URL + "/api/status", timeout=1)
            return True
        except Exception:
            time.sleep(0.3)
    return False


class JsApi:
    """Arayüzden çağrılabilen masaüstü fonksiyonları."""

    def __init__(self):
        self._main = None
        self._kiosk = None
        self._main_full = False
        self._kiosk_full = True

    def attach_main(self, win):
        self._main = win

    def screens(self):
        import webview
        return [{"index": i, "width": s.width, "height": s.height} for i, s in enumerate(webview.screens)]

    def toggle_main_fullscreen(self):
        if self._main is not None:
            self._main.toggle_fullscreen()
            self._main_full = not self._main_full
        return {"fullscreen": self._main_full}

    def open_kiosk(self, screen_index=None, fullscreen=True):
        import webview
        self.close_kiosk()
        screens = webview.screens
        if screen_index is None or not (0 <= int(screen_index) < len(screens)):
            screen_index = 1 if len(screens) > 1 else 0
        self._kiosk_full = bool(fullscreen)
        self._kiosk = webview.create_window(
            "BT Asistan - Akıllı Tahta", URL + "/#/kiosk",
            fullscreen=self._kiosk_full, width=1280, height=760,
            screen=screens[int(screen_index)], js_api=self, background_color="#04050d",
        )
        return {"ok": True, "screen": int(screen_index), "count": len(screens), "fullscreen": self._kiosk_full}

    def toggle_kiosk_fullscreen(self):
        if self._kiosk is not None:
            self._kiosk.toggle_fullscreen()
            self._kiosk_full = not self._kiosk_full
            return {"fullscreen": self._kiosk_full}
        if self._main is not None:
            self._main.toggle_fullscreen()
            self._main_full = not self._main_full
            return {"fullscreen": self._main_full}
        return {"fullscreen": False}

    def close_kiosk(self):
        if self._kiosk is not None:
            try:
                self._kiosk.destroy()
            except Exception:
                pass
            self._kiosk = None
        return True


def stop_ollama():
    """Uygulama kapanırken Ollama'nın GPU belleğinde (VRAM) tuttuğu modeli boşalt."""
    try:
        for m in ("gemma3:4b", "qwen2.5-coder:7b"):
            req = urllib.request.Request(
                "http://127.0.0.1:11434/api/generate",
                data=b'{"model":"' + m.encode() + b'","keep_alive":0}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=1.5).read()
    except Exception:
        pass


def main():
    if "--server" in sys.argv:
        print(f"Sunucu: {URL}")
        run_server()
        return

    threading.Thread(target=run_server, daemon=True).start()
    if not wait_ready():
        print("Sunucu başlatılamadı")
        sys.exit(1)

    import webview
    api = JsApi()
    win = webview.create_window("BT Sınıf Asistanı", URL, js_api=api, width=1440, height=900,
                                min_size=(1100, 700), background_color="#0b0d17")
    api.attach_main(win)
    webview.start(private_mode=False)
    stop_ollama()
    os._exit(0)


if __name__ == "__main__":
    main()
