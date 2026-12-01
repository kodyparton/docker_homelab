#!/usr/bin/env python3
"""Configures both Bazarr instances through Bazarr's own settings API. Idempotent.

    docker compose -f bazarr/compose.yml up -d
    docker compose -f bazarr-4k/compose.yml up -d
    python3 scripts/configure_bazarr.py                      # both instances
    python3 scripts/configure_bazarr.py --instance bazarr-4k # just one
    python3 scripts/configure_bazarr.py --dry-run            # change nothing

Run it with the containers RUNNING: unlike configure_mylar3.py it goes through
Bazarr's API (the same POST /api/system/settings the web UI uses), so Bazarr
validates every value and applies it live. Re-run it any time, e.g. after
adding a provider account to Infisical.

What it sets, per instance:
  * Sonarr + Radarr connection (bazarr -> Sonarr/Radarr, bazarr-4k -> the 4K
    pair), by host IP because both containers use network_mode: bridge.
  * One language profile, "Homelab default" (--languages, default en,nl), set
    as the default for series and movies, and assigned to anything already
    synced that has no profile. Other profiles and enabled languages are kept.
  * Subtitle providers: Gestdown (TV) and YIFY (movies) always; OpenSubtitles.com,
    SubDL and SubSource when their credentials are in Infisical. Providers
    already enabled in the UI are kept.
  * Plex: refresh the item in Plex after each subtitle download, so it shows
    up without waiting for a library scan (bazarr -> "Movies"/"TV Shows",
    bazarr-4k -> "Movies-4K"/"TV Shows-4K"; checked against Plex first).
  * Hearing-impaired files are named .sdh, the tag Plex documents.
  * A form login (Bazarr ships with none), shared by both instances.
  * --whisper: also generate subtitles with the existing whisper container
    when no provider has any. Off by default, see docs/containers/bazarr.md.

Secrets come from Infisical and are never printed.
  Read:     SONARR_API_KEY, SONARR_4K_API_KEY, RADARR_API_KEY, RADARR_4K_API_KEY,
            PLEX_TOKEN; optional OPENSUBTITLES_USERNAME + OPENSUBTITLES_PASSWORD,
            SUBDL_API_KEY, SUBSOURCE_API_KEY.
  Written:  BAZARR_API_KEY, BAZARR_4K_API_KEY (copied from each instance's
            config.yaml, for Homepage); BAZARR_USERNAME + BAZARR_PASSWORD
            (generated on the first run if missing).

Form fields and endpoints match Bazarr's bazarr/api/system/settings.py and
bazarr/app/config.py (master, October 2026). Stdlib only.
"""
import argparse
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from infisical_client import get_secret, set_secret  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAN_IP = "192.168.178.69"  # what the containers use to reach Sonarr/Radarr/Plex
BAZARR_HOST = os.environ.get("BAZARR_HOST", "127.0.0.1")  # what this script uses
PLEX_URL = os.environ.get("PLEX_URL", "http://127.0.0.1:32400")
PROFILE_NAME = "Homelab default"

INSTANCES = {
    "bazarr": {
        "port": 30047, "api_key_secret": "BAZARR_API_KEY",
        "sonarr": (30027, "SONARR_API_KEY"), "radarr": (30025, "RADARR_API_KEY"),
        "plex_movies": "Movies", "plex_series": "TV Shows",
    },
    "bazarr-4k": {
        "port": 30048, "api_key_secret": "BAZARR_4K_API_KEY",
        "sonarr": (30030, "SONARR_4K_API_KEY"), "radarr": (30031, "RADARR_4K_API_KEY"),
        "plex_movies": "Movies-4K", "plex_series": "TV Shows-4K",
    },
}


def optional_secret(name):
    try:
        return get_secret(name) or None
    except Exception:
        return None


def get_or_create_secret(name, make, comment, dry):
    value = optional_secret(name)
    if value:
        return value
    value = make()
    if dry:
        print(f"  [dry-run] would generate {name} and store it in Infisical")
    else:
        set_secret(name, value, comment=comment)
        print(f"  {name} generated and stored in Infisical")
    return value


