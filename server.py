#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GSAT Vocab Arena Server (學測單字片語王 & GeoGuessr 即時對決系統)
Pure Python 3 standard-library async HTTP + RFC 6455 WebSocket + SQLite server.
Zero external pip/npm dependencies required.
"""
import asyncio
import base64
import datetime
import gzip
import hashlib
import json
import mimetypes
import os
import random
import secrets
import shutil
import sqlite3
import struct
import time
import urllib.parse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
SEED_DB_PATH = os.path.join(DATA_DIR, "gsat.db")
PERSISTENT_DIR = (os.environ.get("PERSISTENT_DATA_DIR") or "").strip()
if PERSISTENT_DIR:
    os.makedirs(PERSISTENT_DIR, exist_ok=True)
    DB_PATH = os.path.join(PERSISTENT_DIR, "gsat.db")
    if not os.path.exists(DB_PATH) and os.path.exists(SEED_DB_PATH):
        shutil.copy2(SEED_DB_PATH, DB_PATH)
else:
    DB_PATH = SEED_DB_PATH
CLIENT_JSON_PATH = os.path.join(DATA_DIR, "vocab_client.json")

# Preload and pre-compress bootstrap JSON for instant <20ms page load
with open(CLIENT_JSON_PATH, "rb") as _f:
    BOOTSTRAP_RAW = _f.read()
BOOTSTRAP_GZIP = gzip.compress(BOOTSTRAP_RAW, compresslevel=6)
BOOTSTRAP_DATA = json.loads(BOOTSTRAP_RAW.decode("utf-8"))
VOCAB_BY_ID = {it["id"]: it for it in BOOTSTRAP_DATA["items"]}
ALL_VOCAB_LIST = BOOTSTRAP_DATA["items"]

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def ensure_schema():
    conn = get_db()
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "avatar_image" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN avatar_image TEXT NOT NULL DEFAULT ''")
        if "rating" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN rating INTEGER NOT NULL DEFAULT 1000")
        conn.commit()
    finally:
        conn.close()

ensure_schema()

def sanitize_avatar_image(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if not s.startswith("data:image/"):
        return ""
    if len(s) > 400_000:
        raise ValueError("頭像圖片檔案過大，請選擇較小的圖片")
    return s

def hash_password(password: str, salt: str = "gsat_tw_salt_2026") -> str:
    return hashlib.sha256((salt + ":" + password).encode("utf-8")).hexdigest()

def normalize_answer(s: str) -> str:
    """Case-insensitive, whitespace-normalized comparison for spelling words & phrases."""
    s = (s or "").strip().lower()
    s = s.replace("’", "'").replace("`", "'")
    s = " ".join(s.split())
    return s

def build_duel_word_outline(text: str) -> str:
    """Builds first-and-last-letter underscore outline (e.g. 'a _ _ _ e', 'm _ _ e   u _   f _ r')."""
    out_words = []
    for word in (text or "").strip().split():
        chars = list(word)
        n = len(chars)
        rev = [not (ch.isascii() and ch.isalpha()) for ch in chars]
        if n == 2:
            rev[0] = True
        elif n >= 3:
            rev[0] = True
            rev[-1] = True
        out_words.append(" ".join(ch if rev[i] else "_" for i, ch in enumerate(chars)))
    return "   ".join(out_words)

def build_mcq_choices_for_item(target_item: dict, pool: list = None) -> tuple:
    """Generates 4 distinct Chinese meaning choices [{'key':'A','zh':'...'}, ...] and returns (choices, correct_key)."""
    target_zh = (target_item.get("zh") or "").strip()
    target_type = target_item.get("type", "word")
    target_pos = (target_item.get("pos") or "").split("/")[0].strip()
    target_lv = int(target_item.get("level", 3) or 3)

    source_list = pool if (pool and len(pool) >= 20) else ALL_VOCAB_LIST
    tier1, tier2, tier3 = [], [], []
    for it in source_list:
        z = (it.get("zh") or "").strip()
        if not z or z == target_zh or it["id"] == target_item["id"]:
            continue
        if it.get("type") == target_type:
            it_pos = (it.get("pos") or "").split("/")[0].strip()
            if it_pos == target_pos and abs(int(it.get("level", 3) or 3) - target_lv) <= 1:
                tier1.append(z)
            elif it_pos == target_pos:
                tier2.append(z)
            else:
                tier3.append(z)

    chosen_zhs = []
    seen_zhs = {target_zh}
    for bucket in (tier1, tier2, tier3, [x["zh"] for x in ALL_VOCAB_LIST]):
        if len(chosen_zhs) >= 3:
            break
        candidates = [z for z in bucket if z and z not in seen_zhs]
        random.shuffle(candidates)
        for z in candidates:
            if z not in seen_zhs:
                seen_zhs.add(z)
                chosen_zhs.append(z)
                if len(chosen_zhs) >= 3:
                    break

    all_four = [(True, target_zh)] + [(False, z) for z in chosen_zhs[:3]]
    random.shuffle(all_four)
    letters = ("A", "B", "C", "D")
    choices = []
    correct_key = "A"
    for idx, (is_ans, z_val) in enumerate(all_four):
        k = letters[idx]
        choices.append({"key": k, "zh": z_val})
        if is_ans:
            correct_key = k
    return choices, correct_key

def serialize_user(row) -> dict:
    keys = row.keys()
    return {
        "id": row["id"],
        "username": row["username"],
        "nickname": row["nickname"],
        "avatar_image": row["avatar_image"] if "avatar_image" in keys else "",
        "avatar_bg": row["avatar_bg"],
        "wins": row["wins"],
        "losses": row["losses"],
        "duels_played": row["duels_played"],
        "rating": row["rating"] if "rating" in keys else 1000,
    }

def get_user_by_token(token: str):
    if not token:
        return None
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM users WHERE token = ?", (token,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

# ============================================================================
# RFC 6455 Async WebSocket Implementation (Zero External Dependencies)
# ============================================================================
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

class WebSocketConnection:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader = reader
        self.writer = writer
        self.closed = False
        self.user = None
        self.room_code = None
        self._send_lock = asyncio.Lock()

    async def send_json(self, payload: dict):
        if self.closed:
            return
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        await self._send_frame(0x1, data)

    async def _send_frame(self, opcode: int, payload: bytes):
        if self.closed:
            return
        header = bytearray([0x80 | (opcode & 0x0F)])
        n = len(payload)
        if n < 126:
            header.append(n)
        elif n < 65536:
            header.append(126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", n))
        try:
            async with self._send_lock:
                self.writer.write(header + payload)
                await self.writer.drain()
        except Exception:
            self.closed = True

    async def recv_frame(self):
        hdr = await self.reader.readexactly(2)
        b1, b2 = hdr[0], hdr[1]
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        if length == 126:
            length = struct.unpack("!H", await self.reader.readexactly(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", await self.reader.readexactly(8))[0]
        if length > 2 * 1024 * 1024:
            raise ValueError("WS frame too large")
        mask_key = await self.reader.readexactly(4) if masked else None
        payload = await self.reader.readexactly(length)
        if masked and mask_key:
            payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        return opcode, payload

    async def close(self):
        if not self.closed:
            self.closed = True
            try:
                self.writer.close()
                await self.writer.wait_closed()
            except Exception:
                pass

# ============================================================================
# GeoGuessr Multiplayer Duel Engine (6000 HP Mode & Fixed-Round Score Mode)
# ============================================================================
ROOMS = {}  # room_code -> DuelRoom

BOT_PROFILES = [
    {"id": -101, "nickname": "學測戰神阿哲", "avatar_image": "", "avatar_bg": "#ef4444"},
    {"id": -102, "nickname": "滿級分小葵", "avatar_image": "", "avatar_bg": "#8b5cf6"},
    {"id": -103, "nickname": "大考單字機器", "avatar_image": "", "avatar_bg": "#0ea5e9"},
]

def filter_pool_by_config(config: dict) -> list:
    """Filter ALL_VOCAB_LIST based on host's chosen hashtags & types."""
    selected_tags = set(config.get("hashtags") or [])
    include_words = config.get("include_words", True)
    include_phrases = config.get("include_phrases", True)
    min_count = int(config.get("min_count", 1) or 1)

    level_tags = {t for t in selected_tags if t.startswith("#Level")}
    year_or_scope_tags = {
        t for t in selected_tags
        if not t.startswith("#Level") and t not in ("#單字", "#片語", "#考點選項", "#文章出現", "#歷屆正解", "#高頻必背")
    }
    role_tags = {t for t in selected_tags if t in ("#考點選項", "#文章出現", "#歷屆正解", "#高頻必背")}

    pool = []
    for it in ALL_VOCAB_LIST:
        if it["type"] == "word" and not include_words:
            continue
        if it["type"] == "phrase" and not include_phrases:
            continue
        if it["total_count"] < min_count:
            continue
        # Exclude 1-letter words or punctuation abbreviations like "a", "I", "a.m." from competitive spelling duels
        if len(it["text"].replace(".", "").strip()) < 2 or "." in it["text"]:
            continue
        it_tags = set(it["hashtags"])
        if level_tags and not (it_tags & level_tags):
            continue
        if year_or_scope_tags and not (it_tags & year_or_scope_tags):
            continue
        if role_tags and not (it_tags & role_tags):
            continue
        pool.append(it)
    return pool

