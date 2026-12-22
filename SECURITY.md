# Security policy

## Reporting a vulnerability

Use the repository's [private vulnerability report](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/security/advisories/new)
when private reporting is available. This creates a report visible to the
maintainers through GitHub Security Advisories. If GitHub does not offer that
form, open a public issue asking for a private reporting channel and omit all
vulnerability details, credentials and proof-of-concept code.

Please include the affected release or commit, the command or endpoint, the
environment, the expected and actual behavior, and a minimal sanitized
reproduction. Explain the security impact and any prerequisites. Use synthetic
data and test credentials. Coordinate disclosure with the maintainers before
posting exploit details publicly. Ordinary bugs and usage questions belong in
[Issues](https://github.com/md01322574668-collab/icerx-gold-factor-scenarios/issues).

Report issues against the latest release when possible; include the exact
affected versions. Older release artifacts remain available, but ongoing
backports and response times are not guaranteed.

## Local operation and secrets

- Keep API keys in process environment variables or an excluded local
  `.env` file. Use the variable names documented in
  [`.env.example`](.env.example); do not add real values to the example.
- Keep keys, authorization headers, signed URLs, account data and private file
  paths out of logs, research reports, snapshots, checkpoints, CI output and
  issue attachments. If a key may have been exposed, revoke or rotate it at its
  provider and review affected records.
- Treat local SQLite archives, source datasets and research checkpoints as
  potentially sensitive. Use a private directory and restrict file permissions
  and access to backups.
- The local CLI, API, web workspace and MCP process are intended for use in a
  trusted operator environment. The included Compose configuration binds the
  web entry point to loopback. Before exposing a connected deployment to others,
  add authentication and authorization, network access controls, request
  limits, TLS and protected storage. CORS alone is not authentication.
- Review dependencies and third-party actions before merging update pull
  requests. The repository's Dependabot configuration requests version
  updates; updates still require maintainer review and normal CI verification.

The offline Pages demo is illustrative. Data-source or model credentials
are only needed for explicitly configured connected operations; keep those
credentials outside public deployment artifacts.
