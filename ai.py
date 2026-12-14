"""Local AI models: MobileCLIP2 (a CLIP model) for search, Whisper for transcripts, Opus-MT for English, YuNet + SFace for faces.

Models load lazily, once per process. Nothing is sent off the machine.
"""
from functools import lru_cache
from pathlib import Path

import numpy as np

MODELS = Path(__file__).parent / "models"
# Apple MobileCLIP2-S2: found the right clip 12/12 vs 11/12 for ViT-B-32 on our test footage, 398 MB
CLIP_ARCH, CLIP_WEIGHTS = "MobileCLIP2-S2", "dfndr2b"
CLIP_ID = f"{CLIP_ARCH}/{CLIP_WEIGHTS}"  # stored with the vectors; a change triggers re-embedding
WHISPER = "deepdml/faster-whisper-large-v3-turbo-ct2"  # already in the Hugging Face cache here
SAME_PERSON = 0.40  # SFace cosine similarity; OpenCV suggests 0.363 for pairs, centroids sit higher
ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models"
FACE_MODELS = {  # OpenCV Zoo face models (37 MB together), fetched once into models/ on first use
    "face_detection_yunet_2023mar.onnx": "face_detection_yunet",
    "face_recognition_sface_2021dec.onnx": "face_recognition_sface",
}


def model_file(name):
    """Path of a face model in models/, downloading it from OpenCV Zoo the first time."""
    path = MODELS / name
    if not path.exists():
        import urllib.request
        MODELS.mkdir(exist_ok=True)
        part = path.with_name(name + ".part")  # a cut-off download never passes for the model
        urllib.request.urlretrieve(f"{ZOO}/{FACE_MODELS[name]}/{name}", part)
        part.rename(path)
    return str(path)


@lru_cache(None)
def clip():
    import open_clip
    import torch
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model, _, preprocess = open_clip.create_model_and_transforms(
        CLIP_ARCH, pretrained=CLIP_WEIGHTS, device=device)
    model.eval()
    from timm.utils.model import reparameterize_model
    model = reparameterize_model(model)  # MobileCLIP's fused inference form: same output, faster
    return model, preprocess, open_clip.get_tokenizer(CLIP_ARCH), device


def embed_images(paths, batch=16):
    import torch
    from PIL import Image
    model, preprocess, _, device = clip()
    out = []
    for i in range(0, len(paths), batch):
        tensors = []
        for p in paths[i:i + batch]:
            with Image.open(p) as im:
                tensors.append(preprocess(im.convert("RGB")))
        with torch.no_grad():
            e = model.encode_image(torch.stack(tensors).to(device))
        out.append(torch.nn.functional.normalize(e, dim=-1).cpu().numpy())
    return np.concatenate(out) if out else np.zeros((0, 512), np.float32)


def embed_text(text):
    import torch
    model, _, tokenizer, device = clip()
    with torch.no_grad():
        e = model.encode_text(tokenizer([text]).to(device))
    return torch.nn.functional.normalize(e, dim=-1).cpu().numpy()[0]


@lru_cache(None)
def _whisper():
    from faster_whisper import WhisperModel, download_model
    try:  # use the saved copy without going online
        path = download_model(WHISPER, local_files_only=True)
    except Exception:  # first run on a new Mac: fetch it once (1.5 GB) from Hugging Face
        print("Downloading the speech model (1.5 GB, one time only)...")
        path = download_model(WHISPER)
    try:  # Apple GPU is ~2x faster; ctranslate2 marks it experimental, so fall back to CPU
        return WhisperModel(path, device="mps")
    except Exception:
        return WhisperModel(path, device="cpu", compute_type="int8")


def transcribe(audio):
    """`audio`: 16 kHz mono float32 samples (media.load_audio)."""
    if not len(audio):
        return [], None
    segments, info = _whisper().transcribe(audio, vad_filter=True)
    return [(s.start, s.end, s.text.strip()) for s in segments if s.text.strip()], info.language


@lru_cache(None)
def _translator(lang):
    from transformers import MarianMTModel, MarianTokenizer
    from transformers.utils import logging
    logging.set_verbosity_error()
    logging.disable_progress_bar()
    import warnings
    warnings.filterwarnings("ignore", message="Recommended: pip install sacremoses")  # optional extra
    # Helsinki-NLP Opus-MT: ~300 MB per language, downloaded the first time that language appears.
    # shortcut: with no model for a language (or no internet on first use) the many-languages model is used
    for name in (f"Helsinki-NLP/opus-mt-{lang}-en", "Helsinki-NLP/opus-mt-mul-en"):
        try:
            return MarianTokenizer.from_pretrained(name), MarianMTModel.from_pretrained(name).eval()
        except OSError:
            continue
    raise RuntimeError(f"no translation model for '{lang}' (first use needs internet)")


def translate(lines, lang):
    """English for each transcript line, one-to-one."""
    import torch
    tok, model = _translator(lang)
    out = []
    for i in range(0, len(lines), 16):
        with torch.no_grad():
            ids = model.generate(**tok(lines[i:i + 16], return_tensors="pt", padding=True, truncation=True))
        out += tok.batch_decode(ids, skip_special_tokens=True)
    return out


@lru_cache(None)
def _face_models():
    import cv2
    import cv2.utils.logging as cv_log
    cv_log.setLogLevel(cv_log.LOG_LEVEL_ERROR)  # OpenCV 5 warns about graph-engine targets on load
    detector = cv2.FaceDetectorYN.create(
        model_file("face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.85)
    recognizer = cv2.FaceRecognizerSF.create(
        model_file("face_recognition_sface_2021dec.onnx"), "")
    return detector, recognizer


def find_faces(image_path, save_prefix, min_size=40):
    """Detect faces in one image; save each aligned crop. Returns [(crop_path, unit vector)]."""
    import cv2
    detector, recognizer = _face_models()
    img = cv2.imread(str(image_path))
    if img is None:
        return []
    h, w = img.shape[:2]
    detector.setInputSize((w, h))
    _, found = detector.detect(img)
    faces = []
    for i, f in enumerate(found if found is not None else []):
        if min(f[2], f[3]) < min_size:
            continue
        crop = recognizer.alignCrop(img, f)
        emb = recognizer.feature(crop).flatten()
        out = Path(f"{save_prefix}{i}.jpg")
        cv2.imwrite(str(out), crop)
        faces.append((out, emb / np.linalg.norm(emb)))
    return faces


def cluster(embs, sums):
    """Greedy, stable face grouping.

    `sums` are the summed vectors of existing people (direction = centroid). Each new face
    joins the closest person at or above SAME_PERSON, else starts a new one. Existing people
    never move, so names stay attached. Returns (labels, updated sums).
    """
    sums = [np.array(s, dtype=np.float32) for s in sums]
    labels = []
    for e in embs:
        if sums:
            m = np.stack(sums)
            sims = (m / np.linalg.norm(m, axis=1, keepdims=True)) @ e
            best = int(sims.argmax())
            if sims[best] >= SAME_PERSON:
                sums[best] = sums[best] + e
                labels.append(best)
                continue
        sums.append(np.array(e, dtype=np.float32))
        labels.append(len(sums) - 1)
    return labels, sums
