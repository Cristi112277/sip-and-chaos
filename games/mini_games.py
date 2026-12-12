"""Standalone, JSON-serializable party drinking mini-games for Sip & Chaos.

All mini-games implement :class:`BaseMiniGame` with a unified interface:
- ``get_state() -> Dict[str, Any]`` (strictly JSON-serializable)
- ``action(name: str, payload: Optional[Dict[str, Any]] = None, players: Optional[Sequence[Any]] = None) -> Dict[str, Any]``

Included games (registered in :data:`MINI_GAMES_CATALOG`):
1. ``HigherOrLowerGame`` — 52-card deck streak & cash-out drinking game.
2. ``KingsCupGame`` — 52-card deck with loud-music-friendly rules for 2..A and 4-King cup tracker.
3. ``NeverHaveIEverGame`` — 48 non-cringe prompts supporting TV solo mode AND live ``/vote`` binary voting.
4. ``ChaosRouletteGame`` — weighted spin-the-wheel outcomes + random targets with spin history & hot streaks.
"""

from __future__ import annotations

import random
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Sequence, Tuple, Type


# ======================================================================
# Shared Card & Player Utilities
# ======================================================================

SUITS: Tuple[Tuple[str, str, str], ...] = (
    ("spades", "♠", "black"),
    ("hearts", "♥", "red"),
    ("diamonds", "♦", "red"),
    ("clubs", "♣", "black"),
)

RANKS: Tuple[Tuple[str, int], ...] = (
    ("2", 2),
    ("3", 3),
    ("4", 4),
    ("5", 5),
    ("6", 6),
    ("7", 7),
    ("8", 8),
    ("9", 9),
    ("10", 10),
    ("J", 11),
    ("Q", 12),
    ("K", 13),
    ("A", 14),
)


def build_standard_deck(shuffle: bool = True) -> List[Dict[str, Any]]:
    """Build a standard 52-card deck of JSON-serializable card dicts (Ace high = 14)."""
    deck: List[Dict[str, Any]] = []
    for suit_name, suit_symbol, color in SUITS:
        for rank, value in RANKS:
            deck.append(
                {
                    "rank": rank,
                    "value": value,
                    "suit": suit_name,
                    "suit_symbol": suit_symbol,
                    "color": color,
                    "label": f"{rank}{suit_symbol}",
                }
            )
    if shuffle:
        random.shuffle(deck)
    return deck


def normalize_players(players: Optional[Sequence[Any]]) -> List[Dict[str, str]]:
    """Normalize player inputs (engine player dicts or plain names) into [{id, name}]."""
    if not players:
        return []

    active_list: List[Dict[str, str]] = []
    fallback_list: List[Dict[str, str]] = []

    for idx, item in enumerate(players):
        if isinstance(item, dict):
            name = str(item.get("name", "")).strip()
            if not name:
                continue
            pid = str(item.get("id") or f"p-{idx}")
            entry = {"id": pid, "name": name}
            fallback_list.append(entry)
            if item.get("active", True):
                active_list.append(entry)
        elif isinstance(item, str):
            name = item.strip()
            if name:
                entry = {"id": f"p-{idx}", "name": name}
                active_list.append(entry)
                fallback_list.append(entry)

    return active_list if active_list else fallback_list


# ======================================================================
# Unified Base Class
# ======================================================================

class BaseMiniGame(ABC):
    """Unified interface for all Sip & Chaos mini-games."""

    game_id: str = ""
    name: str = ""
    icon: str = "🎲"
    description: str = ""

    @abstractmethod
    def get_state(self) -> Dict[str, Any]:
        """Return a strictly JSON-serializable snapshot of the game state."""

    @abstractmethod
    def action(
        self,
        name: str,
        payload: Optional[Dict[str, Any]] = None,
        players: Optional[Sequence[Any]] = None,
    ) -> Dict[str, Any]:
        """Execute a game action and return the updated public state dict."""

    def reset(self, players: Optional[Sequence[Any]] = None) -> Dict[str, Any]:
        """Reset the mini-game back to a fresh starting state."""
        return self.action("reset", payload={}, players=players)


# ======================================================================
# 1. Higher or Lower (52-Card Deck)
# ======================================================================

