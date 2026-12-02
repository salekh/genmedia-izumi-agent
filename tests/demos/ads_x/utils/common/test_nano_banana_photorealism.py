# Copyright 2026 Google LLC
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

"""Regression tests for Nano Banana 2.1, 2K fidelity, and photorealism prompts."""

import os
import re
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from demos.backend.ads_x.instructions.generation import generation_prompts
from demos.backend.ads_x.utils.common import common_utils, enrichment_utils
from demos.backend.ads_x.utils.common.scene_generation_utils import (
    generate_scene_first_frame,
)
from demos.backend.ads_x.utils.storyboard.production_presets import (
    PRODUCTION_ENCYCLOPEDIA,
    PRODUCTION_LOOKS,
)
from mediagent_kit.config import MediagentKitConfig
from mediagent_kit.services.creative_studio.cs_media_generation_service import (
    CSMediaGenerationService,
)
from mediagent_kit.services.izumi.media_generation_service import (
    IzumiMediaGenerationService,
)
from mediagent_kit.services.media_generation_service import (
    MediaGenerationService,
    _requires_global_endpoint,
)


def test_config_defaults_to_nano_banana_2_1_at_2k_preserving_tts():
    with patch.dict(os.environ, {"MEDIAGENT_CONFIG_PATH": ""}):
        config = MediagentKitConfig()
    assert config.models["image_gemini"]["default"] == "gemini-nano-banana-2.1"
    assert config.models["image_gemini"]["resolution"] == "2K"
    assert config.models["video"]["default"] == "gemini-omni-1.2-flash"
    # Keep TTS compatible with Creative Studio (do not silently bump to 3.8).
    assert config.models["tts"]["default"] == "gemini-3.1-flash-tts-preview"


def test_configured_image_helpers_read_config_and_fallback():
    cfg = MediagentKitConfig()
    with patch("mediagent_kit.services.aio.get_config", return_value=cfg):
        assert common_utils.configured_image_model() == "gemini-nano-banana-2.1"
        assert common_utils.configured_image_resolution() == "2K"
        assert common_utils.configured_video_model() == "gemini-omni-1.2-flash"

    with patch(
        "mediagent_kit.services.aio.get_config", side_effect=RuntimeError("unset")
    ):
        assert common_utils.configured_image_model() == "gemini-nano-banana-2.1"
        assert common_utils.configured_image_resolution() == "2K"
        assert common_utils.configured_video_model() == "gemini-omni-1.2-flash"


def test_omni_1_2_duration_clamping_stays_within_cs_contract():
    from demos.backend.ads_x.utils.generation.generation_helpers import clamp_duration

    assert clamp_duration(2, model="gemini-omni-1.2-flash") == 3
    assert clamp_duration(3, model="gemini-omni-1.2-flash") == 3
    assert clamp_duration(4, model="gemini-omni-1.2-flash") == 4
    assert clamp_duration(8, model="gemini-omni-1.2-flash") == 8
    assert clamp_duration(10, model="gemini-omni-1.2-flash") == 10
    assert clamp_duration(14, model="gemini-omni-1.2-flash") == 10


@pytest.mark.asyncio
async def test_cs_service_generate_video_defaults_to_omni_1_2_flash():
    cfg = MediagentKitConfig(cs_backend_url="http://backend:8080")
    svc = CSMediaGenerationService(workspace_id="7", user_auth_token="tok", config=cfg)
    with patch("httpx.AsyncClient") as mock_cls:
        client = AsyncMock()
        mock_cls.return_value.__aenter__.return_value = client
        post_resp = MagicMock(status_code=200)
        post_resp.json.return_value = {"id": 88}
        poll_resp = MagicMock(status_code=200)
        poll_resp.json.return_value = {
            "id": 88,
            "status": "completed",
            "durationSeconds": 3.0,
            "gcsUris": ["gs://bucket/88.mp4"],
        }
        client.post.return_value = post_resp
        client.get.return_value = poll_resp

        asset = await svc.generate_video(
            workspace_id="7",
            prompt="Gentle sea breeze moves olive leaf shadows.",
            aspect_ratio="16:9",
            duration_seconds=3,
            file_name="scene_3.mp4",
        )
        sent_payload = client.post.call_args.kwargs["json"]
        assert sent_payload["generationModel"] == "gemini-omni-1.2-flash"
        assert sent_payload["durationSeconds"] == 3
        assert asset.generation_metadata.model == "gemini-omni-1.2-flash"


