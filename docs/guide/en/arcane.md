# Arcane and ready-image Docker Compose deployment

[Contents](README.md) · [Русский](../ru/arcane.md)

`compose.deploy.yaml` is the standard deployment stack for **published GHCR
images**. It is separate from `compose.yaml`, which builds the application and
web images locally for development. Use this guide for Arcane or plain Docker
Compose deployments that should not build source code on every server.

## Images and channels

| Service | Image |
|---|---|
| `app` | `ghcr.io/mirivlad/mcms-app:<tag>` |
| `updater` | `ghcr.io/mirivlad/mcms-app:<tag>` (same image as `app`) |
| `web` | `ghcr.io/mirivlad/mcms-web:<tag>` |
| `db` | `${MCMS_DB_IMAGE:-mariadb:11.4}` |
| `mail` | pinned `boky/postfix:5.2.1` digest |

Stable releases publish the immutable version tag `vX.Y.Z` plus the moving tags
`stable` and `latest`. `latest` and `stable` are published **only for stable
releases**, never for preview tags. Set `MCMS_IMAGE_TAG` explicitly: use an exact
`vX.Y.Z` tag for controlled upgrades, or `stable`/`latest` to follow stable
releases. The default is `stable`.

The Compose project name is `mcms`, so the named volumes keep the same project
prefix when you deploy this file directly. Never delete volumes or run
`docker compose down -v` during an upgrade.

## Environment variables and persistent data

Set at least two different strong values in the Arcane project environment or
your private `.env` file:

```dotenv
MCMS_DB_PASSWORD=<strong random password>
MCMS_DB_ROOT_PASSWORD=<different strong random password>
```

Useful optional values:

```dotenv
MCMS_IMAGE_TAG=stable
MCMS_DB_IMAGE=mariadb:11.4
MCMS_BIND_ADDRESS=127.0.0.1
MCMS_HTTP_PORT=8188
MCMS_BASE_URL=
MCMS_TRUSTED_PROXIES=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
```

Database and SMTP credentials are read from the environment; no secrets are
stored in the Compose file. Keep the same project name and preserve all six
volumes: `db_data`, `modules_data`, `themes_data`, `backup_data`, `mail_queue` and
`dkim_data`. Database and mail ports are not published; only the web service
binds to `127.0.0.1:8188` by default.

## Clean installation in Arcane

1. In Arcane create a new **Project** from the mCMS Git repository (branch
   `main`) and set the Compose file path to `compose.deploy.yaml`. If you use a
   local checkout, point the project at that directory and the same Compose
   file.
2. Add the environment variables from the previous section. Generate unique
   passwords; do not copy example values. If you need reproducible database
   upgrades, pin `MCMS_DB_IMAGE` to a SHA-256 manifest digest.
3. Deploy the project. `app` waits for MariaDB health, then runs
   `php spark mcms:update` and starts PHP-FPM. Only Core, Settings, Shield and
   enabled-module migrations run; the command never runs `migrate --all`.
4. Forward HTTPS traffic from your reverse proxy to `http://127.0.0.1:8188`,
   preserving `Host`, `X-Forwarded-For` and `X-Forwarded-Proto`. Open the site,
   complete `/install`, sign in to `/admin`, and download a full backup.
5. Confirm `app`, `updater`, `web`, `db` and `mail` are running and the database
   is healthy.

## Update with Arcane Pull

1. Create and **download** a full site backup from **Administration → Backups**
   before changing images. Keep a copy off-server.
2. Set `MCMS_IMAGE_TAG` to the desired version tag (for example `v0.1.10`), or
   keep `stable`/`latest` to follow stable releases. Save the environment.
3. Use **Project Pull** in Arcane to pull the `app`, `updater` and `web` images.
4. Use **Project Redeploy** to recreate the containers with the same named
   volumes and project. Do not remove volumes.
5. Check the startup logs, the running Core version, admin login, pages, media,
   orders and backup access. The `app` entrypoint applies applicable Core and
   enabled-module migrations automatically.

Arcane's **Project Pull** downloads images; **Project Redeploy** recreates the
containers. For a source-only change with the same image tag, update the project
from Git and redeploy. If a deployment uses an immutable `vX.Y.Z` tag, changing
`MCMS_IMAGE_TAG` is the manual step that selects the new release.

## Manual update without Arcane

From the deployment directory with the same Compose file and private `.env`:

```bash
# Set MCMS_IMAGE_TAG to the target vX.Y.Z in .env first, or use stable/latest.
docker compose -f compose.deploy.yaml pull app updater web
docker compose -f compose.deploy.yaml up -d
docker compose -f compose.deploy.yaml ps
docker compose -f compose.deploy.yaml logs --tail=100 app web updater
```

`docker compose up -d` recreates changed containers without removing named
volumes. The application startup command runs the same namespaced migration
step. Keep the previous image tag and a matching full backup for rollback; do
not use `docker compose down -v`.

## Backups, rollback and limits

Automatic Core updates through the Portainer API are documented separately in
the [Portainer guide](portainer-auto-updates.md) and require
`portainer-release-stack.yml`, `MCMS_IMAGE_TAG=stable`, digest-pinned MariaDB and
Portainer credentials. The Arcane workflow above is a **manual image update**
and does not configure or guarantee automatic rollback.

If an update fails, redeploy the previous compatible `vX.Y.Z` app/web images
without deleting volumes. If database migrations already ran, restore the
matching full-site archive while running the exact Core version of that archive
(see [recovery](recovery.md)). A site backup is not a server backup: preserve
the image tags, configuration and off-host backups separately.
