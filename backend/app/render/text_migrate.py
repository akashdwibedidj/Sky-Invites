"""Migrate legacy textLayer (lines[]) to schemaVersion 2 (elements[]).

All positions (x, y, width) and sizes (fontSize) in version 2 are percentages
of the 1080x1920 frame:
  - x, y: centre of the element box in % (0..100), clamped to safe area 7..93
  - width: box width in % of frame width (default 86.0)
  - fontSize: font size in % of frame width (e.g. 4.86 means 4.86% of 1080px = ~52.5px)
"""
from __future__ import annotations

from typing import Any

from .schema import Canvas
from .text_layer import measure_layer_height
from .schema import TextLayer as RenderTextLayer

SAFE_MIN_PCT = 7.0
SAFE_MAX_PCT = 93.0
DEFAULT_WIDTH_PCT = 86.0
REF_CANVAS = Canvas(width=1080, height=1920)
# Frontend preview scale: 360px wide phone frame -> 1080px render canvas (3x),
# and adapter.py uses SCALE_FACTOR = 2.65 on top of preview_px.
# As % of 1080px frame width: (preview_px * 2.65 / 1080) * 100.
SCALE_FACTOR = 2.65
LINE_GAP_PX = 14.0


def _role_style(role: str, base_font_size: float, heading_font: str, body_font: str, is_highlighted: bool, custom_size: Any) -> dict[str, Any]:
    r = (role or "detail").lower()
    if r == "kicker":
        font = body_font
        scale = 0.44
        min_px = 8.0
        weight = 400
        line_spacing = 1.2
        letter_spacing = 0.16
        uppercase = True
    elif r in ("heading", "title"):
        font = heading_font
        scale = 1.18
        min_px = 13.0
        weight = 700
        line_spacing = 1.16
        letter_spacing = 0.0
        uppercase = False
    elif r == "subheading" or is_highlighted:
        font = body_font
        scale = 0.78
        min_px = 11.0
        weight = 700
        line_spacing = 1.32
        letter_spacing = 0.0
        uppercase = False
    elif r == "footer":
        font = body_font
        scale = 0.48
        min_px = 8.0
        weight = 400
        line_spacing = 1.2
        letter_spacing = 0.06
        uppercase = False
    else:
        font = body_font
        scale = 0.56
        min_px = 9.0
        weight = 400
        line_spacing = 1.4
        letter_spacing = 0.0
        uppercase = False

    preview_px = float(custom_size) if custom_size else max(min_px, round(base_font_size * scale))
    render_px = max(24.0, min(220.0, round(max(min_px, preview_px) * SCALE_FACTOR)))
    font_size_pct = round((render_px / float(REF_CANVAS.width)) * 100.0, 3)

    return {
        "fontFamily": font,
        "fontSize": font_size_pct,
        "weight": weight,
        "lineSpacing": line_spacing,
        "letterSpacing": letter_spacing,
        "uppercase": uppercase,
        "render_px": int(render_px),
    }


def _clamp_safe(val: float, lo: float = SAFE_MIN_PCT, hi: float = SAFE_MAX_PCT) -> float:
    return round(max(lo, min(hi, val)), 3)


