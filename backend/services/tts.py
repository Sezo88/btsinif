"""Çevrimdışı Türkçe konuşma (Piper TTS) + enerjik/neşeli minik robot DSP + konuşma zarfı."""
import hashlib
import logging
import queue
import re
import threading
import time
import wave

import numpy as np

from ..config import TTS_CACHE, TTS_VOICE, TTS_VOICES
from .tr_norm import normalize_tr_speech

log = logging.getLogger("btsinif.tts")


def _chirp(sr: int, kind="start") -> np.ndarray:
    """Neşeli, hızlı, yükselen minik robot melodisi."""
    notes = [987, 1318, 1568, 1975] if kind == "start" else [1568, 1975]
    parts = []
    for f in notes:
        dur = 0.034
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        env = np.sin(np.pi * t / dur) ** 0.65
        tone = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 2 * t)) * env * 0.22
        parts.append(tone)
        parts.append(np.zeros(int(sr * 0.008)))
    parts.append(np.zeros(int(sr * 0.025)))
    return (np.concatenate(parts) * 32767).astype(np.int16)


def _trim_silence(arr: np.ndarray, sr: int, thresh: int = 380) -> np.ndarray:
    """Piper'ın cümle başı/sonuna koyduğu ölü sessizliği kırpar (kelimeyi kesmeden 25ms pay bırakır)."""
    if len(arr) == 0:
        return arr
    idx = np.where(np.abs(arr) > thresh)[0]
    if len(idx) == 0:
        return np.zeros(0, dtype=np.int16)
    pad = int(sr * 0.025)
    start = max(0, int(idx[0]) - pad)
    end = min(len(arr), int(idx[-1]) + pad)
    return arr[start:end]


def _apply_style(samples: np.ndarray, sr: int, style: str, add_chirp: bool = False):
    """Ham int16 ses verisine enerjik, kıpır kıpır, neşeli minik robot DSP efektleri uygular."""
    if style == "natural" or len(samples) == 0:
        return samples, sr

    x = samples.astype(np.float32) / 32768.0

    # 1) Canlı Pitch + Heyecan/Melodi Modülasyonu (monoton/yorgun tonu kırar, sesin içini kıpır kıpır yapar)
    base_pitch = {"robot_mini": 1.26, "cheerful": 1.18, "wall_e": 1.34}.get(style, 1.0)
    if base_pitch != 1.0:
        # 5.5 Hz'lik hafif neşeli perde dalgalanması + cümle başında canlı yükseliş
        n = len(x)
        t_orig = np.arange(n, dtype=np.float32) / sr
        vibrato = 0.032 * np.sin(2 * np.pi * 5.2 * t_orig) + 0.018 * np.sin(2 * np.pi * 2.3 * t_orig)
        inst_step = base_pitch * (1.0 + vibrato)
        idx = np.cumsum(inst_step, dtype=np.float64)
        idx = idx[idx < n - 1]
        x = np.interp(idx, np.arange(n), x).astype(np.float32)

    # 2) Parlaklık (Tiz/Heyecan Vurgusu) + Robotik Harmoni
    t = np.arange(len(x), dtype=np.float32) / sr
    if style in ("robot_mini", "wall_e"):
        delay = int(sr * (0.0075 if style == "robot_mini" else 0.010))
        delayed = np.pad(x, (delay, 0))[: len(x)]
        mod = 1.0 + 0.12 * np.sin(2 * np.pi * (50.0 if style == "robot_mini" else 65.0) * t)
        x = (0.75 * x + 0.30 * delayed) * mod
        # Parlak, enerjik tiz vurgu
        diff = np.diff(x, prepend=x[0])
        x = x + 0.42 * diff
    elif style == "cheerful":
        diff = np.diff(x, prepend=x[0])
        x = x + 0.32 * diff

    # 3) Dinamik Enerji Parlatıcı (soft-knee punch: kısık/yorgun heceleri canlandırır)
    peak = float(np.max(np.abs(x))) or 1.0
    x = x / peak
    x = np.tanh(x * 1.45) / np.tanh(1.45)
    out = (np.clip(x * 0.94, -1.0, 1.0) * 32767).astype(np.int16)

    if add_chirp and style in ("robot_mini", "wall_e"):
        out = np.concatenate([_chirp(sr, "start"), out])
    return out, sr


def _envelope(path, fps=30):
    with wave.open(str(path), "rb") as w:
        sr, n, ch, sw = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(n)
    data = np.frombuffer(raw, dtype=np.int16 if sw == 2 else np.uint8).astype(np.float32)
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    hop = max(1, int(sr / fps))
    frames = len(data) // hop
    if frames == 0:
        return [], 0.0
    rms = np.sqrt((data[: frames * hop].reshape(frames, hop) ** 2).mean(axis=1))
    peak = float(np.percentile(rms, 95)) or 1.0
    env = np.clip(rms / peak, 0, 1)
    return [round(float(v), 3) for v in env], len(data) / sr


