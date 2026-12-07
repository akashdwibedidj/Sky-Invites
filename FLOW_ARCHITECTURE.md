# Sky Invites — Complete End-to-End Flow

This document explains **everything** that happens from the moment you click **Generate Invitation** to **Generate Video**, including which files are called, what JSON is sent/returned, which AI models are used, and which prompts are injected at each step.

---

## High-Level Architecture Diagram

```mermaid
flowchart TD
    UI["Frontend UI (React)"] -->|"1. Click Generate Invitation"| API_CS["frontend/src/services/api.ts: createScenes()"]
    API_CS -->|"POST /api/create-scenes"| BE_CS["backend/api.py: create_scenes_endpoint()"]
    BE_CS -->|"BackgroundTask"| T1["backend/api.py: run_create_scenes_task()"]

    subgraph Stage1["Stage 1: Scene & Prompt Planning (Graph 1)"]
        T1 -->|"split_scenes() + SPLIT_SCENES prompt"| LLM1["OpenAI (gpt-6-luna)"]
        LLM1 -->|"SCENES_SCHEMA JSON"| T1
        T1 -->|"style_bible() + STYLE_BIBLE prompt"| LLM2["OpenAI (gpt-6-luna)"]
        LLM2 -->|"BIBLE_SCHEMA JSON"| T1
        T1 -->|"build_prompt_scene() + BUILD_PROMPT + IMAGE_CLOSING"| LLM3["OpenAI (gpt-6-luna)"]
        LLM3 -->|"image_prompt string per scene"| T1
    end

    T1 -->|"Saves state (status: stage1_done)"| DB["storage.py (state.json / DB)"]
    UI -->|"Polls /api/invitations/{id}/status"| DB

    UI -->|"2. Triggers Image Generation"| API_GI["frontend/src/services/api.ts: generateImages()"]
    API_GI -->|"POST /api/generate-images"| BE_GI["backend/api.py: generate_images_endpoint()"]
    BE_GI -->|"BackgroundTask"| T2["backend/api.py: run_generate_images_task()"]

    subgraph Stage2["Stage 2: Image Generation & Text Layout"]
        T2 -->|"_generate_one_image()"| IMG["OpenAI (gpt-image-2.5-flare)"]
        IMG -->|"PNG image saved to media/"| T2
        T2 -->|"build_text_layer() / migrate_text_layer()"| T2
    end

    T2 -->|"Saves state (status: done)"| DB

    UI -->|"3. Click Generate Video (per scene)"| API_GV["frontend/src/services/api.ts: generateVideo()"]
    API_GV -->|"POST /api/generate-video"| BE_GV["backend/api.py: generate_video_endpoint()"]
    BE_GV -->|"BackgroundTask"| T3["backend/api.py: run_generate_video_task()"]

    subgraph Stage3["Stage 3: Video Generation (Graph 2)"]
        T3 -->|"generate_video_for_scene() (graph2/nodes.py)"| VID_P["Build video_prompt (from ANALYZE_IMAGE / scene)"]
        VID_P -->|"grok.generate_video() (grok.py)"| XAI["xAI Grok (grok-imagine-video-1.5-lite)"]
        XAI -->|"MP4 video saved to media/"| T3
    end
```

---

## Part 1: Clicking "Generate Invitation"

When you click **Generate Invitation**, the frontend runs **two sequential API flows**:
1. **Stage 1 (`/api/create-scenes`)** — Plans the scenes, visual style bible, and image prompts.
2. **Stage 2 (`/api/generate-images`)** — Generates the actual PNG images and computes the text overlay layout.

---

### Step 1.1: Frontend sends Invitation Details
- **File:** `frontend/src/services/api.ts` (`createScenes()`)
- **Action:** Strips `referencePhotos` (base64) to keep the payload small, then sends a `POST /api/create-scenes` request.
- **JSON sent to backend:**
```json
{
  "invitation": {
    "category": "Wedding",
    "theme": "Royal Rajasthani Palace",
    "details": {
      "bride": "Ananya",
      "groom": "Rohan",
      "date": "2026-12-12",
      "time": "7:00 PM",
      "venue": "Umaid Bhawan Palace, Jodhpur",
      "num_scenes": 4,
      "referencePhotos": []
    }
  }
}
```

