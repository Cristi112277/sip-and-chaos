"""Sip & Chaos modular house-party game pack.

Exports the non-cringe event deck, upgraded Most Likely To prompts,
and the 4 standalone JSON-serializable drinking mini-games.
"""

from __future__ import annotations

from .mini_games import (
    BaseMiniGame,
    ChaosRouletteGame,
    HigherOrLowerGame,
    KINGS_CUP_RULES,
    KingsCupGame,
    MINI_GAMES_CATALOG,
    NEVER_HAVE_I_EVER_PROMPTS,
    NHIE_VOTE_OPTIONS,
    NeverHaveIEverGame,
    ROULETTE_SEGMENTS,
    create_mini_game,
    list_mini_games,
)
from .non_cringe_deck import (
    NON_CRINGE_EVENTS,
    UPGRADED_MOST_LIKELY_PROMPTS,
    get_non_cringe_events,
)

__all__ = [
    # Non-cringe deck
    "NON_CRINGE_EVENTS",
    "UPGRADED_MOST_LIKELY_PROMPTS",
    "get_non_cringe_events",
    # Mini-games & registry
    "BaseMiniGame",
    "HigherOrLowerGame",
    "KingsCupGame",
    "NeverHaveIEverGame",
    "ChaosRouletteGame",
    "MINI_GAMES_CATALOG",
    "KINGS_CUP_RULES",
    "NEVER_HAVE_I_EVER_PROMPTS",
    "NHIE_VOTE_OPTIONS",
    "ROULETTE_SEGMENTS",
    "create_mini_game",
    "list_mini_games",
]
