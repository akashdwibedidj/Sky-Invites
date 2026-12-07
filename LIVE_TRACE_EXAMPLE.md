# Live End-to-End Trace (1-Scene Test)

Exact input prompts and outputs from a real run using sample_input.json (num_scenes=1).

---

## Step 1: scene_plan (Model: gpt-6-luna)

### Prompt Sent
`	ext
You are a creative director for luxury invitation stationery videos.

Divide the invitation details into exactly 1 scenes for a Wedding invitation.
Use zero-based scene_index values 0 to 0.

CATEGORY GUIDANCE:
- Category: Wedding
- Identity scene: Groom & bride names as heading, subheading 'Wedding Celebration', kicker 'Together with their families' (only if families/parents are mentioned).
- Programme scenes: Ceremonies, highlights, and agenda items (e.g. Sangeet, Ceremony, Reception). Combine related items. Only include supplied events.
- Logistics scene: Date, time, venue, address. Only include supplied facts.
- Closing scene: Warm closing sentiment plus RSVP details if supplied in the input.

SCENE PLAN (follow this allocation):
- Scene 0 (Complete invitation): identity, hosts, event title, programme, date, time, venue, address and RSVP, organised into clear text groups.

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
{
  "invitation_type": "wedding",
  "bride_name": "Priya Sharma",
  "groom_name": "Arjun Mehta",
  "events": [
    {
      "name": "Mehendi",
      "date": "2027-02-14",
      "time": "5:00 PM",
      "venue": "Taj Falaknuma Palace, Hyderabad"
    },
    {
      "name": "Sangam",
      "date": "2027-02-15",
      "time": "7:00 PM",
      "venue": "ITC Kohenur, Hyderabad"
    },
    {
      "name": "Wedding",
      "date": "2027-02-16",
      "time": "11:00 AM",
      "venue": "Taj Falaknuma Palace, Hyderabad"
    }
  ],
  "style_description": "Royal Nizam-era grandeur with lush florals, golden arches, candlelight, and deep jewel tones \u2014 think Mughal opulence meets modern luxury.",
  "num_scenes": 1,
  "transition_type": "fade",
  "theme": "Royal Mughal",
  "style": "Cinematic Luxury",
  "story_mode": false
}
`

### Output Returned
`json
{
  "scenes": [
    {
      "scene_index": 0,
      "scene_role": "complete_invitation",
      "scene_purpose": "Introduce the couple and present all supplied wedding celebrations and their logistics.",
      "visual_direction": "Royal Nizam-era grandeur: lush florals frame gilded Mughal arches, with warm candlelight and deep jewel tones. Cinematic luxury, no text in the artwork.",
      "text_data": {
        "kicker": "",
        "heading": "Priya Sharma & Arjun Mehta",
        "subheading": "Wedding Celebration",
        "body_lines": [
          "Mehendi — 2027-02-14 · 5:00 PM · Taj Falaknuma Palace, Hyderabad",
          "Sangam — 2027-02-15 · 7:00 PM · ITC Kohenur, Hyderabad",
          "Wedding — 2027-02-16 · 11:00 AM · Taj Falaknuma Palace, Hyderabad"
        ],
        "details": [],
        "date": "",
        "time": "",
        "venue": "",
        "footer": ""
      }
    }
  ]
}
`

---

## Step 2: style_bible (Model: gpt-6-luna)