### Step 1.2: Backend receives & starts Stage 1
- **File:** `backend/api.py` (`create_scenes_endpoint()` → `run_create_scenes_task()`)
- **Action:**
  1. Converts the frontend payload using `frontend_to_backend_input(raw_inv)`.
  2. Creates an `invitation_id` (UUID4 hex) in the database/storage.
  3. Queues `run_create_scenes_task(invitation_id, backend_input)` in the background and immediately returns `202 Accepted` with `{"invitation_id": "...", "status": "running"}`.
  4. Meanwhile, the frontend polls `GET /api/invitations/{id}/status` every 1.5 seconds until `status === "stage1_done"`.

---

### Step 1.3: Stage 1A — Splitting into Scenes (`split_scenes`)
- **Files:** `backend/api.py` → `backend/graph1/nodes.py` (`split_scenes()`) → `backend/prompts.py` (`SPLIT_SCENES`)
- **Model:** OpenAI `gpt-6-luna` (`TEXT_LLM_MODEL` in `backend/config.py`) via `_client.responses.create(...)` with strict JSON Schema (`SCENES_SCHEMA`).
- **Prompt:** `SPLIT_SCENES` from `backend/prompts.py` (injected with category rules, scene count, and user details).
- **JSON returned by OpenAI (`SCENES_SCHEMA`):**
```json
{
  "scenes": [
    {
      "scene_index": 0,
      "scene_role": "identity",
      "scene_purpose": "Grand opening title card introducing the couple",
      "visual_direction": "Ornate Rajasthani archway framed with marigolds...",
      "text_data": {
        "kicker": "Save the Date",
        "heading": "Ananya & Rohan",
        "subheading": "Together with their families",
        "body_lines": ["Request the pleasure of your company"],
        "details": [],
        "date": "2026-12-12",
        "time": "7:00 PM",
        "venue": "Umaid Bhawan Palace, Jodhpur",
        "footer": ""
      }
    }
  ]
}
```

### Step 1.4: Stage 1B — Creating the Style Bible (`style_bible`)
- **Files:** `backend/api.py` → `backend/graph1/nodes.py` (`style_bible()`) → `backend/prompts.py` (`STYLE_BIBLE`)
- **Model:** OpenAI `gpt-6-luna` with strict JSON Schema (`BIBLE_SCHEMA`).
- **JSON returned by OpenAI (`BIBLE_SCHEMA`):**
```json
{
  "visual_identity": "Regal Rajasthani heritage...",
  "art_medium": "Hand-painted watercolor and gold leaf illustration",
  "rendering_style": "Rich, warm candlelight with intricate archways",
  "colour_palette": [
    { "name": "Royal Maroon", "hex": "#6A1B29" },
    { "name": "Antique Gold", "hex": "#D4AF37" }
  ],
  "decorative_motifs": ["lotus", "peacock", "jharokha arch"],
  "textures": ["handmade cotton paper", "gold foil"],
  "composition_rules": "Keep center 40% clean for typography",
  "typography_space": "Softly lit parchment center"
}
```

### Step 1.5: Stage 1C — Building Image Prompts (`build_prompt_scene`)
- **Files:** `backend/api.py` → `backend/graph1/nodes.py` (`build_prompt_scene()`) → `backend/prompts.py` (`BUILD_PROMPT` + `IMAGE_CLOSING`)
- **Action:** Runs in parallel (`ThreadPoolExecutor`) for each scene. Combines the scene's `visual_direction`, the `style_bible`, and category `motion_elements` (e.g., `"drifting rose petals"`, `"softly flickering candle flames"`).
- **Output:** Produces a clean `image_prompt` string per scene, plus appends `IMAGE_CLOSING` (which enforces *no text / no people* in the generated background artwork).
- **State saved:** `status` becomes `"stage1_done"`.

---

