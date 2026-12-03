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

"""Authentication dependency for standalone Mediagent Kit REST API routers."""

import hmac
import os

from fastapi import Header, HTTPException, status


def verify_api_access(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Enforces Bearer / X-API-Key authentication on standalone API endpoints.

    - When ``MEDIAGENT_API_TOKEN`` is configured, callers must supply a matching
      ``Authorization: Bearer <token>`` or ``X-API-Key: <token>`` header.
    - When running in ``ENVIRONMENT=production`` or ``staging`` without
      ``MEDIAGENT_API_TOKEN`` configured, requests fail closed with HTTP 401.
    - In local development / unit tests where neither is set, requests pass.
    """
    expected = os.environ.get("MEDIAGENT_API_TOKEN", "").strip()
    env = os.environ.get("ENVIRONMENT", "").strip().lower()

    if not expected:
        if env in ("production", "prod", "staging"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API authentication is required in production.",
            )
        return

    supplied = ""
    if authorization and authorization.lower().startswith("bearer "):
        supplied = authorization[7:].strip()
    elif x_api_key:
        supplied = x_api_key.strip()

    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing authentication credentials.",
        )
