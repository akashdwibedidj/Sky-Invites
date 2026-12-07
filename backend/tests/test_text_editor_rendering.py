"""Unit tests for font registry, v1->v2 converter, and multi-paragraph element rendering.
Run without DB: pytest --noconftest tests/test_text_editor_rendering.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.render.adapter import build_scene_layers
from app.render.font_registry import DEFAULT_FONT_ID, get_font_path, resolve_font
from app.render.text_migrate import migrate_text_layer


def test_font_registry_known_and_fallback():
    entry = resolve_font("Playfair Display")
    assert entry.id == "Playfair Display"
    assert entry.bold_file == "PlayfairDisplay-Bold.ttf"

    fallback = resolve_font("NonExistentFont123")
    assert fallback.id == DEFAULT_FONT_ID
    assert get_font_path("NonExistentFont123").name == "CormorantGaramond-Regular.ttf"


def test_migrate_v1_to_v2_preserves_fields():
    v1 = {
        "placement": "center",
        "alignment": "center",
        "headingFont": "Cinzel",
        "bodyFont": "Lora",
        "fontSize": 28,
        "color": "#FAF6EE",
        "xOffset": 0,
        "yOffset": 0,
        "lines": [
            {"id": "l1", "role": "heading", "text": "Aarav & Meera"},
            {"id": "l2", "role": "detail", "text": "December 12, 2026"},
        ],
    }
    migrated = migrate_text_layer(v1)
    assert migrated["schemaVersion"] == 2
    assert len(migrated["elements"]) == 2
    assert migrated["lines"] == v1["lines"]


def test_build_scene_layers_multi_paragraph():
    scene = {
        "id": "sc1",
        "textLayer": {
            "schemaVersion": 2,
            "animation": "Fade-in",
            "sequentialDelayMs": 250,
            "elements": [
                {
                    "id": "el1",
                    "role": "heading",
                    "x": 50,
                    "y": 40,
                    "width": 75,
                    "alignment": "center",
                    "lineSpacing": 1.4,
                    "letterSpacing": 0.05,
                    "uppercase": True,
                    "fontFamily": "Cormorant Garamond",
                    "fontSize": 6.0,
                    "weight": 700,
                    "color": "#FAF6EE",
                    "paragraphs": [
                        {"spans": [{"text": "Line One", "bold": True}]},
                        {"spans": [{"text": "Line Two", "bold": True}]},
                    ],
                }
            ],
        },
    }
    layers = build_scene_layers(scene, "sc1")
    assert len(layers) == 1
    layer = layers[0]
    assert layer.text == "Line One\nLine Two"
    assert layer.bold is True
    assert layer.uppercase is True
    assert layer.line_spacing == 1.4
    assert layer.letter_spacing == 0.05
    assert layer.x == 0.5
    assert layer.y == 0.4
    assert layer.max_width == 0.75