### Step 1.6: Stage 2 — Generating Images (`generateImages`)
- **Frontend:** `frontend/src/services/api.ts` (`generateImages()`) calls `POST /api/generate-images` with:
```json
{
  "invitation_id": "<uuid>",
  "story_driven": true
}
```
- **Backend:** `backend/api.py` (`generate_images_endpoint()` → `run_generate_images_task()` → `_generate_and_layout_single_scene()` → `backend/graph1/nodes.py`: `_generate_one_image()`)
- **Model:** OpenAI `gpt-image-2.5-flare` (`IMAGE_MODEL` in `backend/config.py`).
  - If `story_driven` is `true` and there is a previous scene image, it calls `_client.images.edit(...)` with `CONTINUITY_PREFIX + prompt` and the previous PNG so the style stays consistent.
  - Otherwise, it calls `_client.images.generate(...)`.
- **Post-processing:**
  - Resizes the image to `IMAGE_FINAL_SIZE` and saves it to `media/<invitation_id>/scene_<idx>.png`.
  - Computes/migrates `text_layer` (positioning the text overlay on top of the image).
  - Updates scene `status` to `"done"`.

---

## Part 2: Clicking "Generate Video"

When you click **Generate Video** on a specific scene:

### Step 2.1: Frontend sends Video Request
- **File:** `frontend/src/services/api.ts` (`generateVideo()`)
- **Request:** `POST /api/generate-video`
```json
{
  "invitation_id": "<uuid>",
  "scene_index": 0
}
```

### Step 2.2: Backend claims credits & queues Video Task
- **File:** `backend/api.py` (`generate_video_endpoint()` → `run_generate_video_task()`)
- **Action:** Checks ownership and claims video credits (`try_claim_video_generation`), then queues `run_generate_video_task(invitation_id, scene_index)`.

### Step 2.3: Stage 3 — Vision Analysis & xAI Grok Video Generation
- **Files:** `backend/graph2/nodes.py` (`generate_video_for_scene()`, `analyze_image()`) → `backend/prompts.py` (`ANALYZE_IMAGE`) → `backend/grok.py` (`generate_video()`)
- **What happens:**
  1. If the scene hasn't been analyzed yet, `graph2/nodes.py` can run `ANALYZE_IMAGE` using OpenAI Vision (`gpt-6-luna`) on the generated PNG to decide what should move (e.g., petals, candle flames) while keeping the camera **Static** by default (`_extract_camera_movement()`).
  2. `grok.py` (`generate_video()`) reads `scene_<idx>.png`, converts it to a base64 data URI, and calls **xAI Grok**:
     - **Model:** `grok-imagine-video-1.5-lite` (`VIDEO_MODEL` in `backend/config.py`)
     - **Call:** `client.video.generate(model=VIDEO_MODEL, prompt=video_prompt, image_url=image_data_uri, duration=VIDEO_DURATION, resolution=VIDEO_RESOLUTION)`
  3. Downloads the resulting MP4 from xAI's temporary HTTPS URL and saves it to `media/<invitation_id>/scene_<idx>.mp4`.
  4. Updates the scene state so the frontend's polling picks up `videoUrl` and plays the video.


---

## Part 3: Exact Verbatim Prompts & Where Every Variable Comes From

Below are the **exact prompt templates** sent to OpenAI and xAI Grok, along with where each `{variable}` is populated from.

### 1. `SPLIT_SCENES` (`backend/prompts.py` → `backend/graph1/nodes.py: split_scenes()`)
Sent to: **OpenAI `gpt-6-luna`** (with `SCENES_SCHEMA`)

```text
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
```
**Where variables come from:**
- `{num_scenes}`, `{max_scene_index}`: `_num_scenes(inv)` (`inv.get("num_scenes")`, clamped 1..12).
- `{category_label}`: `normalize_category(...)` in `backend/config.py`.
- `{category_rules_text}`: `get_category_rules()` in `backend/config.py`.
- `{scene_count_rules}`: `_build_scene_count_rules()` in `backend/graph1/nodes.py`.
- `{invitation_json}`: `json.dumps(llm_input)` (the converted frontend invitation details).

---

### 2. `STYLE_BIBLE` (`backend/prompts.py` → `backend/graph1/nodes.py: style_bible()`)
Sent to: **OpenAI `gpt-6-luna`** (with `BIBLE_SCHEMA`)

