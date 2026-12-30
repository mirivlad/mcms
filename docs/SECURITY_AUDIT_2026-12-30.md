# mCMS Docker image security audit — 2026-12-30

Scope: mCMS `app`/`web` images built from `main` (`aa0173d`, release 0.1.12
images of 2026-12-26), plus a separate review of the pinned `boky/postfix` and
MariaDB images used by the Compose deployment stacks. The fixes and release
gates described here are included in patch release 0.1.13. The audit does not
change production systems or publish a release by itself.

## Method

- Scanner: Trivy `0.77.0`, vulnerability database downloaded on 2026-12-29 UTC.
- Baseline production images:
  - `ghcr.io/mirivlad/mcms-app:latest` (sha256:6c1b911c7e29…),
  - `ghcr.io/mirivlad/mcms-web:latest` (sha256:fb383f728241…),
  - pinned `boky/postfix:5.1.0@sha256:aafc7723…`,
  - running production MariaDB `mariadb:11.4.13` (pinned digest
    `sha256:250e1609e93c…`), compared with the current `mariadb:11.4` tag
    (`11.4.14`, digest `sha256:a106fece95d9…`).
- Arcane reports vulnerabilities with a fixed version (Trivy
  `--ignore-unfixed`). The reproduced baseline for `mcms-app` was exactly
  **3 critical / 368 high** fixable findings as shown in the task.
- Final images were built from this branch with
  `docker build --pull` and rescanned with the same Trivy database, including
  `--ignore-unfixed --severity CRITICAL,HIGH --exit-code 1`.
- Counts below are vulnerability/package findings reported by Trivy (one CVE
  can appear for several installed packages, e.g. `libxml2` and
  `libxml2-dev`).

## Results before/after

| Image | All C/H/M/L | Fixable C/H/M/L | Change |
|---|---:|---:|---|
| `mcms-app` before (`php:8.4.27-fpm-bookworm` base) | 10 / 661 / 3472 / 1576 | **3 / 368** / 2330 / 459 | baseline |
| `mcms-app` after (`php:8.4.29-fpm-bookworm` base) | 7 / 293 / 1142 / 1117 | **0 / 0 / 0 / 0** | all fixable findings eliminated |
| `mcms-web` before (`nginx:stable-alpine`, Alpine 3.24.4) | 0 / 9 / 7 / 3 | **0 / 9 / 7 / 3** | baseline |
| `mcms-web` after (`apk upgrade --no-cache` in final stage) | 0 / 0 / 0 / 0 | **0 / 0 / 0 / 0** | clean |
| MariaDB `11.4.13` (production digest) | 1 / 35 / 331 / 14 | 1 / 35 / 281 / 7 | not changed |
| MariaDB `11.4.14` (current `11.4` tag) | 1 / 31 / 145 / 11 | 1 / 31 / 95 / 4 | separate DB update |
| Postfix `5.1.0` pinned | 38 / 565 / 862 / 435 | 34 / 433 / 559 / 189 | baseline |
| Postfix `5.2.1` pinned (`0632783c…`) | 8 / 303 / 491 / 300 | 4 / 155 / 170 / 44 | major reduction, upstream still stale |

The application final image contains zero fixable findings of any severity
after changing the PHP base image. The web final image has no Trivy findings
after updating its Alpine packages. Composer vendor packages (`installed.json`)
had zero vulnerabilities in both scans.

## CVE verification and reachability

### Application image — PHP and Debian bookworm

- The previous base pinned `php:8.4.27`. Official PHP security releases
  `8.4.28` and `8.4.29` (PHP changelog, 2026-12) fix 14 and 15 CVEs
  respectively, including PHP-FPM request smuggling via an unread request body
  (`CVE-2026-129289`), PHP-FPM epoll use-after-free (`CVE-2026-129291`),
  PHP-FPM status XSS (`CVE-2026-129292`), session serializer/file RCE issues
  (`CVE-2026-115560`, `CVE-2026-126714`), PHAR OpenSSL signature bypass
  (`CVE-2026-128090`), MySQL escaping SQL injection (`CVE-2026-151070`) and
  mysqlnd over-reads (`CVE-2026-151083`). PHP 8.4 is still supported (active
  support ends 2026-12-31, security support until 2028). The image now uses
  `php:8.4.29-fpm-bookworm` and rejects runtimes older than 8.4.29 at build
  time.
