# ─────────────────────────────────────────────────────────────────────────────
# config.py  –  All model names, category rules, style defaults, and constants.
# Edit here; never hardcode these values anywhere else.
# ─────────────────────────────────────────────────────────────────────────────
import os
from typing import Any

# ── LLM models ───────────────────────────────────────────────────────────────
# Used for split_scenes, style_bible, build_prompts (text-only)
TEXT_LLM_MODEL = "gpt-6-luna"

# Used for layout_text and analyze_image (vision)
VISION_LLM_MODEL = "gpt-6-luna"

# AI scene planning is the default; set SCENE_PLANNER_MODE=classic to opt out.
_raw_scene_planner_mode = os.environ.get("SCENE_PLANNER_MODE", "ai").strip().lower()
SCENE_PLANNER_MODE = _raw_scene_planner_mode if _raw_scene_planner_mode in ("ai", "classic") else "ai"
PLANNER_LLM_MODEL = "gpt-6.1-terra"
PLANNER_REASONING_EFFORT = os.environ.get("PLANNER_REASONING_EFFORT", "medium").strip().lower() or "medium"

# Strict test mode remains off by default; set STRICT_TEST_MODE=1 to enable it.
STRICT_TEST_MODE = os.environ.get("STRICT_TEST_MODE", "0").strip() == "1"

# AI image scan + text layout is the default; set SCAN_LAYOUT_MODE=classic to opt out.
_raw_scan_layout_mode = os.environ.get("SCAN_LAYOUT_MODE", "ai").strip().lower()
SCAN_LAYOUT_MODE = _raw_scan_layout_mode if _raw_scan_layout_mode in ("ai", "classic") else "ai"
SCAN_LLM_MODEL = os.environ.get("SCAN_LLM_MODEL", "").strip() or VISION_LLM_MODEL
SCAN_REASONING_EFFORT = os.environ.get("SCAN_REASONING_EFFORT", "low").strip().lower() or "low"
LAYOUT_REVIEW_MODE = os.environ.get("LAYOUT_REVIEW_MODE", "").strip().lower() in ("1", "true", "yes")

# ── Image generation ──────────────────────────────────────────────────────────
IMAGE_MODEL = "gpt-image-2.5-flare"
IMAGE_SIZE = "1152x2048"            # Native 9:16 for generation (9×128 × 16×128)
IMAGE_FINAL_SIZE = (1080, 1920)     # Resized to this after decode
IMAGE_QUALITY = "medium"            # "low" | "medium" | "high"

# ── Video generation ──────────────────────────────────────────────────────────
VIDEO_MODEL = "grok-imagine-video-1.5"
VIDEO_DURATION = 5                  # seconds  (1–15)
VIDEO_RESOLUTION = "720p"          # "480p" | "720p" | "1080p"
_raw_video_prompt_mode = os.environ.get("VIDEO_PROMPT_MODE", "analyzed").strip().lower()
VIDEO_PROMPT_MODE = _raw_video_prompt_mode if _raw_video_prompt_mode in ("analyzed", "simple") else "analyzed"
SIMPLE_VIDEO_PROMPT = (
    "This is a 2D illustrated invitation image. Create a video of it where the image comes alive. "
    "Text will be added later in the blank space, so keep that area calm. Keep the camera still. "
    "Movements of the elements should be natural, gentle and slow, nothing fast."
)

# ── Generation limits (per scene/card) ────────────────────────────────────────
MAX_IMAGE_GENERATIONS_PER_SCENE = 2  # 1 initial generation + 1 regeneration
MAX_VIDEO_GENERATIONS_PER_SCENE = 1  # 1 video generation per card, no regeneration

# ── Timeouts & download caps ──────────────────────────────────────────────────
OPENAI_TEXT_TIMEOUT_SECONDS = 90
OPENAI_IMAGE_TIMEOUT_SECONDS = 180
XAI_VIDEO_TIMEOUT_SECONDS = 600
HTTP_DOWNLOAD_TIMEOUT_SECONDS = 60
VIDEO_DOWNLOAD_MAX_BYTES = 100 * 1024 * 1024  # 100 MB

# ── Rate limits & cost caps ───────────────────────────────────────────────────
RATE_LIMIT_GOOGLE_AUTH = "10/minute"
RATE_LIMIT_RAZORPAY_WEBHOOK = "120/minute"
RATE_LIMIT_CREATE_SCENES = "10/minute"
RATE_LIMIT_ANALYZE_IMAGE = "20/minute"
RATE_LIMIT_GENERATE_IMAGES = "10/minute"
RATE_LIMIT_REGENERATE_IMAGE = "15/minute"
RATE_LIMIT_GENERATE_VIDEO = "5/minute"

