"""Core-API (sports.core.api.espn.com) equivalent of the old
espn_client.py module's fetch_scoreboard/extract_games (that module has
since been deleted -- nothing imports from it any more), used by
espn_games_sync.py and espn_results_sync.py as of Dec 2026 -- see
espn_core_client.py's docstring for why (Akamai 403-blocks this app's
Railway egress IP on site.api.espn.com, the host those two modules used
until now).

Much more request-heavy than the standings migration (espn_core_client.py):
there's no bundled "scoreboard for date X" call on this host, so getting
one day's games for one league takes:
  - 1 call to list that day's event $refs (events?dates=...)
  - 1 call per event, to get the matchup/venue/date and each competitor's
    team $ref (home/away, inlined on the event itself -- no further
    fetch needed for THAT part)
  - for results only (include_scores=True): 2 more calls per event, to
    resolve each competitor's final score (also only a $ref on the
    event, not inlined)
A busy NCAAF Saturday or NCAAMB/NCAAWB weekday can be 50-90 games per
league, so this is a few hundred requests across all 9 leagues on a busy
day -- fine for a once-daily background job, but enough that a small
delay is added between requests (_THROTTLE_SECONDS) purely to avoid
looking like a burst/scrape to Akamai on this host too; there's no
official rate-limit doc to size this against, so it's a conservative
guess, not a measured number.

Team names are resolved via the same static espn_team_ids.ESPN_TEAM_IDS
map the standings sync uses (plus an NHL entry that map has specifically
for this module, since NHL standings come from the NHL's own API, not
ESPN) -- same reasoning as espn_core_client.py: resolving a team name
live would be yet another request per team per game.
"""
import logging
import re
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

from app.espn_core_client import CORE_BASE, HEADERS
from app.espn_team_ids import ESPN_TEAM_IDS
from app.team_name_aliases import canonicalize_team_name

logger = logging.getLogger("megafantasy.espn_core_games_client")

EASTERN = ZoneInfo("America/New_York")
_THROTTLE_SECONDS = 0.05
_TEAM_ID_RE = re.compile(r"/teams/(\d+)")

# league -> (sport path, league path, extra query params) for every
# league Today's Games / Yesterday's Results covers -- same set as the
# old espn_client.py's LEAGUE_ENDPOINTS. Includes NHL (unlike
# espn_core_client.STANDINGS_GROUPS) since games/results for NHL still
# come from ESPN even though its standings don't (see
# nhl_standings_sync.py).
#
# NCAAF/NCAAMB/NCAAWB need "groups" (plural) on the /events listing
# itself, not just on /standings -- confirmed by direct comparison: the
# same mens-college-basketball date returned only 4 events with no
# groups param (ESPN's own "small featured subset" problem, same one
# espn_client.py's old docstring described for the site-API scoreboard)
# vs the real 41 with groups=50. Note the core API's OWN group-id path
# segment under /standings uses the singular "group", but this listing
# endpoint needs the plural "groups" -- confirmed directly, not assumed
# consistent between the two.
GAMES_LEAGUES: dict[str, tuple[str, str, dict[str, str]]] = {
    "NFL": ("football", "nfl", {}),
    "NBA": ("basketball", "nba", {}),
    "NHL": ("hockey", "nhl", {}),
    "EPL": ("soccer", "eng.1", {}),
    "UCL": ("soccer", "uefa.champions", {}),
    "URC": ("rugby", "270557", {}),
    "NCAAF": ("football", "college-football", {"groups": "80"}),
    "NCAAMB": ("basketball", "mens-college-basketball", {"groups": "50"}),
    "NCAAWB": ("basketball", "womens-college-basketball", {"groups": "50"}),
}


def _format_time_label(iso_date: str) -> str:
    """"2026-10-25T13:30Z" -> "9:30 AM ET", matching the time_label style
    the routine's fixtures already use (same helper espn_client.py had)."""
    dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00")).astimezone(EASTERN)
    return dt.strftime("%-I:%M %p ET")


