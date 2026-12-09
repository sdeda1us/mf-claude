"""Syncs NCAAMB (men's college basketball) win-loss records directly
from ESPN's standings API -- same pattern as the other
espn_*_standings_sync modules, see espn_nba_standings_sync.py's
docstring for why this bypasses the routine. Added once the daily
cloud routine proved unreliable for this league specifically: 84
rostered NCAAMB/NCAAWB teams is more research than its WebSearch-budget
-limited runs could reliably finish in one pass (see
app/backfill_cbb_history.py's module docstring for the one-off
historical backfill this complements going forward).

Sourced from sports.core.api.espn.com (via espn_core_client.py) rather
than site.api.espn.com -- see that module's docstring for why (Akamai
403-blocks this app's Railway egress IP on the latter host specifically,
confirmed Dec 2026). The core API keeps each record type (overall/Home/
Road/vs-AP-Top-25/etc.) as its own object rather than one old API's
flattened, repeated-stat-name array, so there's no "take the first
occurrence" trick needed any more -- espn_core_client._overall_stats
picks the one literally named "overall".

Only wins/losses are synced -- conference-tournament/NCAA-tournament
bonus fields (reg_season_conf_champ, conf_tourney_champ, ncaa_qualifier,
seed_1, seed_2, won_round_of_64, won_round_of_32, won_sweet_16,
won_elite_8, won_final_4, won_championship) are left unset, same
"nothing to get wrong yet" reasoning as NFL/UCL's own synced-field
subsets -- conference tournaments run in March, long before this needs
revisiting.

REGRESSION GUARD: confirmed in production (Dec 2026) that ESPN's
standings feed can transiently/persistently serve a LOWER wins or
losses count than a team's own last-known value -- not a one-off
blip, but something that stuck for several consecutive days for
several teams (e.g. a team correctly at 9-0 got served 8-0 for 4
straight days' syncs, even though a fresh manual pull the same day
showed 9-0 was right all along). Exact ESPN-side cause unconfirmed
(possibly a conference's standings sub-tree updating on a slower,
inconsistent cadence than game results do), but a regression is
*always* wrong for a real season -- wins/losses only ever go up.
Guarded centrally in daily_score_sync.sync_team_stats (raises
RegressionError, which apply_daily_sync_batch reports as a normal
skip with reason="regression") rather than here -- that way every
caller is protected the same way, not just this module, including the
cloud-routine-fed GitHub batch (same NCAAMB/NCAAWB data, a completely
separate path) and the direct POST /api/scoring-sync/batch endpoint.
That guard predates, and is unrelated to, this module's Dec 2026
switch to the core API host -- still needed regardless of which ESPN
host the data comes from.

Run alongside daily_sync_pull.py's other pulls, from the same in-process
schedule (see daily_sync_pull_loop).

Can also be run on demand: `python -m app.espn_ncaamb_standings_sync`
"""
import logging

from app.daily_score_sync import apply_daily_sync_batch
from app.database import SessionLocal
from app.espn_core_client import fetch_core_standings
from app.espn_team_ids import ESPN_TEAM_IDS
from app.schemas import DailySyncEntryIn

logger = logging.getLogger("megafantasy.espn_ncaamb_standings_sync")

LEAGUE = "NCAAMB"


def fetch_ncaamb_standings() -> list[DailySyncEntryIn]:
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


def sync_ncaamb_standings() -> dict:
    entries = fetch_ncaamb_standings()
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
    print(json.dumps(sync_ncaamb_standings(), indent=2))
