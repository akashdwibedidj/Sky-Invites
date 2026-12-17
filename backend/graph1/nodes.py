"""
graph1/nodes.py
All node functions for Graph 1 (v2).
Assumes backend/ is on sys.path (run_graph1.py adds it).

Changes vs v1
  * Structured outputs (JSON schema) instead of fragile free-text JSON parsing.
  * Scene-count rules are really injected into the prompt (was dead code).
  * Sanitizer reconciles dates/times instead of silently deleting them, and a
    completeness check re-adds any supplied fact the LLM dropped.
  * Image generation is fanned out per scene with retries; one failure no longer
    kills the whole batch. story_mode uses images.edit with the previous image.
  * Closing "no text / no people" sentence appended in code, not by the LLM.
  * Motion-ready elements per category are requested in the artwork and saved
    on every scene (scene["motion_elements"]) for Graph 2.
  * Text layout is computed in code (image luminance + busyness) – no vision call.
"""

import base64
import json
import logging
import os
import re
import time
from io import BytesIO
from pathlib import Path
from typing import Any

from openai import BadRequestError, OpenAI
from langsmith import traceable
from langsmith.wrappers import wrap_openai
from PIL import Image, ImageStat

from config import (
    TEXT_LLM_MODEL,
    PLANNER_LLM_MODEL,
    PLANNER_REASONING_EFFORT,
    SCENE_PLANNER_MODE,
    SCAN_LLM_MODEL,
    SCAN_REASONING_EFFORT,
    LAYOUT_REVIEW_MODE,
    IMAGE_MODEL,
    IMAGE_SIZE,
    IMAGE_FINAL_SIZE,
    IMAGE_QUALITY,
    OPENAI_TEXT_TIMEOUT_SECONDS,
    OPENAI_IMAGE_TIMEOUT_SECONDS,
    HTTP_DOWNLOAD_TIMEOUT_SECONDS,
    normalize_category,
    get_category_rules,
    build_identity_data,
    resolve_style_hierarchy,
    get_scene_composition_strategy,
)
from prompts import SPLIT_SCENES, AI_SCENE_PLAN, STYLE_BIBLE, BUILD_PROMPT, IMAGE_CLOSING, SCAN_AND_LAYOUT
from storage import image_path as img_path, rel, load_state, save_state

logger = logging.getLogger("graph1.nodes")

_openai_api_key = os.environ.get("OPENAI_API_KEY", "").strip()
if not _openai_api_key:
    raise RuntimeError("OPENAI_API_KEY environment variable is required.")

# Tracing is controlled by LANGSMITH_TRACING (set "false" to disable).
_client = wrap_openai(OpenAI(api_key=_openai_api_key, timeout=OPENAI_TEXT_TIMEOUT_SECONDS))

MAX_SCENES = 12


# ── JSON schemas (structured outputs, strict mode) ────────────────────────────

def _obj(**props) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}

_STR = {"type": "string"}
_STRS = {"type": "array", "items": _STR}
_NUM = {"type": "number"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}

TEXT_DATA_SCHEMA = _obj(
    kicker=_STR, heading=_STR, subheading=_STR, body_lines=_STRS, details=_STRS,
    date=_STR, time=_STR, venue=_STR, footer=_STR,
)
TEXT_BLOCK_SCHEMA = _obj(
    text=_STR, importance=_INT, note=_STR,
)
SCENES_SCHEMA = _obj(scenes={"type": "array", "items": _obj(
    scene_index={"type": "integer"}, scene_role=_STR, scene_purpose=_STR,
    visual_direction=_STR, text_blocks={"type": "array", "items": TEXT_BLOCK_SCHEMA},
)})
CLASSIC_SCENES_SCHEMA = _obj(scenes={"type": "array", "items": _obj(
    scene_index={"type": "integer"}, scene_role=_STR, scene_purpose=_STR,
    visual_direction=_STR, text_data=TEXT_DATA_SCHEMA,
)})
BIBLE_SCHEMA = _obj(
    visual_identity=_STR, art_medium=_STR, rendering_style=_STR,
    colour_palette={"type": "array", "items": _obj(name=_STR, hex=_STR)},
    decorative_motifs=_STRS, textures=_STRS, composition_rules=_STR, typography_space=_STR,
)
SCAN_LAYOUT_SCHEMA = _obj(
    description=_STR,
    motion_candidates={"type": "array", "items": _STR},
    lines={"type": "array", "items": _obj(
        line_index=_INT, zone_id=_STR, size_pct=_NUM, alignment=_STR,
        color=_STR, weight=_INT, uppercase=_BOOL,
    )},
)


# ── LLM helpers ───────────────────────────────────────────────────────────────

def _retry(fn, attempts: int = 3, base_delay: float = 2.0):
    """Retry transient failures with exponential backoff. Bad requests (e.g. policy blocks) are not retried."""
    for i in range(attempts):
        try:
            return fn()
        except BadRequestError:
            raise
        except Exception as exc:
            if i == attempts - 1:
                raise
            delay = base_delay * (2 ** i)
            logger.warning("Attempt %d/%d failed (%s); retrying in %.0fs", i + 1, attempts, exc, delay)
            time.sleep(delay)


def _text_input(prompt: str) -> list:
    return [{"role": "user", "content": [{"type": "input_text", "text": prompt}]}]


def _llm(prompt: str) -> str:
    """Plain text call via the Responses API."""
    def call():
        resp = _client.responses.create(
            model=TEXT_LLM_MODEL, input=_text_input(prompt), timeout=OPENAI_TEXT_TIMEOUT_SECONDS
        )
        return resp.output_text.strip()
    return _retry(call)


def _parse_json(text: str) -> Any:
    """Tolerant JSON parse (fallback path only): strips fences, takes first { .. last }."""
    text = text.strip()
    if text.startswith("```"):
        text = "\n".join(text.split("\n")[1:-1]).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        text = text[start:end + 1]
    return json.loads(text)


