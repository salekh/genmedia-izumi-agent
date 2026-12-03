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

import io
import os
import re
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, StreamingResponse

import mediagent_kit.services
import mediagent_kit.services.aio
from mediagent_kit.api.auth import verify_api_access
from mediagent_kit.api.types import Asset, AssetUpdate
from mediagent_kit.services import AssetService
from mediagent_kit.services.aio import AsyncAssetService

router = APIRouter(dependencies=[Depends(verify_api_access)])

SAFE_INLINE_MIME_TYPES = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/jpg",
        "image/webp",
        "image/gif",
        "video/mp4",
        "video/webm",
        "audio/mpeg",
        "audio/mp3",
        "audio/wav",
        "audio/ogg",
        "audio/webm",
        "application/pdf",
        "text/plain",
    }
)


def _safe_disposition_filename(name: str) -> str:
    base = os.path.basename((name or "download").replace("\\", "/"))
    cleaned = re.sub(r'["\r\n\x00;]', "_", base).strip()
    return cleaned if cleaned and cleaned not in (".", "..") else "download"


def get_asset_service() -> AssetService:
    return mediagent_kit.services.get_asset_service()


def get_async_asset_service() -> AsyncAssetService:
    return mediagent_kit.services.aio.get_asset_service()


@router.post("/workspaces/{workspace_id}/assets", response_model=Asset, tags=["Assets"])
async def create_asset(
    workspace_id: str,
    file: Annotated[UploadFile, File()],
    file_name: Annotated[str, Form()],
    mime_type: Annotated[str, Form()],
    asset_service: Annotated[AsyncAssetService, Depends(get_async_asset_service)],
) -> Asset:
    """
    Creates a new asset by uploading a file. If an asset with the same file_name
    for the workspace already exists, a new version will be created.
    """
    content = await file.read()
    try:
        asset = await asset_service.save_asset(
            user_id=workspace_id,  # TODO: rename inside asset_service
            file_name=file_name,
            blob=content,
            mime_type=mime_type,
        )
        return asset
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get(
    "/workspaces/{workspace_id}/assets", response_model=list[Asset], tags=["Assets"]
)
def list_assets(
    workspace_id: str,
    asset_service: Annotated[AssetService, Depends(get_asset_service)],
) -> list[Asset]:
    """
    Lists all assets for a specific workspace.
    """
    return asset_service.list_assets(user_id=workspace_id)


@router.get(
    "/workspaces/{workspace_id}/assets/{asset_id}",
    response_model=Asset,
    tags=["Assets"],
)
def get_asset(
    workspace_id: str,
    asset_id: str,
    asset_service: Annotated[AssetService, Depends(get_asset_service)],
) -> Asset:
    """
    Retrieves a specific asset by its ID.
    """
    asset = asset_service.get_asset_by_id(asset_id)
    if not asset or asset.user_id != workspace_id:
        raise HTTPException(status_code=404, detail="Asset not found")
    return asset


@router.patch(
    "/workspaces/{workspace_id}/assets/{asset_id}",
    response_model=Asset,
    tags=["Assets"],
)
def update_asset(
    workspace_id: str,
    asset_id: str,
    update_data: AssetUpdate,
    asset_service: Annotated[AssetService, Depends(get_asset_service)],
) -> Asset:
    """
    Updates an asset's metadata (e.g., file_name).
    """
    asset = asset_service.get_asset_by_id(asset_id)
    if not asset or asset.user_id != workspace_id:
        raise HTTPException(status_code=404, detail="Asset not found")

    update_args = update_data.model_dump(exclude_unset=True)
    if not update_args:
        raise HTTPException(status_code=400, detail="No update data provided")

    updated_asset = asset_service.update_asset(asset_id, **update_args)
    if updated_asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return updated_asset


@router.delete(
    "/workspaces/{workspace_id}/assets/{asset_id}", status_code=204, tags=["Assets"]
)
def delete_asset(
    workspace_id: str,
    asset_id: str,
    asset_service: Annotated[AssetService, Depends(get_asset_service)],
) -> None:
    """
    Deletes an asset and all its versions.
    """
    asset = asset_service.get_asset_by_id(asset_id)
    if not asset or asset.user_id != workspace_id:
        raise HTTPException(status_code=404, detail="Asset not found")
    else:
        asset_service.delete_asset(asset_id)


@router.get("/workspaces/{workspace_id}/assets/{asset_id}/download", tags=["Assets"])
def download_asset(
    workspace_id: str,
    asset_id: str,
    asset_service: Annotated[AssetService, Depends(get_asset_service)],
    version: int | None = None,
) -> StreamingResponse:
    """
    Downloads a specific version of an asset. If no version is specified,
    the latest version is downloaded.
    """
    asset = asset_service.get_asset_by_id(asset_id)
    if not asset or asset.user_id != workspace_id:
        raise HTTPException(status_code=404, detail="Asset not found")

    try:
        asset_blob = asset_service.get_asset_blob(asset_id, version)
        safe_name = _safe_disposition_filename(asset_blob.file_name)
        return StreamingResponse(
            io.BytesIO(asset_blob.content),
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_name}"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get(
    "/workspaces/{workspace_id}/assets/{asset_id}/view",
    response_model=None,
    tags=["Assets"],
)
def view_asset(
    workspace_id: str,
    asset_id: str,
    request: Request,
    asset_service: Annotated[AssetService, Depends(get_asset_service)],
    version: int | None = None,
) -> StreamingResponse | RedirectResponse:
    """
    Retrieves and displays a specific version of an asset in the browser.
    If no version is specified, it redirects to the URL with the latest version.
    This endpoint supports browser caching.
    """
    asset = asset_service.get_asset_by_id(asset_id)
    if not asset or asset.user_id != workspace_id:
        raise HTTPException(status_code=404, detail="Asset not found")

    if version is None:
        url = request.url.replace_query_params(version=asset.current_version)
        return RedirectResponse(url=str(url))

    try:
        asset_blob = asset_service.get_asset_blob(asset_id, version)
        normalized_mime = (asset_blob.mime_type or "").split(";")[0].strip().lower()
        headers = {
            "Cache-Control": "private, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        }
        if normalized_mime in SAFE_INLINE_MIME_TYPES:
            media_type = normalized_mime
        else:
            safe_name = _safe_disposition_filename(asset_blob.file_name)
            media_type = "application/octet-stream"
            headers["Content-Disposition"] = f'attachment; filename="{safe_name}"'
            headers["Content-Security-Policy"] = "sandbox"
        return StreamingResponse(
            io.BytesIO(asset_blob.content),
            media_type=media_type,
            headers=headers,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
