# mCMS 0.2.0 — administration and ready-image deployment

## Changes

- User administration and responsive user directory improvements.
- Drag-and-drop ordering for catalogue, delivery, galleries and news.
- Docker deployment through Arcane or Compose using published GHCR app and web images; local source builds remain available for development.
- Stable releases publish versioned, stable and latest image tags; preview tags remain separate.
- Russian and English Arcane installation and update guides.
- Docker PHP runtime retains the PHP 8.4.27 minimum security check.

## Upgrade

Back up the site and database before upgrading. This minor release includes database migrations; use a manual Core upgrade, not the same-series automatic patch updater. For Docker use compose.deploy.yaml with existing environment and persistent volumes, and pull both app and web images before redeployment. For shared hosting use the verified release ZIP and SHA256SUMS. Keep the previous images and backup for recovery.
