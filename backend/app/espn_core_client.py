"""Client for ESPN's lower-level "core" API (sports.core.api.espn.com),
used by the espn_*_standings_sync modules (and, via
espn_core_games_client.py, the games/results sync too) instead of the
"site" API (site.api.espn.com) every one of them used until Dec 2026 --
confirmed via a direct test from this app's Railway container that
Akamai (ESPN's WAF) is now returning a 403 "Access Denied" for every
site.api.espn.com request from this app's specific egress IP (scoreboard
AND standings paths alike), while the exact same request succeeds from a
non-Railway IP, and sports.core.api.espn.com returns 200 from the SAME
blocked Railway IP. Not a code/header issue -- an IP-level block on that
one host.

The core API's shape is much less convenient than the "site" API's
bundled-per-league calls:
  - Standings aren't one call per league -- they're one call per
    top-level classification/conference "group" id (STANDINGS_GROUPS
    below), which this module fetches and concatenates.
  - Each team is referenced by a bare numeric id inside a "$ref" URL,
    not an inline display name -- resolved via the static
    espn_team_ids.ESPN_TEAM_IDS map instead of a live per-team lookup
    (which would multiply this module's own request count by up to
    ~364 for NCAAMB/NCAAWB and risk tripping the very kind of IP-based
    blocking this migration exists to get away from).
  - Each record type (overall/Home/Road/vs-conference/etc.) is its own
    object in a "records" list rather than one ESPN API's old flattened,
    repeated-stat-name array (see espn_ncaamb_standings_sync.py's
    now-obsolete docstring for how messy that used to be to parse) --
    _overall_stats below picks the one named "overall" explicitly,
    which is simpler AND safer than the old API's "take the first
    occurrence" workaround.

Season year/type resolved dynamically per league (via _current_season_type)
rather than hardcoded: confirmed empirically that ESPN's own season-year
labeling convention differs by sport in a way that would silently serve
last season's (or next season's) data if guessed wrong -- NFL/NCAAF/EPL/UCL
label a season by the year it STARTS (e.g. "2026" for the season that
runs Aug 2026 - Feb 2027), while NBA/URC/NCAAMB/NCAAWB label it by the
year it ENDS (e.g. "2027" for the "2026-27" season) -- reading it live
from each league's own root resource sidesteps the guesswork entirely
and keeps working automatically across every future season rollover.
"""
import re

import requests

CORE_BASE = "https://sports.core.api.espn.com/v2/sports"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# league -> (sport path, league path, [top-level group ids to fetch and
# concatenate]). Group ids are ESPN-internal classification/conference
# constants (FBS=80, Division I=50, AFC=8/NFC=7, East=5/West=6) --
# effectively permanent, same ones the old site-API STANDINGS_ENDPOINTS
# dict already relied on for NCAAF/NCAAMB/NCAAWB's "group" param.
STANDINGS_GROUPS: dict[str, tuple[str, str, list[int]]] = {
    "NFL": ("football", "nfl", [7, 8]),
    "NBA": ("basketball", "nba", [5, 6]),
    "EPL": ("soccer", "eng.1", [1]),
    "UCL": ("soccer", "uefa.champions", [1]),
    "URC": ("rugby", "270557", [1]),
    "NCAAF": ("football", "college-football", [80]),
    "NCAAMB": ("basketball", "mens-college-basketball", [50]),
    "NCAAWB": ("basketball", "womens-college-basketball", [50]),
}

_TEAM_ID_RE = re.compile(r"/teams/(\d+)")


def _current_season_type(sport: str, league_path: str) -> tuple[int, int]:
    resp = requests.get(
        f"{CORE_BASE}/{sport}/leagues/{league_path}",
        params={"lang": "en", "region": "us"},
        headers=HEADERS,
        timeout=30,
    )
    resp.raise_for_status()
    season = resp.json()["season"]
    return season["year"], int(season["type"]["id"])


def _overall_stats(entry: dict) -> dict | None:
    record = next((r for r in entry.get("records", []) if r.get("name") == "overall"), None)
    if record is None:
        return None
    return {s["name"]: s.get("value") for s in record.get("stats", [])}


def fetch_core_standings(league: str) -> list[dict]:
    """Returns a list of {"espn_id": int, "stats": {...}} for every team
    in `league`'s standings groups -- stats keyed by ESPN's own stat
    names (e.g. "wins", "losses", "points", "pointsDifference"), same
    names each espn_*_standings_sync module already knows how to read,
    just sourced from this host instead of site.api.espn.com."""
    sport, league_path, group_ids = STANDINGS_GROUPS[league]
    year, type_id = _current_season_type(sport, league_path)

    entries = []
    for group_id in group_ids:
        resp = requests.get(
            f"{CORE_BASE}/{sport}/leagues/{league_path}/seasons/{year}/types/{type_id}"
            f"/groups/{group_id}/standings/0",
            params={"lang": "en", "region": "us"},
            headers=HEADERS,
            timeout=30,
        )
        resp.raise_for_status()
        for entry in resp.json().get("standings", []):
            stats = _overall_stats(entry)
            if stats is None:
                continue
            match = _TEAM_ID_RE.search(entry["team"]["$ref"])
            if match is None:
                continue
            entries.append({"espn_id": int(match.group(1)), "stats": stats})
    return entries
