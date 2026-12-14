"""ffmpeg / sips helpers: probe files, grab preview frames, make browser-playable proxies."""
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

HEIF = {".heic", ".heif"}
IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"} | HEIF
VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".mxf", ".mts", ".m2ts",
         ".3gp", ".wmv", ".flv", ".mpg", ".mpeg"}
AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".aif", ".aiff", ".opus"}
BROWSER_CONTAINERS = {".mp4", ".mov", ".m4v", ".webm"}
BROWSER_CODECS = {"h264", "hevc", "vp9", "av1"}  # what Safari/Chrome on macOS play natively
FRAME_WIDTH = 960
MAX_FRAMES = 24   # per video, spread evenly
MIN_STEP = 2.0    # seconds between sampled frames in short clips


def kind_of(path):
    ext = Path(path).suffix.lower()
    if ext in IMAGE:
        return "image"
    if ext in VIDEO:
        return "video"
    if ext in AUDIO:
        return "audio"
    return None


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def probe(path):
    info = json.loads(_run(["ffprobe", "-v", "error", "-print_format", "json",
                            "-show_format", "-show_streams", str(path)]))
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = info.get("format", {})
    return {
        "duration": float(fmt.get("duration") or 0) or None,
        "width": v.get("width") if v else None,
        "height": v.get("height") if v else None,
        "video_codec": v.get("codec_name") if v else None,
        "audio_codec": a.get("codec_name") if a else None,
        "fps": v.get("avg_frame_rate") if v else None,
        "format": fmt.get("format_long_name"),
        "created": fmt.get("tags", {}).get("creation_time"),
    }


def image_info(path):
    path = Path(path)
    if path.suffix.lower() in HEIF:
        out = _run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", "-g", "creation",
                    "-g", "model", str(path)])
        vals = dict(line.strip().split(": ", 1) for line in out.splitlines()[1:] if ": " in line)
        clean = {k: (None if v == "<nil>" else v) for k, v in vals.items()}
        return {"width": clean.get("pixelWidth"), "height": clean.get("pixelHeight"),
                "taken": clean.get("creation"), "camera": clean.get("model"), "format": "HEIF"}
    with Image.open(path) as im:
        exif = im.getexif()
        w, h = im.size
        if exif.get(0x0112) in (5, 6, 7, 8):  # EXIF says the photo is rotated 90°
            w, h = h, w
        taken = exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132)
        camera = exif.get(0x0110)
        return {"width": w, "height": h, "format": im.format,
                "taken": str(taken) if taken else None, "camera": str(camera) if camera else None}


def image_frame(path, out):
    if Path(path).suffix.lower() in HEIF:
        _run(["sips", "-s", "format", "jpeg", "-Z", str(FRAME_WIDTH), str(path), "--out", str(out)])
        return
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((FRAME_WIDTH, FRAME_WIDTH))
        im.save(out, "JPEG", quality=85)


def frame_times(duration):
    """Evenly spaced sample times, centred in each slice so we skip fade-ins."""
    if not duration:
        return [0.0]
    n = max(1, min(MAX_FRAMES, int(duration // MIN_STEP)))
    return [round((i + 0.5) * duration / n, 2) for i in range(n)]


def grab_frame(path, t, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(path),
                    "-frames:v", "1", "-vf", f"scale='min({FRAME_WIDTH},iw)':-2", "-q:v", "4",
                    str(out)], capture_output=True)
    return Path(out).exists()


def load_audio(path, rate=16000):
    """Mono float32 samples via ffmpeg (faster-whisper's own PyAV loader breaks on new PyAV)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1",
                          "-ar", str(rate), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def needs_proxy(path, meta):
    return (Path(path).suffix.lower() not in BROWSER_CONTAINERS
            or meta.get("video_codec") not in BROWSER_CODECS)


def make_proxy(path, out):
    """720p-ish H.264 copy for formats the browser can't play (MXF, ProRes, AVI...)."""
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(path),
          "-vf", "scale='min(1280,iw)':-2,format=yuv420p",
          "-c:v", "h264_videotoolbox", "-b:v", "5M", "-c:a", "aac", "-b:a", "160k",
          "-movflags", "+faststart", str(out)])
