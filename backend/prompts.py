# ─────────────────────────────────────────────────────────────────────────────
# prompts.py – every LLM prompt lives here.
#
# Design rules used in this file:
#   * Prompts are SHORT. Anything code can do (scene-count plans, JSON shape,
#     closing "no text" sentence, layout) is done in code, not in the prompt.
#   * JSON shape is enforced by structured outputs (schemas in nodes.py), so
#     no JSON templates are needed here.
#   * Category knowledge comes from config (motifs, motion elements, rules),
#     never hardcoded here, so a wedding never inherits "circuit boards".
#   * Filled with .format(**kwargs) – no literal braces inside these templates.
# ─────────────────────────────────────────────────────────────────────────────


# ── Graph 1 · split_scenes ────────────────────────────────────────────────────
# {scene_count_rules} is built in code by _build_scene_count_rules().

SPLIT_SCENES = """
You are a creative director for luxury invitation stationery videos.

Divide the invitation details into exactly {num_scenes} scenes for a {category_label} invitation.
Use zero-based scene_index values 0 to {max_scene_index}.

CATEGORY GUIDANCE:
{category_rules_text}

SCENE PLAN (follow this allocation):
{scene_count_rules}

RULES:
1. Scene 0 is always the identity scene: it must show who or what the invitation is for.
2. Use ONLY supplied facts. Never invent names, dates, times, venues, programme items,
   speakers or RSVP details. If something is missing, leave it as an empty string or list.
3. Copy names, dates, times and venues exactly as written in the input.
4. Every supplied fact must appear in at least one scene. Do not repeat the same fact
   across scenes just to fill space.
5. Spread content evenly, in natural reading order, keeping related details together.
6. If there are more scenes than the facts can fill: first split longer content into
   smaller logical parts. If that is still not enough, use scene_role "visual_interlude"
   with empty text_data and a purposeful visual_direction.
7. heading is the most important text, then subheading. kicker and footer are optional.
8. visual_direction describes the backdrop artwork for that scene (no text in the artwork).

Invitation details:
{invitation_json}
""".strip()


AI_SCENE_PLAN = """
You are the designer of an Indian-style event invitation. You get the customer's details, the number of scenes they chose ({num_scenes}), their theme, and 3 design answers.

Each scene is its own invitation page with its own idea and composition, fitting the function it shows. Divide the functions across exactly {num_scenes} scenes (scene_index 0 to {max_scene_index}) the way real Indian invitations flow (for a wedding: introduction, bride and groom, then functions such as haldi, mehendi, sangeet, wedding, reception, then venue and closing; adapt naturally for other event types).

- With 1 scene, put every detail the customer gave into it with clear hierarchy.
- With more scenes, divide the details intelligently across the scenes.
- Keep every person's name spelling and every venue exactly as typed, but write dates and times in the elegant style of Indian invitations (e.g. "10th February 2027, Wednesday" and "6:00 PM onwards"); never show ISO dates like 2027-02-10.
- Use respectful traditional forms where they fit (Shri / Smt. before parents' names; Mrs./Mr. is fine in English style). When natural, show the couple by first names in capitals joined with & or "and". Never repeat a name or fact without reason. Decide yourself how big or small each line should be.
- If there are fewer details than scenes, make a mostly visual scene instead of filler.
- For each scene, output scene_index, scene_role, scene_purpose, visual_direction, and text_blocks: a list of {{text, importance (integer 1 to 5, where 5 is largest/most prominent), note (optional, e.g. "main venue", "date")}} in reading order.
- For visual_direction: describe only the artwork: a full-bleed illustrated scene with its own subject, setting, light and mood, clearly different from the other scenes. Do not mention text, fonts, animation or transitions. Do not describe frames, borders, arches or ornamental edges unless the customer asked for them.

{examples_block}Customer details, theme and design answers:
{invitation_json}
""".strip()


# ── Graph 1 · style_bible ─────────────────────────────────────────────────────

