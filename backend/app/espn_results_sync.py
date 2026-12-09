"""Syncs yesterday's final scores for the Home page's "Yesterday's
Results" card directly from ESPN, run from this backend process rather
than the scheduled Claude Code routine's data/daily-results/ commit --
same reasoning as nhl_standings_sync.py (the routine's sandbox rejects
direct calls to most external hosts, ESPN's included). Run alongside
daily_sync_pull.py's other pulls, from the same in-process schedule (see
daily_sync_pull_loop).

Sourced from sports.core.api.espn.com (via espn_core_games_client.py)
rather than site.api.espn.com as of Dec 2026 -- see
espn_core_client.py's docstring for why (Akamai 403-blocks this app's
Railway egress IP on the old host) and espn_core_games_client.py's for
how the games/results side differs from the standings side's migration.

Can also be run on demand: `python -m app.espn_results_sync`
"""
import logging
from datetime import timedelta

from app.daily_results_sync import sync_results_for_date
from app.daily_score_sync import today_eastern
from app.database import SessionLocal
from app.espn_core_games_client import GAMES_LEAGUES, fetch_core_games
from app.schemas import DailyResultEntryIn

logger = logging.getLogger("megafantasy.espn_results_sync")


def fetch_espn_results(result_date=None) -> list[DailyResultEntryIn]:
    result_date = result_date or (today_eastern() - timedelta(days=1))
    entries = []
    for league in GAMES_LEAGUES:
        try:
            games = fetch_core_games(league, result_date, include_scores=True)
        except Exception:
            logger.exception("ESPN results fetch failed for %s", league)
            continue
        for g in games:
            if g["home_score"] is None:
                continue  # not completed -- nothing to report
            entries.append(
                DailyResultEntryIn(
                    league=league,
                    home_team=g["home_team"],
                    away_team=g["away_team"],
                    home_score=g["home_score"],
                    away_score=g["away_score"],
                )
            )
    return entries


def sync_espn_results() -> dict:
    result_date = today_eastern() - timedelta(days=1)
    entries = fetch_espn_results(result_date)
    db = SessionLocal()
    try:
        result = sync_results_for_date(db, result_date, entries)
        db.commit()
    finally:
        db.close()
    return {"updated": result["updated"], "skipped": result["skipped"], "date": result_date.isoformat()}


if __name__ == "__main__":
    import json

    logging.basicConfig(level=logging.INFO)
    print(json.dumps(sync_espn_results(), indent=2))