@pytest.mark.asyncio
@patch("mediagent_kit.services.aio.get_media_generation_service")
async def test_scene_video_passes_configured_omni_1_2_model(mock_get_svc):
    from demos.backend.ads_x.utils.common.scene_generation_utils import (
        generate_scene_video,
    )

    mock_svc = MagicMock()
    mock_svc.generate_video = AsyncMock(return_value=MagicMock(id="v1"))
    mock_get_svc.return_value = mock_svc
    first_frame = MagicMock(id="10", file_name="scene_0_first_frame.png")

    with patch(
        "mediagent_kit.services.aio.get_config", return_value=MediagentKitConfig()
    ):
        await generate_scene_video(
            workspace_id="1",
            scene={"first_frame_prompt": {"assets": []}},
            index=0,
            valid_duration=3.0,
            aspect_ratio="16:9",
            allow_veo_audio=False,
            veo_method="image_to_video",
            first_frame_asset=first_frame,
            final_video_prompt="Gentle breeze.",
        )

    kwargs = mock_svc.generate_video.call_args.kwargs
    assert kwargs["generation_model"] == "gemini-omni-1.2-flash"
    assert kwargs["duration_seconds"] == 3


def test_requires_global_endpoint_covers_nano_banana_and_gemini_3():
    assert _requires_global_endpoint("gemini-nano-banana-2.1") is True
    assert _requires_global_endpoint("gemini-3.1-flash-image") is True
    assert _requires_global_endpoint("gemini-4-argon") is True
    assert _requires_global_endpoint("gemini-2.5-flash-preview") is True
    assert _requires_global_endpoint("gemini-2.5-flash") is False


def test_generate_image_with_gemini_routes_global_2k_and_skips_thought_drafts():
    mock_asset_service = MagicMock()
    mock_asset_service.save_asset.return_value = "final_2k_asset"
    cfg = MediagentKitConfig(
        google_cloud_project="test-proj", google_cloud_location="us-central1"
    )
    service = MediaGenerationService(asset_service=mock_asset_service, config=cfg)

    mock_client = MagicMock()
    service._get_genai_client = MagicMock(return_value=mock_client)

    draft_part = MagicMock()
    draft_part.thought = True
    draft_part.inline_data.data = b"draft_1k_bytes"
    draft_part.inline_data.mime_type = "image/png"

    earlier_part = MagicMock()
    earlier_part.thought = False
    earlier_part.inline_data.data = b"intermediate_non_thought_bytes"
    earlier_part.inline_data.mime_type = "image/png"

    final_part = MagicMock()
    final_part.thought = None
    final_part.inline_data.data = b"final_2k_bytes"
    final_part.inline_data.mime_type = "image/png"

    mock_resp = MagicMock()
    mock_resp.prompt_feedback = None
    mock_candidate = MagicMock()
    mock_candidate.content.parts = [draft_part, earlier_part, final_part]
    mock_resp.candidates = [mock_candidate]
    service._generate_gemini_image_content = MagicMock(return_value=mock_resp)

    res = service.generate_image_with_gemini(
        user_id="u1",
        file_name="frame.png",
        prompt="A calm sunlit stone courtyard.",
    )
    assert res == "final_2k_asset"
    service._get_genai_client.assert_called_once_with(
        region="global", model="gemini-nano-banana-2.1"
    )
    gen_kwargs = service._generate_gemini_image_content.call_args.kwargs
    assert gen_kwargs["model"] == "gemini-nano-banana-2.1"
    assert gen_kwargs["image_size"] == "2K"
    save_kwargs = mock_asset_service.save_asset.call_args.kwargs
    assert save_kwargs["blob"] == b"final_2k_bytes"
    assert save_kwargs["image_generate_config"].resolution == "2K"