DAILY_ANALYZE_IMAGE_CAP = 60
MAX_CREATE_SCENES_RUNS_PER_INVITATION = 3
DAILY_NEW_INVITATIONS_FREE_CAP = 5
DAILY_NEW_INVITATIONS_PAID_CAP = 20

# ── Request & password size limits ────────────────────────────────────────────
MAX_INVITATION_DICT_BYTES = 32768
MAX_INVITATION_FIELD_LEN = 2000
MAX_REGENERATE_INSTRUCTION_LEN = 1000
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128

# ── Typography ────────────────────────────────────────────────────────────────
# layout_text must pick fonts ONLY from this list.
ALLOWED_FONTS = [
    "Playfair Display",
    "Cormorant Garamond",
    "Cinzel",
    "Bodoni Moda",
    "Fraunces",
    "Lora",
    "Plus Jakarta Sans",
    "DM Sans",
    "Inter",
]

# ── Categories & Category Rules ──────────────────────────────────────────────
VALID_CATEGORIES = {
    "wedding",
    "engagement",
    "birthday",
    "baby shower",
    "anniversary",
    "corporate",
    "general celebration",
}


def normalize_category(category_raw: str | None) -> str:
    """
    Accepts frontend TitleCase or raw strings ('Wedding', 'Baby Shower', 'Baby  Shower', 'Other', etc.).
    Normalizes whitespace and casing.
    Maps 'Other' to 'general celebration' (neutral celebration, NOT corporate).
    Returns a valid backend category from VALID_CATEGORIES.
    """
    if not category_raw:
        return "general celebration"

    cleaned = " ".join(str(category_raw).strip().lower().replace("_", " ").replace("-", " ").split())

    if cleaned in ("other", "celebration", "party", "event", "general"):
        return "general celebration"

    if cleaned in VALID_CATEGORIES:
        return cleaned

    for cat in VALID_CATEGORIES:
        if cat in cleaned or cleaned in cat:
            return cat

    return "general celebration"


CATEGORY_SCENE_RULES: dict[str, dict[str, str]] = {
    "wedding": {
        "label": "Wedding",
        "s1_identity": "Groom & bride names as heading, subheading 'Wedding Celebration', kicker 'Together with their families' (only if families/parents are mentioned).",
        "s2_programme": "Ceremonies, highlights, and agenda items (e.g. Sangeet, Ceremony, Reception). Combine related items. Only include supplied events.",
        "s3_logistics": "Date, time, venue, address. Only include supplied facts.",
        "s4_closing": "Warm closing sentiment plus RSVP details if supplied in the input.",
    },
    "engagement": {
        "label": "Engagement",
        "s1_identity": "Couple names as heading, subheading 'Engagement Celebration' or 'Save the Date'.",
        "s2_programme": "Celebration highlights and agenda. Only supplied items.",
        "s3_logistics": "Date, time, venue, address. Only supplied facts.",
        "s4_closing": "Warm closing line plus RSVP if supplied.",
    },
    "birthday": {
        "label": "Birthday",
        "s1_identity": "Celebrant name as heading, milestone/celebration (e.g. '30th Birthday Celebration') as subheading.",
        "s2_programme": "Party schedule or special activities. Only supplied items.",
        "s3_logistics": "Date, time, venue, address. Only supplied facts.",
        "s4_closing": "Warm celebratory closing line plus RSVP if supplied.",
    },
    "baby shower": {
        "label": "Baby Shower",
        "s1_identity": "'Welcoming Baby' as heading (or baby's name if supplied), parents'/family names as subheading.",
        "s2_programme": "Shower activities, brunch, or games. Only supplied items.",
        "s3_logistics": "Date, time, venue, address. Only supplied facts.",
        "s4_closing": "Warm welcoming closing line plus RSVP/registry note if supplied.",
    },
    "anniversary": {
        "label": "Anniversary",
        "s1_identity": "Couple names as heading, milestone (e.g. '25 Years Together') as subheading.",
        "s2_programme": "Celebration highlights and dinner. Only supplied items.",
        "s3_logistics": "Date, time, venue, address. Only supplied facts.",
        "s4_closing": "Warm closing sentiment plus RSVP if supplied.",
    },
    "corporate": {
        "label": "Corporate",
        "s1_identity": "Official event title as heading, host/organization as subheading, 'Official Event Invitation' as kicker.",
        "s2_programme": "Event agenda, keynote, or panel highlights. Only supplied items.",
        "s3_logistics": "Date, time, venue, address. Only supplied facts.",
        "s4_closing": "Warm formal closing line plus registration/RSVP if supplied.",
    },
    "general celebration": {
        "label": "Celebration",
        "s1_identity": "Celebrant name or event title as heading, 'Celebration Invitation' or event theme as subheading.",
        "s2_programme": "Event schedule or agenda highlights. Only supplied items.",
        "s3_logistics": "Date, time, venue, address. Only supplied facts.",
        "s4_closing": "Warm closing sentiment plus RSVP if supplied.",
    },
}


