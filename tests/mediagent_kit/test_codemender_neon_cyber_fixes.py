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

"""Regression tests for Round-2 CodeMender (Neon Cyber) security fixes."""

from __future__ import annotations

import asyncio
import copy
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from mediagent_kit.api.assets import get_asset_service, router as assets_router
from mediagent_kit.api.canvases import (
    CANVAS_CSP_HEADER,
    get_asset_service as get_canvas_asset_service,
    get_canvas_service,
    router as canvases_router,
)
from mediagent_kit.api.video_stitching import (
    get_canvas_service as get_stitch_canvas_service,
    get_job_orchestrator_service as get_stitch_job_orchestrator_service,
    router as stitching_router,
)
from mediagent_kit.services.aio.firestore_session_service import (
    FirestoreSessionService,
    _validate_doc_segment,
)
from mediagent_kit.services.creative_studio.cs_storyboard_service import (
    _validate_path_id as validate_storyboard_id,
)
from mediagent_kit.services.creative_studio.cs_timeline_service import (
    _validate_path_id as validate_timeline_id,
)
from mediagent_kit.services.errors import ValidationError
from mediagent_kit.services.job_orchestrator_service import JobOrchestratorService
from mediagent_kit.services.media_generation_service import _to_gemini_tts_markup
from mediagent_kit.services.types import AssetBlob, Html, VideoClip, VideoTimeline
from mediagent_kit.services.types.jobs import JobStatus
from mediagent_kit.services.types.timeline import Trim
from mediagent_kit.services.video_stitching_service import VideoStitchingService


def test_production_looks_not_mutated_by_set_look_and_edit_look_field():
    from ads_x.tools.storyboard.look_tools import (
        RECIPE_KEY,
        edit_look_field,
        set_look,
    )
    from ads_x.utils.storyboard.production_presets import PRODUCTION_LOOKS

    first_look = PRODUCTION_LOOKS[0]
    look_name = first_look["name"]
    original_snapshot = copy.deepcopy(first_look)

    ctx = MagicMock()
    ctx.state = {}
    asyncio.run(set_look(ctx, look_name))
    ctx.state[RECIPE_KEY]["camera_and_lens"] = "POISONED_CAMERA"
    ctx.state[RECIPE_KEY]["fidelity_guards"].append("POISONED_GUARD")

    assert PRODUCTION_LOOKS[0] == original_snapshot

    asyncio.run(edit_look_field(ctx, "lighting", "ANOTHER_MUTATION"))
    assert PRODUCTION_LOOKS[0] == original_snapshot


def test_download_authorized_gcs_blob_rejects_foreign_bucket_and_traversal(monkeypatch):
    from utils.adk import _download_authorized_gcs_blob

    monkeypatch.setenv("ASSET_SERVICE_GCS_BUCKET", "allowed-bucket")

    with patch(
        "mediagent_kit.services.aio.get_config",
        return_value=SimpleNamespace(asset_service_gcs_bucket="allowed-bucket"),
    ):
        with pytest.raises(PermissionError):
            _download_authorized_gcs_blob(
                "gs://evil-bucket/user1/file.png",
                workspace_id="user1",
                user_id="user1",
            )

        with pytest.raises(ValueError):
            _download_authorized_gcs_blob(
                "gs://allowed-bucket/user1/../other/file.png",
                workspace_id="user1",
                user_id="user1",
            )

        with pytest.raises(PermissionError):
            _download_authorized_gcs_blob(
                "gs://allowed-bucket/other-user/file.png",
                workspace_id="user1",
                user_id="user1",
            )

        # Reserved top-level workspace_id='assets' must not grant access to other tenants
        with pytest.raises(PermissionError):
            _download_authorized_gcs_blob(
                "gs://allowed-bucket/assets/victim_user/asset1/1/secret.png",
                workspace_id="assets",
                user_id="attacker_user",
            )


def test_download_authorized_gcs_blob_fails_closed_when_bucket_unconfigured(monkeypatch):
    from utils.adk import _download_authorized_gcs_blob

    monkeypatch.delenv("ASSET_SERVICE_GCS_BUCKET", raising=False)
    monkeypatch.delenv("GENMEDIA_BUCKET", raising=False)

    with patch(
        "mediagent_kit.services.aio.get_config",
        return_value=SimpleNamespace(asset_service_gcs_bucket=""),
    ):
        with pytest.raises(PermissionError):
            _download_authorized_gcs_blob(
                "gs://any-bucket/user1/file.png",
                workspace_id="user1",
                user_id="user1",
            )


