# Enshrouded (TRIAL)

> **REMOVED 2026-10-28.** Unused (trial never got the server files (SteamCMD crashes under Rosetta); idle 10 days). Container and image removed; the service folder (compose + config/data) is archived at `~/Documents/docker-archive/2026-10-28/enshrouded/`. NAS media volumes untouched.

Dedicated server for the game Enshrouded. **Trial only** (started 2026-10-18): LAN-only, nothing forwarded on the router, not committed as a permanent service yet.

## Quick Facts

| | |
|---|---|
| **Image** | `mornedhels/enshrouded-server:1.8.0-proton` (amd64 only) |
| **Container name** | `enshrouded` |
| **Compose file** | `enshrouded/compose.yml` |
| **Host** | Mac Mini (`192.168.178.69`) |
| **Port(s)** | `15637:15637/udp` (Steam query + game) |
| **Local URL** | none (game client: Join → `192.168.178.69:15637`) |
| **Public URL** | _none_ |
| **PUID/PGID** | `1000/1000` |
| **Timezone** | `Europe/Amsterdam` |
| **Restart policy** | `unless-stopped` |

## Volumes / Mounts

| Host path | Container path | Purpose | Notes |
|---|---|---|---|
| `/Volumes/FastSSD/enshrouded` | `/opt/enshrouded` | game files, saves, backups, logs | FastSSD, not the internal disk (low free space) or NAS (flaky SMB) |

## Dependencies

- **Depends on:** OrbStack Rosetta (`rosetta: true`), since the image is amd64 and the server is a Windows binary run under Proton.
- **Depended on by:** nothing.

## Credentials & Secrets

None yet. Enshrouded ignores `SERVER_PASSWORD`; access is set via Server Roles in `server/enshrouded_server.json`. If role passwords are added, put them in a gitignored `enshrouded/.env`.

## External Access

None. Playing from outside the LAN would need a UDP 15637 forward on the Sagemcom router (or Tailscale for each player).

## Backups

Image's built-in backup cron: every 30 min, keep 12, into `/Volumes/FastSSD/enshrouded/backups`.

## Automation

None.

## Known Issues / Gotchas

- **SteamCMD segfaults under Rosetta** (32-bit `linux32/steamcmd` crashes at "Loading Steam API"), so the image's built-in installer/updater cannot download the server. The server process just waits for `server/enshrouded_server.exe`. Workaround under evaluation: fetch the files with DepotDownloader (native arm64) into `server/`.
- The game needs a lot of RAM (official spec 16 GB) and shares the 12 GB OrbStack VM with Ollama. `mem_limit: 8g`.

## Change Log

- `2026-10-28` — Removed at Kody's request (trial never got the server files (SteamCMD crashes under Rosetta); idle 10 days). Folder archived to `~/Documents/docker-archive/2026-10-28/`, Homepage tile and Uptime Kuma monitor removed/paused.
- `2026-10-18` — Trial deploy on FastSSD, LAN-only. Built-in SteamCMD install failed under Rosetta.
