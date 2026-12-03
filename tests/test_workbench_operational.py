"""Mode C: operational panels read from an instance's MCP service, server-side and read-only."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentloom import lifecycle
from agentloom.instance import MANIFEST_RELPATH
from agentloom.workbench import app as wb
from agentloom.workbench import operational

HDR = {wb.API_HEADER: "1"}
TOKEN = "als_test0000_" + "f" * 64
TOOLS = [
    {"name": "messages/list", "annotations": {"readOnlyHint": True}},
    {"name": "messages/get", "annotations": {"readOnlyHint": True}},
    {"name": "tasks/my_tasks", "annotations": {"readOnlyHint": True}},
    {"name": "projects/list", "annotations": {"readOnlyHint": True}},
    {"name": "teams/members/list", "annotations": {"readOnlyHint": True}},
    {"name": "leaky/list", "annotations": {"readOnlyHint": True}},
    {"name": "tasks/create", "annotations": {"readOnlyHint": False}},
    {"name": "unannotated/list"},
]
RESULTS = {
    "messages/list": {"success": True, "count": 2, "messages": [
        {"id": 7, "title": "Deploy plan", "reporter": "alice", "recipient": "coordinator", "status": "open",
         "created_at": "2026-12-01", "description": "secret body is not in the list"},
        {"id": 8, "title": "Re: data", "reporter": "coordinator", "recipient": "alice", "status": "resolved",
         "created_at": "2026-12-02"}]},
    "messages/get": {"success": True, "message": {"id": 7, "title": "Deploy plan", "reporter": "alice",
                                                  "recipient": "coordinator", "status": "open", "description": "Full text",
                                                  "replies": [{"author": "coordinator", "note": "On it", "created_at": "2026-12-02"}]}},
    "tasks/my_tasks": {"success": True, "count": 1, "tasks": [{"id": "T1", "name": "Write tests", "status": "in_progress",
                                                               "project_name": "Workbench", "updated_at": "2026-12-03"}]},
    "projects/list": {"success": True, "projects": [{"id": "P1", "name": "Workbench", "status": "active"}]},
    "teams/members/list": {"success": True, "members": [{"user_id": "u1", "full_name": "Alice", "role": "lead"}]},
    "leaky/list": {"success": True, "items": [{"title": f"echo {TOKEN}"}]},
}


class FakeService:
    def __init__(self):
        self.calls: list[tuple[str, dict, str]] = []
        service = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                return

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                service.calls.append((body["method"], body.get("params") or {}, self.headers.get("Authorization", "")))
                if body["method"] == "tools/list":
                    result = {"tools": TOOLS}
                else:
                    name = body["params"]["name"]
                    result = {"content": [{"type": "text", "text": json.dumps(RESULTS.get(name, {"success": True}))}]}
                out = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result, "error": None}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/mcp"

    def tools_called(self) -> list[str]:
        return [p.get("name") for m, p, _ in self.calls if m == "tools/call"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def fake():
    service = FakeService()
    yield service
    service.close()


@pytest.fixture
def instance(tmp_path):
    root = tmp_path / "ops-agent"
    lifecycle.init(root, name="Ops Agent", domain="hydrology", layer0="none", verify=False)
    return root


def configure(root: Path, url: str, panels: dict | None = None):
    path = root / MANIFEST_RELPATH
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest.setdefault("workbench", {})["operational"] = {
        "url": url, "token_env": "WB_OPS_TOKEN", "agent_env": "WB_OPS_AGENT",
        "panels": panels if panels is not None else {
            "messages": {"tool": "messages/list", "args": {"caller": "{agent}", "limit": 50}},
            "message": {"tool": "messages/get", "args": {"message_id": "{id}", "caller": "{agent}"}},
            "tasks": {"tool": "tasks/my_tasks", "args": {"user_id": "u1"}},
            "projects": {"tool": "projects/list"},
            "team": {"tool": "teams/members/list", "args": {"team_id": "t1"}},
        }}
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def client(root: Path) -> TestClient:
    return TestClient(wb.create_app(root, port=8760), base_url="http://127.0.0.1:8760")


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("WB_OPS_TOKEN", TOKEN)
    monkeypatch.setenv("WB_OPS_AGENT", "alice")


def test_not_configured(instance):
    c = client(instance)
    assert c.get("/api/ops", headers=HDR).json() == {"configured": False, "reason": "not configured"}
    r = c.get("/api/ops/messages", headers=HDR)
    assert r.status_code == 404 and r.json()["state"] == "unconfigured"


def test_invalid_config_is_reported(instance, fake):
    configure(instance, fake.url, {"inbox": {"tool": "messages/list"}})
    status = client(instance).get("/api/ops", headers=HDR).json()
    # The schema refuses an unknown panel; the panels then say the manifest is not valid.
    assert status["configured"] is False and "not valid" in status["reason"]


def test_without_a_token_nothing_is_sent(instance, fake, monkeypatch):
    configure(instance, fake.url)
    monkeypatch.delenv("WB_OPS_TOKEN", raising=False)
    c = client(instance)
    status = c.get("/api/ops", headers=HDR).json()
    assert status["configured"] and status["token"] is False and status["service"] == "no_token"
    r = c.get("/api/ops/messages", headers=HDR)
    assert r.status_code == 503 and r.json()["state"] == "no_token" and "WB_OPS_TOKEN" in r.json()["error"]
    assert fake.calls == []


def test_panels_read_the_service_with_the_token_as_a_bearer(instance, fake, env):
    configure(instance, fake.url)
    c = client(instance)
    status = c.get("/api/ops", headers=HDR).json()
    assert status["service"] == "ok" and all(p["read_only"] for p in status["panels"].values())
    msgs = c.get("/api/ops/messages", headers=HDR).json()
    assert [r["title"] for r in msgs["rows"]] == ["Deploy plan", "Re: data"]
    assert msgs["rows"][0] == {"id": "7", "title": "Deploy plan", "status": "open", "date": "2026-12-01",
                               "from": "alice", "to": "coordinator", "project": None}
    assert "secret body" not in json.dumps(msgs)  # lists carry the summary fields only
    tasks = c.get("/api/ops/tasks", headers=HDR).json()["rows"]
    assert tasks[0]["title"] == "Write tests" and tasks[0]["project"] == "Workbench"
    assert c.get("/api/ops/team", headers=HDR).json()["rows"][0]["title"] == "Alice"
    assert all(auth == f"Bearer {TOKEN}" for _, _, auth in fake.calls)
    call = next(p for m, p, _ in fake.calls if m == "tools/call" and p["name"] == "messages/list")
    assert call["arguments"] == {"caller": "alice", "limit": 50}  # {agent} filled; the token is not an argument


def test_message_detail(instance, fake, env):
    configure(instance, fake.url)
    m = client(instance).get("/api/ops/message", params={"id": "7"}, headers=HDR).json()["message"]
    assert (m["title"], m["text"], m["replies"][0]["text"]) == ("Deploy plan", "Full text", "On it")
    call = next(p for meth, p, _ in fake.calls if meth == "tools/call")
    assert call["arguments"]["message_id"] == "7"


@pytest.mark.parametrize("tool,why", [("tasks/create", "not announced as read-only"),
                                      ("unannotated/list", "not announced as read-only"),
                                      ("tasks/delete_everything", "does not offer")])
def test_only_read_only_tools_are_ever_called(instance, fake, env, tool, why):
    configure(instance, fake.url, {"tasks": {"tool": tool}})
    c = client(instance)
    r = c.get("/api/ops/tasks", headers=HDR)
    assert r.status_code == 403 and r.json()["state"] == "refused" and why in r.json()["error"]
    assert c.get("/api/ops", headers=HDR).json()["panels"]["tasks"]["read_only"] is False
    assert fake.tools_called() == []  # refused before any call


def test_an_unavailable_service_affects_only_the_panels(instance, env):
    configure(instance, "http://127.0.0.1:9/mcp")
    c = client(instance)
    status = c.get("/api/ops", headers=HDR).json()
    assert status["service"] == "unavailable"
    assert c.get("/api/ops/messages", headers=HDR).status_code == 503
    assert c.get("/api/overview", headers=HDR).status_code == 200


def test_the_token_never_leaves_the_workbench(instance, fake, env):
    configure(instance, fake.url, {"messages": {"tool": "messages/list"}, "message": {"tool": "messages/get"},
                                   "projects": {"tool": "leaky/list"}, "tasks": {"tool": "tasks/create"}})
    c = client(instance)
    responses = [c.get(path, headers=HDR) for path in ("/api/ops", "/api/ops/messages", "/api/ops/projects",
                                                        "/api/ops/tasks", "/api/ops/team", "/api/ops/message?id=7",
                                                        "/api/overview")]
    responses.append(c.get("/"))
    for r in responses:
        assert TOKEN not in r.text and TOKEN not in json.dumps(dict(r.headers))
    assert "***" in c.get("/api/ops/projects", headers=HDR).text  # the service echoed it; it was scrubbed


def test_the_workbench_rules_still_apply(instance, fake, env):
    configure(instance, fake.url)
    c = client(instance)
    assert c.get("/api/ops/messages").status_code == 403  # no API header
    assert c.post("/api/ops/messages", headers=HDR).status_code == 405  # read-only
    remote = TestClient(wb.create_app(instance, port=8760), base_url="http://example.org:8760")
    assert remote.get("/api/ops/messages", headers=HDR).status_code == 400  # Host check


def test_scrub_and_normalize_units():
    assert operational.scrub({"a": [f"x{TOKEN}y"]}, TOKEN) == {"a": ["x***y"]}
    assert operational.scrub({"a": 1}, None) == {"a": 1}
    assert operational._rows({"data": [{"id": 1}]}) == [{"id": 1}]
    assert operational._rows([{"id": 2}, "x"]) == [{"id": 2}]
    assert operational.normalize_row({"task_id": "T", "name": "n", "due_date": "d"})["id"] == "T"