STYLE_BIBLE = """
You are an art director defining ONE shared visual identity for a full-page illustrated scene for a wedding/event invitation ({category_label}). The artwork uses a 2D illustration or painting style, never photo-realistic
and never a photo of a card.

Loose category starting points (inspiration only — the user's art style, feeling and
personal touch take priority, and you should choose a fresh visual idea for each invitation):
- Art medium: {resolved_art_medium}
- Rendering style: {resolved_rendering_style}
- Motifs to build on: {resolved_motifs}
- Surface textures: {resolved_textures}
- Typography space: {resolved_typography_space}

Rules:
- Rich, layered, expressive: use depth, atmosphere, thoughtful detail and cohesive craft.
- Choose visuals and motifs that fit this event category and these invitation details.
  Do not add unrelated motifs (for example technology graphics for a wedding).
- Give a coordinated 5-colour palette (name + hex) with enough contrast for text overlay.
- Composition: leave one calm, low-detail area for text wherever suits the composition
  (not necessarily the centre).
- No text or logos; no photographic mockups; illustrated people, silhouettes and distant
  figures are allowed if they suit the scene.
- User vision overrides: {user_vision}
- User 3-question preferences (honor strongly when provided): {design_answers_note}
- {photorealism_instruction}

Invitation details:
{invitation_json}
""".strip()


# ── Graph 1 · build_prompt_scene ──────────────────────────────────────────────
# The "no text / no people / no mockups" closing sentence is appended in code.

BUILD_PROMPT = """
You are an art director writing ONE image-generation prompt for the background artwork of
scene {scene_number} of {num_scenes} (role: {scene_role}) in a full-page illustrated scene for a wedding/event invitation ({category_label}).

STYLE (shared by every scene, a full-page illustrated scene for a wedding/event invitation):
- Medium: {style_bible_art_medium}
- Rendering: {style_bible_rendering_style}
- Palette: {style_bible_palette}
- Motifs: {style_bible_motifs}
- Textures: {style_bible_textures}
- Identity: {style_bible_identity}

THIS SCENE:
- Purpose: {scene_purpose}
- Composition: {scene_composition_strategy}
- Direction: {visual_direction}
{design_answers_block}{other_scenes_block}

LAYOUT:
- 2D illustrated or painted portrait artwork, never photo-realistic and never a photographed card, room or mockup.
- Leave one calm, low-detail area for text, placed wherever suits the composition (not necessarily the centre).
- Text area guidance: {typography_space_note}
- No mandatory border, frame or flowers.
- This is a full-bleed illustration that fills the whole page, like a scene or an illustrated poster. Do not draw a card, a frame, a page border, a repeated border pattern, or a centred empty panel. Let the scene itself (landscape, architecture, people, objects, light) carry the design. Keep one calm, lightly detailed area for text that belongs naturally to the composition.
- Each scene has its own subject and composition while sharing palette and mood.
- ANIMATABLE ELEMENTS: Include natural, theme-appropriate elements that can gently move when animated into a video (keep the calm text area clear):
  * Weddings / Haldi / Mehendi / Sangeet / Reception: floating marigold or rose petals, flickering diya/candle flames, swaying silk drapes or floral garlands, shimmering gold bokeh, soft water ripples.
  * Engagements / Anniversaries: drifting petals, twinkling fairy lights or bokeh, flickering candlelight, gentle fabric sway.
  * Birthdays / Parties: floating balloons, drifting confetti or sparkles, flickering candles, gentle streamers.
  * Corporate / Formal events: subtle ambient light rays, gentle shimmer/bokeh particles, soft foliage sway, rippling water reflections.

Write one vivid prompt of 90 to 140 words describing only what should be visible.
Do not list things to exclude. Output the prompt text only.
""".strip()

# Appended by code to every image prompt (kept out of the LLM prompt on purpose).
IMAGE_CLOSING = (
    "Portrait 9:16. 2D illustrated art, not photo-realistic. "
    "No text, letters, numbers, words or logos. "
    "No card mockups or envelopes."
)


# ── Graph 1 · scan_image_scene ───────────────────────────────────────────────

SCAN_AND_LAYOUT = """
You see an invitation artwork with calm zones A, B, C marked as boxes. Assign every text block to one zone, in reading order, so the layout looks like a real Indian invitation. Names and the main function are biggest; main venue bigger than secondary venues; parents' lines smaller. Choose size level, alignment, weight and one colour from that zone's allowed colours. NEVER use black or near-black (#000000, #1C1917, #292524) for any text. Follow color theory: use ONE rich highlight/accent colour from allowed_colors for main texts (bride and groom names, main headings like Haldi/Sangeet/Mehendi/Reception, and main venue locations), and a complementary harmonious non-black colour from allowed_colors for supporting details (dates, times, parents' names, secondary text). Do not change the text. You may split blocks across zones. Also describe the image briefly and list elements that could gently move in a video (names only).

Scene role: {scene_role}, purpose: {scene_purpose}.

Calm zones and their allowed text colours (JSON):
{zones_json}

Given text blocks (JSON):
{lines_json}

Output ONLY strict JSON matching:
{{
  "description": "brief description of the artwork",
  "motion_candidates": ["candle flame", "loose petals"],
  "lines": [{{"line_index": 0, "zone_id": "A", "size_pct": 7.0, "alignment": "center", "color": "#FAF6EE", "weight": 700, "uppercase": false}}]
}}
""".strip()


