"""An app with its views built, and the official SDK's client connected to its MCP endpoint
the way a host connects: signed in on a device, the UI extension advertised."""

from contextlib import asynccontextmanager
from pathlib import Path

import httpx2
from mcp import Client
from mcp.client.extension import advertise
from mcp.client.streamable_http import streamable_http_client

from app.factory import create_app
from app.mcp.views import LocalViews
from app.settings import Settings

ORIGIN = "https://graspy-api.example"
VIEW = '<!doctype html><html><head><meta charset="UTF-8" /></head><body></body></html>'
WORKER = "// the views' build's sandbox worker"


def mcp_app(folder: Path):
    (folder / "views").mkdir()
    (folder / "views" / "practice.html").write_text(VIEW, encoding="utf-8")
    (folder / "views" / "ui-sandbox-sw.js").write_text(WORKER, encoding="utf-8")
    settings = Settings(
        aws_bearer_token_bedrock="bedrock-test",
        session_secret="s",
        public_base_url=f"{ORIGIN}/",
        _env_file=None,
    )
    return create_app(settings, views=LocalViews(folder))


@asynccontextmanager
async def http_to(app, authorized: bool = True, device: str | None = None):
    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://test"
    ) as http:
        if authorized:
            asked = {"deviceId": device} if device else None
            token = (await http.post("/api/session", json=asked)).json()["token"]
            http.headers["Authorization"] = f"Bearer {token}"
        yield http


@asynccontextmanager
async def connected(app, device: str | None = None, plan: dict | None = None):
    async with http_to(app, device=device) as http:
        if plan is not None:
            kept = await http.put("/api/learner/curriculum", json=plan)
            assert kept.status_code == 200
        transport = streamable_http_client("http://test/mcp", http_client=http)
        ui = advertise(
            "io.modelcontextprotocol/ui", {"mimeTypes": ["text/html;profile=mcp-app"]}
        )
        async with Client(transport, extensions=[ui]) as client:
            yield client