### Prompt Sent
`	ext
You are an art director defining ONE shared visual identity for a Wedding
invitation stationery suite. The artwork is flat 2D digital stationery, never a photo of a card.

Fixed parameters (use exactly as given):
- Art medium: Mughal miniature illustration and fine gouache stationery artwork
- Rendering style: Ornamental arched borders, gold-foil detailing, regal symmetrical stationery framing
- Motifs to build on: floral jali lattice, ornate mughal arch, delicate lotus motifs, burnished gold leaf trim
- Surface textures: handmade deckled-edge cotton rag paper, embossed gold foil
- Typography space: Upper-to-center generous low-contrast negative space framed by decorative arch borders

Rules:
- Rich, layered, premium: use gradients, fine linework, metallic accents and depth.
  Never a plain background with only a thin border and corner ornaments.
- Choose motifs that fit this event category and these invitation details.
  Do not add unrelated motifs (for example technology graphics for a wedding).
- Give a coordinated 5-colour palette (name + hex) with enough contrast for text overlay.
- Composition: calm central area for text; richer detail toward the edges and in one or
  two focal accents; corners must not all be identical.
- No people, no mockups, no text or logos in the artwork.
- User vision overrides: Royal Nizam-era grandeur with lush florals, golden arches, candlelight, and deep jewel tones — think Mughal opulence meets modern luxury.; Cinematic Luxury
- User 3-question preferences (honor strongly when provided): None specified
- NO PHOTOREALISM: illustrated or designed stationery artwork, not a photograph of a card or room.

Invitation details:
{
  "invitation_type": "wedding",
  "bride_name": "Priya Sharma",
  "groom_name": "Arjun Mehta",
  "events": [
    {
      "name": "Mehendi",
      "date": "2027-02-14",
      "time": "5:00 PM",
      "venue": "Taj Falaknuma Palace, Hyderabad"
    },
    {
      "name": "Sangam",
      "date": "2027-02-15",
      "time": "7:00 PM",
      "venue": "ITC Kohenur, Hyderabad"
    },
    {
      "name": "Wedding",
      "date": "2027-02-16",
      "time": "11:00 AM",
      "venue": "Taj Falaknuma Palace, Hyderabad"
    }
  ],
  "style_description": "Royal Nizam-era grandeur with lush florals, golden arches, candlelight, and deep jewel tones \u2014 think Mughal opulence meets modern luxury.",
  "num_scenes": 1,
  "transition_type": "fade",
  "theme": "Royal Mughal",
  "style": "Cinematic Luxury",
  "story_mode": false
}
`

### Output Returned
`json
{
  "visual_identity": "A unified Royal Mughal wedding stationery identity with Nizam-era grandeur: cinematic jewel-toned florals, luminous golden arches, and refined modern luxury. Keep the artwork purely illustrated and decorative, with no people, text, logos, mockups, or photorealistic elements.",
  "art_medium": "Mughal miniature illustration and fine gouache stationery artwork",
  "rendering_style": "Ornamental arched borders, gold-foil detailing, regal symmetrical stationery framing",
  "colour_palette": [
    {
      "name": "Midnight Peacock",
      "hex": "#123C3A"
    },
    {
      "name": "Nizam Emerald",
      "hex": "#17634F"
    },
    {
      "name": "Royal Garnet",
      "hex": "#782D42"
    },
    {
      "name": "Burnished Gold",
      "hex": "#C49A4A"
    },
    {
      "name": "Warm Parchment",
      "hex": "#F3E9D5"
    }
  ],
  "decorative_motifs": [
    "Floral jali lattice worked into layered side panels, densest toward the outer edges",
    "A grand Mughal arch with burnished gold leaf trim, scalloped cusps, and fine engraved linework",
    "Delicate lotus motifs woven among lush miniature roses and trailing jewel-toned foliage",
    "Small stylized candle-flame accents nestled in the ornament, suggesting a soft golden glow without depicting a realistic room",
    "Asymmetric corner flourishes: a fuller floral spray at one upper corner balanced by a smaller lotus-and-vine accent at the opposite lower corner"
  ],
  "textures": [
    "Handmade deckled-edge cotton rag paper, rendered as a subtle illustrated paper grain rather than a photographed surface",
    "Embossed gold foil with fine engraved highlights and restrained metallic shimmer",
    "Layered gouache washes and delicate miniature-style linework in the floral and lattice details"
  ],
  "composition_rules": "Create a richly layered, flat 2D stationery artwork, not an image of a card. Frame a calm, generous upper-to-center text area in warm parchment tones within the ornate arch; keep it low-contrast in decoration but clear enough for dark text overlay. Concentrate the most intricate jali, florals, and gold detailing along the sides and lower edge, with one or two luminous focal accents. Preserve overall regal symmetry while varying the corner arrangements so they are not identical. Use tonal gradients and overlapping illustrated layers for depth, keeping the central field uncluttered.",
  "typography_space": "Reserve generous low-contrast negative space from the upper to central area, framed by decorative arch borders. Keep lattice, floral sprays, and gold ornament outside this field so invitation text can be overlaid with strong legibility.",
  "category": "wedding",
  "photorealism": false
}
`

---

## Step 3: build_prompt_scene (Model: gpt-6-luna)

