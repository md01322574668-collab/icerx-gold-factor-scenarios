# Release automation

The `Release GoldMind` workflow uses the same four Python/platform tests,
product gate, two installation tests and Docker smoke test as `Verify`, then
builds a single set of distribution artifacts from the event commit.

## Validation before a tag

1. Update the version and exact version heading in `pyproject.toml` and
   `CHANGELOG.md`, the package lockfiles, MCPB manifest and client distribution
   metadata. Regenerate the committed registry descriptor from the final
   source tree:

   ```sh
   uv lock
   python scripts/build-mcpb.py /tmp/goldmind-mcpb
   cp /tmp/goldmind-mcpb/server.json server.json
   ```

2. Run the local tests, commit the reviewed files, and wait for the main
   branch's **Verify** and **Static research demo** workflows to pass.
3. In Actions, select **Release GoldMind → Run workflow → main**. This path
   reuses Verify, exercises the exact built wheel, checks release artifacts
   and compiles AMD64/ARM64 images without registry login or publication.
   Download its seven-day artifact `goldmind-release` to inspect the wheel,
   sdist, MCPB, registry descriptor, checksum manifest and release notes.

   A manual dispatch is validation-only even if an existing tag is selected.

## Publish

Once main has passed validation, create a new stable version tag matching
project metadata and the changelog. For example, an authorized maintainer
releasing `3.1.0`:

```sh
git checkout main
git pull --ff-only
python scripts/release_checks.py validate --tag v3.1.0
git tag v3.1.0
git push origin refs/tags/v3.1.0
```

Only a tag **push** triggers public distribution. Non-stable or mismatched
tags, commits not reachable from main, moved tags, stale MCPB registry
descriptors and existing GitHub Releases fail the preflight. The exact
commit is re-verified through CI; a previous green run for another commit
is not sufficient.

The tag job publishes versioned multi-architecture OCI images to
`ghcr.io/md01322574668-collab/icerx-gold-backend:v3.1.0` and
`ghcr.io/md01322574668-collab/icerx-gold-web:v3.1.0`, then confirms both
platforms appear in the remote manifest. It does not push a mutable
`latest` image tag. GitHub may create a package with private visibility;
an authorized repository/package owner must verify storage and billing
terms and set public package visibility as appropriate. Only claim
anonymous access after an actual anonymous pull.

The GitHub release is created on the already existing verified version
tag, with the changelog section and five attachments: the wheel, sdist,
MCPB, `server.json` and `SHA256SUMS`. The four SHA-256 payload checks,
package/manifest versions, archive entry safety and release notes are
verified after transfer. An existing release is not edited and image
tags that already resolve are not overwritten.

### Optional PyPI distribution

PyPI distribution is disabled unless repository variable `PUBLISH_PYPI`
equals `true`. Before enabling it, an authorized package owner must confirm
ownership or availability of `gold-factor-scenarios`, configure a GitHub
environment named `pypi` with the desired deployment protections, and register
a PyPI Trusted Publisher for precisely:

| Setting | Value |
| --- | --- |
| Repository owner | `md01322574668-collab` |
| Repository | `icerx-gold-factor-scenarios` |
| Workflow | `release.yml` |
| Environment | `pypi` |

The PyPI job runs after GitHub Release, uses OIDC rather than a stored
API token, and uploads only the already checked wheel and sdist.
Repository opt-in alone does not establish a Trusted Publisher or
package ownership. If either is absent, leave the variable unset;
GitHub Release and version-pinned installation remain available.

Official references: [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/),
[creating a pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/),
[GitHub Container registry](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)
and [publishing Docker images](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images).

## Failures and permissions

- The workflow's default token has no grant. Read-only build jobs hold
  only `contents: read`; the GHCR job holds `packages: write`, the GitHub
  release job `contents: write`, and the optional PyPI job `id-token: write`.
  No GitHub App expansion or long-lived publishing secret is required.
- Tags should be protected against unauthorized creation and movement.
  Manual dispatch is intended for a dry run, not a way to bypass the tag
  gate. Validation checks the tag target again before publication.
- A partial registry publication may leave one immutable version tag or a
  release published while another channel fails. Inspect the actual remote
  artifacts before deciding how to recover. Do not delete, overwrite,
  silently replace or force-move released artifacts; rerun only a failed
  step where the output is demonstrably absent, or use a fresh reviewed
  version. A PyPI package version is immutable and cannot be re-uploaded.
- The registry descriptor accompanies the GitHub release. It does not
  submit to or claim listing in an MCP directory, and the workflow does
  not publish posts to external communities.

The existing tagged v3.1.0 MCPB, container images and registry descriptor
refer to earlier MIT-licensed release artifacts. Do not regenerate or
overwrite that version; generate the new descriptor from a new, reviewed
release version with the current MITNC-1.0 license.