class TTS:
    def __init__(self, db, bus):
        self.db = db
        self.bus = bus
        self.q = queue.Queue(maxsize=20)
        self.voices = {}
        self.available = any(p.exists() for p in TTS_VOICES.values()) or TTS_VOICE.exists()
        self.error = None
        self.speaking = False
        threading.Thread(target=self._loop, daemon=True).start()

    def say(self, text, meta=None):
        try:
            self.q.put_nowait((text, meta or {}))
        except queue.Full:
            log.warning("TTS kuyruğu dolu, atlanıyor: %s", text)

    def _load(self, voice_key: str):
        path = TTS_VOICES.get(voice_key)
        if not path or not path.exists():
            for fallback in ("ilkiz", "antalia", "fahrettin", "dfki"):
                p = TTS_VOICES.get(fallback)
                if p and p.exists():
                    path = p
                    break
            else:
                path = TTS_VOICE
        if str(path) not in self.voices:
            from piper import PiperVoice
            self.voices[str(path)] = PiperVoice.load(str(path))
        return self.voices[str(path)], path.name

    def _synth(self, text, speed, voice_key="ilkiz", style="robot_mini"):
        voice, vname = self._load(voice_key)
        spoken_text = normalize_tr_speech(text)

        # Yorgunluğu tamamen ortadan kaldıran canlı tempo:
        # Piper length_scale <= 0.92 olduğunda model çok daha enerjik ve vurgulu okur
        user_speed = max(0.75, min(1.5, float(speed)))
        length_scale = 0.96 / user_speed

        key = hashlib.md5(f"v5|{vname}|{style}|{user_speed}|{spoken_text}".encode()).hexdigest()
        path = TTS_CACHE / f"{key}.wav"
        if path.exists():
            return path

        sr = voice.config.sample_rate
        from piper import SynthesisConfig
        # Yüksek noise_scale (0.78) + noise_w_scale (0.88) -> VITS'in melodik/duygusal tonlamasını açar
        syn_cfg = SynthesisConfig(length_scale=length_scale, noise_scale=0.78, noise_w_scale=0.88)

        # Sadece tam cümlelerden (.!?) böl; cümle içini bölme ki akıcılık bozulmasın
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", spoken_text) if s.strip()]
        if not sentences:
            sentences = [spoken_text]

        raw_chunks = []
        for i, sent in enumerate(sentences):
            for chunk in voice.synthesize(sent, syn_config=syn_cfg):
                arr = np.frombuffer(chunk.audio_int16_bytes, dtype=np.int16)
                arr = _trim_silence(arr, sr)
                if len(arr) > 0:
                    raw_chunks.append(arr)
            # Cümleler arası çok kısa, canlı nefes (70 ms)
            if i < len(sentences) - 1:
                raw_chunks.append(np.zeros(int(sr * 0.07), dtype=np.int16))

        samples = np.concatenate(raw_chunks) if raw_chunks else np.zeros(0, dtype=np.int16)
        styled, out_sr = _apply_style(samples, sr, style, add_chirp=True)

        tmp = path.with_suffix(".tmp")
        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(out_sr)
            wf.writeframes(styled.tobytes())
        tmp.replace(path)
        return path

    def _loop(self):
        import winsound
        while True:
            text, meta = self.q.get()
            s = self.db.get_settings()
            env, dur = [], max(1.2, len(text) * 0.055)
            path = None
            if self.available:
                try:
                    path = self._synth(
                        text,
                        s.get("tts_speed", 1.12),
                        s.get("tts_voice", "ilkiz"),
                        s.get("tts_style", "robot_mini"),
                    )
                    env, dur = _envelope(path)
                except Exception as e:
                    self.error = str(e)
                    log.exception("TTS hatası")
                    path = None
            self.speaking = True
            self.bus.publish({"type": "speak", "data": {"text": text, "envelope": env, "fps": 30,
                                                        "duration": dur, **meta}})
            try:
                if path is not None and s.get("tts_enabled", True):
                    try:
                        winsound.PlaySound(str(path), winsound.SND_FILENAME)
                    except Exception:
                        log.exception("Ses çalınamadı")
                        time.sleep(dur)
                else:
                    time.sleep(dur)
            finally:
                self.speaking = False
                self.bus.publish({"type": "speak_end", "data": {}})
                time.sleep(0.15)
