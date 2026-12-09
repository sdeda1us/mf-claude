"""Syncs NFL win/loss/tie records directly from ESPN's standings API --
same pattern as espn_nba_standings_sync.py / espn_epl_standings_sync.py,
see those modules' docstrings for why this bypasses the routine.

Sourced from sports.core.api.espn.com (via espn_core_client.py) rather
than site.api.espn.com as of Dec 2026 -- see that module's docstring for
why (Akamai 403-blocks this app's Railway egress IP on the old host).

Only wins/ties/losses are synced -- playoff bonus fields
(won_round1_or_bye, won_conf_champ, etc.) are left unset, same
intentional limitation nhl_standings_sync.py already has for the Stanley
Cup playoffs: the NFL playoffs are months away (Feb 2027), so there's
nothing to get wrong yet, and wiring up playoff-bonus detection from
ESPN is a separate problem for closer to that date.

Run alongside daily_sync_pull.py's other pulls, from the same in-process
schedule (see daily_sync_pull_loop).

Can also be run on demand: `python -m app.espn_nfl_standings_sync`
"""
import logging

from app.daily_score_sync import apply_daily_sync_batch
from app.database import SessionLocal
from app.espn_core_client import fetch_core_standings
from app.espn_team_ids import ESPN_TEAM_IDS
from app.schemas import DailySyncEntryIn

logger = logging.getLogger("megafantasy.espn_nfl_standings_sync")

LEAGUE = "NFL"


def fetch_nfl_standings() -> list[DailySyncEntryIn]:
    team_ids = ESPN_TEAM_IDS[LEAGUE]
    entries = []
    for entry in fetch_core_standings(LEAGUE):
        name = team_ids.get(entry["espn_id"])
        wins = entry["stats"].get("wins")
        if name is None or wins is None:
            continue
        stats = {
            "wins": int(wins),
            "ties": int(entry["stats"].get("ties") or 0),
        }
        entries.append(DailySyncEntryIn(league=LEAGUE, team=name, stats=stats))
    return entries


def sync_nfl_standings() -> dict:
    entries = fetch_nfl_standings()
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
    print(json.dumps(sync_nfl_standings(), indent=2))
