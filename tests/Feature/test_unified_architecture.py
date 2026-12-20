"""Integration tests verifying the unified root FastAPI + SPA + storage boundaries."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from main import app as root_app
from app.main import app as legacy_app
from app.services.storage import Storage


def test_root_and_legacy_entrypoints_share_single_app():
    assert root_app is legacy_app


def test_api_health_not_intercepted_by_spa_fallback():
    client = TestClient(root_app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

    missing_api = client.get("/api/v1/definitely-not-a-route")
    assert missing_api.status_code == 404
    assert "application/json" in missing_api.headers.get("content-type", "")


def test_public_storage_mount_excludes_private_files():
    client = TestClient(root_app)
    public_disk = Storage.disk("public")
    private_disk = Storage.disk("local")

    pub_rel = "thumbnails/_test_public_check.txt"
    priv_rel = "users/_test_private_secret.txt"
    try:
        public_disk.put(pub_rel, b"public-ok")
        private_disk.put(priv_rel, b"top-secret")

        pub_res = client.get(public_disk.url(pub_rel))
        assert pub_res.status_code == 200
        assert pub_res.content == b"public-ok"

        # Private disk paths must never be reachable via /storage
        priv_res = client.get(f"/storage/{priv_rel}")
        assert priv_res.status_code == 404

        traversal_res = client.get("/storage/../private/users/_test_private_secret.txt")
        assert traversal_res.status_code in (400, 404)
    finally:
        public_disk.delete(pub_rel)
        private_disk.delete(priv_rel)


def test_spa_serves_built_index_when_present(monkeypatch, tmp_path: Path):
    from app.core import Inertia as inertia_mod
    from app.http import StaticAssets as static_assets

    build_dir = tmp_path / "build"
    build_dir.mkdir(parents=True)
    (build_dir / "index.html").write_text("<!doctype html><html><body>CLIPTORA-SPA</body></html>", encoding="utf-8")

    monkeypatch.setattr(static_assets, "PUBLIC_DIR", tmp_path)
    monkeypatch.setattr(static_assets, "BUILD_DIR", build_dir)
    monkeypatch.setattr(inertia_mod, "PUBLIC_DIR", tmp_path)
    monkeypatch.setattr(inertia_mod, "BUILD_DIR", build_dir)

    client = TestClient(root_app)
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert "CLIPTORA-SPA" in root_res.text
    assert 'id="inertia-page"' in root_res.text

    deep_route = client.get("/projects/42/editor")
    assert deep_route.status_code == 200
    assert "CLIPTORA-SPA" in deep_route.text

    missing_asset = client.get("/assets/does-not-exist.js")
    assert missing_asset.status_code == 404
