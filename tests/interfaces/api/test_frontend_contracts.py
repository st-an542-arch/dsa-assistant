"""Контракт фронтенда и backend: значения не должны расходиться."""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from annotated_types import MaxLen
from fastapi.testclient import TestClient

from dsa_assistant.application.common.errors import ErrorCode
from dsa_assistant.application.message.dto import (
    DEFAULT_MESSAGE_PAGE_SIZE,
    MAX_MESSAGE_PAGE_SIZE,
)
from dsa_assistant.application.message.prompts import HISTORY_LIMIT
from dsa_assistant.application.user.value_objects import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)
from dsa_assistant.domain.chat.value_objects import (
    CHAT_TITLE_MAX_LENGTH,
    DEFAULT_CHAT_TITLE,
)
from dsa_assistant.domain.user.value_objects import (
    LOGIN_MAX_LENGTH,
    LOGIN_MIN_LENGTH,
    LOGIN_PATTERN,
    USER_NAME_MAX_LENGTH,
)
from dsa_assistant.interfaces.api.schemas import SendMessageRequest
from dsa_assistant.interfaces.api.sse import SseEvent

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONTRACTS_JS = PROJECT_ROOT / "public" / "site" / "static" / "js" / "contracts.js"
INDEX_HTML = PROJECT_ROOT / "public" / "site" / "index.html"
NGINX_CONF = PROJECT_ROOT / "public" / "deploy" / "nginx.conf"


def _frontend_contracts() -> dict[str, Any]:
    """Читает CONTRACTS из JS-модуля через Node.js."""
    if shutil.which("node") is None:
        pytest.skip("Node.js недоступен для проверки фронтенд-контрактов")
    url = CONTRACTS_JS.as_uri()
    script = f"import('{url}').then((m) => console.log(JSON.stringify(m.CONTRACTS)))"
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(result.stdout)


def _message_max_length() -> int:
    field = SendMessageRequest.model_fields["content"]
    for metadata in field.metadata:
        if isinstance(metadata, MaxLen):
            return metadata.max_length
    raise AssertionError("У SendMessageRequest нет ограничения MaxLen")


def test_limits_match_backend() -> None:
    limits = _frontend_contracts()["limits"]

    assert limits == {
        "LOGIN_MIN": LOGIN_MIN_LENGTH,
        "LOGIN_MAX": LOGIN_MAX_LENGTH,
        "USER_NAME_MIN": 1,
        "USER_NAME_MAX": USER_NAME_MAX_LENGTH,
        "PASSWORD_MIN": PASSWORD_MIN_LENGTH,
        "PASSWORD_MAX": PASSWORD_MAX_LENGTH,
        "CHAT_TITLE_MAX": CHAT_TITLE_MAX_LENGTH,
        "CHAT_TITLE_PREVIEW": limits["CHAT_TITLE_PREVIEW"],
        "MESSAGE_MAX": _message_max_length(),
        "MESSAGE_PAGE_SIZE": MAX_MESSAGE_PAGE_SIZE,
        "MESSAGE_HISTORY_MAX": 600,
        "HISTORY_TURNS": HISTORY_LIMIT,
    }
    assert limits["MESSAGE_PAGE_SIZE"] >= DEFAULT_MESSAGE_PAGE_SIZE


def test_error_codes_match_backend() -> None:
    contracts = _frontend_contracts()
    assert set(contracts["errorCodes"].values()) == {code.value for code in ErrorCode}


def test_sse_events_match_backend() -> None:
    contracts = _frontend_contracts()
    assert set(contracts["sseEvents"].values()) == {event.value for event in SseEvent}


def test_default_title_and_login_pattern_match_backend() -> None:
    contracts = _frontend_contracts()
    assert contracts["defaultChatTitle"] == DEFAULT_CHAT_TITLE
    assert contracts["loginPattern"] == LOGIN_PATTERN.pattern


def test_routes_match_openapi(client: TestClient) -> None:
    contracts = _frontend_contracts()
    prefix = contracts["apiPrefix"]
    schema = client.app.openapi()
    backend_paths = {path for path in schema["paths"] if path.startswith(prefix)}
    frontend_paths = {prefix + route for route in contracts["routes"].values()}

    assert frontend_paths <= backend_paths, frontend_paths - backend_paths


def test_api_prefix_is_single_source() -> None:
    contracts = _frontend_contracts()
    prefix = contracts["apiPrefix"]

    html = INDEX_HTML.read_text(encoding="utf-8")
    match = re.search(r'<meta name="dsa-api-base" content="([^"]+)"', html)
    assert match is not None
    assert match.group(1) == prefix

    nginx = NGINX_CONF.read_text(encoding="utf-8")
    assert f"location {prefix}/" in nginx
