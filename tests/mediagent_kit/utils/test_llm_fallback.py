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

"""Unit tests for Gemini 4 Neon/Hydrogen fallback, global routing, cloudpickle,
Lyria 3 Pro music default, and video-prompt art-direction sanitization."""

from __future__ import annotations

import json
import os
import pickle
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from google.adk.models import Gemini
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from demos.backend.ads_x.tools.storyboard import production_tools
from demos.backend.ads_x.utils.common import enrichment_utils
from demos.backend.ads_x.utils.common.scene_generation_utils import (
    generate_scene_video,
)
from mediagent_kit.config import MediagentKitConfig
from mediagent_kit.services.creative_studio.cs_media_generation_service import (
    CSMediaGenerationService,
)
from mediagent_kit.services.media_generation_service import MediaGenerationService
from mediagent_kit.utils.llm_fallback import (
    NARRATIVE_FALLBACK_CHAIN,
    ORCHESTRATION_FALLBACK_CHAIN,
    FallbackGemini,
    is_fallback_eligible_error,
    make_fallback_gemini,
    resolve_text_fallback_chain,
)


class _StatusError(Exception):
    def __init__(self, code: int, message: str = "error") -> None:
        super().__init__(f"{code} {message}")
        self.code = code


def _sample_llm_request() -> LlmRequest:
    return LlmRequest(
        model="gemini-4-neon",
        contents=[types.Content(role="user", parts=[types.Part.from_text(text="hi")])],
    )


def _sample_llm_response(text: str = "ok") -> LlmResponse:
    return LlmResponse(
        content=types.Content(role="model", parts=[types.Part.from_text(text=text)])
    )


@pytest.mark.asyncio
async def test_fallback_gemini_primary_neon_xhigh_succeeds():
    model = make_fallback_gemini(NARRATIVE_FALLBACK_CHAIN)
    seen: list[tuple[str | None, str | None]] = []

    async def fake_super(self, req: LlmRequest, stream: bool = False):
        tc = req.config.thinking_config if req.config else None
        lvl = getattr(tc, "thinking_level", None)
        seen.append((req.model, str(lvl.value if hasattr(lvl, "value") else lvl)))
        yield _sample_llm_response("neon ok")

    with patch.object(Gemini, "generate_content_async", new=fake_super):
        out = [r async for r in model.generate_content_async(_sample_llm_request())]

    assert len(out) == 1
    assert seen == [("gemini-4-neon", "XHIGH")]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "err",
    [
        _StatusError(429, "RESOURCE_EXHAUSTED"),
        _StatusError(503, "UNAVAILABLE"),
        _StatusError(404, "NOT_FOUND"),
        _StatusError(403, "PERMISSION_DENIED"),
        TimeoutError("DEADLINE_EXCEEDED"),
    ],
)
async def test_fallback_gemini_falls_back_to_hydrogen_xhigh_on_transient_errors(err):
    model = make_fallback_gemini(NARRATIVE_FALLBACK_CHAIN)
    seen: list[tuple[str | None, str | None]] = []

    async def fake_super(self, req: LlmRequest, stream: bool = False):
        tc = req.config.thinking_config if req.config else None
        lvl = getattr(tc, "thinking_level", None)
        seen.append((req.model, str(lvl.value if hasattr(lvl, "value") else lvl)))
        if len(seen) == 1:
            raise err
        yield _sample_llm_response("hydrogen xhigh ok")

    with patch.object(Gemini, "generate_content_async", new=fake_super):
        out = [r async for r in model.generate_content_async(_sample_llm_request())]

    assert len(out) == 1
    assert seen == [
        ("gemini-4-neon", "XHIGH"),
        ("gemini-4-hydrogen", "XHIGH"),
    ]