### Prompt Sent
`	ext
You are an art director writing ONE image-generation prompt for the background artwork of
scene 1 of 1 (role: Identity) in a Wedding invitation suite.

STYLE (shared by every scene, follow exactly):
- Medium: Mughal miniature illustration and fine gouache stationery artwork
- Rendering: Ornamental arched borders, gold-foil detailing, regal symmetrical stationery framing
- Palette: Midnight Peacock (#123C3A), Nizam Emerald (#17634F), Royal Garnet (#782D42), Burnished Gold (#C49A4A), Warm Parchment (#F3E9D5)
- Motifs: Floral jali lattice worked into layered side panels, densest toward the outer edges, A grand Mughal arch with burnished gold leaf trim, scalloped cusps, and fine engraved linework, Delicate lotus motifs woven among lush miniature roses and trailing jewel-toned foliage, Small stylized candle-flame accents nestled in the ornament, suggesting a soft golden glow without depicting a realistic room, Asymmetric corner flourishes: a fuller floral spray at one upper corner balanced by a smaller lotus-and-vine accent at the opposite lower corner
- Textures: Handmade deckled-edge cotton rag paper, rendered as a subtle illustrated paper grain rather than a photographed surface, Embossed gold foil with fine engraved highlights and restrained metallic shimmer, Layered gouache washes and delicate miniature-style linework in the floral and lattice details
- Identity: A unified Royal Mughal wedding stationery identity with Nizam-era grandeur: cinematic jewel-toned florals, luminous golden arches, and refined modern luxury. Keep the artwork purely illustrated and decorative, with no people, text, logos, mockups, or photorealistic elements.

THIS SCENE:
- Purpose: Introduce the couple and present all supplied wedding celebrations and their logistics.
- Composition: Grand symmetrical stationery framing with majestic header and footer border motifs. Prominent, uncluttered upper-to-center negative space specifically reserved for the primary names and celebration title.
- Direction: stationery background artwork


MOTION-READY ELEMENTS (required):
Show drifting rose petals, flowing sheer silk ribbon, softly flickering candle flames clearly visible and caught mid-motion (petals mid-fall, fabric mid-flow,
flames lit, light drifting) so a video model can continue the movement later.
Keep these away from the text area.

LAYOUT:
- Flat 2D portrait artwork, never a photographed card, room or mockup.
- Put the richest detail along the outer edges and in one or two focal accents.
- Reserve generous low-contrast negative space from the upper to central area, framed by decorative arch borders. Keep lattice, floral sprays, and gold ornament outside this field so invitation text can be overlaid with strong legibility.
- Vary the composition from other scenes; do not reuse the same corner ornaments.

Write one vivid prompt of 90 to 140 words describing only what should be visible.
Do not list things to exclude. Output the prompt text only.
`

### Output Returned
`	ext
Flat 2D portrait stationery artwork in Mughal miniature illustration and fine gouache, on warm parchment with subtle illustrated cotton-rag grain. A majestic symmetrical Nizam-era arch frames a generous, low-contrast upper-to-center parchment field reserved for names, celebration title, and event details. Scalloped cusps, fine engraved linework, and restrained burnished-gold foil define the arch; floral jali lattice and layered jewel-toned foliage enrich the outer side panels. A lush rose-and-lotus spray crowns the upper-left corner, balanced by a smaller lotus-and-vine flourish at lower right. Midnight peacock, Nizam emerald, royal garnet, and gold blooms cluster along the edges. At the margins, rose petals drift mid-fall, sheer silk ribbon curls in flowing motion, and tiny candle flames flicker with soft golden light. Ornamental header and footer motifs complete the regal frame.
`

---

## Step 4: generate_image (Model: gpt-image-2.5-flare)

### Prompt Sent
`	ext
Flat 2D portrait stationery artwork in Mughal miniature illustration and fine gouache, on warm parchment with subtle illustrated cotton-rag grain. A majestic symmetrical Nizam-era arch frames a generous, low-contrast upper-to-center parchment field reserved for names, celebration title, and event details. Scalloped cusps, fine engraved linework, and restrained burnished-gold foil define the arch; floral jali lattice and layered jewel-toned foliage enrich the outer side panels. A lush rose-and-lotus spray crowns the upper-left corner, balanced by a smaller lotus-and-vine flourish at lower right. Midnight peacock, Nizam emerald, royal garnet, and gold blooms cluster along the edges. At the margins, rose petals drift mid-fall, sheer silk ribbon curls in flowing motion, and tiny candle flames flicker with soft golden light. Ornamental header and footer motifs complete the regal frame. Portrait 9:16. Flat 2D invitation stationery artwork. No text, letters, numbers, words or logos. No people. No card mockups, envelopes or tabletop photography. Leave this area clear for typography: Reserve generous low-contrast negative space from the upper to central area, framed by decorative arch borders. Keep lattice, floral sprays, and gold ornament outside this field so invitation text can be overlaid with strong legibility.
`

### Output Returned
`	ext
F:\Projects\sky-invites\media\trace_8fc8500d\scene_0.png
`

---

## Step 5: analyze_image (Model: gpt-6-luna)

