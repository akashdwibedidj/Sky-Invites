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

# Preview width (~300px) scaling factor to 1080 canvas
SCALE_FACTOR = 3.3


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
    """Convert a frontend scene dict's textLayer config into renderer TextLayer objects."""
    text_layer_cfg = sc.get("textLayer") or {}
    raw_lines = text_layer_cfg.get("lines") or []
    heading_font = text_layer_cfg.get("headingFont") or "Playfair Display"
    body_font = text_layer_cfg.get("bodyFont") or "Cormorant Garamond"
    base_font_size = float(text_layer_cfg.get("fontSize") or 22)
    color = text_layer_cfg.get("color") or "#FFFFFF"
    alignment = text_layer_cfg.get("alignment") or "center"
    if alignment not in ("left", "center", "right"):
        alignment = "center"
    placement = text_layer_cfg.get("placement") or "center"
    x_offset_pct = float(text_layer_cfg.get("xOffset") or 0)
    y_offset_pct = float(text_layer_cfg.get("yOffset") or 0)
    anim_preset = map_text_animation(text_layer_cfg.get("animation"))
    seq_delay_ms = float(text_layer_cfg.get("sequentialDelayMs") or 250)

    lines_data: list[tuple[str, str, str, bool, int, float, str]] = []
    for l_idx, line in enumerate(raw_lines):
        text = str(line.get("text") or "").strip()
        if not text:
            continue
        role = str(line.get("role") or "detail").lower()
        line_color = str(line.get("color") or color)
        custom_size = line.get("fontSize")
        is_highlighted = bool(line.get("isHighlighted"))

        if role == "kicker":
            font = body_font
            scale = 0.72
            bold = False
        elif role == "title":
            font = heading_font
            scale = 1.45
            bold = True
        else:
            font = body_font
            scale = 0.88
            bold = False

        px_size = int(round((float(custom_size) if custom_size else base_font_size * scale) * 2.77))
        px_size = max(24, min(220, px_size))
        lines_data.append((text, font, line_color, bold, px_size, l_idx * (seq_delay_ms / 1000.0), role))

    layers: list[TextLayer] = []
    if not lines_data:
        return layers

    if placement == "top":
        y_center_base = 0.22
    elif placement == "bottom":
        y_center_base = 0.78
    else:
        y_center_base = 0.50

    y_center_pct = max(0.10, min(0.90, y_center_base + (y_offset_pct / 100.0)))
    x_pos_pct = max(0.08, min(0.92, 0.50 + (x_offset_pct / 100.0)))

    total_height_pct = sum((px / 1920.0) * 1.45 for _, _, _, _, px, _, _ in lines_data)
    current_y_pct = y_center_pct - (total_height_pct / 2.0)

    for l_idx, (text, font, l_color, bold, px_size, start_time, role) in enumerate(lines_data):
        line_h_pct = (px_size / 1920.0) * 1.45
        line_center_y = current_y_pct + (line_h_pct / 2.0)
        current_y_pct += line_h_pct

        layers.append(
            TextLayer(
                id=f"{scene_id}_l{l_idx}",
                text=text,
                font=font,
                size=px_size,
                color=l_color,
                bold=bold,
                align=alignment,  # type: ignore
                x=x_pos_pct,
                y=max(0.08, min(0.92, line_center_y)),
                max_width=0.84,
                bg_color="#FFFFFF" if role == "title" and l_color.upper() in ("#292524", "#000000") else None,
                bg_opacity=0.0,
                stroke_width=0,
                stroke_color="#000000",
                shadow=True,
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
