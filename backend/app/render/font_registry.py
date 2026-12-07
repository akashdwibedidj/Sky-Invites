"""Single source of truth for allowed fonts across preview, PDF, and video."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

DEFAULT_FONT_ID = "Cormorant Garamond"

FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"


@dataclass(frozen=True)
class FontEntry:
    id: str
    display_name: str
    category: str
    regular_file: str
    bold_file: Optional[str] = None


FONT_REGISTRY: tuple[FontEntry, ...] = (
    FontEntry("Cormorant Garamond", "Cormorant Garamond", "serif", "CormorantGaramond-Regular.ttf", "CormorantGaramond-Bold.ttf"),
    FontEntry("Playfair Display", "Playfair Display", "serif", "PlayfairDisplay-Regular.ttf", "PlayfairDisplay-Bold.ttf"),
    FontEntry("Cinzel", "Cinzel", "serif", "Cinzel-Regular.ttf", "Cinzel-Bold.ttf"),
    FontEntry("Bodoni Moda", "Bodoni Moda", "serif", "BodoniModa-Regular.ttf", "BodoniModa-Bold.ttf"),
    FontEntry("Fraunces", "Fraunces", "serif", "Fraunces-Regular.ttf", "Fraunces-Bold.ttf"),
    FontEntry("Lora", "Lora", "serif", "Lora-Regular.ttf", "Lora-Bold.ttf"),
    FontEntry("Great Vibes", "Great Vibes", "script", "GreatVibes-Regular.ttf", None),
    FontEntry("Pinyon Script", "Pinyon Script", "script", "PinyonScript-Regular.ttf", None),
    FontEntry("Inter", "Inter", "sans-serif", "Inter-Regular.ttf", "Inter-Bold.ttf"),
    FontEntry("DM Sans", "DM Sans", "sans-serif", "DMSans-Regular.ttf", "DMSans-Bold.ttf"),
    FontEntry("Plus Jakarta Sans", "Plus Jakarta Sans", "sans-serif", "PlusJakartaSans-Regular.ttf", "PlusJakartaSans-Bold.ttf"),
    FontEntry("Jost", "Jost", "sans-serif", "Jost-Regular.ttf", None),
)

_FONT_MAP: dict[str, FontEntry] = {f.id.lower(): f for f in FONT_REGISTRY}


def resolve_font(font_id: Optional[str]) -> FontEntry:
    """Resolve a font ID to a FontEntry, falling back to DEFAULT_FONT_ID."""
    if font_id:
        found = _FONT_MAP.get(font_id.strip().lower())
        if found is not None:
            return found
    return _FONT_MAP[DEFAULT_FONT_ID.lower()]


def get_font_path(font_id: Optional[str], bold: bool = False) -> Path:
    """Return the TTF file path for the given font ID and weight."""
    entry = resolve_font(font_id)
    filename = entry.bold_file if (bold and entry.bold_file) else entry.regular_file
    return FONTS_DIR / filename