```text
You are an art director defining ONE shared visual identity for a {category_label}
invitation stationery suite. The artwork is flat 2D digital stationery, never a photo of a card.

Fixed parameters (use exactly as given):
- Art medium: {resolved_art_medium}
- Rendering style: {resolved_rendering_style}
- Motifs to build on: {resolved_motifs}
- Surface textures: {resolved_textures}
- Typography space: {resolved_typography_space}

Rules:
- Rich, layered, premium: use gradients, fine linework, metallic accents and depth.
  Never a plain background with only a thin border and corner ornaments.
- Choose motifs that fit this event category and these invitation details.
  Do not add unrelated motifs (for example technology graphics for a wedding).
- Give a coordinated 5-colour palette (name + hex) with enough contrast for text overlay.
- Composition: calm central area for text; richer detail toward the edges and in one or
  two focal accents; corners must not all be identical.
- No people, no mockups, no text or logos in the artwork.
- User vision overrides: {user_vision}
- User 3-question preferences (honor strongly when provided): {design_answers_note}
- {photorealism_instruction}

Invitation details:
{invitation_json}
```
**Where variables come from:**
- `{resolved_art_medium}`, `{resolved_rendering_style}`, `{resolved_motifs}`, `{resolved_textures}`, `{resolved_typography_space}`: `resolve_style_hierarchy()` in `backend/config.py`.
- `{user_vision}`: User's custom vision/theme text from `inv`.
- `{design_answers_note}`: Answers from `/api/design-questions` (art style, feeling, personal touch).

---

### 3. `BUILD_PROMPT` + `IMAGE_CLOSING` (`backend/prompts.py` → `backend/graph1/nodes.py: build_prompt_scene()`)
Sent to: **OpenAI `gpt-6-luna`** → outputs `image_prompt` → `IMAGE_CLOSING` is appended in code → sent to **OpenAI `gpt-image-2.5-flare`**.

```text
You are an art director writing ONE image-generation prompt for the background artwork of
scene {scene_number} of {num_scenes} (role: {scene_role}) in a {category_label} invitation suite.

STYLE (shared by every scene, follow exactly):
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
{design_answers_block}

MOTION-READY ELEMENTS (required):
Show {motion_elements} clearly visible and caught mid-motion (petals mid-fall, fabric mid-flow,
flames lit, light drifting) so a video model can continue the movement later.
Keep these away from the text area.

LAYOUT:
- Flat 2D portrait artwork, never a photographed card, room or mockup.
- Put the richest detail along the outer edges and in one or two focal accents.
- {typography_space_note}
- Vary the composition from other scenes; do not reuse the same corner ornaments.

Write one vivid prompt of 90 to 140 words describing only what should be visible.
Do not list things to exclude. Output the prompt text only.
```

**Appended in code (`IMAGE_CLOSING`):**
```text
Portrait 9:16. Flat 2D invitation stationery artwork. No text, letters, numbers, words or logos. No people. No card mockups, envelopes or tabletop photography.
```
*(If `story_driven` is true for Scene > 0, `CONTINUITY_PREFIX` is also prepended: `"Use the supplied image as the visual reference. Keep the identical colour palette, lighting, texture and decorative language, but create a NEW composition for the next scene: "`)*

---

### 4. `ANALYZE_IMAGE` (`backend/prompts.py` → `backend/graph2/nodes.py: analyze_image()`)
Sent to: **OpenAI Vision `gpt-6-luna`** (with the generated `scene_<idx>.png` as base64) → outputs JSON containing `grokPrompt` → sent to **xAI `grok-imagine-video-1.5-lite`** (`backend/grok.py: generate_video()`).

```text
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
{
  "objectsDetected": ["..."],
  "keepStationary": ["..."],
  "shouldMove": [
    {
      "object": "name of detected object",
      "reason": "why this object is suitable for motion",
      "motionType": "drift / sway / flicker / shimmer / ripple",
      "direction": "downward / ambient / horizontal breeze",
      "intensity": "subtle / delicate / gentle",
      "speed": "very slow / slow / gentle"
    }
  ],
  "cameraMovement": "Static",
  "animationMode": "selective_object_animation",
  "grokPrompt": "..."
}
```
