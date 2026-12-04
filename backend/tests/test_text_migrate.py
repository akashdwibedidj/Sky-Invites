"""Tests for migrating legacy textLayer (lines[]) to schemaVersion 2 (elements[])."""
from app.render.text_migrate import SAFE_MAX_PCT, SAFE_MIN_PCT, migrate_text_layer


def _assert_safe_area(elements: list[dict]) -> None:
    for el in elements:
        assert SAFE_MIN_PCT <= el["x"] <= SAFE_MAX_PCT, f"x out of safe area: {el['x']}"
        assert SAFE_MIN_PCT <= el["y"] <= SAFE_MAX_PCT, f"y out of safe area: {el['y']}"


def test_migrate_long_address_and_empty_lines():
    legacy = {
        "lines": [
            {"id": "l-0-kicker", "role": "kicker", "text": "TOGETHER WITH THEIR FAMILIES"},
            {"id": "l-0-empty", "role": "detail", "text": "   "},
            {"id": "l-0-heading", "role": "heading", "text": "Aarav & Meera"},
            {
                "id": "l-0-venue",
                "role": "detail",
                "text": "The Grand Royal Heritage Palace Gardens, Courtyard Pavilion, Sector 14, Bhubaneswar, Odisha 751001",
            },
        ],
        "headingFont": "Playfair Display",
        "bodyFont": "Cormorant Garamond",
        "fontSize": 22,
        "color": "#FAF6EE",
        "alignment": "center",
        "placement": "bottom",
        "xOffset": 0,
        "yOffset": 0,
        "animation": "Slide-up",
        "sequentialDelayMs": 250,
    }
    res = migrate_text_layer(legacy)
    assert res["schemaVersion"] == 2
    assert len(res["elements"]) == 3  # empty line skipped
    assert res["lines"] == legacy["lines"]  # legacy fields preserved
    _assert_safe_area(res["elements"])


def test_migrate_highlighted_date_and_missing_optional_fields():
    legacy = {
        "lines": [
            {"id": "l-1-date", "role": "detail", "text": "14 February 2027", "isHighlighted": True},
            {"id": "l-1-time", "role": "detail", "text": "7:00 PM onwards"},
        ],
    }
    res = migrate_text_layer(legacy)
    assert res["schemaVersion"] == 2
    assert len(res["elements"]) == 2
    date_el = res["elements"][0]
    assert date_el["isHighlighted"] is True
    assert date_el["weight"] == 700
    assert date_el["paragraphs"][0]["spans"][0]["text"] == "14 February 2027"
    _assert_safe_area(res["elements"])


def test_migrate_is_idempotent():
    v2 = migrate_text_layer({"lines": [{"id": "a", "role": "heading", "text": "Hello"}]})
    assert migrate_text_layer(v2) is v2