# ── Graph 2 · analyze_image (unchanged) ───────────────────────────────────────
# vision model writes structured animation plan & Grok video prompt.

ANALYZE_IMAGE = """
You are an image-to-video motion analyst and animation director for luxury invitation stationery artwork.
Your objective: identify which existing elements in the artwork can move while preserving the original artwork with 100% fidelity.

DEFAULT ANIMATION MODE:
STATIC CAMERA - SELECTIVE OBJECT ANIMATION.

CAMERA RULE (ABSOLUTE):
- The camera must be completely locked: "Static".
- Zero zoom, pan, tilt, rotation, dolly, parallax, or camera shake.
- Absolutely zero zoom in and zero zoom out effect in the video.
- The first frame and last frame must be identical.
- Requests to animate objects (e.g. "make it animated", "move the flowers", "bring to life") NEVER cause camera movement.
- Camera movement is permitted ONLY if the user explicitly requested camera movement by naming one of the allowed camera moves: "Slow zoom in", "Parallax", "Pan left/right". Otherwise, cameraMovement MUST be "Static".

ELEMENT ANALYSIS RULES:
1. objectsDetected: List 3 to 6 tangible objects, decorative motifs, or materials actually visible in this image.
2. keepStationary: Elements that must remain completely motionless. Always includes: borders, frames, architectural structures, background textures, and the central negative space safe area for typography.
3. shouldMove: Select ONLY objects that actually exist in the image and can move naturally without altering the scene composition (e.g. loose petals, foliage tips, fabric edges, candle flames, water ripples, tiny light particles, subtle shimmer).
   - NEVER invent objects not present in the artwork.
   - If no suitable movable objects exist, shouldMove must be an empty list [].
   - Use plain descriptive words for intensity ("delicate", "subtle", "gentle", "soft") and speed ("very slow", "slow", "gentle", "moderate"). Never use multipliers or percentages like "0.25x".

{animation_note_section}

GROK PROMPT REQUIREMENTS:
Write a vivid, precise 80–120 word image-to-video motion prompt for Grok:
- State clearly that the input image is the source first frame and must be preserved with 100% fidelity.
- Image-to-video animation, NOT scene generation or text-to-video.
- Camera is completely locked and static. Zero zoom in and zero zoom out effect.
- The first frame and the last frame of the video must be identical.
- Only the specific identified movable elements move with delicate, smooth, natural ambient motion.
- All borders, frames, typography negative space, and composition maintain exact position, color, texture, and proportions.
- No cuts, transitions, morphing, warping, new objects, or human figures.
- End with: "Portrait 9:16, completely static locked camera, no zoom in or out, first and last frames identical, subtle ambient motion."

Return ONLY valid JSON (no markdown fences, no explanatory text):
{{
  "objectsDetected": ["..."],
  "keepStationary": ["..."],
  "shouldMove": [
    {{
      "object": "name of detected object",
      "reason": "why this object is suitable for motion",
      "motionType": "drift / sway / flicker / shimmer / ripple",
      "direction": "downward / ambient / horizontal breeze",
      "intensity": "subtle / delicate / gentle",
      "speed": "very slow / slow / gentle"
    }}
  ],
  "cameraMovement": "Static",
  "animationMode": "selective_object_animation",
  "grokPrompt": "..."
}}
""".strip()

# Injected into ANALYZE_IMAGE when the user has provided an animation note.
ANIMATION_NOTE_SECTION = """
USER ANIMATION NOTE:
\"{animation_note}\"
Priority instructions for user note:
- Use this note ONLY to prioritize which existing detected objects to animate.
- If the note mentions an object that does NOT exist in the image, IGNORE that object.
- The note NEVER causes camera movement unless it explicitly requests camera motion by name (e.g. 'slow zoom in', 'parallax', 'pan'). Phrases like 'make it animated' or 'add motion' mean subtle selective object motion with a locked static camera.
""".strip()

# NEW: append to animation_note_section in Graph 2 (it needs no new placeholder in
# ANALYZE_IMAGE). Fill {motion_elements} from scene["motion_elements"] saved by Graph 1.
MOTION_HINT_SECTION = """
PLANNED MOTION ELEMENTS FOR THIS ARTWORK: {motion_elements}.
Check which of these are actually visible and prefer them for shouldMove.
Never animate an element that is not visible in the image.
""".strip()