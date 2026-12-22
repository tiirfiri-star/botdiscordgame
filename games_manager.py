import asyncio
import random
from typing import Dict, List, Optional, Set

GROUP_GAMES = {
    "roulette": "روليت",
    "bomb": "قنبلة",
    "hide": "هايد",
    "mafia": "مافيا",
    "chairs": "كراسي موسيقية",
}

SOLO_GAMES = {
    "rps": "حجر ورقة مقص",
    "guess": "تخمين رقم",
    "dice": "نرد",
}

ALL_GAMES = {**GROUP_GAMES, **SOLO_GAMES}


class GameSession:
    def __init__(self, channel_id: int, game_key: str, host_id: int):
        self.channel_id = channel_id
        self.game_key = game_key
        self.host_id = host_id
        self.players: List[int] = [host_id]
        self.active: bool = True
        self.mafia_roles: Dict[int, str] = {}
        self.secret_number: int = random.randint(1, 20)
        self.chairs_count: int = 0

    def add_player(self, user_id: int) -> bool:
        if user_id not in self.players:
            self.players.append(user_id)
            return True
        return False


class GamesManager:
    def __init__(self):
        self.active_sessions: Dict[int, GameSession] = {}

    def has_session(self, channel_id: int) -> bool:
        session = self.active_sessions.get(channel_id)
        return bool(session and session.active)

    def start_session(self, channel_id: int, game_key: str, host_id: int) -> GameSession:
        session = GameSession(channel_id, game_key, host_id)
        if game_key == "mafia":
            session.mafia_roles = {host_id: "قروي"}
        self.active_sessions[channel_id] = session
        return session

    def end_session(self, channel_id: int) -> Optional[GameSession]:
        return self.active_sessions.pop(channel_id, None)

    def assign_mafia_roles(self, session: GameSession) -> Dict[int, str]:
        players = session.players.copy()
        random.shuffle(players)
        roles: Dict[int, str] = {}
        if len(players) >= 3:
            roles[players[0]] = "مافيا"
            roles[players[1]] = "طبيب"
            for pid in players[2:]:
                roles[pid] = "قروي"
        else:
            for idx, pid in enumerate(players):
                roles[pid] = "مافيا" if idx == 0 else "قروي"
        session.mafia_roles = roles
        return roles

    @staticmethod
    def pick_roulette_loser(session: GameSession) -> Optional[int]:
        if not session.players:
            return None
        return random.choice(session.players)

    @staticmethod
    def pass_bomb_target(session: GameSession, current_holder: Optional[int] = None) -> Optional[int]:
        candidates = [p for p in session.players if p != current_holder]
        if not candidates:
            return session.players[0] if session.players else None
        return random.choice(candidates)

    @staticmethod
    def hide_result(session: GameSession) -> Dict[str, object]:
        hiders = session.players[1:] if len(session.players) > 1 else session.players
        seeker = session.players[0]
        caught = random.sample(hiders, k=min(len(hiders), random.randint(1, len(hiders)))) if hiders else []
        escaped = [p for p in hiders if p not in caught]
        return {"seeker": seeker, "caught": caught, "escaped": escaped}

    @staticmethod
    def chairs_round(session: GameSession) -> Optional[int]:
        if len(session.players) <= 1:
            return None
        eliminated = random.choice(session.players)
        session.players.remove(eliminated)
        return eliminated

    @staticmethod
    async def countdown_bomb(channel, session: GameSession, seconds: int = 12):
        await asyncio.sleep(seconds)
        if not session.active or not session.players:
            return None
        victim = random.choice(session.players)
        session.active = False
        return victim