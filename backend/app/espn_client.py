"""Shared client for ESPN's public (unofficial, undocumented) "site" API
-- used by espn_games_sync.py and espn_results_sync.py to fetch today's
schedule / yesterday's results directly from this backend process, the
same way nhl_standings_sync.py fetches NHL standings directly rather
than depending on the scheduled Claude Code routine (see that module's
docstring for why: the routine's sandbox rejects direct calls to most
external hosts, ESPN's included -- confirmed by a one-off espn_test/
experiment where even the WebFetch tool got a 403 against this same
API).

No longer used for standings as of Dec 2026 -- every espn_*_standings_sync
module now sources from sports.core.api.espn.com via espn_core_client.py
instead, after Akamai (ESPN's WAF) started 403-blocking this app's
Railway egress IP on this module's host (site.api.espn.com) specifically.
Still used for the scoreboard/games+results path below, which hits the
SAME blocked host and is therefore ALSO currently broken in production
(confirmed 403 in Railway logs) -- not yet migrated to the core API,
since that side is architecturally harder (no single "scoreboard for
date X" equivalent; would need one request per event plus more to resolve
each competitor's final score) and carries a real risk of silently
under-covering a day's games if rushed. Flagged, not fixed, as of this
docstring; see this module's git history/commit messages around Dec 2026
for the standings-side migration this module still needs to follow.

No API key or auth; no published SLA or rate-limit docs. Scoped to the
leagues in TODAYS_GAMES_LEAGUES (backend/app/routers/seasons.py) -- see
LEAGUE_ENDPOINTS below for the current list.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

BASE = "https://site.api.espn.com/apis/site/v2/sports"
EASTERN = ZoneInfo("America/New_York")

# Megafantasy league code -> (ESPN scoreboard URL path, extra query params).
# NCAAF: groups=80 scopes to FBS (matches CLAUDE.md's 138-team FBS-only
# pool); limit=500 overrides ESPN's default page size so a full Saturday
# slate doesn't get truncated. URC's path is a numeric ESPN league id
# (270557) rather than a slug -- found by walking
# sports.core.api.espn.com/v2/sports/rugby/leagues and checking names,
# since ESPN has no human-readable slug for it the way soccer leagues do.
# NCAAMB/NCAAWB: groups=50 scopes to Division I (confirmed against ESPN's
# teams endpoint -- returns 365/363 teams, matching CLAUDE.md's ~364/~362
# D-I pool; the default scoreboard with no groups param only returns a
# small "featured games" subset). Needed a bundle of new aliases in
# team_name_aliases.py -- ESPN spells several schools differently than
# seed.py (abbreviated like "App State" vs "Appalachian State", or with a
# "Lady"/gendered nickname on the women's side like "Lady Vols" vs this
# app's shared "Volunteers" nickname for both -- verified against seed.py's
# full NCAAMB_TEAMS/NCAAWB_TEAMS lists, not just the subset someone's
# rostered, so this holds up as rosters change season to season).
LEAGUE_ENDPOINTS = {
    "NFL": ("football/nfl", {}),
    "NBA": ("basketball/nba", {}),
    "NHL": ("hockey/nhl", {}),
    "EPL": ("soccer/eng.1", {}),
    "UCL": ("soccer/uefa.champions", {}),
    "URC": ("rugby/270557", {}),
    "NCAAF": ("football/college-football", {"groups": "80", "limit": "500"}),
    "NCAAMB": ("basketball/mens-college-basketball", {"groups": "50", "limit": "500"}),
    "NCAAWB": ("basketball/womens-college-basketball", {"groups": "50", "limit": "500"}),
}


def fetch_scoreboard(league: str, game_date: date | None = None, timeout: int = 30) -> dict:
    """Raw scoreboard JSON for one league. game_date=None means "ESPN's
    default" (today)."""
    path, extra = LEAGUE_ENDPOINTS[league]
    params = dict(extra)
    if game_date is not None:
        params["dates"] = game_date.strftime("%Y%m%d")
    resp = requests.get(
        f"{BASE}/{path}/scoreboard",
        params=params,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


def _format_time_label(iso_date: str) -> str:
    """"2026-10-25T13:30Z" -> "9:30 AM ET", matching the time_label style
    the routine's fixtures already use."""
    dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00")).astimezone(EASTERN)
    return dt.strftime("%-I:%M %p ET")


def extract_games(raw: dict) -> list[dict]:
    """Normalizes one league's scoreboard response into {home_team,
    away_team, venue, time_label, home_score, away_score} -- team names
    are ESPN's raw displayName, not yet canonicalized against seed.py
    (callers should run these through team_name_aliases.canonicalize_team_name).
    Score fields are None for a game that hasn't finished."""
    games = []
    for event in raw.get("events", []):
        comp = event["competitions"][0]
        home = next(c for c in comp["competitors"] if c["homeAway"] == "home")
        away = next(c for c in comp["competitors"] if c["homeAway"] == "away")
        completed = event.get("status", {}).get("type", {}).get("completed", False)
        games.append(
            {
                "home_team": home["team"]["displayName"],
                "away_team": away["team"]["displayName"],
                "venue": comp.get("venue", {}).get("fullName"),
                "time_label": _format_time_label(event["date"]) if event.get("date") else None,
                "home_score": int(home["score"]) if completed else None,
                "away_score": int(away["score"]) if completed else None,
            }
        )
    return games
