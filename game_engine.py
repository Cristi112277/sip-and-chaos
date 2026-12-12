import json
import os
import random
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional


DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
STATE_FILE = os.path.join(DATA_DIR, "state.json")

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
    "Take a sip!",
    "Drink up!",
    "Cheers — take a drink!",
    "Your turn! Take a nice sip!",
    "Hydration check — drink!",
    "Bottoms up, take a sip!",
    "The wheel has spoken — drink!",
    "Don't be shy — take a sip!",
]

DEFAULT_EVENTS: List[Dict[str, Any]] = [
    {
        "id": "evt-touch-tag",
        "title": "CONTAGION TAG!",
        "category": "action",
        "icon": "⚡",
        "description": "{player} — everyone you touch in the next 5 seconds HAS TO DRINK!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 3,
        "action_seconds": 5,
    },
    {
        "id": "evt-name-song",
        "title": "NAME THIS TRACK!",
        "category": "music",
        "icon": "🎵",
        "description": "{player} has 8 seconds to name the song or artist playing right now! Wrong or too slow = 2 sips!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 3,
        "action_seconds": 8,
    },
    {
        "id": "evt-dance-solo",
        "title": "MAIN CHARACTER SOLO",
        "category": "music",
        "icon": "💃",
        "description": "{player} — hit a dance move to this track for 8 seconds! Refuse (or weak move) = 2 sips!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 3,
        "action_seconds": 8,
    },
    {
        "id": "evt-dance-duel",
        "title": "1v1 DANCE-OFF!",
        "category": "music",
        "icon": "🕺",
        "description": "{player} vs {player2} — 10-second dance battle to the music! Room points at the loser — loser drinks twice!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 3,
        "action_seconds": 10,
    },
    {
        "id": "evt-freeze-dance",
        "title": "FREEZE ON THE BEAT!",
        "category": "music",
        "icon": "🧊",
        "description": "FREEZE mid-move for 5 seconds! First person to move, dance, or laugh drinks! ({player} is the judge)",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 3,
        "action_seconds": 5,
    },
    {
        "id": "evt-beat-drop",
        "title": "DRINK ON THE DROP!",
        "category": "music",
        "icon": "🔊",
        "description": "Hold your drinks up! On the next chorus or beat drop — EVERYBODY DRINKS together!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-air-instrument",
        "title": "AIR BAND!",
        "category": "music",
        "icon": "🎸",
        "description": "Play air guitar, air drums, or DJ decks to the music NOW! Last person jamming drinks!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 2,
        "action_seconds": 5,
    },
    {
        "id": "evt-aux-lord",
        "title": "AUX CROWN",
        "category": "music",
        "icon": "🎧",
        "description": "{player} wins the AUX! Queue the next track — OR take 2 sips to pass the DJ crown to {player2}!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-lyric-belt",
        "title": "SING IT LOUD!",
        "category": "music",
        "icon": "🎤",
        "description": "{player} — belt out the next line of the song playing right now! Chicken out = take 2 sips!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-copycat-vibe",
        "title": "MIRROR DANCE",
        "category": "music",
        "icon": "👯",
        "description": "{player} hits a move and {player2} MUST copy it to the beat! Fail to match the vibe = both drink!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 3,
        "action_seconds": 7,
    },
    {
        "id": "evt-everyone",
        "title": "SOCIAL! EVERYBODY DRINKS",
        "category": "social",
        "icon": "🍻",
        "description": "Clink glasses with someone nearby! Every single person in the room takes a drink!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-hands-up",
        "title": "RAVE HANDS UP!",
        "category": "action",
        "icon": "🙌",
        "description": "PUT BOTH HANDS IN THE AIR! Last person to get their hands up drinks!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 1,
        "action_seconds": 4,
    },
    {
        "id": "evt-hot-potato",
        "title": "HOT POTATO!",
        "category": "action",
        "icon": "🔥",
        "description": "{player} grabs the nearest safe object and passes it to the beat! Whoever holds it at 0 drinks!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 3,
        "action_seconds": 10,
    },
    {
        "id": "evt-sniper",
        "title": "THE SNIPER",
        "category": "duel",
        "icon": "🎯",
        "description": "{player} points at ANYONE in the room — that person takes 2 sips!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-drinking-buddy",
        "title": "EYE CONTACT CHEERS",
        "category": "duel",
        "icon": "👀",
        "description": "{player} & {player2} — find each other, lock eyes, clink glasses, and drink together!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-phone-police",
        "title": "PHONE POLICE",
        "category": "chaos",
        "icon": "📱",
        "description": "Caught scrolling your phone instead of vibing to the music? Take 2 sips right now!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-neighbors",
        "title": "COLLATERAL DAMAGE",
        "category": "chaos",
        "icon": "💥",
        "description": "The two people standing or sitting closest to {player} right now MUST drink!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-mirror-curse",
        "title": "MIRROR CURSE",
        "category": "curse",
        "icon": "🪞",
        "description": "Until the next curse: whenever {player} drinks, {player2} MUST drink too!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-color-raid",
        "title": "DRESS CODE RAID",
        "category": "social",
        "icon": "👕",
        "description": "Everyone currently wearing {color} must take a sip!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 0,
        "action_seconds": 0,
    },
    {
        "id": "evt-nose-goes",
        "title": "NOSE GOES!",
        "category": "action",
        "icon": "👃",
        "description": "Touch your nose NOW! Last person to touch their nose drinks!",
        "enabled": True,
        "builtin": True,
        "prep_seconds": 1,
        "action_seconds": 4,
    },
]