def read_api_key(instance):
    """auth.apikey from <instance>/config/config/config.yaml, without PyYAML."""
    path = os.path.join(REPO, instance, "config", "config", "config.yaml")
    if not os.path.exists(path):
        sys.exit(f"{path} not found: start {instance} first "
                 f"(docker compose -f {instance}/compose.yml up -d) and wait for its web UI.")
    section = None
    with open(path) as f:
        for line in f:
            if line[:1].isalpha():
                section = line.split(":", 1)[0].strip()
            elif section == "auth":
                m = re.match(r"\s+apikey:\s*['\"]?([0-9A-Za-z]+)['\"]?\s*$", line)
                if m:
                    return m.group(1)
    sys.exit(f"No auth.apikey in {path}: has {instance} finished its first start?")


class Bazarr:
    def __init__(self, port, api_key):
        self.base = f"http://{BAZARR_HOST}:{port}/api"
        self.key = api_key

    def call(self, method, path, form=None, query=None):
        url = f"{self.base}/{path}"
        if query:
            url += "?" + urllib.parse.urlencode(query, doseq=True)
        data = urllib.parse.urlencode(form, doseq=True).encode() if form is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"X-API-KEY": self.key, "Accept": "application/json"})
        if data is not None:
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode()
                return resp.status, (json.loads(raw) if raw.strip() else None)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()[:500]

    def wait_ready(self, seconds=120):
        deadline = time.time() + seconds
        while time.time() < deadline:
            try:
                status, body = self.call("GET", "system/status")
                if status == 200:
                    return body["data"]
                if status == 401:
                    sys.exit("  ! Bazarr rejected the API key from config.yaml (401).")
            except (urllib.error.URLError, ConnectionError, OSError):
                pass
            time.sleep(3)
        sys.exit(f"  ! Bazarr at {self.base} didn't answer within {seconds}s.")