@pytest.mark.asyncio
async def test_fallback_gemini_falls_back_through_all_three_candidates_to_hydrogen_high():
    model = make_fallback_gemini(NARRATIVE_FALLBACK_CHAIN)
    seen: list[tuple[str | None, str | None]] = []

    async def fake_super(self, req: LlmRequest, stream: bool = False):
        tc = req.config.thinking_config if req.config else None
        lvl = getattr(tc, "thinking_level", None)
        seen.append((req.model, str(lvl.value if hasattr(lvl, "value") else lvl)))
        if len(seen) == 1:
            raise _StatusError(429, "RESOURCE_EXHAUSTED")
        if len(seen) == 2:
            raise _StatusError(503, "UNAVAILABLE")
        yield _sample_llm_response("hydrogen high ok")

    with patch.object(Gemini, "generate_content_async", new=fake_super):
        out = [r async for r in model.generate_content_async(_sample_llm_request())]

    assert len(out) == 1
    assert seen == [
        ("gemini-4-neon", "XHIGH"),
        ("gemini-4-hydrogen", "XHIGH"),
        ("gemini-4-hydrogen", "HIGH"),
    ]


@pytest.mark.asyncio
async def test_fallback_gemini_does_not_splice_after_streaming_started():
    model = make_fallback_gemini(NARRATIVE_FALLBACK_CHAIN)
    calls = 0

    async def fake_super(self, req: LlmRequest, stream: bool = False):
        nonlocal calls
        calls += 1
        yield _sample_llm_response("partial")
        raise _StatusError(503, "UNAVAILABLE")

    with patch.object(Gemini, "generate_content_async", new=fake_super):
        with pytest.raises(_StatusError):
            _ = [
                r
                async for r in model.generate_content_async(
                    _sample_llm_request(), stream=True
                )
            ]
    assert calls == 1


def test_is_fallback_eligible_error_distinguishes_400_thinking_level():
    assert is_fallback_eligible_error(_StatusError(400, "invalid prompt")) is False
    assert (
        is_fallback_eligible_error(
            _StatusError(400, "Thinking level is unsupported: THINKING_LEVEL_XHIGH")
        )
        is True
    )


def test_fallback_gemini_api_client_forces_global_location_even_in_us_central1():
    model = make_fallback_gemini(NARRATIVE_FALLBACK_CHAIN)
    env = {
        "GOOGLE_GENAI_USE_VERTEXAI": "true",
        "GOOGLE_CLOUD_PROJECT": "se-genai-testing-hub",
        "GOOGLE_CLOUD_LOCATION": "us-central1",
    }
    with (
        patch.dict(os.environ, env, clear=False),
        patch("mediagent_kit.utils.llm_fallback.Client") as mock_client_cls,
    ):
        _ = model.api_client
        kwargs = mock_client_cls.call_args.kwargs
        assert kwargs["vertexai"] is True
        assert kwargs["project"] == "se-genai-testing-hub"
        assert kwargs["location"] == "global"


def test_fallback_gemini_api_client_dual_adk_base_url_and_headers():
    """Supports both ADK 1.x (base_url) and ADK 2.x (_base_url_and_api_version),
    plus callable or dict-valued _tracking_headers."""
    env = {
        "GOOGLE_GENAI_USE_VERTEXAI": "true",
        "GOOGLE_CLOUD_PROJECT": "se-genai-testing-hub",
    }

    # Case 1: ADK 1.29.0 shape — no _base_url_and_api_version, dict _tracking_headers
    class _Adk1xFallback(FallbackGemini):
        _base_url_and_api_version = None  # simulates attribute absent/None
        base_url: str | None = "https://custom-adk1.example"

    m1 = _Adk1xFallback(
        model="gemini-4-neon",
        thinking_level="XHIGH",
        fallback_chain=(("gemini-4-hydrogen", "HIGH"),),
    )
    m1.__dict__["_tracking_headers"] = {"x-adk-track": "dict-v1"}
    with (
        patch.dict(os.environ, env, clear=False),
        patch("mediagent_kit.utils.llm_fallback.Client") as mock_client_cls,
    ):
        _ = m1.api_client
        http_opts = mock_client_cls.call_args.kwargs["http_options"]
        assert http_opts.base_url == "https://custom-adk1.example"
        assert http_opts.api_version is None
        assert http_opts.headers == {"x-adk-track": "dict-v1"}

    # Case 2: ADK 2.x shape — _base_url_and_api_version tuple, callable _tracking_headers
    class _Adk2xFallback(FallbackGemini):
        @property
        def _base_url_and_api_version(self):
            return ("https://custom-adk2.example", "v1beta1")

        def _tracking_headers(self):
            return {"x-adk-track": "callable-v2"}

    m2 = _Adk2xFallback(
        model="gemini-4-neon",
        thinking_level="XHIGH",
        fallback_chain=(("gemini-4-hydrogen", "HIGH"),),
    )
    with (
        patch.dict(os.environ, env, clear=False),
        patch("mediagent_kit.utils.llm_fallback.Client") as mock_client_cls,
    ):
        _ = m2.api_client
        http_opts = mock_client_cls.call_args.kwargs["http_options"]
        assert http_opts.base_url == "https://custom-adk2.example"
        assert http_opts.api_version == "v1beta1"
        assert http_opts.headers == {"x-adk-track": "callable-v2"}


