import json
import os
import random
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from games import NON_CRINGE_EVENTS, UPGRADED_MOST_LIKELY_PROMPTS, create_mini_game, list_mini_games
from games.mini_games import build_standard_deck


DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
STATE_FILE = os.path.join(DATA_DIR, "state.json")

RETIRED_CRINGE_IDS = {
    "evt-dance-solo",
    "evt-dance-duel",
    "evt-vote-dance-off",
    "evt-copycat-vibe",
    "evt-air-instrument",
    "evt-lyric-belt",
    "evt-freeze-dance",
}

COLORS = [
    "BLACK",
    "WHITE",
    "BLUE",
    "RED",
    "GREEN",
    "GRAY",
    "JEANS",
    "SNEAKERS",
]

SOLO_CALLOUTS = [
    "Take a shot!",
    "Bottoms up — take a shot!",
    "Cheers — take a shot!",
    "Your turn! Take a shot!",
    "Shot time — drink up!",
    "The wheel has spoken — take a shot!",
    "Don't be shy — take a shot!",
]

MOST_LIKELY_PROMPTS = list(UPGRADED_MOST_LIKELY_PROMPTS)

DEFAULT_EVENTS: List[Dict[str, Any]] = [dict(e) for e in NON_CRINGE_EVENTS]

DEFAULT_SETTINGS: Dict[str, Any] = {
    "party_title": "SIP & CHAOS",
    "interval_mode": "fixed",  # "fixed" or "random"
    "interval_seconds": 180,  # 3 minutes default
    "interval_min_seconds": 120,  # 2 minutes
    "interval_max_seconds": 300,  # 5 minutes
    "display_duration_seconds": 15,  # seconds to show round before waiting screen (0 = keep until next)
    "vote_duration_seconds": 90,  # 1m 30s voting window
    "vote_result_seconds": 30,  # 30s verdict display so everyone sees the results
    "event_chance": 40,  # 0..100 percent
    "avoid_back_to_back": True,
    "show_countdown": True,
    "show_leaderboard": False,
    "sound_enabled": True,
    "auto_public_tunnel": True,
}


class DuplicateVoteError(Exception):
    def __init__(self, option_id: str, message: str = "You already voted in this round!"):
        super().__init__(message)
        self.option_id = option_id