def plex_sections(token):
    req = urllib.request.Request(f"{PLEX_URL}/library/sections",
                                 headers={"X-Plex-Token": token, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.load(resp)
    return {d["title"] for d in data["MediaContainer"].get("Directory", [])}


def build_profile(existing, languages):
    """Our profile plus every other profile unchanged (the POST deletes any it isn't sent)."""
    ours = next((p for p in existing if p["name"] == PROFILE_NAME), None)
    profile_id = ours["profileId"] if ours else max([p["profileId"] for p in existing] + [0]) + 1
    profile = {
        "profileId": profile_id,
        "name": PROFILE_NAME,
        "cutoff": None,  # keep looking until every language in the profile is found
        "items": [{"id": i, "language": lang, "hi": "False", "forced": "False",
                   "audio_exclude": "False", "audio_only_include": "False"}
                  for i, lang in enumerate(languages, start=1)],
        "mustContain": [],
        "mustNotContain": [],
        "originalFormat": False,
        "tag": None,
    }
    others = [p for p in existing if p["name"] != PROFILE_NAME]
    return profile_id, others + [profile]


def configure(name, cfg, args, login, plex_token, plex_titles, providers):
    print(f"\n== {name} (http://{LAN_IP}:{cfg['port']}) ==")
    api_key = read_api_key(name)
    bz = Bazarr(cfg["port"], api_key)
    status = bz.wait_ready()
    print(f"  Bazarr {status.get('bazarr_version')} is up.")

    if optional_secret(cfg["api_key_secret"]) != api_key:
        if args.dry_run:
            print(f"  [dry-run] would store {cfg['api_key_secret']} in Infisical")
        else:
            set_secret(cfg["api_key_secret"], api_key, comment=f"{name} API key: Homepage widget")
            print(f"  {cfg['api_key_secret']} stored in Infisical")

    # Language profile + enabled languages, both merged with what is there.
    st, profiles = bz.call("GET", "system/languages/profiles")
    if st != 200:
        sys.exit(f"  ! couldn't read language profiles ({st}): {profiles}")
    profile_id, all_profiles = build_profile(profiles, args.languages)
    st, langs = bz.call("GET", "system/languages")
    if st != 200:
        sys.exit(f"  ! couldn't read languages ({st}): {langs}")
    enabled = sorted({l["code2"] for l in langs if l.get("enabled")} | set(args.languages))

    st, current = bz.call("GET", "system/settings")
    if st != 200:
        sys.exit(f"  ! couldn't read settings ({st}): {current}")
    keep = set(current["general"].get("enabled_providers") or [])
    enabled_providers = sorted(keep | set(providers["names"]))

    sonarr_port, sonarr_secret = cfg["sonarr"]
    radarr_port, radarr_secret = cfg["radarr"]
    form = [
        ("languages-enabled", code) for code in enabled
    ] + [
        ("languages-profiles", json.dumps(all_profiles)),
        ("settings-general-use_sonarr", "true"),
        ("settings-sonarr-ip", LAN_IP),
        ("settings-sonarr-port", str(sonarr_port)),
        ("settings-sonarr-base_url", "/"),
        ("settings-sonarr-ssl", "false"),
        ("settings-sonarr-apikey", get_secret(sonarr_secret)),
        ("settings-general-use_radarr", "true"),
        ("settings-radarr-ip", LAN_IP),
        ("settings-radarr-port", str(radarr_port)),
        ("settings-radarr-base_url", "/"),
        ("settings-radarr-ssl", "false"),
        ("settings-radarr-apikey", get_secret(radarr_secret)),
        ("settings-general-serie_default_enabled", "true"),
        ("settings-general-serie_default_profile", str(profile_id)),
        ("settings-general-movie_default_enabled", "true"),
        ("settings-general-movie_default_profile", str(profile_id)),
        ("settings-general-hi_extension", "sdh"),
        ("settings-auth-type", "form"),
        ("settings-auth-username", login[0]),
        ("settings-auth-password", login[1]),
    ] + [("settings-general-enabled_providers", p) for p in enabled_providers] \
      + providers["form"]

    plex_ok = plex_token and {cfg["plex_movies"], cfg["plex_series"]} <= plex_titles
    if plex_ok:
        form += [
            ("settings-general-use_plex", "true"),
            ("settings-plex-ip", LAN_IP),
            ("settings-plex-port", "32400"),
            ("settings-plex-ssl", "false"),
            ("settings-plex-movie_library", cfg["plex_movies"]),
            ("settings-plex-series_library", cfg["plex_series"]),
            ("settings-plex-update_movie_library", "true"),
            ("settings-plex-update_series_library", "true"),
        ]
    elif plex_token:
        print(f"  ! Plex libraries {cfg['plex_movies']!r}/{cfg['plex_series']!r} not found "
              f"(Plex has: {', '.join(sorted(plex_titles)) or 'none'}); skipping the Plex refresh.")

    secret_keys = {"settings-sonarr-apikey", "settings-radarr-apikey", "settings-auth-password",
                   "settings-auth-username"} | providers["secret_keys"]
    if args.dry_run:
        print("  [dry-run] would POST system/settings with:")
        for k, v in form:
            shown = "(hidden)" if k in secret_keys else (v if len(v) < 90 else v[:87] + "...")
            print(f"      {k} = {shown}")
        if plex_ok:
            print("  [dry-run] would POST plex/apikey (PLEX_TOKEN, hidden)")
        return True

    if plex_ok:
        # Its own endpoint, which stores the token encrypted the way the UI does.
        st, res = bz.call("POST", "plex/apikey", form=[("apikey", plex_token)])
        if st != 200:
            print(f"  ! Plex token not accepted ({st}): {res}")
            form = [f for f in form if not f[0].startswith(("settings-plex-", "settings-general-use_plex"))]
            plex_ok = False

    st, res = bz.call("POST", "system/settings", form=form)
    if st != 204:
        print(f"  ! settings rejected ({st}): {res}")
        return False
    print(f"  settings saved: Sonarr :{sonarr_port}, Radarr :{radarr_port}, profile "
          f"{PROFILE_NAME!r} ({', '.join(args.languages)}) as default, providers "
          f"{', '.join(enabled_providers)}, login on"
          + (f", Plex refresh ({cfg['plex_movies']}, {cfg['plex_series']})" if plex_ok else ""))

    return verify_and_backfill(bz, profile_id, cfg)


def verify_and_backfill(bz, profile_id, cfg):
    ok = True
    # Bazarr reports each app's version once it can reach it, and "unknown"
    # (or "") while it can't (bazarr/sonarr/info.py).
    def connected(version):
        return bool(version) and version != "unknown"

    deadline = time.time() + 60
    while True:
        status = bz.call("GET", "system/status")[1]["data"]
        if all(connected(status.get(f"{a}_version")) for a in ("sonarr", "radarr")) \
                or time.time() > deadline:
            break
        time.sleep(5)
    for app in ("sonarr", "radarr"):
        version = status.get(f"{app}_version")
        if connected(version):
            print(f"  {app}: connected (v{version})")
        else:
            print(f"  ! {app}: not reachable from Bazarr yet (check :{cfg[app][0]} and its API key)")
            ok = False

    # Anything synced before the default profile existed has none; give it ours.
    for kind, id_field, form_field in (("series", "sonarrSeriesId", "seriesid"),
                                       ("movies", "radarrId", "radarrid")):
        st, body = bz.call("GET", kind, query={"start": 0, "length": -1})
        if st != 200:
            print(f"  ! couldn't list {kind} ({st})")
            ok = False
            continue
        items = body.get("data", [])
        missing = [i[id_field] for i in items if i.get("profileId") is None]
        if missing:
            form = [(form_field, str(i)) for i in missing] + [("profileid", str(profile_id))] * len(missing)
            st, res = bz.call("POST", kind, form=form)
            if st != 204:
                print(f"  ! couldn't assign the profile to {len(missing)} {kind} ({st}): {res}")
                ok = False
                continue
        print(f"  {kind}: {len(items)} synced so far, {len(missing)} given the default profile")

    st, health = bz.call("GET", "system/health")
    issues = (health or {}).get("data", []) if st == 200 else []
    for issue in issues:
        print(f"  health: {issue.get('object')}: {issue.get('issue')}")
    if not issues:
        print("  health: no issues reported")
    return ok


def provider_settings(whisper):
    """Providers to enable, and the form fields for their credentials."""
    names, form, secret_keys, notes = ["gestdown", "yifysubtitles"], [], set(), []
    os_user, os_pass = optional_secret("OPENSUBTITLES_USERNAME"), optional_secret("OPENSUBTITLES_PASSWORD")
    if os_user and os_pass:
        names.append("opensubtitlescom")
        form += [("settings-opensubtitlescom-username", os_user),
                 ("settings-opensubtitlescom-password", os_pass),
                 ("settings-opensubtitlescom-use_hash", "true")]
        secret_keys |= {"settings-opensubtitlescom-username", "settings-opensubtitlescom-password"}
    else:
        notes.append("OpenSubtitles.com (OPENSUBTITLES_USERNAME + OPENSUBTITLES_PASSWORD)")
    for provider, secret_name, key in (("subdl", "SUBDL_API_KEY", "settings-subdl-api_key"),
                                       ("subsource", "SUBSOURCE_API_KEY", "settings-subsource-apikey")):
        value = optional_secret(secret_name)
        if value:
            names.append(provider)
            form.append((key, value))
            secret_keys.add(key)
        else:
            notes.append(f"{provider} ({secret_name})")
    if whisper:
        names.append("whisperai")
        form += [("settings-whisperai-endpoint", f"http://{LAN_IP}:9000"),
                 ("settings-whisperai-timeout", "3600")]
    return {"names": names, "form": form, "secret_keys": secret_keys, "missing": notes}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--instance", choices=sorted(INSTANCES), help="configure only this one")
    ap.add_argument("--languages", default="en,nl",
                    help="comma-separated ISO 639-1 codes for the default profile (default: en,nl)")
    ap.add_argument("--whisper", action="store_true",
                    help="also enable the Whisper provider (generates subtitles; heavy, off by default)")
    ap.add_argument("--dry-run", action="store_true", help="read only: print what would be set")
    args = ap.parse_args()
    args.languages = [c.strip().lower() for c in args.languages.split(",") if c.strip()]
    if not args.languages or any(not re.fullmatch(r"[a-z]{2}", c) for c in args.languages):
        sys.exit("--languages takes two-letter codes, e.g. en,nl")

    login = (get_or_create_secret("BAZARR_USERNAME", lambda: "kody",
                                  "Bazarr web login (both instances)", args.dry_run),
             get_or_create_secret("BAZARR_PASSWORD", lambda: secrets.token_urlsafe(18),
                                  "Bazarr web login (both instances)", args.dry_run))

    plex_token, plex_titles = optional_secret("PLEX_TOKEN"), set()
    if plex_token:
        try:
            plex_titles = plex_sections(plex_token)
        except Exception as e:
            print(f"! Plex at {PLEX_URL} didn't answer ({type(e).__name__}); skipping the Plex refresh.")
            plex_token = None
    else:
        print("! PLEX_TOKEN not in Infisical; skipping the Plex refresh.")

    providers = provider_settings(args.whisper)
    names = [n for n in INSTANCES if not args.instance or n == args.instance]
    ok = all([configure(n, INSTANCES[n], args, login, plex_token, plex_titles, providers) for n in names])

    if providers["missing"]:
        print("\nProviders not enabled (add the free account's credentials to Infisical, then re-run):")
        for note in providers["missing"]:
            print(f"  - {note}")
    print("\nWeb login for both: user and password are BAZARR_USERNAME / BAZARR_PASSWORD in Infisical.")
    print("Done." if ok else "Finished with problems, see above.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
