# Bazarr 4K

Second Bazarr instance, for the 4K libraries: it follows Sonarr 4K and Radarr 4K. Everything else (profile, providers, login, Plex refresh, runbook, gotchas) is the same as the standard instance and is documented once, in [bazarr.md](bazarr.md).

## Quick Facts

| | |
|---|---|
| **Image** | `lscr.io/linuxserver/bazarr:latest` |
| **Container name** | `bazarr-4k` |
| **Compose file** | `bazarr-4k/compose.yml` |
| **Host** | Mac Mini (`192.168.178.69`) |
| **Port(s)** | `30048:6767` |
| **Local URL** | `http://192.168.178.69:30048` |
| **Public URL** | none (LAN only, by IP; see `bazarr.md`) |
| **PUID/PGID** | `1000/1000` |
| **Timezone** | `Europe/Amsterdam` |
| **Restart policy** | `unless-stopped` |
| **Network** | `network_mode: bridge` |

## Volumes / Mounts

| Host path | Container path | Purpose | Notes |
|---|---|---|---|
| `bazarr-4k/config` | `/config` | settings, database, logs, backups | gitignored |
| `nas_movies_4k` (CIFS) | `/mnt/movies-4k` | Radarr 4K's library, read-write | same path as Radarr 4K |
| `nas_tv_4k` (CIFS) | `/mnt/tv-4k` | Sonarr 4K's library, read-write | same path as Sonarr 4K |

## Dependencies

- **Depends on:** Sonarr 4K (`:30030`), Radarr 4K (`:30031`), the UNAS Pro, subtitle providers, Plex (libraries **Movies-4K** and **TV Shows-4K**).
- **Depended on by:** Plex, Homepage (Bazarr 4K card).

## Credentials & Secrets

Reads `SONARR_4K_API_KEY`, `RADARR_4K_API_KEY`, `PLEX_TOKEN`; writes `BAZARR_4K_API_KEY`. Same web login and provider accounts as the standard instance (`BAZARR_USERNAME` / `BAZARR_PASSWORD`). Both instances share the provider accounts' daily limits.

## External Access

None. See `bazarr.md`.

## Backups

`bazarr-4k/config/backup/bazarr_backup_v*.zip`, weekly, checked by `scripts/backup_check.sh` (workflow 03).

## Automation

Same as `bazarr.md`. Uptime Kuma monitor "Bazarr 4K" on `http://192.168.178.69:30048`.

## Known Issues / Gotchas

See `bazarr.md`. The 4K libraries are small (82 movies, 14 shows at the last count in `plex.md`), so this instance's first pass is quick.

## Change Log

- `2026-12-01`: Deployed alongside `bazarr`, port `30048`. Configured by `scripts/configure_bazarr.py --instance bazarr-4k` (or with no `--instance`, both).