class DuelRoom:
    def __init__(self, code: str, host_user: dict, host_ws: WebSocketConnection, config: dict):
        self.code = code
        self.host_id = host_user["id"]
        self.config = self._sanitize_config(config)
        self.status = "lobby"  # lobby | countdown | playing | round_end | finished
        self.players = {}  # uid -> player_state
        self.connections = {}  # uid -> WebSocketConnection (None for AI bot)
        self.used_item_ids = set()
        self.round_no = 0
        self.current_item = None
        self.current_mcq_choices = []
        self.current_mcq_answer = ""
        self.round_start_ts = 0.0
        self.round_deadline_ts = 0.0
        self.panic_triggered = False
        self.is_practice = False
        self.loop_task = None
        self.bot_task = None
        # Real-time continuous battle mode state
        self.rt_deck = []
        self.rt_mcq_cache = {}
        self.rt_pending_attacks = []
        self.rt_attack_seq = 0
        self.rt_match_deadline_ts = 0.0
        self.created_at = time.time()
        self.add_player(host_user, host_ws)

    def _sanitize_config(self, cfg: dict) -> dict:
        mode = cfg.get("mode", "hp")
        if mode not in ("hp", "realtime", "score"):
            mode = "hp"
        q_type = cfg.get("question_type", "spelling")
        if q_type not in ("spelling", "mcq"):
            q_type = "spelling"
        time_limit = max(3, min(90, int(cfg.get("time_limit", 25) or 25)))
        max_rounds = max(0, min(30, int(cfg.get("max_rounds", 10) or 10)))
        start_hp = max(3000, min(10000, int(cfg.get("start_hp", 6000) or 6000)))
        bot_diff = cfg.get("bot_difficulty", "rating")
        if bot_diff not in ("rating", "easy", "normal", "hard"):
            bot_diff = "rating"
        return {
            "mode": mode,
            "question_type": q_type,
            "time_limit": time_limit,
            "max_rounds": max_rounds,  # 0 in hp mode means unlimited until 0 HP
            "start_hp": start_hp,
            "hashtags": list(cfg.get("hashtags") or []),
            "include_words": bool(cfg.get("include_words", True)),
            "include_phrases": bool(cfg.get("include_phrases", True)),
            "min_count": int(cfg.get("min_count", 1) or 1),
            "bot_difficulty": bot_diff,
        }

    def add_player(self, user: dict, ws):
        uid = user["id"]
        self.players[uid] = {
            "id": uid,
            "nickname": user["nickname"],
            "avatar_image": user.get("avatar_image", "") or "",
            "avatar_bg": user["avatar_bg"],
            "rating": int(user.get("rating", 1000) or 1000),
            "is_bot": uid < 0,
            "hp": self.config["start_hp"],
            "total_score": 0,
            "combo": 0,
            "max_combo": 0,
            "solved_count": 0,
            "blocked_total": 0,
            "round_solved": False,
            "round_locked": False,
            "selected_choice": "",
            "round_score": 0,
            "round_time": None,
            "attempts": 0,
            "last_wrong": False,
        }
        if ws is not None:
            self.connections[uid] = ws
            ws.room_code = self.code

    async def stop_practice_to_lobby(self):
        if self.bot_task and not self.bot_task.done():
            self.bot_task.cancel()
        if self.loop_task and not self.loop_task.done():
            self.loop_task.cancel()
        self.is_practice = False
        self.status = "lobby"
        self.round_no = 0
        self.current_item = None
        self.current_mcq_choices = []
        self.current_mcq_answer = ""
        self.rt_pending_attacks = []
        self.panic_triggered = False
        for bid in [uid for uid, p in self.players.items() if p["is_bot"]]:
            self.players.pop(bid, None)
        for p in self.players.values():
            p["hp"] = self.config["start_hp"]
            p["total_score"] = 0
            p["combo"] = 0
            p["max_combo"] = 0
            p["solved_count"] = 0
            p["blocked_total"] = 0
            p["round_solved"] = False
            p["round_locked"] = False
            p["selected_choice"] = ""
            p["round_score"] = 0
            p["round_time"] = None
            p["attempts"] = 0
            p.pop("forfeited", None)

    def remove_player(self, uid: int):
        self.connections.pop(uid, None)
        if self.status == "lobby":
            self.players.pop(uid, None)
            if uid == self.host_id:
                human_uids = [k for k, p in self.players.items() if not p["is_bot"]]
                if human_uids:
                    self.host_id = human_uids[0]
        elif self.status in ("countdown", "playing", "round_end"):
            # Remaining player wins by forfeit if human opponent disconnects mid-match
            if uid in self.players:
                self.players[uid]["hp"] = 0
                self.players[uid]["forfeited"] = True

    def multiplier_for_round(self, r: int) -> float:
        if self.config["mode"] != "hp":
            return 1.0
        if r <= 4:
            return 1.0
        return round(1.0 + 0.5 * (r - 4), 1)

    def public_state(self, reveal_answer: bool = False) -> dict:
        pool_size = len(filter_pool_by_config(self.config))
        now = time.time()
        is_rt = self.config.get("mode") == "realtime"
        if is_rt:
            rem = max(0.0, self.rt_match_deadline_ts - now) if self.status == "playing" else 0.0
        else:
            rem = max(0.0, self.round_deadline_ts - now) if self.status == "playing" else 0.0
        prompt = None
        if self.current_item and not is_rt:
            q_type = self.config.get("question_type", "spelling")
            words_split = self.current_item["text"].split()
            if q_type == "mcq":
                prompt = {
                    "question_type": "mcq",
                    "type": self.current_item["type"],
                    "pos": self.current_item["pos"],
                    "word": self.current_item["text"],
                    "phonetic": self.current_item["phonetic"],
                    "level": self.current_item["level"],
                    "word_count": len(words_split),
                    "choices": self.current_mcq_choices,
                }
            else:
                prompt = {
                    "question_type": "spelling",
                    "type": self.current_item["type"],
                    "pos": self.current_item["pos"],
                    "zh": self.current_item["zh"],
                    "level": self.current_item["level"],
                    "word_count": len(words_split),
                    "outline": build_duel_word_outline(self.current_item["text"]),
                }
            if reveal_answer or self.status in ("round_end", "finished"):
                prompt["answer"] = self.current_item["text"]
                prompt["answer_zh"] = self.current_item["zh"]
                prompt["correct_choice"] = self.current_mcq_answer
                prompt["phonetic"] = self.current_item["phonetic"]
                prompt["example_en"] = self.current_item["example_en"]
                prompt["example_source"] = self.current_item["example_source"]

        players_pub = []
        for p in self.players.values():
            p_copy = {k: v for k, v in p.items() if not k.startswith("_rt_")}
            p_copy["incoming_dmg"] = sum(a["dmg"] for a in self.rt_pending_attacks if a["to_uid"] == p["id"])
            players_pub.append(p_copy)

        return {
            "code": self.code,
            "host_id": self.host_id,
            "status": self.status,
            "is_practice": self.is_practice,
            "config": self.config,
            "pool_size": pool_size,
            "round_no": self.round_no,
            "multiplier": self.multiplier_for_round(max(1, self.round_no)),
            "panic_triggered": self.panic_triggered,
            "remaining_sec": round(rem, 1),
            "players": players_pub,
            "prompt": prompt,
        }

    async def broadcast(self, event_type: str, extra: dict = None, reveal: bool = False):
        msg = {"type": event_type, "room": self.public_state(reveal_answer=reveal)}
        if extra:
            msg.update(extra)
        dead = []
        for uid, ws in list(self.connections.items()):
            if ws and not ws.closed:
                await ws.send_json(msg)
            else:
                dead.append(uid)
        for uid in dead:
            self.connections.pop(uid, None)

    async def start_match(self):
        pool = filter_pool_by_config(self.config)
        if len(pool) < 5:
            await self.broadcast("error", {"message": "目前選擇的 Hashtag 範圍單字量不足 5 個，請放寬範圍！"})
            return
        if len(self.players) < 2:
            await self.broadcast("error", {"message": "需要 2 位玩家才能開始對決！（可複製房號邀請朋友，或點擊「加入 AI 對手」單人開戰）"})
            return

        self.used_item_ids.clear()
        self.round_no = 0
        self.rt_pending_attacks = []
        self.rt_attack_seq = 0
        for p in self.players.values():
            p["hp"] = self.config["start_hp"]
            p["total_score"] = 0
            p["combo"] = 0
            p["max_combo"] = 0
            p["solved_count"] = 0
            p["blocked_total"] = 0
            p["round_solved"] = False
            p["round_locked"] = False
            p["selected_choice"] = ""
            p["round_score"] = 0
            p["round_time"] = None
            p["attempts"] = 0
            p.pop("forfeited", None)

        if self.loop_task and not self.loop_task.done():
            self.loop_task.cancel()
        if self.bot_task and not self.bot_task.done():
            self.bot_task.cancel()
        if self.config.get("mode") == "realtime":
            self.loop_task = asyncio.create_task(self._realtime_match_loop())
        else:
            self.loop_task = asyncio.create_task(self._match_loop())

    async def _match_loop(self):
        try:
            self.status = "countdown"
            await self.broadcast("match_countdown", {"seconds": 3})
            await asyncio.sleep(3.0)

            while True:
                # Check if someone forfeited
                if len(self.connections) == 0:
                    break
                pool = [it for it in filter_pool_by_config(self.config) if it["id"] not in self.used_item_ids]
                if not pool:
                    self.used_item_ids.clear()
                    pool = filter_pool_by_config(self.config)

                self.round_no += 1
                self.current_item = random.choice(pool)
                self.used_item_ids.add(self.current_item["id"])
                if self.config.get("question_type") == "mcq":
                    self.current_mcq_choices, self.current_mcq_answer = build_mcq_choices_for_item(self.current_item, pool)
                else:
                    self.current_mcq_choices, self.current_mcq_answer = [], ""
                self.panic_triggered = False
                t_limit = float(self.config["time_limit"])
                self.round_start_ts = time.time()
                self.round_deadline_ts = self.round_start_ts + t_limit
                self.status = "playing"

                for p in self.players.values():
                    p["round_solved"] = False
                    p["round_locked"] = False
                    p["selected_choice"] = ""
                    p["round_score"] = 0
                    p["round_time"] = None
                    p["attempts"] = 0
                    p["last_wrong"] = False

                await self.broadcast("round_start")

                # Schedule AI bot simulation if a bot is in the room
                bots = [p for p in self.players.values() if p["is_bot"]]
                if bots:
                    if self.bot_task and not self.bot_task.done():
                        self.bot_task.cancel()
                    self.bot_task = asyncio.create_task(self._simulate_bot(bots[0]["id"], t_limit))

                # Wait until deadline OR all players solved/locked OR forfeit
                while time.time() < self.round_deadline_ts:
                    if all(p["round_solved"] or p.get("round_locked") for p in self.players.values()):
                        break
                    if any(p.get("forfeited") for p in self.players.values()):
                        break
                    await asyncio.sleep(0.15)

                if self.bot_task and not self.bot_task.done():
                    self.bot_task.cancel()

                # Score & GeoGuessr HP damage calculation
                self.status = "round_end"
                mult = self.multiplier_for_round(self.round_no)
                plist = list(self.players.values())
                round_summary = {"round_no": self.round_no, "multiplier": mult, "damages": {}}

                for p in plist:
                    p["total_score"] += p["round_score"]
                    round_summary["damages"][str(p["id"])] = 0

                if len(plist) == 2 and self.config["mode"] == "hp":
                    p1, p2 = plist[0], plist[1]
                    if p1["round_score"] > p2["round_score"]:
                        dmg = int(round((p1["round_score"] - p2["round_score"]) * mult))
                        p2["hp"] = max(0, p2["hp"] - dmg)
                        round_summary["damages"][str(p2["id"])] = dmg
                    elif p2["round_score"] > p1["round_score"]:
                        dmg = int(round((p2["round_score"] - p1["round_score"]) * mult))
                        p1["hp"] = max(0, p1["hp"] - dmg)
                        round_summary["damages"][str(p1["id"])] = dmg

                await self.broadcast("round_result", {"summary": round_summary}, reveal=True)

                # Check match termination condition
                max_r = self.config["max_rounds"]
                hp_dead = (self.config["mode"] == "hp" and any(p["hp"] <= 0 for p in plist))
                forfeited = any(p.get("forfeited") for p in plist)
                rounds_reached = (max_r > 0 and self.round_no >= max_r)
                if self.config["mode"] == "score" and self.round_no >= (max_r or 10):
                    rounds_reached = True

                if hp_dead or forfeited or rounds_reached:
                    await asyncio.sleep(3.8)
                    await self._finish_match()
                    break

                await asyncio.sleep(4.0)
        except asyncio.CancelledError:
            pass

    def _compute_bot_params(self, bot_uid: int, item_level: int, t_limit: float):
        diff = "rating" if self.is_practice else self.config.get("bot_difficulty", "rating")
        bot_player = self.players.get(bot_uid) or {}
        bot_rating = int(bot_player.get("rating", 1000) or 1000)
        if diff == "easy":
            eff_rating = 820
        elif diff == "normal":
            eff_rating = 1050
        elif diff == "hard":
            eff_rating = 1380
        else:
            eff_rating = bot_rating

        norm = max(0.0, min(1.0, (eff_rating - 680.0) / 820.0))
        level_penalty = (item_level - 1) * (0.075 - 0.035 * norm)
        is_mcq = self.config.get("question_type") == "mcq"
        speed_pressure = 1.0 if t_limit >= 10.0 else (0.82 if t_limit <= 3.5 else 0.90)

        if is_mcq:
            solve_prob = max(0.30, min(0.97, ((0.62 + 0.35 * norm) - level_penalty) * speed_pressure))
            raw_min = max(0.85, 4.4 - 3.1 * norm)
            raw_max = max(raw_min + 0.8, 9.8 - 5.5 * norm)
        else:
            solve_prob = max(0.24, min(0.96, ((0.56 + 0.40 * norm) - level_penalty) * speed_pressure))
            raw_min = max(1.2, 7.4 - 5.2 * norm)
            raw_max = max(raw_min + 1.2, 16.5 - 9.0 * norm)

        # Compress reaction window cleanly for 3s and 5s speed modes so min_d <= max_d < t_limit always holds
        min_d = min(raw_min, max(0.55, t_limit * 0.30))
        max_d = min(raw_max, max(min_d + 0.35, t_limit * 0.86))
        return is_mcq, solve_prob, min_d, max_d

    async def _simulate_bot(self, bot_uid: int, t_limit: float):
        try:
            lv = self.current_item["level"]
            is_mcq, solve_prob, min_d, max_d = self._compute_bot_params(bot_uid, lv, t_limit)
            delay = random.uniform(min_d, max_d)
            await asyncio.sleep(delay)
            if self.status != "playing":
                return
            if is_mcq:
                if random.random() <= solve_prob:
                    await self.submit_guess(bot_uid, self.current_mcq_answer)
                else:
                    wrong_keys = [k for k in ("A", "B", "C", "D") if k != self.current_mcq_answer]
                    await self.submit_guess(bot_uid, random.choice(wrong_keys))
            else:
                if random.random() <= solve_prob:
                    await self.submit_guess(bot_uid, self.current_item["text"])
        except asyncio.CancelledError:
            pass

    # ========================================================================
    # Real-Time Continuous Battle Engine (Attack, Simultaneous Block, Combos)
    # ========================================================================
    def _rt_combo_multiplier(self, combo: int) -> float:
        # Balanced diminishing returns capped at 1.45x so streaks reward skill without preventing comebacks
        table = {1: 1.00, 2: 1.10, 3: 1.20, 4: 1.28, 5: 1.35, 6: 1.40}
        if combo <= 0:
            return 1.00
        return table.get(combo, 1.45)

    def _rt_get_item_at(self, idx: int, pool: list):
        while idx >= len(self.rt_deck):
            extra = list(pool)
            random.shuffle(extra)
            self.rt_deck.extend(extra)
        item = self.rt_deck[idx]
        if self.config.get("question_type") == "mcq":
            if idx not in self.rt_mcq_cache:
                self.rt_mcq_cache[idx] = build_mcq_choices_for_item(item, pool)
            choices, ans_key = self.rt_mcq_cache[idx]
        else:
            choices, ans_key = [], ""
        return item, choices, ans_key

    def _rt_build_private_prompt(self, uid: int) -> dict:
        p = self.players[uid]
        item = p.get("_rt_item")
        if not item:
            return {}
        q_type = self.config.get("question_type", "spelling")
        now = time.time()
        q_rem = max(0.0, p.get("_rt_q_deadline", now) - now)
        words_split = item["text"].split()
        if q_type == "mcq":
            return {
                "question_type": "mcq",
                "q_seq": p.get("_rt_q_idx", 0) + 1,
                "q_remaining_sec": round(q_rem, 2),
                "type": item["type"],
                "pos": item["pos"],
                "word": item["text"],
                "phonetic": item["phonetic"],
                "level": item["level"],
                "word_count": len(words_split),
                "choices": p.get("_rt_choices", []),
            }
        return {
            "question_type": "spelling",
            "q_seq": p.get("_rt_q_idx", 0) + 1,
            "q_remaining_sec": round(q_rem, 2),
            "type": item["type"],
            "pos": item["pos"],
            "zh": item["zh"],
            "level": item["level"],
            "word_count": len(words_split),
            "outline": build_duel_word_outline(item["text"]),
        }

    async def _rt_deal_question_to_player(self, uid: int, idx: int, pool: list):
        if uid not in self.players or self.status != "playing":
            return
        p = self.players[uid]
        item, choices, ans_key = self._rt_get_item_at(idx, pool)
        t_limit = float(self.config["time_limit"])
        now = time.time()
        p["_rt_q_idx"] = idx
        p["_rt_item"] = item
        p["_rt_choices"] = choices
        p["_rt_ans_key"] = ans_key
        p["_rt_q_start"] = now
        p["_rt_q_deadline"] = now + t_limit
        p["_rt_cooldown_until"] = 0.0
        p["_rt_advancing"] = False

        ws = self.connections.get(uid)
        if ws and not ws.closed:
            await ws.send_json({
                "type": "rt_next_question",
                "prompt": self._rt_build_private_prompt(uid),
                "room": self.public_state(),
            })

    async def _rt_trigger_wrong_pause(self, uid: int, guess_str: str, reason: str, pool: list):
        if uid not in self.players or self.status != "playing":
            return
        p = self.players[uid]
        if p.get("_rt_advancing"):
            return
        p["_rt_advancing"] = True
        now = time.time()
        pause_sec = 0.55
        p["combo"] = 0
        p["last_wrong"] = True
        p["_rt_cooldown_until"] = now + pause_sec

        item = p.get("_rt_item") or {}
        ans_key = p.get("_rt_ans_key") or ""
        ws = self.connections.get(uid)
        if ws and not ws.closed:
            await ws.send_json({
                "type": "rt_wrong_pause",
                "reason": reason,
                "guess": guess_str,
                "pause_ms": int(pause_sec * 1000),
                "reveal_word": item.get("text", ""),
                "reveal_zh": item.get("zh", ""),
                "phonetic": item.get("phonetic", ""),
                "correct_choice": ans_key,
            })
        await self.broadcast("rt_state_sync")

        async def _delayed_next():
            try:
                await asyncio.sleep(pause_sec)
                if self.status == "playing" and uid in self.players:
                    next_idx = p.get("_rt_q_idx", 0) + 1
                    await self._rt_deal_question_to_player(uid, next_idx, pool)
            except asyncio.CancelledError:
                pass

        asyncio.create_task(_delayed_next())

    async def _simulate_realtime_bot(self, bot_uid: int, pool: list):
        try:
            while self.status == "playing" and bot_uid in self.players:
                bp = self.players[bot_uid]
                now = time.time()
                cd = bp.get("_rt_cooldown_until", 0.0)
                if now < cd or bp.get("_rt_advancing"):
                    await asyncio.sleep(0.1)
                    continue
                item = bp.get("_rt_item")
                if not item:
                    await asyncio.sleep(0.1)
                    continue
                q_idx_snapshot = bp.get("_rt_q_idx", 0)
                t_limit = float(self.config["time_limit"])
                is_mcq, solve_prob, min_d, max_d = self._compute_bot_params(bot_uid, item["level"], t_limit)
                delay = random.uniform(min_d, max_d)
                await asyncio.sleep(delay)
                if self.status != "playing" or bot_uid not in self.players:
                    break
                # Ensure bot is still on the same question (didn't already time out)
                if bp.get("_rt_q_idx", -1) != q_idx_snapshot or bp.get("_rt_advancing"):
                    continue
                if random.random() <= solve_prob:
                    ans = bp.get("_rt_ans_key") if is_mcq else item["text"]
                    await self.submit_realtime_guess(bot_uid, ans, pool)
                else:
                    if is_mcq:
                        wrong_keys = [k for k in ("A", "B", "C", "D") if k != bp.get("_rt_ans_key")]
                        await self.submit_realtime_guess(bot_uid, random.choice(wrong_keys), pool)
                    else:
                        await self.submit_realtime_guess(bot_uid, item["text"][:-1] + "x", pool)
        except asyncio.CancelledError:
            pass

    async def submit_realtime_guess(self, uid: int, guess_raw: str, pool: list = None):
        if self.status != "playing" or uid not in self.players:
            return
        p = self.players[uid]
        now = time.time()
        if p.get("_rt_advancing") or now < p.get("_rt_cooldown_until", 0.0):
            return
        item = p.get("_rt_item")
        if not item:
            return

        cleaned_raw = (guess_raw or "").strip()
        if not cleaned_raw:
            return

        if pool is None:
            pool = filter_pool_by_config(self.config)

        is_mcq = self.config.get("question_type") == "mcq"
        if is_mcq:
            choice_key = cleaned_raw.upper()
            if choice_key not in ("A", "B", "C", "D"):
                return
            is_correct = (choice_key == p.get("_rt_ans_key"))
            shown_guess = choice_key
        else:
            is_correct = (normalize_answer(cleaned_raw) == normalize_answer(item["text"]))
            shown_guess = cleaned_raw

        p["attempts"] += 1
        if not is_correct:
            await self._rt_trigger_wrong_pause(uid, shown_guess, "wrong", pool)
            return

        # Correct answer! Compute speed + balanced combo damage and check simultaneous Clash/Block!
        t_limit = float(self.config["time_limit"])
        elapsed = max(0.08, now - p.get("_rt_q_start", now))
        speed_ratio = max(0.0, min(1.0, (t_limit - elapsed) / t_limit))

        p["combo"] = p.get("combo", 0) + 1
        p["max_combo"] = max(p.get("max_combo", 0), p["combo"])
        p["solved_count"] = p.get("solved_count", 0) + 1
        p["last_wrong"] = False

        mult = self._rt_combo_multiplier(p["combo"])
        base_power = 330.0 + 60.0 * speed_ratio
        raw_dmg = int(round(base_power * mult))
        p["total_score"] += raw_dmg

        opp = next((x for x in self.players.values() if x["id"] != uid), None)
        opp_uid = opp["id"] if opp else uid

        # Underdog comeback shield: +18% block efficiency when trailing by >= 1800 HP
        shield_bonus = 1.18 if (opp and (opp["hp"] - p["hp"]) >= 1800) else 1.0
        shield_budget = int(round(raw_dmg * shield_bonus))
        blocked_amt = 0
        remaining_attacks = []
        for atk in self.rt_pending_attacks:
            if atk["to_uid"] == uid and shield_budget > 0:
                cancel = min(atk["dmg"], shield_budget)
                atk["dmg"] -= cancel
                shield_budget -= cancel
                blocked_amt += cancel
                if atk["dmg"] > 0:
                    remaining_attacks.append(atk)
            else:
                remaining_attacks.append(atk)
        self.rt_pending_attacks = remaining_attacks
        p["blocked_total"] = p.get("blocked_total", 0) + blocked_amt

        # Convert any unused attack energy back to outgoing counter-attack
        net_outgoing = int(round(shield_budget / shield_bonus)) if shield_budget > 0 else 0
        clash_window = 0.90
        if net_outgoing > 0 and opp:
            self.rt_attack_seq += 1
            self.rt_pending_attacks.append({
                "id": self.rt_attack_seq,
                "from_uid": uid,
                "to_uid": opp_uid,
                "dmg": net_outgoing,
                "combo": p["combo"],
                "mult": mult,
                "land_ts": now + clash_window,
            })

        await self.broadcast("rt_combat_event", {
            "actor_id": uid,
            "actor_nickname": p["nickname"],
            "target_id": opp_uid,
            "combo": p["combo"],
            "mult": mult,
            "raw_dmg": raw_dmg,
            "blocked_amt": blocked_amt,
            "queued_dmg": net_outgoing,
            "elapsed": round(elapsed, 2),
        })

        # Immediately deal next question to this player with zero pause!
        next_idx = p.get("_rt_q_idx", 0) + 1
        await self._rt_deal_question_to_player(uid, next_idx, pool)

    async def _realtime_match_loop(self):
        try:
            pool = filter_pool_by_config(self.config)
            self.rt_deck = list(pool)
            random.shuffle(self.rt_deck)
            self.rt_mcq_cache = {}
            self.rt_pending_attacks = []

            self.status = "countdown"
            await self.broadcast("match_countdown", {"seconds": 3})
            await asyncio.sleep(3.0)

            if len(self.connections) == 0:
                return

            max_r = int(self.config.get("max_rounds", 10) or 0)
            match_duration = 180.0 if max_r == 0 else max(60.0, min(300.0, max_r * 15.0))
            self.status = "playing"
            self.round_no = 1
            self.rt_match_deadline_ts = time.time() + match_duration

            await self.broadcast("rt_match_start", {"duration_sec": match_duration})
            for uid in list(self.players.keys()):
                await self._rt_deal_question_to_player(uid, 0, pool)

            bots = [p for p in self.players.values() if p["is_bot"]]
            if bots:
                self.bot_task = asyncio.create_task(self._simulate_realtime_bot(bots[0]["id"], pool))

            while self.status == "playing":
                if len(self.connections) == 0:
                    break
                now = time.time()

                # 1. Land any pending unblocked attacks whose 0.90s clash window elapsed
                still_pending = []
                landed_events = []
                for atk in self.rt_pending_attacks:
                    if now >= atk["land_ts"]:
                        target_p = self.players.get(atk["to_uid"])
                        if target_p and atk["dmg"] > 0:
                            target_p["hp"] = max(0, target_p["hp"] - atk["dmg"])
                            landed_events.append(atk)
                    else:
                        still_pending.append(atk)
                self.rt_pending_attacks = still_pending

                for ev in landed_events:
                    await self.broadcast("rt_damage_landed", {
                        "from_uid": ev["from_uid"],
                        "to_uid": ev["to_uid"],
                        "dmg": ev["dmg"],
                        "combo": ev["combo"],
                        "mult": ev["mult"],
                    })

                # 2. Check KO / Forfeit / Match clock end
                plist = list(self.players.values())
                if any(p["hp"] <= 0 for p in plist) or any(p.get("forfeited") for p in plist) or now >= self.rt_match_deadline_ts:
                    if self.bot_task and not self.bot_task.done():
                        self.bot_task.cancel()
                    await asyncio.sleep(1.2)
                    await self._finish_match()
                    break

                # 3. Check individual per-question timeouts
                for uid, p in list(self.players.items()):
                    if not p.get("_rt_advancing") and now >= p.get("_rt_q_deadline", now + 999):
                        await self._rt_trigger_wrong_pause(uid, "", "timeout", pool)

                await asyncio.sleep(0.10)
        except asyncio.CancelledError:
            pass
        finally:
            if self.bot_task and not self.bot_task.done():
                self.bot_task.cancel()

    async def submit_guess(self, uid: int, guess_raw: str):
        if self.config.get("mode") == "realtime":
            await self.submit_realtime_guess(uid, guess_raw)
            return
        if self.status != "playing" or uid not in self.players or not self.current_item:
            return
        p = self.players[uid]
        if p["round_solved"] or p.get("round_locked"):
            return
        is_mcq = self.config.get("question_type") == "mcq"
        ws = self.connections.get(uid)

        if is_mcq:
            choice_key = (guess_raw or "").strip().upper()
            if choice_key not in ("A", "B", "C", "D"):
                return
            p["attempts"] += 1
            p["selected_choice"] = choice_key
            p["round_locked"] = True
            is_correct = (choice_key == self.current_mcq_answer)
        else:
            p["attempts"] += 1
            is_correct = (normalize_answer(guess_raw) == normalize_answer(self.current_item["text"]))
            if is_correct:
                p["round_locked"] = True

        if is_correct:
            now = time.time()
            elapsed = max(0.1, now - self.round_start_ts)
            t_limit = float(self.config["time_limit"])
            speed_ratio = max(0.0, min(1.0, (t_limit - elapsed) / t_limit))
            p["round_solved"] = True
            p["round_time"] = round(elapsed, 2)
            p["round_score"] = int(round(1000 + 500 * speed_ratio))
            p["last_wrong"] = False

            # First solver triggers 10-second panic clock if >10s remain and opponent hasn't locked!
            panic_just_started = False
            if self.round_deadline_ts - now > 10.0 and not all(pl["round_solved"] or pl.get("round_locked") for pl in self.players.values()):
                self.round_deadline_ts = now + 10.0
                self.panic_triggered = True
                panic_just_started = True

            if ws:
                await ws.send_json({
                    "type": "guess_feedback",
                    "correct": True,
                    "guess": p.get("selected_choice") or guess_raw,
                    "locked": True,
                    "round_score": p["round_score"],
                    "elapsed": p["round_time"],
                })
            await self.broadcast("player_solved", {
                "solver_id": uid,
                "solver_nickname": p["nickname"],
                "panic_just_started": panic_just_started,
            })
        else:
            p["last_wrong"] = True
            if ws:
                await ws.send_json({
                    "type": "guess_feedback",
                    "correct": False,
                    "guess": p.get("selected_choice") or guess_raw,
                    "locked": bool(p.get("round_locked")),
                })
            await self.broadcast("player_attempt", {"uid": uid, "locked": bool(p.get("round_locked"))})

    async def _finish_match(self):
        self.status = "finished"
        plist = list(self.players.values())
        winner_id = None
        if len(plist) == 2:
            p1, p2 = plist[0], plist[1]
            if p1.get("forfeited") and not p2.get("forfeited"):
                winner_id = p2["id"]
            elif p2.get("forfeited") and not p1.get("forfeited"):
                winner_id = p1["id"]
            elif self.config["mode"] in ("hp", "realtime"):
                if p1["hp"] != p2["hp"]:
                    winner_id = p1["id"] if p1["hp"] > p2["hp"] else p2["id"]
                elif p1["total_score"] != p2["total_score"]:
                    winner_id = p1["id"] if p1["total_score"] > p2["total_score"] else p2["id"]
            else:
                if p1["total_score"] != p2["total_score"]:
                    winner_id = p1["id"] if p1["total_score"] > p2["total_score"] else p2["id"]

        # Persist W/L & ELO Rating stats to SQLite for formal (non-practice) matches
        rating_changes = {}
        if not self.is_practice:
            conn = get_db()
            try:
                has_bot = any(p["is_bot"] for p in plist)
                k_factor = 20 if has_bot else 32
                for p in plist:
                    if p["id"] > 0:
                        opp = next((x for x in plist if x["id"] != p["id"]), None)
                        my_r = int(p.get("rating", 1000) or 1000)
                        opp_r = int(opp.get("rating", 1000) or 1000) if opp else my_r
                        expected = 1.0 / (1.0 + (10.0 ** ((opp_r - my_r) / 400.0)))
                        if winner_id is None:
                            actual = 0.5
                            delta = int(round(k_factor * (actual - expected)))
                            new_r = max(600, my_r + delta)
                            conn.execute(
                                "UPDATE users SET duels_played = duels_played + 1, rating = ? WHERE id = ?",
                                (new_r, p["id"]),
                            )
                        elif p["id"] == winner_id:
                            actual = 1.0
                            delta = max(4, int(round(k_factor * (actual - expected))))
                            new_r = max(600, my_r + delta)
                            conn.execute(
                                "UPDATE users SET wins = wins + 1, duels_played = duels_played + 1, rating = ? WHERE id = ?",
                                (new_r, p["id"]),
                            )
                        else:
                            actual = 0.0
                            delta = min(-4, int(round(k_factor * (actual - expected))))
                            new_r = max(600, my_r + delta)
                            conn.execute(
                                "UPDATE users SET losses = losses + 1, duels_played = duels_played + 1, rating = ? WHERE id = ?",
                                (new_r, p["id"]),
                            )
                        p["rating"] = new_r
                        rating_changes[str(p["id"])] = {"old": my_r, "new": new_r, "delta": new_r - my_r}
                conn.commit()
            finally:
                conn.close()

        await self.broadcast("match_finished", {"winner_id": winner_id, "rating_changes": rating_changes}, reveal=True)

