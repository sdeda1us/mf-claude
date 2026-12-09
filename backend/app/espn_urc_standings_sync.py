"""Syncs URC table points/points difference directly from ESPN's
standings API -- same pattern as the other espn_*_standings_sync
modules, see espn_nba_standings_sync.py's docstring for why this
bypasses the routine.

Sourced from sports.core.api.espn.com (via espn_core_client.py) rather
than site.api.espn.com as of Dec 2026 -- see that module's docstring for
why (Akamai 403-blocks this app's Railway egress IP on the old host).

Note the stat name trap: ESPN's rugby standings expose both
"differential" (a per-game average, e.g. 11.8) and "pointsDifference"
(the season-total aggregate league_rules.compute_score actually wants,
e.g. 47) -- confirmed by checking gamesPlayed * differential ≈
pointsDifference for a sample team. Easy to grab the wrong one since
"differential" sorts first alphabetically and reads as the obvious
match for "points_difference". Still true on the core API host.

Only table_points/points_difference are synced -- the playoff bonus
fields (made_playoffs, won_quarterfinal, etc.) are left unset; the
2026-27 regular season runs well into spring, so there's nothing to get
wrong yet for those.

Run alongside daily_sync_pull.py's other pulls, from the same in-process
schedule (see daily_sync_pull_loop).

Can also be run on demand: `python -m app.espn_urc_standings_sync`
"""
import logging

from app.daily_score_sync import apply_daily_sync_batch
from app.database import SessionLocal
from app.espn_core_client import fetch_core_standings
from app.espn_team_ids import ESPN_TEAM_IDS
from app.schemas import DailySyncEntryIn

logger = logging.getLogger("megafantasy.espn_urc_standings_sync")

LEAGUE = "URC"


def fetch_urc_standings() -> list[DailySyncEntryIn]:
    team_ids = ESPN_TEAM_IDS[LEAGUE]
    entries = []
    for entry in fetch_core_standings(LEAGUE):
        name = team_ids.get(entry["espn_id"])
        points = entry["stats"].get("points")
        difference = entry["stats"].get("pointsDifference")
        if name is None or points is None or difference is None:
            continue
        stats = {"table_points": int(points), "points_difference": int(difference)}
        entries.append(DailySyncEntryIn(league=LEAGUE, team=name, stats=stats))
    return entries


def sync_urc_standings() -> dict:
    entries = fetch_urc_standings()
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
    print(json.dumps(sync_urc_standings(), indent=2))
