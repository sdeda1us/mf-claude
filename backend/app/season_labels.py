"""The current real-world season_label for each league the daily score
sync covers (app/daily_score_sync.py) -- separate from league_rules.py,
which is specifically scoring formulas per its own docstring.

Convention (established by seed_historical_results.py's LEAGUE_SEASONS):
single-calendar-year labels like "2026" for leagues whose season doesn't
cross a new year (NFL, NCAAF, ATP, WTA among the leagues covered here),
cross-year labels like "2026-27" for leagues whose season does (NBA, NHL,
EPL, UCL, URC among the leagues covered here).

Update this dict once a year as each league's season rolls over -- see
CLAUDE.md's "Sports Leagues" section for real-world season windows.
"""

from datetime import date

from sqlalchemy.orm import Session

from app.models import Team, TeamSeasonResult

CURRENT_SEASON: dict[str, str] = {
    "NFL": "2026",
    "NCAAF": "2026",
    # ATP/WTA run as majors spread across the calendar, not a single
    # season -- per docs/wiki/README.md's "Game Seasons" rule, the
    # cycle that counts for this fall 2026-27 game season is the one
    # whose first major (the Australian Open) STARTS inside the
    # window, i.e. the 2027 cycle (Jan 2027 Australian Open -> Sept
    # 2027 US Open), not 2026 -- the 2026 cycle (Jan-Sept 2026) had
    # already fully completed before this game season's window opened
    # (Aug 21, 2026), so it belongs to the *prior* game season instead.
    # Update to "2028" once the 2027 cycle itself is superseded.
    "ATP": "2027",
    "WTA": "2027",
    "NBA": "2026-27",
    "NHL": "2026-27",
    "EPL": "2026-27",
    "UCL": "2026-27",
    "URC": "2026-27",
    "NCAAMB": "2026-27",
    "NCAAWB": "2026-27",
}

# First real-world date each league's CURRENT_SEASON regular season counts
# games -- i.e. the cutoff before which any reported game/result/stat must
# be preseason or exhibition, not a real one. Dates come straight from
# CLAUDE.md's "Sports Leagues" section (regular-season/Week 0/league-phase
# openers, not Opening Night/preview exhibitions). Used by
# daily_games_sync/daily_results_sync to drop preseason games from the
# schedule, and by daily_score_sync to refuse syncing a league's stats
# before its season has actually started.
#
# URC is deliberately omitted -- CLAUDE.md itself doesn't have a confirmed
# 2026-27 opener date yet ("update this note... once sourced"), and the
# season was already in progress by the time this dict was written, so
# there's no safe cutoff to gate on. Add it here once CLAUDE.md is updated
# with a real date.
SEASON_START_DATE: dict[str, date] = {
    "NFL": date(2026, 9, 9),
    "NCAAF": date(2026, 8, 27),
    "NBA": date(2026, 10, 20),
    "NHL": date(2026, 9, 29),
    "EPL": date(2026, 8, 21),
    "UCL": date(2026, 9, 8),
    "NCAAMB": date(2026, 11, 1),
    "NCAAWB": date(2026, 11, 1),
}

# All-zero stats, shaped exactly as league_rules.compute_score expects for
# that league -- used only to seed a placeholder TeamSeasonResult the
# moment a team is newly rostered, in a league/season the daily sync
# hasn't produced real data for yet (NBA pre-tipoff, ATP/WTA outside a
# major window, or just before that league's first sync of the cycle).
# Without this, scoring_summary's "most recent TeamSeasonResult" lookup
# falls back to that team's last REAL season's row (if one exists) --
# reading as a nonzero head start instead of the 0 it should be, exactly
# the gap update_live_standings.py's old hardcoded team lists left for
# any rostered team they didn't happen to cover.
ZERO_STATS: dict[str, dict] = {
    "NFL": {
        "wins": 0,
        "ties": 0,
        "won_round1_or_bye": False,
        "won_round2": False,
        "won_conf_champ": False,
        "won_sb": False,
    },
    "NCAAF": {
        "wins": 0,
        "reg_season_losses": 0,
        "playoff_bid": False,
        "playoff_wins": 0,
        "playoff_bye": False,
        "championship_bid": False,
        "championship_win": False,
    },
    "ATP": {
        "round_1_wins": 0,
        "round_2_wins": 0,
        "round_3_wins": 0,
        "round_4_wins": 0,
        "quarterfinal_wins": 0,
        "semifinal_wins": 0,
        "final_wins": 0,
    },
    "WTA": {
        "round_1_wins": 0,
        "round_2_wins": 0,
        "round_3_wins": 0,
        "round_4_wins": 0,
        "quarterfinal_wins": 0,
        "semifinal_wins": 0,
        "final_wins": 0,
    },
    "NBA": {
        "wins": 0,
        "losses": 0,
        "made_playoffs": False,
        "won_round1": False,
        "won_round2": False,
        "won_conf_champ": False,
        "won_nba_champ": False,
    },
    "NHL": {
        "reg_wins": 0,
        "reg_losses": 0,
        "ot_so_wins": 0,
        "ot_so_losses": 0,
        "made_playoffs": False,
        "won_round1": False,
        "won_round2": False,
        "won_conf_champ": False,
        "won_cup": False,
    },
    "EPL": {"standings_points": 0, "goal_differential": 0},
    "UCL": {
        "points": 0,
        "goal_differential": 0,
        "made_final_24": False,
        "made_final_16": False,
        "made_final_8": False,
        "made_final_4": False,
        "made_final_2": False,
        "won_final": False,
    },
    "URC": {
        "table_points": 0,
        "points_difference": 0,
        "made_playoffs": False,
        "won_quarterfinal": False,
        "won_semifinal": False,
        "won_final": False,
    },
    # Shared shape -- NCAAMB and NCAAWB use identical scoring (see
    # league_rules.CBB_SCORING_RULES / compute_score).
    "NCAAMB": {
        "wins": 0,
        "losses": 0,
        "reg_season_conf_champ": False,
        "conf_tourney_champ": False,
        "ncaa_qualifier": False,
        "seed_1": False,
        "seed_2": False,
        "won_round_of_64": False,
        "won_round_of_32": False,
        "won_sweet_16": False,
        "won_elite_8": False,
        "won_final_4": False,
        "won_championship": False,
    },
    "NCAAWB": {
        "wins": 0,
        "losses": 0,
        "reg_season_conf_champ": False,
        "conf_tourney_champ": False,
        "ncaa_qualifier": False,
        "seed_1": False,
        "seed_2": False,
        "won_round_of_64": False,
        "won_round_of_32": False,
        "won_sweet_16": False,
        "won_elite_8": False,
        "won_final_4": False,
        "won_championship": False,
    },
}


def ensure_current_season_placeholder(db: Session, team: Team) -> None:
    """Call whenever a team is newly rostered. Creates an all-zero
    TeamSeasonResult for the current real-world season if this team
    doesn't have one yet -- never overwrites a row the daily sync (or
    anything else) already wrote. No-op for a league outside the daily
    sync's scope (CURRENT_SEASON), since nothing here ever resolves
    "most recent" for those anyway."""
    season_label = CURRENT_SEASON.get(team.league)
    if season_label is None:
        return
    existing = (
        db.query(TeamSeasonResult)
        .filter(TeamSeasonResult.team_id == team.id, TeamSeasonResult.season_label == season_label)
        .first()
    )
    if existing is not None:
        return
    db.add(
        TeamSeasonResult(
            team_id=team.id,
            league=team.league,
            season_label=season_label,
            stats=ZERO_STATS.get(team.league, {}),
        )
    )
