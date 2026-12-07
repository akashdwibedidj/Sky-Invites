"""
adapter.py – Converts frontend scene settings into renderer Project/Scene/TextLayer schema.

Follows PhoneFrame.tsx layout, typography ratios, and timing, scaled to 1080x1920.
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any, Optional

from .media import probe, run_ffmpeg
from .schema import Canvas, Project, Scene, TextLayer, Transition, InAnimation
from .text_layer import measure_layer_height

logger = logging.getLogger(__name__)

# Frontend text animation -> Renderer preset
ANIMATION_MAP: dict[str, InAnimation] = {
    "Fade-in": "fade",
    "Slide-up": "slide_up",
    "Typewriter": "wipe",
    "Word-by-word": "fade",
}

# Frontend page transition -> Renderer transition
TRANSITION_MAP: dict[str, Transition] = {
    "Fade": "fade",
    "Slide": "slideleft",
    "Dissolve": "dissolve",
    "Curtain": "wipeleft",
    "Zoom": "fade",
    "Page Flip": "wipeleft",
    "None": "none",
}

# Preview width (~327px) scaling factor to 1080 canvas
SCALE_FACTOR = 3.3
# Shared usable text width (matches PhoneFrame.tsx px-[7%]: 100% - 14% = 86%)
TEXT_MAX_WIDTH = 0.86
SAFE_TOP = 0.07
SAFE_BOTTOM = 0.93
LINE_GAP_PX = 6.0 * SCALE_FACTOR  # matches Tailwind gap-1.5 (6px) in PhoneFrame.tsx


def map_text_animation(frontend_anim: Optional[str]) -> InAnimation:
    if not frontend_anim:
        return "fade"
    return ANIMATION_MAP.get(frontend_anim, "fade")


def map_transition(frontend_trans: Optional[str]) -> Transition:
    if not frontend_trans:
        return "fade"
    return TRANSITION_MAP.get(frontend_trans, "fade")


def find_scene_image(invitation_id: str, scene_idx: int, media_dir: Path) -> Optional[Path]:
    """Return the still image path (png or jpg) for a scene, or None if not generated yet."""
    inv_dir = media_dir / invitation_id
    for ext in ("png", "jpg"):
        candidate = inv_dir / f"scene_{scene_idx}.{ext}"
        if candidate.exists() and candidate.stat().st_size > 0:
            return candidate
    return None


def ensure_video_clip(
    invitation_id: str,
    scene_idx: int,
    media_dir: Path,
    work_dir: Path,
    duration: float,
) -> Path:
    """
    Returns a valid video clip path for the scene.
    If media/<id>/scene_{idx}.mp4 exists and is valid, uses it.
    If no video clip exists, converts the still image (scene_{idx}.png) to a video of duration seconds.
    Raises RuntimeError if neither video nor still image exists.
    """
    inv_dir = media_dir / invitation_id
    video_path = inv_dir / f"scene_{scene_idx}.mp4"
    if video_path.exists() and video_path.stat().st_size > 0:
        try:
            probe(video_path)
            return video_path
        except Exception as e:
            logger.warning(f"Video clip {video_path} is invalid: {e}; falling back to image")

    # Fallback to still image
    img_path = find_scene_image(invitation_id, scene_idx, media_dir)

    if not img_path or not img_path.exists():
        raise RuntimeError(f"Scene {scene_idx + 1} has no video clip or still image in {inv_dir}")

    # Generate looped video clip from still image
    still_dir = work_dir / "stills"
    still_dir.mkdir(parents=True, exist_ok=True)
    out_clip = still_dir / f"scene_{scene_idx}_still.mp4"

    logger.info(f"Generating {duration:.1f}s video clip from still image {img_path}")
    try:
        run_ffmpeg([
            "-loop", "1",
            "-i", str(img_path),
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30",
            "-threads", "1",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-t", f"{duration:.3f}",
            str(out_clip),
        ])
    except Exception:
        out_clip.unlink(missing_ok=True)
        raise

    return out_clip


def build_scene_layers(sc: dict[str, Any], scene_id: str) -> list[TextLayer]:
    """Convert a frontend scene dict's textLayer (v2 elements) into renderer TextLayer objects."""
    from .text_migrate import migrate_text_layer

    text_layer_cfg = migrate_text_layer(sc.get("textLayer") or {})
    elements = text_layer_cfg.get("elements") or []
    anim_preset = map_text_animation(text_layer_cfg.get("animation"))
    seq_delay_ms = float(text_layer_cfg.get("sequentialDelayMs") or 250)

    layers: list[TextLayer] = []
    for l_idx, el in enumerate(elements):
        if not isinstance(el, dict):
            continue
        paragraphs = el.get("paragraphs") or []
        para_texts: list[str] = []
        first_span_color: str | None = None
        first_span_size: float | None = None
        first_span_bold: bool | None = None
        for p in paragraphs:
            if not isinstance(p, dict):
                continue
            spans = p.get("spans") or []
            span_parts: list[str] = []
            for sp in spans:
                if not isinstance(sp, dict):
                    continue
                t = str(sp.get("text") or "")
                if t:
                    span_parts.append(t)
                if first_span_color is None and sp.get("color"):
                    first_span_color = str(sp["color"])
                if first_span_size is None and sp.get("fontSize") is not None:
                    first_span_size = float(sp["fontSize"])
                if first_span_bold is None and sp.get("bold") is not None:
                    first_span_bold = bool(sp["bold"])
            joined = "".join(span_parts).strip()
            if joined:
                para_texts.append(joined)

        text = "\n".join(para_texts).strip()
        if not text:
            continue

        font_family = str(el.get("fontFamily") or "Cormorant Garamond")
        font_size_pct = float(first_span_size if first_span_size is not None else (el.get("fontSize") or 3.5))
        px_size = int(round((font_size_pct / 100.0) * 1080.0))
        px_size = max(24, min(220, px_size))

        color = first_span_color or str(el.get("color") or "#FFFFFF")
        weight = int(el.get("weight") or 400)
        bold = first_span_bold if first_span_bold is not None else (weight >= 600)

        alignment = str(el.get("alignment") or "center")
        if alignment not in ("left", "center", "right"):
            alignment = "center"

        x_pct = max(SAFE_TOP, min(SAFE_BOTTOM, float(el.get("x") or 50.0) / 100.0))
        y_pct = max(SAFE_TOP, min(SAFE_BOTTOM, float(el.get("y") or 50.0) / 100.0))
        width_pct = max(0.10, min(0.96, float(el.get("width") or 86.0) / 100.0))
        line_spacing = float(el.get("lineSpacing") or 1.3)
        letter_spacing = max(0.0, float(el.get("letterSpacing") or 0.0))
        uppercase = bool(el.get("uppercase", False))
        start_time = l_idx * (seq_delay_ms / 1000.0)

        layers.append(
            TextLayer(
                id=f"{scene_id}_l{l_idx}",
                text=text,
                font=font_family,
                size=px_size,
                color=color,
                bold=bold,
                align=alignment,  # type: ignore
                x=x_pct,
                y=y_pct,
                max_width=width_pct,
                line_spacing=line_spacing,
                letter_spacing=letter_spacing,
                uppercase=uppercase,
                stroke_width=0,
                stroke_color="#000000",
                shadow=False,
                start=start_time,
                end=None,
                anim_in=anim_preset,
                anim_in_duration=0.6,
                anim_out="fade",
                anim_out_duration=0.5,
            )
        )
    return layers