def test_fallback_gemini_projects_model_omits_unsupported_enterprise_kwarg():
    """google-genai 1.x Client.__init__ has no 'enterprise' kwarg."""
    captured: dict[str, object] = {}

    class _Genai1xClient:
        def __init__(
            self,
            *,
            vertexai=None,
            project=None,
            location=None,
            http_options=None,
        ):
            captured.update(
                vertexai=vertexai,
                project=project,
                location=location,
                http_options=http_options,
            )

    model = FallbackGemini(
        model="projects/p/locations/global/publishers/google/models/gemini-4-neon",
        thinking_level="XHIGH",
        fallback_chain=(),
    )
    env = {"GOOGLE_CLOUD_PROJECT": "se-genai-testing-hub"}
    with (
        patch.dict(os.environ, env, clear=False),
        patch("mediagent_kit.utils.llm_fallback.Client", _Genai1xClient),
    ):
        _ = model.api_client
    assert captured["vertexai"] is True
    assert captured["location"] == "global"
    assert "enterprise" not in captured


def test_fallback_gemini_and_ads_x_app_roundtrip_serialization():
    model = make_fallback_gemini(NARRATIVE_FALLBACK_CHAIN)
    # Populate cached api_client to prove __getstate__ strips live clients.
    model.__dict__["api_client"] = MagicMock()
    restored = pickle.loads(pickle.dumps(model))
    assert isinstance(restored, FallbackGemini)
    assert restored.candidate_chain() == list(NARRATIVE_FALLBACK_CHAIN)
    assert "api_client" not in restored.__dict__

    try:
        import cloudpickle
    except ImportError:  # pragma: no cover
        # Stdlib pickle cannot serialize pre-existing local closures inside
        # ads_x.agent.instrument_agent; Agent Engine deploys with cloudpickle.
        return

    model.__dict__["api_client"] = MagicMock()
    cp_restored = cloudpickle.loads(cloudpickle.dumps(model))
    assert isinstance(cp_restored, FallbackGemini)
    assert cp_restored.candidate_chain() == list(NARRATIVE_FALLBACK_CHAIN)
    assert "api_client" not in cp_restored.__dict__

    from ads_x.agent import app as ads_x_app

    restored_app = cloudpickle.loads(cloudpickle.dumps(ads_x_app))
    assert restored_app.name == "ads_x"
    assert restored_app.root_agent.name == "ads_x_agent"


def test_all_14_ads_x_llm_agents_use_gemini_4_fallback_stack():
    from ads_x import agent as ads_x_agent

    narrative_agents = [
        ads_x_agent.parameters_agent,
        ads_x_agent.strategy_agent,
        ads_x_agent.storyboard_agent_creative,
        ads_x_agent.storyboard_agent_templated,
        ads_x_agent.strategy_gate_agent,
        ads_x_agent.storyboard_gate_agent,
    ]
    orchestration_agents = [
        ads_x_agent.root_agent,
        ads_x_agent.user_assets_agent,
        ads_x_agent.storyboard_router,
        ads_x_agent.frames_agent,
        ads_x_agent.videos_agent,
        ads_x_agent.generation_agent,
        ads_x_agent.frame_gate_agent,
        ads_x_agent.final_cut_gate_agent,
    ]
    assert len(narrative_agents) + len(orchestration_agents) == 14

    for ag in narrative_agents:
        assert isinstance(ag.canonical_model, FallbackGemini), ag.name
        assert ag.canonical_model.candidate_chain() == list(NARRATIVE_FALLBACK_CHAIN)
        assert ag.canonical_model.vertex_location == "global"

    for ag in orchestration_agents:
        assert isinstance(ag.canonical_model, FallbackGemini), ag.name
        assert ag.canonical_model.candidate_chain() == list(
            ORCHESTRATION_FALLBACK_CHAIN
        )
        assert ag.canonical_model.vertex_location == "global"