@pytest.mark.asyncio
async def test_izumi_service_forwards_resolution_as_image_size():
    media = MagicMock()
    assets = MagicMock()
    legacy = MagicMock()
    legacy.id = "42"
    legacy.file_name = "out.png"
    legacy.mime_type = "image/png"
    legacy.current.gcs_uri = "gs://b/out.png"
    legacy.current.create_time = None
    legacy.current.duration_seconds = None
    media.generate_image_with_gemini.return_value = legacy

    svc = IzumiMediaGenerationService(media, assets)
    await svc.generate_image(
        workspace_id="ws1",
        prompt="test",
        generation_model="gemini-nano-banana-2.1",
        aspect_ratio="16:9",
        resolution="4K",
        file_name="out.png",
    )
    kwargs = media.generate_image_with_gemini.call_args.kwargs
    assert kwargs["model"] == "gemini-nano-banana-2.1"
    assert kwargs["image_size"] == "4K"


@pytest.mark.asyncio
async def test_cs_service_defaults_to_nano_banana_2k_and_disables_enhance_prompt():
    cfg = MediagentKitConfig(cs_backend_url="http://backend:8080")
    svc = CSMediaGenerationService(workspace_id="7", user_auth_token="tok", config=cfg)
    with patch("httpx.AsyncClient") as mock_cls:
        client = AsyncMock()
        mock_cls.return_value.__aenter__.return_value = client
        post_resp = MagicMock(status_code=200)
        post_resp.json.return_value = {"id": 99}
        poll_resp = MagicMock(status_code=200)
        poll_resp.json.return_value = {
            "id": 99,
            "status": "completed",
            "gcsUris": ["gs://bucket/99.png"],
        }
        client.post.return_value = post_resp
        client.get.return_value = poll_resp

        asset = await svc.generate_image(
            workspace_id="7",
            prompt="Documentary coastal terrace.",
            generation_model="",
            aspect_ratio="16:9",
            resolution="",
            file_name="scene_0.png",
        )
        sent_payload = client.post.call_args.kwargs["json"]
        assert sent_payload["generationModel"] == "gemini-nano-banana-2.1"
        assert sent_payload["resolution"] == "2K"
        assert sent_payload["enhancePrompt"] is False
        assert asset.generation_metadata.model == "gemini-nano-banana-2.1"


@pytest.mark.asyncio
@patch("mediagent_kit.services.aio.get_media_generation_service")
@patch(
    "demos.backend.ads_x.utils.common.enrichment_utils.enrich_prompt_with_llm",
    new_callable=AsyncMock,
)
async def test_scene_first_frame_uses_configured_model_and_2k_resolution(
    mock_enrich, mock_get_svc
):
    mock_enrich.return_value = ("Enriched coastal frame", None)
    mock_svc = MagicMock()
    mock_asset = MagicMock(id="123")
    mock_svc.generate_image = AsyncMock(return_value=mock_asset)
    mock_get_svc.return_value = mock_svc

    with patch(
        "mediagent_kit.services.aio.get_config", return_value=MediagentKitConfig()
    ):
        await generate_scene_first_frame(
            first_frame_prompt={"description": "Coastal terrace."},
            index=0,
            aspect_ratio="16:9",
            workspace_id="1",
        )

    kwargs = mock_svc.generate_image.call_args.kwargs
    assert kwargs["generation_model"] == "gemini-nano-banana-2.1"
    assert kwargs["resolution"] == "2K"