- Baseline `mcms-app` fixable criticals were `linux-libc-dev` kernel CVEs
  `CVE-2026-139281` (netfilter IPv6 conntrack header truncation),
  `CVE-2026-99083` (ksmbd heap out-of-bounds write) and `CVE-2026-99362`
  (nfsd reply buffer preflight); 349 of 368 fixable high findings were also
  `linux-libc-dev`. These packages contain kernel UAPI headers only (the host
  kernel is not in the container and is not changed by rebuilding the image),
  but the rebuilt base updates `linux-libc-dev` from `6.1.190-1` to
  `6.1.195-1`, and Debian packages in the final image have no fixable findings.
- Other baseline fixable high findings verified against Debian security
  tracker advisories and resolved by the rebuilt base:
  `CVE-2026-53613` (`util-linux`, `2.38.1-5+deb12u3` → `…deb12u4`),
  `CVE-2026-136270` (`glibc`, `2.36-9+deb12u14` → `…deb12u15`),
  `CVE-2025-6020` (`libpam`, `1.5.2-6+deb12u2` → `…deb12u3`),
  `CVE-2026-124851` (`libzstd`, `1.5.4+dfsg2-5` → `…+deb12u1`),
  `CVE-2026-150246` (`shadow`, `4.13+dfsg1-1+deb12u2` →
  `4.13.1+dfsg1-0+deb12u1`).
- Remaining **unfixed** findings in `mcms-app` (7 critical package findings /
  5 unique CVEs and 293 high package findings) have no fixed Debian bookworm
  package version in the Trivy DB:
  - `CVE-2025-7458` (`libsqlite3-0`, integer overflow with crafted SQL).
    mCMS production uses MariaDB (`pdo_mysql`/`mysqli`); SQLite is used only by
    the test environment/default test config, and the app does not accept
    arbitrary SQL.
  - `CVE-2026-6653` (`libxml2`/`libxml2-dev`, use-after-free in
    `xmlParseInternalSubset`). The application calls `DOMDocument::loadHTML()`
    for HTML sanitisation/shortcodes/media references without DTD/internal
    subset parsing; `XMLWriter` is only used to generate the sitemap.
  - `CVE-2026-143060`, `CVE-2026-157469` (`linux-libc-dev`, kernel UAPI headers,
    not executable userspace code; host kernel patching is separate).
  - `CVE-2023-45853` (`zlib1g`/`zlib1g-dev`, MiniZip overflow; MiniZip is not
    part of the supported zlib API and PHP `ZipArchive` uses `libzip`).
  - The 293 unfixed high findings are dominated by `linux-libc-dev` (159),
    Kerberos libraries pulled in by curl/GSSAPI (68 across `krb5` packages),
    SQLite (7), libxml2 (6/6) and curl (5×3 package instances). They remain in
    full Trivy reports, and will become blocking automatically once Debian
    publishes a fixed package version (CI uses `--ignore-unfixed`).

### Web image — Alpine

- Baseline `mcms-web` had 9 fixable high findings from BusyBox
  `1.37.0-r31` (`busybox`, `busybox-binsh`, `ssl_client` each for
  `CVE-2026-124747` — wget FTP resume heap overflow,
  `CVE-2026-140044` — busybox-extras httpd/OpenRC default, and
  `CVE-2026-38754` — ash `ifsbreakup()` heap overflow), plus medium/low
  BusyBox/zlib findings (`CVE-2026-38753`, `CVE-2026-38755`,
  `CVE-2026-4738`, `CVE-2025-60876`). The runtime does not expose BusyBox
  network daemons and uses nginx as the web server, but the fixed package
  versions were already in the Alpine 3.24 repository.
- `apk upgrade --no-cache` in the final `nginx:stable-alpine` stage updates
  BusyBox to `1.37.0-r35`, `zlib` to `1.4-r0` and related packages; the
  rebuilt image scans clean (0 findings of any severity).

### Pinned Postfix and MariaDB (checked separately)

- `boky/postfix:5.1.0` pinned digest (Postfix `3.10.5-1~deb13u1`, Debian 13.2)
  had 34 fixable critical / 433 fixable high findings, including Postfix
  `CVE-2026-43964` (buffer over-read/crash via malformed enhanced status
  code, fixed in Postfix 3.10.9+) and stale base OS packages. The pin was
  updated to `boky/postfix:5.2.1@sha256:0632783c64183446c4edeae9092a2e015fdc0c4e8a3976bdf8878a7fc2146361`
  (Postfix `3.10.13-0+deb13u1`, Debian 13.7): 4 fixable critical / 155
  fixable high remain in the upstream image (mainly `libmariadb3`/
  `mariadb-common` `CVE-2026-44172` big5 escaping SQL injection and
  `CVE-2026-49261` wsrep command injection, plus Debian 13 security updates
  published after the upstream image build on 2026-11-01). Those libraries are
  not used by the default mCMS Postfix configuration (no SQL maps/wsrep), but
  the image needs an upstream rebuild or a derived image to eliminate them.