def get_category_rules(category: str) -> dict[str, str]:
    normalized = normalize_category(category)
    return CATEGORY_SCENE_RULES.get(normalized, CATEGORY_SCENE_RULES["general celebration"])


def build_identity_data(category: str, inv_input: dict[str, Any]) -> dict[str, str]:
    """
    Constructs deterministic identity fields (kicker, heading, subheading) from raw input.
    Never invents names, surnames, or titles not present in inv_input.
    """
    cat = normalize_category(category)
    bride = (inv_input.get("bride_name") or "").strip()
    groom = (inv_input.get("groom_name") or "").strip()
    honoree = (inv_input.get("honoree_name") or "").strip()
    host = (inv_input.get("host_name") or "").strip()
    bride_parents = (inv_input.get("bride_parents") or "").strip()
    groom_parents = (inv_input.get("groom_parents") or "").strip()

    kicker = ""
    heading = ""
    subheading = ""

    if cat == "wedding":
        if groom and bride:
            heading = f"{groom} & {bride}"
        elif groom or bride:
            heading = groom or bride
        elif honoree:
            heading = honoree
        subheading = "Wedding Celebration"
        if bride_parents or groom_parents:
            kicker = "Together with their families"
        elif host:
            kicker = f"Hosted by {host}"

    elif cat == "engagement":
        if groom and bride:
            heading = f"{groom} & {bride}"
        elif groom or bride:
            heading = groom or bride
        elif honoree:
            heading = honoree
        subheading = "Engagement Celebration"
        if host:
            kicker = f"Hosted by {host}"

    elif cat == "birthday":
        heading = honoree or host or "Birthday Celebration"
        subheading = "Birthday Celebration"
        if host and host != honoree:
            kicker = f"Hosted by {host}"

    elif cat == "baby shower":
        heading = "Welcoming Baby"
        if honoree:
            subheading = f"Celebrating {honoree}"
        elif host:
            subheading = f"Hosted by {host}"
        else:
            subheading = "Baby Shower Celebration"

    elif cat == "anniversary":
        if groom and bride:
            heading = f"{groom} & {bride}"
        elif groom or bride:
            heading = groom or bride
        elif honoree:
            heading = honoree
        subheading = "Anniversary Celebration"
        if host:
            kicker = f"Hosted by {host}"

    elif cat == "corporate":
        heading = honoree or host or "Official Gathering"
        if host and host != heading:
            subheading = f"Hosted by {host}"
        else:
            subheading = "Corporate Event"
        kicker = "Official Event Invitation"

    else:  # general celebration
        heading = honoree or host or "Special Celebration"
        subheading = "Celebration Invitation"
        if host and host != heading:
            kicker = f"Hosted by {host}"

    return {
        "kicker": kicker,
        "heading": heading,
        "subheading": subheading,
    }


# ── Step 2: Category Style Defaults ──────────────────────────────────────────

