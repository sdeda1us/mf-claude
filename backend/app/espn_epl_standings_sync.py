"""Syncs EPL standings (points + goal differential -- the two stats
league_rules.compute_score's EPL formula needs) directly from ESPN's
standings API, run from this backend process rather than depending on
the scheduled Claude Code routine's data/daily-sync/latest.json commit
-- same reasoning as nhl_standings_sync.py bypassing the routine for NHL
standings. Confirmed worth doing the same way for EPL: the routine's
2026-10-25 batch had a row for Chelsea but none for Tottenham Hotspur,
the same kind of per-day coverage gap found in the old games/results
pipeline, which showed up as a stuck "pending" point-change for
Tottenham's owner on the Home page despite the match itself (Chelsea
0-2 Tottenham) already displaying correctly via espn_results_sync.py.

Sourced from sports.core.api.espn.com (via espn_core_client.py) rather
than site.api.espn.com's own standings endpoint as of Dec 2026 -- see
espn_core_client.py's docstring for why (Akamai 403-blocks this app's
Railway egress IP on the old host). One group (id 1) still returns the
full 20-team table in one call, so there's no partial-coverage risk here
the way there was with 7 separate scoreboard calls.

Run alongside daily_sync_pull.py's other pulls, from the same in-process
schedule (see daily_sync_pull_loop).

Can also be run on demand: `python -m app.espn_epl_standings_sync`
"""
import logging

from app.daily_score_sync import apply_daily_sync_batch
from app.database import SessionLocal
from app.espn_core_client import fetch_core_standings
from app.espn_team_ids import ESPN_TEAM_IDS
from app.schemas import DailySyncEntryIn

logger = logging.getLogger("megafantasy.espn_epl_standings_sync")

LEAGUE = "EPL"


def fetch_epl_standings() -> list[DailySyncEntryIn]:
    team_ids = ESPN_TEAM_IDS[LEAGUE]
    entries = []
    for entry in fetch_core_standings(LEAGUE):
        name = team_ids.get(entry["espn_id"])
        points = entry["stats"].get("points")
        differential = entry["stats"].get("pointDifferential")
        if name is None or points is None or differential is None:
            continue
        stats = {"standings_points": int(points), "goal_differential": int(differential)}
        entries.append(DailySyncEntryIn(league=LEAGUE, team=name, stats=stats))
    return entries


def sync_epl_standings() -> dict:
    entries = fetch_epl_standings()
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
    print(json.dumps(sync_epl_standings(), indent=2))