- Postfix 5.2 defaults its DKIM backend to rspamd and stores auto-generated
  keys in `/var/lib/rspamd/dkim`, while the existing deployment persists
  `/etc/opendkim/keys` (`dkim_data` volume). To avoid regenerating DKIM keys
  on every container recreation, all Compose files now set
  `DKIM_BACKEND: opendkim` for the mail service; this keeps the existing key
  volume and behavior. A disposable 5.2.1 container test confirmed healthy
  startup and DKIM key generation in `/etc/opendkim/keys` with this setting.
  Migrating to rspamd (with a persisted `/var/lib/rspamd/dkim` volume) and
  rebuilding/pinning a patched Postfix base remain follow-up work; OpenDKIM is
  deprecated upstream.
- Production MariaDB is `11.4.13` (digest `sha256:250e1609e93c…`), while the
  current `mariadb:11.4` tag is `11.4.14` (digest `sha256:a106fece95d9…`).
  Both have one fixable critical finding: `CVE-2025-68121` in Go
  `stdlib`/`gosu` (`v1.24.6`; TLS session resumption may accept a session
  after CA config mutation). `gosu` only drops container privileges at
  startup and does not open network TLS connections, and the fix requires an
  upstream MariaDB image rebuild (fixed Go 1.24.13+). The current tag also
  reduces fixable high findings from 35 to 31. The repository keeps the
  documented floating `mariadb:11.4` default; changing a production digest is
  a separate controlled database update (production was not touched).

## Changes in this audit

- `docker/app/Dockerfile`: base `php:8.4.27-fpm-bookworm` →
  `php:8.4.29-fpm-bookworm`; minimum runtime check raised to `8.4.29`.
- `docker/nginx/Dockerfile`: `apk upgrade --no-cache` in the final nginx stage.
- `compose.yaml`, `compose.deploy.yaml`, `portainer-stack.yml`,
  `portainer-release-stack.yml`: Postfix pinned to `5.2.1@sha256:0632783c…`;
  `DKIM_BACKEND: opendkim` preserves the existing `dkim_data` volume contract.
- `.github/scripts/deployment-compose-check.py`: asserts the new Postfix pin
  and the compatible DKIM backend.
- `.github/workflows/ci.yml`: image builds use `--pull`, load final images and
  scan them with Trivy `v0.77.0` (`scanners: vuln`, `severity: CRITICAL,HIGH`,
  `ignore-unfixed: true`, `exit-code: 1`). Fixable critical/high findings fail
  CI; unfixed findings are the documented exceptions above and remain visible
  in full reports. CI also runs `release-workflow-check.py` as a regression
  guard for the release workflow contract.
- `.github/workflows/publish-release.yml` and
  `.github/workflows/release-images.yml`: both release paths build app/web
  candidate images once with `push: false` and `load: true`, run the shared
  `.github/scripts/release-images.py gate` helper, and only then publish the
  exact scanned image IDs with `release-images.py publish`. Full Trivy JSON
  reports for both images (without `--ignore-unfixed`, all severities) are
  uploaded with `actions/upload-artifact@v4` (`trivy-full-reports`,
  `if: always()`) even when the gate fails.
- `.github/scripts/release-workflow-check.py`: static contract check that both
  release workflows keep build-before-scan-before-publish order, no
  `push: true` build steps, `if: always()` report uploads and the checked
  publish helper.
- `docs/guide/en/arcane.md`, `docs/guide/ru/arcane.md`: pinned Postfix version
  updated; `docs/STATUS.md` reflects the new CI and release workflow scans.

### Release publication gates

Both release workflows use the same fail-closed sequence:

1. Build `mcms-release-app:candidate` and `mcms-release-web:candidate` locally
   (`push: false`, `load: true`); the images are not published yet.
2. `release-images.py gate` records both exact image IDs, scans those IDs with
   Trivy `v0.77.0` and writes complete JSON reports
   (`trivy-reports/mcms-app-full.json`, `trivy-reports/mcms-web-full.json`)
   without `--ignore-unfixed`. It then checks fixable `CRITICAL`/`HIGH`
   findings (`FixedVersion` present) for both images. A finding, missing/malformed
   report, or Trivy invocation error returns non-zero.
