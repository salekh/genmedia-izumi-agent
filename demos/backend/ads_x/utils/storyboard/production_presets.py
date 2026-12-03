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

"""Art direction presets for the storyboard agent.

This module holds two structures with distinct roles.

PRODUCTION_ENCYCLOPEDIA catalogues the available options, keyed by style mode
and then by axis (brand aesthetics, character, product macro, environment,
cinematography, illumination, sonic landscape, fidelity guards). It is never
sent to a model in full. It provides the set of valid values offered when a
reviewer edits a Look through `set_look`, and its FIDELITY_GUARDS entries are
copied into every recipe.

PRODUCTION_LOOKS defines curated combinations drawn from those axes. Each
Look's `recipe` selects one value per axis so that a campaign renders with a
consistent visual identity rather than an arbitrary mix of lens, lighting and
wardrobe. `tones` and `keywords` are used for matching only; `description` is
the text shown to the selector model.

A Look is applied as follows:

    recommend_production_recipe selects one Look per campaign
      -> its recipe is stored in state as `master_production_recipe`
      -> _build_art_direction_block appends the recipe's anchors to each
         scene's first-frame and video description
      -> enrichment renders those anchors as prose for Imagen and Veo

`sonic_landscape` is excluded from the art-direction block and supplies the
background music brief instead.

`product_mode` provides substitute styling for campaigns without a person on
screen. Omitting the character block alone is insufficient, because the
general styling may also assume a subject (butterfly lighting, catchlights,
sweat), which directs the renderer towards a face that is not in frame.
"""

from typing import Dict, Any

# --- PRODUCTION ENCYCLOPEDIA ---