def frontend_to_project(
    invitation_id: str,
    frontend_scenes: list[dict[str, Any]],
    media_dir: Path,
    work_dir: Path,
    overall_transition: Optional[str] = None,
) -> Project:
    """
    Convert frontend scenes list into a renderer Project schema.
    """
    scenes: list[Scene] = []

    for idx, sc in enumerate(frontend_scenes):
        scene_idx = sc.get("order", idx + 1) - 1
        scene_id = f"s{idx + 1}"
        duration = float(sc.get("durationSec") or 5.0)

        clip_path = ensure_video_clip(invitation_id, scene_idx, media_dir, work_dir, duration)
        layers = build_scene_layers(sc, scene_id)
        scenes.append(Scene(id=scene_id, clip=clip_path, duration=duration, layers=layers))

    # Overall project transition from first scene's transitionAfter or explicitly passed
    first_trans = frontend_scenes[0].get("transitionAfter") if frontend_scenes else None
    transition_choice = overall_transition or first_trans or "Fade"
    trans = map_transition(transition_choice)

    return Project(
        id=f"proj_{invitation_id}",
        canvas=Canvas(width=1080, height=1920, fps=30),
        scenes=scenes,
        transition=trans,
        transition_duration=0.6,
        mute_clip_audio=False,
    )
