"""Syncs NBA win/loss records directly from ESPN's standings API, run
from this backend process rather than depending on the scheduled Claude
Code routine's data/daily-sync/latest.json commit -- same reasoning as
nhl_standings_sync.py / espn_epl_standings_sync.py. Confirmed worth doing
the same way for NBA: the routine's 2026-10-25 batch had zero NBA entries
at all (not even a partial miss like EPL's Tottenham gap), leaving every
rostered NBA owner's point change stuck on "pending" despite the games
themselves already displaying correctly via espn_results_sync.py.

Sourced from sports.core.api.espn.com (via espn_core_client.py) rather
than site.api.espn.com's own standings endpoint as of Dec 2026 -- see
espn_core_client.py's docstring for why (Akamai 403-blocks this app's
Railway egress IP on the old host). Unlike EPL's single table, ESPN
splits NBA standings into two conferences -- espn_core_client's
STANDINGS_GROUPS fetches and concatenates both (group ids 5/6) into one
30-team batch; the fantasy score formula (league_rules.compute_score)
doesn't care about conference.

Run alongside daily_sync_pull.py's other pulls, from the same in-process
schedule (see daily_sync_pull_loop).

Can also be run on demand: `python -m app.espn_nba_standings_sync`
"""
import logging

from app.daily_score_sync import apply_daily_sync_batch
from app.database import SessionLocal
from app.espn_core_client import fetch_core_standings
from app.espn_team_ids import ESPN_TEAM_IDS
from app.schemas import DailySyncEntryIn

logger = logging.getLogger("megafantasy.espn_nba_standings_sync")

LEAGUE = "NBA"


def fetch_nba_standings() -> list[DailySyncEntryIn]:
    team_ids = ESPN_TEAM_IDS[LEAGUE]
    entries = []
    for entry in fetch_core_standings(LEAGUE):
        name = team_ids.get(entry["espn_id"])
        wins = entry["stats"].get("wins")
        losses = entry["stats"].get("losses")
        if name is None or wins is None or losses is None:
            continue
        stats = {"wins": int(wins), "losses": int(losses)}
        entries.append(DailySyncEntryIn(league=LEAGUE, team=name, stats=stats))
    return entries


def sync_nba_standings() -> dict:
    entries = fetch_nba_standings()
    db = SessionLocal()
    try:
        result = apply_daily_sync_batch(db, entries)
        db.commit()
    finally:
        db.close()
    return {"synced": result.synced, "skipped": [s.model_dump() for s in result.skipped]}


if __name__ == "__main__":
    import json

    logging.basicConfig(level=logging.INFO)
    print(json.dumps(sync_nba_standings(), indent=2))
