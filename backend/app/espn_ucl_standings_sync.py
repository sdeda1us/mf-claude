"""Syncs UCL league-phase points/goal-differential directly from ESPN's
standings API -- same pattern as the other espn_*_standings_sync
modules, see espn_nba_standings_sync.py's docstring for why this
bypasses the routine.

Sourced from sports.core.api.espn.com (via espn_core_client.py) rather
than site.api.espn.com as of Dec 2026 -- see that module's docstring for
why (Akamai 403-blocks this app's Railway egress IP on the old host).

Only the league-phase base stats are synced -- the knockout-round bonus
fields (made_final_24, made_final_16, ..., won_final) are left unset.
The league phase itself runs through Jan 27, 2027, well before any
knockout round, so there's nothing to get wrong yet for those.

Run alongside daily_sync_pull.py's other pulls, from the same in-process
schedule (see daily_sync_pull_loop).

Can also be run on demand: `python -m app.espn_ucl_standings_sync`
"""
import logging

from app.daily_score_sync import apply_daily_sync_batch
from app.database import SessionLocal
from app.espn_core_client import fetch_core_standings
from app.espn_team_ids import ESPN_TEAM_IDS
from app.schemas import DailySyncEntryIn

logger = logging.getLogger("megafantasy.espn_ucl_standings_sync")

LEAGUE = "UCL"


def fetch_ucl_standings() -> list[DailySyncEntryIn]:
    team_ids = ESPN_TEAM_IDS[LEAGUE]
    entries = []
    for entry in fetch_core_standings(LEAGUE):
        name = team_ids.get(entry["espn_id"])
        points = entry["stats"].get("points")
        differential = entry["stats"].get("pointDifferential")
        if name is None or points is None or differential is None:
            continue
        stats = {"points": int(points), "goal_differential": int(differential)}
        entries.append(DailySyncEntryIn(league=LEAGUE, team=name, stats=stats))
    return entries


def sync_ucl_standings() -> dict:
    entries = fetch_ucl_standings()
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
    print(json.dumps(sync_ucl_standings(), indent=2))
