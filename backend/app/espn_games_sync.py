"""Syncs today's schedule for the Home page's "Today's Games" widget
directly from ESPN, run from this backend process rather than the
scheduled Claude Code routine's data/daily-games/ commit -- same
reasoning as nhl_standings_sync.py (the routine's sandbox rejects direct
calls to most external hosts, ESPN's included). Run alongside
daily_sync_pull.py's other pulls, from the same in-process schedule (see
daily_sync_pull_loop).

Sourced from sports.core.api.espn.com (via espn_core_games_client.py)
rather than site.api.espn.com as of Dec 2026 -- see
espn_core_client.py's docstring for why (Akamai 403-blocks this app's
Railway egress IP on the old host) and espn_core_games_client.py's for
how the games/results side differs from the standings side's migration.

Can also be run on demand: `python -m app.espn_games_sync`
"""
import logging

from app.daily_games_sync import sync_games_for_date
from app.daily_score_sync import today_eastern
from app.database import SessionLocal
from app.espn_core_games_client import GAMES_LEAGUES, fetch_core_games
from app.schemas import DailyGameEntryIn

logger = logging.getLogger("megafantasy.espn_games_sync")


def fetch_espn_games(game_date=None) -> list[DailyGameEntryIn]:
    game_date = game_date or today_eastern()
    entries = []
    for league in GAMES_LEAGUES:
        try:
            games = fetch_core_games(league, game_date)
        except Exception:
            logger.exception("ESPN games fetch failed for %s", league)
            continue
        for g in games:
            entries.append(
                DailyGameEntryIn(
                    league=league,
                    home_team=g["home_team"],
                    away_team=g["away_team"],
                    venue=g["venue"],
                    time_label=g["time_label"],
                )
            )
    return entries


def sync_espn_games() -> dict:
    game_date = today_eastern()
    entries = fetch_espn_games(game_date)
    db = SessionLocal()
    try:
        count = sync_games_for_date(db, game_date, entries)
        db.commit()
    finally:
        db.close()
    return {"synced": count, "date": game_date.isoformat()}


if __name__ == "__main__":
    import json

    logging.basicConfig(level=logging.INFO)
    print(json.dumps(sync_espn_games(), indent=2))
