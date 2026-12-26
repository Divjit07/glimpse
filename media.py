"""ffmpeg / sips helpers: probe files, grab preview frames, make browser-playable proxies."""
import json
import os
import shutil
import subprocess
import tempfile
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
MAX_FRAMES = 360  # per video, spread evenly: a 17-minute take still gets a frame every ~3 s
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
    # videotoolbox: the Mac's video decoder, ~2x faster on 4K HEVC; ffmpeg falls back to software when it can't
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-hwaccel", "videotoolbox", "-ss", f"{t:.2f}", "-i", str(path),
                    "-frames:v", "1", "-vf", f"scale='min({FRAME_WIDTH},iw)':-2", "-q:v", "4",
                    str(out)], capture_output=True)
    return Path(out).exists()


def load_audio(path, rate=16000):
    """Mono float32 samples via ffmpeg (faster-whisper's own PyAV loader breaks on new PyAV)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1",
                          "-ar", str(rate), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def clean_voice(path, out):
    """The speech, cleaned for transcripts and the edit: DeepFilterNet (its `deep-filter` tool, when installed) takes
    out noise and room sound, then quiet stretches are levelled up (a far-away mic comes up ~30 dB). 48 kHz FLAC."""
    run = lambda *cmd: subprocess.run([str(c) for c in cmd], check=True, capture_output=True)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "voice.wav"
        run("ffmpeg", "-v", "error", "-nostdin", "-y", "-i", path, "-vn", "-ac", 1, "-ar", 48000, wav)
        if shutil.which("deep-filter"):
            # --compensate-delay: else the voice runs 30 ms late. -a 20: take out at most 20 dB, so speech it mistakes
            # for noise (a voice over a buzzing machine) is only turned down, and the levelling brings it back
            run("deep-filter", "--compensate-delay", "-a", 20, wav, "-o", Path(tmp) / "df")
            wav = Path(tmp) / "df" / "voice.wav"
        run("ffmpeg", "-v", "error", "-nostdin", "-y", "-i", wav, "-af", "highpass=f=80,dynaudnorm=f=250:g=15:m=30",
            "-c:a", "flac", out)
    return out



def needs_proxy(path, meta):
    return (Path(path).suffix.lower() not in BROWSER_CONTAINERS
            or meta.get("video_codec") not in BROWSER_CODECS)


def make_proxy(path, out):
    """720p-ish H.264 copy for formats the browser can't play (MXF, ProRes, AVI...)."""
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(path),
          "-vf", "scale='min(1280,iw)':-2,format=yuv420p",
          "-c:v", "h264_videotoolbox", "-b:v", "5M", "-c:a", "aac_at", "-b:a", "160k",
          "-movflags", "+faststart", str(out)])


def cut_take(src, start, stop, out, timeout=None):
    """A take cut from its original at full quality: the original's size, HDR kept when it has it, its sound included.
    HEVC from the Mac's hardware encoder (40 Mbps at 4K) and Apple's AAC (ffmpeg's own AAC can hang on iPhone speech);
    written whole or not at all. A corrupted original can make
    ffmpeg spin forever, so it is stopped after timeout seconds (default: 20 s per second of take, at least 2 minutes)."""
    out = Path(out)
    v = json.loads(_run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                         "stream=width,height,pix_fmt,color_primaries,color_transfer,color_space", "-of", "json",
                         str(src)]))["streams"][0]
    deep = "10" in (v.get("pix_fmt") or "")
    mbps = max(4, round(v["width"] * v["height"] / 8_294_400 * 40))
    colour = [x for key, opt in (("color_primaries", "-color_primaries"), ("color_transfer", "-color_trc"),
                                 ("color_space", "-colorspace"))
              if v.get(key) not in (None, "unknown") for x in (opt, v[key])]
    part = out.with_name(out.stem + ".part.mp4")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-hwaccel", "videotoolbox", "-ss", f"{start:.3f}", "-i", str(src),
                        "-t", f"{stop - start:.3f}", "-map", "0:v:0", "-map", "0:a:0?",
                        "-c:v", "hevc_videotoolbox", "-b:v", f"{mbps}M", "-profile:v", "main10" if deep else "main",
                        "-pix_fmt", "p010le" if deep else "yuv420p", "-tag:v", "hvc1", *colour,
                        "-c:a", "aac_at", "-b:a", "192k", "-movflags", "+faststart", str(part)],
                       check=True, capture_output=True, timeout=timeout or max(120, 20 * (stop - start)))
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    return out