class HigherOrLowerGame(BaseMiniGame):
    """The Bus — 5-in-a-row Higher or Lower drinking game (escalating sips, max 30 sips / 3 min)."""

    game_id = "higher_or_lower"
    name = "The Bus"
    icon = "🚌"
    description = (
        "Enter The Bus! Scan the TV QR (no login) & hit 5 HIGHER/LOWER cards in a row to escape. "
        "Each wrong guess adds +1 sip (1, 2, 3...) — stops at 30 sips or 3 minutes!"
    )
    target_streak = 5
    max_sips = 30
    max_seconds = 180

    def __init__(self, players: Optional[Sequence[Any]] = None) -> None:
        self._deck: List[Dict[str, Any]] = []
        self._player_cursor: int = 0
        self._players: List[Dict[str, str]] = []
        self.phase: str = "ready"  # ready | playing | escaped | mercy_cap | time_up
        self.current_card: Optional[Dict[str, Any]] = None
        self.previous_card: Optional[Dict[str, Any]] = None
        self.current_player: Optional[Dict[str, str]] = None
        self.streak: int = 0
        self.wrong_guesses: int = 0
        self.total_sips: int = 0
        self.started_at: float = time.time()
        self.ends_at: float = self.started_at + self.max_seconds
        self.jackpot_bonus: int = 0
        self.best_streak: int = 0
        self.best_streak_holder: Optional[str] = None
        self.cards_played: int = 0
        self.last_guess: Optional[str] = None
        self.last_outcome: Optional[str] = None
        self.sips_penalty: int = 0
        self.sips_to_give: int = 0
        self.message: str = ""
        self.history: List[Dict[str, Any]] = []
        self._init_deck(players)

    def _sync_players(self, players: Optional[Sequence[Any]]) -> None:
        normalized = normalize_players(players)
        if normalized:
            self._players = normalized
            if self.current_player is None or not any(
                p["id"] == self.current_player["id"] for p in self._players
            ):
                self._player_cursor %= len(self._players)
                self.current_player = dict(self._players[self._player_cursor])

    def _advance_player(self) -> None:
        if not self._players:
            self.current_player = None
            return
        self._player_cursor = (self._player_cursor + 1) % len(self._players)
        self.current_player = dict(self._players[self._player_cursor])

    def _player_label(self) -> str:
        return self.current_player["name"] if self.current_player else "Active Player"

    def _init_deck(self, players: Optional[Sequence[Any]] = None) -> None:
        self._deck = build_standard_deck(shuffle=True)
        self._player_cursor = 0
        self._players = normalize_players(players)
        self.current_player = dict(self._players[0]) if self._players else None
        self.previous_card = None
        self.current_card = self._deck.pop()
        self.cards_played = 1
        self.streak = 0
        self.wrong_guesses = 0
        self.total_sips = 0
        self.started_at = time.time()
        self.ends_at = self.started_at + self.max_seconds
        self.jackpot_bonus = 0
        self.last_guess = None
        self.last_outcome = "started"
        self.sips_penalty = 0
        self.sips_to_give = 0
        self.history = []
        self.phase = "playing"
        self.message = (
            f"Opening card is {self.current_card['label']}! "
            f"{self._player_label()} — Higher or Lower? Hit {self.target_streak} in a row to escape The Bus!"
        )

    def _check_timeout(self) -> None:
        if self.phase == "playing" and time.time() >= self.ends_at:
            self.phase = "time_up"
            self.last_outcome = "time_up"
            self.message = (
                f"⏱️ 3 MINUTES UP! {self._player_label()} survived The Bus ({self.total_sips} total sips)!"
            )

    def _available_actions(self) -> List[str]:
        self._check_timeout()
        if self.phase == "playing":
            return ["guess", "next_turn", "reset"]
        return ["next_turn", "reset"]

    def get_state(self) -> Dict[str, Any]:
        self._check_timeout()
        return {
            "game_id": self.game_id,
            "name": self.name,
            "icon": self.icon,
            "description": self.description,
            "phase": self.phase,
            "current_card": dict(self.current_card) if self.current_card else None,
            "previous_card": dict(self.previous_card) if self.previous_card else None,
            "current_player": dict(self.current_player) if self.current_player else None,
            "streak": self.streak,
            "target_streak": self.target_streak,
            "wrong_guesses": self.wrong_guesses,
            "next_miss_sips": self.wrong_guesses + 1,
            "total_sips": self.total_sips,
            "max_sips": self.max_sips,
            "ends_at": self.ends_at,
            "pot_sips": self.wrong_guesses + 1,
            "potential_give_sips": 3,
            "best_streak": self.best_streak,
            "best_streak_holder": self.best_streak_holder,
            "cards_remaining": len(self._deck),
            "cards_played": self.cards_played,
            "last_guess": self.last_guess,
            "last_outcome": self.last_outcome,
            "sips_penalty": self.sips_penalty,
            "sips_to_give": self.sips_to_give,
            "message": self.message,
            "history": list(self.history[:12]),
            "available_actions": self._available_actions(),
        }

    def action(
        self,
        name: str,
        payload: Optional[Dict[str, Any]] = None,
        players: Optional[Sequence[Any]] = None,
    ) -> Dict[str, Any]:
        act = str(name or "").strip().lower()
        data = payload or {}
        self._sync_players(players)

        if act in ("start", "reset", "new_deck"):
            self._init_deck(players if players is not None else self._players)
            return self.get_state()

        if act in ("higher", "lower", "same", "equal"):
            data = {"choice": "same" if act == "equal" else act}
            act = "guess"

        if act == "guess":
            self._check_timeout()
            if self.phase != "playing" or self.current_card is None:
                raise ValueError("This bus ride already ended — start Next Player or Reset!")
            choice = str(data.get("choice", "")).strip().lower()
            if choice == "equal":
                choice = "same"
            if choice not in ("higher", "lower", "same"):
                raise ValueError("Guess choice must be 'higher', 'lower', or 'equal'.")
            if not self._deck:
                self._deck = build_standard_deck(shuffle=True)

            prev = self.current_card
            nxt = self._deck.pop()
            self.previous_card = prev
            self.current_card = nxt
            self.cards_played += 1
            self.last_guess = "equal" if choice == "same" else choice
            self.sips_penalty = 0
            self.sips_to_give = 0

            pname = self._player_label()
            is_correct = (
                (choice == "higher" and nxt["value"] > prev["value"])
                or (choice == "lower" and nxt["value"] < prev["value"])
                or (choice == "same" and nxt["value"] == prev["value"])
            )
            if is_correct:
                if choice == "same":
                    self.streak = self.target_streak
                    if self.streak > self.best_streak:
                        self.best_streak = self.streak
                        self.best_streak_holder = pname
                    self.phase = "escaped"
                    self.last_outcome = "escaped"
                    self.sips_to_give = 0
                    self.message = (
                        f"🚨 JACKPOT! {pname} CALLED EQUAL ({prev['label']} → {nxt['label']}) "
                        f"— INSTANT ESCAPE! EVERYBODY ELSE DRINKS!"
                    )
                else:
                    self.streak += 1
                    if self.streak > self.best_streak:
                        self.best_streak = self.streak
                        self.best_streak_holder = pname

                    if self.streak >= self.target_streak:
                        self.phase = "escaped"
                        self.last_outcome = "escaped"
                        self.sips_to_give = 3
                        self.message = (
                            f"🎉 {pname} HIT {self.target_streak} IN A ROW AND GOT OFF THE BUS! "
                            f"Hand out 3 sips!"
                        )
                    else:
                        self.last_outcome = "correct"
                        self.message = (
                            f"{prev['label']} → {nxt['label']}! NICE! "
                            f"Streak: {self.streak}/{self.target_streak}!"
                        )
            else:
                self.wrong_guesses += 1
                penalty = self.wrong_guesses
                eq_reset_note = " (EQUAL resets the streak!)" if nxt["value"] == prev["value"] else ""
                if self.total_sips + penalty >= self.max_sips:
                    penalty = max(1, self.max_sips - self.total_sips)
                    self.sips_penalty = penalty
                    self.total_sips = self.max_sips
                    self.streak = 0
                    self.phase = "mercy_cap"
                    self.last_outcome = "mercy_cap"
                    self.message = (
                        f"🛑 30-SIP MERCY LIMIT REACHED! {pname} takes {penalty} final sips "
                        f"({self.max_sips} total) and gets off The Bus!"
                    )
                else:
                    self.sips_penalty = penalty
                    self.total_sips += penalty
                    self.streak = 0
                    self.last_outcome = "wrong"
                    sip_word = "sip" if penalty == 1 else "sips"
                    self.message = (
                        f"{prev['label']} → {nxt['label']}! WRONG (#{self.wrong_guesses}){eq_reset_note}! "
                        f"{pname} takes {penalty} {sip_word} ({self.total_sips}/{self.max_sips} total) — back to 0/{self.target_streak}!"
                    )

            self.history.insert(
                0,
                {
                    "player": pname,
                    "from_card": prev["label"],
                    "to_card": nxt["label"],
                    "guess": choice,
                    "outcome": self.last_outcome,
                    "streak": self.streak,
                    "sips_penalty": self.sips_penalty,
                },
            )
            self.history = self.history[:12]
            return self.get_state()

        if act in ("cash_out", "pass"):
            if self.phase != "playing":
                raise ValueError("Can only cash out during an active turn.")
            if self.streak < 1:
                raise ValueError("Make at least 1 correct guess before cashing out!")
            pname = self._player_label()
            give = self.streak + self.jackpot_bonus
            self.sips_to_give = give
            self.sips_penalty = 0
            self.last_outcome = "cashed_out"
            self.phase = "cashed_out"
            sip_word = "sip" if give == 1 else "sips"
            self.message = (
                f"CASHED OUT! {pname} locks a {self.streak}-streak and hands out {give} {sip_word}!"
            )
            self.history.insert(
                0,
                {
                    "player": pname,
                    "from_card": self.current_card["label"] if self.current_card else None,
                    "to_card": None,
                    "guess": "cash_out",
                    "outcome": "cashed_out",
                    "streak": self.streak,
                    "sips_to_give": give,
                },
            )
            self.history = self.history[:12]
            return self.get_state()

        if act == "next_turn":
            self._advance_player()
            self.streak = 0
            self.wrong_guesses = 0
            self.total_sips = 0
            self.started_at = time.time()
            self.ends_at = self.started_at + self.max_seconds
            self.jackpot_bonus = 0
            self.sips_penalty = 0
            self.sips_to_give = 0
            self.last_guess = None
            if not self._deck:
                self._deck = build_standard_deck(shuffle=True)
            self.current_card = self._deck.pop()
            self.previous_card = None
            self.phase = "playing"
            self.last_outcome = "next_turn"
            self.message = (
                f"{self._player_label()} is now ON THE BUS! "
                f"Card on table: {self.current_card['label']} — Higher or Lower?"
            )
            return self.get_state()

        raise ValueError(f"Unknown HigherOrLower action: '{name}'.")