async def handle_ws_session(ws: WebSocketConnection):
    try:
        while not ws.closed:
            opcode, payload = await ws.recv_frame()
            if opcode == 0x8:  # Close
                break
            elif opcode == 0x9:  # Ping -> Pong
                await ws._send_frame(0xA, payload)
                continue
            elif opcode != 0x1:
                continue

            msg = json.loads(payload.decode("utf-8"))
            action = msg.get("action")

            if action == "auth":
                user = get_user_by_token(msg.get("token", ""))
                if not user:
                    await ws.send_json({"type": "error", "message": "請先設定或登入你的對決帳號與頭像！"})
                    continue
                ws.user = user
                await ws.send_json({"type": "authed", "user": serialize_user(user)})

            elif action == "list_rooms":
                open_rooms = [
                    {
                        "code": r.code,
                        "host_nickname": r.players[r.host_id]["nickname"] if r.host_id in r.players else "房主",
                        "host_avatar_image": r.players[r.host_id].get("avatar_image", "") if r.host_id in r.players else "",
                        "host_avatar_bg": r.players[r.host_id].get("avatar_bg", "#6366f1") if r.host_id in r.players else "#6366f1",
                        "host_rating": r.players[r.host_id].get("rating", 1000) if r.host_id in r.players else 1000,
                        "is_practicing": r.is_practice,
                        "mode": r.config["mode"],
                        "question_type": r.config.get("question_type", "spelling"),
                        "time_limit": r.config["time_limit"],
                        "max_rounds": r.config["max_rounds"],
                        "player_count": 1,
                    }
                    for r in ROOMS.values()
                    if (r.status == "lobby" and len(r.players) < 2) or r.is_practice
                ]
                await ws.send_json({"type": "room_list", "rooms": open_rooms})

            elif action == "create_room":
                if not ws.user:
                    await ws.send_json({"type": "error", "message": "請先登入對決帳號！"})
                    continue
                fresh_user = get_user_by_token(ws.user.get("token", "")) or ws.user
                ws.user = fresh_user
                await leave_current_room(ws)
                code = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=6))
                while code in ROOMS:
                    code = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=6))
                room = DuelRoom(code, ws.user, ws, msg.get("config") or {})
                ROOMS[code] = room
                await room.broadcast("room_joined")

            elif action == "join_room":
                if not ws.user:
                    await ws.send_json({"type": "error", "message": "請先登入對決帳號！"})
                    continue
                fresh_user = get_user_by_token(ws.user.get("token", "")) or ws.user
                ws.user = fresh_user
                code = (msg.get("code") or "").strip().upper()
                room = ROOMS.get(code)
                if not room:
                    await ws.send_json({"type": "error", "message": f"找不到房號 {code}，請確認房號是否正確！"})
                    continue
                if ws.user["id"] not in room.players:
                    was_practicing = room.is_practice
                    if was_practicing:
                        await room.stop_practice_to_lobby()
                    elif room.status != "lobby":
                        await ws.send_json({"type": "error", "message": "該房間對決已經開始！"})
                        continue
                    elif len(room.players) >= 2:
                        await ws.send_json({"type": "error", "message": "該房間人數已滿（2/2）！"})
                        continue
                    await leave_current_room(ws)
                    room.add_player(ws.user, ws)
                    if was_practicing:
                        await room.broadcast("practice_interrupted", {"challenger_nickname": ws.user["nickname"]})
                        continue
                else:
                    room.connections[ws.user["id"]] = ws
                    ws.room_code = code
                await room.broadcast("room_joined")
                if room.status == "playing" and room.config.get("mode") == "realtime" and ws.user["id"] in room.players:
                    await ws.send_json({
                        "type": "rt_next_question",
                        "prompt": room._rt_build_private_prompt(ws.user["id"]),
                        "room": room.public_state(),
                    })

            elif action == "update_config":
                room = ROOMS.get(ws.room_code or "")
                if room and ws.user and room.host_id == ws.user["id"] and room.status in ("lobby", "finished"):
                    room.status = "lobby"
                    room.config = room._sanitize_config(msg.get("config") or {})
                    for p in room.players.values():
                        p["hp"] = room.config["start_hp"]
                        p["total_score"] = 0
                    await room.broadcast("config_updated")

            elif action == "add_bot":
                room = ROOMS.get(ws.room_code or "")
                if room and ws.user and room.host_id == ws.user["id"] and room.status in ("lobby", "finished"):
                    room.is_practice = False
                    room.status = "lobby"
                    if len(room.players) < 2:
                        host_p = room.players.get(room.host_id) or {}
                        host_r = int(host_p.get("rating", 1000) or 1000)
                        diff = room.config.get("bot_difficulty", "rating")
                        bot_r = {"easy": 820, "normal": 1050, "hard": 1380}.get(diff, host_r)
                        bot = dict(random.choice(BOT_PROFILES))
                        bot["rating"] = bot_r
                        room.add_player(bot, None)
                        await room.broadcast("room_joined")

            elif action == "start_practice":
                room = ROOMS.get(ws.room_code or "")
                if room and ws.user and room.host_id == ws.user["id"]:
                    human_players = [p for p in room.players.values() if not p["is_bot"]]
                    if len(human_players) > 1:
                        await ws.send_json({"type": "error", "message": "真人對手已在房間內，可直接開始正式對決！"})
                        continue
                    await room.stop_practice_to_lobby()
                    fresh_user = get_user_by_token(ws.user.get("token", "")) or ws.user
                    ws.user = fresh_user
                    host_r = int(fresh_user.get("rating", 1000) or 1000)
                    if room.host_id in room.players:
                        room.players[room.host_id]["rating"] = host_r
                    bot = dict(random.choice(BOT_PROFILES))
                    bot["nickname"] = f"{bot['nickname']} [陪練]"
                    bot["rating"] = host_r
                    room.is_practice = True
                    room.add_player(bot, None)
                    await room.start_match()

            elif action == "stop_practice":
                room = ROOMS.get(ws.room_code or "")
                if room and ws.user and room.host_id == ws.user["id"] and room.is_practice:
                    await room.stop_practice_to_lobby()
                    await room.broadcast("room_joined")

            elif action == "remove_bot":
                room = ROOMS.get(ws.room_code or "")
                if room and ws.user and room.host_id == ws.user["id"] and room.status in ("lobby", "finished"):
                    await room.stop_practice_to_lobby()
                    await room.broadcast("room_joined")

            elif action == "start_match":
                room = ROOMS.get(ws.room_code or "")
                if room and ws.user and room.host_id == ws.user["id"] and room.status in ("lobby", "finished"):
                    await room.start_match()

            elif action == "rematch":
                room = ROOMS.get(ws.room_code or "")
                if room and ws.user and room.status == "finished":
                    if room.is_practice:
                        await room.start_match()
                    else:
                        room.status = "lobby"
                        for p in room.players.values():
                            p["hp"] = room.config["start_hp"]
                            p["total_score"] = 0
                        await room.broadcast("room_joined")

            elif action == "submit_guess":
                room = ROOMS.get(ws.room_code or "")
                if room and ws.user:
                    await room.submit_guess(ws.user["id"], msg.get("guess", ""))

            elif action == "leave_room":
                await leave_current_room(ws)
                await ws.send_json({"type": "left_room"})

    except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
        pass
    except Exception as e:
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        await leave_current_room(ws)
        await ws.close()

