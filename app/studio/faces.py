"""Who is on screen (owner 2026-12-04): a beat about a person shows a real clip of THAT person - not the host, not an ad for
another episode inside the source. Faces are found with YuNet and compared with SFace (OpenCV zoo, Apache-2.0, local, free;
models/face_recognition_sface_2021dec.onnx next to the YuNet model).

people(job)       the source's recurring faces: ~48 frames across the source video, every whole face embedded, grouped into
                  people by SFace similarity -> [{"n": frames, "feat": mean feature, "frame": a still of them}] (cached).
who(job, picture) which of those people a reference picture (the Asset Bible portrait) looks most like - a RELATIVE choice
                  among the source's own people, so an AI-made portrait that is only roughly like him still picks him.
share(clip, feat) the share of a clip's sampled frames whose largest face is that person.
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "models"
SAME = 0.363   # SFace cosine threshold for "same person" (OpenCV zoo's published value)
_m = {}


def available():
    return (MODELS / "face_recognition_sface_2021dec.onnx").is_file() and (MODELS / "face_detection_yunet_2023mar.onnx").is_file()


def _models():
    import cv2
    if "rec" not in _m:
        _m["det"] = cv2.FaceDetectorYN.create(str(MODELS / "face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.8, 0.3, 50)
        _m["rec"] = cv2.FaceRecognizerSF.create(str(MODELS / "face_recognition_sface_2021dec.onnx"), "")
    return _m["det"], _m["rec"]


def has_face(image, min_frac=0.04):
    """True when a picture (path) shows a person's face (YuNet only, no recognition). False if the models are missing."""
    try:
        import cv2
        if not (MODELS / "face_detection_yunet_2023mar.onnx").is_file(): return False
        img = cv2.imread(str(image))
        if img is None: return False
        h, w = img.shape[:2]
        if w > 1600: img = cv2.resize(img, (1600, round(h * 1600 / w))); h, w = img.shape[:2]
        det = cv2.FaceDetectorYN.create(str(MODELS / "face_detection_yunet_2023mar.onnx"), "", (w, h), 0.8, 0.3, 50)
        _, found = det.detect(img)
        return any(f[3] / h >= min_frac for f in (found if found is not None else []))
    except Exception:
        return False


def faces(img, min_frac=0.06):
    """[(feature, face height / frame height)] of the whole faces in a BGR image, largest first."""
    det, rec = _models()
    h, w = img.shape[:2]
    det.setInputSize((w, h))
    _, found = det.detect(img)
    out = []
    for f in (found if found is not None else []):
        if f[3] / h < min_frac: continue
        crop = rec.alignCrop(img, f)
        feat = rec.feature(crop).flatten()
        out.append((feat / (np.linalg.norm(feat) + 1e-9), float(f[3] / h)))
    return sorted(out, key=lambda x: -x[1])


def _frames(video, n, start=0.0, end=None):
    import cv2
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = (cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) / fps
    end = min(end or total, total) if total else (end or 0)
    for k in range(n):
        t = start + (end - start) * (k + 0.5) / n
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, img = cap.read()
        if ok: yield t, img
    cap.release()


def people(job, n=48, log=print):
    """The source video's recurring people (cached in build/faces.json; the features in build/faces.npy)."""
    job = Path(job)
    cj, cn = job / "build" / "faces.json", job / "build" / "faces.npy"
    if cj.is_file() and cn.is_file():
        meta = json.loads(cj.read_text(encoding="utf-8")); feats = np.load(cn)
        return [dict(m, feat=feats[i]) for i, m in enumerate(meta)]
    from . import render
    src = render._source_video(job)
    if not src or not available(): return []
    groups = []   # [[sum feature, count, (t, img) example]]
    import cv2
    for t, img in _frames(src, n, start=15.0):
        for feat, size in faces(img)[:2]:
            best = max(groups, key=lambda g: float(np.dot(g[0] / g[1], feat)), default=None)
            if best is not None and float(np.dot(best[0] / np.linalg.norm(best[0]), feat)) >= SAME:
                best[0] = best[0] + feat; best[1] += 1
            else:
                groups.append([feat.copy(), 1, (t, img)])
    groups = [g for g in groups if g[1] >= 2]   # a face seen once is an ad, a photo on the wall, a passer-by
    groups.sort(key=lambda g: -g[1])
    cj.parent.mkdir(parents=True, exist_ok=True)
    meta = []
    for i, g in enumerate(groups):
        still = job / "build" / f"face_{i}.jpg"; cv2.imwrite(str(still), g[2][1])
        meta.append({"n": g[1], "t": round(g[2][0], 1), "frame": str(still.relative_to(job)).replace("\\", "/")})
    feats = np.stack([g[0] / np.linalg.norm(g[0]) for g in groups]) if groups else np.zeros((0, 128), dtype=np.float32)
    np.save(cn, feats); cj.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    log(f"  faces: {len(groups)} recurring people in the source ({', '.join(str(g[1]) for g in groups)} frames)")
    return [dict(m, feat=feats[i]) for i, m in enumerate(meta)]


def who(job, picture, log=print):
    """-> the source person a reference picture shows (their entry from people()), or None when the source has no one."""
    import cv2
    ps = people(job, log=log)
    if not ps: return None
    img = cv2.imread(str(picture))
    got = faces(img, min_frac=0.04) if img is not None else []
    if not got:
        return ps[0] if len(ps) == 1 else None
    ref = got[0][0]
    sims = [float(np.dot(p["feat"], ref)) for p in ps]
    k = int(np.argmax(sims))
    log(f"  faces: the reference picture looks most like source person {k} (similarity {sims[k]:.2f}; others "
        + ", ".join(f"{s:.2f}" for i, s in enumerate(sims) if i != k) + ")")
    second = max((x for i, x in enumerate(sims) if i != k), default=-1.0)
    return dict(ps[k], index=k, sim=sims[k], margin=sims[k] - second)


def share(clip, feat, n=8):
    """Share (0-1) of a clip's sampled frames whose largest whole face is the person with this feature."""
    hits = tot = 0
    for _, img in _frames(clip, n):
        tot += 1
        fs = faces(img)
        if fs and float(np.dot(fs[0][0], feat)) >= SAME: hits += 1
    return hits / tot if tot else 0.0


def snapshots(job, feat, out_dir, base, n=3, scan=40, log=print):
    """owner 2026-12-04: "since you cannot draw real people it would be better to take a snapshot of him from the clip
    itself". -> up to n stills (paths) of this person from the source video: frames where they are the largest face, as large
    and sharp as possible, at least a minute apart (different moments = different angles)."""
    import cv2
    from . import render
    src = render._source_video(job)
    if not src or not available(): return []
    hits = []
    for t, img in _frames(src, scan, start=15.0):
        fs = faces(img, min_frac=0.12)
        if fs and float(np.dot(fs[0][0], feat)) >= SAME:
            sharp = float(cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
            hits.append((fs[0][1] * min(1.0, sharp / 120.0), t, img))
    hits.sort(key=lambda h: -h[0])
    out, used = [], []
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for score, t, img in hits:
        if len(out) >= n: break
        if any(abs(t - u) < 60 for u in used): continue
        p = Path(out_dir) / f"{base}{'' if not out else '__src' + str(len(out))}.jpg"
        cv2.imwrite(str(p), img); out.append(p); used.append(t)
    log(f"  faces: {len(out)} still(s) of this person taken from the source")
    return out

