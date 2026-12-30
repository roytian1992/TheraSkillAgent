from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient


def _app():
    from theraskill_agent.resource_api import router

    app = FastAPI()
    app.include_router(router)
    return app


def test_provider_settings_are_redacted_and_saved_locally(tmp_path, monkeypatch):
    from theraskill_agent.initialize import initialize_project

    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path))
    initialize_project(tmp_path)
    with TestClient(_app()) as client:
        current = client.get("/api/resources/providers/config")
        assert current.status_code == 200
        assert "api_key" not in current.json()["llm"]
        payload = {
            "llm": {"model": "demo-llm", "base_url": "http://127.0.0.1:1/v1", "api_key": "sk-test-llm",
                    "assistant_timeout_seconds": 300},
            "embedding": {
                "model": "bge-m3",
                "base_url": "http://127.0.0.1:1/v1",
                "endpoint": "http://127.0.0.1:1/v1/embeddings",
                "api_key": "sk-test-embedding",
            },
        }
        rejected = client.post("/api/resources/providers/config", json={
            **payload, "embedding": {**payload["embedding"], "model": "unsupported-encoder"}
        })
        assert rejected.status_code == 400
        assert not Path(tmp_path, "configs/theraskill/providers.local.yaml").exists()
        saved = client.post("/api/resources/providers/config", json=payload)
        assert saved.status_code == 200
        assert "sk-test" not in saved.text
        local = Path(tmp_path, "configs/theraskill/providers.local.yaml")
        assert local.is_file()
        assert local.stat().st_mode & 0o777 == 0o600
        assert "sk-test-llm" in local.read_text(encoding="utf-8")
        effective = client.get("/api/resources/providers/config").json()
        assert effective["llm"]["model"] == "demo-llm"
        assert effective["llm"]["assistant_timeout_seconds"] == 300
        for value in [0, 3601, 0.5]:
            payload["llm"]["assistant_timeout_seconds"] = value
            assert client.post("/api/resources/providers/config", json=payload).status_code == 422
        payload["llm"]["assistant_timeout_seconds"] = None
        assert client.post("/api/resources/providers/config", json=payload).status_code == 200
        assert "assistant_timeout_seconds" not in client.get("/api/resources/providers/config").json()["llm"]
        assert effective["llm"]["api_key_configured"] is True
        assert "api_key" not in effective["llm"]


def test_provider_test_accepts_masked_key_and_never_returns_it(tmp_path, monkeypatch):
    from theraskill_agent.initialize import initialize_project
    from theraskill_agent import provider_smoke

    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path))
    initialize_project(tmp_path)
    seen = []

    def fake_check(kind, *, live=False, config=None):
        seen.append((kind, config or {}))
        return {"kind": kind, "status": "ok", "model": config.get("model")}

    monkeypatch.setattr(provider_smoke, "check_provider", fake_check)
    with TestClient(_app()) as client:
        result = client.post(
            "/api/resources/providers/test",
            json={
                "kind": "all",
                "llm": {"model": "new-llm", "base_url": "http://llm/v1", "api_key": ""},
                "embedding": {"model": "bge-m3", "base_url": "http://embedding/v1", "api_key": ""},
            },
        )
        assert result.status_code == 200
        assert result.json()["status"] == "ok"
        assert [kind for kind, _ in seen] == ["llm", "embedding"]
        assert all(config.get("base_url") for _, config in seen)
        assert "api_key" not in result.text


def test_editing_service_url_updates_the_effective_target_and_preserves_valid_config(tmp_path, monkeypatch):
    from theraskill_agent import provider_smoke
    from theraskill_agent.initialize import initialize_project

    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path))
    initialize_project(tmp_path)
    seen = []
    local = tmp_path / "configs/theraskill/providers.local.yaml"

    def fake_check(kind, *, live, config):
        seen.append(config)
        return {"kind": kind, "status": "ok"}

    monkeypatch.setattr(provider_smoke, "check_provider", fake_check)
    save, test = "/api/resources/providers/config", "/api/resources/providers/test"
    llm = {"model": "sample", "base_url": "http://llm.example/v1", "api_key": "fixture"}
    embedding = {"model": "bge-m3", "base_url": "http://one.example/v1/", "api_key": "fixture"}
    with TestClient(_app()) as client:
        initial = client.post(save, json={"llm": llm, "embedding": embedding})
        assert initial.json()["config"]["embedding"]["endpoint"] == "http://one.example/v1/embeddings"
        before = local.read_bytes()
        for bad in ({"model": " "}, {"base_url": " "}, {"base_url": "http://example:bad/v1"}):
            assert client.post(save, json={"llm": {**llm, **bad}, "embedding": embedding}).status_code == 400
            assert local.read_bytes() == before
        same = {**embedding, "api_key": ""}
        assert client.post(test, json={"kind": "embedding", "embedding": same}).is_success
        assert seen[-1]["api_key"] == "fixture"
        changed = {**same, "base_url": "http://two.example/v1", "endpoint": "http://one.example/v1/embeddings"}
        assert client.post(test, json={"kind": "embedding", "embedding": changed}).is_success
        assert seen[-1]["endpoint"] == "http://two.example/v1/embeddings"
        assert not seen[-1]["api_key"] and local.read_bytes() == before
        changed["endpoint"] = "http://two.example/v1/custom"
        assert client.post(save, json={"llm": llm, "embedding": changed}).is_success
        assert client.get(save).json()["embedding"]["endpoint"].endswith("/custom")
        changed["endpoint"] = ""
        assert client.post(save, json={"llm": llm, "embedding": changed}).is_success
        assert client.get(save).json()["embedding"]["endpoint"] == "http://two.example/v1/embeddings"


def test_readiness_separates_support_resource_from_general_index(tmp_path, monkeypatch):
    from theraskill_agent.initialize import initialize_project

    monkeypatch.setenv("THERASKILL_AGENT_ROOT", str(tmp_path))
    initialize_project(tmp_path)
    with TestClient(_app()) as client:
        result = client.get("/api/resources/readiness")
        assert result.status_code == 200
        body = result.json()
        assert body["index"]["ready"] is False
        assert body["support_supervision"]["ready"] is False
        assert body["support_supervision"]["release_id"] == "supervision-unconfigured"
