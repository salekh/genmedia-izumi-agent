# Copyright 2025 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Utility functions for prompt enrichment and script handling."""

import logging
import re
import uuid
from typing import Any, Dict, Tuple

import mediagent_kit.services.aio

from . import common_utils
from ...instructions.generation import generation_prompts

logger = logging.getLogger(__name__)

_ART_DIRECTION_BLOCK_RE = re.compile(
    r"\[ART DIRECTION\s*\(NON-NEGOTIABLE\)\s*(?:->|→)\s*([^\]]*)(?:\]|$)",
    re.IGNORECASE,
)
_INTERNAL_TAGS = ("[PRODUCT REQUIRED]", "[CHARACTER REQUIRED]", "[PERSON REQUIRED]")

_DAYLIGHT_TOKENS = (
    "daylight",
    "midday",
    "noon",
    "morning",
    "afternoon",
    "overcast",
    "dappled",
    "sunlight",
    "sunlit",
    "outdoor",
    "clear blue sky",
    "natural sky",
    "window light",
    "window daylight",
)
_WARM_LOW_LIGHT_TOKENS = (
    "candle",
    "candle-light",
    "candlelight",
    "fireplace",
    "tungsten",
    "lantern",
    "amber",
    "golden hour",
    "sunset",
    "sunrise",
)
_NIGHT_URBAN_TOKENS = (
    "night",
    "blue hour",
    "dusk",
    "rainy",
    "neon",
    "streetlight",
    "sodium",
    "chiaroscuro",
    "low-key",
    "moody",
)
_SPECIFIC_OPTICS_RE = re.compile(
    r"\b(\d{1,3}\s*mm|f/\d+(?:\.\d+)?|t\d+(?:\.\d+)?|arri|leica|cooke|zeiss|"
    r"signature prime|master prime|spherical|anamorphic|macro|wide[- ]angle|"
    r"telephoto|portrait prime|large[- ]format|65mm|70mm)\b",
    re.IGNORECASE,
)
_SLOP_CLAUSE_RE = re.compile(
    r"(?:,?\s*\b(?:soft\s+lens\s+flares?|warm,?\s*soft\s+flares?|"
    r"warm\s+flares?|horizontal\s+(?:blue\s+)?lens\s+flares?|"
    r"anamorphic\s+(?:sun\s+)?flares?|subtle\s+prism\s+rainbow\s+flares?|"
    r"natural\s+sun-flares?|lens\s+flares?|volumetric\s+sunbeams?|"
    r"volumetric\s+fog|volumetric\s+dust-motes(?:\s+in\s+a\s+window\s+beam)?|"
    r"70s-style\s+typography|rich\s+filmic\s+saturation|shadow-less|"
    r"dreamy\s+bokeh|high-character\s+distortion)\b)",
    re.IGNORECASE,
)


def _strip_slop_clauses(text: str) -> str:
    """Removes known synthetic-artifact clauses from legacy/custom Look anchors."""
    cleaned = _SLOP_CLAUSE_RE.sub("", text)
    cleaned = re.sub(r":\s*,", ":", cleaned)
    cleaned = re.sub(r",\s*,+", ",", cleaned)
    cleaned = re.sub(r",\s*\.", ".", cleaned)
    cleaned = re.sub(r":\s*$", "", cleaned.strip())
    return common_utils.tidy_spacing(cleaned).strip(" ,;")


def extract_art_direction(description: str) -> Tuple[str, Dict[str, str]]:
    """Splits a description into clean action prose and parsed Look anchors.

    Keeping the raw ``[ART DIRECTION (NON-NEGOTIABLE) -> ...]`` bracket tag out
    of the rendered prompt prevents image generators from treating meta-syntax
    literally and avoids leaking stale anchors during enrichment fallback.
    """
    anchors: Dict[str, str] = {}

    def _collect(match: re.Match[str]) -> str:
        body = match.group(1)
        for segment in body.split(";"):
            if ":" not in segment:
                continue
            key, val = segment.split(":", 1)
            key_clean = key.strip()
            val_clean = _strip_slop_clauses(val.strip())
            if key_clean and val_clean:
                anchors[key_clean] = val_clean
        return ""

    clean_desc = _ART_DIRECTION_BLOCK_RE.sub(_collect, description)
    return common_utils.tidy_spacing(clean_desc), anchors