async def leave_current_room(ws: WebSocketConnection):
    if not ws.room_code:
        return
    code = ws.room_code
    ws.room_code = None
    room = ROOMS.get(code)
    if not room:
        return
    if ws.user:
        room.remove_player(ws.user["id"])
    human_left = [uid for uid, p in room.players.items() if not p["is_bot"] and uid in room.connections]
    if not human_left:
        if room.loop_task and not room.loop_task.done():
            room.loop_task.cancel()
        ROOMS.pop(code, None)
    else:
        await room.broadcast("player_left")

# ============================================================================
# Async HTTP Server + REST API Router
# ============================================================================
def http_response(status: int, status_text: str, headers: dict, body: bytes) -> bytes:
    lines = [f"HTTP/1.1 {status} {status_text}"]
    hdrs = {"Content-Length": str(len(body)), "Connection": "close", "Access-Control-Allow-Origin": "*"}
    hdrs.update(headers)
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    lines.append("")
    lines.append("")
    return "\r\n".join(lines).encode("utf-8") + body

def json_response(data: dict, status: int = 200) -> bytes:
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    st_text = "OK" if status == 200 else ("Bad Request" if status == 400 else ("Unauthorized" if status == 401 else "Not Found"))
    return http_response(status, st_text, {"Content-Type": "application/json; charset=utf-8"}, raw)