# ======================================================================
# 2. King's Cup (52-Card Deck, Loud-Music-Friendly Rules)
# ======================================================================

KINGS_CUP_RULES: Dict[str, Dict[str, Any]] = {
    "2": {
        "title": "2 IS YOU",
        "icon": "👉",
        "description": "Pick anyone in the room — they take 2 sips!",
    },
    "3": {
        "title": "3 IS ME",
        "icon": "🍺",
        "description": "You drew it, you drink it — take a nice sip!",
    },
    "4": {
        "title": "4 IS FLOOR",
        "icon": "👇",
        "description": "TOUCH THE FLOOR (or slap the table) NOW! Last person down drinks!",
    },
    "5": {
        "title": "5 IS GUYS",
        "icon": "🍻",
        "description": "All guys raise a glass and drink! (All-girls group? Everyone in sneakers drinks!)",
    },
    "6": {
        "title": "6 IS CHICKS",
        "icon": "🥂",
        "description": "All girls raise a glass and drink! (All-guys group? Everyone holding a cold drink drinks!)",
    },
    "7": {
        "title": "7 IS HEAVEN",
        "icon": "🙌",
        "description": "HANDS STRAIGHT TO THE CEILING! Last person pointing up drinks!",
    },
    "8": {
        "title": "8 IS MATE",
        "icon": "🪞",
        "description": "Pick a drinking mate — until the next 8 is drawn, whenever you drink, they drink too!",
    },
    "9": {
        "title": "9 IS SNIPER",
        "icon": "🎯",
        "description": "Pick TWO people in the room to lock eyes, clink glasses, and drink together!",
    },
    "10": {
        "title": "10 IS CATEGORIES",
        "icon": "⚡",
        "description": "Name a fast category (beer brands, car makers, cities, rappers). Rapid-fire around the circle — stall or repeat = drink!",
    },
    "J": {
        "title": "JACK — MAKE A RULE",
        "icon": "📜",
        "description": "Set a sneaky rule until the next Jack (left-hand drinking only, no saying 'bro', tap table before sipping). Break it = drink!",
    },
    "Q": {
        "title": "QUEEN — THUMB MASTER",
        "icon": "👍",
        "description": "You are the silent Thumb Master until the next Queen! Place your thumb on the table/cup anytime — last person to copy drinks!",
    },
    "K": {
        "title": "KING'S CUP!",
        "icon": "👑",
        "description": "Pour a splash into the center King's Cup! Whoever draws the 4th King DRINKS IT ALL!",
    },
    "A": {
        "title": "ACE — WATERFALL!",
        "icon": "🌊",
        "description": "EVERYBODY starts sipping together — you can't stop until the person before you stops (drawer sets the pace)!",
    },
}


