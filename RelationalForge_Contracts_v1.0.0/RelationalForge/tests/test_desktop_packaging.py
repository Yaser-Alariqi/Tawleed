from __future__ import annotations

import json
from pathlib import Path

import pytest

from desktop.backend_entry import _runtime_settings


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_tauri_config_declares_windows_installers_and_webview_bootstrapper():
    config = json.loads((PROJECT_ROOT / "desktop/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))

    assert config["build"]["frontendDist"] == "../../web"
    assert config["mainBinaryName"] == "RelationalForge"
    assert set(config["bundle"]["targets"]) == {"msi", "nsis"}
    assert config["bundle"]["windows"]["webviewInstallMode"]["type"] == "downloadBootstrapper"
    assert config["bundle"]["windows"]["webviewInstallMode"]["silent"] is True
    assert "desktop/binaries/relationalforge-api/" in config["bundle"]["resources"].values()


def test_desktop_frontend_routes_both_tauri_protocols_to_local_api():
    script = (PROJECT_ROOT / "web/app.js").read_text(encoding="utf-8")

    assert "window.location.protocol" in script
    assert "window.location.hostname === 'tauri.localhost'" in script
    assert "http://127.0.0.1:8765" in script


def test_rust_runtime_checks_health_endpoint_before_ui_start():
    source = (PROJECT_ROOT / "desktop/src-tauri/src/main.rs").read_text(encoding="utf-8")

    assert 'const API_HOST: &str = "127.0.0.1"' in source
    assert 'const API_PORT: u16 = 8765' in source
    assert 'const API_HEALTH_PATH: &str = "/api/v1/health"' in source
    assert "health_check()" in source
    assert "child.try_wait()" in source
    assert "desktop-api.log" in source


def test_bundled_release_requires_sidecar_instead_of_falling_back_to_python():
    source = (PROJECT_ROOT / "desktop/src-tauri/src/main.rs").read_text(encoding="utf-8")

    assert "else if cfg!(debug_assertions)" in source
    assert "Desktop backend is missing" in source
    assert "Run scripts/build_desktop_backend.ps1" in source


def test_windows_backend_only_binds_loopback(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RELATIONALFORGE_HOST", "127.0.0.1")
    monkeypatch.setenv("RELATIONALFORGE_PORT", "8765")

    assert _runtime_settings() == ("127.0.0.1", 8765)

    monkeypatch.setenv("RELATIONALFORGE_HOST", "0.0.0.0")
    with pytest.raises(RuntimeError, match="loopback"):
        _runtime_settings()


def test_windows_backend_rejects_invalid_port(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RELATIONALFORGE_HOST", "127.0.0.1")
    monkeypatch.setenv("RELATIONALFORGE_PORT", "70000")

    with pytest.raises(RuntimeError, match="between 1 and 65535"):
        _runtime_settings()


def test_release_build_script_checks_native_windows_toolchain():
    script = (PROJECT_ROOT / "scripts/build_desktop_release.ps1").read_text(encoding="utf-8")

    for requirement in ("Windows_NT", "cargo", "rustc", "node", "npm", "build_desktop_backend.ps1", "npm run build"):
        assert requirement in script


def test_sidecar_builder_creates_expected_windows_executable():
    script = (PROJECT_ROOT / "scripts/build_desktop_backend.ps1").read_text(encoding="utf-8")

    assert "PyInstaller" in script
    assert "--onedir" in script
    assert "relationalforge-api.exe" in script
    assert "desktop/binaries/relationalforge-api" in script
    assert "--add-data', 'web;web'" in script


def test_sidecar_resource_staging_directory_matches_rust_runtime_path():
    placeholder = PROJECT_ROOT / "desktop/binaries/relationalforge-api/README_AR.md"
    rust_source = (PROJECT_ROOT / "desktop/src-tauri/src/main.rs").read_text(encoding="utf-8")

    assert placeholder.is_file()
    assert '.join("desktop")' in rust_source
    assert '.join("binaries")' in rust_source
    assert '.join("relationalforge-api")' in rust_source
    assert '.join("relationalforge-api.exe")' in rust_source


def test_windows_release_preflight_requires_msvc_linker_and_sdk():
    script = (PROJECT_ROOT / "scripts/build_desktop_release.ps1").read_text(encoding="utf-8")

    assert "link.exe" in script
    assert "rc.exe" in script
    assert "x86_64-pc-windows-msvc" in script


def test_tauri_rust_manifest_requires_current_toolchain_baseline():
    manifest = (PROJECT_ROOT / "desktop/src-tauri/Cargo.toml").read_text(encoding="utf-8")

    assert 'rust-version = "1.92"' in manifest


def test_sidecar_build_uses_metadata_collection_and_atomic_replacement():
    script = (PROJECT_ROOT / "scripts/build_desktop_backend.ps1").read_text(encoding="utf-8")

    assert "--copy-metadata" in script
    assert "relationalforge-api.staging" in script
    assert "relationalforge-api.previous" in script
    assert "PyInstaller failed" in script