def migrate_text_layer(layer: dict[str, Any] | None) -> dict[str, Any]:
    """Convert a legacy textLayer dict to schemaVersion 2, preserving all legacy fields.

    If already schemaVersion == 2 with elements, returns it unchanged.
    """
    if not isinstance(layer, dict):
        layer = {}

    if layer.get("schemaVersion") == 2 and isinstance(layer.get("elements"), list):
        return layer

    raw_lines = layer.get("lines") or []
    heading_font = layer.get("headingFont") or "Playfair Display"
    body_font = layer.get("bodyFont") or "Cormorant Garamond"
    base_font_size = float(layer.get("fontSize") or 22)
    default_color = layer.get("color") or "#FFFFFF"
    alignment = layer.get("alignment") or "center"
    if alignment not in ("left", "center", "right"):
        alignment = "center"
    placement = layer.get("placement") or "center"
    x_offset_pct = float(layer.get("xOffset") or 0)
    y_offset_pct = float(layer.get("yOffset") or 0)

    if placement == "top":
        y_center_base = 22.0
    elif placement == "bottom":
        y_center_base = 78.0
    else:
        y_center_base = 50.0

    y_center_pct = max(10.0, min(90.0, y_center_base + y_offset_pct))
    x_pos_pct = _clamp_safe(50.0 + x_offset_pct)

    draft: list[tuple[dict[str, Any], float]] = []
    for idx, line in enumerate(raw_lines):
        if not isinstance(line, dict):
            continue
        text = str(line.get("text") or "").strip()
        if not text:
            continue
        role = str(line.get("role") or "detail").lower()
        line_color = str(line.get("color") or default_color)
        is_highlighted = bool(line.get("isHighlighted"))
        custom_size = line.get("fontSize")

        style = _role_style(role, base_font_size, heading_font, body_font, is_highlighted, custom_size)
        bold = style["weight"] >= 600

        # Measure exact wrapped height on 1080x1920 reference canvas
        rt = RenderTextLayer(
            id=str(line.get("id") or f"el-{idx}"),
            text=text,
            font=style["fontFamily"],
            size=style["render_px"],
            color=line_color,
            bold=bold,
            align=alignment,  # type: ignore[arg-type]
            x=x_pos_pct / 100.0,
            y=0.5,
            max_width=DEFAULT_WIDTH_PCT / 100.0,
            line_spacing=style["lineSpacing"],
            letter_spacing=style["letterSpacing"],
            uppercase=style["uppercase"],
        )
        try:
            h_pct = (measure_layer_height(rt, REF_CANVAS) / float(REF_CANVAS.height)) * 100.0
        except Exception:
            h_pct = (style["render_px"] * style["lineSpacing"] / float(REF_CANVAS.height)) * 100.0

        el = {
            "id": str(line.get("id") or f"el-{idx}"),
            "role": role,
            "x": x_pos_pct,
            "y": 50.0,
            "width": DEFAULT_WIDTH_PCT,
            "alignment": alignment,
            "lineSpacing": style["lineSpacing"],
            "letterSpacing": style["letterSpacing"],
            "uppercase": style["uppercase"],
            "fontFamily": style["fontFamily"],
            "fontSize": style["fontSize"],
            "weight": style["weight"],
            "color": line_color,
            "isHighlighted": is_highlighted,
            "paragraphs": [
                {
                    "spans": [
                        {
                            "text": text,
                        }
                    ]
                }
            ],
        }
        draft.append((el, h_pct))

    elements: list[dict[str, Any]] = []
    if draft:
        gap_pct = (LINE_GAP_PX / float(REF_CANVAS.height)) * 100.0
        total_height_pct = sum(h for _, h in draft) + gap_pct * max(0, len(draft) - 1)
        top_y_pct = y_center_pct - (total_height_pct / 2.0)
        if top_y_pct + total_height_pct > SAFE_MAX_PCT:
            top_y_pct = SAFE_MAX_PCT - total_height_pct
        top_y_pct = max(SAFE_MIN_PCT, top_y_pct)

        current_y_pct = top_y_pct
        for el, h_pct in draft:
            center_y = _clamp_safe(current_y_pct + (h_pct / 2.0))
            current_y_pct += h_pct + gap_pct
            el["y"] = center_y
            elements.append(el)

    # Preserve all legacy fields untouched for safety/rollback
    migrated = dict(layer)
    migrated["schemaVersion"] = 2
    migrated["elements"] = elements
    migrated.setdefault("animation", layer.get("animation") or "Slide-up")
    migrated.setdefault("sequentialDelayMs", layer.get("sequentialDelayMs") or 250)
    return migrated
