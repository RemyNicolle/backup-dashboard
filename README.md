# backup-dashboard

Read-only LTO drive status dashboard served at `https://backup.genehetx.fr`
(WP2 application-onboarding pilot, WP-13 LTO first release).

This application **never issues tape-control commands**. It displays the latest
observation produced on tod1 by the restricted read-only collector
(`lto_status_collector` IAC role): drive connectivity and identity, cartridge
presence and readiness, current operation **only when the drive reports it**,
and observation freshness with elapsed time. The single button, "Prepare new
tape", only opens a guided view and monitors real drive state (IBM automatic
first-load LTO-9 optimization, 20–120 min); it sends no command.

## What a developer provides for a new dashboard

1. A private repo under the owner's GitHub account (this repo is the template).
2. `server.py` (stdlib only) serving `public/` plus `/api/status` and
   `/health/ready`; no credentials in the repo — configuration is env-only.
3. Tests in `tests/` (`python3 -m pytest tests/`).
4. Push to `main`. The administrator pins the reviewed commit SHA in
   `applications.<name>.source_revision` in IAC `infra/config/site/backend.yml`.

## What the administrator changes to deploy another dashboard

- One entry in `applications:` (repo, pinned revision, placement, target hosts,
  exposure hostname/auth, stage dir) — schema-validated.
- One DNS name in `site.dns.names` (+ `active_follow` for active-controller A
  records) and one `ingress.services.<name>` entry.
- The `pr-106_deploy_backup_app` operation generalizes to any declared app via
  `app-deploy`; a second release = edit only `source_revision` + run the standard
  operation. Rollback = pin the previous SHA + re-run.

## Runtime contract

- Listens on `127.0.0.1:8097` only; nginx terminates TLS and forward-auth.
- Fetches `LTO_STATUS_URL` (default `http://10.93.244.92:8096/status`) with a
  3 s timeout; on failure it serves the last good observation marked stale,
  or an explicit "unavailable" document. It never fabricates drive state.
- `POST` is refused with 405.
