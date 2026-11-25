"""ArcFace yüz imzası çıkarıcı + hizalama + kalite ölçümü."""
import threading

import cv2
import numpy as np

from .ort_utils import make_session

ARC_DST = np.array(
    [[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]],
    dtype=np.float32,
)


def align(img, kps, size=112):
    M, _ = cv2.estimateAffinePartial2D(kps.astype(np.float32), ARC_DST, method=cv2.LMEDS)
    if M is None:
        return None
    return cv2.warpAffine(img, M, (size, size), borderValue=0)


def quality(face):
    """Yüz boyutu, netlik ve yan dönüklük (yaw) ölçümü."""
    x1, y1, x2, y2 = face.bbox
    size = float(min(x2 - x1, y2 - y1))
    blur = 0.0
    if face.aligned is not None:
        g = cv2.cvtColor(face.aligned, cv2.COLOR_BGR2GRAY)
        blur = float(cv2.Laplacian(g, cv2.CV_64F).var())
    yaw = 0.0
    if face.kps is not None:
        le, re, nose = face.kps[0], face.kps[1], face.kps[2]
        eye_d = float(np.linalg.norm(re - le)) + 1e-6
        yaw = float((nose[0] - (le[0] + re[0]) / 2) / eye_d)
    return {"size": size, "blur": blur, "yaw": yaw, "det": face.score}


class ArcFace:
    def __init__(self, path):
        self.sess = make_session(path)
        self.provider = self.sess.get_providers()[0]
        inp = self.sess.get_inputs()[0]
        self.input_name = inp.name
        # DirectML BatchNormalization batch>1 ile hata verir; her yüzü tek tek çalıştır
        self.single_batch = self.provider == "DmlExecutionProvider" or (isinstance(inp.shape[0], int) and inp.shape[0] == 1)
        self.lock = threading.Lock()

    def _run(self, crops):
        blob = cv2.dnn.blobFromImages(crops, 1.0 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True)
        with self.lock:
            if self.single_batch:
                out = np.concatenate([self.sess.run(None, {self.input_name: blob[i:i + 1]})[0] for i in range(len(crops))])
            else:
                out = self.sess.run(None, {self.input_name: blob})[0]
        out = out.astype(np.float32)
        out /= np.linalg.norm(out, axis=1, keepdims=True) + 1e-9
        return out

    def embed(self, crops):
        if not crops:
            return np.zeros((0, 512), np.float32)
        return self._run(crops)

    def embed_robust(self, crop):
        """Kayıt için: orijinal + ayna görüntü ortalaması (daha kararlı imza)."""
        e = self._run([crop, cv2.flip(crop, 1)]).mean(axis=0)
        return (e / (np.linalg.norm(e) + 1e-9)).astype(np.float32)
