"""Syncs NCAAWB (women's college basketball) win-loss records directly
from ESPN's standings API -- see espn_ncaamb_standings_sync.py's
docstring for the full reasoning (identical shape/pitfalls on the
women's endpoint: sourced from sports.core.api.espn.com rather than
site.api.espn.com, same confirmed-in-production regression risk too,
guarded centrally in daily_score_sync.sync_team_stats -- see that
module's docstring).

Only wins/losses are synced -- conference-tournament/NCAA-tournament
bonus fields are left unset, same reasoning as the men's sync.

Run alongside daily_sync_pull.py's other pulls, from the same in-process
schedule (see daily_sync_pull_loop).

Can also be run on demand: `python -m app.espn_ncaawb_standings_sync`
"""
import logging

from app.daily_score_sync import apply_daily_sync_batch
from app.database import SessionLocal
from app.espn_core_client import fetch_core_standings
from app.espn_team_ids import ESPN_TEAM_IDS
from app.schemas import DailySyncEntryIn

logger = logging.getLogger("megafantasy.espn_ncaawb_standings_sync")

LEAGUE = "NCAAWB"


def fetch_ncaawb_standings() -> list[DailySyncEntryIn]:
    team_ids = ESPN_TEAM_IDS[LEAGUE]
    entries = []
    for entry in fetch_core_standings(LEAGUE):
        name = team_ids.get(entry["espn_id"])
        wins = entry["stats"].get("wins")
        losses = entry["stats"].get("losses")
        if name is None or wins is None or losses is None:
            continue
        entries.append(
            DailySyncEntryIn(league=LEAGUE, team=name, stats={"wins": int(wins), "losses": int(losses)})
        )
    return entries


def sync_ncaawb_standings() -> dict:
    entries = fetch_ncaawb_standings()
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
    print(json.dumps(sync_ncaawb_standings(), indent=2))