@pytest.mark.asyncio
async def test_cs_generate_text_walks_neon_to_hydrogen_high_on_global():
    cfg = MediagentKitConfig(
        google_cloud_project="se-genai-testing-hub",
        model_target_location="us-central1",
        cs_backend_url="http://backend:8080",
    )
    svc = CSMediaGenerationService(workspace_id="1", user_auth_token="tok", config=cfg)
    ok_resp = MagicMock()
    ok_resp.candidates = None
    ok_resp.text = "final narrative"

    with (
        patch("google.genai.Client") as mock_client_cls,
        patch("asyncio.sleep", new=AsyncMock()),
    ):
        client = MagicMock()
        client.models.generate_content.side_effect = [
            _StatusError(429, "RESOURCE_EXHAUSTED"),
            _StatusError(503, "UNAVAILABLE"),
            ok_resp,
        ]
        mock_client_cls.return_value = client

        text = await svc.generate_text(
            workspace_id="1", prompt="Draft narrative", purpose="enrichment"
        )

    assert text == "final narrative"
    locations = [c.kwargs["location"] for c in mock_client_cls.call_args_list]
    assert locations == ["global", "global", "global"]
    models_levels = []
    for call in client.models.generate_content.call_args_list:
        tc = call.kwargs["config"].thinking_config
        lvl = getattr(tc, "thinking_level", None)
        models_levels.append(
            (call.kwargs["model"], str(lvl.value if hasattr(lvl, "value") else lvl))
        )
    assert models_levels == [
        ("gemini-4-neon", "XHIGH"),
        ("gemini-4-hydrogen", "XHIGH"),
        ("gemini-4-hydrogen", "HIGH"),
    ]


def test_native_generate_text_with_gemini_falls_back_on_429():
    mock_assets = MagicMock()
    mock_assets.save_asset.return_value = "saved_txt"
    cfg = MediagentKitConfig(
        google_cloud_project="se-genai-testing-hub",
        google_cloud_location="us-central1",
    )
    svc = MediaGenerationService(asset_service=mock_assets, config=cfg)

    ok_part = MagicMock(text="fallback ok", thought=False)
    ok_resp = MagicMock(prompt_feedback=None)
    ok_resp.candidates = [MagicMock(content=MagicMock(parts=[ok_part]))]

    calls = []

    def fake_gen(**kwargs):
        calls.append((kwargs["model"], kwargs.get("thinking_level")))
        if len(calls) == 1:
            raise _StatusError(429, "RESOURCE_EXHAUSTED")
        return ok_resp

    svc._get_genai_client = MagicMock(return_value=MagicMock())
    svc._generate_gemini_text_content = MagicMock(side_effect=fake_gen)

    res = svc.generate_text_with_gemini(user_id="u1", file_name="n.txt", prompt="hello")
    assert res == "saved_txt"
    assert calls == [
        ("gemini-4-neon", "XHIGH"),
        ("gemini-4-hydrogen", "XHIGH"),
    ]


