"""Stdio-to-Streamable-HTTP MCP proxy for Google's Gemini Notebook MCP server."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any

DEFAULT_MCP_URL = "https://notebook.googleapis.com/mcp"
DEFAULT_PROTOCOL_VERSION = "2025-03-26"
TOKEN_TTL_SECONDS = 2700  # 45 minutes


class TokenManager:
    """Caches and refreshes gcloud Application Default Credentials access tokens."""

    def __init__(self, gcloud_cmd: str, ttl_seconds: int = TOKEN_TTL_SECONDS) -> None:
        self._gcloud_cmd = gcloud_cmd
        self._ttl_seconds = ttl_seconds
        self._token: str | None = None
        self._expires_at: float = 0.0

    def invalidate(self) -> None:
        self._token = None
        self._expires_at = 0.0

    def get_token(self, force_refresh: bool = False) -> str:
        now = time.monotonic()
        if not force_refresh and self._token and now < self._expires_at:
            return self._token

        cmd = [
            self._gcloud_cmd,
            "auth",
            "application-default",
            "print-access-token",
        ]
        if os.name == "nt" and self._gcloud_cmd.lower().endswith((".cmd", ".bat")):
            cmd = ["cmd.exe", "/c", *cmd]

        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=30,
        )
        token = proc.stdout.strip()
        if not token:
            raise RuntimeError("gcloud returned an empty access token")

        self._token = token
        self._expires_at = now + self._ttl_seconds
        return token


def emit_json(payload: dict[str, Any]) -> None:
    """Write a single compact JSON-RPC message line to stdout."""
    sys.stdout.write(json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n")
    sys.stdout.flush()


def emit_error(msg_id: Any, code: int, message: str) -> None:
    """Emit a JSON-RPC 2.0 error object when a request has an id."""
    emit_json(
        {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {
                "code": code,
                "message": message,
            },
        }
    )


def parse_sse_events(raw_text: str) -> list[dict[str, Any]]:
    """Parse text/event-stream response bodies into JSON-RPC message dicts."""
    events: list[dict[str, Any]] = []
    data_lines: list[str] = []

    def flush_event() -> None:
        if not data_lines:
            return
        payload = "\n".join(data_lines).strip()
        data_lines.clear()
        if not payload or payload == "[DONE]":
            return
        parsed = json.loads(payload)
        if isinstance(parsed, list):
            events.extend(item for item in parsed if isinstance(item, dict))
        elif isinstance(parsed, dict):
            events.append(parsed)

    for line in raw_text.splitlines():
        if line == "":
            flush_event()
        elif line.startswith("data:"):
            value = line[5:]
            if value.startswith(" "):
                value = value[1:]
            data_lines.append(value)

    flush_event()
    return events


class GeminiNotebookProxy:
    """Forwards stdio JSON-RPC messages to the Streamable HTTP MCP endpoint."""

    def __init__(self, url: str, project_id: str, token_manager: TokenManager) -> None:
        self._url = url
        self._project_id = project_id
        self._token_manager = token_manager
        self._session_id: str | None = None
        self._protocol_version: str = DEFAULT_PROTOCOL_VERSION

    def _build_headers(self, token: str, protocol_version: str) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {token}",
            "x-goog-user-project": self._project_id,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": protocol_version,
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        return headers

    def _send_http(
        self,
        body_bytes: bytes,
        protocol_version: str,
        force_refresh: bool = False,
    ) -> tuple[int, str, str]:
        token = self._token_manager.get_token(force_refresh=force_refresh)
        req = urllib.request.Request(
            self._url,
            data=body_bytes,
            headers=self._build_headers(token, protocol_version),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            session_header = resp.headers.get("Mcp-Session-Id")
            if session_header:
                self._session_id = session_header
            content_type = resp.headers.get("Content-Type", "")
            text = resp.read().decode("utf-8", errors="replace")
            return resp.status, content_type, text

    def handle_message(self, msg: dict[str, Any]) -> None:
        is_initialize = msg.get("method") == "initialize"
        request_protocol_version = self._protocol_version
        if is_initialize:
            params = msg.get("params")
            if isinstance(params, dict):
                pv = params.get("protocolVersion")
                if isinstance(pv, str) and pv.strip():
                    request_protocol_version = pv.strip()
                    self._protocol_version = request_protocol_version

        body_bytes = json.dumps(msg, ensure_ascii=False).encode("utf-8")

        try:
            status, content_type, text = self._send_http(
                body_bytes, request_protocol_version, force_refresh=False
            )
        except urllib.error.HTTPError as err:
            if err.code == 401:
                self._token_manager.invalidate()
                status, content_type, text = self._send_http(
                    body_bytes, request_protocol_version, force_refresh=True
                )
            else:
                err_body = err.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"HTTP {err.code}: {err_body}") from err

        if status in (202, 204) or not text.strip():
            return

        if "text/event-stream" in content_type.lower():
            responses = parse_sse_events(text)
        else:
            parsed = json.loads(text)
            responses = parsed if isinstance(parsed, list) else [parsed]

        for item in responses:
            if not isinstance(item, dict):
                continue
            if is_initialize and isinstance(item.get("result"), dict):
                negotiated = item["result"].get("protocolVersion")
                if isinstance(negotiated, str) and negotiated.strip():
                    self._protocol_version = negotiated.strip()
            emit_json(item)


def main() -> int:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
    if not project_id:
        print(
            "Missing required environment variable: GOOGLE_CLOUD_PROJECT",
            file=sys.stderr,
        )
        return 1

    gcloud_cmd = os.environ.get("GCLOUD_CMD", "gcloud").strip() or "gcloud"
    mcp_url = os.environ.get("GEMINI_NOTEBOOK_MCP_URL", DEFAULT_MCP_URL).strip() or DEFAULT_MCP_URL

    proxy = GeminiNotebookProxy(
        url=mcp_url,
        project_id=project_id,
        token_manager=TokenManager(gcloud_cmd=gcloud_cmd),
    )

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue

        msg: Any = None
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict):
                continue
            proxy.handle_message(msg)
        except Exception as exc:  # noqa: BLE001 - forward error safely to MCP client
            print(f"[gemini-notebook-mcp-proxy] Error: {exc}", file=sys.stderr)
            if isinstance(msg, dict) and "id" in msg:
                emit_error(msg["id"], -32000, str(exc))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