def handle_api_request(method: str, path: str, query: dict, headers: dict, body_bytes: bytes) -> bytes:
    auth_hdr = headers.get("authorization", "")
    token = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else query.get("token", [""])[0]

    if method == "GET" and path == "/api/bootstrap":
        accept_enc = headers.get("accept-encoding", "")
        if "gzip" in accept_enc:
            return http_response(200, "OK", {
                "Content-Type": "application/json; charset=utf-8",
                "Content-Encoding": "gzip",
                "Cache-Control": "no-cache",
            }, BOOTSTRAP_GZIP)
        return http_response(200, "OK", {"Content-Type": "application/json; charset=utf-8"}, BOOTSTRAP_RAW)

    if method == "GET" and path == "/api/item":
        item_id = query.get("id", [""])[0]
        conn = get_db()
        try:
            row = conn.execute("SELECT appearances_json FROM vocab_items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                return json_response({"error": "找不到該單字或片語"}, 404)
            return json_response({"id": item_id, "appearances": json.loads(row["appearances_json"])})
        finally:
            conn.close()

    if method == "GET" and path == "/api/question":
        exam_id = query.get("exam_id", [""])[0]
        q_no = query.get("q_no", [""])[0]
        conn = get_db()
        try:
            row = conn.execute(
                "SELECT * FROM exam_questions WHERE exam_id = ? AND q_no = ?",
                (exam_id, q_no)
            ).fetchone()
            if not row:
                return json_response({"error": f"找不到 {exam_id} 第 {q_no} 題原題"}, 404)
            # Also fetch sibling questions if part of a passage group so user can see full context cleanly
            return json_response({
                "exam_id": row["exam_id"],
                "exam_label": row["exam_label"],
                "year": row["year"],
                "is_108": bool(row["is_108"]),
                "q_no": row["q_no"],
                "section": row["section"],
                "passage": row["passage"],
                "stem": row["stem"],
                "options": json.loads(row["options_json"]),
                "answer": row["answer"],
            })
        finally:
            conn.close()

    # Parse JSON body for POST endpoints
    payload = {}
    if method == "POST" and body_bytes:
        try:
            payload = json.loads(body_bytes.decode("utf-8"))
        except Exception:
            return json_response({"error": "無效的 JSON 格式"}, 400)

    if method == "POST" and path == "/api/auth/register":
        username = (payload.get("username") or "").strip().lower()
        password = payload.get("password") or ""
        nickname = (payload.get("nickname") or username).strip()[:20]
        try:
            avatar_image = sanitize_avatar_image(payload.get("avatar_image") or "")
        except ValueError as ve:
            return json_response({"error": str(ve)}, 400)
        avatar_bg = (payload.get("avatar_bg") or "#6366f1").strip()[:16]
        if len(username) < 2 or len(password) < 3:
            return json_response({"error": "帳號至少 2 個字元，密碼至少 3 個字元"}, 400)
        new_token = secrets.token_hex(24)
        now_iso = datetime.datetime.utcnow().isoformat()
        conn = get_db()
        try:
            exists = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if exists:
                return json_response({"error": "此帳號已被註冊，請直接登入或換一個帳號"}, 400)
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, token, nickname, avatar_emoji, avatar_image, avatar_bg, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (username, hash_password(password), new_token, nickname or username, "", avatar_image, avatar_bg, now_iso)
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
            return json_response({"token": new_token, "user": serialize_user(row)})
        finally:
            conn.close()

    if method == "POST" and path == "/api/auth/login":
        username = (payload.get("username") or "").strip().lower()
        password = payload.get("password") or ""
        conn = get_db()
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ? AND password_hash = ?",
                (username, hash_password(password))
            ).fetchone()
            if not row:
                return json_response({"error": "帳號或密碼錯誤"}, 401)
            new_token = secrets.token_hex(24)
            conn.execute("UPDATE users SET token = ? WHERE id = ?", (new_token, row["id"]))
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
            mistakes = [r["item_id"] for r in conn.execute("SELECT item_id FROM mistakes WHERE user_id = ? ORDER BY added_at DESC", (row["id"],)).fetchall()]
            return json_response({"token": new_token, "user": serialize_user(row), "mistakes": mistakes})
        finally:
            conn.close()

    if method == "POST" and path == "/api/auth/guest":
        nickname = (payload.get("nickname") or "學測戰士").strip()[:20] or "學測戰士"
        try:
            avatar_image = sanitize_avatar_image(payload.get("avatar_image") or "")
        except ValueError as ve:
            return json_response({"error": str(ve)}, 400)
        avatar_bg = (payload.get("avatar_bg") or "#6366f1").strip()[:16]
        guest_uname = "guest_" + secrets.token_hex(5)
        new_token = secrets.token_hex(24)
        now_iso = datetime.datetime.utcnow().isoformat()
        conn = get_db()
        try:
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, token, nickname, avatar_emoji, avatar_image, avatar_bg, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (guest_uname, hash_password(secrets.token_hex(8)), new_token, nickname, "", avatar_image, avatar_bg, now_iso)
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
            return json_response({"token": new_token, "user": serialize_user(row), "mistakes": []})
        finally:
            conn.close()

    if method == "GET" and path == "/api/auth/me":
        user = get_user_by_token(token)
        if not user:
            return json_response({"error": "未登入"}, 401)
        conn = get_db()
        try:
            mistakes = [r["item_id"] for r in conn.execute("SELECT item_id FROM mistakes WHERE user_id = ? ORDER BY added_at DESC", (user["id"],)).fetchall()]
            return json_response({"user": serialize_user(user), "mistakes": mistakes})
        finally:
            conn.close()

    if method == "POST" and path == "/api/auth/profile":
        user = get_user_by_token(token)
        if not user:
            return json_response({"error": "未登入"}, 401)
        nickname = (payload.get("nickname") or user["nickname"]).strip()[:20] or user["nickname"]
        if "avatar_image" in payload:
            try:
                avatar_image = sanitize_avatar_image(payload.get("avatar_image") or "")
            except ValueError as ve:
                return json_response({"error": str(ve)}, 400)
        else:
            avatar_image = user.get("avatar_image", "") or ""
        avatar_bg = (payload.get("avatar_bg") or user["avatar_bg"]).strip()[:16]
        conn = get_db()
        try:
            conn.execute(
                "UPDATE users SET nickname = ?, avatar_image = ?, avatar_bg = ? WHERE id = ?",
                (nickname, avatar_image, avatar_bg, user["id"])
            )
            conn.commit()
            for r in ROOMS.values():
                if user["id"] in r.players:
                    r.players[user["id"]]["nickname"] = nickname
                    r.players[user["id"]]["avatar_image"] = avatar_image
                    r.players[user["id"]]["avatar_bg"] = avatar_bg
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
            return json_response({"user": serialize_user(row)})
        finally:
            conn.close()

    if path.startswith("/api/mistakes"):
        user = get_user_by_token(token)
        if not user:
            return json_response({"error": "未登入"}, 401)
        uid = user["id"]
        now_iso = datetime.datetime.utcnow().isoformat()
        conn = get_db()
        try:
            if method == "GET" and path == "/api/mistakes":
                rows = conn.execute("SELECT item_id, wrong_count, added_at FROM mistakes WHERE user_id = ? ORDER BY added_at DESC", (uid,)).fetchall()
                return json_response({"mistakes": [dict(r) for r in rows]})
            elif method == "POST" and path == "/api/mistakes/add":
                iid = payload.get("item_id", "")
                if iid in VOCAB_BY_ID:
                    conn.execute(
                        """INSERT INTO mistakes (user_id, item_id, wrong_count, added_at)
                           VALUES (?, ?, 1, ?)
                           ON CONFLICT(user_id, item_id) DO UPDATE SET wrong_count = wrong_count + 1, added_at = excluded.added_at""",
                        (uid, iid, now_iso)
                    )
                    conn.commit()
                mistakes = [r["item_id"] for r in conn.execute("SELECT item_id FROM mistakes WHERE user_id = ? ORDER BY added_at DESC", (uid,)).fetchall()]
                return json_response({"ok": True, "mistakes": mistakes})
            elif method == "POST" and path == "/api/mistakes/remove":
                iid = payload.get("item_id", "")
                conn.execute("DELETE FROM mistakes WHERE user_id = ? AND item_id = ?", (uid, iid))
                conn.commit()
                mistakes = [r["item_id"] for r in conn.execute("SELECT item_id FROM mistakes WHERE user_id = ? ORDER BY added_at DESC", (uid,)).fetchall()]
                return json_response({"ok": True, "mistakes": mistakes})
            elif method == "POST" and path == "/api/mistakes/sync":
                for iid in (payload.get("item_ids") or []):
                    if iid in VOCAB_BY_ID:
                        conn.execute(
                            "INSERT OR IGNORE INTO mistakes (user_id, item_id, wrong_count, added_at) VALUES (?, ?, 1, ?)",
                            (uid, iid, now_iso)
                        )
                conn.commit()
                mistakes = [r["item_id"] for r in conn.execute("SELECT item_id FROM mistakes WHERE user_id = ? ORDER BY added_at DESC", (uid,)).fetchall()]
                return json_response({"ok": True, "mistakes": mistakes})
        finally:
            conn.close()

    return json_response({"error": "API 路徑不存在"}, 404)