@pytest.mark.asyncio
async def test_cs_generate_video_and_scene_video_strip_art_direction_brackets():
    dirty_prompt = (
        "[CHARACTER REQUIRED] Couple walks beneath stone temple arches. "
        "[ART DIRECTION (NON-NEGOTIABLE) -> Mode: COMMERCIAL_PREMIUM; "
        "Aesthetic: Sun-bleached landscape, anodised metal and ripstop nylon]"
    )
    cfg = MediagentKitConfig(cs_backend_url="http://backend:8080")
    svc = CSMediaGenerationService(workspace_id="1", user_auth_token="tok", config=cfg)
    with patch("httpx.AsyncClient") as mock_cls:
        client = AsyncMock()
        mock_cls.return_value.__aenter__.return_value = client
        post_resp = MagicMock(status_code=200)
        post_resp.json.return_value = {"id": 77}
        poll_resp = MagicMock(status_code=200)
        poll_resp.json.return_value = {
            "id": 77,
            "status": "completed",
            "durationSeconds": 4.0,
            "gcsUris": ["gs://b/77.mp4"],
        }
        client.post.return_value = post_resp
        client.get.return_value = poll_resp

        await svc.generate_video(
            workspace_id="1",
            prompt=dirty_prompt,
            aspect_ratio="16:9",
            duration_seconds=4,
            file_name="clip.mp4",
        )
        sent = client.post.call_args.kwargs["json"]["prompt"]
        assert sent == "Couple walks beneath stone temple arches."
        assert "[ART DIRECTION" not in sent
        assert "ripstop nylon" not in sent

    # Also verify scene_generation_utils sanitizes unclosed/Unicode blocks.
    mock_svc = MagicMock()
    mock_svc.generate_video = AsyncMock(return_value=MagicMock(id="v2"))
    with patch(
        "mediagent_kit.services.aio.get_media_generation_service",
        return_value=mock_svc,
    ):
        await generate_scene_video(
            workspace_id="1",
            scene={"first_frame_prompt": {"assets": []}},
            index=0,
            valid_duration=4.0,
            aspect_ratio="16:9",
            allow_veo_audio=False,
            veo_method="image_to_video",
            first_frame_asset=MagicMock(id="10", file_name="f.png"),
            final_video_prompt=(
                "Slow dolly forward. [ART DIRECTION (NON-NEGOTIABLE) → Mode: X"
            ),
        )
    assert mock_svc.generate_video.call_args.kwargs["prompt"] == "Slow dolly forward."


@pytest.mark.asyncio
@patch("mediagent_kit.services.aio.get_media_generation_service")
async def test_video_enrichment_drops_static_material_look_aesthetics(mock_get_svc):
    mock_svc = AsyncMock()
    mock_svc.generate_text.return_value = "Slow glide across the courtyard."
    mock_get_svc.return_value = mock_svc

    await enrichment_utils.enrich_prompt_with_llm(
        workspace_id="1",
        description=(
            "Couple walks past weathered stone pillars. "
            "[ART DIRECTION (NON-NEGOTIABLE) -> Mode: COMMERCIAL_PREMIUM; "
            "Aesthetic: Sun-bleached landscape, anodised metal and ripstop nylon; "
            "Cast: Explorer; Wardrobe: Technical shell; Lighting: Hard sun]"
        ),
        prompt_data={"cinematography": {"camera_description": "slow dolly"}},
        scene_index=0,
        prompt_type="video",
    )
    sent_packet = mock_svc.generate_text.call_args.kwargs["prompt"]
    assert "anodised metal" not in sent_packet
    assert "ripstop nylon" not in sent_packet
    assert "[ART DIRECTION" not in sent_packet


def test_romantic_cultural_travel_does_not_pick_outdoor_gear_look():
    from demos.backend.ads_x.utils.storyboard.production_presets import (
        get_looks_for_tier,
    )

    chosen = production_tools._score_look(
        get_looks_for_tier("commercial"),
        theme="Romantic cultural travel in Cambodia & Angkor Wat",
        tone="warm, authentic, intimate",
    )
    assert chosen["name"] == "Nostalgic Warm Film"


def test_mediagent_config_json_valid_and_matches_target_stack():
    repo_root = Path(__file__).resolve().parents[3]
    data = json.loads((repo_root / "mediagent_config.json").read_text())
    models = data["models"]
    assert models["text"]["default"] == "gemini-4-neon"
    assert models["text"]["thinking_level"] == "XHIGH"
    assert resolve_text_fallback_chain(models["text"]) == list(NARRATIVE_FALLBACK_CHAIN)
    assert models["image_gemini"]["default"] == "gemini-nano-banana-2.1"
    assert models["image_gemini"]["resolution"] == "2K"
    assert models["video"]["default"] == "gemini-omni-1.2-flash"
    assert models["music"]["default"] == "lyria-3-pro-preview"
    assert models["tts"]["default"] == "gemini-3.1-flash-tts-preview"