class KingsCupGame(BaseMiniGame):
    """52-card King's Cup with fast, loud-music-friendly rules for 2..A."""

    game_id = "kings_cup"
    name = "King's Cup"
    icon = "👑"
    description = "Draw cards from a 52-card deck with zero-cringe party rules for 2..A. Draw the 4th King and drink the cup!"

    def __init__(self, players: Optional[Sequence[Any]] = None) -> None:
        self._deck: List[Dict[str, Any]] = []
        self._players: List[Dict[str, str]] = []
        self._player_cursor: int = 0
        self.phase: str = "ready"  # ready | playing | game_over
        self.current_card: Optional[Dict[str, Any]] = None
        self.current_rule: Optional[Dict[str, Any]] = None
        self.current_player: Optional[Dict[str, str]] = None
        self.kings_drawn: int = 0
        self.kings_history: List[Dict[str, Any]] = []
        self.fourth_king_player: Optional[str] = None
        self.active_rule: Optional[Dict[str, Any]] = None
        self.thumb_master: Optional[str] = None
        self.active_mate_pair: Optional[str] = None
        self.cards_drawn: int = 0
        self.message: str = ""
        self.history: List[Dict[str, Any]] = []
        self._init_deck(players)

    def _sync_players(self, players: Optional[Sequence[Any]]) -> None:
        normalized = normalize_players(players)
        if normalized:
            self._players = normalized
            self._player_cursor %= len(self._players)

    def _next_player_preview(self) -> Optional[Dict[str, str]]:
        if not self._players:
            return None
        return dict(self._players[self._player_cursor % len(self._players)])

    def _init_deck(self, players: Optional[Sequence[Any]] = None) -> None:
        self._deck = build_standard_deck(shuffle=True)
        self._players = normalize_players(players)
        self._player_cursor = 0
        self.phase = "ready"
        self.current_card = None
        self.current_rule = None
        self.current_player = None
        self.kings_drawn = 0
        self.kings_history = []
        self.fourth_king_player = None
        self.active_rule = None
        self.thumb_master = None
        self.active_mate_pair = None
        self.cards_drawn = 0
        self.history = []
        first_up = self._next_player_preview()
        first_name = first_up["name"] if first_up else "First player"
        self.message = f"52 cards shuffled! {first_name} — draw the first card!"

    def get_state(self) -> Dict[str, Any]:
        return {
            "game_id": self.game_id,
            "name": self.name,
            "icon": self.icon,
            "description": self.description,
            "phase": self.phase,
            "current_card": dict(self.current_card) if self.current_card else None,
            "current_rule": dict(self.current_rule) if self.current_rule else None,
            "current_player": dict(self.current_player) if self.current_player else None,
            "next_player": self._next_player_preview(),
            "kings_drawn": self.kings_drawn,
            "kings_total": 4,
            "kings_history": list(self.kings_history),
            "fourth_king_player": self.fourth_king_player,
            "active_rule": dict(self.active_rule) if self.active_rule else None,
            "thumb_master": self.thumb_master,
            "active_mate_pair": self.active_mate_pair,
            "cards_remaining": len(self._deck),
            "cards_drawn": self.cards_drawn,
            "message": self.message,
            "history": list(self.history[:12]),
            "available_actions": ["reset"] if self.phase == "game_over" else ["draw", "reset"],
        }

    def action(
        self,
        name: str,
        payload: Optional[Dict[str, Any]] = None,
        players: Optional[Sequence[Any]] = None,
    ) -> Dict[str, Any]:
        act = str(name or "").strip().lower()
        data = payload or {}
        self._sync_players(players)

        if act in ("reset", "start", "new_deck"):
            self._init_deck(players if players is not None else self._players)
            return self.get_state()

        if act == "set_rule":
            rule_text = str(data.get("rule", "")).strip()[:140]
            if not rule_text:
                raise ValueError("Rule text cannot be empty.")
            maker = self.current_player["name"] if self.current_player else "Rule Master"
            self.active_rule = {"text": rule_text, "set_by": maker}
            self.message = f"📜 NEW RULE by {maker}: {rule_text}"
            return self.get_state()

        if act == "set_mate":
            mate_name = str(data.get("mate", "")).strip()[:60]
            if not mate_name:
                raise ValueError("Mate name cannot be empty.")
            drawer = self.current_player["name"] if self.current_player else "Drawer"
            self.active_mate_pair = f"{drawer} & {mate_name}"
            self.message = f"🪞 MATES LOCKED: {self.active_mate_pair} drink together!"
            return self.get_state()

        if act == "draw":
            if self.phase == "game_over":
                raise ValueError("Game over — all 4 Kings were drawn! Reset to play again.")
            if not self._deck:
                self.phase = "game_over"
                self.message = "Deck empty! Reset to deal a fresh King's Cup."
                return self.get_state()

            drawer = self._next_player_preview()
            if self._players:
                self._player_cursor = (self._player_cursor + 1) % len(self._players)
            drawer_name = drawer["name"] if drawer else "Player"

            card = self._deck.pop()
            self.cards_drawn += 1
            self.current_card = card
            self.current_player = drawer

            base_rule = KINGS_CUP_RULES[card["rank"]]
            is_king = card["rank"] == "K"
            rule_obj: Dict[str, Any] = {
                "rank": card["rank"],
                "title": base_rule["title"],
                "icon": base_rule["icon"],
                "description": base_rule["description"],
                "is_king": is_king,
            }

            if is_king:
                self.kings_drawn += 1
                self.kings_history.append(
                    {
                        "king_number": self.kings_drawn,
                        "card": card["label"],
                        "player": drawer_name,
                    }
                )
                if self.kings_drawn >= 4:
                    self.fourth_king_player = drawer_name
                    self.phase = "game_over"
                    rule_obj["title"] = "👑 4TH KING — DRINK THE CUP!"
                    rule_obj["description"] = (
                        f"KING #4 ({card['label']})! {drawer_name} MUST DRINK THE KING'S CUP! GAME OVER!"
                    )
                    self.message = rule_obj["description"]
                else:
                    self.phase = "playing"
                    left = 4 - self.kings_drawn
                    rule_obj["title"] = f"👑 KING #{self.kings_drawn} OF 4!"
                    rule_obj["description"] = (
                        f"{drawer_name} pours a splash into the King's Cup! "
                        f"({left} {'King' if left == 1 else 'Kings'} left in the deck!)"
                    )
                    self.message = rule_obj["description"]
            else:
                self.phase = "playing" if self._deck else "game_over"
                if card["rank"] == "Q":
                    self.thumb_master = drawer_name
                elif card["rank"] == "J":
                    self.active_rule = {
                        "text": f"{drawer_name}'s active table rule",
                        "set_by": drawer_name,
                    }
                elif card["rank"] == "8":
                    self.active_mate_pair = f"{drawer_name} + their chosen mate"
                self.message = f"{drawer_name} drew {card['label']} — {rule_obj['title']}: {rule_obj['description']}"

            self.current_rule = rule_obj
            self.history.insert(
                0,
                {
                    "card": card["label"],
                    "player": drawer_name,
                    "title": rule_obj["title"],
                    "is_king": is_king,
                },
            )
            self.history = self.history[:12]
            return self.get_state()

        raise ValueError(f"Unknown KingsCup action: '{name}'.")


# ======================================================================
# 3. Never Have I Ever (48 Non-Cringe Prompts + Live /vote Support)
# ======================================================================

NHIE_VOTE_OPTIONS: List[str] = ["🍺 I HAVE", "😇 NEVER"]

