# SBOM schema snapshots

These offline schema files are pinned copies used for structural validation. Their SHA-256 values are enforced by `packpilot_core.services.security_policy` before validation.

- CycloneDX 1.5 JSON Schema: https://github.com/CycloneDX/specification/blob/master/schema/bom-1.5.schema.json
  - SHA-256: `2d956c1d05c092695457a91f3b5c57c749793c013ec224a0935807cfc8ae4480`
  - Published under Apache License 2.0 (schema `$comment`).
- SPDX 2.3 JSON Schema: https://github.com/spdx/spdx-spec/blob/v2.3/schemas/spdx-schema.json
  - SHA-256: `239208b7ac287b3cf5d9a9af23f9d69863971102a5e1587a27a398b43490b89b`
  - SPDX specification repository license applies.

The validator uses these local snapshots only; it does not dereference remote schema references. This checks structural conformance, not every semantic or licensing claim represented by an SBOM.
