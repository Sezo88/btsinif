"""SCRFD yüz algılayıcı (InsightFace) - saf ONNX uygulaması."""
from dataclasses import dataclass, field
import threading

import cv2
import numpy as np

from .ort_utils import make_session


@dataclass
class Face:
    bbox: np.ndarray            # x1, y1, x2, y2
    score: float
    kps: np.ndarray             # 5x2 (sol göz, sağ göz, burun, ağız sol, ağız sağ)
    aligned: np.ndarray = None  # 112x112 hizalanmış yüz
    quality: dict = field(default_factory=dict)
    ok: bool = False
    emb: np.ndarray = None

    @property
    def area(self):
        return float(max(0, self.bbox[2] - self.bbox[0]) * max(0, self.bbox[3] - self.bbox[1]))


def _nms(dets, thresh=0.4):
    x1, y1, x2, y2, scores = dets[:, 0], dets[:, 1], dets[:, 2], dets[:, 3], dets[:, 4]
    areas = (x2 - x1 + 1) * (y2 - y1 + 1)
    order = scores.argsort()[::-1]
    keep = []
    while order.size > 0:
        i = order[0]
        keep.append(i)
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1 + 1)
        h = np.maximum(0.0, yy2 - yy1 + 1)
        inter = w * h
        ovr = inter / (areas[i] + areas[order[1:]] - inter)
        order = order[np.where(ovr <= thresh)[0] + 1]
    return keep


class SCRFD:
    def __init__(self, path):
        self.sess = make_session(path)
        self.provider = self.sess.get_providers()[0]
        self.input_name = self.sess.get_inputs()[0].name
        outs = self.sess.get_outputs()
        self.output_names = [o.name for o in outs]
        self.batched = len(outs[0].shape) == 3
        n = len(outs)
        self.use_kps = n in (9, 15)
        self.fmc, self.strides, self.num_anchors = (3, [8, 16, 32], 2) if n in (6, 9) else (5, [8, 16, 32, 64, 128], 1)
        self._centers = {}
        self.lock = threading.Lock()

    def _anchor_centers(self, fh, fw, stride):
        key = (fh, fw, stride)
        if key not in self._centers:
            ac = np.stack(np.mgrid[:fh, :fw][::-1], axis=-1).astype(np.float32)
            ac = (ac * stride).reshape((-1, 2))
            if self.num_anchors > 1:
                ac = np.stack([ac] * self.num_anchors, axis=1).reshape((-1, 2))
            self._centers[key] = ac
        return self._centers[key]

    def detect(self, img, thresh=0.5, size=640):
        h, w = img.shape[:2]
        scale = size / max(h, w)
        nw, nh = int(round(w * scale)), int(round(h * scale))
        canvas = np.zeros((size, size, 3), np.uint8)
        canvas[:nh, :nw] = cv2.resize(img, (nw, nh))
        blob = cv2.dnn.blobFromImage(canvas, 1.0 / 128, (size, size), (127.5, 127.5, 127.5), swapRB=True)
        with self.lock:
            outs = self.sess.run(self.output_names, {self.input_name: blob})

        all_scores, all_boxes, all_kps = [], [], []
        for idx, stride in enumerate(self.strides):
            scores = outs[idx]
            boxes = outs[idx + self.fmc]
            kps = outs[idx + self.fmc * 2] if self.use_kps else None
            if self.batched:
                scores, boxes = scores[0], boxes[0]
                kps = kps[0] if kps is not None else None
            scores = scores.reshape(-1)
            boxes = boxes * stride
            centers = self._anchor_centers(size // stride, size // stride, stride)
            pos = np.where(scores >= thresh)[0]
            if pos.size == 0:
                continue
            c = centers[pos]
            b = boxes[pos]
            all_boxes.append(np.stack([c[:, 0] - b[:, 0], c[:, 1] - b[:, 1], c[:, 0] + b[:, 2], c[:, 1] + b[:, 3]], axis=-1))
            all_scores.append(scores[pos])
            if kps is not None:
                k = (kps * stride)[pos].reshape(-1, 5, 2)
                all_kps.append(k + c[:, None, :])

        if not all_scores:
            return []
        scores = np.concatenate(all_scores)
        boxes = np.concatenate(all_boxes) / scale
        kpss = np.concatenate(all_kps) / scale if all_kps else None
        dets = np.hstack([boxes, scores[:, None]]).astype(np.float32)
        keep = _nms(dets)
        faces = []
        for i in keep:
            bb = dets[i, :4].copy()
            bb[[0, 2]] = np.clip(bb[[0, 2]], 0, w - 1)
            bb[[1, 3]] = np.clip(bb[[1, 3]], 0, h - 1)
            faces.append(Face(bbox=bb, score=float(dets[i, 4]), kps=kpss[i] if kpss is not None else None))
        return faces