def serve_static_file(rel_path: str) -> bytes:
    if rel_path in ("", "/"):
        rel_path = "/index.html"
    safe_rel = os.path.normpath(rel_path.lstrip("/"))
    if safe_rel.startswith(".."):
        return http_response(403, "Forbidden", {"Content-Type": "text/plain"}, b"Forbidden")
    full_path = os.path.join(PUBLIC_DIR, safe_rel)
    if not os.path.isfile(full_path):
        # SPA fallback to index.html
        full_path = os.path.join(PUBLIC_DIR, "index.html")
        if not os.path.isfile(full_path):
            return http_response(404, "Not Found", {"Content-Type": "text/plain"}, b"Not Found")
    ctype, _ = mimetypes.guess_type(full_path)
    if not ctype:
        ctype = "application/octet-stream"
    if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
        ctype += "; charset=utf-8"
    with open(full_path, "rb") as f:
        data = f.read()
    return http_response(200, "OK", {"Content-Type": ctype, "Cache-Control": "no-cache"}, data)

async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    try:
        req_line = await asyncio.wait_for(reader.readline(), timeout=15.0)
        if not req_line:
            writer.close()
            return
        parts = req_line.decode("latin-1").strip().split(" ")
        if len(parts) < 2:
            writer.close()
            return
        method, raw_url = parts[0].upper(), parts[1]

        headers = {}
        while True:
            hline = await asyncio.wait_for(reader.readline(), timeout=10.0)
            if not hline or hline in (b"\r\n", b"\n"):
                break
            decoded = hline.decode("latin-1").strip()
            if ":" in decoded:
                k, v = decoded.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        parsed_url = urllib.parse.urlparse(raw_url)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        # Check WebSocket Upgrade handshake (`/ws`)
        if headers.get("upgrade", "").lower() == "websocket" and "sec-websocket-key" in headers:
            ws_key = headers["sec-websocket-key"]
            accept_val = base64.b64encode(hashlib.sha1((ws_key + WS_GUID).encode("ascii")).digest()).decode("ascii")
            handshake = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept_val}\r\n\r\n"
            ).encode("ascii")
            writer.write(handshake)
            await writer.drain()
            ws = WebSocketConnection(reader, writer)
            await handle_ws_session(ws)
            return

        if method == "OPTIONS":
            resp = http_response(204, "No Content", {
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, Authorization",
            }, b"")
            writer.write(resp)
            await writer.drain()
            writer.close()
            return

        content_len = int(headers.get("content-length", "0") or "0")
        body_bytes = await asyncio.wait_for(reader.readexactly(content_len), timeout=15.0) if content_len > 0 else b""

        if path == "/healthz":
            resp = http_response(200, "OK", {"Content-Type": "application/json"}, b'{"ok":true}')
        elif path.startswith("/api/"):
            resp = handle_api_request("GET" if method == "HEAD" else method, path, query, headers, body_bytes)
        else:
            resp = serve_static_file(path)

        if method == "HEAD" and b"\r\n\r\n" in resp:
            resp = resp.split(b"\r\n\r\n", 1)[0] + b"\r\n\r\n"

        writer.write(resp)
        await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass

async def main():
    port = int(os.environ.get("PORT", "8765"))
    server = await asyncio.start_server(handle_client, "0.0.0.0", port)
    print(f"[SERVER] GSAT Vocab Arena running at http://localhost:{port}")
    async with server:
        await server.serve_forever()

if __name__ == "__main__":
    asyncio.run(main())