NEVER_HAVE_I_EVER_PROMPTS: List[Dict[str, str]] = [
    {"text": "Never have I ever done an Irish exit from a party without telling anyone.", "vibe": "chill"},
    {"text": "Never have I ever pretended to recognize someone I definitely did not remember.", "vibe": "chill"},
    {"text": "Never have I ever sent a risky text and immediately put my phone face-down.", "vibe": "chaotic"},
    {"text": "Never have I ever blamed autocorrect for a text I completely meant to send.", "vibe": "chill"},
    {"text": "Never have I ever called in 'sick' to work or class because I was brutally hungover.", "vibe": "chaotic"},
    {"text": "Never have I ever looked for my phone while literally holding it or using its flashlight.", "vibe": "chill"},
    {"text": "Never have I ever ordered overpriced late-night delivery and fallen asleep before it arrived.", "vibe": "chill"},
    {"text": "Never have I ever snooped through someone's Spotify playlists to judge their music taste.", "vibe": "chill"},
    {"text": "Never have I ever accidentally liked an old photo while deep-scrolling someone's profile.", "vibe": "chaotic"},
    {"text": "Never have I ever eaten food straight off the floor because of the '5-second rule.'", "vibe": "chill"},
    {"text": "Never have I ever said 'I'm 5 minutes away' while still getting dressed at home.", "vibe": "chill"},
    {"text": "Never have I ever texted my ex after more than two drinks.", "vibe": "chaotic"},
    {"text": "Never have I ever walked into the wrong car thinking it was my Uber.", "vibe": "chaotic"},
    {"text": "Never have I ever taken a random bar glass, coaster, or traffic cone home as a trophy.", "vibe": "chaotic"},
    {"text": "Never have I ever pretended to be on a phone call just to avoid making small talk.", "vibe": "chill"},
    {"text": "Never have I ever checked my bank account the morning after a night out and felt instant regret.", "vibe": "chaotic"},
    {"text": "Never have I ever re-gifted a present I got from someone else.", "vibe": "chill"},
    {"text": "Never have I ever told someone 'we should hang out soon' with zero intention of following up.", "vibe": "chill"},
    {"text": "Never have I ever woken up in full outside clothes with my shoes still on.", "vibe": "chaotic"},
    {"text": "Never have I ever sent a screenshot of a chat to the exact person I was screenshotting.", "vibe": "chaotic"},
    {"text": "Never have I ever confidently sung completely wrong lyrics at full volume.", "vibe": "chill"},
    {"text": "Never have I ever left a house party with someone else's jacket by accident.", "vibe": "chill"},
    {"text": "Never have I ever lied about my battery dying just to stop replying to someone.", "vibe": "chill"},
    {"text": "Never have I ever ghosted a group chat for a full week and popped back in like nothing happened.", "vibe": "chill"},
    {"text": "Never have I ever tried to sneak my own drinks into a venue, movie theater, or club.", "vibe": "chaotic"},
    {"text": "Never have I ever drunk-bought something online and been genuinely surprised when the package showed up.", "vibe": "chaotic"},
    {"text": "Never have I ever fake-laughed at a joke I did not hear at all because the music was too loud.", "vibe": "chill"},
    {"text": "Never have I ever made a 'I'm never drinking again' promise and broken it the very next weekend.", "vibe": "chaotic"},
    {"text": "Never have I ever eaten a roommate's or friend's leftovers and played completely dumb.", "vibe": "chill"},
    {"text": "Never have I ever gotten kicked out of a bar, club, or restaurant — or been with someone who did.", "vibe": "chaotic"},
    {"text": "Never have I ever fallen asleep at a party while everyone else was still going.", "vibe": "chill"},
    {"text": "Never have I ever stayed up until sunrise on a night that started as 'just one quick drink.'", "vibe": "chaotic"},
    {"text": "Never have I ever completely forgotten someone's name within five seconds of meeting them.", "vibe": "chill"},
    {"text": "Never have I ever pulled a push door (or pushed a pull door) twice in a row in front of people.", "vibe": "chill"},
    {"text": "Never have I ever hyped up my own song on the AUX only to watch the room immediately vibe-check it.", "vibe": "chill"},
    {"text": "Never have I ever used a fake name at a coffee shop or bar just for fun.", "vibe": "chill"},
    {"text": "Never have I ever started an intense 2 AM argument about something that does not matter at all.", "vibe": "chaotic"},
    {"text": "Never have I ever taken a mirror selfie in a bar or restaurant bathroom.", "vibe": "chill"},
    {"text": "Never have I ever broken something at a friend's place and tried to quietly fix it before anyone noticed.", "vibe": "chaotic"},
    {"text": "Never have I ever dropped my phone directly onto my own face while scrolling in bed.", "vibe": "chill"},
    {"text": "Never have I ever given a drunk pep talk to a total stranger in a bathroom or outside a bar.", "vibe": "chaotic"},
    {"text": "Never have I ever pretended to like a terrible drink just to be polite to the person who made it.", "vibe": "chill"},
    {"text": "Never have I ever left a party to 'get fresh air' and accidentally ended up on a 40-minute side quest.", "vibe": "chaotic"},
    {"text": "Never have I ever cancelled plans last minute just to stay home and do absolutely nothing.", "vibe": "chill"},
    {"text": "Never have I ever opened a voice note I sent the night before and cringed immediately.", "vibe": "chaotic"},
    {"text": "Never have I ever lost a bet with friends and actually had to pay up.", "vibe": "chill"},
    {"text": "Never have I ever claimed 'I know a shortcut' and added 20 minutes to the walk.", "vibe": "chill"},
    {"text": "Never have I ever turned a casual pregame into the main event because nobody ever left the apartment.", "vibe": "chaotic"},
]