PRODUCTION_ENCYCLOPEDIA: Dict[str, Any] = {
    "COMMERCIAL_PREMIUM": {
        "BRAND_AESTHETICS": {
            "luxury_heritage": "Deep mahogany, brushed brass, matte wool and velvet textures, low-key directional lighting, understated permanence.",
            "tech_minimalism": "Monochromatic matte whites and cool greys, bead-blasted aluminum, frosted glass, subtle cool shadow falloff.",
            "vibrant_cpg": "Crisp color-block styling, clean graphic shadows, rich true-to-life pigment, rhythmic editing.",
            "organic_wellness": "Earthy unbleached linens, diffused natural daylight, botanical greens, weathered raw wood, 'no-makeup' natural look.",
            "high_octane_sports": "High contrast, raw grit, sweat-sheen, kinetic shutter texture, taut directional edge light.",
            "urban_street_luxe": "Weathered raw concrete, brushed steel, wet asphalt reflections, practical city light, oversized silhouettes.",
            "avant_garde_fashion": "Architectural silhouettes, restrained monochrome with subtle metallic accent, matte and sheen contrast, sculpted directional light.",
            "nostalgic_vintage": "Subtle 35mm analog color palette, fine organic film grain, accurate neutral whites with gentle warm shadow undertone, restrained natural saturation.",
        },
        "CHARACTER_DETAILS": {
            "primary_actors": [
                "The 'Aspirant': natural skin texture with visible pores, subtle facial asymmetry, relaxed unforced eye contact",
                "The 'Tech-Visionary': focused, lit by practical monitor glow, understated minimalist attire",
                "The 'Craftsman': macro focus on working hands with honest wear, lived-in linen apron, absorbed in the task",
                "The 'Modern Athlete': real muscle tension, fine sweat sheen on textured skin, mid-exertion posture",
                "The 'Connoisseur': composed natural expression, deliberate unhurried posture, genuine attention on the object",
                "The 'Dynamic Explorer': weather-tanned skin texture, fine wind lines, loose wind-swept hair, looking past the frame",
                "The 'Creative Radical': bold personal style, expressive styling, grounded asymmetric posture",
                "The 'Zen Practitioner': closed eyes, relaxed unposed facial muscles, natural matte-hydrated skin texture",
            ],
            "attire_styling": [
                "Textural Luxury: heavy-gauge cashmere, raw slub silk, structured wool with natural drape creases",
                "Technical Performance: taped seams, matte-finish performance weave, subtle utility hardware",
                "Avant-Garde Editorial: architectural silhouettes, creased leather, understated metallic accents",
                "Minimalist Sophistication: un-ironed tailored linen, washed heavyweight cotton, understated fit",
                "Vintage Filmic: worn corduroy, broken-in leather, relaxed high-waisted tailoring with lived-in folds",
                "Industrial Utility: heavy duck canvas, webbing straps, matte dark hardware with slight edge wear",
                "Fluid Ethereal: lightweight woven chiffon, unpressed layered linen that moves naturally in breeze",
                "Street-Style High-Fashion: heavyweight cotton hoodies, structured outerwear, contrast topstitching",
            ],
            "visage_grooming": [
                "Natural Hydrated Skin: subtle specular sheen on high points, visible pores and natural fine lines",
                "Precision Grooming: neat natural beard texture, matte understated hair with loose stray strands",
                "Editorial Statement: graphic eyeliner, textured hair, deliberate high-fashion styling with real skin grain",
                "Raw Authenticity: visible skin pores, subtle uneven skin tone, natural freckles, 'no-makeup' natural look",
                "Saturated Pop: bold matte lip or graphic color accent paired with unretouched skin texture",
                "Natural Outdoor Complexion: subtle uneven sun-tan, scattered freckles, loose flyaway hair strands",
                "High-Contrast Shadow: sharp editorial contouring, natural under-eye texture, grounded gaze",
                "Dewy Botanical: subtle natural flush on cheeks, hydrated textured skin, understated grooming",
            ],
        },
        "PRODUCT_MACRO": {
            "liquid_physics": "Realistic condensation beads, viscous pouring (honey/oil), crisp physical splash droplets",
            "textile_detail": "Micro-weave patterns, individual slub thread fibers, natural fabric folds with soft contact shadows",
            "tech_surface": "Subsurface scattering on matte polymer, fine brushed aluminum grain, sharp pad-printed or laser-etched marks",
            "culinary_hero": "Whisps of real steam, caramelized char edges, uneven oil sheen, scattered natural crumbs and seasoning",
            "metallic_oxidation": "Close-up detail on brushed titanium, micro-scratches, authentic specular reflections on steel",
            "geological_texture": "Raw weathered limestone grain, hairline mortar cracks, dusty matte mineral surfaces",
            "organic_macro": "Detailed leaf veins, natural insect-bitten imperfections, soft botanical fuzz, translucent matte edges",
            "cosmetic_viscosity": "Rich matte-satin cream texture, realistic applicator drag lines, physical meniscus edges",
        },
        "ENVIRONMENT": {
            "spatial_context": [
                "Brutalist Concrete Atrium: board-formed concrete grain, deep directional shadows, floor-to-ceiling glass",
                "Hyper-Modern Lab: architectural recessed fixtures, brushed stainless steel, clean matte worktops",
                "Zen Sanctuary: raked gravel, weathered slate stone, still reflecting water, pruned greenery",
                "Minimal Architectural Sweep: matte plaster curve, subtle tonal falloff, grounded contact shadows",
                "Weathered Historic Interior: faded limewash plaster, scuffed parquet floor, directional tall-window daylight",
                "High-Latitude Expanse: matte wind-packed snow, crisp cool sky shadows, distant slate horizon",
                "Wet Urban Overpass: damp asphalt reflections, practical city fixtures, moody glass facades",
                "Mediterranean Cliffside: weathered limewashed stone, textured terracotta, deep slate-blue sea, sun-bleached timber",
            ]
        },
        "CINEMATOGRAPHY": {
            "optical_specs": [
                "Master Prime 100mm Macro: shallow optical focal plane, crisp micro-texture, smooth natural background falloff",
                "Anamorphic 35mm: subtle oval out-of-focus bokeh, wide cinema perspective, honest edge geometry",
                "Probe Lens: close-range wide-angle macro perspective, deep tactile depth across the surface",
                "Large-Format 65mm Prime: expansive scale, minimal rectilinear distortion, crisp natural edge acutance",
                "Tilt-Shift Lens: selective plane of focus across real architectural depth",
                "Vintage 35mm Spherical Prime: gentle micro-contrast, subtle edge falloff, organic round bokeh, true-to-life geometry",
                "Wide 18mm Spherical: immersive environmental context, strong foreground-to-background scale",
                "T2.8 Portrait Prime: gradual optical background separation, clean round bokeh, honest skin rendering",
            ],
            "dynamic_motion": [
                "SnorriCam: camera locked to the actor for a disorienting, immersive feel",
                "Circular Orbit: 360-degree high-speed rotation around the hero product",
                "Crash Zoom: sudden, rhythmic zoom-in for high energy",
                "Parallax Slide: foreground elements moving faster than background for depth",
                "Slow-Motion Reveal: 120fps dolly-out from a macro detail to full character",
                "Whip-Pan Transition: fast-paced kinetic blur connecting two different locations",
                "Steady-Cam Chase: low-angle, smooth tracking behind an athlete",
                "Handheld Shiver: subtle vibrating movement to evoke intensity or anxiety",
            ],
        },
        "ILLUMINATION": {
            "aesthetic_vibe": [
                "Directional Beauty Key: soft overhead-frontal key light with subtle sculpted under-chin shadow",
                "Rembrandt Lighting: single directional side key with natural cheek triangle and deep shadow falloff",
                "Practical Night Streetlight: moody wet-surface reflections, mixed cool sky and warm sodium/neon practicals",
                "Late-Afternoon Directional Sunlight: low-angle warm-neutral sunlight, long crisp shadows, smooth highlight roll-off",
                "High-Key Editorial Daylight: bright, airy single-source daylight with clean neutral whites and soft-edged natural shadows",
                "Moody Chiaroscuro: high contrast, deep rich shadows, single motivated directional source",
                "Soft Practical Accent: subtle local light emanating from an on-set fixture with grounded spill",
                "Intimate Practical Tungsten: single warm indoor lamp or candle flame, deep surrounding shadow falloff",
            ],
            "tonal_highlights": [
                "Physically accurate caustic light patterns refracted through clear water or glass",
                "Soft matte-satin specular roll-off along curved surfaces",
                "Subtle motivated rim separation from ambient sky or backlight",
                "Natural sunlit air haze without artificial streaks",
                "Clean neutral specular highlights matching the single primary light source",
                "Subtle cool monitor reflection on nearby matte surfaces",
                "Crisp physical specular highlights along brushed metal edges",
                "Fine natural edge light along loose hair strands and fabric weave",
            ],
        },
        "SONIC_LANDSCAPE": {
            "composition_styles": [
                "Industrial Minimalist: rhythmic metallic pings, deep sub-bass pulses, clean silence",
                "Modern Orchestral: soaring staccato strings, cinematic brass swells, hybrid synth",
                "Lo-Fi Luxury: vinyl crackle, soulful Rhodes piano, laid-back jazzy percussion",
                "ASMR Soundscape: crisp fabric rustles, liquid pours, hyper-detailed foley",
                "Cyberpunk Synth-wave: high-energy arpeggios, analog distortion, heavy percussion",
                "Ethereal Ambient: slow-moving pads, shimmering chimes, vast reverb tails",
                "Aggressive Trap-Hybrid: heavy 808s, distorted vocals, fast-paced hi-hats",
                "Nostalgic Folk: acoustic guitar, natural environment sounds, warm vocals",
            ]
        },
        "FIDELITY_GUARDS": [
            "Keep physical liquid motion and fabric folds grounded in real gravity",
            "Render every required wordmark or printed label cleanly with natural ink absorption into the physical substrate",
            "Match white balance accurately to the scene's actual time of day and weather; preserve clean neutral whites in daylight",
            "Preserve authentic human skin texture (visible pores, subtle unevenness, loose flyaway hairs, grounded natural hands)",
            "Ground the subject naturally within the scene's single coherent light source and depth of field with crisp contact shadows",
            "No floating objects, misplaced decorative props, or gravity-defying hair",
            "Temporal consistency: wardrobe and casting must remain consistent across matching scenes",
            "Maintain a single coherent primary light source and consistent shadow direction; never combine conflicting lighting regimes",
        ],
    },
    "SOCIAL_NATIVE": {
        "BRAND_AESTHETICS": {
            "ugc_authentic": "Natural lighting, slightly messy backgrounds, direct Eye-contact, relatable environment.",
            "creator_premium": "Ring lighting, clean aesthetics, trending color palettes, high-energy editing cues.",
            "street_vlog": "Raw handheld movement, urban sidewalk sounds, casual direct-to-camera address.",
            "home_wellness": "Diffused window light, soft linens, plant-filled domestic spaces, tranquil mood.",
            "tech_influencer": "Multiple monitor glow, desk setup aesthetic, high-quality audio equipment visible.",
            "fitness_native": "Gym environment, high-key overhead light, dynamic movement, high motivation.",
            "culinary_vibe": "Close-up food prep, overhead tripod shots, messy but tasty application, ASMR sounds.",
            "luxury_lifestyle": "High-end car interior, designer accessories, hotel lobby aesthetic, aspirational but raw.",
        },
        "CHARACTER_DETAILS": {
            "primary_actors": [
                "The 'Real User': relatable, expressive, comfortable in a home setting",
                "The 'Expert Hobbyist': focused, using product in context",
                "The 'Vibe Curator': high energy, trendy attire, direct address",
                "The 'Satisfied Customer': genuine smile, relaxed posture, authentic delight",
                "The 'DIY Creator': messy hands, focused gaze on the task",
                "The 'Busy Professional': multi-tasking, on-the-go, relatable stress",
                "The 'Fitness Enthusiast': active movement, expressive exertion, high energy",
                "The 'Tech-Savvy Youth': fast-paced gestures, phone-in-hand, high energy",
            ],
            "attire_styling": [
                "Lived-in Casual: comfort-first, standard household textiles",
                "Active Everyday: functional athletic wear",
                "Smart-Casual Home: neat sweater, denim, relatable style",
                "Streetwear: oversized hoodies, beanies, sneakers",
                "Professional Uniform: apron, scrubs, or business-casual",
                "Sleepwear: cozy pajamas, soft robes, morning look",
                "Traveler Gear: backpack, weatherproof jacket, layered look",
                "Trendy Lifestyle: high-saturation colors, current fashion trends",
            ],
            "visage_grooming": [
                "Everyday Natural: minimal makeup, real skin textures",
                "Fresh-Faced: clear skin, light gloss, soft highlights",
                "Groomed Casual: neat beard, simple hair styling",
                "Workout Glow: slight sweat, bun-tied hair, natural skin",
                "Trending Glam: defined brows, lash extensions, lip gloss",
                "Relaxed Home-look: messy bun, 'no-care' grooming",
                "Urbane Grooming: sharp haircut, well-maintained beard",
                "Playful Color: bright nail polish, fun hair clips, youthful energy",
            ],
        },
        "PRODUCT_MACRO": {
            "unboxing_tactile": "Focus on opening packaging, textured cardstock, satisfied peeling sounds",
            "real_world_use": "Direct interaction, product gripped by hand, messy but honest application",
            "handheld_closeup": "Product held towards the lens, shallow depth focusing on label",
            "texture_smear": "Cream or liquid spread on skin, macro focus on consistency",
            "swatch_test": "Makeup or color applied to arm, high-detail macro",
            "tech_interaction": "Finger swiping screen, clicking buttons, LED indicators flashing",
            "crunch_snap": "Food being bitten into or broken, macro focus on internal texture",
            "fabric_feel": "Hand brushing over soft fabric, close-up on weave",
        },
        "ENVIRONMENT": {
            "spatial_context": [
                "Domestic Kitchen: relatable clutter, warm wood, fridge magnets",
                "Sunlit Bedroom: unmade bed, soft morning light, plant on nightstand",
                "In-car Vlog: driver/passenger seat view, passing city motion",
                "Urban Street Walk-and-talk: sidewalk, shop-windows in background",
                "Home Gym: yoga mat, dumbbell rack, neutral walls",
                "Coffee Shop: blurred patrons, steam machine, wooden table",
                "Cozy Living Room: soft sofa, pillows, television glow",
                "Modern Home Office: laptop, monitors, coffee mug, bookshelf",
            ]
        },
        "CINEMATOGRAPHY": {
            "optical_specs": [
                "Smartphone Vertical 24mm: standard social media perspective",
                "Front-facing Selfie Cam: authentic distortion, relatable look",
                "Handheld Main Sensor: sharp detail, wide-angle POV",
                "Over-the-shoulder POV: immersive user-perspective",
            ],
            "dynamic_motion": [
                "Handheld Shake: authentic movement to evoke realness",
                "Snap-zoom: quick rhythmic zoom into product",
                "Quick Cuts: fast-paced jumping between angles",
                "Screen-recording Overlays: digital UI appearing over the shot",
                "Circular Hand-Pan: camera rotation to reveal environment",
                "Camera Drop: mimicking setting the phone down on a table",
                "Walking Tracking: bobbing motion of a walking creator",
                "Mirror Reveal: camera move from subject to their reflection",
            ],
        },
        "ILLUMINATION": {
            "aesthetic_vibe": [
                "Natural Window Light: soft directional shadows",
                "Overhead Warm Domestic: standard yellowish room light",
                "Electronic Screen Glow: cool blue light from a monitor/phone",
                "Outdoor Late-Afternoon Sun: low-angle natural sunlight, long soft shadows",
                "Soft Ring Light: circular reflection in eyes, even beauty lighting",
                "Harsh Midday Sun: high contrast, authentic feeling",
                "String/Fairy Lights: soft bokeh background, cozy evening feel",
                "Dusk Street-light: orange sodium glow, moody urban look",
            ],
            "tonal_highlights": [
                "Soft natural sunlit highlight roll-off on background surfaces",
                "Incidental shadows on the background",
                "Reflection of the phone screen in a surface",
                "Soft glow on the creator's face from the window",
                "Hard shadows from bright indoor light",
                "Glitter or shimmering product details catching the light",
            ],
        },
        "SONIC_LANDSCAPE": {
            "composition_styles": [
                "Trending Audio Bed: high-energy, familiar beats",
                "Upbeat Lo-Fi: chill, modern, non-distracting backgrounds",
                "Raw Environment Sounds (Ambient): street noise, home birds, wind",
                "Direct Voiceover (ASMR): whispered or very close mic-ing",
                "Hyper-fast Cuts Audio: rhythmic sync to visual jumps",
                "Soft Acoustic: intimate, guitar or piano focused",
                "Synth-Pop: energetic, colorful, youthful energy",
                "Muted Muffled: high-frequency roll-off to sound like a distant speaker",
            ]
        },
        "FIDELITY_GUARDS": [
            "Maintain 'Handheld' feel to ensure authenticity",
            "Background must remain recognizable (avoid unrealistic blurring)",
            "Stay consistent with the character's creator identity",
            "No cinematic 'over-grading'—maintain Rec.709 look",
            "Ensure on-screen text is in social-native fonts/styles",
            "Foley sounds must feel incidental and real (not studio-perfect)",
            "Lighting must match the environment (e.g. no ring light in a forest)",
            "Clothing should remain consistent for the character",
        ],
    },
}