DEFAULT_SETTINGS: Dict[str, Any] = {
    "party_title": "SIP & CHAOS",
    "interval_mode": "fixed",  # "fixed" or "random"
    "interval_seconds": 180,  # 3 minutes default
    "interval_min_seconds": 120,  # 2 minutes
    "interval_max_seconds": 300,  # 5 minutes
    "display_duration_seconds": 15,  # seconds to show round before waiting screen (0 = keep until next)
    "event_chance": 40,  # 0..100 percent
    "avoid_back_to_back": True,
    "show_countdown": True,
    "show_leaderboard": False,
    "sound_enabled": True,
}


class GameEngine:
    def __init__(self, on_change: Optional[Callable[[Dict[str, Any]], None]] = None):
        self._lock = threading.RLock()
        self._on_change = on_change
        self._stop_event = threading.Event()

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
                self.settings = merged
            if isinstance(data.get("events"), list) and len(data["events"]) > 0:
                # Merge any newly added built-ins without wiping user edits
                existing_ids = {e.get("id") for e in data["events"]}
                loaded_events = list(data["events"])
                for default_evt in DEFAULT_EVENTS:
                    if default_evt["id"] not in existing_ids:
                        loaded_events.append(dict(default_evt))
                self.events = loaded_events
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
        tmp_path = STATE_FILE + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, STATE_FILE)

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
            with self._lock:
                if (
                    self.status == "running"
                    and self.next_trigger_at is not None
                    and time.time() >= self.next_trigger_at
                ):
                    should_trigger = True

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
            }

    # ------------------------------------------------------------------
    # Game Controls
    # ------------------------------------------------------------------
    def start_game(self, immediate: bool = True) -> Dict[str, Any]:
        with self._lock:
            if len(self._active_players()) == 0:
                raise ValueError("Add at least one active player before starting the game.")
            self.status = "running"
            self.remaining_on_pause = None
            if immediate:
                self._execute_round_locked()
            else:
                self.next_trigger_at = time.time() + self._compute_next_interval()
            self._save_state()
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
        with self._lock:
            self.status = "idle"
            self.next_trigger_at = None
            self.remaining_on_pause = None
            self.current_round = None
            self.active_curse = None
            self._save_state()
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
        with self._lock:
            if len(self._active_players()) == 0:
                raise ValueError("No active players available.")
            if self.status == "idle":
                self.status = "running"
            self._execute_round_locked(
                force_type=force_type,
                force_player_id=force_player_id,
                force_event_id=force_event_id,
            )
            self._save_state()
        self._emit_change()
        return self.get_public_state()

    def _execute_round_locked(
        self,
        force_type: Optional[str] = None,
        force_player_id: Optional[str] = None,
        force_event_id: Optional[str] = None,
    ) -> None:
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

            desc_template = evt.get("description", "")
            resolved_msg = (
                desc_template.replace("{player}", p1_name)
                .replace("{player2}", p2_name)
                .replace("{color}", color)
            )

            targets: List[str] = []
            if "{player}" in desc_template and p1:
                targets.append(p1_name)
                p1["drinks"] = int(p1.get("drinks", 0)) + 1
                self.last_solo_player_id = p1["id"]
            if "{player2}" in desc_template and p2 and p2_name not in targets:
                targets.append(p2_name)
                p2["drinks"] = int(p2.get("drinks", 0)) + 1

            # For social "everybody drinks" / beat-drop social, bump everyone's counter by 1
            if evt["id"] in ("evt-everyone", "evt-beat-drop"):
                for p in self._active_players():
                    p["drinks"] = int(p.get("drinks", 0)) + 1

            prep_sec = max(0, int(evt.get("prep_seconds", 0)))
            action_sec = max(0, int(evt.get("action_seconds", 0)))
            action_start_at = (now + prep_sec) if action_sec > 0 else None
            action_end_at = (now + prep_sec + action_sec) if action_sec > 0 else None

            round_obj = {
                "id": str(uuid.uuid4()),
                "round_number": self.round_counter,
                "type": "event",
                "event_id": evt["id"],
                "title": evt.get("title", "RANDOM EVENT"),
                "headline": evt.get("title", "RANDOM EVENT"),
                "subtitle": p1_name if "{player}" in desc_template else "EVERYONE PAY ATTENTION",
                "message": resolved_msg,
                "category": evt.get("category", "chaos"),
                "icon": evt.get("icon", "🎲"),
                "target_players": targets,
                "triggered_at": now,
                "prep_seconds": prep_sec,
                "action_seconds": action_sec,
                "action_start_at": action_start_at,
                "action_end_at": action_end_at,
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
            self.next_trigger_at = now + interval + extra
        else:
            interval = self._compute_next_interval()

        # Compute when the TV should transition from the event card to the Waiting Screen
        if self.current_round:
            action_end = self.current_round.get("action_end_at")
            disp_sec = int(self.settings.get("display_duration_seconds", 15))
            if action_end is not None:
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
        if category not in ("music", "action", "social", "duel", "curse", "chaos"):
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
            if "category" in updates and updates["category"] in ("music", "action", "social", "duel", "curse", "chaos"):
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
        with self._lock:
            if self.current_round is not None:
                now = time.time()
                self.current_round["display_until"] = now
                if self.current_round.get("action_end_at") and self.current_round["action_end_at"] > now:
                    self.current_round["action_end_at"] = now
                self._save_state()
        self._emit_change()
        return self.get_public_state()