class NeverHaveIEverGame(BaseMiniGame):
    """48 non-cringe Never Have I Ever prompts for TV solo OR live /vote mode."""

    game_id = "never_have_i_ever"
    name = "Never Have I Ever"
    icon = "🙊"
    description = "48 genuinely funny confessions. Play fast on the TV or open live phone /vote (🍺 I HAVE vs 😇 NEVER)!"

    def __init__(self, vibe: str = "all") -> None:
        self._deck: List[Dict[str, str]] = []
        self._voters: Dict[str, str] = {}
        self.vibe_filter: str = vibe if vibe in ("all", "chill", "chaotic") else "all"
        self.phase: str = "ready"  # ready | active | vote_open | vote_closed | exhausted
        self.current_prompt: Optional[Dict[str, str]] = None
        self.prompts_seen: int = 0
        self.total_prompts: int = 0
        self.vote: Optional[Dict[str, Any]] = None
        self.message: str = ""
        self.history: List[Dict[str, Any]] = []
        self._init_deck(self.vibe_filter)

    def _init_deck(self, vibe: str = "all") -> None:
        self.vibe_filter = vibe if vibe in ("all", "chill", "chaotic") else "all"
        if self.vibe_filter == "all":
            pool = [dict(p) for p in NEVER_HAVE_I_EVER_PROMPTS]
        else:
            pool = [dict(p) for p in NEVER_HAVE_I_EVER_PROMPTS if p["vibe"] == self.vibe_filter]
        random.shuffle(pool)
        self._deck = pool
        self._voters = {}
        self.total_prompts = len(pool)
        self.prompts_seen = 0
        self.current_prompt = None
        self.vote = None
        self.history = []
        self.phase = "ready"
        self.message = f"{self.total_prompts} prompts loaded! Hit Next to expose the room."

    def _build_vote_state(self) -> Dict[str, Any]:
        return {
            "status": "open",
            "mode": "binary",
            "options": [
                {"id": "opt-0", "label": NHIE_VOTE_OPTIONS[0]},
                {"id": "opt-1", "label": NHIE_VOTE_OPTIONS[1]},
            ],
            "counts": {"opt-0": 0, "opt-1": 0},
            "total_votes": 0,
            "i_have_pct": 0,
            "never_pct": 0,
            "result_text": None,
        }

    def get_vote_config(self) -> Optional[Dict[str, Any]]:
        """Return a ready-to-use live /vote config dict for the current prompt."""
        if not self.current_prompt:
            return None
        return {
            "title": "NEVER HAVE I EVER...",
            "description": self.current_prompt["text"],
            "vote_mode": "binary",
            "vote_options": list(NHIE_VOTE_OPTIONS),
        }

    def _available_actions(self) -> List[str]:
        if self.phase == "ready":
            return ["next", "reset"]
        if self.phase == "active":
            return ["next", "open_vote", "reset"]
        if self.phase == "vote_open":
            return ["cast_vote", "close_vote", "next", "reset"]
        if self.phase == "vote_closed":
            return ["next", "reset"]
        return ["reset"]

    def get_state(self) -> Dict[str, Any]:
        return {
            "game_id": self.game_id,
            "name": self.name,
            "icon": self.icon,
            "description": self.description,
            "phase": self.phase,
            "vibe_filter": self.vibe_filter,
            "current_prompt": self.current_prompt["text"] if self.current_prompt else None,
            "current_vibe": self.current_prompt["vibe"] if self.current_prompt else None,
            "prompts_seen": self.prompts_seen,
            "prompts_remaining": len(self._deck),
            "total_prompts": self.total_prompts,
            "vote_options": list(NHIE_VOTE_OPTIONS),
            "vote_config": self.get_vote_config(),
            "vote": dict(self.vote) if self.vote else None,
            "message": self.message,
            "history": list(self.history[:15]),
            "available_actions": self._available_actions(),
        }

    def action(
        self,
        name: str,
        payload: Optional[Dict[str, Any]] = None,
        players: Optional[Sequence[Any]] = None,
    ) -> Dict[str, Any]:
        act = str(name or "").strip().lower()
        data = payload or {}

        if act in ("reset", "start") and (act == "reset" or self.phase == "exhausted"):
            vibe = str(data.get("vibe", self.vibe_filter)).strip().lower()
            self._init_deck(vibe)
            if act == "start":
                return self.action("next", payload=data, players=players)
            return self.get_state()

        if act in ("start", "next"):
            if not self._deck:
                self.phase = "exhausted"
                self.vote = None
                self.message = "You went through every prompt! Reset to reshuffle the deck."
                return self.get_state()

            prompt = self._deck.pop()
            self.current_prompt = prompt
            self.prompts_seen += 1
            self._voters = {}
            self.vote = None
            self.phase = "active"
            self.message = f"{prompt['text']} — If you HAVE, take a sip!"
            self.history.insert(
                0,
                {
                    "number": self.prompts_seen,
                    "prompt": prompt["text"],
                    "vibe": prompt["vibe"],
                },
            )
            self.history = self.history[:15]

            if bool(data.get("with_vote", False)):
                return self.action("open_vote", payload={}, players=players)
            return self.get_state()

        if act == "open_vote":
            if not self.current_prompt:
                raise ValueError("Draw a prompt first before opening a vote.")
            self._voters = {}
            self.vote = self._build_vote_state()
            self.phase = "vote_open"
            self.message = "VOTE ON YOUR PHONE! 🍺 I HAVE or 😇 NEVER?"
            return self.get_state()

        if act == "cast_vote":
            if self.phase != "vote_open" or not self.vote:
                raise ValueError("No open vote for Never Have I Ever right now.")
            voter_id = str(data.get("voter_id", "")).strip()[:64]
            option_id = str(data.get("option_id", "")).strip()
            if not voter_id:
                raise ValueError("voter_id is required to cast a vote.")
            if option_id not in ("opt-0", "opt-1"):
                raise ValueError("option_id must be 'opt-0' (🍺 I HAVE) or 'opt-1' (😇 NEVER).")
            if voter_id in self._voters:
                raise ValueError("You already voted on this prompt!")

            self._voters[voter_id] = option_id
            self.vote["counts"][option_id] += 1
            total = self.vote["counts"]["opt-0"] + self.vote["counts"]["opt-1"]
            self.vote["total_votes"] = total
            self.vote["i_have_pct"] = round((self.vote["counts"]["opt-0"] / total) * 100) if total else 0
            self.vote["never_pct"] = 100 - self.vote["i_have_pct"] if total else 0
            return self.get_state()

        if act == "close_vote":
            if self.phase != "vote_open" or not self.vote:
                raise ValueError("No open vote to close.")
            c_have = self.vote["counts"]["opt-0"]
            c_never = self.vote["counts"]["opt-1"]
            total = c_have + c_never
            self.vote["status"] = "closed"
            self.phase = "vote_closed"

            if total == 0:
                verdict = "Nobody voted — EVERYBODY takes a sip for chickening out!"
            elif c_have == total:
                verdict = f"🚨 100% GUILTY ({c_have}/{total})! FULL ROOM DRINKS!"
            elif c_have == 0:
                verdict = f"🧢 0% ADMITTED IT ({c_never} 'saints') — NO WAY. Everybody takes a sip!"
            elif c_have == 1:
                verdict = f"🫡 SOLO CONFESSION! Only 1 brave soul admitted it — take 1 sip (respect)!"
            else:
                verdict = f"🍺 {c_have} GUILTY ({self.vote['i_have_pct']}%)! Everyone who voted I HAVE drinks!"

            self.vote["result_text"] = verdict
            self.message = verdict
            return self.get_state()

        raise ValueError(f"Unknown NeverHaveIEver action: '{name}'.")


# ======================================================================
# 4. Chaos Roulette (Weighted Wheel + Random Targets + Hot Streaks)
# ======================================================================