# --- CURATED "LOOKS" ---
# A Look is a single, internally-coherent art-direction bundle: every field is
# chosen to reinforce the others. This is the opposite of sampling each field
# independently (which produces clashing combinations like "intimate candlelight"
# + "aggressive trap" + "tilt-shift miniature"). recommend_production_recipe
# selects ONE Look for the brief and binds it to every scene. Each Look carries
# selection metadata (tier / tones / keywords / description) used by the LLM
# selector, plus a `recipe` payload in the exact shape the storyboard and
# generation pipeline already consume.
#
# Tones are selection signal and are kept disjoint within a tier. A tone listed
# by several Looks does not discriminate between them and biases the selector
# toward whichever carries the most of them, irrespective of category.

PRODUCTION_LOOKS: list[Dict[str, Any]] = [
    # ---------------- COMMERCIAL (premium, produced) ----------------
    {
        "name": "Luxury Heritage",
        "tier": "commercial",
        "tones": ["premium", "elegant", "timeless", "sophisticated", "emotional"],
        "keywords": [
            "luxury",
            "heritage",
            "watch",
            "jewelry",
            "spirits",
            "leather",
            "finance",
            "automotive",
            "fragrance",
        ],
        "description": (
            "Timeless luxury — deep mahogany and brushed gold, moody chiaroscuro, "
            "portrait optics. Aspirational, refined, emotional."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "Deep mahogany, brushed brass, matte wool and velvet textures, low-key directional lighting, understated permanence.",
            "character": {
                "actor_vibe": "The 'Connoisseur': composed natural features, visible skin texture, calm deliberate movement",
                "attire": "Textural Luxury: heavy-gauge cashmere, raw slub silk, structured wool with natural drape",
                "grooming": "Precision Grooming: neat natural grooming, subtle stray hairs, unretouched texture",
                "motion": "Slow, deliberate, poised movement",
            },
            "environment": {
                "spatial_context": "Weathered Historic Interior: faded limewash plaster, dark oak paneling, directional tall-window daylight",
                "temporal": "Moody Chiaroscuro: high contrast, deep shadows, single motivated directional source",
            },
            "cinematography": {
                "optics": "T2.8 Portrait Prime: gradual optical background separation, clean round bokeh, honest tonal rendering",
                "movement": "Slow-Motion Reveal: 120fps dolly-out from a macro detail to the full subject",
                "motion_texture": "Master Prime 100mm Macro: crisp micro-texture across wood grain and weave",
            },
            "illumination": {
                "vibe": "Moody Chiaroscuro: high contrast, deep rich shadows, single motivated directional source",
                "chromatic_scheme": "Deep walnut and muted brass tones against true dark shadows",
                "key_lighting": "Rembrandt Lighting: single directional side key with natural shadow falloff",
                "highlights": "Subtle motivated rim separation along shoulder and brushed edges",
            },
            # Substituted when the ad has no on-screen person. Portrait optics
            # ask the renderer for a face that is not in the shot; macro optics
            # deliver the same shallow-depth look aimed at the product.
            "product_mode": {
                "optics": "T2.8 Macro Prime: gradual optical background separation, clean round bokeh, neutral-warm tones",
            },
            "sonic_landscape": "Modern Orchestral: soaring staccato strings, cinematic brass swells, hybrid synth",
        },
    },
    {
        "name": "Clean Tech Minimalism",
        "tier": "commercial",
        "tones": ["modern", "precise", "innovative", "cool", "minimal", "technical"],
        "keywords": [
            "tech",
            "gadget",
            "saas",
            "app",
            "device",
            "appliance",
            "electronics",
            "ai",
            "software",
            "fintech",
        ],
        "description": (
            "Modern tech minimalism — monochrome whites and frosted glass, high-key "
            "clean light, IMAX clarity. Precise, innovative, cool."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "Monochromatic matte whites and cool greys, bead-blasted aluminum, frosted glass, subtle cool shadow falloff.",
            "character": {
                "actor_vibe": "The 'Tech-Visionary': focused, minimalist attire, calm unforced presence",
                "attire": "Technical Performance: taped seams, matte-finish performance weave",
                "grooming": "Precision Grooming: neat natural grooming, real skin texture",
                "motion": "Deliberate, precise, minimal gestures",
            },
            "environment": {
                "spatial_context": "Hyper-Modern Lab: architectural recessed fixtures, brushed stainless steel, matte worktops",
                "temporal": "High-Key Editorial Daylight: bright, neutral white balance, soft-edged natural shadows",
            },
            "cinematography": {
                "optics": "Large-Format 65mm Prime: expansive clarity, minimal distortion, natural edge acutance",
                "movement": "Circular Orbit: smooth 360-degree rotation around the hero product",
                "motion_texture": "Probe Lens: close-range wide-angle macro perspective",
            },
            "illumination": {
                "vibe": "High-Key Editorial Daylight: bright, neutral white balance, soft-edged natural shadows",
                "chromatic_scheme": "Cool monochrome whites with restrained slate shadow depth",
                "key_lighting": "Soft overhead directional key with natural contact shadows",
                "highlights": "Crisp physical specular highlights along brushed edges",
            },
            "product_mode": {
                "key_lighting": "Soft Overhead Directional Key: crisp contact shadows, even high-clarity falloff",
            },
            "sonic_landscape": "Industrial Minimalist: rhythmic metallic pings, deep sub-bass pulses, clean silence",
        },
    },
    {
        "name": "Nostalgic Warm Film",
        "tier": "commercial",
        "tones": ["warm", "nostalgic", "cozy", "authentic", "emotional", "artisan"],
        "keywords": [
            "food",
            "coffee",
            "snacks",
            "bakery",
            "home",
            "family",
            "craft",
            "comfort",
            "restaurant",
            "beverage",
            "travel",
            "destination",
            "hospitality",
            "culture",
            "vacation",
            "romantic",
        ],
        "description": (
            "Natural 35mm documentary film — organic grain, accurate neutral whites "
            "with gentle warm undertone, honest spherical optics. Lived-in and authentic."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "Subtle 35mm analog color palette, fine organic film grain, accurate neutral whites with gentle warm shadow undertone, restrained natural saturation.",
            "character": {
                "actor_vibe": "The 'Craftsman': working hands with honest texture, absorbed in the moment, unposed posture",
                "attire": "Vintage Filmic: washed linen, worn corduroy, broken-in leather with lived-in creases",
                "grooming": "Natural Outdoor Complexion: visible pores, subtle uneven skin tone, scattered freckles, loose flyaway hair strands",
                "motion": "Gentle, unhurried, human",
            },
            "environment": {
                "spatial_context": "Lived-in artisan setting: weathered timber, matte plaster, natural window or outdoor daylight",
                "temporal": "Natural Directional Light: single coherent primary source matching time of day, true shadow density, smooth highlight roll-off",
            },
            "cinematography": {
                "optics": "Vintage 35mm Spherical Prime: gentle micro-contrast, subtle edge falloff, organic round bokeh, true-to-life geometry",
                "movement": "Parallax Slide: foreground moving faster than background for depth",
                "motion_texture": "35mm Spherical Prime: fine organic grain and realistic tactile depth",
            },
            "illumination": {
                "vibe": "Natural Directional Light: single coherent primary source matching the setting and time of day, true dark shadows, smooth highlight roll-off",
                "chromatic_scheme": "Accurate daylight-balanced neutrals with understated natural warmth in shadows",
                "key_lighting": "Single motivated natural directional key (daylight outdoors or window/practical lamp indoors) with unforced ambient fill",
                "highlights": "Smooth organic highlight roll-off across matte plaster, wood grain, and glassware",
            },
            "sonic_landscape": "Nostalgic Folk: instrumental acoustic guitar, natural environment sounds, warm and unhurried",
        },
    },
    {
        "name": "Vibrant CPG Pop",
        "tier": "commercial",
        "tones": ["playful", "energetic", "vibrant", "fun", "youthful", "bold"],
        "keywords": [
            "snacks",
            "candy",
            "beverage",
            "cpg",
            "kids",
            "fun",
            "retail",
            "soda",
            "fashion",
            "toys",
        ],
        "description": (
            "Vibrant CPG pop — high-saturation color-block, punchy high-key light, "
            "crash zooms. Playful, energetic, fun."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "High-saturation color pops, playful shadows, rhythmic editing, bold color-block styling.",
            "character": {
                "actor_vibe": "The 'Creative Radical': confident, expressive, playful energy",
                "attire": "Street-Style High-Fashion: bold color-block, contrast stitching, statement pieces",
                "grooming": "Saturated Pop: vibrant color accents, bold matte lips, playful styling",
                "motion": "Snappy, energetic, rhythmic",
            },
            "environment": {
                "spatial_context": "Infinite Abstract: soft-gradient color 'limbo' space, floating geometric shapes",
                "temporal": "High-Key Commercial: bright, clean, punchy, premium",
            },
            "cinematography": {
                "optics": "Probe Lens: immersive wide-angle macro, dynamic product-hero perspective",
                "movement": "Crash Zoom: sudden, rhythmic zoom-in for high energy",
                "motion_texture": "Tilt-Shift Lens: playful selective focus",
            },
            "illumination": {
                "vibe": "High-Key Commercial: bright, clean, punchy color, premium",
                "chromatic_scheme": "Bold saturated primary color-block palette",
                "key_lighting": "Butterfly Lighting: bright, even, poppy",
                "highlights": "Soft-box pearlescent sheen on surfaces",
            },
            "product_mode": {
                "key_lighting": "Even Overhead Directional Key: bright, punchy, crisp contact shadows",
            },
            "sonic_landscape": "Upbeat Pop-Electronic: bright synths, punchy claps, playful bassline, high-energy hooks",
        },
    },
    {
        "name": "High-Octane Sports",
        "tier": "commercial",
        "tones": ["dynamic", "powerful", "intense", "energetic", "bold", "athletic"],
        "keywords": [
            "sports",
            "fitness",
            "athletic",
            "energy",
            "automotive",
            "gaming",
            "performance",
            "outdoor",
            "adventure",
        ],
        "description": (
            "High-octane sports — raw grit and sweat-sheen, high-contrast directional light, "
            "chase cameras, kinetic rhythm. Powerful and intense."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "High contrast, raw grit, sweat-sheen, kinetic shutter texture, taut directional edge light.",
            "character": {
                "actor_vibe": "The 'Modern Athlete': real muscle tension, fine droplets of sweat on textured skin, explosive mid-stride posture",
                "attire": "Technical Performance: taped seams, matte synthetics, honest wear",
                "grooming": "High-Contrast Shadow: natural skin grain, intense focused gaze",
                "motion": "Explosive, powerful, kinetic",
            },
            "environment": {
                "spatial_context": "Brutalist Concrete Atrium: scale-play, deep directional shadows, raw texture",
                "temporal": "Moody Chiaroscuro: high contrast, deep shadows, single directional source",
            },
            "cinematography": {
                "optics": "Anamorphic 35mm: subtle oval out-of-focus bokeh, wide cinema perspective, honest geometry",
                "movement": "Steady-Cam Chase: low-angle, smooth tracking behind the athlete",
                "motion_texture": "Master Prime 100mm Macro: crisp texture on sweat and woven fabric",
            },
            "illumination": {
                "vibe": "Moody Chiaroscuro: high contrast, deep rich shadows, dramatic single source",
                "chromatic_scheme": "High-contrast slate steel with restrained cool shadow falloff",
                "key_lighting": "Hard motivated overhead/side key with deep negative fill",
                "highlights": "Crisp physical specular highlights and subtle rim separation",
            },
            "product_mode": {
                "brand_archetype": "High contrast, raw grit, condensation sheen, kinetic shutter texture, taut directional edge light.",
                "motion_texture": "Master Prime 100mm Macro: crisp texture on material grain and scuffed edges",
            },
            "sonic_landscape": "Aggressive Trap-Hybrid: heavy 808s, distorted textures, fast-paced hi-hats",
        },
    },
    {
        "name": "Organic Wellness",
        "tier": "commercial",
        "tones": ["calm", "natural", "serene", "soothing", "wholesome", "pure"],
        "keywords": [
            "wellness",
            "beauty",
            "skincare",
            "health",
            "spa",
            "organic",
            "botanical",
            "sustainable",
            "cosmetics",
        ],
        "description": (
            "Organic wellness — earthy linens, diffused daylight, botanical macro, "
            "ethereal ambient. Calm, natural, serene."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "Earthy unbleached linens, diffused daylight, botanical greens, weathered raw wood, 'no-makeup' natural look.",
            "character": {
                "actor_vibe": "The 'Zen Practitioner': relaxed facial muscles, natural hydrated skin with visible pores",
                "attire": "Fluid Ethereal: unpressed woven linen and lightweight layered cotton",
                "grooming": "Dewy Botanical: subtle natural flush, visible skin texture, loose soft hair strands",
                "motion": "Serene, flowing, unhurried",
            },
            "environment": {
                "spatial_context": "Zen Sanctuary: raked gravel, weathered slate stone, still reflecting water, botanical silhouettes",
                "temporal": "Diffused Natural Daylight: soft directional daylight, clean neutral whites, gentle shadow depth",
            },
            "cinematography": {
                "optics": "T2.8 Portrait Prime: gradual optical separation, clean round bokeh, honest skin rendering",
                "movement": "Slow-Motion Reveal: gentle 120fps dolly across botanical detail",
                "motion_texture": "Master Prime 100mm Macro: detailed plant veins and soft botanical fuzz",
            },
            "illumination": {
                "vibe": "Diffused Natural Daylight: soft directional daylight, clean neutral whites, gentle shadow depth",
                "chromatic_scheme": "Soft earthy greens and honest neutral stone",
                "key_lighting": "Soft window key with gentle wraparound and grounded contact shadows",
                "highlights": "Natural caustic light refractions through clear water",
            },
            # Substituted when the ad has no on-screen person: the wellness
            # aesthetic survives, but skin and make-up references do not.
            "product_mode": {
                "brand_archetype": "Earthy unbleached linens, diffused daylight, botanical greens, weathered raw wood, natural matte finishes.",
                "optics": "T2.8 Macro Prime: gradual optical separation, clean round bokeh, natural neutral tones",
            },
            "sonic_landscape": "Ethereal Ambient: slow-moving pads, shimmering chimes, vast reverb tails",
        },
    },
    {
        "name": "Home & Interior",
        "tier": "commercial",
        "tones": ["inviting", "restful", "homely", "textural", "spacious"],
        "keywords": [
            "furniture",
            "sofa",
            "mattress",
            "bedding",
            "interior",
            "decor",
            "rug",
            "lawn",
            "garden",
            "homeware",
        ],
        "description": (
            "Lived-in interiors — oak, linen and wool under soft window light, "
            "unhurried dolly moves. Inviting, restful, textural."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "Warm neutral palette, oiled oak, stonewashed linen, boucle wool, brushed brass, layered textiles.",
            "character": {
                "actor_vibe": "The 'Homemaker': unhurried, settling into the space as if it were their own",
                "attire": "Soft Domestic: oversized knitwear, relaxed cotton, bare feet",
                "grooming": "Effortless and undone, as at home on a slow morning",
                "motion": "Unhurried, settling, weight sinking into furniture",
            },
            "environment": {
                "spatial_context": "Sunlit Apartment: sheer curtains, plastered walls, potted greenery, mid-century furniture",
                "temporal": "Late Morning Window Light: soft, directional, slowly drifting",
            },
            "cinematography": {
                "optics": "T2.0 Spherical Prime: gentle falloff, honest geometry, no distortion",
                "movement": "Slow Lateral Dolly: a patient glide past furniture at seated height",
                "motion_texture": "Master Prime 100mm Macro: weave of linen, grain of oak, pile of wool",
            },
            "illumination": {
                "vibe": "Soft Window Daylight: broad, wrapping, gently directional",
                "chromatic_scheme": "Warm neutrals, oatmeal and clay against muted green",
                "key_lighting": "Large north-facing window key with bounced fill",
                "highlights": "Soft sheen along brass edges and polished wood",
            },
            "sonic_landscape": "Warm Acoustic Minimal: felted piano, soft upright bass, unhurried brushed percussion",
        },
    },
    {
        "name": "Culinary Appetite",
        "tier": "commercial",
        "tones": ["appetizing", "hearty", "indulgent", "savory", "abundant"],
        "keywords": [
            "food",
            "meal",
            "recipe",
            "kitchen",
            "snack",
            "frozen",
            "sauce",
            "blender",
            "ingredients",
            "grocery",
        ],
        "description": (
            "Appetite-forward food commercial — steam, gloss and sizzle, hard "
            "raking light, macro cross-sections. Hearty, indulgent, abundant."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "Saturated food colour, glossy sauces, rising steam, cast iron and butcher block, scattered raw ingredients.",
            "character": {
                "actor_vibe": "The 'Home Cook': confident hands working the pan, absorbed in the task",
                "attire": "Working Kitchen: rolled sleeves, linen apron, simple dark cotton",
                "grooming": "Unfussed and practical, sleeves pushed back",
                "motion": "Purposeful, tactile, hands leading the frame",
            },
            "environment": {
                "spatial_context": "Warm Working Kitchen: butcher block, cast iron, hanging copper, flour dust in the air",
                "temporal": "Low Raking Sidelight: hard, warm, carving texture out of shadow",
            },
            "cinematography": {
                "optics": "T2.8 Macro Prime: shallow plane on a single glistening detail",
                "movement": "Fast Push-In on the Pour: an accelerating move onto the moment of contact",
                "motion_texture": "Probe Lens Macro: syrup thread, cheese pull, crumb structure at 240fps",
            },
            "illumination": {
                "vibe": "Hard Raking Sidelight: strong single source skimming the surface",
                "chromatic_scheme": "Deep caramel, burnt orange and cream against dark wood",
                "key_lighting": "Hard backlight through rising steam with a warm bounce return",
                "highlights": "Wet specular glints on sauce, glaze and rendered fat",
            },
            "sonic_landscape": "Rhythmic Kitchen Percussion: warm marimba, plucked upright bass, brushed snare, playful woodblock",
        },
    },
    {
        "name": "Pet Companion",
        "tier": "commercial",
        "tones": ["affectionate", "loyal", "spirited", "tender", "joyful"],
        "keywords": [
            "pet",
            "dog",
            "cat",
            "puppy",
            "kitten",
            "kibble",
            "treats",
            "veterinary",
            "leash",
            "companion",
        ],
        "description": (
            "The bond with an animal — golden domestic light, camera at paw "
            "height, unposed motion. Affectionate, loyal, spirited."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "Golden domestic warmth, worn rugs and sunlit floorboards, soft blankets, scattered toys, honest household clutter.",
            "character": {
                "actor_vibe": "The 'Devoted Owner': crouching to the animal's level, laughing without performing",
                "attire": "Weekend Domestic: soft flannel, worn denim, thick socks",
                "grooming": "Casual and unstyled, as on an ordinary Saturday",
                "motion": "Kneeling, reaching, playful and reactive",
            },
            "environment": {
                "spatial_context": "Sunlit Living Room: worn rug, low couch, scattered toys, garden visible through glass",
                "temporal": "Late Afternoon Sun: long warm shafts across the floor",
            },
            "cinematography": {
                "optics": "T2.0 Spherical Prime: low at paw height, generous depth, honest perspective",
                "movement": "Handheld Follow: a low tracking chase keeping pace with the animal",
                "motion_texture": "Master Prime 100mm Macro: individual guard coat strands, wet nose, paw pads at 120fps",
            },
            "illumination": {
                "vibe": "Warm Domestic Afternoon: low golden sun through a window",
                "chromatic_scheme": "Honeyed golds and soft greens against warm neutrals",
                "key_lighting": "Low sun raking across the floor with soft ambient fill",
                "highlights": "Backlit rim glow through a raised ear and coat edge",
            },
            "sonic_landscape": "Playful Acoustic Folk: fingerpicked guitar, hand claps, glockenspiel, light shaker",
        },
    },
    {
        "name": "Fashion Editorial",
        "tier": "commercial",
        "tones": ["stylish", "editorial", "sculpted", "urbane", "poised"],
        "keywords": [
            "fashion",
            "apparel",
            "knitwear",
            "eyewear",
            "sunglasses",
            "accessories",
            "clothing",
            "footwear",
            "boutique",
            "jewellery",
        ],
        "description": (
            "Editorial fashion — seamless backdrops, hard sculpted light, "
            "garment drape in motion. Stylish, sculpted, poised."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "Seamless paper backdrops, sculptural silhouettes, restrained palette, matte and sheen played against each other.",
            "character": {
                "actor_vibe": "The 'Editorial Model': composed, still, weight held on one hip",
                "attire": "Directional Tailoring: sharp shoulders, fluid drape, considered proportion",
                "grooming": "Sculpted and deliberate, styled to the garment",
                "motion": "Deliberate, held poses breaking into a single fluid turn",
            },
            "environment": {
                "spatial_context": "Seamless Studio Cyclorama: infinite backdrop, polished concrete, a single sculptural plinth",
                "temporal": "Controlled Studio Time: no exterior reference, light entirely built",
            },
            "cinematography": {
                "optics": "T2.8 Anamorphic: subtle oval bokeh, honest edge geometry, sculpted separation",
                "movement": "Orbiting Arc: a slow circular track around the subject",
                "motion_texture": "Master Prime 100mm Macro: knit loops, weave slub and stitch at 120fps",
            },
            "illumination": {
                "vibe": "Hard Sculpted Key: single crisp source with deep controlled shadow",
                "chromatic_scheme": "Monochrome base with one saturated accent",
                "key_lighting": "Hard fresnel key at 45 degrees with black negative fill",
                "highlights": "Crisp edge separation along shoulder and hem",
            },
            # The general styling is built around a worn garment; a product-only
            # cut swaps to the garment itself as the sculptural subject.
            "product_mode": {
                "brand_archetype": "Seamless paper backdrops, sculptural garment forms on invisible support, restrained palette, matte against sheen.",
                "motion_texture": "Probe Lens Macro: knit loops, weave slub and stitched seams in raking light",
            },
            "sonic_landscape": "Minimal Electronic Runway: sparse four-on-the-floor kick, filtered synth stabs, tape hiss",
        },
    },
    {
        "name": "Outdoor Adventure",
        "tier": "commercial",
        "tones": ["rugged", "expansive", "adventurous", "sunlit", "freewheeling"],
        "keywords": [
            "camping",
            "hiking",
            "trail",
            "backyard",
            "grill",
            "campsite",
            "cooler",
            "portable",
            "gear",
            "ridgeline",
        ],
        "description": (
            "Technical outdoor gear & rugged hardware — camping/hiking trails, "
            "anodised metal, ripstop nylon, hard sun and dust. For rugged gear "
            "brands, not leisure or cultural travel."
        ),
        "recipe": {
            "style_mode": "COMMERCIAL_PREMIUM",
            "brand_archetype": "Sun-bleached landscape, anodised metal and ripstop nylon, dust in the air, honest wear and scuffs.",
            "character": {
                "actor_vibe": "The 'Explorer': weathered, capable, scanning the horizon",
                "attire": "Technical Outdoor: ripstop shells, worn boots, layered fleece",
                "grooming": "Windblown and unstyled, earned rather than arranged",
                "motion": "Purposeful stride, loading gear, riding through frame",
            },
            "environment": {
                "spatial_context": "Open Trailhead: scrub grass, gravel, distant ridgeline, wide unbroken sky",
                "temporal": "Hard Midday Sun: bright, high contrast, short crisp shadows",
            },
            "cinematography": {
                "optics": "T2.8 Wide Spherical: deep focus, expansive field, natural perspective",
                "movement": "Tracking Vehicle Follow: a low fast parallel move alongside the action",
                "motion_texture": "Probe Lens Macro: grit on tread, dust plume and knurled metal at 120fps",
            },
            "illumination": {
                "vibe": "Hard Natural Sun: unmodified daylight, deep contrast",
                "chromatic_scheme": "Sun-bleached ochre and dust against deep sky blue",
                "key_lighting": "Direct overhead sun with a large silver bounce return",
                "highlights": "Crisp specular glints on weathered metal and dusty nylon edges",
            },
            "sonic_landscape": "Driving Indie Rock: gritty baritone guitar, four-on-the-floor drums, handclap stomps",
        },
    },
    # ---------------- SOCIAL NATIVE / UGC (authentic, handheld) ----------------
    {
        "name": "Authentic Creator",
        "tier": "ugc",
        "tones": ["authentic", "relatable", "genuine", "warm", "casual"],
        "keywords": [
            "ugc",
            "review",
            "testimonial",
            "lifestyle",
            "everyday",
            "home",
            "unboxing",
            "haul",
        ],
        "description": (
            "Authentic creator — natural window light, cozy home, handheld selfie. "
            "Relatable and genuine."
        ),
        "recipe": {
            "style_mode": "SOCIAL_NATIVE",
            "brand_archetype": "Natural lighting, slightly messy backgrounds, direct eye-contact, relatable environment.",
            "character": {
                "actor_vibe": "The 'Real User': relatable, expressive, comfortable at home",
                "attire": "Lived-in Casual: comfort-first, standard household textiles",
                "grooming": "Everyday Natural: minimal makeup, real skin textures",
                "motion": "Relaxed, natural, handheld",
            },
            "environment": {
                "spatial_context": "Cozy Living Room: soft sofa, pillows, relatable lived-in warmth",
                "temporal": "Natural Window Light: soft directional shadows",
            },
            "cinematography": {
                "optics": "Front-facing Selfie Cam: authentic distortion, relatable look",
                "movement": "Handheld Shake: subtle authentic movement",
                "motion_texture": "Handheld Main Sensor: sharp, real, wide POV",
            },
            "illumination": {
                "vibe": "Natural Window Light: soft directional shadows",
                "chromatic_scheme": "Neutral warm domestic tones",
                "key_lighting": "Soft window key on the face",
                "highlights": "Soft glow on the creator's face from the window",
            },
            "sonic_landscape": "Upbeat Lo-Fi: chill, modern, non-distracting background",
            # Substituted when the ad has no on-screen person: a key light aimed
            # at a face that is not in the shot just confuses the renderer.
            "product_mode": {
                "key_lighting": "Soft window key across the product",
            },
        },
    },
    {
        "name": "Polished Creator",
        "tier": "ugc",
        "tones": ["trendy", "clean", "energetic", "aspirational", "youthful"],
        "keywords": [
            "beauty",
            "skincare",
            "fashion",
            "creator",
            "influencer",
            "haul",
            "trending",
            "makeup",
        ],
        "description": (
            "Polished creator — ring-light glow, trendy bright bedroom, snappy "
            "zooms. Clean, aspirational, native."
        ),
        "recipe": {
            "style_mode": "SOCIAL_NATIVE",
            "brand_archetype": "Ring lighting, clean aesthetics, trending color palettes, high-energy editing cues.",
            "character": {
                "actor_vibe": "The 'Vibe Curator': high energy, trendy attire, direct address",
                "attire": "Trendy Lifestyle: high-saturation colors, current fashion trends",
                "grooming": "Trending Glam: defined brows, lash extensions, lip gloss",
                "motion": "High-energy, snappy, expressive",
            },
            "environment": {
                "spatial_context": "Sunlit Bedroom: bright, clean, soft morning light, trendy decor",
                "temporal": "Soft Ring Light: circular catchlight, even beauty lighting",
            },
            "cinematography": {
                "optics": "Smartphone Vertical 24mm: standard social-media perspective",
                "movement": "Snap-zoom: quick rhythmic zoom into product",
                "motion_texture": "Handheld Main Sensor: sharp, crisp detail",
            },
            "illumination": {
                "vibe": "Soft Ring Light: circular catchlight, even beauty lighting",
                "chromatic_scheme": "Bright clean trending palette",
                "key_lighting": "Soft ring key with even wraparound",
                "highlights": "Glitter or shimmering product details catching the light",
            },
            "product_mode": {
                "brand_archetype": "Clean aesthetics, trending color palettes, high-energy editing cues, crisp product staging.",
                "vibe": "Soft Ring Light: even wraparound illumination, clean highlights on the product",
            },
            "sonic_landscape": "Trending Audio Bed: high-energy, familiar beats",
        },
    },
    {
        "name": "Kitchen Culinary Native",
        "tier": "ugc",
        "tones": ["cozy", "tasty", "warm", "homemade", "satisfying"],
        "keywords": [
            "food",
            "cooking",
            "recipe",
            "kitchen",
            "snacks",
            "culinary",
            "home",
            "baking",
        ],
        "description": (
            "Kitchen culinary native — warm domestic kitchen, overhead handheld, "
            "crunchy macro. Cozy and tasty."
        ),
        "recipe": {
            "style_mode": "SOCIAL_NATIVE",
            "brand_archetype": "Close-up food prep, overhead tripod shots, messy-but-tasty application, ASMR sounds.",
            "character": {
                "actor_vibe": "The 'DIY Creator': messy hands, focused gaze on the task",
                "attire": "Professional Uniform: apron, relatable home-cook style",
                "grooming": "Groomed Casual: neat, simple styling",
                "motion": "Focused hands, natural handheld",
            },
            "environment": {
                "spatial_context": "Domestic Kitchen: relatable clutter, warm wood, homely detail",
                "temporal": "Overhead Warm Domestic: warm inviting room light",
            },
            "cinematography": {
                "optics": "Handheld Main Sensor: sharp detail, wide-angle POV",
                "movement": "Circular Hand-Pan: rotation to reveal the dish",
                "motion_texture": "Crunch/Snap Macro: internal food texture in close-up",
            },
            "illumination": {
                "vibe": "Overhead Warm Domestic: warm inviting room light",
                "chromatic_scheme": "Warm appetizing golden tones",
                "key_lighting": "Soft window key with warm fill",
                "highlights": "Glossy food sheen catching the light",
            },
            "sonic_landscape": "Soft Acoustic: intimate, warm, guitar-focused",
        },
    },
    {
        "name": "Street Vlog Energy",
        "tier": "ugc",
        "tones": ["raw", "urban", "energetic", "youthful", "bold"],
        "keywords": [
            "streetwear",
            "sneakers",
            "tech",
            "gaming",
            "urban",
            "vlog",
            "youth",
            "music",
        ],
        "description": (
            "Street vlog energy — raw handheld walk-and-talk, dusk city glow, "
            "synth-pop. Urban and high-energy."
        ),
        "recipe": {
            "style_mode": "SOCIAL_NATIVE",
            "brand_archetype": "Raw handheld movement, urban sidewalk sounds, casual direct-to-camera address.",
            "character": {
                "actor_vibe": "The 'Tech-Savvy Youth': fast-paced gestures, high energy",
                "attire": "Streetwear: oversized hoodies, beanies, sneakers",
                "grooming": "Urbane Grooming: sharp haircut, well-maintained look",
                "motion": "Walking, fast, kinetic",
            },
            "environment": {
                "spatial_context": "Urban Street Walk-and-talk: sidewalk, shop-windows, city motion",
                "temporal": "Dusk Street-light: orange sodium glow, moody urban look",
            },
            "cinematography": {
                "optics": "Handheld Main Sensor: wide-angle POV, real detail",
                "movement": "Walking Tracking: authentic bobbing motion of a walking creator",
                "motion_texture": "Over-the-shoulder POV: immersive user perspective",
            },
            "illumination": {
                "vibe": "Dusk Street-light: orange sodium glow, moody urban look",
                "chromatic_scheme": "Neon-lit urban palette with warm sodium glow",
                "key_lighting": "Available city light with neon accents",
                "highlights": "Neon reflections and incidental street shadows",
            },
            "product_mode": {
                "brand_archetype": "Raw handheld movement, urban sidewalk sounds, casual street-level product framing.",
            },
            "sonic_landscape": "Synth-Pop: energetic, colorful, youthful",
        },
    },
]


def get_looks_for_tier(tier: str) -> list[Dict[str, Any]]:
    """Returns the curated Looks for a tier ('commercial' or 'ugc')."""
    looks = [look for look in PRODUCTION_LOOKS if look.get("tier") == tier]
    return looks or PRODUCTION_LOOKS


def get_look_by_name(name: str) -> Dict[str, Any] | None:
    """Case-insensitive lookup of a Look by its name."""
    if not name:
        return None
    target = name.strip().lower()
    for look in PRODUCTION_LOOKS:
        if look.get("name", "").strip().lower() == target:
            return look
    return None