def _llm_json(prompt: str, name: str, schema: dict) -> dict:
    """Structured-output call; falls back to prompt-described JSON if the model rejects schemas."""
    def call():
        resp = _client.responses.create(
            model=TEXT_LLM_MODEL,
            input=_text_input(prompt),
            text={"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}},
            timeout=OPENAI_TEXT_TIMEOUT_SECONDS,
        )
        return json.loads(resp.output_text)
    try:
        return _retry(call)
    except BadRequestError as exc:
        logger.warning("Structured output failed for %s (%s); falling back to plain JSON", name, exc)
        raw = _llm(prompt + "\n\nReturn ONLY valid JSON matching this JSON schema:\n" + json.dumps(schema))
        return _parse_json(raw)


def _planner_llm_json(prompt: str, name: str, schema: dict) -> tuple[dict, bool]:
    """
    Planner structured-output call using PLANNER_LLM_MODEL and reasoning effort.
    If the model rejects the reasoning parameter, retries once without it.
    Falls back to plain-text JSON if structured output fails.
    Returns (parsed_dict, reasoning_used).
    """
    reasoning_used = True

    def _call_structured(use_reasoning: bool) -> dict:
        kwargs: dict[str, Any] = {
            "model": PLANNER_LLM_MODEL,
            "input": _text_input(prompt),
            "text": {"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}},
            "timeout": OPENAI_TEXT_TIMEOUT_SECONDS,
        }
        if use_reasoning:
            kwargs["reasoning"] = {"effort": PLANNER_REASONING_EFFORT}
        resp = _client.responses.create(**kwargs)
        usage = getattr(resp, "usage", None)
        details = getattr(usage, "output_tokens_details", None) if usage else None
        reasoning_tokens = getattr(details, "reasoning_tokens", None) if details else None
        logger.info("Planner usage (name=%s, reasoning_tokens=%s)", name, reasoning_tokens)
        return json.loads(resp.output_text)

    def _call_plain(use_reasoning: bool) -> dict:
        plain_prompt = prompt + "\n\nReturn ONLY valid JSON matching this JSON schema:\n" + json.dumps(schema)
        kwargs: dict[str, Any] = {
            "model": PLANNER_LLM_MODEL,
            "input": _text_input(plain_prompt),
            "timeout": OPENAI_TEXT_TIMEOUT_SECONDS,
        }
        if use_reasoning:
            kwargs["reasoning"] = {"effort": PLANNER_REASONING_EFFORT}
        resp = _client.responses.create(**kwargs)
        usage = getattr(resp, "usage", None)
        details = getattr(usage, "output_tokens_details", None) if usage else None
        reasoning_tokens = getattr(details, "reasoning_tokens", None) if details else None
        logger.info("Planner usage (name=%s, reasoning_tokens=%s)", name, reasoning_tokens)
        return _parse_json(resp.output_text.strip())

    try:
        try:
            return _retry(lambda: _call_structured(True)), True
        except BadRequestError as exc:
            if "reasoning" in str(exc).lower():
                logger.info("Planner model %s rejected reasoning parameter (%s); retrying without reasoning", PLANNER_LLM_MODEL, exc)
                reasoning_used = False
                return _retry(lambda: _call_structured(False)), False
            raise
    except Exception as exc:
        logger.warning("Planner structured output failed for %s (%s); falling back to plain JSON", name, exc)
        try:
            return _retry(lambda: _call_plain(reasoning_used)), reasoning_used
        except BadRequestError as exc2:
            if reasoning_used and "reasoning" in str(exc2).lower():
                logger.info("Planner model %s rejected reasoning parameter in plain fallback (%s); retrying without reasoning", PLANNER_LLM_MODEL, exc2)
                return _retry(lambda: _call_plain(False)), False
            raise


def _downscale_image_b64(image_file: Path, target_width: int = 768) -> tuple[str, str]:
    """Downscale image to ~target_width px wide as JPEG base64 to save vision tokens."""
    with Image.open(image_file) as im:
        img = im.convert("RGB")
        if img.width > target_width:
            target_h = max(1, round(img.height * (target_width / float(img.width))))
            img = img.resize((target_width, target_h), Image.Resampling.LANCZOS)
        buf = BytesIO()
        img.save(buf, format="JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode("utf-8"), "image/jpeg"


def _scan_llm_json(prompt: str, image_b64: str, mime: str, schema: dict) -> tuple[dict, bool, bool]:
    """
    Vision + structured-output call for scan_image_scene using SCAN_LLM_MODEL and SCAN_REASONING_EFFORT.
    If the model rejects the reasoning parameter, retries once without it.
    If the call errors, times out, or returns unparseable JSON, retries once before raising.
    Returns (parsed_dict, reasoning_used, retry_used).
    """
    reasoning_used = bool(SCAN_REASONING_EFFORT)

    def _make_call(use_reasoning: bool, structured: bool) -> dict:
        text_part = (
            prompt
            if structured
            else prompt + "\n\nReturn ONLY valid JSON matching this JSON schema:\n" + json.dumps(schema)
        )
        kwargs: dict[str, Any] = {
            "model": SCAN_LLM_MODEL,
            "input": [{
                "role": "user",
                "content": [
                    {"type": "input_text", "text": text_part},
                    {"type": "input_image", "image_url": f"data:{mime};base64,{image_b64}"},
                ],
            }],
            "timeout": OPENAI_TEXT_TIMEOUT_SECONDS,
        }
        if structured:
            kwargs["text"] = {
                "format": {"type": "json_schema", "name": "image_scan_layout", "schema": schema, "strict": True}
            }
        if use_reasoning:
            kwargs["reasoning"] = {"effort": SCAN_REASONING_EFFORT}
        resp = _client.responses.create(**kwargs)
        raw_text = (resp.output_text or "").strip()
        return json.loads(raw_text) if structured else _parse_json(raw_text)

    last_err: Exception | None = None
    for attempt in range(2):
        try:
            try:
                parsed = _make_call(reasoning_used, structured=True)
            except BadRequestError as exc:
                if reasoning_used and "reasoning" in str(exc).lower():
                    logger.info(
                        "Scan model %s rejected reasoning parameter (%s); retrying without reasoning",
                        SCAN_LLM_MODEL, exc,
                    )
                    reasoning_used = False
                    parsed = _make_call(False, structured=True)
                else:
                    logger.warning(
                        "Scan structured output rejected (%s); falling back to plain JSON", exc
                    )
                    try:
                        parsed = _make_call(reasoning_used, structured=False)
                    except BadRequestError as exc2:
                        if reasoning_used and "reasoning" in str(exc2).lower():
                            logger.info(
                                "Scan model %s rejected reasoning parameter in plain fallback (%s); retrying without reasoning",
                                SCAN_LLM_MODEL, exc2,
                            )
                            reasoning_used = False
                            parsed = _make_call(False, structured=False)
                        else:
                            raise
            if not isinstance(parsed, dict) or not isinstance(parsed.get("lines"), list):
                raise ValueError("Scan JSON missing required 'lines' list")
            return parsed, reasoning_used, attempt == 1
        except Exception as exc:
            last_err = exc
            if attempt == 0:
                logger.warning("Scan call attempt 1 failed (%s); retrying once", exc)
    assert last_err is not None
    raise last_err


# ── Image generation ──────────────────────────────────────────────────────────

CONTINUITY_PREFIX = (
    "Use the supplied image as the visual reference. Keep the identical colour palette, lighting, "
    "texture and decorative language, but create a NEW composition for the next scene: "
)


def _decode_image_item(item) -> bytes:
    if getattr(item, "b64_json", None):
        return base64.b64decode(item.b64_json)
    if getattr(item, "url", None):
        import requests
        from urllib.parse import urlparse
        if urlparse(item.url).scheme != "https":
            raise ValueError("Image download URL must use HTTPS.")
        dl = requests.get(item.url, timeout=HTTP_DOWNLOAD_TIMEOUT_SECONDS)
        dl.raise_for_status()
        return dl.content
    raise ValueError(f"Unexpected image response format: {item}")


def _store_image(raw: bytes, out_path: Path) -> str:
    img = Image.open(BytesIO(raw)).resize(IMAGE_FINAL_SIZE, Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_path))
    return str(out_path)


@traceable(name="generate_image", metadata={"model": IMAGE_MODEL})
def _generate_one_image(prompt: str, out_path: Path, prev_path: Path | None = None) -> str:
    """
    Generate one portrait image and save it. Returns the saved path (never base64).
    prev_path: story_mode reference image. Uses images.edit so the model really sees it;
    falls back to plain generation if the edit endpoint rejects the request.
    """
    if prev_path is not None and Path(prev_path).exists():
        try:
            with open(prev_path, "rb") as f:
                resp = _client.images.edit(
                    model=IMAGE_MODEL, image=f, prompt=CONTINUITY_PREFIX + prompt,
                    size=IMAGE_SIZE, quality=IMAGE_QUALITY, timeout=OPENAI_IMAGE_TIMEOUT_SECONDS,
                )
            return _store_image(_decode_image_item(resp.data[0]), out_path)
        except Exception as exc:
            logger.warning("images.edit failed (%s); falling back to text-only continuity", exc)
            prompt = prompt + " Keep the same colour palette, lighting and motifs as the previous scene."

    resp = _client.images.generate(
        model=IMAGE_MODEL, prompt=prompt, size=IMAGE_SIZE, quality=IMAGE_QUALITY,
        timeout=OPENAI_IMAGE_TIMEOUT_SECONDS,
    )
    return _store_image(_decode_image_item(resp.data[0]), out_path)


# ── Small helpers ─────────────────────────────────────────────────────────────

def _num_scenes(inv: dict[str, Any]) -> int:
    """Single source of truth for the scene count."""
    try:
        n = int(inv.get("num_scenes") or 4)
    except (TypeError, ValueError):
        n = 4
    return max(1, min(n, MAX_SCENES))


def _norm(s: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s).lower())


def _digits(s: Any) -> str:
    return re.sub(r"\D", "", str(s))


def _default_role(idx: int, n: int) -> str:
    return "identity" if idx == 0 else ("closing" if idx == n - 1 else "programme")


# ── Motion-ready elements (what Graph 2 can animate later) ────────────────────
# Override per category by adding "motion_elements": [...] to get_category_rules().

DEFAULT_MOTION: dict[str, list[str]] = {
    "wedding":     [],
    "engagement":  [],
    "corporate":   [],
    "conference":  [],
    "birthday":    [],
    "baby":        [],
    "anniversary": [],
    "default":     [],
}


def _motion_elements(category: str, cat_rules: dict, scene_index: int, n: int = 3) -> list[str]:
    pool = list(cat_rules.get("motion_elements") or [])
    if not pool:
        key = next((k for k in DEFAULT_MOTION if k in category.lower()), "default")
        pool = DEFAULT_MOTION[key]
    if not pool:
        return []
    start = scene_index % len(pool)  # rotate so scenes emphasise different elements
    return (pool[start:] + pool[:start])[:n]


# ── Text data & lines conversion ──────────────────────────────────────────────

def build_lines_from_text_data(text_data: dict[str, Any], scene_index: int) -> list[dict[str, str]]:
    """
    Deterministically maps scene text_data to TextLine dicts:
    role: 'kicker' | 'heading' | 'subheading' | 'detail' | 'footer'
    Supports the new schema and the legacy (headline/sublines/note) schema.
    """
    if not isinstance(text_data, dict):
        return []

    lines: list[dict[str, str]] = []

    if isinstance(text_data.get("text_blocks"), list):
        blocks = [b for b in text_data["text_blocks"] if isinstance(b, dict) and str(b.get("text") or "").strip()]
        if not blocks:
            return lines
        _FOOTER_NOTES = ("closing", "rsvp", "blessing", "footer", "sign-off", "signoff")
        for i, b in enumerate(blocks):
            imp = int(b.get("importance", 3))
            note_l = str(b.get("note") or "").strip().lower()
            if any(k in note_l for k in _FOOTER_NOTES):
                role = "footer"
            elif imp >= 5:
                role = "heading"
            elif imp == 4:
                role = "subheading"
            else:
                role = "detail"
            lines.append({"id": f"l-{scene_index}-b-{i}", "role": role, "text": str(b["text"]).strip()})
        return lines

    if "headline" in text_data and "heading" not in text_data:
        headline = str(text_data.get("headline") or "").strip()
        if headline:
            lines.append({"id": f"l-{scene_index}-h", "role": "heading", "text": headline})
        for s_idx, sub in enumerate(text_data.get("sublines") or []):
            sub_str = str(sub).strip()
            if sub_str:
                lines.append({"id": f"l-{scene_index}-s-{s_idx}", "role": "subheading" if s_idx == 0 else "detail", "text": sub_str})
        note = str(text_data.get("note") or "").strip()
        if note:
            lines.append({"id": f"l-{scene_index}-n", "role": "detail", "text": note})
        return lines

    def add(suffix: str, role: str, value: Any):
        v = str(value or "").strip()
        if v:
            lines.append({"id": f"l-{scene_index}-{suffix}", "role": role, "text": v})

    add("kicker", "kicker", text_data.get("kicker"))

    heading_val = str(text_data.get("heading") or "").strip()
    body_list = [str(b or "").strip() for b in (text_data.get("body_lines") or []) if str(b or "").strip()]
    detail_list = [str(d or "").strip() for d in (text_data.get("details") or []) if str(d or "").strip()]

    # Split "Bride & Groom" into separate lines and place "Daughter of..." / "Son of..." under each
    couple_match = re.match(r"^(.+?)\s*&\s*(.+)$", heading_val)
    if couple_match:
        bride_name = couple_match.group(1).strip()
        groom_name = couple_match.group(2).strip()
        daughter_lines = [b for b in body_list if b.lower().startswith("daughter of")]
        son_lines = [b for b in body_list if b.lower().startswith("son of")]
        remaining_body = [b for b in body_list if b not in daughter_lines and b not in son_lines]

        add("heading-bride", "heading", bride_name)
        for i, dl in enumerate(daughter_lines):
            add(f"bride-parents-{i}", "detail", dl)
        add("heading-amp", "subheading", "&")
        add("heading-groom", "heading", groom_name)
        for i, sl in enumerate(son_lines):
            add(f"groom-parents-{i}", "detail", sl)
        add("subheading", "subheading", text_data.get("subheading"))
        for i, body in enumerate(remaining_body):
            add(f"body-{i}", "detail", body)
    else:
        add("heading", "heading", heading_val)
        add("subheading", "subheading", text_data.get("subheading"))
        for i, body in enumerate(body_list):
            add(f"body-{i}", "detail", body)

    for i, detail in enumerate(detail_list):
        add(f"detail-{i}", "detail", detail)

    date_val = str(text_data.get("date") or "").strip()
    time_val = str(text_data.get("time") or "").strip()
    if date_val and time_val:
        add("datetime", "detail", f"{date_val} · {time_val}")
    elif date_val:
        add("date", "detail", date_val)
    elif time_val:
        add("time", "detail", time_val)

    add("venue", "detail", text_data.get("venue"))
    add("footer", "footer", text_data.get("footer"))
    return lines


def _scene_lines(scene: dict[str, Any]) -> list[dict[str, str]]:
    """Deterministic text lines for a scene, adding a fallback heading for non-visual scenes."""
    scene_idx = scene.get("scene_index", 0)
    lines = build_lines_from_text_data(scene.get("text_data") or {}, scene_idx)
    if not lines and not str(scene.get("scene_role", "")).startswith("visual"):
        purpose = scene.get("scene_purpose") or "Celebration"
        lines = [{"id": f"l-{scene_idx}-heading", "role": "heading", "text": purpose}]
    return lines


def build_text_layer(
    scene: dict[str, Any],
    inv_input: dict[str, Any],
    layout_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Builds the frontend TextLayer. Lines are deterministic; placement/colour come from _pick_layout."""
    lines = _scene_lines(scene)

    lp = layout_params or {}
    placement = lp.get("placement") if lp.get("placement") in ("top", "center", "bottom") else "center"
    alignment = lp.get("alignment") if lp.get("alignment") in ("left", "center", "right") else "center"
    x_offset = int(max(-35, min(35, lp.get("xOffset", 0))))
    y_offset = int(max(-40, min(40, lp.get("yOffset", 0))))
    font_size = int(max(14, min(32, lp.get("fontSize", 22))))
    color = str(lp.get("color") or "#FAF6EE")

    legacy = {
        "lines": lines,
        "headingFont": inv_input.get("heading_font") or inv_input.get("headingFont") or "Playfair Display",
        "bodyFont": inv_input.get("body_font") or inv_input.get("bodyFont") or "Cormorant Garamond",
        "fontSize": font_size,
        "color": color,
        "alignment": alignment,
        "placement": placement,
        "xOffset": x_offset,
        "yOffset": y_offset,
        "animation": inv_input.get("text_animation") or inv_input.get("textAnimation") or "Slide-up",
        "sequentialDelayMs": 250,
    }
    from app.render.text_migrate import migrate_text_layer
    return migrate_text_layer(legacy)


# ── Layout in code (replaces the vision-model call) ───────────────────────────

_BANDS = {"top": (0.12, 0.38), "center": (0.34, 0.66), "bottom": (0.62, 0.88)}


def _pick_layout(image_file: Path, lines: list[dict[str, str]]) -> dict[str, Any]:
    """
    Choose the calmest horizontal band (lowest pixel variation) for the text group and a text
    colour with good contrast against that band. Cheap, deterministic, no LLM call.
    """
    img = Image.open(image_file).convert("L")
    img.thumbnail((256, 456))
    w, h = img.size

    best: tuple[float, str, float] | None = None
    for name, (y0, y1) in _BANDS.items():
        stat = ImageStat.Stat(img.crop((int(w * 0.12), int(h * y0), int(w * 0.88), int(h * y1))))
        busy, mean = stat.stddev[0], stat.mean[0]
        score = busy * (0.9 if name == "center" else 1.0)  # slight bias toward centre
        if best is None or score < best[0]:
            best = (score, name, mean)

    _, placement, mean = best  # type: ignore[misc]
    total_chars = sum(len(l["text"]) for l in lines)
    font = 22 if total_chars <= 140 else 20 if total_chars <= 240 else 18
    return {
        "placement": placement,
        "xOffset": 0,
        "yOffset": 0,
        "color": "#FAF6EE" if mean < 135 else "#292524",
        "alignment": "center",
        "fontSize": font,
    }


# ── Node 1: split_scenes ──────────────────────────────────────────────────────

def _build_scene_count_rules(num_scenes: int) -> str:
    if num_scenes == 1:
        return ("- Scene 0 (Complete invitation): identity, hosts, event title, programme, date, time, "
                "venue, address and RSVP, organised into clear text groups.")
    if num_scenes == 2:
        return ("- Scene 0 (Identity + Highlights): hosts/celebrants, event title and key summary.\n"
                "- Scene 1 (Logistics + Closing): date, time, venue, address, RSVP and a warm closing.")
    if num_scenes == 3:
        return ("- Scene 0 (Identity): who/what the invitation is for (names and event title).\n"
                "- Scene 1 (Programme): ceremonies, agenda and highlights.\n"
                "- Scene 2 (Logistics & Closing): date, time, venue, address, RSVP and closing.")
    if num_scenes == 4:
        return ("- Scene 0 (Identity): who/what the invitation is for (names and event title).\n"
                "- Scene 1 (Programme): ceremonies, agenda and highlights.\n"
                "- Scene 2 (Logistics): date, time, venue and address.\n"
                "- Scene 3 (Closing): closing sentiment and RSVP.")
    return (f"- Scene 0 (Identity): who/what the invitation is for (names and event title).\n"
            f"- Scenes 1 to {num_scenes - 3} (Programme): spread ceremonies, agenda items, speakers "
            f"or sections across separate scenes; use visual_interlude scenes if content runs out.\n"
            f"- Scene {num_scenes - 2} (Logistics): date, time, venue and address.\n"
            f"- Scene {num_scenes - 1} (Closing): closing sentiment and RSVP.")


def _supplied(inv: dict[str, Any], key: str) -> list[str]:
    out = []
    for e in inv.get("events") or []:
        if isinstance(e, dict) and str(e.get(key) or "").strip():
            out.append(str(e[key]).strip())
    return out


def _reconcile(value: str, supplied: list[str], keep_partial: bool = False) -> str:
    """
    Map an LLM-written fact back to a supplied one instead of deleting it.
    Returns "" only if the value cannot be tied to anything supplied.
    """
    v = value.strip()
    if not v:
        return ""
    if not supplied:
        logger.warning("Dropping value with no supplied source: %r", v)
        return ""
    nv = _norm(v)
    for s in supplied:
        ns = _norm(s)
        if nv == ns:
            return s
        if len(nv) >= 3 and ns and (nv in ns or ns in nv):
            return v if keep_partial else s
        if _digits(v) and sorted(_digits(v)) == sorted(_digits(s)):  # same date/time, reformatted
            return s
    if len(supplied) == 1:
        logger.info("Replacing %r with the only supplied value %r", v, supplied[0])
        return supplied[0]
    logger.warning("Dropping unmatched value: %r", v)
    return ""


def _flatten_td(td: dict[str, Any]) -> str:
    parts = [td["kicker"], td["heading"], td["subheading"], td["date"], td["time"], td["venue"],
             td["footer"], *td["body_lines"], *td["details"]]
    return " ".join(p for p in parts if p)


def _validate_and_sanitize_scenes(raw_scenes: list[dict[str, Any]], num_scenes: int, inv: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Enforces exact scene count and 0-based indexing, deterministic identity in scene 0,
    fact reconciliation, and a completeness check (no supplied date/time/venue is lost).
    """
    category = normalize_category(inv.get("invitation_type"))
    identity = build_identity_data(category, inv)
    dates, times, venues = _supplied(inv, "date"), _supplied(inv, "time"), _supplied(inv, "venue")
    inv_blob = json.dumps(inv, default=str).lower()

    scenes: list[dict[str, Any]] = []
    for idx in range(num_scenes):
        raw = raw_scenes[idx] if idx < len(raw_scenes) and isinstance(raw_scenes[idx], dict) else {}
        sc = dict(raw)
        sc["scene_index"] = idx
        sc["scene_role"] = str(sc.get("scene_role") or _default_role(idx, num_scenes)).strip().lower()
        sc["scene_purpose"] = sc.get("scene_purpose") or f"Scene {idx + 1}"
        sc["visual_direction"] = sc.get("visual_direction") or "Luxury stationery backdrop with gentle negative space"

        td = sc.get("text_data") if isinstance(sc.get("text_data"), dict) else {}
        s = lambda k: str(td.get(k) or "").strip()  # noqa: E731
        clean = {
            "kicker": s("kicker"), "heading": s("heading"), "subheading": s("subheading"),
            "body_lines": [str(b).strip() for b in td.get("body_lines") or [] if str(b).strip()],
            "details": [str(d).strip() for d in td.get("details") or [] if str(d).strip()],
            "date": s("date"), "time": s("time"), "venue": s("venue"), "footer": s("footer"),
        }

        if idx == 0:  # identity comes from code, never from the LLM
            if identity.get("heading"):
                clean["heading"] = identity["heading"]
            if identity.get("subheading") and not clean["subheading"]:
                clean["subheading"] = identity["subheading"]
            if identity.get("kicker") and not clean["kicker"]:
                clean["kicker"] = identity["kicker"]

        clean["date"] = _reconcile(clean["date"], dates)
        clean["time"] = _reconcile(clean["time"], times)
        clean["venue"] = _reconcile(clean["venue"], venues, keep_partial=True)

        if "rsvp" in clean["footer"].lower() and "rsvp" not in inv_blob:
            clean["footer"] = "Warmly requesting your presence"

        sc["text_data"] = clean
        scenes.append(sc)

    # Completeness: any supplied date/time/venue not shown anywhere is added to the logistics scene.
    blob = _norm(" ".join(_flatten_td(sc["text_data"]) for sc in scenes))
    target = next((sc for sc in scenes if any(k in sc["scene_role"] for k in ("logistic", "venue", "date"))), scenes[-1])
    for value, prefix_only in [(v, False) for v in dates + times] + [(v, True) for v in venues]:
        n = _norm(value)
        if n and (n[:12] if prefix_only else n) not in blob:
            logger.warning("Re-adding dropped fact to scene %s: %r", target["scene_index"], value)
            target["text_data"]["details"].append(value)
            blob += n

    return scenes


def _light_validate_scenes_ai(raw_scenes: Any, num_scenes: int) -> tuple[list[dict[str, Any]], bool]:
    """
    Structural validation only for AI scene planner output:
    - exact scene count
    - scene_index 0..N-1
    - fill missing required fields with plain defaults without overwriting or dropping AI text
    Returns (scenes, count_ok).
    """
    if not isinstance(raw_scenes, list) or len(raw_scenes) != num_scenes:
        return [], False

    scenes: list[dict[str, Any]] = []
    for idx in range(num_scenes):
        raw = raw_scenes[idx] if isinstance(raw_scenes[idx], dict) else {}
        sc = dict(raw)
        sc["scene_index"] = idx
        sc["scene_role"] = str(sc.get("scene_role") or _default_role(idx, num_scenes)).strip().lower()
        sc["scene_purpose"] = sc.get("scene_purpose") or f"Scene {idx + 1}"
        sc["visual_direction"] = sc.get("visual_direction") or "Luxury stationery backdrop with gentle negative space"

        raw_blocks = sc.get("text_blocks") if isinstance(sc.get("text_blocks"), list) else []
        clean_blocks: list[dict[str, Any]] = []
        for blk in raw_blocks:
            if not isinstance(blk, dict):
                continue
            txt = str(blk.get("text") or "").strip()
            if not txt:
                continue
            try:
                imp = int(blk.get("importance", 3))
            except (TypeError, ValueError):
                imp = 3
            imp = max(1, min(5, imp))
            note = str(blk.get("note") or "").strip()
            clean_blocks.append({"text": txt, "importance": imp, "note": note})

        heading = ""
        subheading = ""
        details: list[str] = []
        footer = ""
        if clean_blocks:
            min_imp = min(b["importance"] for b in clean_blocks)
            last_min_idx = max(i for i, b in enumerate(clean_blocks) if b["importance"] == min_imp)
            for i, b in enumerate(clean_blocks):
                if i == last_min_idx and (len(clean_blocks) > 1 or b["importance"] < 5):
                    footer = b["text"]
                elif b["importance"] >= 5 and not heading:
                    heading = b["text"]
                elif b["importance"] == 4 and not subheading:
                    subheading = b["text"]
                else:
                    details.append(b["text"])

        sc["text_blocks"] = clean_blocks
        sc["text_data"] = {
            "text_blocks": clean_blocks,
            "kicker": "",
            "heading": heading,
            "subheading": subheading,
            "body_lines": [],
            "details": details,
            "date": "",
            "time": "",
            "venue": "",
            "footer": footer,
        }
        scenes.append(sc)

    return scenes, True


def _load_invite_examples(category: str, num_scenes: int) -> str:
    examples_dir = Path(__file__).resolve().parent.parent / "invite_examples"
    for candidate in (examples_dir / f"{category}_{num_scenes}pages.md", examples_dir / f"{category}.md"):
        if candidate.is_file():
            content = candidate.read_text(encoding="utf-8").strip()
            if content:
                return (
                    "Real invitation examples: learn the structure, tone and wording; "
                    "adapt names, functions and language to this customer; do not copy blindly.\n\n"
                    f"{content}\n\n"
                )
    return ""


def plan_scenes_ai(state: dict) -> dict:
    inv = state["input"]
    num_scenes = _num_scenes(inv)
    category = normalize_category(inv.get("invitation_type"))
    prompt = AI_SCENE_PLAN.format(
        num_scenes=num_scenes,
        max_scene_index=num_scenes - 1,
        examples_block=_load_invite_examples(category, num_scenes),
        invitation_json=json.dumps(inv, indent=2, default=str),
    )

    reasoning_used = False
    retry_used = False
    scenes: list[dict[str, Any]] = []
    count_ok = False
    last_err: Exception | None = None

    for attempt in range(2):
        if attempt == 1:
            retry_used = True
        try:
            res, reasoning_used = _planner_llm_json(prompt, "scene_plan", SCENES_SCHEMA)
            raw_scenes = res.get("scenes") if isinstance(res, dict) else None
            scenes, count_ok = _light_validate_scenes_ai(raw_scenes, num_scenes)
            if count_ok:
                last_err = None
                break
            last_err = ValueError(f"Expected {num_scenes} scenes, got {len(raw_scenes) if isinstance(raw_scenes, list) else type(raw_scenes).__name__}")
        except Exception as exc:
            print(f"PLANNER_EXCEPTION: {type(exc).__name__}: {exc}", flush=True)
            last_err = exc

    if not count_ok:
        logger.warning(
            "AI scene planner failed (%s); falling back to classic split_scenes (model=%s, reasoning_used=%s, retry_used=%s, fallback_used=True)",
            last_err, PLANNER_LLM_MODEL, reasoning_used, retry_used,
        )
        if STRICT_TEST_MODE:
            raise RuntimeError(f"AI scene planner failed: {last_err}") from last_err
        res = _split_scenes_classic(state)
        res["_planner_status"] = f"classic (fallback: {last_err})"
        return res

    logger.info(
        "AI scene planner succeeded (model=%s, reasoning_used=%s, retry_used=%s, fallback_used=False)",
        PLANNER_LLM_MODEL, reasoning_used, retry_used,
    )
    st = load_state(state["invitation_id"])
    st["scenes"] = scenes
    save_state(state["invitation_id"], st)
    return {"scenes": scenes, "_planner_status": "ai"}


def _split_scenes_classic(state: dict) -> dict:
    inv = state["input"]
    category = normalize_category(inv.get("invitation_type"))
    cat_rules = get_category_rules(category)
    num_scenes = _num_scenes(inv)

    cat_rules_text = (
        f"- Category: {cat_rules.get('label', category.title())}\n"
        f"- Identity scene: {cat_rules.get('s1_identity', '')}\n"
        f"- Programme scenes: {cat_rules.get('s2_programme', '')}\n"
        f"- Logistics scene: {cat_rules.get('s3_logistics', '')}\n"
        f"- Closing scene: {cat_rules.get('s4_closing', '')}"
    )

    prompt = SPLIT_SCENES.format(
        num_scenes=num_scenes,
        max_scene_index=num_scenes - 1,
        category_label=cat_rules.get("label", category.title()),
        category_rules_text=cat_rules_text,
        scene_count_rules=_build_scene_count_rules(num_scenes),
        invitation_json=json.dumps(inv, indent=2, default=str),
    )

    try:
        raw_scenes = _llm_json(prompt, "classic_scene_plan", CLASSIC_SCENES_SCHEMA).get("scenes", [])
    except Exception as exc:
        print(f"PLANNER_CLASSIC_EXCEPTION: {type(exc).__name__}: {exc}", flush=True)
        logger.exception("Classic scene planning failed; aborting stage 1 instead of generating an empty invitation")
        raise RuntimeError(f"Classic scene planning failed: {type(exc).__name__}") from exc

    scenes = _validate_and_sanitize_scenes(raw_scenes, num_scenes, inv)

    st = load_state(state["invitation_id"])
    st["scenes"] = scenes
    save_state(state["invitation_id"], st)
    return {"scenes": scenes, "_planner_status": "classic (mode is classic)"}


def split_scenes(state: dict) -> dict:
    if SCENE_PLANNER_MODE == "ai":
        return plan_scenes_ai(state)
    return _split_scenes_classic(state)


# ── Node 2: style_bible ───────────────────────────────────────────────────────

def style_bible(state: dict) -> dict:
    inv = state["input"]
    category = normalize_category(inv.get("invitation_type"))
    cat_rules = get_category_rules(category)
    resolved = resolve_style_hierarchy(category, inv)

    photorealism_instruction = (
        "PHOTOREALISM IS EXPLICITLY REQUESTED: create photographic-level realism in the artwork."
        if resolved["photorealism"]
        else "NO PHOTOREALISM: illustrated or designed stationery artwork, not a photograph of a card or room."
    )

    da = inv.get("design_answers") or {}
    da_parts = []
    if da.get("artStyle"):
        da_parts.append(f"Art style: {da['artStyle']}")
    if da.get("feeling"):
        da_parts.append(f"Feeling/mood: {da['feeling']}")
    if da.get("personalTouch"):
        da_parts.append(f"Personal touch element: {da['personalTouch']}")
    design_answers_note = "; ".join(da_parts) if da_parts else "None specified"

    prompt = STYLE_BIBLE.format(
        category_label=cat_rules.get("label", category.title()),
        resolved_art_medium=resolved["art_medium"],
        resolved_rendering_style=resolved["rendering_style"],
        resolved_motifs=", ".join(resolved["decorative_motifs"]),
        resolved_textures=", ".join(resolved["textures"]),
        resolved_typography_space=resolved["typography_space"],
        user_vision=resolved["user_vision"],
        design_answers_note=design_answers_note,
        photorealism_instruction=photorealism_instruction,
        invitation_json=json.dumps(inv, indent=2, default=str),
    )

    try:
        bible = _llm_json(prompt, "style_bible", BIBLE_SCHEMA)
    except Exception as exc:
        logger.warning("style_bible failed (%s); using resolved defaults", exc)
        bible = {}

    bible["category"] = category
    bible["photorealism"] = resolved["photorealism"]
    bible.setdefault("decorative_motifs", resolved["decorative_motifs"])
    bible.setdefault("textures", resolved["textures"])
    for key, fallback in (("art_medium", resolved["art_medium"]),
                          ("rendering_style", resolved["rendering_style"]),
                          ("typography_space", resolved["typography_space"])):
        if not bible.get(key):
            bible[key] = fallback

    st = load_state(state["invitation_id"])
    st["style_bible"] = bible
    save_state(state["invitation_id"], st)
    return {"style_bible": bible}


# ── Node 3: build_prompt_scene (parallel worker, called via Send) ─────────────

def _build_image_prompt(scene: dict[str, Any], inv: dict[str, Any], bible: dict[str, Any], all_scenes: list[dict[str, Any]] | None = None) -> tuple[str, list[str]]:
    """LLM writes the scene description; code appends the fixed closing. Returns (prompt, motion_elements)."""
    category = normalize_category(inv.get("invitation_type"))
    cat_rules = get_category_rules(category)
    idx = scene.get("scene_index", 0)
    role = str(scene.get("scene_role") or _default_role(idx, _num_scenes(inv))).strip().lower()
    motion = _motion_elements(category, cat_rules, idx)

    palette = ", ".join(
        f"{c.get('name', 'tone')} ({c.get('hex', '#C9A84C')})"
        for c in (bible.get("colour_palette") or []) if isinstance(c, dict)
    ) or "champagne gold, ivory, soft slate"
    typography_note = bible.get("typography_space") or "Leave one calm, low-detail area for text overlay, placed wherever suits the composition."

    da = inv.get("design_answers") or {}
    da_lines = []
    if da.get("artStyle"):
        da_lines.append(f"- Chosen Art Style (make this unmistakable in the artwork): {da['artStyle']}")
    if da.get("feeling"):
        da_lines.append(f"- Desired Feeling / Mood & Colors: {da['feeling']}")
    if da.get("personalTouch"):
        da_lines.append(f"- Personal Touch (include as a visible element where it fits): {da['personalTouch']}")
    design_answers_block = ("\nUSER PREFERENCES:\n" + "\n".join(da_lines) + "\n") if da_lines else ""

    other_scenes_block = ""
    if all_scenes and len(all_scenes) > 1:
        summaries = [
            f"Scene {s.get('scene_index', i) + 1}: {str(s.get('visual_direction') or '').strip()[:120]}"
            for i, s in enumerate(all_scenes)
        ]
        other_scenes_block = (
            "\nOTHER SCENES IN THIS INVITATION:\n"
            + "\n".join(f"- {line}" for line in summaries)
            + "\nOther scenes in this invitation look like this; make this scene's composition and subject clearly different from them while keeping the shared palette and mood.\n"
        )

    llm_prompt = BUILD_PROMPT.format(
        scene_number=idx + 1,
        num_scenes=_num_scenes(inv),
        scene_role=role.replace("_", " ").title(),
        category_label=cat_rules.get("label", category.title()),
        style_bible_art_medium=bible.get("art_medium", "2D illustration or painting"),
        style_bible_rendering_style=bible.get("rendering_style", "expressive, cohesive visual style"),
        style_bible_palette=palette,
        style_bible_motifs=", ".join(bible.get("decorative_motifs") or []) or "occasion-appropriate visual details",
        style_bible_textures=", ".join(bible.get("textures") or []) or "tactile artistic surface",
        style_bible_identity=bible.get("visual_identity", "a full-page illustrated scene for a wedding/event invitation"),
        scene_purpose=scene.get("scene_purpose") or f"Scene {idx + 1}",
        scene_composition_strategy=get_scene_composition_strategy(role),
        visual_direction=scene.get("visual_direction") or "stationery background artwork",
        design_answers_block=design_answers_block,
        other_scenes_block=other_scenes_block,
        motion_elements=", ".join(motion),
        typography_space_note=typography_note,
    )
    body = _llm(llm_prompt).strip().strip('"')
    return f"{body} {IMAGE_CLOSING} Leave this area clear for typography: {typography_note}", motion


def build_prompt_scene(state: dict) -> dict:
    """Builds the image prompt for one scene. Runs in parallel via Send."""
    scene, inv, bible = state["_current_scene"], state["input"], state.get("style_bible") or {}
    image_prompt, motion = _build_image_prompt(scene, inv, bible, all_scenes=state.get("all_scenes"))
    return {"_prompt_results": [{
        "scene_index": scene["scene_index"],
        "image_prompt": image_prompt,
        "motion_elements": motion,
    }]}


def collect_prompts(state: dict) -> dict:
    by_idx = {r["scene_index"]: r for r in state["_prompt_results"]}  # later results win on re-runs
    updated = [
        {**sc,
         "image_prompt": by_idx.get(sc["scene_index"], {}).get("image_prompt", ""),
         "motion_elements": by_idx.get(sc["scene_index"], {}).get("motion_elements", [])}
        for sc in state["scenes"]
    ]
    st = load_state(state["invitation_id"])
    st["scenes"] = updated
    save_state(state["invitation_id"], st)
    return {"scenes": updated}


# ── Node 4: image generation (fan-out, or sequential for story_mode) ──────────

def _image_result(idx: int, path: str | None, error: str | None) -> dict:
    return {"scene_index": idx, "image_path": path, "error": error}


def generate_image_scene(state: dict) -> dict:
    """One scene, one image, retried independently. A failure is recorded, not raised."""
    scene, inv_id = state["_current_scene"], state["invitation_id"]
    idx = scene["scene_index"]
    out = img_path(inv_id, idx)
    try:
        _retry(lambda: _generate_one_image(scene["image_prompt"], out))
        return {"_image_results": [_image_result(idx, rel(out), None)]}
    except Exception as exc:
        logger.error("Image generation failed for scene %s: %s", idx, exc)
        return {"_image_results": [_image_result(idx, None, str(exc))]}


def generate_images_sequential(state: dict) -> dict:
    """story_mode: each scene sees the previous successful image as a reference."""
    inv_id = state["invitation_id"]
    results, prev = [], None
    for scene in sorted(state["scenes"], key=lambda s: s["scene_index"]):
        idx = scene["scene_index"]
        out = img_path(inv_id, idx)
        try:
            _retry(lambda: _generate_one_image(scene["image_prompt"], out, prev))
            results.append(_image_result(idx, rel(out), None))
            prev = out
        except Exception as exc:
            logger.error("Image generation failed for scene %s: %s", idx, exc)
            results.append(_image_result(idx, None, str(exc)))
    return {"_image_results": results}


def collect_images(state: dict) -> dict:
    by_idx = {r["scene_index"]: r for r in state["_image_results"]}
    updated = []
    for sc in sorted(state["scenes"], key=lambda s: s["scene_index"]):
        r = by_idx.get(sc["scene_index"], {})
        updated.append({**sc, "image_path": r.get("image_path"), "image_error": r.get("error")})

    failed = [s["scene_index"] for s in updated if not s["image_path"]]
    if failed:
        logger.error("Scenes without an image: %s (use regenerate_image to retry them)", failed)
    if len(failed) == len(updated):
        raise RuntimeError("Image generation failed for every scene.")

    st = load_state(state["invitation_id"])
    st["scenes"] = updated
    save_state(state["invitation_id"], st)
    return {"scenes": updated}


_ROLE_SIZE_DEFAULTS: dict[str, float] = {
    "kicker": 3.0,
    "heading": 7.0,
    "title": 7.0,
    "subheading": 4.5,
    "detail": 3.6,
    "footer": 3.0,
}

_ROLE_SPACING_DEFAULTS: dict[str, tuple[float, float]] = {
    "kicker": (1.2, 0.16),
    "heading": (1.16, 0.0),
    "title": (1.16, 0.0),
    "subheading": (1.32, 0.0),
    "footer": (1.2, 0.06),
    "detail": (1.4, 0.0),
}

_REGION_BUSY_RATIO = 1.6
_MIN_SHRINK_SIZE_PCT = 2.8


def _normalize_hex_color(value: Any, fallback: str) -> str:
    raw = str(value or "").strip()
    if raw and not raw.startswith("#"):
        raw = f"#{raw}"
    if re.fullmatch(r"#[0-9a-fA-F]{6}", raw):
        return raw.upper()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", raw):
        return ("#" + "".join(ch * 2 for ch in raw[1:])).upper()
    return fallback


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    r, g, b = (max(0, min(255, round(c))) for c in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def _relative_luminance(rgb: tuple[float, float, float]) -> float:
    def _lin(c: float) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def _wcag_contrast(c1: tuple[float, float, float], c2: tuple[float, float, float]) -> float:
    l1 = _relative_luminance(c1)
    l2 = _relative_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _zone_allowed_colors(mean_rgb: tuple[float, float, float]) -> list[str]:
    """Return 2-3 WCAG >= 4.5 text colours (light, rich dark, warm accent) against mean_rgb. Never pure black."""
    light_candidates = ["#FAF6EE", "#FFF8E7", "#F5EFE6"]
    dark_candidates = ["#5C1626", "#1B2A4A", "#3B2314", "#2D3A2E", "#4A1E3A"]
    accent_candidates = ["#8B2635", "#B8860B", "#9A5B13", "#6B1D2F", "#1E4D5C", "#D4AF37"]

    allowed: list[str] = []
    for cand in light_candidates:
        if _wcag_contrast(mean_rgb, _hex_to_rgb(cand)) >= 4.5:
            allowed.append(cand)
            break
    for cand in dark_candidates:
        if _wcag_contrast(mean_rgb, _hex_to_rgb(cand)) >= 4.5:
            allowed.append(cand)
            break
    for cand in accent_candidates:
        if _wcag_contrast(mean_rgb, _hex_to_rgb(cand)) >= 4.5:
            allowed.append(cand)
            break

    if not allowed:
        lum = _relative_luminance(mean_rgb)
        allowed.append("#5C1626" if lum > 0.179 else "#FAF6EE")
    return allowed


def _enforce_zone_color(requested_hex: str | None, mean_rgb: tuple[float, float, float], allowed_colors: list[str]) -> str:
    """Return requested_hex if valid and WCAG >= 4.5; otherwise swap to nearest allowed colour."""
    norm = _normalize_hex_color(requested_hex, "")
    if norm and _wcag_contrast(mean_rgb, _hex_to_rgb(norm)) >= 4.5:
        return norm
    if not norm:
        return allowed_colors[0]
    req_rgb = _hex_to_rgb(norm)
    return min(
        allowed_colors,
        key=lambda c: sum((a - b) ** 2 for a, b in zip(req_rgb, _hex_to_rgb(c))),
    )


def _maximal_rectangle_on_mask(mask: list[list[bool]]) -> tuple[int, int, int, int] | None:
    """Find largest axis-aligned True rectangle (x0, y0, w, h) in a 2D boolean grid."""
    if not mask or not mask[0]:
        return None
    rows = len(mask)
    cols = len(mask[0])
    heights = [0] * cols
    best_area = 0
    best_rect: tuple[int, int, int, int] | None = None

    for r in range(rows):
        row = mask[r]
        for c in range(cols):
            heights[c] = heights[c] + 1 if row[c] else 0
        stack: list[int] = []
        for c in range(cols + 1):
            cur_h = heights[c] if c < cols else 0
            while stack and heights[stack[-1]] > cur_h:
                h = heights[stack.pop()]
                left = stack[-1] + 1 if stack else 0
                w = c - left
                area = w * h
                if area > best_area:
                    best_area = area
                    best_rect = (left, r - h + 1, w, h)
            stack.append(c)
    return best_rect


def find_calm_zones(image_path: Path | str, n: int = 3) -> list[dict[str, Any]]:
    """
    Downscale image to ~200px wide, compute busyness (local gradient + local variance),
    and find up to n non-overlapping calm rectangles inside the 7..93% safe area.
    """
    import numpy as np

    with Image.open(image_path) as im:
        rgb_im = im.convert("RGB")
        orig_w, orig_h = rgb_im.size
        target_w = 200
        target_h = max(20, round(orig_h * (target_w / max(1, orig_w))))
        small_rgb = rgb_im.resize((target_w, target_h), Image.Resampling.BILINEAR)
        small_gray = small_rgb.convert("L")

    gray = np.asarray(small_gray, dtype=np.float32)
    rgb_arr = np.asarray(small_rgb, dtype=np.float32)

    gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
    grad = gx + gy

    # Local 5x5 variance via integral image
    pad = np.pad(gray, 2, mode="edge")
    pad_sq = pad * pad
    csum = np.pad(pad, ((1, 0), (1, 0)), mode="constant").cumsum(axis=0).cumsum(axis=1)
    csum_sq = np.pad(pad_sq, ((1, 0), (1, 0)), mode="constant").cumsum(axis=0).cumsum(axis=1)
    k = 5
    win_sum = csum[k:, k:] - csum[:-k, k:] - csum[k:, :-k] + csum[:-k, :-k]
    win_sq = csum_sq[k:, k:] - csum_sq[:-k, k:] - csum_sq[k:, :-k] + csum_sq[:-k, :-k]
    local_var = np.maximum(0.0, (win_sq / (k * k)) - (win_sum / (k * k)) ** 2)

    busyness = grad + np.sqrt(local_var)

    sx0 = max(0, int(round(target_w * 0.07)))
    sx1 = min(target_w, int(round(target_w * 0.93)))
    sy0 = max(0, int(round(target_h * 0.07)))
    sy1 = min(target_h, int(round(target_h * 0.93)))
    if sx1 <= sx0 or sy1 <= sy0:
        return []

    safe_busy = busyness[sy0:sy1, sx0:sx1]
    rel_thresh = max(float(np.percentile(safe_busy, 40)), float(np.min(safe_busy)) * 2.0, 6.0)
    calm_safe = safe_busy <= rel_thresh

    sw = sx1 - sx0
    sh = sy1 - sy0
    min_sizes = [(0.30, 0.15), (0.20, 0.10), (0.15, 0.07)]

    zones: list[dict[str, Any]] = []
    for min_w_pct, min_h_pct in min_sizes:
        mask = calm_safe.tolist()
        zones = []
        min_w_px = max(2, int(round(target_w * min_w_pct)))
        min_h_px = max(2, int(round(target_h * min_h_pct)))

        for idx in range(n):
            rect = _maximal_rectangle_on_mask(mask)
            if rect is None:
                break
            rx, ry, rw, rh = rect
            if rw < min_w_px or rh < min_h_px:
                break

            gx0, gy0 = sx0 + rx, sy0 + ry
            gx1, gy1 = gx0 + rw, gy0 + rh
            mean_rgb_arr = rgb_arr[gy0:gy1, gx0:gx1].mean(axis=(0, 1))
            mean_rgb = (float(mean_rgb_arr[0]), float(mean_rgb_arr[1]), float(mean_rgb_arr[2]))
            mean_lum = round(_relative_luminance(mean_rgb), 4)
            mean_busy = round(float(busyness[gy0:gy1, gx0:gx1].mean()), 2)
            mean_hex = _rgb_to_hex(mean_rgb)
            allowed = _zone_allowed_colors(mean_rgb)

            zones.append({
                "id": chr(ord("A") + idx),
                "x": round((gx0 / target_w) * 100.0, 2),
                "y": round((gy0 / target_h) * 100.0, 2),
                "w": round((rw / target_w) * 100.0, 2),
                "h": round((rh / target_h) * 100.0, 2),
                "mean_color": mean_hex,
                "mean_rgb": mean_rgb,
                "mean_luminance": mean_lum,
                "busyness": mean_busy,
                "allowed_colors": allowed,
            })

            for r_i in range(ry, min(sh, ry + rh)):
                for c_i in range(rx, min(sw, rx + rw)):
                    mask[r_i][c_i] = False

        if zones:
            break

    zones.sort(key=lambda z: (z["y"], z["x"]))
    for idx, z in enumerate(zones):
        z["id"] = chr(ord("A") + idx)
    return zones


def _draw_zones_b64(image_path: Path, zones: list[dict[str, Any]], target_width: int = 768) -> tuple[str, str]:
    """Downscale image to JPEG with labelled coloured boxes A, B, C drawn for the vision model."""
    import io
    from PIL import ImageDraw

    box_colors = {"A": "#00E5FF", "B": "#FFEA00", "C": "#FF4081"}
    with Image.open(image_path) as im:
        img = im.convert("RGB")
        w, h = img.size
        if w > target_width:
            img = img.resize((target_width, max(1, round(h * (target_width / w)))), Image.Resampling.LANCZOS)
        w, h = img.size
        draw = ImageDraw.Draw(img)
        for z in zones:
            color = box_colors.get(z["id"], "#00E5FF")
            x0 = round(w * z["x"] / 100.0)
            y0 = round(h * z["y"] / 100.0)
            x1 = round(w * (z["x"] + z["w"]) / 100.0)
            y1 = round(h * (z["y"] + z["h"]) / 100.0)
            draw.rectangle([x0, y0, x1, y1], outline=color, width=4)
            draw.rectangle([x0, y0, x0 + 28, y0 + 24], fill=color)
            draw.text((x0 + 8, y0 + 5), z["id"], fill="#000000")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode("utf-8"), "image/jpeg"


def _filter_usable_regions(image_file: Path, raw_regions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep scan regions whose pixel stddev is not much busier than the calmest band."""
    if not raw_regions:
        return []

    img = Image.open(image_file).convert("L")
    img.thumbnail((256, 456))
    w, h = img.size

    band_stddevs = [
        ImageStat.Stat(img.crop((int(w * 0.12), int(h * y0), int(w * 0.88), int(h * y1)))).stddev[0]
        for y0, y1 in _BANDS.values()
    ]
    calmest_stddev = min(band_stddevs)
    busy_limit = max(calmest_stddev * _REGION_BUSY_RATIO, 8.0)

    usable: list[dict[str, Any]] = []
    for idx, r in enumerate(raw_regions):
        if not isinstance(r, dict):
            continue
        try:
            rx = max(0.0, min(100.0, float(r.get("x", 0))))
            ry = max(0.0, min(100.0, float(r.get("y", 0))))
            rw = max(0.0, min(100.0 - rx, float(r.get("w", 0))))
            rh = max(0.0, min(100.0 - ry, float(r.get("h", 0))))
        except (TypeError, ValueError):
            continue
        if rw < 15.0 or rh < 5.0:
            continue

        x0 = max(0, min(w - 1, int(w * rx / 100.0)))
        y0 = max(0, min(h - 1, int(h * ry / 100.0)))
        x1 = max(x0 + 1, min(w, int(w * (rx + rw) / 100.0)))
        y1 = max(y0 + 1, min(h, int(h * (ry + rh) / 100.0)))
        stddev = ImageStat.Stat(img.crop((x0, y0, x1, y1))).stddev[0]

        rid = str(r.get("id") or f"r{idx + 1}")
        if stddev > busy_limit:
            logger.info(
                "Ignoring busy scan region %s (stddev=%.1f > limit=%.1f, calmest_band=%.1f)",
                rid, stddev, busy_limit, calmest_stddev,
            )
            continue

        bg = str(r.get("background") or "").strip().lower()
        bg = "light" if bg == "light" else "dark"
        default_fg = "#292524" if bg == "light" else "#FAF6EE"
        usable.append({
            "id": rid,
            "x": rx,
            "y": ry,
            "w": rw,
            "h": rh,
            "background": bg,
            "text_color": _normalize_hex_color(r.get("text_color"), default_fg),
            "stddev": round(stddev, 2),
        })
    return usable


def _measure_element_height_pct(
    text: str,
    font_family: str,
    size_pct: float,
    bold: bool,
    alignment: str,
    box_x: float,
    box_width: float,
    line_spacing: float,
    letter_spacing: float,
    uppercase: bool,
    line_id: str,
    color: str,
) -> float:
    from app.render.schema import TextLayer as RenderTextLayer
    from app.render.text_layer import measure_layer_height
    from app.render.text_migrate import REF_CANVAS

    render_px = max(6, round((size_pct / 100.0) * REF_CANVAS.width))
    rt = RenderTextLayer(
        id=line_id,
        text=text,
        font=font_family,
        size=render_px,
        color=color,
        bold=bold,
        align=alignment,  # type: ignore[arg-type]
        x=box_x / 100.0,
        y=0.5,
        max_width=box_width / 100.0,
        line_spacing=line_spacing,
        letter_spacing=letter_spacing,
        uppercase=uppercase,
    )
    try:
        return (measure_layer_height(rt, REF_CANVAS) / float(REF_CANVAS.height)) * 100.0
    except Exception:
        return (render_px * line_spacing / float(REF_CANVAS.height)) * 100.0


_ROLE_IMPORTANCE = {"heading": 3, "title": 3, "subheading": 2, "kicker": 1, "detail": 1}


def _fit_and_build_region_elements(
    region: dict[str, Any],
    entries: list[dict[str, Any]],
    heading_font: str,
    body_font: str,
    scene_idx: int,
    overflow_out: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Stack lines top-to-bottom inside a region, shrinking font sizes if needed to fit."""
    from app.render.text_migrate import (
        LINE_GAP_PX,
        REF_CANVAS,
        SAFE_MAX_PCT,
        SAFE_MIN_PCT,
        _clamp_safe,
    )

    left = max(SAFE_MIN_PCT, region["x"])
    right = min(SAFE_MAX_PCT, region["x"] + region["w"])
    if right - left < 45.0:
        cx = max(SAFE_MIN_PCT + 22.5, min(SAFE_MAX_PCT - 22.5, region["x"] + region["w"] / 2.0))
        left = max(SAFE_MIN_PCT, cx - 22.5)
        right = min(SAFE_MAX_PCT, cx + 22.5)

    box_width = round(right - left, 3)
    box_x = round((left + right) / 2.0, 3)

    reg_top = max(SAFE_MIN_PCT, region["y"])
    reg_bottom = min(SAFE_MAX_PCT, region["y"] + region["h"])
    reg_height = max(0.0, reg_bottom - reg_top)

    gap_pct = max(1.8, (LINE_GAP_PX / float(REF_CANVAS.height)) * 100.0)

    items: list[dict[str, Any]] = []
    for entry in entries:
        role = entry["role"]
        font_family = heading_font if role in ("heading", "title") else body_font
        line_spacing, letter_spacing = _ROLE_SPACING_DEFAULTS.get(role, (1.4, 0.0))
        init_size = max(2.5, min(12.0, float(entry["size_pct"])))
        items.append({
            "id": entry["id"],
            "role": role,
            "text": entry["text"],
            "fontFamily": font_family,
            "size_pct": init_size,
            "floor_pct": min(init_size, _MIN_SHRINK_SIZE_PCT),
            "alignment": entry["alignment"],
            "color": entry["color"],
            "weight": entry["weight"],
            "uppercase": entry["uppercase"],
            "lineSpacing": line_spacing,
            "letterSpacing": letter_spacing,
        })

    def measure_all() -> tuple[list[float], float]:
        heights = [
            _measure_element_height_pct(
                it["text"],
                it["fontFamily"],
                it["size_pct"],
                it["weight"] >= 600,
                it["alignment"],
                box_x,
                box_width,
                it["lineSpacing"],
                it["letterSpacing"],
                it["uppercase"],
                it["id"],
                it["color"],
            )
            for it in items
        ]
        total = sum(heights) + gap_pct * max(0, len(heights) - 1)
        return heights, total

    heights, total_h_pct = measure_all()
    while total_h_pct > reg_height:
        changed = False
        for it in items:
            if it["size_pct"] > it["floor_pct"]:
                shrunk = round(it["size_pct"] * 0.94, 3)
                if shrunk >= it["size_pct"]:
                    shrunk = round(it["size_pct"] - 0.1, 3)
                it["size_pct"] = max(it["floor_pct"], shrunk)
                changed = True
        if not changed:
            break
        heights, total_h_pct = measure_all()

    if total_h_pct > reg_height and overflow_out is not None and len(items) > 1:
        # Move lowest-importance lines to the next zone until remaining lines fit
        while total_h_pct > reg_height and len(items) > 1:
            drop_idx = min(
                range(len(items)),
                key=lambda i: (_ROLE_IMPORTANCE.get(items[i]["role"], 1), -i),
            )
            dropped_item = items.pop(drop_idx)
            for idx_e, orig_e in enumerate(entries):
                if orig_e["id"] == dropped_item["id"]:
                    overflow_out.append(entries.pop(idx_e))
                    break
            heights, total_h_pct = measure_all()

    if total_h_pct <= reg_height:
        top_y_pct = reg_top + (reg_height - total_h_pct) / 2.0
    else:
        print(
            f"WARNING: scene={scene_idx} zone={region['id']} stack ({total_h_pct:.1f}%) exceeds zone height ({reg_height:.1f}%) at min size; extending downward inside safe area",
            flush=True,
        )
        logger.warning(
            "Scene %s region %s stack (%.1f%%) exceeds region height (%.1f%%) at min size; extending inside safe area",
            scene_idx, region["id"], total_h_pct, reg_height,
        )
        top_y_pct = reg_top
        if top_y_pct + total_h_pct > SAFE_MAX_PCT:
            top_y_pct = max(SAFE_MIN_PCT, SAFE_MAX_PCT - total_h_pct)

    elements: list[dict[str, Any]] = []
    current_y_pct = top_y_pct
    for it, h_pct in zip(items, heights):
        center_y = _clamp_safe(current_y_pct + (h_pct / 2.0))
        current_y_pct += h_pct + gap_pct
        elements.append({
            "id": it["id"],
            "role": it["role"],
            "x": box_x,
            "y": center_y,
            "width": box_width,
            "alignment": it["alignment"],
            "lineSpacing": it["lineSpacing"],
            "letterSpacing": it["letterSpacing"],
            "uppercase": it["uppercase"],
            "fontFamily": it["fontFamily"],
            "fontSize": round(it["size_pct"], 3),
            "weight": it["weight"],
            "color": it["color"],
            "isHighlighted": False,
            "paragraphs": [{"spans": [{"text": it["text"]}]}],
        })
    return elements


def _load_preview_font(size_px: int, bold: bool = False):
    """Load a TrueType font scaled to size_px, falling back to Pillow's default font."""
    from PIL import ImageFont

    candidates = (
        ["arialbd.ttf", "DejaVuSans-Bold.ttf", "segoeuib.ttf"]
        if bold
        else ["arial.ttf", "DejaVuSans.ttf", "segoeui.ttf"]
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, max(10, size_px))
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=max(10, size_px))
    except TypeError:
        return ImageFont.load_default()


def _render_layout_preview_image(
    image_path: Path,
    zones: list[dict[str, Any]],
    elements: list[dict[str, Any]],
    draw_zones: bool = True,
) -> Image.Image:
    """Render zone boxes and actual text elements (text, size, colour, alignment) onto the scene image."""
    from PIL import ImageDraw

    box_colors = {"A": "#00E5FF", "B": "#FFEA00", "C": "#FF4081"}
    with Image.open(image_path) as im:
        img = im.convert("RGB")
        w, h = img.size
        draw = ImageDraw.Draw(img)
        if draw_zones:
            for z in zones:
                color = box_colors.get(z["id"], "#00E5FF")
                x0 = round(w * z["x"] / 100.0)
                y0 = round(h * z["y"] / 100.0)
                x1 = round(w * (z["x"] + z["w"]) / 100.0)
                y1 = round(h * (z["y"] + z["h"]) / 100.0)
                draw.rectangle([x0, y0, x1, y1], outline=color, width=3)
                draw.text((x0 + 6, y0 + 4), f"Zone {z['id']}", fill=color)
        for el in elements:
            text = str(el.get("text") or "")
            if not text:
                continue
            if el.get("uppercase"):
                text = text.upper()
            ex = float(el.get("x", 50.0))
            ey = float(el.get("y", 50.0))
            ew = float(el.get("width", 50.0))
            font_pct = float(el.get("fontSize", 4.0))
            px_size = max(12, round(h * font_pct / 100.0))
            bold = int(el.get("weight", 400)) >= 600
            font = _load_preview_font(px_size, bold=bold)
            fill = str(el.get("color") or "#FFFFFF")
            align = str(el.get("alignment") or "center").lower()
            cx = round(w * ex / 100.0)
            cy = round(h * ey / 100.0)
            left_x = round(w * (ex - ew / 2.0) / 100.0)
            right_x = round(w * (ex + ew / 2.0) / 100.0)
            if align == "left":
                draw.text((left_x, cy), text, fill=fill, font=font, anchor="lm")
            elif align == "right":
                draw.text((right_x, cy), text, fill=fill, font=font, anchor="rm")
            else:
                draw.text((cx, cy), text, fill=fill, font=font, anchor="mm")
        return img


def _render_layout_preview_b64(
    image_path: Path,
    zones: list[dict[str, Any]],
    elements: list[dict[str, Any]],
    target_width: int = 768,
) -> tuple[str, str]:
    """Render layout preview to a resized base64 PNG for vision review."""
    img = _render_layout_preview_image(image_path, zones, elements, draw_zones=True)
    if img.width > target_width:
        new_h = max(1, round(img.height * (target_width / float(img.width))))
        img = img.resize((target_width, new_h), Image.Resampling.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii"), "image/png"


def _save_debug_layout_png(
    image_path: Path,
    zones: list[dict[str, Any]],
    elements: list[dict[str, Any]],
    invitation_id: str,
    scene_idx: int,
) -> None:
    """Save debug PNG with zone boxes and rendered text elements when APP_ENV=development."""
    out_dir = Path(__file__).resolve().parent.parent / "debug_layout"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{invitation_id or 'unknown'}_scene{scene_idx}.png"
    img = _render_layout_preview_image(image_path, zones, elements, draw_zones=True)
    img.save(out_path, format="PNG")


def _build_text_layer_from_scan(
    scene: dict[str, Any],
    inv_input: dict[str, Any],
    image_file: Path,
) -> dict[str, Any] | None:
    """
    Build schemaVersion 2 TextLayer from scene['image_scan'] using code-detected calm zones.
    Returns None if no calm zones are usable so caller falls back to _pick_layout.
    """
    scene_idx = scene.get("scene_index", 0)
    lines = _scene_lines(scene)
    if not lines:
        return build_text_layer(scene, inv_input, {})

    scan = scene.get("image_scan") or {}
    zones = scan.get("zones") or []
    if not zones:
        print(f"FALLBACK: scene={scene_idx} reason=no_usable_zones", flush=True)
        logger.warning("No usable calm zones for scene %s; falling back to _pick_layout", scene_idx)
        return None

    zones_by_id = {z["id"]: z for z in zones}

    scan_by_idx: dict[int, dict[str, Any]] = {}
    for item in scan.get("lines") or []:
        if not isinstance(item, dict):
            continue
        try:
            li = int(item.get("line_index", -1))
        except (TypeError, ValueError):
            continue
        if 0 <= li < len(lines) and li not in scan_by_idx:
            scan_by_idx[li] = item

    grouped: dict[str, list[dict[str, Any]]] = {z["id"]: [] for z in zones}
    assign_pairs: list[str] = []
    for li, orig in enumerate(lines):
        role = str(orig.get("role") or "detail").lower()
        sl = scan_by_idx.get(li) or {}
        req_zid = str(sl.get("zone_id") or sl.get("region_id") or "").strip().upper()
        zone = zones_by_id.get(req_zid, zones[0])
        assign_pairs.append(f"{li}->{zone['id']}")

        default_size = _ROLE_SIZE_DEFAULTS.get(role, 3.6)
        try:
            size_pct = float(sl.get("size_pct", default_size))
        except (TypeError, ValueError):
            size_pct = default_size

        alignment = sl.get("alignment")
        if alignment not in ("left", "center", "right"):
            alignment = "center"

        try:
            weight = 700 if int(sl.get("weight", 700 if role in ("heading", "title", "subheading") else 400)) >= 600 else 400
        except (TypeError, ValueError):
            weight = 700 if role in ("heading", "title", "subheading") else 400

        uppercase = bool(sl.get("uppercase", role == "kicker"))
        mean_rgb = tuple(zone.get("mean_rgb") or _hex_to_rgb(zone.get("mean_color", "#000000")))
        allowed_colors = zone.get("allowed_colors") or ["#FAF6EE", "#292524"]
        color = _enforce_zone_color(sl.get("color"), mean_rgb, allowed_colors)

        grouped[zone["id"]].append({
            "line_index": li,
            "id": orig["id"],
            "role": role,
            "text": orig["text"],
            "size_pct": size_pct,
            "alignment": alignment,
            "color": color,
            "weight": weight,
            "uppercase": uppercase,
        })

    print(f"ASSIGN: scene={scene_idx} {' '.join(assign_pairs)}", flush=True)

    heading_font = inv_input.get("heading_font") or inv_input.get("headingFont") or "Playfair Display"
    body_font = inv_input.get("body_font") or inv_input.get("bodyFont") or "Cormorant Garamond"

    elements: list[dict[str, Any]] = []
    for z_idx, zone in enumerate(zones):
        entries = grouped.get(zone["id"]) or []
        if not entries:
            continue
        entries.sort(key=lambda e: e["line_index"])
        has_next = z_idx + 1 < len(zones)
        overflow: list[dict[str, Any]] | None = [] if has_next else None
        elements.extend(_fit_and_build_region_elements(zone, entries, heading_font, body_font, scene_idx, overflow_out=overflow))
        if overflow and has_next:
            next_zone = zones[z_idx + 1]
            next_rgb = tuple(next_zone.get("mean_rgb") or _hex_to_rgb(next_zone.get("mean_color", "#000000")))
            next_allowed = next_zone.get("allowed_colors") or ["#FAF6EE", "#292524"]
            for ov in overflow:
                ov["color"] = _enforce_zone_color(ov["color"], next_rgb, next_allowed)
            grouped[next_zone["id"]].extend(overflow)

    first_zone = zones[0]
    first_color = (first_zone.get("allowed_colors") or ["#FAF6EE"])[0]
    first_align = elements[0]["alignment"] if elements else "center"
    avg_y = sum(z["y"] + z["h"] / 2.0 for z in zones) / len(zones)
    placement = "top" if avg_y < 38.0 else "bottom" if avg_y > 62.0 else "center"

    print(
        f"TEXT_LAYER: scene={scene_idx} elements={len(elements)} placement={placement} align={first_align}",
        flush=True,
    )

    return {
        "schemaVersion": 2,
        "elements": elements,
        "lines": lines,
        "headingFont": heading_font,
        "bodyFont": body_font,
        "fontSize": 22,
        "color": first_color,
        "alignment": first_align,
        "placement": placement,
        "xOffset": 0,
        "yOffset": 0,
        "animation": inv_input.get("text_animation") or inv_input.get("textAnimation") or "Slide-up",
        "sequentialDelayMs": 250,
    }


# ── Node 5: scan_image_scene & layout_text ───────────────────────────────────

def _scan_scene_image(scene: dict[str, Any], image_abs_path: Path) -> tuple[dict[str, Any] | None, bool, bool]:
    """Run calm-zone detection + vision assignment on one scene image."""
    idx = scene.get("scene_index", 0)
    lines = _scene_lines(scene)
    if not lines:
        logger.info("Skipping image scan for scene %s (no text lines)", idx)
        return None, False, False

    try:
        zones = find_calm_zones(image_abs_path, n=3)
    except Exception as exc:
        print(f"ZONES_FAILED: scene={idx} {type(exc).__name__}: {exc}", flush=True)
        return None, False, False

    if not zones:
        print(f"ZONES_EMPTY: scene={idx} no usable calm zones found", flush=True)
        return None, False, False

    zone_summary = " ".join(
        f"{z['id']}({z['x']:.1f},{z['y']:.1f},{z['w']:.1f},{z['h']:.1f},{z['busyness']:.1f})"
        for z in zones
    )
    print(f"ZONES: scene={idx} {zone_summary}", flush=True)

    prompt_zones = [
        {"id": z["id"], "allowed_colors": z["allowed_colors"]}
        for z in zones
    ]
    prompt_lines = [
        {
            "line_index": i,
            "text": line["text"],
            "importance": line.get("role") or "detail",
            "note": line.get("note") or "",
        }
        for i, line in enumerate(lines)
    ]
    prompt = SCAN_AND_LAYOUT.format(
        scene_role=scene.get("scene_role") or "identity",
        scene_purpose=scene.get("scene_purpose") or "",
        zones_json=json.dumps(prompt_zones, ensure_ascii=False, indent=2),
        lines_json=json.dumps(prompt_lines, ensure_ascii=False, indent=2),
    )

    image_b64, mime = _draw_zones_b64(image_abs_path, zones, target_width=768)
    raw, reasoning_used, retry_used = _scan_llm_json(prompt, image_b64, mime, SCAN_LAYOUT_SCHEMA)
    image_scan = {
        "description": str(raw.get("description") or "").strip(),
        "zones": zones,
        "motion_candidates": [str(m) for m in (raw.get("motion_candidates") or []) if m],
        "lines": [l for l in (raw.get("lines") or []) if isinstance(l, dict)],
    }
    return image_scan, reasoning_used, retry_used


LAYOUT_REVIEW_SCHEMA = _obj(
    approved=_BOOL,
    issues=_STRS,
    lines={
        "type": "array",
        "items": _obj(
            line_index=_INT,
            zone_id=_STR,
            size_pct=_NUM,
            alignment=_STR,
            weight=_INT,
            color=_STR,
        ),
    },
)


def _review_text_layer(
    scene: dict[str, Any],
    image_abs_path: Path,
    image_scan: dict[str, Any],
    text_layer: dict[str, Any],
) -> tuple[bool, list[dict[str, Any]]]:
    """
    Ask the vision model to inspect the rendered text on the scene image.
    Returns (approved, updated_lines).
    """
    zones = image_scan.get("zones") or []
    elements = text_layer.get("elements") or []
    if not zones or not elements:
        return True, []

    prompt_zones = [
        {"id": z["id"], "allowed_colors": z.get("allowed_colors") or []}
        for z in zones
    ]
    current_lines = image_scan.get("lines") or []
    prompt = (
        "You are reviewing an invitation card layout where text has been rendered onto the image.\n"
        "Inspect the rendered image carefully for:\n"
        "1. Readability & contrast: Is any text hard to read against its exact background pixels? "
        "If so, change its color to a high-contrast option from that zone's allowed_colors.\n"
        "2. Placement & overlap: Is any text sitting on busy artwork (faces, flowers, buildings, water) "
        "when a calmer zone is available? If so, move its zone_id.\n"
        "3. Hierarchy & sizing: Are headings/names clearly larger than details and well-proportioned? "
        "If not, adjust size_pct or weight (400 or 700).\n\n"
        f"Available zones and allowed_colors:\n{json.dumps(prompt_zones, ensure_ascii=False, indent=2)}\n\n"
        f"Current line assignments:\n{json.dumps(current_lines, ensure_ascii=False, indent=2)}\n\n"
        "If everything is readable, well-placed, and well-sized, set approved=true and return lines=[]. "
        "Otherwise set approved=false, list the issues, and return the corrected lines array."
    )
    image_b64, mime = _render_layout_preview_b64(image_abs_path, zones, elements, target_width=768)
    raw, _, _ = _scan_llm_json(prompt, image_b64, mime, LAYOUT_REVIEW_SCHEMA)
    approved = bool(raw.get("approved", True))
    updated = [l for l in (raw.get("lines") or []) if isinstance(l, dict)]
    if not approved and raw.get("issues"):
        logger.info("Layout review flagged issues for scene %s: %s", scene.get("scene_index", 0), raw["issues"])
    return approved, updated


def scan_and_build_text_layer(
    scene: dict[str, Any],
    inv_input: dict[str, Any],
    image_abs_path: Path,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """
    Shared scan + layout helper: scans image_abs_path, builds text_layer via _build_text_layer_from_scan,
    and returns (text_layer, image_scan). Returns (None, None) on any failure so caller falls back.
    """
    idx = scene.get("scene_index", 0)
    reasoning_used = False
    try:
        image_scan, reasoning_used, retry_used = _scan_scene_image(scene, image_abs_path)
        if not image_scan:
            logger.info(
                "AI scan skipped/empty for scene %s; falling back to classic layout (model=%s, reasoning_used=%s)",
                idx, SCAN_LLM_MODEL, reasoning_used,
            )
            if STRICT_TEST_MODE:
                raise RuntimeError(f"AI scan skipped/empty for scene {idx}")
            return None, None
        text_layer = _build_text_layer_from_scan({**scene, "image_scan": image_scan}, inv_input, image_abs_path)
        if text_layer and LAYOUT_REVIEW_MODE:
            approved, updated_lines = _review_text_layer(scene, image_abs_path, image_scan, text_layer)
            if not approved and updated_lines:
                image_scan = {**image_scan, "lines": updated_lines}
                reviewed_layer = _build_text_layer_from_scan({**scene, "image_scan": image_scan}, inv_input, image_abs_path)
                if reviewed_layer:
                    text_layer = reviewed_layer
        if text_layer and os.environ.get("APP_ENV", "").strip().lower() == "development":
            inv_id = str(inv_input.get("invitation_id") or inv_input.get("id") or "dev")
            _save_debug_layout_png(
                image_abs_path,
                image_scan.get("zones") or [],
                text_layer.get("elements") or [],
                inv_id,
                idx,
            )
        logger.info(
            "AI scan + layout succeeded for scene %s (model=%s, reasoning_used=%s, retry_used=%s)",
            idx, SCAN_LLM_MODEL, reasoning_used, retry_used,
        )
        return text_layer, image_scan
    except Exception as exc:
        print(f"SCAN_EXCEPTION: scene={idx} {type(exc).__name__}: {exc}", flush=True)
        logger.warning(
            "AI scan + layout failed for scene %s; falling back to classic layout (model=%s, reasoning_used=%s, error=%s)",
            idx, SCAN_LLM_MODEL, reasoning_used, exc,
        )
        if STRICT_TEST_MODE:
            raise RuntimeError(f"AI scan + layout failed for scene {idx}: {type(exc).__name__}: {exc}") from exc
        return None, None


def scan_image_scene(state: dict) -> dict:
    """Scan one generated scene image and produce calm regions + text layout JSON."""
    scene, inv_id = state["_current_scene"], state["invitation_id"]
    idx = scene["scene_index"]

    if not scene.get("image_path"):
        logger.info("Skipping image scan for scene %s (no image_path)", idx)
        return {"_scan_results": [{"scene_index": idx, "image_scan": None}]}

    try:
        image_scan, reasoning_used, retry_used = _scan_scene_image(scene, img_path(inv_id, idx))
        if image_scan:
            logger.info(
                "Image scan succeeded for scene %s (model=%s, reasoning_used=%s, retry_used=%s)",
                idx, SCAN_LLM_MODEL, reasoning_used, retry_used,
            )
        return {"_scan_results": [{"scene_index": idx, "image_scan": image_scan}]}
    except Exception as exc:
        logger.warning(
            "Image scan failed for scene %s; falling back to classic _pick_layout (model=%s, reasoning_effort=%s, error=%s)",
            idx, SCAN_LLM_MODEL, SCAN_REASONING_EFFORT, exc,
        )
        return {"_scan_results": [{"scene_index": idx, "image_scan": None}]}


def layout_text(state: dict) -> dict:
    inv, inv_id = state["input"], state["invitation_id"]
    scan_by_idx = {
        r["scene_index"]: r.get("image_scan")
        for r in (state.get("_scan_results") or [])
        if isinstance(r, dict) and "scene_index" in r
    }

    updated = []
    for sc in state["scenes"]:
        idx = sc["scene_index"]
        sc_with_scan = {**sc, "image_scan": scan_by_idx[idx]} if idx in scan_by_idx else dict(sc)

        text_layer: dict[str, Any] | None = None
        if sc_with_scan.get("image_path"):
            image_file = img_path(inv_id, idx)
            if sc_with_scan.get("image_scan"):
                try:
                    text_layer = _build_text_layer_from_scan(sc_with_scan, inv, image_file)
                except Exception as exc:
                    logger.warning("Scan layout build failed for scene %s (%s); falling back to _pick_layout", idx, exc)
                    text_layer = None

            if text_layer is None:
                lp: dict[str, Any] = {}
                try:
                    lines = build_lines_from_text_data(sc_with_scan.get("text_data") or {}, idx)
                    lp = _pick_layout(image_file, lines)
                except Exception as exc:
                    logger.warning("Layout analysis failed for scene %s (%s); using defaults", idx, exc)
                text_layer = build_text_layer(sc_with_scan, inv, lp)
        else:
            text_layer = build_text_layer(sc_with_scan, inv, {})

        updated.append({**sc_with_scan, "text_layer": text_layer})

    st = load_state(inv_id)
    st["scenes"] = updated
    save_state(inv_id, st)
    return {"scenes": updated}


# ── Standalone: regenerate_image ──────────────────────────────────────────────

@traceable(name="regenerate_image")
def regenerate_image(invitation_id: str, scene_index: int, edited_prompt: str | None = None) -> str:
    """
    Regenerate one scene image (also use this to repair a scene whose image failed).
    Keeps the saved Style Bible; refreshes the text layout for the new image.
    """
    st = load_state(invitation_id)
    inv = st["input"]
    scene = next(s for s in st["scenes"] if s["scene_index"] == scene_index)

    if edited_prompt is None:
        edited_prompt, scene["motion_elements"] = _build_image_prompt(scene, inv, st.get("style_bible") or {})

    scene["image_prompt"] = edited_prompt
    out = img_path(invitation_id, scene_index)
    _retry(lambda: _generate_one_image(edited_prompt, out))
    scene["image_path"], scene["image_error"] = rel(out), None

    # Keep existing text_layer (migrate if old format); only build if missing.
    from app.render.text_migrate import migrate_text_layer
    existing_tl = scene.get("text_layer")
    if existing_tl:
        scene["text_layer"] = migrate_text_layer(existing_tl)
    else:
        try:
            lines = build_lines_from_text_data(scene.get("text_data") or {}, scene_index)
            scene["text_layer"] = build_text_layer(scene, inv, _pick_layout(out, lines))
        except Exception as exc:
            logger.warning("Layout refresh failed for scene %s: %s", scene_index, exc)

    st["scenes"] = [scene if s["scene_index"] == scene_index else s for s in st["scenes"]]
    save_state(invitation_id, st)
    return scene["image_path"]