ROULETTE_SEGMENTS: List[Dict[str, Any]] = [
    {
        "id": "seg-sip-1",
        "label": "TAKE 1 SIP",
        "short_label": "1 SIP",
        "icon": "🍺",
        "color": "#38bdf8",
        "weight": 16,
        "sips": 1,
        "effect_type": "self_drink",
        "description": "{player} takes a crisp 1 sip. Easy warm-up.",
    },
    {
        "id": "seg-sip-2",
        "label": "DOUBLE DOWN",
        "short_label": "2 SIPS",
        "icon": "🍻",
        "color": "#f97316",
        "weight": 14,
        "sips": 2,
        "effect_type": "self_drink",
        "description": "{player} takes 2 sips right now!",
    },
    {
        "id": "seg-give-2",
        "label": "GIVE 2 SIPS",
        "short_label": "GIVE 2",
        "icon": "🎯",
        "color": "#22c55e",
        "weight": 13,
        "sips": 2,
        "effect_type": "give_drinks",
        "description": "{player} hands out 2 sips to anyone in the room!",
    },
    {
        "id": "seg-safe",
        "label": "SAFE!",
        "short_label": "SAFE",
        "icon": "🛡️",
        "color": "#10b981",
        "weight": 10,
        "sips": 0,
        "effect_type": "safe",
        "description": "{player} dodged the bullet! Totally safe this spin.",
    },
    {
        "id": "seg-buddy",
        "label": "CLINK BUDDY",
        "short_label": "BUDDY",
        "icon": "🥂",
        "color": "#a855f7",
        "weight": 10,
        "sips": 1,
        "effect_type": "duo_drink",
        "description": "{player} & {player2} lock eyes, clink glasses, and both drink!",
    },
    {
        "id": "seg-social",
        "label": "EVERYBODY DRINKS",
        "short_label": "SOCIAL",
        "icon": "🎉",
        "color": "#ec4899",
        "weight": 9,
        "sips": 1,
        "effect_type": "everyone",
        "description": "SOCIAL SPIN! Every single person in the room takes a drink!",
    },
    {
        "id": "seg-neighbors",
        "label": "COLLATERAL",
        "short_label": "NEIGHBORS",
        "icon": "💥",
        "color": "#eab308",
        "weight": 8,
        "sips": 2,
        "effect_type": "neighbors",
        "description": "The two people standing or sitting closest to {player} take 2 sips!",
    },
    {
        "id": "seg-sniper-3",
        "label": "SNIPER SHOT",
        "short_label": "GIVE 3",
        "icon": "🔫",
        "color": "#14b8a6",
        "weight": 7,
        "sips": 3,
        "effect_type": "give_drinks",
        "description": "{player} snipes one unlucky player in the room for 3 sips!",
    },
    {
        "id": "seg-water",
        "label": "HYDRATION TAX",
        "short_label": "WATER",
        "icon": "💧",
        "color": "#06b6d4",
        "weight": 6,
        "sips": 1,
        "effect_type": "water_and_give",
        "description": "{player} drinks a real sip of WATER — and assigns 1 drink to anyone else!",
    },
    {
        "id": "seg-left-or-save",
        "label": "HERO OR VILLAIN",
        "short_label": "LEFT SIDE",
        "icon": "😈",
        "color": "#6366f1",
        "weight": 6,
        "sips": 1,
        "effect_type": "left_or_save",
        "description": "Everyone to {player}'s left drinks 1 sip — unless {player} takes 2 sips to save them!",
    },
    {
        "id": "seg-triple",
        "label": "TRIPLE THREAT",
        "short_label": "3 SIPS",
        "icon": "🔥",
        "color": "#ef4444",
        "weight": 5,
        "sips": 3,
        "effect_type": "self_drink",
        "description": "OUCH! {player} takes 3 sips — no negotiations!",
    },
    {
        "id": "seg-jackpot",
        "label": "CHAOS JACKPOT",
        "short_label": "JACKPOT",
        "icon": "💀",
        "color": "#f43f5e",
        "weight": 4,
        "sips": 4,
        "effect_type": "jackpot",
        "description": "CHAOS JACKPOT! {player} picks ONE person to take 4 sips — OR makes the ENTIRE room take 2!",
    },
]


