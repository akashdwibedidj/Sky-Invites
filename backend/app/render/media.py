"""Thin wrappers around ffprobe / ffmpeg."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


class RenderError(RuntimeError):
    pass


@dataclass(frozen=True)
class MediaInfo:
    duration: float
    width: int
    height: int
    has_audio: bool


def probe(path: Path) -> MediaInfo:
    if not Path(path).exists():
        raise RenderError(f"Media file not found: {path}")
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RenderError(f"ffprobe failed for {path}: {r.stderr[-500:]}")
    data = json.loads(r.stdout)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise RenderError(f"No video stream in {path}")
    has_audio = any(s["codec_type"] == "audio" for s in data["streams"])
    duration = float(data["format"].get("duration") or video.get("duration") or 0)
    return MediaInfo(duration, int(video["width"]), int(video["height"]), has_audio)


def _shorten_arg(arg: str) -> str:
    """Shorten file-path arguments to their file name only, leaving flags and filter expressions intact."""
    if arg.startswith("-") or ";" in arg or "=" in arg:
        return arg
    if "/" in arg or "\\" in arg:
        return Path(arg).name
    return arg


def run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sig_note = f" (killed by signal {-r.returncode})" if r.returncode < 0 else ""
        short_args = " ".join(_shorten_arg(a) for a in args)
        stderr = (r.stderr or "").strip()
        if not stderr:
            stderr_msg = "stderr: <empty>"
        elif len(stderr) <= 1800:
            stderr_msg = f"stderr:\n{stderr}"
        else:
            stderr_msg = (
                f"stderr (first 300 chars):\n{stderr[:300]}\n"
                f"...\n"
                f"stderr (last 1500 chars):\n{stderr[-1500:]}"
            )
        raise RenderError(
            f"ffmpeg failed with exit code {r.returncode}{sig_note}\n"
            f"args: {short_args}\n"
            f"{stderr_msg}"
        )
