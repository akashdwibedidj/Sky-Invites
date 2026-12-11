"""Build a multi-page 9:16 portrait PDF from invitation scene images + Pillow text layers."""
from __future__ import annotations

import io
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from .adapter import build_scene_layers, find_scene_image
from .schema import Canvas
from .text_layer import render_layer


def _hex_luminance(hex_color: str) -> float:
    """Return relative luminance (0.0-1.0) for a #RRGGBB hex color."""
    c = hex_color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        return 1.0
    r, g, b = int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _region_luminance(img: Image.Image, cx: float, cy: float, w: float, h: float) -> float:
    """Return average relative luminance (0.0-1.0) of a region on the page."""
    left = max(0, int(cx - w / 2))
    top = max(0, int(cy - h / 2))
    right = min(img.width, int(cx + w / 2))
    bottom = min(img.height, int(cy + h / 2))
    if right <= left or bottom <= top:
        return 0.5
    crop = img.crop((left, top, right, bottom)).convert("RGB").resize((16, 16))
    pixels = list(crop.getdata())
    total = sum(0.2126 * (r / 255.0) + 0.7152 * (g / 255.0) + 0.0722 * (b / 255.0) for r, g, b in pixels)
    return total / max(1, len(pixels))


def render_invitation_pdf(
    invitation_id: str,
    frontend_scenes: list[dict[str, Any]],
    media_dir: Path,
) -> bytes:
    """Render each scene with an image into a 1080x1920 PDF page and return PDF bytes."""
    canvas = Canvas(width=1080, height=1920)
    pages: list[Image.Image] = []

    with tempfile.TemporaryDirectory(prefix="sky_pdf_") as tmp_dir:
        work_dir = Path(tmp_dir)
        for idx, sc in enumerate(frontend_scenes):
            scene_idx = sc.get("order", idx + 1) - 1
            img_path = find_scene_image(invitation_id, scene_idx, media_dir)
            if not img_path:
                continue

            with Image.open(img_path) as raw_img:
                page = ImageOps.fit(
                    raw_img.convert("RGBA"),
                    (canvas.width, canvas.height),
                    method=Image.Resampling.LANCZOS,
                )

            layers = build_scene_layers(sc, f"s{idx + 1}")
            for layer in layers:
                bg_lum = _region_luminance(
                    page,
                    layer.x * canvas.width,
                    layer.y * canvas.height,
                    layer.max_width * canvas.width,
                    max(80.0, layer.size * 2.0),
                )
                fg_lum = _hex_luminance(layer.color)
                # Ensure readable contrast if default white text sits on a bright background (or vice versa)
                if bg_lum > 0.65 and fg_lum > 0.65:
                    layer.color = "#2B1D14"
                elif bg_lum < 0.30 and fg_lum < 0.30:
                    layer.color = "#FFFFFF"

                rl = render_layer(layer, canvas, work_dir)
                with Image.open(rl.png) as layer_img:
                    page.alpha_composite(layer_img.convert("RGBA"), dest=(rl.x, rl.y))

            # Compress page as high-quality JPEG in memory to keep PDF size reasonable
            jpg_buf = io.BytesIO()
            page.convert("RGB").save(jpg_buf, format="JPEG", quality=88, optimize=True)
            jpg_buf.seek(0)
            pages.append(Image.open(jpg_buf).copy())

    if not pages:
        raise ValueError("No scene images are available yet to export as PDF.")

    pdf_buf = io.BytesIO()
    pages[0].save(
        pdf_buf,
        format="PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=150.0,
    )
    return pdf_buf.getvalue()
