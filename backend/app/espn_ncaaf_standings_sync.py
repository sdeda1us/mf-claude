"""Syncs NCAAF win/loss records directly from ESPN's standings API --
same pattern as the other espn_*_standings_sync modules, see
espn_nba_standings_sync.py's docstring for why this bypasses the
routine.

Sourced from sports.core.api.espn.com (via espn_core_client.py) rather
than site.api.espn.com as of Dec 2026 -- see that module's docstring for
why (Akamai 403-blocks this app's Railway egress IP on the old host).
That migration incidentally fixed an old-API-only data gap: the site API's
overall-record stats for this endpoint used to have a "wins" entry with
no matching overall "losses" entry (only a conference-scoped
"divisionLosses"), forcing losses to be parsed out of a "total" stat's
"W-L"-shaped summary string instead -- confirmed via direct inspection
that the core API's "overall" record has a clean, correct "losses" stat
like every other league here, so that workaround is gone.

Only wins/reg_season_losses are synced -- playoff_bid/playoff_wins/
playoff_bye are left unset, same intentional limitation the other
espn_*_standings_sync modules have for their leagues' playoffs: the CFP
is a few weeks off from "today," so there's nothing to get wrong yet.

Run alongside daily_sync_pull.py's other pulls, from the same in-process
schedule (see daily_sync_pull_loop).

Can also be run on demand: `python -m app.espn_ncaaf_standings_sync`
"""
import logging

from app.daily_score_sync import apply_daily_sync_batch
from app.database import SessionLocal
from app.espn_core_client import fetch_core_standings
from app.espn_team_ids import ESPN_TEAM_IDS
from app.schemas import DailySyncEntryIn

logger = logging.getLogger("megafantasy.espn_ncaaf_standings_sync")

LEAGUE = "NCAAF"


def fetch_ncaaf_standings() -> list[DailySyncEntryIn]:
    team_ids = ESPN_TEAM_IDS[LEAGUE]
    entries = []
    for entry in fetch_core_standings(LEAGUE):
        name = team_ids.get(entry["espn_id"])
        wins = entry["stats"].get("wins")
        losses = entry["stats"].get("losses")
        if name is None or wins is None or losses is None:
            continue
        stats = {"wins": int(wins), "reg_season_losses": int(losses)}
        entries.append(DailySyncEntryIn(league=LEAGUE, team=name, stats=stats))
    return entries


def sync_ncaaf_standings() -> dict:
    entries = fetch_ncaaf_standings()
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
    print(json.dumps(sync_ncaaf_standings(), indent=2))