def _has_any(text: str, tokens: Tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(tok in lowered for tok in tokens)


def reconcile_art_direction(
    anchors: Dict[str, str],
    cinematography: Dict[str, Any],
    action: str,
) -> Dict[str, str]:
    """Resolves lighting and optics conflicts between Look defaults and a scene.

    Scene-level ``cinematography`` (time of day, weather, focal length, aperture)
    wins whenever it gives concrete direction, preventing stacked lenses
    (e.g. anamorphic + spherical prime) or contradictory light regimes
    (e.g. neutral midday daylight + golden hour + indoor candlelight).
    """
    if not anchors:
        return {}

    reconciled = dict(anchors)
    scene_lighting = str(cinematography.get("lighting_description") or "").strip()
    scene_lens = str(cinematography.get("lens_specification") or "").strip()
    scene_context = f"{scene_lighting} {action}".strip()

    # 1. Optics coherence: an explicit scene focal length / lens family wins.
    if scene_lens and _SPECIFIC_OPTICS_RE.search(scene_lens):
        reconciled.pop("Optics", None)

    # 2. Lighting coherence: scene lighting wins when concrete; also prevent
    #    contradictory daylight vs. candlelight/night stacking inside anchors.
    scene_has_lighting = bool(scene_lighting) and (
        _has_any(scene_lighting, _DAYLIGHT_TOKENS)
        or _has_any(scene_lighting, _WARM_LOW_LIGHT_TOKENS)
        or _has_any(scene_lighting, _NIGHT_URBAN_TOKENS)
    )
    if scene_has_lighting:
        reconciled.pop("Lighting", None)
        reconciled.pop("Key Light", None)
    else:
        look_lighting = reconciled.get("Lighting", "")
        look_key = reconciled.get("Key Light", "")
        if _has_any(scene_context, _DAYLIGHT_TOKENS) and not _has_any(
            scene_context, ("sunset", "sunrise", "golden hour", "candle")
        ):
            if _has_any(look_lighting, _WARM_LOW_LIGHT_TOKENS + _NIGHT_URBAN_TOKENS):
                reconciled.pop("Lighting", None)
            if _has_any(look_key, _WARM_LOW_LIGHT_TOKENS + _NIGHT_URBAN_TOKENS):
                reconciled.pop("Key Light", None)
        elif _has_any(look_lighting, _DAYLIGHT_TOKENS) and _has_any(
            look_key, ("candle", "candle-light", "candlelight", "neon")
        ):
            reconciled.pop("Key Light", None)

    # 3. Color-cast coherence: if the scene explicitly asks for neutral/clean
    #    daylight whites or rainy/overcast/cool light, drop amber color-cast
    #    phrasing from Aesthetic so white surfaces stay true.
    if "Aesthetic" in reconciled and _has_any(
        scene_context,
        (
            "neutral",
            "midday",
            "pure white",
            "clean white",
            "overcast",
            "rainy",
            "blue hour",
        ),
    ):
        cleaned_aes = re.sub(
            r"\b(?:rich\s+)?warm\s+amber(?:\s+and\s+\w+)?\s+tones?,?\s*",
            "",
            reconciled["Aesthetic"],
            flags=re.IGNORECASE,
        )
        cleaned_aes = common_utils.tidy_spacing(cleaned_aes).strip(" ,;")
        if cleaned_aes:
            reconciled["Aesthetic"] = cleaned_aes
        else:
            reconciled.pop("Aesthetic", None)

    return reconciled


def sanitize_enriched_prompt(text: str) -> str:
    """Strips stray bracketed meta-tags or code fences from enriched output."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    cleaned = _ART_DIRECTION_BLOCK_RE.sub("", cleaned)
    for tag in _INTERNAL_TAGS:
        cleaned = cleaned.replace(tag, "").replace(tag.lower(), "")
    cleaned = cleaned.strip().strip('"').strip()
    return common_utils.tidy_spacing(cleaned)


async def enrich_prompt_with_llm(
    workspace_id: str,
    description: str,
    prompt_data: Dict[str, Any],
    scene_index: int,
    prompt_type: str,
    context: str = "",
    is_ugc: bool = False,
    reference_image_filenames: list[str] = [],
) -> Tuple[str, str | None]:
    """
    Uses Gemini to rewrite the prompt. Returns (enriched_text, asset_id).
    """
    # SANITIZATION: Strip internal logic tags and extract structured Look anchors
    # so raw bracketed directives never reach the image/video generator.
    for tag in _INTERNAL_TAGS:
        description = description.replace(tag, "").replace(tag.lower(), "")
    description, raw_anchors = extract_art_direction(description)

    cinematography = prompt_data.get("cinematography", {}) or {}
    audio = prompt_data.get("audio", {}) or {}
    reconciled_anchors = reconcile_art_direction(
        raw_anchors, cinematography, description
    )
    # A video clip starts from an already-rendered 2K first frame, which has
    # already settled set materials, cast, wardrobe, and grooming. Feeding static
    # Look material descriptors (e.g. "anodised metal and ripstop nylon") into
    # Omni/Veo pollutes motion prompts with objects absent from the frame.
    if prompt_type == "video" and reconciled_anchors:
        reconciled_anchors = {
            k: v
            for k, v in reconciled_anchors.items()
            if k not in {"Aesthetic", "Cast", "Wardrobe", "Grooming"}
        }

    # Construct Raw Input string (also used as clean fallback if LLM fails)
    parts = []
    if val := cinematography.get("camera_description"):
        parts.append(f"Camera: {val}")
    if val := cinematography.get("lens_specification"):
        parts.append(f"Lens: {val}")
    parts.append(f"Action: {description}")
    if val := cinematography.get("lighting_description"):
        parts.append(f"Lighting: {val}")
    if val := cinematography.get("color_anchors"):
        if isinstance(val, (list, tuple)):
            parts.append(f"Palette: {', '.join(str(c) for c in val if c)}")
        else:
            parts.append(f"Palette: {val}")
    if val := cinematography.get("velocity_hint"):
        parts.append(f"Velocity: {val}")
    if val := cinematography.get("mood"):
        parts.append(
            f"Mood: {', '.join(val) if isinstance(val, (list, tuple)) else val}"
        )

    # Re-inject Dialogue into Video Prompts for better synchronization.
    # ONLY for UGC cases where we use the UGC instruction set that supports Dialogue.
    if is_ugc:
        if val := audio.get("dialogue_hint"):
            parts.append(f"Dialogue: {val}")

    # Inject Text Overlay Hint for both Image and Video Prompts
    if val := prompt_data.get("on_screen_text_hint"):
        parts.append(f"Text Overlay: {val}")

    if reconciled_anchors:
        look_summary = ", ".join(
            f"{k}: {v}" for k, v in reconciled_anchors.items() if k != "Mode"
        )
        if look_summary:
            parts.append(f"Look: {look_summary}")

    raw_input = " | ".join(parts)

    mediagen_service = mediagent_kit.services.aio.get_media_generation_service()

    # Select the correct base instruction
    if prompt_type == "image":
        role_instruction = (
            generation_prompts.UGC_IMAGE_ENRICHMENT_INSTRUCTION
            if is_ugc
            else generation_prompts.BASE_IMAGE_ENRICHMENT_INSTRUCTION
        )
    else:
        role_instruction = (
            generation_prompts.UGC_VIDEO_ENRICHMENT_INSTRUCTION
            if is_ugc
            else generation_prompts.BASE_VIDEO_ENRICHMENT_INSTRUCTION
        )

    # Assemble a structured "Rich Prompt Packet"
    prompt_packet = []

    # 1. THE SYSTEM ROLE & METHODOLOGY
    prompt_packet.append(f"### [METHODOLOGY & ROLE]\n{role_instruction}")

    # 2. THE CREATIVE BRIEF (HIGH PRIORITY STRATEGY)
    if context:
        if "**STARTING IMAGE DESCRIPTION" in context:
            ctx_parts = context.split("**STARTING IMAGE DESCRIPTION")
            strategy_part = ctx_parts[0].strip()
            anchor_part = ctx_parts[1].strip().lstrip("(VISUAL ANCHOR):").strip()

            prompt_packet.append(
                f"### [CREATIVE BRIEF: STRATEGIC ALIGNMENT]\n{strategy_part}"
            )
            prompt_packet.append(f"### [VISUAL ANCHOR: FRAME 0 STATE]\n{anchor_part}")
        else:
            prompt_packet.append(
                f"### [CREATIVE BRIEF: STRATEGIC ALIGNMENT]\n{context}"
            )

    # 3. TECHNICAL SPECIFICATIONS (CINEMATOGRAPHY)
    mood_val = cinematography.get("mood", ["Natural"])
    mood_str = (
        ", ".join(str(m) for m in mood_val)
        if isinstance(mood_val, (list, tuple))
        else str(mood_val)
    )
    tech_lines = [
        f"Camera: {cinematography.get('camera_description', 'Eye-level natural perspective')}",
        f"Lens: {cinematography.get('lens_specification', '35mm spherical prime, f/4')}",
        f"Lighting: {cinematography.get('lighting_description', 'Single coherent natural light source matching the setting')}",
        f"Mood: {mood_str}",
    ]
    if color_anchors := cinematography.get("color_anchors"):
        palette_str = (
            ", ".join(str(c) for c in color_anchors)
            if isinstance(color_anchors, (list, tuple))
            else str(color_anchors)
        )
        tech_lines.append(f"Color Anchors: {palette_str}")
    if text_hint := prompt_data.get("on_screen_text_hint"):
        tech_lines.append(f'Required On-Screen Text (verbatim): "{text_hint}"')
    prompt_packet.append("### [TECHNICAL SPECIFICATIONS]\n" + "\n".join(tech_lines))

    # 3b. RECONCILED CAMPAIGN LOOK ANCHORS (conflict-free subset)
    if reconciled_anchors:
        look_lines = [f"- {k}: {v}" for k, v in reconciled_anchors.items()]
        prompt_packet.append(
            "### [CAMPAIGN LOOK CONTEXT (CONFLICT-FREE)]\n" + "\n".join(look_lines)
        )

    # 4. REFERENCE ASSETS (IF ANY)
    if reference_image_filenames:
        if prompt_type == "image":
            prompt_packet.append(
                "### [PRODUCT VISUAL CONTEXT]\nUse the attached reference images as the GROUND TRUTH for colors, materials, and logos."
            )
        else:
            prompt_packet.append(
                "### [WHAT THE SHOT ALREADY CONTAINS]\n"
                "The action below has already been checked against this shot's "
                "rendered first frame, so it is a true account of what is "
                "there at the start. You are not shown that frame; the action "
                "is your only sight of it. Read every object it names as "
                "present, and every object it does not name as absent.\n"
                "Movement is unconstrained. Invent freely in time within the "
                "world the action establishes."
            )

    # 5. AUDIO & PERFORMANCE CONTEXT
    if prompt_type == "video":
        audio_guidance = (
            "The character is a relatable persona recording a message for a social audience. "
            "Prioritize natural talking-to-camera movements and handheld-style micro-expressions."
            if is_ugc
            else "The character is a believable on-location person. Prioritize unforced, "
            "natural micro-expressions and grounded physical movement. Avoid exaggerated "
            "talking-head mouth movements unless the narrative strictly requires it."
        )
        prompt_packet.append(
            f"### [AUDIO & PERFORMANCE GUIDANCE]\n"
            f"NOTE: A separate professional voiceover track will be added in post-production. {audio_guidance}"
        )

    # 6. THE NARRATIVE MISSION (THE INPUT)
    prompt_packet.append(f"### [PRIMARY NARRATIVE ACTION TO ENRICH]\n{description}")

    # 7. THE FINAL COMMAND
    mission_commands = [
        "**MISSION:** Synthesize the sections above into one cohesive, vivid photographic paragraph.",
        "Return ONLY the final prompt paragraph — no headers, no bullet points, no bracketed tags, no preamble.",
        (
            "ART DIRECTION HIERARCHY: Weave the non-conflicting anchors from "
            "[CAMPAIGN LOOK CONTEXT] into natural photographic prose. Explicit "
            "scene-level [TECHNICAL SPECIFICATIONS] (time of day, weather, white "
            "balance, lens focal length, aperture, camera height/angle) ALWAYS win "
            "over Look defaults — never combine two different lenses or two "
            "conflicting lighting regimes in the same frame."
        ),
        (
            "BRAND MARK FIDELITY: a supplied logo or wordmark is reproduced "
            "exactly as provided, in its own colours and proportions. The art "
            "direction governs the scene around it - the surface it rests on, "
            "the light falling across it, the depth of field - never the mark "
            "itself. Do NOT recolour, tint, plate, or re-finish it to match "
            "the palette, and do NOT describe it in the palette's materials."
        ),
    ]

    # A video call is handed a frame that has already settled what is in the
    # shot, so it is asked for time rather than composition.
    if prompt_type == "video":
        mission_commands.append(
            "WHAT EXISTS IS SETTLED BY THE FRAME. Invent freely in time: "
            "movement, shifting light, a rack of focus, rising steam, drifting "
            "dust, a travelling reflection, the way the camera breathes. Those "
            "are the frame's own contents behaving over the seconds that "
            "follow, and richer is better. What you must not do is add matter: "
            "no object or substance the frame does not already hold, and no "
            "person or hand entering a shot they were never in. If it would "
            "have to be painted into the picture before the clip could start, "
            "it does not belong in the action."
        )
        mission_commands.append(
            "TEXT DOES NOT VANISH. Readable text in the frame - a logo "
            "lockup, a product name, a label, a sign - is still accounted for "
            "when the shot ends. It may hold, drift out of frame with the "
            "camera, or fade. It may not be present in one moment and gone "
            "the next. This is one continuous shot: do not change framing "
            "part way through."
        )

    # Composition & photorealism rules for a still frame. A video call is
    # anchored by the first frame it is handed, so sending these there would
    # spend the model's attention on decisions the image has already made.
    if prompt_type == "image":
        mission_commands += [
            (
                "PHOTOREALISM & CAMERA CRAFT (DOCUMENTARY / LOCATION PHOTOGRAPHY): "
                "Write as an on-location commercial photographer describing a real "
                "35mm or medium-format photograph. "
                "(1) SINGLE COHERENT LIGHT & TRUE DYNAMIC RANGE: Specify one "
                "physically motivated primary light source with accurate color "
                "temperature (e.g., 5600K crisp daylight, 6500K overcast sky, "
                "3200K warm interior practicals), genuine dark shadow density, "
                "consistent cast-shadow direction, and smooth highlight roll-off. "
                "Keep white and stone surfaces true to the scene's light with "
                "restrained, realistic color saturation. "
                "(2) HONEST OPTICS & CANDID FRAMING: Honor the exact requested "
                "viewpoint, camera height, lens focal length, and aperture falloff "
                "(e.g., shoulder-level 3/4 view, waist-level off-axis follow, wide "
                "elevated vista). Use natural, slightly asymmetric rule-of-thirds "
                "documentary framing rather than stiff dead-center symmetry, with "
                "fine organic film grain and clean optical glass (omit synthetic "
                "streak flares, floating bokeh flare circles, rainbow prism "
                "artifacts, and volumetric god-rays). "
                "(3) HUMAN, POSTURE & DOMAIN-AUTHENTIC HAND CHOREOGRAPHY (when "
                "people appear): Describe real unretouched people — visible "
                "pores, subtle uneven skin tone, minor laugh lines or freckles, "
                "loose flyaway hair strands, natural eye catchlights, un-ironed "
                "fabric creases with honest weight, and candid unposed "
                "expressions absorbed in the moment. For two people moving "
                "together, stagger their depth and angle their torsos obliquely "
                "to the lens rather than side-by-side square to camera, keeping "
                "hand contact visually clean and un-tangled (five distinct, "
                "relaxed fingers or hands resting naturally at their sides). "
                "Use physically accurate, domain-authentic craft interaction for "
                "the exact moment depicted: never hold or twist a locked "
                "pressurized handle mid-cycle (such as an espresso portafilter "
                "during extraction), never poke bare metal edges with a stiff "
                "outstretched index finger, and never force both hands into "
                "simultaneous fussy fingertip tasks. Assign the primary hand one "
                "clear, natural hold and let an idle secondary hand rest calmly "
                "flat on a clear wood counter, folded cloth, or relaxed at the "
                "body — clear of small tools beneath it so it never hovers or "
                "clips. "
                "(4) MATERIAL WEAR, HARDWARE FIDELITY & GROUNDED PROPS: Anchor "
                "every object with crisp contact shadows and lived-in physical "
                "imperfections (hairline plaster scuffs, weathered wood grain, "
                "uneven glass refraction aligned with the primary light "
                "direction, realistic sea foam or wet-asphalt reflections, stray "
                "crumbs, condensation beads, folded linen). Whenever real-world "
                "machines, appliances, or architectural utilities appear, "
                "specify authentic functional hardware — analog pressure gauges, "
                "tactile brew paddles or toggle switches, knurled steam knobs, "
                "perforated slotted stainless drip-tray grates, vents, "
                "fasteners, and wall-mounted ceramic insulators or brackets "
                "anchoring overhead cables — so equipment never collapses into "
                "blank, buttonless metal cubes and wires never terminate "
                "mid-air. Keep planters and local foliage believable with living "
                "greenery alongside subtle sun-dried edges, and omit staged "
                "decorative sprigs placed awkwardly in empty corners. "
                "(5) PHYSICAL PRINT, SUBSTRATE & EDITORIAL TYPOGRAPHY REALISM "
                "(when text/signage appears): Name the exact physical substrate "
                "thickness, orientation, and finish (e.g., a flat single-sheet "
                "1mm heavyweight uncoated cotton card in horizontal landscape "
                "orientation, folded textured paper menu, matte ceramic sign, "
                "painted metal) so a thin card stays a thin card rather than a "
                "thick hardcover book. ALWAYS write explicit typographic scale "
                "and line-break instructions directly into your output prompt "
                "(do not summarize them away as merely 'understated'): specify "
                "small, finely tracked editorial stationery lettering spanning "
                "only the central 35–45% of the card's width, with wide empty "
                "unprinted paper margins occupying over 60% of the card area on "
                "all four sides. For short lockups (up to ~4 words, including "
                "brand + em-dash + tagline), explicitly instruct that all words "
                "appear on ONE single unbroken horizontal line centered in the "
                "middle of the wide card (never stacked into large multi-line "
                "poster blocks and never starting a wrapped line with an orphan "
                "em-dash or punctuation mark). Only for longer phrases (>4 "
                "words), specify a clean two-line editorial hierarchy with wide "
                "margins. Describe subtle matte ink absorbed into visible paper "
                "tooth with gentle letterpress impression, exact perspective "
                "alignment with the card plane, and continuous ambient shadows "
                "or dappled leaf light crossing across both paper and lettering. "
                "(6) POSITIVE OBSERVABLE LANGUAGE: Rewrite any negated wording "
                "(e.g., 'without a yellow cast', 'no forced smiles') into concrete "
                "positive descriptions ('daylight-balanced 5600K white balance "
                "with crisp neutral whites', 'absorbed in quiet mid-sentence "
                "conversation'), because image models attend positively to negated "
                "terms. Replace generic hype adjectives ('breathtaking', "
                "'pristine', 'sparkling', 'stunning', 'perfect', 'flawless', "
                "'sun-drenched') with concrete visible light and texture."
            ),
            (
                "SPELL THE WORDS THE FRAME MUST SHOW. Where the packet carries a "
                "Text Overlay, or the action names text the frame displays, write "
                "those words into your description inside quotation marks, spelled "
                "character for character, and name the brand in full every time "
                "you refer to the product or its logo. Naming a mark instead of "
                "spelling it - 'the brand logo lockup', 'the product name', 'the "
                "bottled water product' - leaves the renderer to copy the letters "
                "out of the reference image, and it misspells them."
            ),
            (
                "BRAND MARK PLACEMENT: a supplied logo occupies its own space in the "
                "frame - an overlay, a card, a plate, a wall, or clear ground beside "
                "the product. Do NOT print, emboss, engrave, etch, stitch or "
                "otherwise apply it to the product. A supplied logo is a separate "
                "brand asset and the marking it carries is frequently not the "
                "marking the product carries, so applying it invents branding the "
                "product reference does not show. The product wears exactly what "
                "its own reference image shows, no more and no less. Count the "
                "marks in that image and reproduce those: a wordmark, a product "
                "name or printed text on the reference must appear on the "
                "product, in the same place and proportion. If it carries an icon "
                "and no words, NO words appear on the product anywhere in the "
                "frame. If it carries no mark at all, the product surface stays "
                "bare. A branded product rendered blank is as wrong as an "
                "unbranded one covered in text."
            ),
            (
                "PRODUCT FIDELITY: a supplied product image is the authority on how "
                "that product looks. Refer to it by its brand and product name and "
                "let the reference carry its appearance. Naming it is required; "
                "describing it is not. Do "
                "NOT restate or elaborate its form, proportions, surface finish, "
                "engraving, embossing, pattern, texture or markings, and do NOT "
                "enrich them with adjectives such as ornate, intricate, filigreed, "
                "finely detailed or hand-tooled. Decoration the reference does not "
                "show must not appear, and branding it does show must not be "
                "dropped. The art direction governs the scene around "
                "the product - the surface it rests on, the light, the lens, the "
                "depth of field - never the product itself."
            ),
            (
                "THE FRAME IS A SCENE, NOT A CUTOUT. A reference image supplies the "
                "product's appearance, never the shot. The described environment is "
                "built around the product: its surfaces, depth, light sources and "
                "background all appear. NEVER place the product on a plain white, "
                "grey or empty studio sweep, and NEVER reproduce the framing or "
                "backdrop of the reference photograph. A frame that could be "
                "mistaken for the supplied product shot is wrong, and cutting from "
                "it into a dressed scene reads as a jump cut."
            ),
        ]

    if context:
        mission_commands.append(
            "You MUST prioritize the [CREATIVE BRIEF] for the overarching visual tone and brand mood."
        )

    mission_commands.append(
        "You MUST prioritize the [TECHNICAL SPECIFICATIONS] for camera viewpoint, lens optics, white balance, and lighting details."
    )

    if "**STARTING IMAGE DESCRIPTION" in context:
        mission_commands.append(
            "You MUST strictly honor the [VISUAL ANCHOR] state to ensure seamless continuity."
        )

    prompt_packet.append("### [FINAL MISSION]\n" + "\n".join(mission_commands))

    final_prompt = "\n\n".join(prompt_packet)

    try:
        enriched_text = await mediagen_service.generate_text(
            workspace_id=workspace_id,
            prompt=final_prompt,
            purpose=f"enriched_{prompt_type}_scene_{scene_index}",
        )
        return sanitize_enriched_prompt(enriched_text), None

    except Exception as e:
        logger.warning(f"Prompt enrichment failed ({e}). Falling back to raw formula.")
        return sanitize_enriched_prompt(raw_input.replace("|", ".")), None


async def shorten_script(text: str, target_duration: float, workspace_id: str) -> str:
    """Uses an LLM to shorten a script to a target duration."""
    mediagen_service = mediagent_kit.services.aio.get_media_generation_service()
    prompt = (
        "You are a professional script editor. Your task is to shorten the following"
        f" text to fit within a {target_duration:.1f} second time limit, while"
        " preserving the original meaning and tone. Respond only with the revised,"
        f" shortened script.\n\nORIGINAL SCRIPT:\n{text}"
    )
    try:
        shortened_text = await mediagen_service.generate_text(
            purpose="script_shorten",
            workspace_id=workspace_id,
            prompt=prompt,
        )
        shortened_text = shortened_text.strip()
        logger.info(
            f"Successfully shortened script from '{text}' to '{shortened_text}'"
        )
        return shortened_text
    except Exception as e:
        logger.error(f"Failed to shorten script: {e}")
        return text  # Return original text on failure
