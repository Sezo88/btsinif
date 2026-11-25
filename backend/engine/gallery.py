"""Öğrenci yüz galerisi - RAM'de vektör eşleştirme."""
import threading

import numpy as np


class Gallery:
    def __init__(self, db):
        self.db = db
        self.lock = threading.Lock()
        self.M = np.zeros((0, 512), np.float32)
        self.uniq = np.zeros(0, np.int64)
        self.starts = np.zeros(0, np.int64)
        self.students = {}
        self.reload()

    def reload(self):
        rows = self.db.q(
            "SELECT e.student_id, e.vector FROM embeddings e "
            "JOIN students s ON s.id = e.student_id WHERE s.active = 1 ORDER BY e.student_id"
        )
        students = {
            s["id"]: s for s in self.db.q(
                "SELECT id, school_no, full_name, class_name, birth_date, role, title, consent FROM students WHERE active = 1"
            )
        }
        if rows:
            M = np.stack([np.frombuffer(r["vector"], np.float32) for r in rows])
            labels = np.array([r["student_id"] for r in rows], np.int64)
            uniq, starts = np.unique(labels, return_index=True)
        else:
            M = np.zeros((0, 512), np.float32)
            uniq = starts = np.zeros(0, np.int64)
        with self.lock:
            self.M, self.uniq, self.starts, self.students = M, uniq, starts, students

    @property
    def size(self):
        return int(len(self.uniq))

    def match(self, embs):
        """Her yüz için (sid1, sim1, sid2, sim2) döner. Öğrenci başına en yüksek benzerlik kullanılır."""
        with self.lock:
            M, uniq, starts = self.M, self.uniq, self.starts
        k = len(embs)
        if k == 0 or len(uniq) == 0:
            return [(None, 0.0, None, 0.0)] * k
        sims = embs @ M.T
        per_student = np.maximum.reduceat(sims, starts, axis=1)
        res = []
        for row in per_student:
            if len(row) == 1:
                res.append((int(uniq[0]), float(row[0]), None, 0.0))
                continue
            top = np.argpartition(-row, 1)[:2]
            top = top[np.argsort(-row[top])]
            res.append((int(uniq[top[0]]), float(row[top[0]]), int(uniq[top[1]]), float(row[top[1]])))
        return res
