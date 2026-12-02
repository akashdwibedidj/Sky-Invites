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
