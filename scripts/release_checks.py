"""Fail-closed checks for an immutable GoldMind release and its transfer artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tarfile
import tomllib
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SEMVER = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
RELEASE_TAG = re.compile(r"v" + SEMVER)
SHA = re.compile(r"[0-9a-f]{40}")
REPOSITORY = "md01322574668-collab/icerx-gold-factor-scenarios"
REPO_URL = f"https://github.com/{REPOSITORY}"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def version(tag: str) -> str:
    require(bool(RELEASE_TAG.fullmatch(tag)), "Tag must be vMAJOR.MINOR.PATCH (no leading zeros).")
    return tag[1:]


def version_notes(changelog: str, release_version: str) -> str:
    matches = list(re.finditer(r"(?m)^## ([^\n]+)[ \t]*$", changelog))
    indexes = [i for i, match in enumerate(matches) if match.group(1).strip() == release_version]
    require(len(indexes) == 1, f"Expected one exact CHANGELOG heading '## {release_version}'.")
    index = indexes[0]
    stop = matches[index + 1].start() if index + 1 < len(matches) else len(changelog)
    notes = changelog[matches[index].end() : stop].strip()
    require(bool(notes), "Changelog release notes must not be empty.")
    return notes + "\n"


def validate(tag: str, root: Path = ROOT) -> str:
    release_version = version(tag)
    project = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["project"]
    manifest = json.loads((root / "deploy/mcpb/manifest.json").read_text("utf-8"))
    descriptor = json.loads((root / "server.json").read_text("utf-8"))
    require(project["name"] == "gold-factor-scenarios", "Unexpected package name.")
    require(project["version"] == release_version, "Tag and pyproject version differ.")
    require(manifest["version"] == release_version, "Tag and MCPB manifest version differ.")
    require(descriptor["version"] == release_version, "Tag and registry descriptor version differ.")
    require(descriptor["repository"]["url"] == REPO_URL, "Unexpected registry descriptor repository.")
    return version_notes((root / "CHANGELOG.md").read_text("utf-8"), release_version)


def asset_names(tag: str) -> tuple[str, ...]:
    v = version(tag)
    return (
        f"gold_factor_scenarios-{v}-py3-none-any.whl",
        f"gold_factor_scenarios-{v}.tar.gz",
        f"goldmind-{v}.mcpb",
        "server.json",
    )


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def checksum_listing(tag: str, directory: Path) -> str:
    return "".join(f"{digest(directory / name)}  {name}\n" for name in sorted(asset_names(tag)))


def safe_names(names: list[str]) -> None:
    for name in names:
        path = PurePosixPath(name)
        require(
            bool(path.parts)
            and not path.is_absolute()
            and ".." not in path.parts
            and ":" not in path.parts[0]
            and "\\" not in name
            and "\0" not in name,
            "Unsafe archive path.",
        )
        require(
            not any(
                part == ".env"
                or part.startswith(".env.")
                and part != ".env.example"
                or part in {".git", ".aws", ".codex"}
                for part in path.parts
            )
            and path.suffix.lower() not in {".sqlite", ".sqlite3", ".db", ".pem", ".key", ".p12", ".pfx"},
            "Archive contains potential private credential or runtime-state file.",
        )


def check_metadata(raw: bytes, tag: str) -> None:
    metadata = BytesParser().parsebytes(raw)
    require(metadata["Name"] == "gold-factor-scenarios", "Artifact package name differs.")
    require(metadata["Version"] == version(tag), "Artifact package version differs.")


def check_assets(tag: str, directory: Path, *, root: Path = ROOT) -> None:
    wheel, source, mcpb, descriptor_name = asset_names(tag)
    with ZipFile(directory / wheel) as archive:
        names = archive.namelist()
        safe_names(names)
        require(
            len(names) == len(set(names)) and archive.testzip() is None, "Wheel archive integrity failed."
        )
        metadata = [name for name in names if name.endswith(".dist-info/METADATA")]
        require(len(metadata) == 1, "Wheel metadata missing or ambiguous.")
        check_metadata(archive.read(metadata[0]), tag)
    with tarfile.open(directory / source, "r:gz") as archive:
        names = archive.getnames()
        safe_names(names)
        require(
            len(names) == len(set(names))
            and all(member.isfile() or member.isdir() for member in archive.getmembers()),
            "Source archive contains a non-file entry.",
        )
        metadata = [
            name for name in names if len(PurePosixPath(name).parts) == 2 and name.endswith("/PKG-INFO")
        ]
        require(len(metadata) == 1, "Source distribution metadata missing or ambiguous.")
        handle = archive.extractfile(metadata[0])
        require(handle is not None, "Source distribution metadata unavailable.")
        assert handle is not None
        with handle:
            check_metadata(handle.read(), tag)
    with ZipFile(directory / mcpb) as archive:
        names = archive.namelist()
        safe_names(names)
        require(len(names) == len(set(names)) and archive.testzip() is None, "MCPB archive integrity failed.")
        manifest = json.loads(archive.read("manifest.json"))
        require(manifest["version"] == version(tag), "MCPB artifact version differs.")
        require(manifest["server"]["entry_point"] in names, "MCPB entrypoint missing.")
    descriptor = json.loads((directory / descriptor_name).read_text("utf-8"))
    require(descriptor["version"] == version(tag), "Generated registry descriptor version differs.")
    require(descriptor["repository"]["url"] == REPO_URL, "Generated descriptor repository differs.")
    package = descriptor["packages"][0]
    require(package["identifier"] == f"{REPO_URL}/releases/download/{tag}/{mcpb}", "MCPB URL differs.")
    require(package["fileSha256"] == digest(directory / mcpb), "MCPB descriptor digest differs.")
    require(
        (directory / descriptor_name).read_bytes() == (root / descriptor_name).read_bytes(),
        "Committed registry descriptor is stale; regenerate with scripts/build-mcpb.py and commit server.json.",
    )


def seal(tag: str, directory: Path, *, root: Path = ROOT) -> None:
    notes = validate(tag, root)
    require(
        {p.name for p in directory.iterdir()} == set(asset_names(tag)), "Unexpected release build outputs."
    )
    check_assets(tag, directory, root=root)
    (directory / "SHA256SUMS").write_text(checksum_listing(tag, directory), encoding="utf-8", newline="\n")
    (directory / "RELEASE_NOTES.md").write_text(notes, encoding="utf-8", newline="\n")


def verify(tag: str, directory: Path, *, root: Path = ROOT) -> None:
    notes = validate(tag, root)
    expected = {*asset_names(tag), "SHA256SUMS", "RELEASE_NOTES.md"}
    require(
        {p.name for p in directory.iterdir()} == expected, "Missing or unexpected transferred release files."
    )
    require(
        (directory / "SHA256SUMS").read_bytes() == checksum_listing(tag, directory).encode("utf-8"),
        "Transferred artifacts differ from checksum manifest.",
    )
    require((directory / "RELEASE_NOTES.md").read_bytes() == notes.encode("utf-8"), "Release notes differ.")
    check_assets(tag, directory, root=root)


def github_api(path: str, token: str) -> dict:
    request = Request(
        f"https://api.github.com/repos/{REPOSITORY}/{path}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urlopen(request, timeout=30) as response:
        value = json.load(response)
    require(isinstance(value, dict), "Unexpected GitHub response.")
    return value


def remote(tag: str, commit: str, *, expect_release: bool = False) -> None:
    version(tag)
    require(bool(SHA.fullmatch(commit)), "Expected full Git commit SHA.")
    require(
        os.environ.get("GITHUB_REPOSITORY") == REPOSITORY,
        "Publication is scoped to the canonical repository.",
    )
    token = os.environ.get("GH_TOKEN")
    require(bool(token), "A scoped GitHub token is required for tag validation.")
    assert token is not None
    target = github_api(f"git/ref/tags/{tag}", token)["object"]
    # Peel an annotated tag to its commit; lightweight tags already point there.
    for _ in range(5):
        if target["type"] == "commit":
            break
        require(target["type"] == "tag" and bool(SHA.fullmatch(target["sha"])), "Unexpected tag target.")
        target = github_api(f"git/tags/{target['sha']}", token)["object"]
    require(target["type"] == "commit" and target["sha"] == commit, "Tag moved or points to another commit.")
    try:
        publication = github_api(f"releases/tags/{tag}", token)
    except HTTPError as exc:
        if exc.code == 404 and not expect_release:
            return
        raise
    require(expect_release, "Release already exists; never replace an existing release or its assets.")
    require(
        publication["tag_name"] == tag and not publication["draft"] and not publication["prerelease"],
        "Expected the matching stable published GitHub Release.",
    )
    require(
        {asset["name"] for asset in publication["assets"]} == {*asset_names(tag), "SHA256SUMS"},
        "Published GitHub Release has an unexpected asset set.",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="command")
    for name in ("validate", "seal", "verify", "remote"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--tag", required=True)
        if name in ("seal", "verify"):
            cmd.add_argument("--directory", type=Path, required=True)
        if name == "remote":
            cmd.add_argument("--commit", required=True)
            cmd.add_argument("--expect-release", action="store_true")
    args = parser.parse_args()
    if args.command == "validate":
        validate(args.tag)
    elif args.command == "seal":
        seal(args.tag, args.directory)
    elif args.command == "verify":
        verify(args.tag, args.directory)
    else:
        remote(args.tag, args.commit, expect_release=args.expect_release)
    print(f"{args.command}: {args.tag} passed")


if __name__ == "__main__":
    main()
