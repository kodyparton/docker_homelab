# Bazarr

Subtitle manager for the standard-quality libraries. It follows everything Sonarr and Radarr manage, finds missing subtitles from several providers, upgrades them over time, and saves them as `.srt` files next to the video, where Plex shows them. A second instance, [Bazarr 4K](bazarr-4k.md), does the same for the 4K libraries: one Bazarr can only talk to one Sonarr and one Radarr.

## Quick Facts

| | |
|---|---|
| **Image** | `lscr.io/linuxserver/bazarr:latest` |
| **Container name** | `bazarr` |
| **Compose file** | `bazarr/compose.yml` |
| **Host** | Mac Mini (`192.168.178.69`) |
| **Port(s)** | `30047:6767`: host `30047` → container `6767` |
| **Local URL** | `http://192.168.178.69:30047` |
| **Public URL** | none. No hostname while AdGuard is off (it answers the internal names, see `adguard.md`) |
| **PUID/PGID** | `1000/1000` (matches the CIFS volumes' ownership) |
| **Timezone** | `Europe/Amsterdam` |
| **Restart policy** | `unless-stopped` |
| **Network** | `network_mode: bridge`, because Docker's address pools are nearly exhausted (see `known-issues.md`). It reaches Sonarr, Radarr and Plex by the host IP, like Mylar3 |

## Volumes / Mounts

| Host path | Container path | Purpose | Notes |
|---|---|---|---|
| `bazarr/config` | `/config` | `config/config.yaml` (settings, API key, provider credentials), `db/bazarr.db`, `log/`, `backup/` | gitignored (`*/config/`) |
| `nas_movies` (CIFS) | `/mnt/movies` | Radarr's library, **read-write** | same container path as Radarr, so no path mapping |
| `nas_tv` (CIFS) | `/mnt/tv` | Sonarr's library, **read-write** | same container path as Sonarr, so no path mapping |

## How it's wired

1. **Sync:** Bazarr reads every series and movie from Sonarr (`192.168.178.69:30027`) and Radarr (`:30025`), and keeps up live over their SignalR feeds.
2. **Language profile:** everything gets **"Homelab default"**: English + Dutch, normal subtitles preferred, hearing-impaired accepted when that's all there is. No cutoff, so Bazarr keeps looking until both languages are present. Subtitles already embedded in the video count, so those aren't downloaded again.
3. **Providers:** Gestdown (an Addic7ed proxy, TV) and YIFY Subtitles (movies) need no account. OpenSubtitles.com, SubDL and SubSource are switched on by `configure_bazarr.py` once their free credentials are in Infisical (see below); they cover far more titles.
4. **Searching:** missing subtitles are searched every 6 hours, and existing ones are upgraded for 7 days after download if a better match turns up (Bazarr's defaults).
5. **Plex:** after each download Bazarr refreshes that one item in Plex (libraries **Movies** and **TV Shows**), so the subtitle appears without waiting for a library scan. Plex runs natively on the Mac and reads the same NAS shares through `/Volumes/media`.
6. **File names:** `Movie (2020).en.srt`, `Movie (2020).nl.srt`; hearing-impaired files use `.sdh` (`Movie (2020).en.sdh.srt`), the tag Plex documents.

## Setup (runbook)

On the Mac Mini, from `~/Documents/docker`:

```bash
docker compose -f bazarr/compose.yml up -d
docker compose -f bazarr-4k/compose.yml up -d
# wait until both web UIs answer (http://192.168.178.69:30047 and :30048), then:
python3 scripts/configure_bazarr.py --dry-run   # read only: shows what it will set
python3 scripts/configure_bazarr.py             # configures both instances
python3 scripts/env_from_infisical.py homepage \
    HOMEPAGE_VAR_BAZARR_API_KEY=BAZARR_API_KEY \
    HOMEPAGE_VAR_BAZARR_4K_API_KEY=BAZARR_4K_API_KEY
docker compose -f homepage/compose.yml up -d --force-recreate homepage
bash scripts/kuma_seed_monitors.sh   # adds the two Bazarr monitors; asks for the Kuma password
```

`configure_bazarr.py` is idempotent and goes through Bazarr's own settings API, so it runs with the containers **up**. Re-run it after adding a provider account to Infisical. Options: `--instance bazarr-4k`, `--languages en,nl,de`, `--whisper` (see Known Issues).

**More subtitle sources (recommended, all free):** create the accounts, put the values in Infisical, re-run the script.
- OpenSubtitles.com: `OPENSUBTITLES_USERNAME`, `OPENSUBTITLES_PASSWORD`. The biggest catalogue. A free account has a daily download limit; Bazarr pauses the provider when it's reached and carries on the next day.
- SubDL (subdl.com → profile → API key): `SUBDL_API_KEY`.
- SubSource (subsource.net → profile → API key): `SUBSOURCE_API_KEY`.

## Dependencies

- **Depends on:** Sonarr, Radarr (library lists and file paths), the UNAS Pro (both CIFS volumes), subtitle providers on the internet, Plex (optional, for the refresh).
- **Depended on by:** Plex (shows the subtitles Bazarr saves), Homepage (Bazarr card with a live widget).

## Credentials & Secrets

All in Infisical; `configure_bazarr.py` never prints them.
- **Reads:** `SONARR_API_KEY`, `RADARR_API_KEY`, `PLEX_TOKEN`, and the optional provider credentials above.
- **Writes:** `BAZARR_API_KEY` (copied from `config/config/config.yaml`; used by Homepage), `BAZARR_USERNAME` + `BAZARR_PASSWORD` (generated on the first run; the web login for **both** instances).
- **Web login:** form login, set by the script. Bazarr ships with none.

## External Access

None: LAN only, by IP. When AdGuard is back on, a hostname follows the usual pattern (AdGuard rewrite + NPM proxy host `bazarr.kodyparton.com` → `http://192.168.178.69:30047`). The login is already set, which every NPM host needs because of the WAN port-forward (`known-issues.md`).

## Backups

Bazarr's own weekly backup (Sunday 03:00, kept 31 days) of its config and database, in `bazarr/config/backup/bazarr_backup_v*.zip`. Checked by `scripts/backup_check.sh` (workflow **03 - Backup Verification**), stale after 9 days. The subtitles themselves live on the NAS next to the media.

## Automation

- **02 - Docker Drift Detection**: automatic (walks every `*/compose.yml`).
- **03 - Backup Verification**: see Backups.
- **Watchtower** and the nightly `update-all.sh`: image updates, like every container.
- **Uptime Kuma**: monitor "Bazarr" on `http://192.168.178.69:30047`, from `scripts/kuma_seed_monitors.js`.
- `scripts/cifs_volume_health_check.sh`: covers it automatically (it finds containers by mount error, not by name).

## Known Issues / Gotchas

- **The first pass takes a while.** On the first sync Bazarr runs `ffprobe` on every file over the NAS to find embedded subtitle tracks, then works through the backlog. Free provider accounts have daily limits, so a library this size fills in over days, not hours. That's expected.
- **Whisper is off on purpose.** Bazarr can generate subtitles with the `whisper` container when no provider has any (`configure_bazarr.py --whisper`). It's not enabled because it transcribes the whole audio track on the CPU (no GPU in OrbStack), with the small `base` model, in the same container Brain Bot uses for voice messages. A backlog of movies would keep it busy for days and slow Brain Bot. Worth trying for a single title from the UI first.
- **Another CIFS volume consumer.** If the NAS drops, Bazarr goes down with the other NAS containers (create-time mount failure, see `known-issues.md`), and the CIFS healer brings it back.
- **`network_mode: bridge`** means no compose DNS: everything is addressed by `192.168.178.69`.

## Change Log

- `2026-12-01`: Deployed at Kody's request ("a service to maintain my subtitles for my Plex titles"), as two instances so the 4K libraries are covered too. Settings written by `scripts/configure_bazarr.py`, built from Bazarr's source (settings API, language profiles, Plex integration) and tested against a stand-in server; not yet run against the live containers. Port `30047`. No hostname because AdGuard was switched off the same day.
