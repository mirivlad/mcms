# mCMS 0.1.13 — Docker image security release

## Changes

- Docker application and updater images use PHP **8.4.29** with a build-time minimum-version check.
- Docker web image upgrades Alpine packages (BusyBox and zlib security fixes) in the final nginx stage.
- Pinned Postfix image updated to **5.2.1** with `DKIM_BACKEND=opendkim`, preserving the existing `/etc/opendkim/keys` volume and DKIM behavior.
- CI and both release workflows scan the final app/web images with Trivy 0.77.0 and block fixable CRITICAL/HIGH findings before publishing any `vX.Y.Z`, `stable` or `latest` image tag. Release workflows publish only the scanned image IDs and retain full Trivy JSON reports as CI artifacts even when the gate fails.
- Audit results, CVE verification, reachability notes and remaining upstream findings are documented in `docs/SECURITY_AUDIT_2026-12-30.md`.

## Compatibility and upgrade

This patch release has no database migrations, new required settings or extension API changes compared with 0.1.12.

- Back up the site and database before upgrading and verify the site after updating.
- Docker/Portainer: deploy `ghcr.io/mirivlad/mcms-app:v0.1.13` and `ghcr.io/mirivlad/mcms-web:v0.1.13`, or re-pull `:stable` after the `mcms-images-ready.json` release asset is available. Preserve all existing volumes (including `dkim_data` and `mail_queue`) and keep the previous images for recovery.
- Shared hosting: use the verified `mcms-0.1.13-shared-hosting.zip` and `SHA256SUMS`. The ZIP updates mCMS code only; keep the host PHP runtime patched separately.
- Existing Postfix DKIM keys in `/etc/opendkim/keys` remain valid with the OpenDKIM compatibility backend; no key regeneration is required.
