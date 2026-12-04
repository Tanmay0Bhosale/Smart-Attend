import cv2, numpy as np
from functools import lru_cache
from .config import settings

@lru_cache
def get_app():
    try:
        from insightface.app import FaceAnalysis
        app = FaceAnalysis(name=settings.face_model_name, providers=["CPUExecutionProvider"])
        app.prepare(ctx_id=-1, det_size=(640, 640))
        return app
    except Exception as exc:
        raise RuntimeError(f"Face model initialization failed: {exc}") from exc

def embedding_from_bytes(raw: bytes):
    arr = np.frombuffer(raw, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None: raise ValueError("Invalid image file")
    faces = get_app().get(img)
    if len(faces) != 1: raise ValueError(f"Expected exactly one face; detected {len(faces)}")
    face = faces[0]
    if float(face.det_score) < 0.65: raise ValueError("Image quality/face detection confidence too low")
    vec = np.asarray(face.normed_embedding, dtype=np.float32)
    return vec

def compare(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom else 0.0