### Prompt Sent
`	ext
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
`

### Output Returned
`	ext
{
  "objectsDetected": [
    "ornate floral border",
    "loose rose petals",
    "peacock",
    "candle flames",
    "pink decorative ribbons",
    "central parchment panel"
  ],
  "keepStationary": [
    "ornate floral border and frame",
    "architectural arch and side columns",
    "peacock",
    "pink decorative ribbons",
    "central parchment panel and its textured negative space",
    "all flowers, foliage, and other decorative details"
  ],
  "shouldMove": [
    {
      "object": "loose rose petals",
      "reason": "The detached petals can drift gently without changing the fixed floral arrangements or overall composition.",
      "motionType": "drift",
      "direction": "downward",
      "intensity": "delicate",
      "speed": "very slow"
    },
    {
      "object": "candle flames",
      "reason": "The visible flames can flicker softly while their candle holders and surrounding artwork remain still.",
      "motionType": "flicker",
      "direction": "ambient",
      "intensity": "subtle",
      "speed": "slow"
    }
  ],
  "cameraMovement": "Static",
  "animationMode": "selective_object_animation",
  "grokPrompt": "Use the input image as the source first frame for image-to-video animation, preserving it with 100% fidelity; do not generate a new scene. Keep the camera completely locked and static, with zero zoom in or zoom out. Animate only the existing detached rose petals with a delicate, very slow downward drift and the visible candle flames with a soft, natural flicker. Let each motion return seamlessly to its original state so the first and last frames are identical. Keep all borders, arch, ribbons, flowers, peacock, parchment texture, typography negative space, colors, proportions, and composition exactly fixed. No cuts, transitions, morphing, warping, new objects, or human figures. Portrait 9:16, completely static locked camera, no zoom in or out, first and last frames identical, subtle ambient motion."
}
`

---

## Step 6: analyze_image (Model: gpt-6-luna)

### Prompt Sent
`	ext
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
`

### Output Returned
`	ext
{
  "objectsDetected": [
    "Loose rose petals",
    "Candle flames",
    "Floral motifs and foliage",
    "Peacock",
    "Ornate arch and border",
    "Parchment center"
  ],
  "keepStationary": [
    "Ornate arch, borders, and architectural panels",
    "Floral motifs and foliage",
    "Peacock",
    "Parchment texture and central negative space for typography",
    "All other decorative elements and composition"
  ],
  "shouldMove": [
    {
      "object": "Loose rose petals",
      "reason": "The scattered detached petals can drift gently without moving the fixed floral arrangements or changing the composition.",
      "motionType": "drift",
      "direction": "downward",
      "intensity": "delicate",
      "speed": "very slow"
    },
    {
      "object": "Candle flames",
      "reason": "The visible flames can flicker softly in place while their lamps and surrounding artwork remain unchanged.",
      "motionType": "flicker",
      "direction": "ambient",
      "intensity": "subtle",
      "speed": "slow"
    }
  ],
  "cameraMovement": "Static",
  "animationMode": "selective_object_animation",
  "grokPrompt": "Use the input image as the source first frame for image-to-video animation, preserving it with 100% fidelity; do not generate a new scene. Keep the camera completely locked and static, with zero zoom in or zoom out. Let only the scattered loose rose petals drift delicately downward and the existing candle flames flicker softly in place, with smooth, natural ambient motion that returns precisely to the starting state. The first and last frames must be identical. Keep all borders, frames, floral arrangements, peacock, parchment texture, typography negative space, colors, proportions, and composition exactly fixed. No cuts, transitions, morphing, warping, new objects, or human figures. Portrait 9:16, completely static locked camera, no zoom in or out, first and last frames identical, subtle ambient motion."
}
`

---

## Step 7: grok_generate_video (Model: grok-imagine-video-1.5-lite)

### Prompt Sent
`	ext
Use the input image as the source first frame for image-to-video animation, preserving it with 100% fidelity; do not generate a new scene. Keep the camera completely locked and static, with zero zoom in or zoom out. Let only the scattered loose rose petals drift delicately downward and the existing candle flames flicker softly in place, with smooth, natural ambient motion that returns precisely to the starting state. The first and last frames must be identical. Keep all borders, frames, floral arrangements, peacock, parchment texture, typography negative space, colors, proportions, and composition exactly fixed. No cuts, transitions, morphing, warping, new objects, or human figures. Portrait 9:16, completely static locked camera, no zoom in or out, first and last frames identical, subtle ambient motion.
`

### Output Returned
`	ext
F:\Projects\sky-invites\media\trace_8fc8500d\scene_0.mp4
`