def test_extract_and_reconcile_art_direction_resolves_conflicts_and_slop():
    raw = (
        "Elevated view over whitewashed rooftops. "
        "[ART DIRECTION (NON-NEGOTIABLE) -> Mode: COMMERCIAL_PREMIUM; "
        "Aesthetic: Warm amber tones, film grain, soft lens flares, "
        "70s-style typography, rich filmic saturation.; "
        "Lighting: Golden Hour Backlighting: warm, soft flares, volumetric sunbeams; "
        "Key Light: Motivated Candle-light: flickering warm tones; "
        "Optics: Vintage Kowa Anamorphic: warm flares, high-character distortion]"
    )
    clean_desc, anchors = enrichment_utils.extract_art_direction(raw)
    assert "[ART DIRECTION" not in clean_desc
    assert "Elevated view over whitewashed rooftops." == clean_desc
    assert "flare" not in anchors.get("Aesthetic", "").lower()
    assert "70s-style typography" not in anchors.get("Aesthetic", "").lower()
    assert "volumetric" not in anchors.get("Lighting", "").lower()

    reconciled = enrichment_utils.reconcile_art_direction(
        anchors,
        {
            "lens_specification": "ARRI Signature Prime 24mm, f/8",
            "lighting_description": "Neutral 5600K midday daylight, clean white surfaces",
        },
        clean_desc,
    )
    assert "Optics" not in reconciled
    assert "Lighting" not in reconciled
    assert "Key Light" not in reconciled
    assert "amber" not in reconciled.get("Aesthetic", "").lower()


@pytest.mark.asyncio
@patch("mediagent_kit.services.aio.get_media_generation_service")
async def test_enrichment_fallback_never_leaks_bracket_art_direction(mock_get_svc):
    mock_svc = AsyncMock()
    mock_svc.generate_text.side_effect = RuntimeError("timeout")
    mock_get_svc.return_value = mock_svc

    text, _ = await enrichment_utils.enrich_prompt_with_llm(
        workspace_id="1",
        description=(
            "A ceramic cup on oak. [ART DIRECTION (NON-NEGOTIABLE) -> "
            "Mode: COMMERCIAL_PREMIUM; Lighting: Golden Hour; Optics: 35mm]"
        ),
        prompt_data={
            "cinematography": {
                "lens_specification": "50mm spherical prime, f/2.8",
                "lighting_description": "Overcast rainy window daylight",
                "color_anchors": ["matte off-white", "scratched oak"],
            }
        },
        scene_index=0,
        prompt_type="image",
    )
    assert "[ART DIRECTION" not in text
    assert "Golden Hour" not in text
    assert "matte off-white" in text


def test_presets_and_prompts_free_of_ai_slop_triggers():
    banned = re.compile(
        r"lens flares?|warm flares?|anamorphic(?: sun)? flares?|prism rainbow|"
        r"volumetric sunbeams?|70s-style typography|rich filmic saturation|"
        r"flawless skin|glass skin|shadow-less|dreamy bokeh|natural sun-flares|"
        r"maintain perfect 'golden hour'",
        re.IGNORECASE,
    )
    for look in PRODUCTION_LOOKS:
        blob = repr(look)
        assert not banned.search(
            blob
        ), f"AI-slop trigger in Look {look['name']}: {banned.findall(blob)}"
        # Ensure no Look mixes outdoor golden hour / daylight with candlelight.
        illum_blob = repr(look["recipe"].get("illumination", {})).lower()
        assert not ("daylight" in illum_blob and "candle" in illum_blob), look["name"]
        assert not ("golden hour" in illum_blob and "candle" in illum_blob), look[
            "name"
        ]

    enc_blob = repr(PRODUCTION_ENCYCLOPEDIA)
    assert not banned.search(
        enc_blob
    ), f"AI-slop trigger in encyclopedia: {banned.findall(enc_blob)}"

    # Ensure brand-name split rule no longer contradicts SPELL THE WORDS.
    assert (
        "DO NOT use specific brand names"
        not in generation_prompts.BASE_IMAGE_ENRICHMENT_INSTRUCTION
    )
    assert "No motion blur" not in generation_prompts.BASE_IMAGE_ENRICHMENT_INSTRUCTION