class GameEngine:
    def __init__(
        self,
        on_change: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_vote_started: Optional[Callable[[], None]] = None,
        on_vote_ended: Optional[Callable[[], None]] = None,
    ):
        self._lock = threading.RLock()
        self._on_change = on_change
        self._on_vote_started = on_vote_started
        self._on_vote_ended = on_vote_ended
        self._stop_event = threading.Event()
        self._active_vote_tunnel_round_id: Optional[str] = None
        self._vote_timer_extended_round_id: Optional[str] = None
        self._bus_deck: List[Dict[str, Any]] = []

        self.status: str = "idle"  # "idle" | "running" | "paused"
        self.players: List[Dict[str, Any]] = []
        self.settings: Dict[str, Any] = dict(DEFAULT_SETTINGS)
        self.events: List[Dict[str, Any]] = [dict(e) for e in DEFAULT_EVENTS]
        self.current_round: Optional[Dict[str, Any]] = None
        self.active_curse: Optional[Dict[str, Any]] = None
        self.round_counter: int = 0
        self.last_solo_player_id: Optional[str] = None
        self.last_event_id: Optional[str] = None
        self.next_trigger_at: Optional[float] = None
        self.remaining_on_pause: Optional[float] = None
        self.history: List[Dict[str, Any]] = []
        self._votes_by_voter: Dict[str, str] = {}  # voter_id -> option_id for current round
        self._votes_by_fp: Dict[str, str] = {}  # ip+device fingerprint hash -> option_id for current round
        self._active_minigame: Any = None

        self._load_state()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load_state(self) -> None:
        os.makedirs(DATA_DIR, exist_ok=True)
        if not os.path.exists(STATE_FILE):
            self._save_state()
            return
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data.get("players"), list):
                self.players = data["players"]
            if isinstance(data.get("settings"), dict):
                merged = dict(DEFAULT_SETTINGS)
                merged.update(data["settings"])
                # Upgrade older 60s default to the new 90s voting window
                if data["settings"].get("vote_duration_seconds") == 60 and "vote_result_seconds" not in data["settings"]:
                    merged["vote_duration_seconds"] = 90
                self.settings = merged
            if isinstance(data.get("events"), list) and len(data["events"]) > 0:
                # Preserve enabled flags on kept built-ins, drop retired cringe built-ins,
                # keep user custom events, and add all new non-cringe built-in events
                default_map = {e["id"]: dict(e) for e in DEFAULT_EVENTS}
                saved_enabled = {e.get("id"): bool(e.get("enabled", True)) for e in data["events"]}
                custom_events = [e for e in data["events"] if not e.get("builtin", True)]

                refreshed: List[Dict[str, Any]] = []
                for evt in DEFAULT_EVENTS:
                    item = dict(evt)
                    if item["id"] in saved_enabled:
                        item["enabled"] = saved_enabled[item["id"]]
                    refreshed.append(item)
                for ce in custom_events:
                    if ce.get("id") not in default_map and ce.get("id") not in RETIRED_CRINGE_IDS:
                        refreshed.append(ce)
                self.events = refreshed
            if isinstance(data.get("history"), list):
                self.history = data["history"][:30]
            self.round_counter = int(data.get("round_counter", 0))
            self.active_curse = data.get("active_curse")
        except Exception as exc:
            print(f"[GameEngine] Warning: could not load state.json ({exc}), using defaults.")

    def _save_state(self) -> None:
        os.makedirs(DATA_DIR, exist_ok=True)
        payload = {
            "players": self.players,
            "settings": self.settings,
            "events": self.events,
            "history": self.history[:30],
            "round_counter": self.round_counter,
            "active_curse": self.active_curse,
        }
        tmp_path = f"{STATE_FILE}.{threading.get_ident()}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        for attempt in range(5):
            try:
                os.replace(tmp_path, STATE_FILE)
                return
            except PermissionError:
                if attempt == 4:
                    with open(STATE_FILE, "w", encoding="utf-8") as f:
                        json.dump(payload, f, indent=2, ensure_ascii=False)
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
                    return
                time.sleep(0.05)

    def _emit_change(self) -> None:
        if self._on_change:
            try:
                self._on_change(self.get_public_state())
            except Exception as exc:
                print(f"[GameEngine] Broadcast callback error: {exc}")

    # ------------------------------------------------------------------
    # Background Scheduler Loop
    # ------------------------------------------------------------------
    def _loop(self) -> None:
        while not self._stop_event.is_set():
            should_trigger = False
            should_close_vote = False
            should_timeout_bus = False
            should_end_vote_tunnel = False
            with self._lock:
                now = time.time()
                if (
                    self.current_round
                    and isinstance(self.current_round.get("vote"), dict)
                    and self.current_round["vote"].get("status") == "open"
                    and now >= float(self.current_round["vote"].get("closes_at", 0))
                ):
                    should_close_vote = True

                if (
                    self.current_round
                    and isinstance(self.current_round.get("bus"), dict)
                    and self.current_round["bus"].get("status") == "playing"
                    and self.current_round["bus"].get("ends_at") is not None
                    and now >= float(self.current_round["bus"]["ends_at"])
                ):
                    should_timeout_bus = True

                # Once a voting verdict or Bus ride finishes showing on TV, close the auto 4G/5G tunnel
                if self._active_vote_tunnel_round_id is not None:
                    r = self.current_round
                    if (
                        not r
                        or r.get("id") != self._active_vote_tunnel_round_id
                        or (
                            isinstance(r.get("vote"), dict)
                            and r["vote"].get("status") == "closed"
                            and r.get("display_until") is not None
                            and now >= float(r["display_until"])
                        )
                        or (
                            isinstance(r.get("bus"), dict)
                            and r["bus"].get("status") in ("escaped", "mercy_cap", "time_up")
                            and r.get("display_until") is not None
                            and now >= float(r["display_until"])
                        )
                    ):
                        self._active_vote_tunnel_round_id = None
                        should_end_vote_tunnel = True

                if (
                    self.status == "running"
                    and self._active_minigame is None
                    and self.next_trigger_at is not None
                    and now >= self.next_trigger_at
                ):
                    should_trigger = True

            if should_close_vote:
                try:
                    self.close_active_vote()
                except Exception as exc:
                    print(f"[GameEngine] Vote close error: {exc}")

            if should_timeout_bus:
                try:
                    self._timeout_active_bus()
                except Exception as exc:
                    print(f"[GameEngine] Bus timeout error: {exc}")

            if should_end_vote_tunnel and self._on_vote_ended:
                try:
                    self._on_vote_ended()
                except Exception as exc:
                    print(f"[GameEngine] Vote tunnel close error: {exc}")

            if should_trigger:
                try:
                    self.trigger_next_round()
                except Exception as exc:
                    print(f"[GameEngine] Trigger error: {exc}")

            time.sleep(0.25)

    def stop_engine(self) -> None:
        self._stop_event.set()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _active_players(self) -> List[Dict[str, Any]]:
        return [p for p in self.players if p.get("active", True)]

    def _compute_next_interval(self) -> float:
        mode = self.settings.get("interval_mode", "fixed")
        if mode == "random":
            lo = max(5, float(self.settings.get("interval_min_seconds", 120)))
            hi = max(lo, float(self.settings.get("interval_max_seconds", 300)))
            return random.uniform(lo, hi)
        return max(5, float(self.settings.get("interval_seconds", 180)))

    def _pick_player(
        self,
        exclude_ids: Optional[List[str]] = None,
        prefer_fair: bool = True,
    ) -> Optional[Dict[str, Any]]:
        pool = self._active_players()
        if not pool:
            return None
        exclude_set = set(exclude_ids or [])
        filtered = [p for p in pool if p["id"] not in exclude_set]
        if filtered:
            pool = filtered
        if prefer_fair and self.settings.get("avoid_back_to_back", True) and len(pool) > 1:
            not_last = [p for p in pool if p["id"] != self.last_solo_player_id]
            if not_last:
                pool = not_last
        return random.choice(pool)

    def _pick_event(self, force_event_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if force_event_id:
            for e in self.events:
                if e["id"] == force_event_id:
                    return e
            return None
        enabled = [e for e in self.events if e.get("enabled", True)]
        if not enabled:
            return None
        if len(enabled) > 1 and self.last_event_id:
            not_last = [e for e in enabled if e["id"] != self.last_event_id]
            if not_last:
                enabled = not_last
        return random.choice(enabled)

    # ------------------------------------------------------------------
    # State Read
    # ------------------------------------------------------------------
    def get_public_state(self) -> Dict[str, Any]:
        with self._lock:
            now = time.time()
            remaining = None
            if self.status == "running" and self.next_trigger_at is not None:
                remaining = max(0.0, self.next_trigger_at - now)
            elif self.status == "paused" and self.remaining_on_pause is not None:
                remaining = max(0.0, self.remaining_on_pause)

            return {
                "server_time": now,
                "status": self.status,
                "players": [dict(p) for p in self.players],
                "active_player_count": len(self._active_players()),
                "settings": dict(self.settings),
                "events": [dict(e) for e in self.events],
                "current_round": dict(self.current_round) if self.current_round else None,
                "active_curse": dict(self.active_curse) if self.active_curse else None,
                "round_counter": self.round_counter,
                "next_trigger_at": self.next_trigger_at,
                "remaining_seconds": remaining,
                "history": list(self.history[:25]),
                "mini_games_catalog": list_mini_games(),
                "active_minigame": self._active_minigame.get_state() if self._active_minigame else None,
            }

    # ------------------------------------------------------------------
    # Game Controls
    # ------------------------------------------------------------------
    def start_game(self, immediate: bool = True) -> Dict[str, Any]:
        started_vote = False
        ended_vote = False
        with self._lock:
            if len(self._active_players()) == 0:
                raise ValueError("Add at least one active player before starting the game.")
            self.status = "running"
            self.remaining_on_pause = None
            if immediate:
                started_vote, ended_vote = self._execute_round_locked()
            else:
                self.next_trigger_at = time.time() + self._compute_next_interval()
            self._save_state()
        self._notify_vote_lifecycle(started_vote, ended_vote)
        self._emit_change()
        return self.get_public_state()

    def pause_game(self) -> Dict[str, Any]:
        with self._lock:
            if self.status != "running":
                return self.get_public_state()
            now = time.time()
            self.remaining_on_pause = (
                max(1.0, self.next_trigger_at - now) if self.next_trigger_at else self._compute_next_interval()
            )
            self.next_trigger_at = None
            self.status = "paused"
        self._emit_change()
        return self.get_public_state()

    def resume_game(self) -> Dict[str, Any]:
        with self._lock:
            if self.status != "paused":
                return self.get_public_state()
            if len(self._active_players()) == 0:
                raise ValueError("Add at least one active player before resuming.")
            rem = self.remaining_on_pause if self.remaining_on_pause is not None else self._compute_next_interval()
            self.next_trigger_at = time.time() + max(1.0, rem)
            self.remaining_on_pause = None
            self.status = "running"
        self._emit_change()
        return self.get_public_state()

    def stop_game(self) -> Dict[str, Any]:
        had_vote_tunnel = False
        with self._lock:
            self.status = "idle"
            self.next_trigger_at = None
            self.remaining_on_pause = None
            self.current_round = None
            self.active_curse = None
            if self._active_vote_tunnel_round_id is not None:
                self._active_vote_tunnel_round_id = None
                had_vote_tunnel = True
            self._save_state()
        if had_vote_tunnel and self._on_vote_ended:
            self._on_vote_ended()
        self._emit_change()
        return self.get_public_state()

    def reset_stats(self) -> Dict[str, Any]:
        with self._lock:
            for p in self.players:
                p["drinks"] = 0
            self.history = []
            self.round_counter = 0
            self.current_round = None
            self.active_curse = None
            self.last_solo_player_id = None
            self.last_event_id = None
            if self.status == "running":
                self.next_trigger_at = time.time() + self._compute_next_interval()
            self._save_state()
        self._emit_change()
        return self.get_public_state()

    def trigger_next_round(
        self,
        force_type: Optional[str] = None,
        force_player_id: Optional[str] = None,
        force_event_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        started_vote = False
        ended_vote = False
        with self._lock:
            if len(self._active_players()) == 0:
                raise ValueError("No active players available.")
            if self.status == "idle":
                self.status = "running"
            started_vote, ended_vote = self._execute_round_locked(
                force_type=force_type,
                force_player_id=force_player_id,
                force_event_id=force_event_id,
            )
            self._save_state()
        self._notify_vote_lifecycle(started_vote, ended_vote)
        self._emit_change()
        return self.get_public_state()

    def _notify_vote_lifecycle(self, started_vote: bool, ended_vote: bool) -> None:
        if ended_vote and not started_vote and self._on_vote_ended:
            try:
                self._on_vote_ended()
            except Exception as exc:
                print(f"[GameEngine] on_vote_ended error: {exc}")
        if started_vote and self._on_vote_started:
            try:
                self._on_vote_started()
            except Exception as exc:
                print(f"[GameEngine] on_vote_started error: {exc}")

    def extend_active_vote_on_tunnel_ready(self) -> None:
        """Give guests the full vote or Bus window once the auto-started 4G/5G tunnel finishes connecting."""
        changed = False
        with self._lock:
            now = time.time()
            r = self.current_round
            if (
                r
                and isinstance(r.get("vote"), dict)
                and r["vote"].get("status") == "open"
                and self._vote_timer_extended_round_id != r.get("id")
            ):
                dur = int(r["vote"].get("duration_seconds", 90))
                res_dur = max(5, int(self.settings.get("vote_result_seconds", 30)))
                old_close = float(r["vote"].get("closes_at", now))
                new_close = now + dur
                delta = max(0.0, new_close - old_close)
                r["vote"]["closes_at"] = new_close
                r["display_until"] = new_close + res_dur
                if self.next_trigger_at is not None and delta > 0:
                    self.next_trigger_at += delta
                self._vote_timer_extended_round_id = r.get("id")
                changed = True
            elif (
                r
                and isinstance(r.get("bus"), dict)
                and r["bus"].get("status") == "playing"
                and self._vote_timer_extended_round_id != r.get("id")
            ):
                r["bus"]["ends_at"] = now + float(r["bus"].get("max_seconds", 180))
                self._vote_timer_extended_round_id = r.get("id")
                changed = True
            elif self._active_minigame and getattr(self._active_minigame, "game_id", None) == "higher_or_lower":
                if getattr(self._active_minigame, "phase", None) == "playing":
                    self._active_minigame.ends_at = now + float(getattr(self._active_minigame, "max_seconds", 180))
                    changed = True
        if changed:
            self._emit_change()

    def _execute_round_locked(
        self,
        force_type: Optional[str] = None,
        force_player_id: Optional[str] = None,
        force_event_id: Optional[str] = None,
    ) -> tuple:
        now = time.time()
        self.round_counter += 1

        # Decide whether this round is a random event or solo player drink
        enabled_events = [e for e in self.events if e.get("enabled", True)]
        if force_event_id:
            is_event = True
        elif force_type == "event":
            is_event = len(enabled_events) > 0
        elif force_type == "player":
            is_event = False
        else:
            chance = max(0, min(100, int(self.settings.get("event_chance", 40))))
            is_event = len(enabled_events) > 0 and (random.randint(1, 100) <= chance)

        forced_player = None
        if force_player_id:
            for p in self.players:
                if p["id"] == force_player_id:
                    forced_player = p
                    break

        if is_event:
            evt = self._pick_event(force_event_id=force_event_id)
            if not evt:
                is_event = False

        if is_event and evt:
            p1 = forced_player or self._pick_player(prefer_fair=True)
            p2 = self._pick_player(exclude_ids=[p1["id"]] if p1 else [], prefer_fair=False)
            if not p2:
                p2 = p1

            p1_name = p1["name"] if p1 else "Someone"
            p2_name = p2["name"] if p2 else "Someone"
            color = random.choice(COLORS)
            prompt = random.choice(MOST_LIKELY_PROMPTS)

            desc_template = evt.get("description", "")
            resolved_msg = (
                desc_template.replace("{player}", p1_name)
                .replace("{player2}", p2_name)
                .replace("{color}", color)
                .replace("{prompt}", prompt)
            )

            vote_mode = evt.get("vote_mode")
            bus_mode = bool(evt.get("bus_mode"))
            targets: List[str] = []
            if not vote_mode and not bus_mode:
                if "{player}" in desc_template and p1:
                    targets.append(p1_name)
                    p1["drinks"] = int(p1.get("drinks", 0)) + 1
                    self.last_solo_player_id = p1["id"]
                if "{player2}" in desc_template and p2 and p2_name not in targets:
                    targets.append(p2_name)
                    p2["drinks"] = int(p2.get("drinks", 0)) + 1
            else:
                if "{player}" in desc_template and p1:
                    targets.append(p1_name)
                if "{player2}" in desc_template and p2 and p2_name not in targets:
                    targets.append(p2_name)
                if bus_mode and p1:
                    self.last_solo_player_id = p1["id"]

            # For social "everybody drinks" / beat-drop social, bump everyone's counter by 1
            if evt["id"] in ("evt-everyone", "evt-beat-drop"):
                for p in self._active_players():
                    p["drinks"] = int(p.get("drinks", 0)) + 1

            prep_sec = max(0, int(evt.get("prep_seconds", 0)))
            action_sec = max(0, int(evt.get("action_seconds", 0)))
            action_start_at = (now + prep_sec) if action_sec > 0 else None
            action_end_at = (now + prep_sec + action_sec) if action_sec > 0 else None

            vote_obj = None
            vote_sec = 0
            self._votes_by_voter = {}
            self._votes_by_fp = {}
            if vote_mode:
                vote_sec = max(15, int(self.settings.get("vote_duration_seconds", 90)))
                options: List[Dict[str, Any]] = []
                if vote_mode == "players":
                    for ap in self._active_players():
                        options.append({"id": ap["id"], "label": ap["name"], "player_id": ap["id"]})
                elif vote_mode == "duel":
                    if p1:
                        options.append({"id": p1["id"], "label": p1["name"], "player_id": p1["id"]})
                    if p2 and (not p1 or p2["id"] != p1["id"]):
                        options.append({"id": p2["id"], "label": p2["name"], "player_id": p2["id"]})
                else:
                    raw_opts = evt.get("vote_options") or ["🔥 YES", "👎 NO"]
                    for idx, label in enumerate(raw_opts):
                        options.append({"id": f"opt-{idx}", "label": str(label), "player_id": None})

                vote_obj = {
                    "status": "open",
                    "mode": vote_mode,
                    "verdict_type": evt.get("verdict_type", "most_votes_drinks"),
                    "dj_player_id": p1["id"] if p1 else None,
                    "dj_player_name": p1_name,
                    "options": options,
                    "counts": {opt["id"]: 0 for opt in options},
                    "total_votes": 0,
                    "duration_seconds": vote_sec,
                    "opened_at": now,
                    "closes_at": now + vote_sec,
                    "winners": [],
                    "result_text": None,
                }

            bus_obj = None
            if bus_mode:
                self._bus_deck = build_standard_deck(shuffle=True)
                first_card = self._bus_deck.pop()
                target_n = max(3, int(evt.get("bus_target", 5)))
                bus_obj = {
                    "status": "playing",  # "playing" | "escaped" | "mercy_cap" | "time_up"
                    "player_id": p1["id"] if p1 else None,
                    "player_name": p1_name,
                    "target": target_n,
                    "max_sips": 30,
                    "max_seconds": 180,
                    "opened_at": now,
                    "ends_at": now + 180.0,
                    "streak": 0,
                    "wrong_guesses": 0,
                    "next_miss_sips": 1,
                    "last_penalty_sips": 0,
                    "sips": 0,
                    "current_card": first_card,
                    "previous_card": None,
                    "cards_remaining": len(self._bus_deck),
                    "last_outcome": None,  # "correct" | "wrong" | "tie" | "escaped" | "mercy_cap" | "time_up"
                    "last_guess": None,
                    "status_text": f"Scan the QR on your phone & guess HIGHER or LOWER! Hit {target_n} in a row to escape (stops at 30 sips or 3 min)!",
                    "trail": [first_card],
                }

            round_obj = {
                "id": str(uuid.uuid4()),
                "round_number": self.round_counter,
                "type": "event",
                "event_id": evt["id"],
                "title": evt.get("title", "RANDOM EVENT"),
                "headline": evt.get("title", "RANDOM EVENT"),
                "subtitle": (
                    f"{p1_name} IS ON THE BUS!"
                    if bus_obj
                    else (
                        "VOTE ON YOUR PHONE!"
                        if vote_obj
                        else (p1_name if "{player}" in desc_template else "EVERYONE PAY ATTENTION")
                    )
                ),
                "message": resolved_msg,
                "category": evt.get("category", "chaos"),
                "icon": evt.get("icon", "🎲"),
                "target_players": targets,
                "triggered_at": now,
                "prep_seconds": prep_sec,
                "action_seconds": action_sec,
                "action_start_at": action_start_at,
                "action_end_at": action_end_at,
                "vote": vote_obj,
                "bus": bus_obj,
            }

            if evt.get("category") == "curse":
                self.active_curse = {
                    "title": evt.get("title", "ACTIVE CURSE"),
                    "icon": evt.get("icon", "🪞"),
                    "message": resolved_msg,
                    "set_at": now,
                }

            self.last_event_id = evt["id"]
            self.current_round = round_obj
        else:
            player = forced_player or self._pick_player(prefer_fair=True)
            assert player is not None
            player["drinks"] = int(player.get("drinks", 0)) + 1
            self.last_solo_player_id = player["id"]

            callout = random.choice(SOLO_CALLOUTS)
            round_obj = {
                "id": str(uuid.uuid4()),
                "round_number": self.round_counter,
                "type": "player",
                "event_id": None,
                "title": "TIME TO DRINK",
                "headline": player["name"],
                "subtitle": f"Drink #{player['drinks']} tonight",
                "message": callout,
                "category": "solo",
                "icon": "🍺",
                "target_players": [player["name"]],
                "triggered_at": now,
                "prep_seconds": 0,
                "action_seconds": 0,
                "action_start_at": None,
                "action_end_at": None,
            }
            self.current_round = round_obj

        self.history.insert(0, dict(self.current_round))
        self.history = self.history[:30]

        if self.status == "running":
            interval = self._compute_next_interval()
            extra = 0
            if self.current_round:
                extra = self.current_round.get("prep_seconds", 0) + self.current_round.get("action_seconds", 0)
                if isinstance(self.current_round.get("vote"), dict):
                    res_dur = max(5, int(self.settings.get("vote_result_seconds", 30)))
                    extra += int(self.current_round["vote"].get("duration_seconds", 90)) + res_dur
            if self.current_round and isinstance(self.current_round.get("bus"), dict):
                # Pause auto-advance while someone is actively riding The Bus!
                self.next_trigger_at = None
            else:
                self.next_trigger_at = now + interval + extra
        else:
            interval = self._compute_next_interval()

        # Compute when the TV should transition from the event card to the Waiting Screen
        if self.current_round:
            vote_data = self.current_round.get("vote")
            bus_data = self.current_round.get("bus")
            action_end = self.current_round.get("action_end_at")
            disp_sec = int(self.settings.get("display_duration_seconds", 15))
            if isinstance(bus_data, dict):
                # Stays on screen until player hits 5 in a row (or host finishes)
                self.current_round["display_until"] = None
            elif isinstance(vote_data, dict):
                # Keep visible during voting + 30s verdict reveal (updated on vote close too)
                res_dur = max(5, int(self.settings.get("vote_result_seconds", 30)))
                self.current_round["display_until"] = vote_data["closes_at"] + res_dur
            elif action_end is not None:
                # Timed action challenge: linger briefly on "TIME'S UP! DRINK!" then switch to waiting
                linger = min(5.0, max(2.5, interval * 0.4))
                self.current_round["display_until"] = action_end + linger
            elif disp_sec > 0:
                dur = min(float(disp_sec), max(4.0, interval * 0.65))
                self.current_round["display_until"] = now + dur
            else:
                self.current_round["display_until"] = None

        # Keep history synced with the finalized round object
        if self.history and self.current_round:
            self.history[0] = dict(self.current_round)

        started_vote = False
        ended_vote = False
        needs_public_phone = bool(
            self.current_round
            and (isinstance(self.current_round.get("vote"), dict) or isinstance(self.current_round.get("bus"), dict))
        )
        if needs_public_phone and self.settings.get("auto_public_tunnel", True):
            self._active_vote_tunnel_round_id = self.current_round["id"]
            self._vote_timer_extended_round_id = None
            started_vote = True
        elif self._active_vote_tunnel_round_id is not None:
            self._active_vote_tunnel_round_id = None
            ended_vote = True
        return (started_vote, ended_vote)

    # ------------------------------------------------------------------
    # Players CRUD
    # ------------------------------------------------------------------
    def add_player(self, name: str) -> Dict[str, Any]:
        clean = " ".join(name.strip().split())
        if not clean:
            raise ValueError("Player name cannot be empty.")
        if len(clean) > 40:
            raise ValueError("Player name must be 40 characters or fewer.")
        with self._lock:
            if any(p["name"].lower() == clean.lower() for p in self.players):
                raise ValueError(f"'{clean}' is already in the player list.")
            player = {
                "id": "p-" + uuid.uuid4().hex[:8],
                "name": clean,
                "active": True,
                "drinks": 0,
            }
            self.players.append(player)
            self._save_state()
        self._emit_change()
        return player

    def add_players_bulk(self, names: List[str]) -> List[Dict[str, Any]]:
        added = []
        with self._lock:
            existing = {p["name"].lower() for p in self.players}
            for raw in names:
                clean = " ".join(raw.strip().split())
                if not clean or len(clean) > 40:
                    continue
                if clean.lower() in existing:
                    continue
                player = {
                    "id": "p-" + uuid.uuid4().hex[:8],
                    "name": clean,
                    "active": True,
                    "drinks": 0,
                }
                self.players.append(player)
                existing.add(clean.lower())
                added.append(player)
            if added:
                self._save_state()
        if added:
            self._emit_change()
        return added

    def update_player(self, player_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            target = next((p for p in self.players if p["id"] == player_id), None)
            if not target:
                raise KeyError("Player not found.")
            if "name" in updates:
                clean = " ".join(str(updates["name"]).strip().split())
                if not clean:
                    raise ValueError("Player name cannot be empty.")
                if any(p["id"] != player_id and p["name"].lower() == clean.lower() for p in self.players):
                    raise ValueError(f"'{clean}' is already in the list.")
                target["name"] = clean
            if "active" in updates:
                target["active"] = bool(updates["active"])
            if "drinks" in updates:
                target["drinks"] = max(0, int(updates["drinks"]))
            self._save_state()
            result = dict(target)
        self._emit_change()
        return result

    def delete_player(self, player_id: str) -> None:
        with self._lock:
            before = len(self.players)
            self.players = [p for p in self.players if p["id"] != player_id]
            if len(self.players) == before:
                raise KeyError("Player not found.")
            if len(self._active_players()) == 0 and self.status == "running":
                self.status = "paused"
                self.next_trigger_at = None
            self._save_state()
        self._emit_change()

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def update_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            s = self.settings
            if "party_title" in updates:
                title = str(updates["party_title"]).strip()[:48]
                s["party_title"] = title or "SIP & CHAOS"
            if "interval_mode" in updates and updates["interval_mode"] in ("fixed", "random"):
                s["interval_mode"] = updates["interval_mode"]
            if "interval_seconds" in updates:
                s["interval_seconds"] = max(5, min(3600, int(updates["interval_seconds"])))
            if "interval_min_seconds" in updates:
                s["interval_min_seconds"] = max(5, min(3600, int(updates["interval_min_seconds"])))
            if "interval_max_seconds" in updates:
                s["interval_max_seconds"] = max(5, min(3600, int(updates["interval_max_seconds"])))
            if s["interval_max_seconds"] < s["interval_min_seconds"]:
                s["interval_max_seconds"] = s["interval_min_seconds"]
            if "display_duration_seconds" in updates:
                s["display_duration_seconds"] = max(0, min(300, int(updates["display_duration_seconds"])))
            if "vote_duration_seconds" in updates:
                s["vote_duration_seconds"] = max(15, min(300, int(updates["vote_duration_seconds"])))
            if "vote_result_seconds" in updates:
                s["vote_result_seconds"] = max(5, min(120, int(updates["vote_result_seconds"])))
            if "event_chance" in updates:
                s["event_chance"] = max(0, min(100, int(updates["event_chance"])))
            if "avoid_back_to_back" in updates:
                s["avoid_back_to_back"] = bool(updates["avoid_back_to_back"])
            if "show_countdown" in updates:
                s["show_countdown"] = bool(updates["show_countdown"])
            if "show_leaderboard" in updates:
                s["show_leaderboard"] = bool(updates["show_leaderboard"])
            if "sound_enabled" in updates:
                s["sound_enabled"] = bool(updates["sound_enabled"])
            if "auto_public_tunnel" in updates:
                s["auto_public_tunnel"] = bool(updates["auto_public_tunnel"])

            # If running and interval was shortened below remaining time, reschedule smoothly
            if self.status == "running" and self.next_trigger_at is not None:
                now = time.time()
                max_expected = (
                    s["interval_max_seconds"]
                    if s["interval_mode"] == "random"
                    else s["interval_seconds"]
                )
                if (self.next_trigger_at - now) > max_expected + 2:
                    self.next_trigger_at = now + self._compute_next_interval()

            self._save_state()
            result = dict(s)
        self._emit_change()
        return result

    # ------------------------------------------------------------------
    # Events CRUD
    # ------------------------------------------------------------------
    def add_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        title = str(payload.get("title", "")).strip()
        desc = str(payload.get("description", "")).strip()
        if not title or not desc:
            raise ValueError("Event title and description are required.")
        category = str(payload.get("category", "chaos"))
        if category not in ("music", "vote", "bus", "action", "social", "duel", "curse", "chaos"):
            category = "chaos"
        icon = str(payload.get("icon", "🎲")).strip()[:4] or "🎲"
        prep_sec = max(0, min(15, int(payload.get("prep_seconds", 0))))
        action_sec = max(0, min(60, int(payload.get("action_seconds", 0))))

        evt = {
            "id": "evt-" + uuid.uuid4().hex[:8],
            "title": title[:60],
            "category": category,
            "icon": icon,
            "description": desc[:240],
            "enabled": True,
            "builtin": False,
            "prep_seconds": prep_sec,
            "action_seconds": action_sec,
        }
        with self._lock:
            self.events.append(evt)
            self._save_state()
        self._emit_change()
        return evt

    def update_event(self, event_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            target = next((e for e in self.events if e["id"] == event_id), None)
            if not target:
                raise KeyError("Event not found.")
            if "enabled" in updates:
                target["enabled"] = bool(updates["enabled"])
            if "title" in updates and str(updates["title"]).strip():
                target["title"] = str(updates["title"]).strip()[:60]
            if "description" in updates and str(updates["description"]).strip():
                target["description"] = str(updates["description"]).strip()[:240]
            if "category" in updates and updates["category"] in ("music", "vote", "bus", "action", "social", "duel", "curse", "chaos"):
                target["category"] = updates["category"]
            if "icon" in updates and str(updates["icon"]).strip():
                target["icon"] = str(updates["icon"]).strip()[:4]
            if "prep_seconds" in updates:
                target["prep_seconds"] = max(0, min(15, int(updates["prep_seconds"])))
            if "action_seconds" in updates:
                target["action_seconds"] = max(0, min(60, int(updates["action_seconds"])))
            self._save_state()
            result = dict(target)
        self._emit_change()
        return result

    def delete_event(self, event_id: str) -> None:
        with self._lock:
            target = next((e for e in self.events if e["id"] == event_id), None)
            if not target:
                raise KeyError("Event not found.")
            if target.get("builtin"):
                raise ValueError("Built-in events cannot be deleted — disable them instead.")
            self.events = [e for e in self.events if e["id"] != event_id]
            self._save_state()
        self._emit_change()

    def clear_curse(self) -> Dict[str, Any]:
        with self._lock:
            self.active_curse = None
            self._save_state()
        self._emit_change()
        return self.get_public_state()

    def finish_current_round(self) -> Dict[str, Any]:
        """Immediately transition TV display from current round to the waiting screen."""
        had_vote_tunnel = False
        with self._lock:
            if self.current_round is not None:
                now = time.time()
                if isinstance(self.current_round.get("vote"), dict) and self.current_round["vote"].get("status") == "open":
                    self._close_vote_locked(now)
                self.current_round["display_until"] = now
                if self.current_round.get("action_end_at") and self.current_round["action_end_at"] > now:
                    self.current_round["action_end_at"] = now
                if self._active_vote_tunnel_round_id is not None:
                    self._active_vote_tunnel_round_id = None
                    had_vote_tunnel = True
                if self.status == "running" and self.next_trigger_at is None:
                    self.next_trigger_at = now + self._compute_next_interval()
                self._save_state()
        if had_vote_tunnel and self._on_vote_ended:
            self._on_vote_ended()
        self._emit_change()
        return self.get_public_state()

    # ------------------------------------------------------------------
    # Live Crowd Voting
    # ------------------------------------------------------------------
    def get_voter_choice(self, voter_id: str, fp_hash: str) -> Optional[str]:
        with self._lock:
            if not self.current_round or not isinstance(self.current_round.get("vote"), dict):
                return None
            if voter_id and voter_id in self._votes_by_voter:
                return self._votes_by_voter[voter_id]
            if fp_hash and fp_hash in self._votes_by_fp:
                return self._votes_by_fp[fp_hash]
            return None

    def cast_vote(self, voter_id: str, fp_hash: str, option_id: str) -> Dict[str, Any]:
        clean_voter = str(voter_id or "").strip()[:64]
        clean_fp = str(fp_hash or "").strip()[:64]
        if not clean_voter and not clean_fp:
            raise ValueError("Missing voter identity.")
        with self._lock:
            if not self.current_round or not isinstance(self.current_round.get("vote"), dict):
                raise ValueError("There is no active vote right now.")
            vote = self.current_round["vote"]
            if vote.get("status") != "open":
                raise ValueError("Voting is already closed for this round.")
            if option_id not in vote["counts"]:
                raise ValueError("Invalid vote option.")

            # Enforce strict 1 vote per person per round (by voter ID OR IP+device fingerprint)
            if clean_voter and clean_voter in self._votes_by_voter:
                raise DuplicateVoteError(self._votes_by_voter[clean_voter])
            if clean_fp and clean_fp in self._votes_by_fp:
                raise DuplicateVoteError(self._votes_by_fp[clean_fp])

            if clean_voter:
                self._votes_by_voter[clean_voter] = option_id
            if clean_fp:
                self._votes_by_fp[clean_fp] = option_id
            vote["counts"][option_id] = vote["counts"].get(option_id, 0) + 1
            vote["total_votes"] = sum(vote["counts"].values())
        self._emit_change()
        return self.get_public_state()

    def close_active_vote(self) -> Dict[str, Any]:
        changed = False
        with self._lock:
            if (
                self.current_round
                and isinstance(self.current_round.get("vote"), dict)
                and self.current_round["vote"].get("status") == "open"
            ):
                self._close_vote_locked(time.time())
                self._save_state()
                changed = True
        if changed:
            self._emit_change()
        return self.get_public_state()

    def _close_vote_locked(self, now: float) -> None:
        assert self.current_round is not None
        vote = self.current_round["vote"]
        vote["status"] = "closed"
        vote["closed_at"] = now

        options = vote.get("options", [])
        counts = vote.get("counts", {})
        total = sum(counts.values())
        vote["total_votes"] = total
        verdict_type = vote.get("verdict_type", "most_votes_drinks")

        if total == 0:
            vote["winners"] = []
            vote["result_text"] = "No votes cast — EVERYBODY takes a shot!"
            for p in self._active_players():
                p["drinks"] = int(p.get("drinks", 0)) + 1
        elif verdict_type == "track_verdict":
            c0 = counts.get("opt-0", 0)
            c1 = counts.get("opt-1", 0)
            dj_name = vote.get("dj_player_name", "The DJ")
            dj_id = vote.get("dj_player_id")
            if c1 > c0:
                vote["winners"] = [options[1]["label"]]
                vote["result_text"] = f"⏭️ SKIP IT WINS! {dj_name} takes 2 shots — pass the AUX!"
                for p in self.players:
                    if p["id"] == dj_id:
                        p["drinks"] = int(p.get("drinks", 0)) + 2
            elif c0 > c1:
                vote["winners"] = [options[0]["label"]]
                vote["result_text"] = f"🔥 CERTIFIED BANGER! {dj_name} is safe — everyone else takes a shot!"
                for p in self._active_players():
                    if p["id"] != dj_id:
                        p["drinks"] = int(p.get("drinks", 0)) + 1
            else:
                vote["winners"] = [o["label"] for o in options]
                vote["result_text"] = "⚖️ SPLIT CROWD! Everybody takes a shot!"
        elif verdict_type == "least_votes_drinks" and len(options) >= 2:
            max_c = max(counts.values())
            min_c = min(counts.values())
            winners = [o for o in options if counts.get(o["id"], 0) == max_c]
            losers = [o for o in options if counts.get(o["id"], 0) == min_c]
            vote["winners"] = [w["label"] for w in winners]
            if max_c == min_c:
                names = " & ".join(o["label"] for o in options)
                vote["result_text"] = f"⚖️ IT'S A TIE! {names} BOTH take a shot!"
                for o in options:
                    self._bump_player_drink(o.get("player_id"))
            else:
                win_names = " & ".join(w["label"] for w in winners)
                lose_names = " & ".join(l["label"] for l in losers)
                vote["result_text"] = f"🏆 {win_names} WINS! {lose_names} takes 2 shots!"
                for l in losers:
                    self._bump_player_drink(l.get("player_id"), amount=2)
        elif verdict_type == "mercy_or_chaos":
            c0 = counts.get("opt-0", 0)
            c1 = counts.get("opt-1", 0)
            target_name = vote.get("dj_player_name", "Someone")
            target_id = vote.get("dj_player_id")
            if c1 > c0:
                vote["winners"] = [options[1]["label"]]
                vote["result_text"] = "😈 CHAOS WINS! THE ENTIRE ROOM TAKES 2 SHOTS!"
                for p in self._active_players():
                    p["drinks"] = int(p.get("drinks", 0)) + 2
            elif c0 > c1:
                vote["winners"] = [options[0]["label"]]
                vote["result_text"] = f"😇 MERCY WINS! Only {target_name} takes 1 shot!"
                self._bump_player_drink(target_id, amount=1)
            else:
                vote["winners"] = [o["label"] for o in options]
                vote["result_text"] = f"⚖️ SPLIT VOTE! {target_name} takes 2 shots and everyone else takes 1!"
                for p in self._active_players():
                    p["drinks"] = int(p.get("drinks", 0)) + (2 if p["id"] == target_id else 1)
        elif verdict_type == "most_votes_one_shot":
            max_c = max(counts.values())
            top = [o for o in options if counts.get(o["id"], 0) == max_c]
            vote["winners"] = [o["label"] for o in top]
            names = " & ".join(o["label"] for o in top)
            if len(top) == 1:
                vote["result_text"] = f"🥃 THE ROOM PICKED {names} TO DRINK THE MOST TONIGHT — TAKE 1 SHOT!"
            else:
                vote["result_text"] = f"🥃 TIE BETWEEN {names} — BOTH TAKE 1 SHOT!"
            for o in top:
                self._bump_player_drink(o.get("player_id"), amount=1)
        elif verdict_type == "shots_per_vote":
            max_c = max(counts.values())
            top = [o for o in options if counts.get(o["id"], 0) == max_c]
            vote["winners"] = [o["label"] for o in top]
            names = " & ".join(o["label"] for o in top)
            shot_word = "SHOT" if max_c == 1 else "SHOTS"
            if len(top) == 1:
                vote["result_text"] = f"🗳️ {names} GOT {max_c} {'VOTE' if max_c == 1 else 'VOTES'} — TAKE {max_c} {shot_word}!"
            else:
                vote["result_text"] = f"🗳️ TIE: {names} ({max_c} VOTES EACH) — TAKE {max_c} {shot_word} EACH!"
            for o in top:
                self._bump_player_drink(o.get("player_id"), amount=max_c)
        else:
            max_c = max(counts.values())
            top = [o for o in options if counts.get(o["id"], 0) == max_c]
            vote["winners"] = [o["label"] for o in top]
            names = " & ".join(o["label"] for o in top)
            if len(top) == 1:
                vote["result_text"] = f"🗳️ THE CROWD CHOSE {names}! Take 2 shots!"
            else:
                vote["result_text"] = f"🗳️ TIE BETWEEN {names}! Take 2 shots!"
            for o in top:
                self._bump_player_drink(o.get("player_id"), amount=2)

        # Show the verdict clearly on TV for 30s (configurable) before going to Waiting Screen
        res_dur = max(5, int(self.settings.get("vote_result_seconds", 30)))
        self.current_round["display_until"] = now + res_dur
        if self.history and self.history[0].get("id") == self.current_round.get("id"):
            self.history[0] = dict(self.current_round)

    # ------------------------------------------------------------------
    # The Bus (Live Phone Higher/Lower Controller — Works for Event & Mini-Game)
    # ------------------------------------------------------------------
    def bus_guess(self, choice: str) -> Dict[str, Any]:
        clean = str(choice or "").strip().lower()
        if clean == "equal":
            clean = "same"
        if clean not in ("higher", "lower", "same"):
            raise ValueError("Choice must be 'higher', 'lower', or 'equal'.")

        with self._lock:
            # Case 1: Active standalone mini-game "The Bus" (higher_or_lower)
            if self._active_minigame and getattr(self._active_minigame, "game_id", None) == "higher_or_lower":
                players = self._active_players()
                self._active_minigame.action("guess", {"choice": clean}, players)
                self._save_state()
            elif self.current_round and isinstance(self.current_round.get("bus"), dict):
                # Case 2: Random Event "GET ON THE BUS!"
                bus = self.current_round["bus"]
                if bus.get("status") != "playing":
                    raise ValueError("Player already finished The Bus!")
                if not self._bus_deck:
                    self._bus_deck = build_standard_deck(shuffle=True)

                old_card = bus["current_card"]
                new_card = self._bus_deck.pop()
                old_val = int(old_card["value"])
                new_val = int(new_card["value"])
                target_n = int(bus.get("target", 5))
                p_name = bus.get("player_name", "Player")

                bus["previous_card"] = old_card
                bus["current_card"] = new_card
                bus["last_guess"] = "equal" if clean == "same" else clean
                bus["cards_remaining"] = len(self._bus_deck)
                bus["last_penalty_sips"] = 0

                now = time.time()
                is_correct = (
                    (clean == "higher" and new_val > old_val)
                    or (clean == "lower" and new_val < old_val)
                    or (clean == "same" and new_val == old_val)
                )

                if is_correct:
                    if clean == "same":
                        bus["streak"] = target_n
                        bus["trail"] = (bus.get("trail", []) + [new_card])[-6:]
                        bus["status"] = "escaped"
                        bus["last_outcome"] = "escaped"
                        bus["status_text"] = (
                            f"🚨 JACKPOT! {p_name} CALLED EQUAL ({old_card['label']} → {new_card['label']}) "
                            f"— INSTANT ESCAPE! EVERYBODY ELSE DRINKS!"
                        )
                        for ap in self._active_players():
                            if ap["id"] != bus.get("player_id"):
                                ap["drinks"] = int(ap.get("drinks", 0)) + 1
                        self.current_round["display_until"] = now + 12.0
                        if self.status == "running":
                            self.next_trigger_at = now + self._compute_next_interval() + 12.0
                    else:
                        bus["streak"] = int(bus.get("streak", 0)) + 1
                        bus["trail"] = (bus.get("trail", []) + [new_card])[-6:]
                        if bus["streak"] >= target_n:
                            bus["status"] = "escaped"
                            bus["last_outcome"] = "escaped"
                            bus["status_text"] = (
                                f"🎉 {p_name} HIT {target_n} IN A ROW AND GOT OFF THE BUS! Hand out 3 sips!"
                            )
                            self.current_round["display_until"] = now + 12.0
                            if self.status == "running":
                                self.next_trigger_at = now + self._compute_next_interval() + 12.0
                        else:
                            bus["last_outcome"] = "correct"
                            bus["status_text"] = (
                                f"{old_card['label']} → {new_card['label']}! NICE! "
                                f"{bus['streak']}/{target_n} in a row!"
                            )
                else:
                    bus["streak"] = 0
                    bus["wrong_guesses"] = int(bus.get("wrong_guesses", 0)) + 1
                    penalty = bus["wrong_guesses"]
                    max_sips = int(bus.get("max_sips", 30))
                    cur_sips = int(bus.get("sips", 0))
                    eq_reset_note = " (EQUAL resets the streak!)" if new_val == old_val else ""
                    if cur_sips + penalty >= max_sips:
                        final_pen = max(1, max_sips - cur_sips)
                        bus["last_penalty_sips"] = final_pen
                        bus["sips"] = max_sips
                        bus["status"] = "mercy_cap"
                        bus["last_outcome"] = "mercy_cap"
                        bus["trail"] = [new_card]
                        self._bump_player_drink(bus.get("player_id"), amount=final_pen)
                        bus["status_text"] = (
                            f"🛑 {max_sips}-SIP MERCY LIMIT! {p_name} takes {final_pen} final sips "
                            f"and gets off The Bus!"
                        )
                        self.current_round["display_until"] = now + 12.0
                        if self.status == "running":
                            self.next_trigger_at = now + self._compute_next_interval() + 12.0
                    else:
                        bus["last_penalty_sips"] = penalty
                        bus["next_miss_sips"] = penalty + 1
                        bus["sips"] = cur_sips + penalty
                        bus["last_outcome"] = "wrong"
                        bus["trail"] = [new_card]
                        self._bump_player_drink(bus.get("player_id"), amount=penalty)
                        sip_word = "SIP" if penalty == 1 else "SIPS"
                        bus["status_text"] = (
                            f"{old_card['label']} → {new_card['label']}! WRONG (#{penalty}){eq_reset_note}! "
                            f"{p_name} TAKES {penalty} {sip_word} ({bus['sips']}/{max_sips} total) — back to 0/{target_n}!"
                        )

                if self.history and self.history[0].get("id") == self.current_round.get("id"):
                    self.history[0] = dict(self.current_round)
                self._save_state()
            else:
                raise ValueError("Nobody is currently on The Bus.")
        self._emit_change()
        return self.get_public_state()

    def _timeout_active_bus(self) -> None:
        changed = False
        with self._lock:
            if (
                self.current_round
                and isinstance(self.current_round.get("bus"), dict)
                and self.current_round["bus"].get("status") == "playing"
            ):
                now = time.time()
                bus = self.current_round["bus"]
                bus["status"] = "time_up"
                bus["last_outcome"] = "time_up"
                p_name = bus.get("player_name", "Player")
                bus["status_text"] = (
                    f"⏱️ 3 MINUTES UP! {p_name} survived The Bus ({bus.get('sips', 0)} total sips)!"
                )
                self.current_round["display_until"] = now + 12.0
                if self.status == "running":
                    self.next_trigger_at = now + self._compute_next_interval() + 12.0
                if self.history and self.history[0].get("id") == self.current_round.get("id"):
                    self.history[0] = dict(self.current_round)
                self._save_state()
                changed = True
        if changed:
            self._emit_change()

    # ------------------------------------------------------------------
    # Mini-Games Controller
    # ------------------------------------------------------------------
    def start_minigame(self, game_id: str) -> Dict[str, Any]:
        started_tunnel = False
        ended_tunnel = False
        with self._lock:
            players = self._active_players()
            if not players:
                raise ValueError("Add at least one active player first.")
            mg = create_mini_game(game_id)
            mg.reset(players)
            if game_id == "never_have_i_ever":
                mg.action("next", {}, players)
            self._active_minigame = mg
            if game_id == "higher_or_lower" and self.settings.get("auto_public_tunnel", True):
                started_tunnel = True
            else:
                ended_tunnel = True
        self._notify_vote_lifecycle(started_tunnel, ended_tunnel)
        self._emit_change()
        return self.get_public_state()

    def minigame_action(self, action_name: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        with self._lock:
            if not self._active_minigame:
                raise ValueError("No mini-game is currently active.")
            players = self._active_players()
            self._active_minigame.action(action_name, payload or {}, players)
        self._emit_change()
        return self.get_public_state()

    def stop_minigame(self) -> Dict[str, Any]:
        was_bus = False
        with self._lock:
            if self._active_minigame and getattr(self._active_minigame, "game_id", None) == "higher_or_lower":
                was_bus = True
            self._active_minigame = None
            if self.status == "running":
                self.next_trigger_at = time.time() + self._compute_next_interval()
        if was_bus and self._on_vote_ended:
            self._on_vote_ended()
        self._emit_change()
        return self.get_public_state()

    def _bump_player_drink(self, player_id: Optional[str], amount: int = 1) -> None:
        if not player_id:
            return
        for p in self.players:
            if p["id"] == player_id:
                p["drinks"] = int(p.get("drinks", 0)) + max(1, int(amount))
                break