def _event_refs_for_date(sport: str, league_path: str, game_date: date, extra: dict[str, str]) -> list[str]:
    params = {"dates": game_date.strftime("%Y%m%d"), "lang": "en", "region": "us", "limit": "500"}
    params.update(extra)
    resp = requests.get(
        f"{CORE_BASE}/{sport}/leagues/{league_path}/events",
        params=params,
        headers=HEADERS,
        timeout=30,
    )
    resp.raise_for_status()
    return [item["$ref"] for item in resp.json().get("items", [])]


def _resolve_team_name(league: str, team_ref: dict, team_ids: dict[int, str]) -> str | None:
    """Looks up a competitor's team in the static ESPN_TEAM_IDS map
    first; falls back to a live fetch + canonicalize_team_name for a
    team outside this app's tracked pool (e.g. a D-I team's exhibition
    "money game" against an NAIA/D-III opponent) -- same intentional
    behavior daily_games_sync.py's docstring describes for the old
    site-API path: "an unmatched team name is NOT an error here -- a
    game with no matching Team row still displays". Dropping the whole
    game instead (as an earlier version of this function did) would
    have hidden a real, rostered team's game just because ESPN's
    opponent wasn't one of ours -- a real loss of coverage, caught by
    comparing counts against the old API's ground truth during this
    migration's testing (34/41 and 76/83 instead of the real 41/83)."""
    match = _TEAM_ID_RE.search(team_ref.get("$ref", ""))
    if match is None:
        return None
    espn_id = int(match.group(1))
    name = team_ids.get(espn_id)
    if name is not None:
        return name
    try:
        resp = requests.get(team_ref["$ref"], headers=HEADERS, timeout=20)
        resp.raise_for_status()
        return canonicalize_team_name(league, resp.json()["displayName"])
    except requests.RequestException:
        return None


def _resolve_score(competitor: dict) -> int | None:
    score_ref = competitor.get("score", {}).get("$ref")
    if score_ref is None:
        return None
    try:
        resp = requests.get(score_ref, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        value = resp.json().get("value")
        return int(value) if value is not None else None
    except requests.RequestException:
        return None


def fetch_core_games(league: str, game_date: date, include_scores: bool = False) -> list[dict]:
    """Returns [{"home_team", "away_team", "venue", "time_label",
    "home_score", "away_score"}, ...] for every game that date. A side
    outside ESPN_TEAM_IDS (an exhibition opponent, see
    _resolve_team_name) still shows under its own canonicalized name;
    only a game where NEITHER side resolves at all (shouldn't happen in
    practice, kept purely as a defensive fallback) is skipped. Scores
    are left None unless include_scores=True (today's games don't need
    them; only yesterday's results do, and fetching them doubles the
    request count per game)."""
    sport, league_path, extra = GAMES_LEAGUES[league]
    team_ids = ESPN_TEAM_IDS[league]
    games = []
    for ref in _event_refs_for_date(sport, league_path, game_date, extra):
        try:
            resp = requests.get(ref, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            event = resp.json()
        except requests.RequestException:
            logger.exception("Failed to fetch event %s", ref)
            continue
        time.sleep(_THROTTLE_SECONDS)

        competitions = event.get("competitions") or []
        if not competitions:
            continue
        comp = competitions[0]
        competitors = comp.get("competitors") or []
        home = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if home is None or away is None:
            continue

        home_name = _resolve_team_name(league, home.get("team", {}), team_ids)
        away_name = _resolve_team_name(league, away.get("team", {}), team_ids)
        if home_name is None or away_name is None:
            continue

        home_score = away_score = None
        if include_scores:
            home_score = _resolve_score(home)
            away_score = _resolve_score(away)
            time.sleep(_THROTTLE_SECONDS)

        games.append(
            {
                "home_team": home_name,
                "away_team": away_name,
                "venue": comp.get("venue", {}).get("fullName"),
                "time_label": _format_time_label(event["date"]) if event.get("date") else None,
                "home_score": home_score,
                "away_score": away_score,
            }
        )
    return games