3. `Upload full Trivy reports` runs with `if: always()` so the full reports and
   `release-images.json` metadata are retained as CI artifacts even when the
   gate fails.
4. Only after the gate succeeds does `release-images.py publish` run. It
   refuses to publish unless metadata says both images passed cleanly and the
   current candidate image IDs still equal the recorded scanned IDs (preflight
   for both images before the first push). It tags the exact image ID for
   `vX.Y.Z`, `stable`, and `latest`, verifies each tag resolves to that ID,
   pushes, and requires the same registry manifest digest for every tag of
   each image. Version tags for both images are pushed first, then `stable`
   and `latest`.
5. The `mcms-images-ready.json` release asset is uploaded only after publish
   succeeds. No `docker/build-push-action` step uses `push: true` in either
   release workflow, so no image is rebuilt after scanning.

In `publish-release.yml` the existing `release` job (GitHub release notes/assets)
remains before the `images` job per the repository workflow structure; all
Docker release tags (`:vX.Y.Z`, `:stable`, `:latest`) are published only by the
gated images job. In `release-images.yml` (triggered by a published release)
the single images job applies the same gate before pushing any tag. A scanner
or gate failure blocks both images' release tags in both paths.

## Compatibility and verification performed

- Local final images built with `--pull`:
  `docker build --pull -f docker/app/Dockerfile -t mcms-audit-app:test .`,
  `docker build --pull -f docker/nginx/Dockerfile -t mcms-audit-web:test .`.
- Trivy `0.77.0` before/after scans and CI-equivalent gate
  (`--ignore-unfixed --severity CRITICAL,HIGH --exit-code 1`): both final
  images exit 0; results in the table above.
- Disposable isolated stack (`mcms-audit-373-*` container/network/volume,
  random MariaDB passwords, loopback port `18188`): app ran
  `php spark mcms:update` migrations against MariaDB 11.4.14, PHP-FPM started,
  `GET /install` returned HTTP 200 with title `Install mCMS`, and
  `nginx -t` passed. Postfix 5.2.1 with `DKIM_BACKEND=opendkim` started
  healthy and wrote keys to the mounted `/etc/opendkim/keys`.
- `composer validate --no-check-lock` passed (only the existing
  exact-version warning for `codeigniter4/framework`).
- PHPUnit on the shipped PHP 8.4.29 image: 372 tests, 2868 assertions, OK.
  (Host PHP 8.3 lacks the `sqlite3` extension; tests were run inside the
  built app image with the repository mounted.)
- `php -l` across `app`, `src`, `modules`, `themes`: no syntax errors.
- Compose validation for all four stack files, storage-contract checks and
  deployment-compose check passed; Portainer forced-pull dry-run skipped the
  build-only services as expected.
- Release workflow verification (local, no GHCR push and no release):
  - `release-workflow-check.py` passed for both release workflows;
    `actionlint` v1.7.12 passed on `ci.yml`, `publish-release.yml` and
    `release-images.yml`.
  - Positive gate on locally built app/web candidates: both images passed with
    0 fixable CRITICAL/HIGH and full JSON reports were written (app full report
    includes 7 critical / 293 high unfixed findings, confirming reports are not
    truncated by `--ignore-unfixed`).
  - Negative gate: substituting the pre-patch production web image produced 9
    fixable HIGH findings, exit code 1, full reports for both images, and
    metadata `gate_passed: false`; the publish helper refused to push and the
    local registry catalog remained empty.
  - Scanner error: forcing Trivy failure or a malformed/empty JSON report
    returned exit code 1, `gate_passed: false`, and blocked publication.
  - Identity negative test: repointing the web candidate tag after the scan
    made `publish` fail before any push (candidate ID mismatch).
  - Positive publish to a disposable loopback registry (`registry:2` on
    `127.0.0.1:15123`): both images published to version, `stable`, and
    `latest` from the recorded scanned IDs; all three tags per image had
    identical manifest digests, and the registry manifest `config.digest`
    for every tag matched the scanned local image ID. Both workflow tag
    expressions (`github.ref_name` and `github.event.release.tag_name`) are
    wired to the same tested helper.

## Remaining limitations

- Host kernel CVEs and Debian bookworm findings without a fixed package are
  not fixed by image updates; they are documented/tracked above.
- Upstream Postfix 5.2.1 and MariaDB 11.4.14 still carry fixable upstream OS
  findings; eliminating them requires a newer upstream build (or a separately
  reviewed derived-image pipeline).
- No release, tag, image push to GHCR or production deployment was performed.
