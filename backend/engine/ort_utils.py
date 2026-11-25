"""ONNX Runtime oturum oluşturma (GPU öncelikli, CPU yedekli)."""
import logging

import onnxruntime as ort

log = logging.getLogger("btsinif.ort")
_preloaded = False


def make_session(path):
    global _preloaded
    if not _preloaded:
        _preloaded = True
        try:
            ort.preload_dlls()  # pip ile kurulan CUDA/cuDNN DLL'lerini yükler
        except Exception as e:  # pragma: no cover
            log.warning("CUDA DLL ön yükleme başarısız: %s", e)
    avail = ort.get_available_providers()
    providers = []
    if "CUDAExecutionProvider" in avail:
        providers.append(("CUDAExecutionProvider", {"cudnn_conv_algo_search": "HEURISTIC"}))
    if "DmlExecutionProvider" in avail:
        providers.append("DmlExecutionProvider")
    providers.append("CPUExecutionProvider")
    so = ort.SessionOptions()
    so.log_severity_level = 3
    if "DmlExecutionProvider" in avail and "CUDAExecutionProvider" not in avail:
        # DirectML eşzamanlı çağrı ve dinamik batch ile çakışmasın
        so.enable_mem_pattern = False
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    sess = ort.InferenceSession(str(path), so, providers=providers)
    log.info("%s -> %s", path.name, sess.get_providers()[0])
    return sess