CATEGORY_STYLE_DEFAULTS: dict[str, dict[str, Any]] = {
    "wedding": {
        "art_medium": "2D illustration or painting",
        "rendering_style": "Indian wedding invitation, culturally appropriate, elegant",
        "decorative_motifs": ["culturally appropriate wedding details suited to the couple's mood"],
        "textures": ["tactile illustrated finish"],
        "typography_space": "One calm, low-detail area for text, placed wherever suits the composition",
    },
    "engagement": {
        "art_medium": "2D illustration or painting",
        "rendering_style": "Warm, romantic engagement celebration, graceful and intimate",
        "decorative_motifs": ["romantic celebratory details suited to the couple"],
        "textures": ["soft artistic surface"],
        "typography_space": "One calm, low-detail area for text, placed wherever suits the composition",
    },
    "birthday": {
        "art_medium": "2D illustration or painting",
        "rendering_style": "Joyful, lively birthday celebration, expressive and festive",
        "decorative_motifs": ["playful celebratory details suited to the mood"],
        "textures": ["expressive illustrated surface"],
        "typography_space": "One calm, low-detail area for text, placed wherever suits the composition",
    },
    "baby shower": {
        "art_medium": "2D illustration or painting",
        "rendering_style": "Gentle, affectionate baby shower mood, tender and hopeful",
        "decorative_motifs": ["soft, heartwarming details suited to welcoming a baby"],
        "textures": ["soft painterly surface"],
        "typography_space": "One calm, low-detail area for text, placed wherever suits the composition",
    },
    "anniversary": {
        "art_medium": "2D illustration or painting",
        "rendering_style": "Timeless, heartfelt anniversary celebration, warm and dignified",
        "decorative_motifs": ["meaningful celebratory details reflecting shared warmth"],
        "textures": ["warm fine-art surface"],
        "typography_space": "One calm, low-detail area for text, placed wherever suits the composition",
    },
    "corporate": {
        "art_medium": "2D illustration or painting",
        "rendering_style": "Polished, confident executive gathering, refined and purposeful",
        "decorative_motifs": ["clean visual accents suited to the event tone"],
        "textures": ["crisp editorial surface"],
        "typography_space": "One calm, low-detail area for text, placed wherever suits the composition",
    },
    "general celebration": {
        "art_medium": "2D illustration or painting",
        "rendering_style": "Festive, welcoming celebration mood, warm and expressive",
        "decorative_motifs": ["celebratory details suited to the gathering"],
        "textures": ["tactile illustrated surface"],
        "typography_space": "One calm, low-detail area for text, placed wherever suits the composition",
    },
}


THEME_STYLE_OVERRIDES: dict[str, dict[str, Any]] = {
    "minimal": {
        "art_medium": "Minimalist fine-art illustration",
        "rendering_style": "Clean, restrained elegance, zero visual clutter, soft neutral tones",
        "decorative_motifs": ["subtle metallic accents", "minimalist geometric details"],
        "textures": ["ultra-smooth matte finish", "subtle blind-debossed feel"],
        "typography_space": "One calm, lightly detailed area for text",
    },
    "floral": {
        "art_medium": "Botanical illustration and floral art",
        "rendering_style": "Hand-painted delicate botanicals, airy, soft pastel and natural garden tones",
        "decorative_motifs": ["blooming garden florals", "leafy botanical sprays", "delicate petals"],
        "textures": ["subtle organic watercolor grain", "soft matte finish"],
        "typography_space": "One calm, lightly detailed area for text",
    },
    "watercolor": {
        "art_medium": "Fine-art watercolor painting",
        "rendering_style": "Soft translucent pigment washes, luminous wet-on-dry edges, painterly gradients",
        "decorative_motifs": ["soft pigment blooms", "fluid watercolor washes", "delicate metallic dust mist"],
        "textures": ["cold-press watercolor grain", "soft painterly washes"],
        "typography_space": "Soft pastel wash area with low visual contrast and no dark brushstrokes",
    },
    "modern": {
        "art_medium": "Contemporary graphic illustration",
        "rendering_style": "Sleek balanced composition, sharp metallic linework, clean architectural mood",
        "decorative_motifs": ["fine metallic line accents", "contemporary geometric details", "subtle gradient transitions"],
        "textures": ["smooth matte finish", "metallic line detailing"],
        "typography_space": "One calm, lightly detailed area for text",
    },
    "rustic": {
        "art_medium": "Artisanal hand-crafted illustration",
        "rendering_style": "Organic textures, earth-toned botanicals, artisanal linework, warmth and handmade authenticity",
        "decorative_motifs": ["wildflower sprigs", "woodblock botanical accents", "natural leaf details"],
        "textures": ["warm flecked organic texture", "letterpress-inspired linework"],
        "typography_space": "Warm, softly textured area free of dark obstructions",
    },
    "vintage": {
        "art_medium": "Heirloom vintage engraving and print illustration",
        "rendering_style": "Intaglio linework, timeless aged elegance, warm sepia and antique gold tones",
        "decorative_motifs": ["vintage scrollwork", "antique etchings", "classic botanical details"],
        "textures": ["warm aged cream tone", "intaglio metallic detailing"],
        "typography_space": "One calm, lightly detailed area with soft warm tone",
    },
    "royal": {
        "art_medium": "Imperial luxury illustration",
        "rendering_style": "Rich jewel-toned or ivory palette, regal atmosphere, warm burnished gold mood",
        "decorative_motifs": ["burnished gold leaf", "regal crest details", "imperial flourishes"],
        "textures": ["rich velvet-like depth", "embossed gold foil feel"],
        "typography_space": "One calm, lightly detailed area for text",
    },
    "traditional": {
        "art_medium": "Heritage cultural artwork",
        "rendering_style": "Classic ceremonial mood, auspicious heritage colours, warm traditional atmosphere",
        "decorative_motifs": ["heritage iconography", "ceremonial motifs", "traditional cultural details"],
        "textures": ["artisan textured finish", "rich metallic accents"],
        "typography_space": "One calm, lightly detailed area for text",
    },
}