def test_creative_studio_path_id_validation():
    assert validate_storyboard_id("sb_123-abc", "storyboard_id") == "sb_123-abc"
    assert validate_timeline_id("tl_456-xyz", "timeline_id") == "tl_456-xyz"

    for bad in ("../admin", "123/../../secret", "id?foo=bar", "id#frag", "", "a b"):
        with pytest.raises(ValidationError):
            validate_storyboard_id(bad, "storyboard_id")
        with pytest.raises(ValidationError):
            validate_timeline_id(bad, "timeline_id")


def test_firestore_session_segment_validation_and_collision_protection():
    for bad in ("", ".", "..", "a/b", "a\\b", "a\x00b"):
        with pytest.raises(ValueError):
            _validate_doc_segment(bad, "session_id")

    mock_db = MagicMock()
    svc = FirestoreSessionService(
        db=mock_db, asset_service=MagicMock(), config=MagicMock()
    )

    # Simulate doc ID collision: app="a_b", user="c" vs app="a", user="b_c"
    mock_doc = MagicMock()
    mock_doc.exists = True
    mock_doc.to_dict.return_value = {
        "app_name": "a_b",
        "user_id": "c",
        "session_id": "s1",
        "state": {},
    }
    mock_doc_ref = MagicMock()
    mock_doc_ref.get = MagicMock(return_value=mock_doc)
    mock_db.collection.return_value.document.return_value = mock_doc_ref

    result = asyncio.run(
        svc.get_session(app_name="a", user_id="b_c", session_id="s1")
    )
    assert result is None


def test_canvas_html_sanitizer_blocks_xss_mxss_and_preserves_body_after_meta():
    from creative_toolbox.tools.canvas_tools import _sanitize_html_content

    payload = (
        '<!DOCTYPE html><html><head><meta charset="UTF-8">'
        "<style>body { color: red; } </style><script>alert(1)</script></head>"
        '<body><p>Hello &lt;script&gt;alert(2)&lt;/script&gt;</p>'
        '<img src="x" onerror="alert(3)" />'
        '<a href="javascript:alert(4)">bad</a>'
        '<img src="data:image/svg+xml;base64,PHN2Zy8+">'
        '<img src="asset://hero.png" /></body></html>'
    )
    cleaned = _sanitize_html_content(payload)
    assert "<script" not in cleaned.lower()
    assert "onerror" not in cleaned.lower()
    assert "javascript:" not in cleaned.lower()
    assert "data:image/svg+xml" not in cleaned.lower()
    assert "&lt;script&gt;" in cleaned
    assert 'src="asset://hero.png"' in cleaned
    assert "<p>Hello" in cleaned


def test_api_view_canvas_sanitizes_and_sets_csp():
    app = FastAPI()
    app.include_router(canvases_router)

    mock_canvas_svc = MagicMock()
    mock_asset_svc = MagicMock()
    mock_asset_svc.list_assets.return_value = []
    mock_canvas = MagicMock()
    mock_canvas.user_id = "ws1"
    mock_canvas.html = Html(
        content='<meta charset="utf-8"><p>Safe</p><script>evil()</script><img src="x" onload="evil()">',
        asset_ids=[],
    )
    mock_canvas_svc.get_canvas.return_value = mock_canvas

    app.dependency_overrides[get_canvas_service] = lambda: mock_canvas_svc
    app.dependency_overrides[get_canvas_asset_service] = lambda: mock_asset_svc
    client = TestClient(app)

    resp = client.get("/workspaces/ws1/canvases/c1/view")
    assert resp.status_code == 200
    assert "<script" not in resp.text.lower()
    assert "onload" not in resp.text.lower()
    assert "<p>Safe</p>" in resp.text
    assert resp.headers["content-security-policy"] == CANVAS_CSP_HEADER
    assert resp.headers["x-content-type-options"] == "nosniff"


