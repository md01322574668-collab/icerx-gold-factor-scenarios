"""Release guards: tag/notes agreement, exact assets and fail-closed publication."""

import importlib.util
import io
import json
import re
import tarfile
from pathlib import Path
from urllib.error import HTTPError
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("release_checks", ROOT / "scripts/release_checks.py")
assert SPEC is not None and SPEC.loader is not None
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)

TAG = "v3.1.0"
COMMIT = "a" * 40


@pytest.mark.parametrize("tag", ["3.1.0", "v03.1.0", "v3.1.00", "v3.1.0-rc1", "v3.1.0+build", "v3.1.0\n"])
def test_nonstable_tag_rejected(tag):
    with pytest.raises(ValueError, match="Tag must be"):
        release.version(tag)


def test_version_notes_exactly_one_section():
    text = "# Changelog\n\n## 3.1.0\n\n- First\n\n## 3.0.0\n\n- Older\n"
    assert release.version_notes(text, "3.1.0") == "- First\n"
    for invalid in (text + "\n## 3.1.0\n- Duplicate", "## 3.1.0\n\n## 3.0.0", "# Absent"):
        with pytest.raises(ValueError):
            release.version_notes(invalid, "3.1.0")


@pytest.fixture
def built(tmp_path):
    root = tmp_path / "repo"
    out = tmp_path / "dist"
    root.mkdir()
    out.mkdir()
    (root / "deploy/mcpb").mkdir(parents=True)
    (root / "pyproject.toml").write_text('[project]\nname="gold-factor-scenarios"\nversion="3.1.0"\n')
    (root / "CHANGELOG.md").write_text("## 3.1.0\n\n- Exact release notes\n\n## 3.0.0\n- Prior\n")
    manifest = {"version": "3.1.0", "server": {"entry_point": "src/icerx_gold/mcp/server.py"}}
    (root / "deploy/mcpb/manifest.json").write_text(json.dumps(manifest))
    wheel, source, mcpb, descriptor_name = release.asset_names(TAG)
    raw = b"Metadata-Version: 2.4\nName: gold-factor-scenarios\nVersion: 3.1.0\n"
    with ZipFile(out / wheel, "w") as archive:
        archive.writestr("gold_factor_scenarios-3.1.0.dist-info/METADATA", raw)
    with tarfile.open(out / source, "w:gz") as archive:
        info = tarfile.TarInfo("gold_factor_scenarios-3.1.0/PKG-INFO")
        info.size = len(raw)
        archive.addfile(info, io.BytesIO(raw))
    with ZipFile(out / mcpb, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr(manifest["server"]["entry_point"], "print('local fixture')")
    descriptor = {
        "version": "3.1.0",
        "repository": {"url": release.REPO_URL},
        "packages": [
            {
                "identifier": f"{release.REPO_URL}/releases/download/{TAG}/{mcpb}",
                "fileSha256": release.digest(out / mcpb),
            }
        ],
    }
    for file in (root / descriptor_name, out / descriptor_name):
        file.write_text(json.dumps(descriptor))
    return root, out


def test_assets_seal_and_verify_then_detect_tampering(built):
    root, out = built
    release.seal(TAG, out, root=root)
    release.verify(TAG, out, root=root)
    assert (out / "RELEASE_NOTES.md").read_text() == "- Exact release notes\n"
    assert len((out / "SHA256SUMS").read_text().splitlines()) == 4
    (out / "server.json").write_text("{}")
    with pytest.raises(ValueError, match="checksum"):
        release.verify(TAG, out, root=root)


def test_refuse_extra_output_or_mismatched_package_version(built):
    root, out = built
    extra = out / "unrelated.txt"
    extra.write_text("extra")
    with pytest.raises(ValueError, match="Unexpected release build outputs"):
        release.seal(TAG, out, root=root)
    extra.unlink()
    wheel = release.asset_names(TAG)[0]
    with ZipFile(out / wheel, "w") as archive:
        archive.writestr(
            "gold_factor_scenarios-3.1.0.dist-info/METADATA",
            "Name: gold-factor-scenarios\nVersion: 3.0.0\n",
        )
    with pytest.raises(ValueError, match="version differs"):
        release.seal(TAG, out, root=root)


def test_stale_descriptor_or_manifest_rejected(built):
    root, out = built
    root_descriptor = root / "server.json"
    original = root_descriptor.read_text()
    root_descriptor.write_text(original + "\n")
    with pytest.raises(ValueError, match="descriptor is stale"):
        release.seal(TAG, out, root=root)
    root_descriptor.write_text(original)
    (root / "deploy/mcpb/manifest.json").write_text('{"version":"3.0.0"}')
    with pytest.raises(ValueError, match="manifest version differ"):
        release.seal(TAG, out, root=root)


@pytest.mark.parametrize(
    "name", ["../secret", "/abs", "C:/secret", "src/../../evil", "src/.env", "src/a.pem", "state.sqlite3"]
)
def test_archive_paths_and_runtime_secrets(name):
    with pytest.raises(ValueError):
        release.safe_names([name])


def mock_http_error(status):
    return HTTPError("https://api.github.com/", status, "fixture", None, None)


def test_remote_annotation_and_absent_release(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "fixture-not-real")
    monkeypatch.setenv("GITHUB_REPOSITORY", release.REPOSITORY)
    annotated = "1" * 40

    def api(path, token):
        assert token == "fixture-not-real"
        if path == f"git/ref/tags/{TAG}":
            return {"object": {"type": "tag", "sha": annotated}}
        if path == f"git/tags/{annotated}":
            return {"object": {"type": "commit", "sha": COMMIT}}
        assert path == f"releases/tags/{TAG}"
        raise mock_http_error(404)

    monkeypatch.setattr(release, "github_api", api)
    release.remote(TAG, COMMIT)


def test_remote_moved_tag_and_existing_release_rejected(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "fixture-not-real")
    monkeypatch.setenv("GITHUB_REPOSITORY", release.REPOSITORY)
    monkeypatch.setattr(release, "github_api", lambda *args: {"object": {"type": "commit", "sha": "b" * 40}})
    with pytest.raises(ValueError, match="Tag moved"):
        release.remote(TAG, COMMIT)
    monkeypatch.setattr(release, "github_api", lambda *args: {"object": {"type": "commit", "sha": COMMIT}})
    with pytest.raises(ValueError, match="Release already exists"):
        release.remote(TAG, COMMIT)


def test_remote_denial_is_not_mistaken_for_absence(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "fixture-not-real")
    monkeypatch.setenv("GITHUB_REPOSITORY", release.REPOSITORY)

    def api(path, token):
        if path.startswith("git/ref/"):
            return {"object": {"type": "commit", "sha": COMMIT}}
        raise mock_http_error(403)

    monkeypatch.setattr(release, "github_api", api)
    with pytest.raises(HTTPError):
        release.remote(TAG, COMMIT)


def test_published_release_and_asset_set_still_match_the_tag(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "fixture-not-real")
    monkeypatch.setenv("GITHUB_REPOSITORY", release.REPOSITORY)
    publication = {
        "tag_name": TAG,
        "draft": False,
        "prerelease": False,
        "assets": [{"name": name} for name in (*release.asset_names(TAG), "SHA256SUMS")],
    }

    def api(path, token):
        if path.startswith("git/ref/"):
            return {"object": {"type": "commit", "sha": COMMIT}}
        return publication

    monkeypatch.setattr(release, "github_api", api)
    release.remote(TAG, COMMIT, expect_release=True)
    publication["assets"].pop()
    with pytest.raises(ValueError, match="unexpected asset set"):
        release.remote(TAG, COMMIT, expect_release=True)


def test_workflow_writes_only_after_verified_tag_push():
    workflow = (ROOT / ".github/workflows/release.yml").read_text()
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "workflow_call:" in ci and "branches: ['**']" in ci
    assert "uses: ./.github/workflows/ci.yml" in workflow
    for line in re.findall(r"(?m)^\s*(?:- )?uses:\s*(.+)$", workflow):
        if not line.startswith("./"):
            assert re.search(r"@[0-9a-f]{40}(?:\s|$)", line), line
    for job, write_scope in (
        ("publish-ghcr", "packages: write"),
        ("github-release", "contents: write"),
        ("publish-pypi", "id-token: write"),
    ):
        start = workflow.index(f"\n  {job}:")
        next_job = re.search(r"\n  [a-z-]+:", workflow[start + 1 :])
        end = start + 1 + next_job.start() if next_job else len(workflow)
        section = workflow[start:end]
        assert "github.event_name == 'push' && github.ref_type == 'tag'" in section
        assert write_scope in section
    assert "vars.PUBLISH_PYPI == 'true'" in workflow
    assert "--verify-tag" in workflow and "--clobber" not in workflow
    assert "linux/amd64,linux/arm64" in workflow and "push: false" in workflow