SCENE_ROLE_COMPOSITION: dict[str, str] = {
    "identity": (
        "Opening scene introducing the hosts, names, and celebration title. "
        "Choose a composition clearly different from the other scenes, with one calm, low-detail area for the primary title."
    ),
    "programme": (
        "Schedule scene presenting the sequence of ceremonies and agenda items. "
        "Choose a composition clearly different from the other scenes, with one calm, low-detail area for sequential details."
    ),
    "logistics": (
        "Practical details scene sharing the date, time, and venue information. "
        "Choose a composition clearly different from the other scenes, with one calm, low-detail area for clear readability."
    ),
    "closing": (
        "Warm farewell scene for RSVP details and closing sentiments. "
        "Choose a composition clearly different from the other scenes, with one calm, low-detail area for the closing note."
    ),
}


def is_photorealism_requested(inv_input: dict[str, Any]) -> bool:
    """
    Deterministic check: Photorealism is FALSE by default.
    Only enabled if the user explicitly requested photographic realism in style_description, theme, style, or message.
    """
    corpus = " ".join([
        str(inv_input.get("style_description") or ""),
        str(inv_input.get("theme") or ""),
        str(inv_input.get("style") or ""),
        str(inv_input.get("message") or ""),
    ]).lower()

    keywords = ["photorealism", "photorealistic", "photo realistic", "real photo", "photograph", "camera shot", "hyperrealistic photo"]
    return any(kw in corpus for kw in keywords)


def get_scene_composition_strategy(scene_role: str) -> str:
    """Returns the composition strategy for a given scene_role."""
    role = (scene_role or "identity").strip().lower()
    return SCENE_ROLE_COMPOSITION.get(role, SCENE_ROLE_COMPOSITION["identity"])


def resolve_style_hierarchy(category: str, inv_input: dict[str, Any]) -> dict[str, Any]:
    """
    Resolves the style parameters according to the strict priority hierarchy:
    1. Explicit user style description
    2. User-selected theme
    3. User-selected style
    4. Category style defaults
    5. Universal fallback
    """
    cat = normalize_category(category)
    cat_default = CATEGORY_STYLE_DEFAULTS.get(cat, CATEGORY_STYLE_DEFAULTS["general celebration"])

    theme_raw = str(inv_input.get("theme") or "").strip().lower()
    theme_override = THEME_STYLE_OVERRIDES.get(theme_raw, {})

    explicit_desc = str(inv_input.get("style_description") or "").strip()
    style_raw = str(inv_input.get("style") or "").strip()

    # Determine art medium & rendering style
    if theme_override:
        art_medium = theme_override["art_medium"]
        rendering_style = theme_override["rendering_style"]
        decorative_motifs = list(theme_override.get("decorative_motifs") or cat_default["decorative_motifs"])
        textures = list(theme_override.get("textures") or cat_default["textures"])
        typography_space = theme_override.get("typography_space") or cat_default["typography_space"]
    else:
        art_medium = cat_default["art_medium"]
        rendering_style = cat_default["rendering_style"]
        decorative_motifs = list(cat_default["decorative_motifs"])
        textures = list(cat_default["textures"])
        typography_space = cat_default["typography_space"]

    # Incorporate explicit user instructions if provided
    user_vision_notes = []
    if explicit_desc:
        user_vision_notes.append(explicit_desc)
    if style_raw and style_raw.lower() not in (theme_raw, f"{theme_raw} luxury"):
        user_vision_notes.append(style_raw)

    return {
        "category": cat,
        "art_medium": art_medium,
        "rendering_style": rendering_style,
        "decorative_motifs": decorative_motifs,
        "textures": textures,
        "typography_space": typography_space,
        "user_vision": "; ".join(user_vision_notes) if user_vision_notes else "",
        "photorealism": is_photorealism_requested(inv_input),
    }