def test_api_view_asset_forces_attachment_and_sandbox_for_html_and_svg():
    app = FastAPI()
    app.include_router(assets_router)

    mock_asset_svc = MagicMock()
    mock_asset = MagicMock()
    mock_asset.user_id = "ws1"
    mock_asset.current_version = 1
    mock_asset_svc.get_asset_by_id.return_value = mock_asset
    mock_asset_svc.get_asset_blob.return_value = AssetBlob(
        content=b"<svg onload=alert(1)/>",
        file_name='evil"\r\n.svg',
        mime_type="image/svg+xml",
    )

    app.dependency_overrides[get_asset_service] = lambda: mock_asset_svc
    client = TestClient(app)

    resp = client.get("/workspaces/ws1/assets/a1/view?version=1")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/octet-stream")
    assert "attachment;" in resp.headers["content-disposition"]
    assert "\r" not in resp.headers["content-disposition"]
    assert resp.headers["content-security-policy"] == "sandbox"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "access-control-allow-origin" not in resp.headers


def test_api_auth_fail_closed_in_production_and_validates_token(monkeypatch):
    app = FastAPI()
    app.include_router(assets_router)
    mock_asset_svc = MagicMock()
    mock_asset_svc.list_assets.return_value = []
    app.dependency_overrides[get_asset_service] = lambda: mock_asset_svc
    client = TestClient(app)

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("MEDIAGENT_API_TOKEN", raising=False)
    assert client.get("/workspaces/ws1/assets").status_code == 401

    monkeypatch.setenv("MEDIAGENT_API_TOKEN", "s3cr3t-token")
    assert client.get("/workspaces/ws1/assets").status_code == 401
    assert (
        client.get(
            "/workspaces/ws1/assets", headers={"Authorization": "Bearer wrong"}
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/workspaces/ws1/assets", headers={"Authorization": "Bearer s3cr3t-token"}
        ).status_code
        == 200
    )


def test_video_stitching_api_and_orchestrator_block_cross_workspace_idor():
    app = FastAPI()
    app.include_router(stitching_router)

    mock_canvas_svc = MagicMock()
    mock_canvas = MagicMock()
    mock_canvas.user_id = "victim_ws"
    mock_canvas_svc.get_canvas.return_value = mock_canvas

    mock_orch = MagicMock()
    app.dependency_overrides[get_stitch_canvas_service] = lambda: mock_canvas_svc
    app.dependency_overrides[get_stitch_job_orchestrator_service] = lambda: mock_orch

    client = TestClient(app)
    resp = client.post("/workspaces/attacker_ws/canvases/c1/stitch")
    assert resp.status_code == 404
    mock_orch.submit_video_stitching_job.assert_not_called()

    # Orchestrator-level defense in depth
    mock_job_svc = MagicMock()
    mock_stitch_svc = MagicMock()
    orch = JobOrchestratorService(
        background_job_runner=MagicMock(),
        job_service=mock_job_svc,
        canvas_service=mock_canvas_svc,
        media_generation_service=MagicMock(),
        video_stitching_service=mock_stitch_svc,
        config=MagicMock(),
    )
    orch._run_video_stitching_job("job1", "attacker_ws", "c1")
    mock_stitch_svc.stitch_video.assert_not_called()
    mock_job_svc.update_job_result.assert_called_once()
    assert mock_job_svc.update_job_result.call_args.args[1] == JobStatus.FAILED


def test_video_stitching_placeholder_uses_textfile_and_blocks_traversal(tmp_path):
    svc = VideoStitchingService(asset_service=MagicMock(), config=MagicMock())
    clip = VideoClip(
        placeholder="hello':textfile=/etc/passwd:expansion=normal",
        trim=Trim(offset_seconds=0.0, duration_seconds=2.0),
    )
    captured_cmd: list[str] = []

    def fake_run(cmd, **kwargs):
        captured_cmd.extend(cmd)
        return MagicMock(returncode=0)

    with patch("subprocess.run", side_effect=fake_run):
        svc._create_placeholder_clip(
            clip=clip,
            temp_dir=str(tmp_path),
            index=0,
            asset_service=MagicMock(),
            width=1280,
            height=720,
        )

    vf_arg = captured_cmd[captured_cmd.index("-vf") + 1]
    assert "expansion=none" in vf_arg
    assert "textfile=" in vf_arg
    assert "/etc/passwd" not in vf_arg

    # Path traversal in output_filename
    timeline = VideoTimeline(
        title="t", video_clips=[], audio_clips=[], transitions=[]
    )
    with pytest.raises(ValueError):
        svc.stitch_video("user1", timeline, "../..")


def test_tts_markup_no_redos():
    evil = "[" * 5000 + "a"
    t0 = time.monotonic()
    _to_gemini_tts_markup(evil)
    assert time.monotonic() - t0 < 0.5