class ChaosRouletteGame(BaseMiniGame):
    """Weighted drinking roulette wheel with random targets, spin history & hot streaks."""

    game_id = "chaos_roulette"
    name = "Chaos Roulette"
    icon = "🎡"
    description = "Spin the wheel on a random target for sips, snipes, social hits, and Chaos Jackpots — tracks hot streaks!"

    def __init__(self, players: Optional[Sequence[Any]] = None) -> None:
        self._players: List[Dict[str, str]] = normalize_players(players)
        self.phase: str = "ready"  # ready | spun
        self.spin_count: int = 0
        self.last_spin: Optional[Dict[str, Any]] = None
        self.history: List[Dict[str, Any]] = []
        self.player_stats: Dict[str, Dict[str, int]] = {}
        self.wheel_drink_streak: int = 0
        self.last_hit_player: Optional[str] = None
        self.consecutive_player_hits: int = 0
        self.streak_callout: Optional[str] = None
        self.message: str = "Wheel is loaded! Hit SPIN to pick a target and outcome."

    def _sync_players(self, players: Optional[Sequence[Any]]) -> None:
        normalized = normalize_players(players)
        if normalized:
            self._players = normalized

    def _ensure_stats(self, name: str) -> Dict[str, int]:
        if name not in self.player_stats:
            self.player_stats[name] = {
                "spins": 0,
                "drinks_taken": 0,
                "drinks_given": 0,
                "safe_count": 0,
                "current_drink_streak": 0,
                "max_drink_streak": 0,
            }
        return self.player_stats[name]

    def _pick_targets(self, data: Dict[str, Any]) -> Tuple[Dict[str, str], Dict[str, str]]:
        if not self._players:
            fallback = {"id": "p-guest", "name": "The Spinner"}
            return fallback, {"id": "p-friend", "name": "Your Neighbor"}

        target_id = str(data.get("target_player_id", "")).strip()
        target_name = str(data.get("target_player_name", "")).strip().lower()

        p1: Optional[Dict[str, str]] = None
        if target_id:
            p1 = next((p for p in self._players if p["id"] == target_id), None)
        elif target_name:
            p1 = next((p for p in self._players if p["name"].lower() == target_name), None)

        if p1 is None:
            p1 = random.choice(self._players)

        others = [p for p in self._players if p["id"] != p1["id"]]
        p2 = random.choice(others) if others else p1
        return dict(p1), dict(p2)

    def _unluckiest_player(self) -> Optional[Dict[str, Any]]:
        if not self.player_stats:
            return None
        ranked = sorted(
            self.player_stats.items(),
            key=lambda kv: (kv[1]["drinks_taken"], kv[1]["max_drink_streak"]),
            reverse=True,
        )
        top_name, top_stats = ranked[0]
        if top_stats["drinks_taken"] <= 0:
            return None
        return {
            "name": top_name,
            "drinks_taken": top_stats["drinks_taken"],
            "max_drink_streak": top_stats["max_drink_streak"],
        }

    def get_state(self) -> Dict[str, Any]:
        return {
            "game_id": self.game_id,
            "name": self.name,
            "icon": self.icon,
            "description": self.description,
            "phase": self.phase,
            "spin_count": self.spin_count,
            "wheel_segments": [
                {
                    "index": idx,
                    "id": seg["id"],
                    "label": seg["label"],
                    "short_label": seg["short_label"],
                    "icon": seg["icon"],
                    "color": seg["color"],
                    "effect_type": seg["effect_type"],
                    "sips": seg["sips"],
                }
                for idx, seg in enumerate(ROULETTE_SEGMENTS)
            ],
            "last_spin": dict(self.last_spin) if self.last_spin else None,
            "hot_streak": {
                "wheel_drink_streak": self.wheel_drink_streak,
                "active_target": self.last_hit_player,
                "consecutive_hits": self.consecutive_player_hits,
                "unluckiest_player": self._unluckiest_player(),
                "callout": self.streak_callout,
            },
            "player_stats": {k: dict(v) for k, v in self.player_stats.items()},
            "history": list(self.history[:20]),
            "message": self.message,
            "available_actions": ["spin", "reset"],
        }

    def action(
        self,
        name: str,
        payload: Optional[Dict[str, Any]] = None,
        players: Optional[Sequence[Any]] = None,
    ) -> Dict[str, Any]:
        act = str(name or "").strip().lower()
        data = payload or {}
        self._sync_players(players)

        if act in ("reset", "start"):
            self.phase = "ready"
            self.spin_count = 0
            self.last_spin = None
            self.history = []
            self.player_stats = {}
            self.wheel_drink_streak = 0
            self.last_hit_player = None
            self.consecutive_player_hits = 0
            self.streak_callout = None
            self.message = "Wheel reset! Hit SPIN to unleash chaos."
            return self.get_state()

        if act == "spin":
            weights = [int(seg["weight"]) for seg in ROULETTE_SEGMENTS]
            winning_index = random.choices(range(len(ROULETTE_SEGMENTS)), weights=weights, k=1)[0]
            seg = ROULETTE_SEGMENTS[winning_index]
            p1, p2 = self._pick_targets(data)

            self.spin_count += 1
            self.phase = "spun"

            resolved_msg = (
                seg["description"]
                .replace("{player}", p1["name"])
                .replace("{player2}", p2["name"])
            )

            stats = self._ensure_stats(p1["name"])
            stats["spins"] += 1
            effect = seg["effect_type"]
            sips = int(seg["sips"])

            is_drink_hit = effect in ("self_drink", "duo_drink", "everyone")
            if effect == "safe":
                stats["safe_count"] += 1
                stats["current_drink_streak"] = 0
                self.wheel_drink_streak = 0
                self.last_hit_player = None
                self.consecutive_player_hits = 0
                self.streak_callout = None
            else:
                self.wheel_drink_streak += 1
                if is_drink_hit:
                    stats["drinks_taken"] += sips
                    stats["current_drink_streak"] += 1
                    stats["max_drink_streak"] = max(
                        stats["max_drink_streak"], stats["current_drink_streak"]
                    )
                    if effect == "duo_drink" and p2["name"] != p1["name"]:
                        p2_stats = self._ensure_stats(p2["name"])
                        p2_stats["drinks_taken"] += sips
                    if self.last_hit_player == p1["name"]:
                        self.consecutive_player_hits += 1
                    else:
                        self.last_hit_player = p1["name"]
                        self.consecutive_player_hits = 1
                elif effect in ("give_drinks", "water_and_give", "jackpot"):
                    stats["drinks_given"] += sips
                    stats["current_drink_streak"] = 0
                    self.last_hit_player = None
                    self.consecutive_player_hits = 0

                if stats["current_drink_streak"] >= 2:
                    self.streak_callout = (
                        f"🔥 CURSED STREAK! {p1['name']} has taken drinks "
                        f"{stats['current_drink_streak']} spins in a row!"
                    )
                elif self.wheel_drink_streak >= 4:
                    self.streak_callout = (
                        f"⚡ WHEEL ON FIRE! {self.wheel_drink_streak} chaos spins without a SAFE!"
                    )
                else:
                    self.streak_callout = None

            spin_record: Dict[str, Any] = {
                "spin_number": self.spin_count,
                "winning_index": winning_index,
                "segment_id": seg["id"],
                "label": seg["label"],
                "short_label": seg["short_label"],
                "icon": seg["icon"],
                "color": seg["color"],
                "effect_type": effect,
                "sips": sips,
                "target_player": p1,
                "secondary_player": p2 if "{player2}" in seg["description"] else None,
                "message": resolved_msg,
                "timestamp": time.time(),
            }
            self.last_spin = spin_record
            self.history.insert(0, spin_record)
            self.history = self.history[:20]
            self.message = f"{seg['icon']} {seg['label']} — {resolved_msg}"
            return self.get_state()

        raise ValueError(f"Unknown ChaosRoulette action: '{name}'.")


# ======================================================================
# Mini-Games Catalog & Helpers
# ======================================================================

MINI_GAMES_CATALOG: Dict[str, Dict[str, Any]] = {
    HigherOrLowerGame.game_id: {
        "id": HigherOrLowerGame.game_id,
        "name": HigherOrLowerGame.name,
        "icon": HigherOrLowerGame.icon,
        "description": HigherOrLowerGame.description,
        "factory": HigherOrLowerGame,
    },
    KingsCupGame.game_id: {
        "id": KingsCupGame.game_id,
        "name": KingsCupGame.name,
        "icon": KingsCupGame.icon,
        "description": KingsCupGame.description,
        "factory": KingsCupGame,
    },
    NeverHaveIEverGame.game_id: {
        "id": NeverHaveIEverGame.game_id,
        "name": NeverHaveIEverGame.name,
        "icon": NeverHaveIEverGame.icon,
        "description": NeverHaveIEverGame.description,
        "factory": NeverHaveIEverGame,
    },
    ChaosRouletteGame.game_id: {
        "id": ChaosRouletteGame.game_id,
        "name": ChaosRouletteGame.name,
        "icon": ChaosRouletteGame.icon,
        "description": ChaosRouletteGame.description,
        "factory": ChaosRouletteGame,
    },
}


def list_mini_games() -> List[Dict[str, str]]:
    """Return a JSON-serializable catalog list of all available mini-games."""
    return [
        {
            "id": meta["id"],
            "name": meta["name"],
            "icon": meta["icon"],
            "description": meta["description"],
        }
        for meta in MINI_GAMES_CATALOG.values()
    ]


def create_mini_game(game_id: str, **kwargs: Any) -> BaseMiniGame:
    """Instantiate a mini-game by its catalog ID."""
    meta = MINI_GAMES_CATALOG.get(game_id)
    if not meta:
        raise KeyError(f"Unknown mini-game id: '{game_id}'.")
    factory: Type[BaseMiniGame] = meta["factory"]
    return factory(**kwargs)