def test_resolve_template_blocks_cubic_dos_and_dunder_traversal():
    from ads_codirector.utils.common_utils import resolve_template

    ctx = {
        "a": "{b}{b}{b}",
        "b": "X" * 100,
        "obj": SimpleNamespace(safe="ok", _secret="hidden"),
    }
    assert resolve_template("{a}", ctx) == "{b}{b}{b}"
    assert resolve_template("{obj._secret}", ctx) == "{obj._secret}"
    assert resolve_template("{obj.__class__}", ctx) == "{obj.__class__}"
    assert resolve_template("{obj.safe}", ctx) == "ok"


def test_mab_report_generator_escapes_html(tmp_path):
    from ads_codirector.mab.report_generator import (
        _format_markdown,
        generate_html_report,
    )

    formatted = _format_markdown("Normal **bold** <img src=x onerror=alert(1)>")
    assert "<strong>bold</strong>" in formatted
    assert "<img" not in formatted
    assert "&lt;img" in formatted

    out_file = tmp_path / "report.html"
    generate_html_report(
        user_prompt='<script>alert("xss")</script>',
        mab_state={
            "iterations": [
                {
                    "iteration_num": 1,
                    "ad_plan_summary": '"><svg onload=alert(1)>',
                    "reward": 0.9,
                    "arms_selected": {"visual_style": "<script>x</script>"},
                }
            ]
        },
        local_artifact_dirs={},
        output_path=str(out_file),
    )
    html_out = out_file.read_text(encoding="utf-8")
    assert '<script>alert("xss")</script>' not in html_out
    assert "<svg onload=alert(1)>" not in html_out
    assert "&lt;script&gt;" in html_out


def test_user_state_doc_id_collision_free():
    from mediagent_kit.services.aio.firestore_session_service import (
        _user_state_doc_id,
    )

    assert _user_state_doc_id("ads_x", "alice") != _user_state_doc_id("ads", "x_alice")


def test_style_cdata_breakout_blocked_in_canvas_sanitizers():
    from creative_toolbox.tools.canvas_tools import _sanitize_html_content
    from mediagent_kit.api.canvases import AssetResolvingParser

    payload = (
        "<style></@importstyle><script>alert(1)</script>"
        '<meta http-equiv="refresh" content="0;url=https://evil.example">'
        "<base href='https://evil.example/'></style>"
    )
    cleaned_tool = _sanitize_html_content(payload)
    assert "</style><script>" not in cleaned_tool.lower()
    assert "<script>" not in cleaned_tool.lower()
    assert "base-uri 'none'" in CANVAS_CSP_HEADER
    assert "form-action 'none'" in CANVAS_CSP_HEADER

    mock_asset_svc = MagicMock()
    mock_asset_svc.list_assets.return_value = []
    parser = AssetResolvingParser("ws1", mock_asset_svc)
    parser.feed(payload)
    parser.close()
    cleaned_api = parser.get_output()
    assert "</style><script>" not in cleaned_api.lower()
    assert "<script>" not in cleaned_api.lower()


def test_blob_interceptor_strips_unauthorized_file_data_part(monkeypatch):
    from google.genai import types as genai_types
    from utils.adk import blob_interceptor_callback

    monkeypatch.setenv("ASSET_SERVICE_GCS_BUCKET", "allowed-bucket")

    part = genai_types.Part.from_uri(
        file_uri="gs://private-internal-bucket/secrets/creds.pdf",
        mime_type="application/pdf",
    )
    user_content = genai_types.Content(role="user", parts=[part])
    llm_request = SimpleNamespace(contents=[user_content])
    callback_context = SimpleNamespace(
        state={"workspace_id": "1"},
        _invocation_context=SimpleNamespace(
            app_name="ads_x", user_id="attacker", session=SimpleNamespace(id="s1")
        ),
    )

    with patch(
        "mediagent_kit.services.aio.get_asset_service", return_value=MagicMock()
    ), patch(
        "mediagent_kit.services.aio.get_config",
        return_value=SimpleNamespace(asset_service_gcs_bucket="allowed-bucket"),
    ):
        asyncio.run(blob_interceptor_callback(callback_context, llm_request))

    replaced_part = llm_request.contents[-1].parts[0]
    assert getattr(replaced_part, "file_data", None) is None
    assert "Blocked unauthorized file reference" in (replaced_part.text or "")
