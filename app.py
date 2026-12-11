import json
import math
import os
import requests
import datetime
import time
from flask import Flask, jsonify, request

app = Flask(__name__)
application = app

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}" if BOT_TOKEN else ""
BOT_BRAND = os.environ.get("BOT_BRAND", "FF LIKES SHOP").strip()
BOT_USERNAME = os.environ.get("BOT_USERNAME", "").strip().lstrip("@")

# Сервер ва ключи лайк танҳо тавассути Environment Variables гузошта мешаванд
LIKE_SERVER_URL = os.environ.get("LIKE_SERVER_URL", "").strip()
LIKE_API_KEY = os.environ.get("LIKE_API_KEY", "").strip()
MASTER_API_URL = os.environ.get("MASTER_API_URL", LIKE_SERVER_URL).strip()
MASTER_API_KEY = os.environ.get("MASTER_API_KEY", LIKE_API_KEY).strip()

# Чанд лимит барои ҳар 1 сомонии пуршуда (10 с. -> 10 лимит, 50 с. -> 50 лимит)
LIMIT_PER_SOMONI = float(os.environ.get("LIMIT_PER_SOMONI", "1.0"))

# Бонуси рефералӣ (бо сомонӣ) барои ҳар дӯсти нави воридшуда (0.50 с. = 50 дирам; метавонед дар Vercel иваз кунед)
REFERRAL_BONUS_SOMONI = float(os.environ.get("REFERRAL_BONUS_SOMONI", "0.33"))
# Фоизи мукофот аз пуркунии баланси дӯст (масалан 10% = 0.10)
REFERRAL_TOPUP_PERCENT = float(os.environ.get("REFERRAL_TOPUP_PERCENT", "0.10"))

# Нархи 200 лайк = 2.00 сомонӣ (аз 10.00 с. пас аз хариди 200 лайк 8.00 с. мемонад)
PRICE_PER_200_LIKES = float(os.environ.get("PRICE_PER_200_LIKES", "2.00"))
PRICE_PER_100_LIKES = PRICE_PER_200_LIKES / 2.0
# Тахфиф: аз 800 то 19999 лайк = 13% (0.13); аз 20000 то 40000 лайк = 35% (0.35)
DISCOUNT_MIN_LIKES = int(os.environ.get("DISCOUNT_MIN_LIKES", "800"))
DISCOUNT_PERCENT = float(os.environ.get("DISCOUNT_PERCENT", "0.13"))
HIGH_DISCOUNT_MIN_LIKES = int(os.environ.get("HIGH_DISCOUNT_MIN_LIKES", "20000"))
HIGH_DISCOUNT_PERCENT = float(os.environ.get("HIGH_DISCOUNT_PERCENT", "0.35"))

INITIAL_USER_BALANCE = float(os.environ.get("INITIAL_USER_BALANCE", "0.0"))
INITIAL_USER_LIMIT = int(os.environ.get("INITIAL_USER_LIMIT", "0"))

LIKE_PACKAGES = [
    200,
    400,
    600,
    800,
    1000,
    1400,
    2000,
    3000,
    5000,
    6600,
    10000,
    13400,
    20000,
    24000,
    30000,
    40000,
]


def calc_package_price(likes: int) -> float:
    base_price = (int(likes) / 200.0) * PRICE_PER_200_LIKES
    if int(likes) >= HIGH_DISCOUNT_MIN_LIKES and HIGH_DISCOUNT_PERCENT > 0:
        return round(base_price * (1.0 - HIGH_DISCOUNT_PERCENT), 2)
    if int(likes) >= DISCOUNT_MIN_LIKES and DISCOUNT_PERCENT > 0:
        return round(base_price * (1.0 - DISCOUNT_PERCENT), 2)
    return round(base_price, 2)


def calc_package_reqs(likes: int) -> int:
    # 1 дархост (API call) = 100 лайк, бинобар ин барои 200 лайк = 2 дархост (2 лимит) лозим аст
    return max(1, int(math.ceil(int(likes) / 100.0)))


def calc_limit_from_amount(amount: float) -> int:
    return max(0, int(math.floor(amount * LIMIT_PER_SOMONI)))


def is_autolike_package(likes: int) -> bool:
    return int(likes) >= 400


def calc_autolike_days(likes: int) -> int:
    # Ҳар рӯз тақрибан 200 лайк (1 дархост/рӯз), масалан 400 лайк = 2 рӯз
    return max(1, int(math.ceil(int(likes) / 200.0)))


def build_like_menu_keyboard() -> dict:
    rows = []
    for likes in LIKE_PACKAGES:
        price = calc_package_price(likes)
        if is_autolike_package(likes):
            days = calc_autolike_days(likes)
            label = f"🔄 {likes} лайк • {days}р. — {price:.2f} с."
        else:
            label = f"⚡ {likes} лайк • 1р. — {price:.2f} с."
        rows.append([{"text": label, "callback_data": f"pack_{likes}"}])
    rows.append([{"text": "⬅️ Бозгашт", "callback_data": "back_main"}])
    return {"inline_keyboard": rows}


ADMIN_ID = os.environ.get("ADMIN_ID", "").strip()
ADMIN_CHAT_URL = os.environ.get("ADMIN_CHAT_URL", "https://t.me/parnetka").strip()
MIN_TOPUP_AMOUNT = float(os.environ.get("MIN_TOPUP_AMOUNT", "10"))
PAYMENT_BANK = os.environ.get("PAYMENT_BANK", "Душанбе Сити").strip()
PAYMENT_HOLDER = os.environ.get("PAYMENT_HOLDER", "@parnetka").strip()
PAYMENT_CARD = os.environ.get("PAYMENT_CARD", "9762000208700509").strip()

# Линки сурати роҳнамои DC бо ишораҳо (дар Vercel -> PAYMENT_GUIDE_PHOTO_URL гузоред)
PAYMENT_GUIDE_PHOTO_URL = os.environ.get("PAYMENT_GUIDE_PHOTO_URL", "").strip()

DEFAULT_RULES_TEXT = (
    "📜 <b>Қоидаҳо ва шартҳои истифодаи {brand}:</b>\n\n"
    "1. <b>Маҳдудияти 24 соат:</b> Барои ҳар як ID-и Free Fire танҳо дар <b>24 соат як бор</b> лайк зада мешавад.\n"
    "2. <b>Санҷиши ID:</b> ID-и Free Fire-ро бодиққат ворид кунед; масъулияти хато бар дӯши корбар аст.\n"
    "3. <b>Бастаҳо ва лимит:</b> Бастаҳо аз <b>200 лайк (2.00 с.)</b> то <b>40000 лайк (260.00 с. бо 35% тахфиф аз 20000 лайк; аз 800 лайк 13% тахфиф)</b> пешниҳод мешаванд.\n"
    "4. <b>Пуркунии баланс ва лимит:</b> Ҳангоми пуркунии баланс ба таври худкор мувофиқи маблағ лимит низ илова мешавад.\n"
    "5. <b>Баргашти маблағ:</b> Маблағ барои фармоишҳои бомуваффақият иҷрошуда баргардонида намешавад.\n"
    "6. <b>Амният ва одоб:</b> Спам, дархостҳои пайдарпай ё кӯшиши сӯиистифода боиси баста шудани дастрасӣ мегардад."
).format(brand=BOT_BRAND)
RULES_TEXT = os.environ.get("RULES_TEXT", DEFAULT_RULES_TEXT).strip()

UPSTASH_REDIS_REST_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
UPSTASH_REDIS_REST_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "").strip()
REDIS_STATE_KEY = os.environ.get("REDIS_STATE_KEY", "ff_likes_shop_persistent_state").strip()

STATE_FILE = os.environ.get("STATE_FILE", "/tmp/ff_likes_shop_persistent_state.json")

REMOVE_KEYBOARD = {
    "remove_keyboard": True,
}


def build_main_keyboard() -> dict:
    clean_url = ADMIN_CHAT_URL.lstrip("@")
    if clean_url and not clean_url.startswith(("http://", "https://")):
        clean_url = f"https://t.me/{clean_url}"
    admin_btn = {"text": "🆘 Админ", "url": clean_url} if clean_url else {"text": "🆘 Админ", "callback_data": "menu_admin"}
    return {
        "inline_keyboard": [
            [
                {"text": "❤️ Лайки FF", "callback_data": "menu_ff_likes"},
                {"text": "💰 Пур кардан", "callback_data": "menu_topup"},
            ],
            [
                {"text": "💳 Баланси ман", "callback_data": "menu_balance"},
                {"text": "👤 Профили ман", "callback_data": "menu_profile"},
            ],
            [
                {"text": "👥 Реферал", "callback_data": "menu_referral"},
                {"text": "📜 Қонунҳо", "callback_data": "menu_rules"},
            ],
            [
                admin_btn,
            ],
        ]
    }


MAIN_INLINE_KEYBOARD = build_main_keyboard()

LIKE_MENU_INLINE_KEYBOARD = build_like_menu_keyboard()

BACK_ONLY_INLINE_KEYBOARD = {
    "inline_keyboard": [
        [{"text": "⬅️ Бозгашт", "callback_data": "back_main"}],
    ]
}


def build_topup_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [{"text": "✅ Пардохт кардам", "callback_data": "topup_paid"}],
            [{"text": "⬅️ Бозгашт", "callback_data": "back_main"}],
        ]
    }


def _redis_enabled() -> bool:
    return bool(UPSTASH_REDIS_REST_URL and UPSTASH_REDIS_REST_TOKEN)


def _redis_get(key: str) -> str | None:
    resp = requests.get(
        f"{UPSTASH_REDIS_REST_URL}/get/{key}",
        headers={"Authorization": f"Bearer {UPSTASH_REDIS_REST_TOKEN}"},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    return data.get("result")


def _redis_set(key: str, value: str) -> None:
    resp = requests.post(
        f"{UPSTASH_REDIS_REST_URL}/set/{key}",
        headers={"Authorization": f"Bearer {UPSTASH_REDIS_REST_TOKEN}"},
        data=value.encode("utf-8"),
        timeout=10,
    )
    resp.raise_for_status()


def _normalize_user_record(rec: dict | None) -> dict:
    if not isinstance(rec, dict):
        rec = {}
    has_initialized = bool(rec.get("initialized", False)) or ("balance" in rec)
    raw_bal = rec.get("balance", INITIAL_USER_BALANCE if not has_initialized else 0.0)
    try:
        bal = round(float(raw_bal), 2)
    except Exception:
        bal = INITIAL_USER_BALANCE if not has_initialized else 0.0

    default_lim = INITIAL_USER_LIMIT if not has_initialized else 0
    try:
        lim_total = int(rec.get("limit_total", default_lim))
    except Exception:
        lim_total = default_lim
    try:
        lim_used = int(rec.get("limit_used", 0))
    except Exception:
        lim_used = 0

    return {
        "initialized": True,
        "balance": bal,
        "limit_total": max(0, lim_total),
        "limit_used": max(0, lim_used),
        "orders_count": int(rec.get("orders_count", 0)),
        "step": rec.get("step"),
        "pending_likes": int(rec.get("pending_likes", 0)),
        "pending_price": float(rec.get("pending_price", 0.0)),
        "pending_reqs": int(rec.get("pending_reqs", 0)),
        "pending_topup": float(rec.get("pending_topup", 0.0)),
        "pending_order_code": str(rec.get("pending_order_code", "")),
        "referred_by": str(rec.get("referred_by", "")).strip(),
        "referrals_count": int(rec.get("referrals_count", 0)),
        "referral_earned": round(float(rec.get("referral_earned", 0.0)), 2),
    }


def get_user_remaining_limit(user: dict) -> int:
    total = int(user.get("limit_total", 0))
    used = int(user.get("limit_used", 0))
    return max(0, total - used)


def _normalize_state(data: dict | None) -> dict:
    if not isinstance(data, dict):
        data = {}
    raw_users = data.get("users", {}) if isinstance(data.get("users"), dict) else {}
    norm_users = {}
    for uid_key, u_val in raw_users.items():
        norm_users[str(uid_key)] = _normalize_user_record(u_val)
    raw_cd = data.get("uid_like_cooldowns", {}) if isinstance(data.get("uid_like_cooldowns"), dict) else {}
    norm_cd = {}
    for uid_k, ts_v in raw_cd.items():
        try:
            norm_cd[str(uid_k).strip()] = float(ts_v)
        except Exception:
            pass

    raw_jobs = data.get("auto_like_jobs", [])
    norm_jobs = raw_jobs if isinstance(raw_jobs, list) else []

    return {
        "reseller_used": int(data.get("reseller_used", 0)),
        "order_counter": int(data.get("order_counter", 1000)),
        "bot_username": str(data.get("bot_username", "")).strip().lstrip("@"),
        "users": norm_users,
        "api_clients": data.get("api_clients", {}) if isinstance(data.get("api_clients"), dict) else {},
        "uid_like_cooldowns": norm_cd,
        "auto_like_jobs": norm_jobs,
    }


def _load_file_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return _normalize_state({})
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return _normalize_state(json.load(f))
    except Exception:
        return _normalize_state({})


def _save_file_state(state: dict) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)


def load_state() -> dict:
    if _redis_enabled():
        try:
            raw = _redis_get(REDIS_STATE_KEY)
            if raw:
                data = json.loads(raw) if isinstance(raw, str) else raw
                return _normalize_state(data)
            return _load_file_state()
        except Exception:
            return _load_file_state()
    return _load_file_state()


def save_state(state: dict) -> None:
    payload = _normalize_state(state)
    if _redis_enabled():
        try:
            _redis_set(REDIS_STATE_KEY, json.dumps(payload, ensure_ascii=False))
            return
        except Exception:
            pass
    _save_file_state(payload)


def get_bot_username(state: dict) -> str:
    if BOT_USERNAME:
        return BOT_USERNAME
    cached = str(state.get("bot_username", "")).strip().lstrip("@")
    if cached:
        return cached
    if not TG_API:
        return ""
    try:
        resp = requests.get(f"{TG_API}/getMe", timeout=8)
        data = resp.json()
        if isinstance(data, dict) and data.get("ok"):
            uname = str(data.get("result", {}).get("username", "")).strip().lstrip("@")
            if uname:
                state["bot_username"] = uname
                save_state(state)
                return uname
    except Exception:
        pass
    return ""


def get_user(state: dict, tg_user_id: int) -> dict:
    uid_key = str(tg_user_id)
    if uid_key not in state["users"]:
        state["users"][uid_key] = _normalize_user_record({
            "initialized": True,
            "balance": INITIAL_USER_BALANCE,
            "limit_total": INITIAL_USER_LIMIT,
            "limit_used": 0,
            "orders_count": 0,
            "step": None,
            "pending_likes": 0,
            "pending_price": 0.0,
            "pending_reqs": 0,
            "pending_topup": 0.0,
            "pending_order_code": "",
            "referred_by": "",
            "referrals_count": 0,
            "referral_earned": 0.0,
        })
    else:
        state["users"][uid_key] = _normalize_user_record(state["users"][uid_key])
    return state["users"][uid_key]


def apply_referral_topup_bonus(state: dict, target_uid_str: str, topup_amount: float) -> tuple[str, float]:
    """Агар корбар тавассути реферал омада бошад, ба даъваткунанда фоизи мукофот медиҳад."""
    if REFERRAL_TOPUP_PERCENT <= 0 or topup_amount <= 0:
        return "", 0.0
    target_u = state.get("users", {}).get(str(target_uid_str))
    if not isinstance(target_u, dict):
        return "", 0.0
    ref_id = str(target_u.get("referred_by", "")).strip()
    if not ref_id or not ref_id.isdigit() or ref_id == str(target_uid_str):
        return "", 0.0
    if ref_id not in state.get("users", {}):
        return "", 0.0

    bonus = round(topup_amount * REFERRAL_TOPUP_PERCENT, 2)
    if bonus <= 0:
        return "", 0.0

    ref_user = get_user(state, int(ref_id))
    ref_user["balance"] = round(float(ref_user.get("balance", 0.0)) + bonus, 2)
    ref_user["referral_earned"] = round(float(ref_user.get("referral_earned", 0.0)) + bonus, 2)
    add_lim = calc_limit_from_amount(bonus)
    if add_lim > 0:
        ref_user["limit_total"] = int(ref_user.get("limit_total", 0)) + add_lim
    return ref_id, bonus


def create_topup_order_code(state: dict, tg_user_id: int) -> str:
    next_num = int(state.get("order_counter", 1000)) + 1
    state["order_counter"] = next_num
    return f"ORD-{next_num}-{tg_user_id}"


def send_message(chat_id: int, text: str, reply_markup: dict | None = None) -> dict | None:
    if not TG_API:
        return None
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": reply_markup if reply_markup is not None else MAIN_INLINE_KEYBOARD,
    }
    try:
        resp = requests.post(f"{TG_API}/sendMessage", json=payload, timeout=10)
        return resp.json()
    except Exception:
        return None


def send_photo(chat_id: int, photo_url: str, caption: str, reply_markup: dict | None = None) -> dict | None:
    if not TG_API or not photo_url:
        return send_message(chat_id, caption, reply_markup)
    payload = {
        "chat_id": chat_id,
        "photo": photo_url,
        "caption": caption,
        "parse_mode": "HTML",
        "reply_markup": reply_markup if reply_markup is not None else MAIN_INLINE_KEYBOARD,
    }
    try:
        resp = requests.post(f"{TG_API}/sendPhoto", json=payload, timeout=12)
        data = resp.json()
        if isinstance(data, dict) and data.get("ok"):
            return data
    except Exception:
        pass
    return send_message(chat_id, caption, reply_markup)


def edit_message(chat_id: int, message_id: int, text: str, reply_markup: dict | None = None) -> dict | None:
    if not TG_API or not message_id:
        return None
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": reply_markup if reply_markup is not None else MAIN_INLINE_KEYBOARD,
    }
    try:
        resp = requests.post(f"{TG_API}/editMessageText", json=payload, timeout=10)
        data = resp.json()
        if isinstance(data, dict) and data.get("ok"):
            return data
    except Exception:
        pass
    return send_message(chat_id, text, reply_markup)


def delete_message(chat_id: int, message_id: int) -> None:
    if not TG_API or not message_id:
        return
    try:
        requests.post(
            f"{TG_API}/deleteMessage",
            json={"chat_id": chat_id, "message_id": message_id},
            timeout=10,
        )
    except Exception:
        pass


def clear_bottom_keyboard(chat_id: int) -> None:
    res = send_message(chat_id, "⌨️", REMOVE_KEYBOARD)
    if isinstance(res, dict) and res.get("ok"):
        msg_id = res.get("result", {}).get("message_id")
        if msg_id:
            delete_message(chat_id, msg_id)


def answer_callback(callback_query_id: str, text: str | None = None) -> None:
    if not TG_API or not callback_query_id:
        return
    payload = {"callback_query_id": callback_query_id}
    if text:
        payload["text"] = text
    try:
        requests.post(f"{TG_API}/answerCallbackQuery", json=payload, timeout=10)
    except Exception:
        pass


def forward_message(to_chat_id: int, from_chat_id: int, message_id: int) -> None:
    if not TG_API:
        return
    try:
        requests.post(
            f"{TG_API}/forwardMessage",
            json={
                "chat_id": to_chat_id,
                "from_chat_id": from_chat_id,
                "message_id": message_id,
            },
            timeout=10,
        )
    except Exception:
        pass


def get_like_api_config() -> tuple[str, str]:
    srv = (os.environ.get("LIKE_SERVER_URL") or os.environ.get("MASTER_API_URL") or "").strip()
    key = (os.environ.get("LIKE_API_KEY") or os.environ.get("MASTER_API_KEY") or "").strip()
    return srv, key


def _extract_likes_before(data: dict) -> int | None:
    for k in ("LikesbeforeCommand", "likes_before", "before", "BeforeLikes", "likesBefore"):
        if k in data and data[k] is not None:
            try:
                return int(data[k])
            except Exception:
                pass
    return None


def _extract_likes_after(data: dict) -> int | None:
    for k in ("LikesafterCommand", "likes_after", "after", "AfterLikes", "likesAfter"):
        if k in data and data[k] is not None:
            try:
                return int(data[k])
            except Exception:
                pass
    return None


def _extract_likes_sent(data: dict, before_val: int | None, after_val: int | None) -> int:
    for k in ("LikesGivenByAPI", "likes_sent", "likes_given", "sent", "LikesAdded", "likesAdded"):
        if k in data and data[k] is not None:
            try:
                return max(0, int(data[k]))
            except Exception:
                pass
    if before_val is not None and after_val is not None:
        return max(0, after_val - before_val)
    return 0


def _extract_player_nickname(data: dict) -> str:
    for k in ("PlayerNickname", "nickname", "player_name", "name", "NickName", "nick"):
        val = data.get(k)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def _extract_player_region(data: dict) -> str:
    for k in ("PlayerRegion", "region", "player_region", "server", "Region"):
        val = data.get(k)
        if val is not None and str(val).strip():
            return str(val).strip()
    return "RU"


def call_master_api(ff_uid: str) -> dict:
    srv, key = get_like_api_config()
    if not srv or not key:
        return {"error": "LIKE_SERVER_URL ё LIKE_API_KEY дар Environment Variables гузошта нашудааст"}
    try:
        resp = requests.get(
            srv,
            params={"key": key, "uid": ff_uid},
            timeout=25,
        )
        try:
            payload = resp.json()
        except Exception:
            return {"error": f"Ҷавоби нодурусти сервер (HTTP {resp.status_code})"}

        if not isinstance(payload, dict):
            return {"error": "Ҷавоби нодурусти сервер"}

        # Агар сервер статус ё паёми хато баргардонад
        status_str = str(payload.get("status", "")).strip().lower()
        if status_str in ("error", "fail", "failed"):
            return {"error": str(payload.get("error") or payload.get("message") or "Хатогӣ аз сервери лайк")}

        if resp.status_code >= 400 and "LikesGivenByAPI" not in payload and "likes_sent" not in payload:
            return {"error": str(payload.get("error") or payload.get("message") or f"HTTP {resp.status_code}")}

        return payload
    except Exception as e:
        return {"error": str(e)}


def main_menu_text(first_name: str, tg_user_id: int) -> str:
    clean_name = (first_name or "корбар").strip()
    pct = int(round(REFERRAL_TOPUP_PERCENT * 100))
    return (
        f"🔥 <b>{BOT_BRAND}</b> — Лайки 100% расмӣ ва фаврии Free Fire!\n"
        f"Салом, <b>{clean_name}</b>! 🆔 <code>{tg_user_id}</code>\n\n"
        f"⚡ <b>200 лайк дар 10 сония</b> (ҳамагӣ {PRICE_PER_200_LIKES:.2f} с.)\n"
        f"🔄 <b>Авто-лайк (400–40 000):</b> ҳар рӯз худкор лайк меравад!\n"
        f"🎁 <b>Бонус:</b> Дӯстонро даъват кунед — <b>+{REFERRAL_BONUS_SOMONI:.2f} с.</b> ва <b>{pct}%</b> аз пуркунии онҳо гиред!\n\n"
        f"👇 Бахши дилхоҳро интихоб кунед:"
    )


def execute_like_order(
    chat_id: int,
    tg_user_id: int,
    ff_uid: str,
    likes: int,
    price: float,
    needed_reqs: int,
) -> None:
    state = load_state()
    user = get_user(state, tg_user_id)

    user_remaining = get_user_remaining_limit(user)
    if user_remaining <= 0:
        user["step"] = None
        save_state(state)
        send_message(
            chat_id,
            "⛔ <b>Лимити шахсии шумо тамом шуд</b>\n"
            "Барои зиёд кардани лимит ва баланс бахши <b>💰 Пур кардан</b>-ро истифода баред.",
            MAIN_INLINE_KEYBOARD,
        )
        return

    if user_remaining < needed_reqs:
        user["step"] = None
        save_state(state)
        send_message(
            chat_id,
            f"⚠️ <b>Лимити шумо нокифоя аст</b>\n"
            f"Барои ин фармоиш <b>{needed_reqs}</b> лимит лозим аст, аммо дар ҳисоби шумо <b>{user_remaining}</b> лимит боқӣ мондааст.",
            MAIN_INLINE_KEYBOARD,
        )
        return

    balance = float(user.get("balance", 0.0))
    if balance < price:
        user["step"] = None
        save_state(state)
        send_message(
            chat_id,
            f"❌ <b>Маблағ кофӣ нест</b>\n"
            f"• Лозим: <b>{price:.2f} с.</b>\n"
            f"• Баланси шумо: <b>{balance:.2f} с.</b>",
            MAIN_INLINE_KEYBOARD,
        )
        return

    now_ts = time.time()
    cooldown_sec = 24 * 3600
    uid_cds = state.setdefault("uid_like_cooldowns", {})
    last_like_ts = uid_cds.get(str(ff_uid))
    if isinstance(last_like_ts, (int, float)) and (now_ts - float(last_like_ts)) < cooldown_sec:
        rem_sec = max(1, int(cooldown_sec - (now_ts - float(last_like_ts))))
        rem_h = rem_sec // 3600
        rem_m = (rem_sec % 3600) // 60
        user["step"] = None
        save_state(state)
        send_message(
            chat_id,
            f"⏳ <b>Ба ин ID аллакай дар 24 соати охир лайк зада шудааст!</b>\n"
            f"🆔 UID: <code>{ff_uid}</code>\n"
            f"🕒 То имкони лайки навбатӣ: <b>{rem_h} соат {rem_m} дақиқа</b> монд.\n"
            f"💳 Баланс ва лимити шумо бетағйир монд (беҳуда сарф нашуд).",
            MAIN_INLINE_KEYBOARD,
        )
        return

    def _render_progress_bar(pct: int) -> str:
        clamped = max(1, min(100, int(pct)))
        filled = max(1, min(10, round(clamped / 10)))
        return "▓" * filled + "░" * (10 - filled)

    def _update_progress(msg_id: int | None, pct: int, stage_text: str) -> int | None:
        bar = _render_progress_bar(pct)
        body = (
            f"⏳ <b>Ирсоли лайк ба Free Fire...</b>\n"
            f"🆔 UID: <code>{ff_uid}</code>\n"
            f"📊 Пешравӣ: <b>{pct}%</b>\n"
            f"<code>[{bar}]</code>\n"
            f"🔄 {stage_text}"
        )
        if msg_id:
            edit_message(chat_id, msg_id, body, {"inline_keyboard": []})
            return msg_id
        sent_res = send_message(chat_id, body, {"inline_keyboard": []})
        if isinstance(sent_res, dict) and sent_res.get("ok"):
            return sent_res.get("result", {}).get("message_id")
        return None

    progress_msg_id = _update_progress(None, 1, "Омодасозии дархости лайк...")
    time.sleep(1.5)
    progress_msg_id = _update_progress(progress_msg_id, 35, "Пайвастшавӣ ба сервер ва ирсоли лайк...")

    success_reqs = 0
    total_likes_given = 0
    first_before: int | None = None
    last_after: int | None = None
    player_nickname = ""
    player_region = "RU"
    last_error = ""

    # Барои бастаи якбораи 200 лайк мисли app-1.py аз needed_reqs истифода мебарем,
    # то сервери API якбора пурра (~199-200 лайк) фиристад ва бархӯрд нашавад
    reqs_to_send_now = 2 if is_autolike_package(likes) else max(1, needed_reqs)

    for req_idx in range(reqs_to_send_now):
        if req_idx > 0:
            progress_msg_id = _update_progress(
                progress_msg_id,
                70,
                "Интизорӣ пеш аз дархости навбатӣ (2.0 с.)...",
            )
            time.sleep(2.0)
        api_res = call_master_api(ff_uid)
        if isinstance(api_res, dict) and "error" not in api_res:
            b_val = _extract_likes_before(api_res)
            a_val = _extract_likes_after(api_res)
            s_val = _extract_likes_sent(api_res, b_val, a_val)

            nick_val = _extract_player_nickname(api_res)
            if nick_val and not player_nickname:
                player_nickname = nick_val
            player_region = _extract_player_region(api_res)

            if first_before is None and b_val is not None:
                first_before = b_val
            if a_val is not None:
                last_after = a_val

            # Мисли app-1.py: агар сервер ҷавоби муваффақ баргардонад, дархост иҷрошуда ҳисоб мешавад
            if s_val > 0 or b_val is not None or a_val is not None or str(api_res.get("status", "")).lower() in ("success", "ok"):
                success_reqs += 1
                total_likes_given += s_val
                if last_after is None and first_before is not None and total_likes_given > 0:
                    last_after = first_before + total_likes_given
            else:
                last_error = str(api_res.get("message") or "Лайк зада нашуд (эҳтимол лимити 24 соатаи ID пур аст)")
        else:
            last_error = str(api_res.get("error") if isinstance(api_res, dict) else "Сервер ҷавоб надод")

    progress_msg_id = _update_progress(progress_msg_id, 100, "Анҷом ёфт! Натиҷа омода шуд.")
    if progress_msg_id:
        delete_message(chat_id, progress_msg_id)

    if success_reqs > 0 and total_likes_given > 0:
        uid_cds[str(ff_uid)] = now_ts
        user["orders_count"] = int(user.get("orders_count", 0)) + 1
        user["step"] = None

        time_str = datetime.datetime.fromtimestamp(now_ts).strftime("%H:%M")

        if is_autolike_package(likes):
            total_days = calc_autolike_days(likes)
            rem_days = max(0, total_days - 1)
            user["limit_used"] = int(user.get("limit_used", 0)) + needed_reqs
            state["reseller_used"] = int(state.get("reseller_used", 0)) + success_reqs
            user["balance"] = round(max(0.0, balance - price), 2)

            if rem_days > 0:
                jobs = state.setdefault("auto_like_jobs", [])
                jobs.append({
                    "chat_id": chat_id,
                    "tg_user_id": tg_user_id,
                    "ff_uid": str(ff_uid),
                    "package_likes": int(likes),
                    "total_days": total_days,
                    "remaining_days": rem_days,
                    "daily_likes": 200,
                    "schedule_time": time_str,
                    "next_run_ts": now_ts + 24 * 3600,
                    "nickname": player_nickname,
                    "region": player_region,
                })

            save_state(state)

            new_rem = get_user_remaining_limit(user)
            new_tot = int(user.get("limit_total", 0))

            name_line = f"👤 Ном: <b>{player_nickname}</b>\n" if player_nickname else ""
            region_line = f"🌍 Регион: <b>{player_region}</b>\n"
            before_line = f"📉 Пеш аз лайк буд: <b>{first_before}</b>\n" if first_before is not None else ""
            after_line = f"📈 Баъд аз лайк шуд: <b>{last_after}</b>\n" if last_after is not None else ""

            send_message(
                chat_id,
                f"✅ <b>Авто-лайк фаъол шуд!</b>\n"
                f"🆔 UID: <code>{ff_uid}</code>\n"
                f"{name_line}"
                f"{region_line}"
                f"{before_line}"
                f"{after_line}"
                f"❤️ Имрӯз рафт: <b>+{total_likes_given}</b> лайк (ҳамагӣ баста: <b>{likes}</b> лайк)\n"
                f"🔄 Ин ID ҳар рӯз соати <b>{time_str}</b> худкор <b>200 лайк</b> мегирад (дар давоми <b>{total_days}</b> рӯз то тамом шудани <b>{likes}</b> лайк).\n"
                f"⏳ Рӯзҳои боқимондаи авто-лайк: <b>{rem_days}</b> рӯз\n"
                f"💸 Сарф шуд: <b>{price:.2f} с.</b> (лимити гирифташуда: <b>{needed_reqs}</b>)\n"
                f"💳 Баланси боқимонда: <b>{user['balance']:.2f} с.</b>\n"
                f"📉 Лимити боқимонда: <b>{new_rem}</b> / {new_tot}\n\n"
                f"🎁 <i>Дӯстонро даъват кунед ва лайки ройгон гиред -> бахши 👥 Реферал!</i>",
                MAIN_INLINE_KEYBOARD,
            )
        else:
            charged_reqs = min(needed_reqs, max(success_reqs, reqs_to_send_now))
            user["limit_used"] = int(user.get("limit_used", 0)) + charged_reqs
            state["reseller_used"] = int(state.get("reseller_used", 0)) + success_reqs
            actual_price = price
            user["balance"] = round(max(0.0, balance - actual_price), 2)
            save_state(state)

            new_rem = get_user_remaining_limit(user)
            new_tot = int(user.get("limit_total", 0))

            name_line = f"👤 Ном: <b>{player_nickname}</b>\n" if player_nickname else ""
            region_line = f"🌍 Регион: <b>{player_region}</b>\n"
            before_line = f"📉 Пеш аз лайк буд: <b>{first_before}</b>\n" if first_before is not None else ""
            after_line = f"📈 Баъд аз лайк шуд: <b>{last_after}</b>\n" if last_after is not None else ""

            send_message(
                chat_id,
                f"✅ <b>Натиҷаи ирсоли лайк!</b>\n"
                f"🆔 UID: <code>{ff_uid}</code>\n"
                f"{name_line}"
                f"{region_line}"
                f"{before_line}"
                f"{after_line}"
                f"❤️ Аз бот рафт: <b>+{total_likes_given}</b> лайк\n"
                f"💸 Сарф шуд: <b>{actual_price:.2f} с.</b>\n"
                f"💳 Баланси боқимонда: <b>{user['balance']:.2f} с.</b>\n"
                f"📉 Лимити боқимонда: <b>{new_rem}</b> / {new_tot}\n\n"
                f"🎁 <i>Дӯстонро даъват кунед ва лайки ройгон гиред -> бахши 👥 Реферал!</i>",
                MAIN_INLINE_KEYBOARD,
            )
    else:
        user["step"] = None
        save_state(state)
        err_detail = f"\nСабаб: <code>{last_error}</code>" if last_error else ""
        send_message(
            chat_id,
            f"⚠️ <b>Лайк ирсол нашуд</b>{err_detail}\n"
            "💳 Баланс ва лимити шумо беҳуда сарф нашуд (бетағйир монд).",
            MAIN_INLINE_KEYBOARD,
        )


@app.route("/", methods=["GET"])
def home():
    return f"{BOT_BRAND} webhook is active."


@app.route("/reseller-api", methods=["GET", "POST"])
def reseller_api():
    client_key = (request.values.get("key") or "").strip()
    ff_uid = (request.values.get("uid") or "").strip()

    if not client_key:
        return jsonify({"status": "error", "error": "Missing API key"}), 401

    if not ff_uid or not ff_uid.isdigit():
        return jsonify({"status": "error", "error": "UID must be a numeric string"}), 400

    state = load_state()
    api_clients = state.get("api_clients", {})
    client_info = api_clients.get(client_key)

    if not isinstance(client_info, dict):
        return jsonify({"status": "error", "error": "Invalid API key"}), 403

    client_limit = int(client_info.get("limit", 0))
    client_used = int(client_info.get("used", 0))
    client_remaining = max(0, client_limit - client_used)

    if client_remaining <= 0:
        return jsonify({
            "status": "error",
            "error": "Client limit exceeded",
            "limit": client_limit,
            "used": client_used,
            "remaining": 0,
        }), 429

    api_res = call_master_api(ff_uid)
    if not isinstance(api_res, dict) or "error" in api_res:
        return jsonify({
            "status": "error",
            "error": api_res.get("error", "Upstream API error") if isinstance(api_res, dict) else "Upstream API error",
        }), 502

    client_info["used"] = client_used + 1
    api_clients[client_key] = client_info
    state["api_clients"] = api_clients
    state["reseller_used"] = int(state.get("reseller_used", 0)) + 1
    save_state(state)

    new_client_remaining = max(0, client_limit - int(client_info["used"]))

    return jsonify({
        "status": "success",
        "uid": ff_uid,
        "LikesGivenByAPI": api_res.get("LikesGivenByAPI", 0),
        "LikesbeforeCommand": api_res.get("LikesbeforeCommand"),
        "LikesafterCommand": api_res.get("LikesafterCommand"),
        "PlayerNickname": api_res.get("PlayerNickname"),
        "PlayerLevel": api_res.get("PlayerLevel"),
        "PlayerRegion": api_res.get("PlayerRegion"),
        "client_limit": client_limit,
        "client_used": int(client_info["used"]),
        "client_remaining": new_client_remaining,
    }), 200


@app.route("/cron/autolike", methods=["GET", "POST"])
def cron_autolike():
    cron_secret = os.environ.get("CRON_SECRET", "").strip()
    if cron_secret:
        auth_header = (request.headers.get("Authorization") or "").strip()
        q_secret = (request.args.get("secret") or "").strip()
        if auth_header != f"Bearer {cron_secret}" and q_secret != cron_secret:
            return jsonify({"status": "error", "error": "Unauthorized"}), 401

    state = load_state()
    jobs = state.get("auto_like_jobs", [])
    if not isinstance(jobs, list) or not jobs:
        return jsonify({"status": "ok", "processed": 0, "remaining_jobs": 0}), 200

    now_ts = time.time()
    processed = 0
    kept_jobs = []
    uid_cds = state.setdefault("uid_like_cooldowns", {})

    for job in jobs:
        if not isinstance(job, dict):
            continue
        rem_days = int(job.get("remaining_days", 0))
        next_ts = float(job.get("next_run_ts", 0.0))
        if rem_days <= 0:
            continue
        if now_ts < next_ts:
            kept_jobs.append(job)
            continue

        ff_uid = str(job.get("ff_uid", "")).strip()
        uid_int = int(job.get("tg_user_id", 0))
        c_id = int(job.get("chat_id", uid_int))
        pkg_likes = int(job.get("package_likes", 0))
        sched_time = str(job.get("schedule_time") or datetime.datetime.fromtimestamp(now_ts).strftime("%H:%M"))

        daily_reqs = max(1, int(math.ceil(int(job.get("daily_likes", 200)) / 100.0)))
        day_success_reqs = 0
        day_likes_sent = 0
        b_val = None
        a_val = None
        nick_val = str(job.get("nickname", ""))
        reg_val = str(job.get("region", "RU"))
        had_api_error = False

        for _ in range(daily_reqs):
            api_res = call_master_api(ff_uid)
            if isinstance(api_res, dict) and "error" not in api_res:
                cur_b = _extract_likes_before(api_res)
                cur_a = _extract_likes_after(api_res)
                cur_s = _extract_likes_sent(api_res, cur_b, cur_a)
                nick_val = _extract_player_nickname(api_res) or nick_val
                reg_val = _extract_player_region(api_res)
                if b_val is None and cur_b is not None:
                    b_val = cur_b
                if cur_a is not None:
                    a_val = cur_a
                if cur_s > 0:
                    day_success_reqs += 1
                    day_likes_sent += cur_s
                else:
                    break
            else:
                had_api_error = True

        if day_success_reqs > 0 and day_likes_sent > 0:
            uid_cds[ff_uid] = now_ts
            state["reseller_used"] = int(state.get("reseller_used", 0)) + day_success_reqs
            rem_days -= 1
            processed += 1

            name_line = f"👤 Ном: <b>{nick_val}</b>\n" if nick_val else ""
            before_line = f"📉 Пеш аз лайк буд: <b>{b_val}</b>\n" if b_val is not None else ""
            after_line = f"📈 Баъд аз лайк шуд: <b>{a_val}</b>\n" if a_val is not None else ""

            if rem_days > 0:
                status_line = f"🔄 Ин ID ҳар рӯз соати <b>{sched_time}</b> худкор <b>200 лайк</b> мегирад (боқӣ монд: <b>{rem_days}</b> рӯз).\n"
            else:
                status_line = f"🏁 <b>Бастаи {pkg_likes} лайки авто-лайк ба пуррагӣ тамом шуд!</b>\n"

            send_message(
                c_id,
                f"🔄 <b>Авто-лайки ҳаррӯза иҷро шуд!</b>\n"
                f"🆔 UID: <code>{ff_uid}</code>\n"
                f"{name_line}"
                f"🌍 Регион: <b>{reg_val}</b>\n"
                f"{before_line}"
                f"{after_line}"
                f"❤️ Аз бот рафт: <b>+{day_likes_sent}</b> лайк\n"
                f"{status_line}",
                MAIN_INLINE_KEYBOARD,
            )

            if rem_days > 0:
                job["remaining_days"] = rem_days
                job["next_run_ts"] = now_ts + 24 * 3600
                job["nickname"] = nick_val
                kept_jobs.append(job)
        elif had_api_error:
            job["next_run_ts"] = now_ts + 2 * 3600
            kept_jobs.append(job)
        else:
            job["next_run_ts"] = now_ts + 24 * 3600
            kept_jobs.append(job)

    state["auto_like_jobs"] = kept_jobs
    save_state(state)
    return jsonify({"status": "ok", "processed": processed, "remaining_jobs": len(kept_jobs)}), 200


@app.route("/webhook", methods=["POST"])
def webhook():
    update = request.get_json(silent=True) or {}

    callback_query = update.get("callback_query")
    if callback_query:
        cq_id = callback_query.get("id", "")
        data = callback_query.get("data", "")
        from_user = callback_query.get("from", {})
        tg_user_id = from_user.get("id")
        first_name = from_user.get("first_name", "корбар")
        cq_msg = callback_query.get("message", {})
        chat_id = cq_msg.get("chat", {}).get("id", tg_user_id)
        cq_msg_id = cq_msg.get("message_id")

        answer_callback(cq_id)

        state = load_state()
        user = get_user(state, tg_user_id)
        save_state(state)

        if data == "back_main":
            user["step"] = None
            save_state(state)
            edit_message(chat_id, cq_msg_id, main_menu_text(first_name, tg_user_id), MAIN_INLINE_KEYBOARD)
            return "ok", 200

        if data == "menu_rules":
            user["step"] = None
            save_state(state)
            edit_message(chat_id, cq_msg_id, RULES_TEXT, BACK_ONLY_INLINE_KEYBOARD)
            return "ok", 200

        if data == "menu_admin":
            user["step"] = "waiting_admin_message"
            save_state(state)
            edit_message(
                chat_id,
                cq_msg_id,
                "🆘 <b>Маркази дастгирӣ (Админ)</b>\n"
                "✍️ Савол ё муроҷиати худро дар ҳамин чат нависед (метавонед расм ё скриншот ҳам фиристед):",
                BACK_ONLY_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data == "menu_topup":
            user["step"] = "waiting_topup_amount"
            save_state(state)
            min_amt = int(MIN_TOPUP_AMOUNT) if MIN_TOPUP_AMOUNT.is_integer() else MIN_TOPUP_AMOUNT
            edit_message(
                chat_id,
                cq_msg_id,
                f"💰 <b>Пуркунии баланс ва лимит</b>\n"
                f"Чанд сомонӣ пур мекунед?\n"
                f"• Ҳадди ақал: <b>{min_amt} с.</b> (1 с. = 1 лимит = 100 лайк)\n"
                f"• Барои ҳар пуркунӣ рамзи махсуси <b>Ордер</b> дода мешавад.",
                BACK_ONLY_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data == "topup_paid":
            order_code = str(user.get("pending_order_code") or "").strip()
            if not order_code:
                order_code = create_topup_order_code(state, tg_user_id)
                user["pending_order_code"] = order_code
            user["step"] = "waiting_topup_receipt"
            save_state(state)
            edit_message(
                chat_id,
                cq_msg_id,
                f"📸 <b>Лутфан чекро фиристед!</b>\n"
                f"🧾 Рақами Ордер: <code>{order_code}</code>\n\n"
                f"Акс ё скриншоти чеки пардохтро (бо ордери <code>{order_code}</code> дар комментарий) ба ҳамин чат равон кунед.",
                {"inline_keyboard": []},
            )
            return "ok", 200

        if data == "menu_ff_likes":
            user["step"] = "choosing_pack"
            save_state(state)
            edit_message(
                chat_id,
                cq_msg_id,
                "🔥 <b>Лайки расмии Free Fire</b>\n"
                "⚡ <b>Якбора (200 лайк):</b> дар 10 сония ба профил меравад\n"
                "🔄 <b>Авто-лайк (400–40 000):</b> ҳар рӯз соати муайян 200 лайк худкор меравад!\n"
                "⚠️ Барои ҳар UID дар 24 соат 1 бор зада мешавад.\n\n"
                "👇 Бастаи дилхоҳро интихоб кунед:",
                LIKE_MENU_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data.startswith("pack_"):
            try:
                selected_likes = int(data.split("_", 1)[1])
            except ValueError:
                return "ok", 200

            if selected_likes in LIKE_PACKAGES:
                pkg_price = calc_package_price(selected_likes)
                pkg_reqs = calc_package_reqs(selected_likes)
                user["step"] = "waiting_ff_uid"
                user["pending_likes"] = selected_likes
                user["pending_price"] = pkg_price
                user["pending_reqs"] = pkg_reqs
                save_state(state)
                edit_message(
                    chat_id,
                    cq_msg_id,
                    f"📦 Баста: <b>{selected_likes} лайк ({pkg_price:.2f} с.)</b>\n"
                    f"🆔 ID-и Free Fire-ро нависед:",
                    BACK_ONLY_INLINE_KEYBOARD,
                )
            return "ok", 200

        if data == "menu_balance":
            rem = get_user_remaining_limit(user)
            tot = int(user.get("limit_total", 0))
            edit_message(
                chat_id,
                cq_msg_id,
                f"💳 <b>Баланси ман</b>\n"
                f"💰 Баланси ҷорӣ: <b>{float(user.get('balance', 0.0)):.2f} с.</b>\n"
                f"📊 Лимити боқимондаи шумо: <b>{rem}</b> / {tot}",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data == "menu_profile":
            orders_cnt = int(user.get("orders_count", 0))
            rem = get_user_remaining_limit(user)
            tot = int(user.get("limit_total", 0))
            ref_cnt = int(user.get("referrals_count", 0))
            ref_earn = float(user.get("referral_earned", 0.0))
            all_jobs = state.get("auto_like_jobs", []) if isinstance(state.get("auto_like_jobs"), list) else []
            user_jobs = [
                j for j in all_jobs
                if isinstance(j, dict)
                and int(j.get("tg_user_id", 0)) == int(tg_user_id)
                and int(j.get("remaining_days", 0)) > 0
            ]
            if user_jobs:
                auto_lines = ["\n🔄 <b>Авто-лайкҳои фаъол:</b>"]
                for j in user_jobs:
                    j_uid = str(j.get("ff_uid", ""))
                    j_rem = int(j.get("remaining_days", 0))
                    j_pkg = int(j.get("package_likes", 0))
                    j_time = str(j.get("schedule_time") or "—")
                    j_nick = str(j.get("nickname") or "")
                    nick_part = f" ({j_nick})" if j_nick else ""
                    auto_lines.append(
                        f"• UID <code>{j_uid}</code>{nick_part} — бастаи <b>{j_pkg}</b>, соати <b>{j_time}</b>, монд: <b>{j_rem}</b> рӯз"
                    )
                auto_section = "\n".join(auto_lines)
            else:
                auto_section = "\n🔄 Авто-лайкҳои фаъол: <b>нест</b>"

            edit_message(
                chat_id,
                cq_msg_id,
                f"👤 <b>Профили ман</b>\n"
                f"• Ном: <b>{first_name}</b>\n"
                f"• ID: <code>{tg_user_id}</code>\n"
                f"• Баланс: <b>{float(user.get('balance', 0.0)):.2f} с.</b>\n"
                f"• Лимит: <b>{rem}</b> / {tot}\n"
                f"• Фармоишҳои иҷрошуда: <b>{orders_cnt}</b>\n"
                f"• Дӯстони даъватшуда: <b>{ref_cnt}</b> (даромад: <b>{ref_earn:.2f} с.</b>)"
                f"{auto_section}",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data == "menu_referral":
            bot_uname = get_bot_username(state)
            ref_cnt = int(user.get("referrals_count", 0))
            ref_earn = float(user.get("referral_earned", 0.0))
            pct = int(round(REFERRAL_TOPUP_PERCENT * 100))

            if bot_uname:
                ref_link = f"https://t.me/{bot_uname}?start={tg_user_id}"
                share_text = f"🔥 Дар {BOT_BRAND} лайки фаврии Free Fire гир! Бо ин линк даро: {ref_link}"
                from urllib.parse import quote
                share_url = f"https://t.me/share/url?url={quote(ref_link)}&text={quote(share_text)}"
                ref_kb = {
                    "inline_keyboard": [
                        [{"text": "📤 Фиристодан ба дӯстон", "url": share_url}],
                        [{"text": "⬅️ Бозгашт", "callback_data": "back_main"}],
                    ]
                }
                link_block = f"🔗 <b>Линки шахсии шумо (барои копия пахш кунед):</b>\n<code>{ref_link}</code>"
            else:
                ref_kb = BACK_ONLY_INLINE_KEYBOARD
                link_block = f"🆔 Рамзи даъвати шумо: <code>/start {tg_user_id}</code>"

            edit_message(
                chat_id,
                cq_msg_id,
                f"👥 <b>Барномаи рефералии {BOT_BRAND}</b>\n\n"
                f"🎁 Дӯстони худро ба бот даъват кунед ва мукофот гиред:\n"
                f"• Барои ҳар дӯсти нав: <b>+{REFERRAL_BONUS_SOMONI:.2f} с.</b> ба баланс!\n"
                f"• Аз ҳар пуркунии баланси дӯстатон: <b>+{pct}%</b> бонус!\n\n"
                f"📊 <b>Омори шумо:</b>\n"
                f"• Даъватшудагон: <b>{ref_cnt}</b> нафар\n"
                f"• Даромади умумӣ: <b>{ref_earn:.2f} с.</b>\n\n"
                f"{link_block}",
                ref_kb,
            )
            return "ok", 200

        if data.startswith("confirm_topup_"):
            if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
                send_message(chat_id, "⛔ Ин амал танҳо барои админ дастрас аст.", MAIN_INLINE_KEYBOARD)
                return "ok", 200
            parts = data.split("_")
            if len(parts) >= 4 and parts[2].isdigit():
                target_uid_str = parts[2]
                try:
                    amt_val = float("_".join(parts[3:]).replace(",", "."))
                except ValueError:
                    amt_val = 0.0
                if amt_val > 0:
                    target_u = get_user(state, int(target_uid_str))
                    new_b = round(float(target_u.get("balance", 0.0)) + amt_val, 2)
                    add_l = calc_limit_from_amount(amt_val)
                    target_u["balance"] = new_b
                    target_u["limit_total"] = int(target_u.get("limit_total", 0)) + add_l
                    target_u["pending_order_code"] = ""
                    target_u["pending_topup"] = 0.0
                    if target_u.get("step") == "waiting_topup_receipt":
                        target_u["step"] = None

                    ref_id_str, ref_bonus = apply_referral_topup_bonus(state, target_uid_str, amt_val)
                    save_state(state)

                    new_r = get_user_remaining_limit(target_u)
                    new_t = int(target_u.get("limit_total", 0))
                    edit_message(
                        chat_id,
                        cq_msg_id,
                        f"✅ Тасдиқ шуд! Ба корбари <code>{target_uid_str}</code> <b>+{amt_val:.2f} с.</b> (+<b>{add_l}</b> лимит) гузаронида шуд.",
                        {"inline_keyboard": []},
                    )
                    send_message(
                        int(target_uid_str),
                        f"✅ <b>Пулатон гузашт!</b>\n"
                        f"💰 Ба балансатон <b>+{amt_val:.2f} с.</b> ва лимитатон <b>+{add_l}</b> илова шуд.\n"
                        f"💳 Баланси кунунӣ: <b>{new_b:.2f} с.</b>\n"
                        f"📊 Лимити боқимондаи шумо: <b>{new_r}</b> / {new_t}",
                        MAIN_INLINE_KEYBOARD,
                    )
                    if ref_id_str and ref_bonus > 0:
                        send_message(
                            int(ref_id_str),
                            f"🎁 <b>Бонуси рефералӣ!</b>\n"
                            f"Дӯсти шумо (<code>{target_uid_str}</code>) балансашро пур кард ва ба шумо <b>+{ref_bonus:.2f} с.</b> гузашт!",
                            MAIN_INLINE_KEYBOARD,
                        )
            return "ok", 200

        if data.startswith("reject_topup_"):
            if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
                send_message(chat_id, "⛔ Ин амал танҳо барои админ дастрас аст.", MAIN_INLINE_KEYBOARD)
                return "ok", 200
            target_uid_str = data.split("reject_topup_", 1)[1].strip()
            if target_uid_str.isdigit():
                target_u = get_user(state, int(target_uid_str))
                target_u["pending_order_code"] = ""
                target_u["pending_topup"] = 0.0
                if target_u.get("step") == "waiting_topup_receipt":
                    target_u["step"] = None
                save_state(state)
                edit_message(
                    chat_id,
                    cq_msg_id,
                    f"❌ Дархости пуркунии корбари <code>{target_uid_str}</code> рад карда шуд.",
                    {"inline_keyboard": []},
                )
                send_message(
                    int(target_uid_str),
                    "❌ <b>Дархости пуркунии баланс рад карда шуд.</b>\n"
                    "Лутфан маблағ, рақами корт ё ордерро санҷида, дубора кӯшиш кунед ё ба админ муроҷиат намоед.",
                    MAIN_INLINE_KEYBOARD,
                )
            return "ok", 200

        return "ok", 200

    message = update.get("message") or update.get("edited_message")
    if not message:
        return "ok", 200

    chat_id = message["chat"]["id"]
    tg_user_id = message.get("from", {}).get("id", chat_id)
    first_name = message.get("from", {}).get("first_name", "корбар")
    username = message.get("from", {}).get("username", "")
    message_id = message.get("message_id")
    text = (message.get("text") or "").strip()
    has_media = bool(message.get("photo") or message.get("document"))

    state = load_state()
    is_new_user = str(tg_user_id) not in state.get("users", {})
    user = get_user(state, tg_user_id)
    save_state(state)

    if text.startswith("/setlimit"):
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "⛔ Ин фармон танҳо барои админ дастрас аст.", MAIN_INLINE_KEYBOARD)
            return "ok", 200

        parts = text.split()
        if len(parts) != 3 or not parts[2].isdigit():
            send_message(
                chat_id,
                "⚠️ Истифодаи дуруст:\n"
                "<code>/setlimit CLIENT_7942_FF 50</code>\n"
                "(Барои бастани дастрасӣ: <code>/setlimit CLIENT_7942_FF 0</code>)",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        c_key = parts[1].strip()
        new_limit = int(parts[2])
        api_clients = state.get("api_clients", {})
        existing = api_clients.get(c_key, {"limit": 0, "used": 0})
        used_so_far = int(existing.get("used", 0))

        total_limit = used_so_far + new_limit if new_limit > 0 else used_so_far
        api_clients[c_key] = {"limit": total_limit, "used": used_so_far}
        state["api_clients"] = api_clients
        save_state(state)

        host_url = request.host_url.rstrip("/")
        send_message(
            chat_id,
            f"✅ <b>Калиди API танзим шуд!</b>\n\n"
            f"🔑 Калид: <code>{c_key}</code>\n"
            f"📊 Лимити боқимонда: <b>{new_limit}</b> (истифодашуда: {used_so_far})\n"
            f"🔗 Суроға барои боти ӯ:\n"
            f"<code>{host_url}/reseller-api?key={c_key}&amp;uid=ID_БОЗӢ</code>",
            MAIN_INLINE_KEYBOARD,
        )
        return "ok", 200

    if text == "/listlimits":
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "⛔ Ин фармон танҳо барои админ дастрас аст.", MAIN_INLINE_KEYBOARD)
            return "ok", 200

        api_clients = state.get("api_clients", {})
        if not api_clients:
            send_message(
                chat_id,
                "📭 Ҳоло ягон калиди API сохта нашудааст.\n"
                "Барои сохтан: <code>/setlimit CLIENT_7942_FF 50</code>",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        lines = ["🔑 <b>Рӯйхати калидҳои API:</b>\n"]
        for k, info in api_clients.items():
            lim = int(info.get("limit", 0))
            usd = int(info.get("used", 0))
            rem = max(0, lim - usd)
            lines.append(f"• <code>{k}</code> — боқимонда: <b>{rem}</b> (истифода: {usd}/{lim})")

        send_message(chat_id, "\n".join(lines), MAIN_INLINE_KEYBOARD)
        return "ok", 200

    if text.startswith("/addbal"):
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "⛔ Ин фармон танҳо барои админ дастрас аст.", MAIN_INLINE_KEYBOARD)
            return "ok", 200

        parts = text.split()
        if len(parts) != 3 or not parts[1].isdigit():
            send_message(
                chat_id,
                "⚠️ Истифодаи дуруст: <code>/addbal USER_ID 10</code>",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        target_uid = parts[1]
        try:
            amount = float(parts[2].replace(",", "."))
        except ValueError:
            send_message(chat_id, "❌ Маблағ бояд рақам бошад (масалан <code>10</code> ё <code>5.5</code>).", MAIN_INLINE_KEYBOARD)
            return "ok", 200

        if amount <= 0:
            send_message(chat_id, "❌ Маблағ бояд аз 0 калон бошад.", MAIN_INLINE_KEYBOARD)
            return "ok", 200

        target_user = get_user(state, int(target_uid))
        new_bal = round(float(target_user.get("balance", 0.0)) + amount, 2)
        added_limit = calc_limit_from_amount(amount)
        target_user["balance"] = new_bal
        target_user["limit_total"] = int(target_user.get("limit_total", 0)) + added_limit
        target_user["pending_order_code"] = ""
        target_user["pending_topup"] = 0.0
        if target_user.get("step") == "waiting_topup_receipt":
            target_user["step"] = None

        ref_id_str, ref_bonus = apply_referral_topup_bonus(state, target_uid, amount)
        save_state(state)

        new_rem = get_user_remaining_limit(target_user)
        new_tot = int(target_user.get("limit_total", 0))

        send_message(
            chat_id,
            f"✅ Баланс ва лимити корбари <code>{target_uid}</code> зиёд шуд!\n"
            f"💰 Илова шуд: <b>+{amount:.2f} с.</b> (Баланси нав: <b>{new_bal:.2f} с.</b>)\n"
            f"📊 Лимит: <b>+{added_limit}</b> (Боқимонда: <b>{new_rem}</b> / {new_tot})",
            MAIN_INLINE_KEYBOARD,
        )
        send_message(
            int(target_uid),
            f"✅ <b>Пулатон гузашт!</b>\n"
            f"💰 Ба балансатон <b>+{amount:.2f} с.</b> ва лимитатон <b>+{added_limit}</b> илова шуд.\n"
            f"💳 Баланси кунунӣ: <b>{new_bal:.2f} с.</b>\n"
            f"📊 Лимити боқимондаи шумо: <b>{new_rem}</b> / {new_tot}",
            MAIN_INLINE_KEYBOARD,
        )
        if ref_id_str and ref_bonus > 0:
            send_message(
                int(ref_id_str),
                f"🎁 <b>Бонуси рефералӣ!</b>\n"
                f"Дӯсти шумо (<code>{target_uid}</code>) балансашро пур кард ва ба шумо <b>+{ref_bonus:.2f} с.</b> гузашт!",
                MAIN_INLINE_KEYBOARD,
            )
        return "ok", 200

    if text.startswith("/reply"):
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "⛔ Ин фармон танҳо барои админ дастрас аст.", MAIN_INLINE_KEYBOARD)
            return "ok", 200

        parts = text.split(maxsplit=2)
        if len(parts) < 3 or not parts[1].isdigit():
            send_message(
                chat_id,
                "⚠️ Истифодаи дуруст: <code>/reply USER_ID Матни ҷавоб</code>",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        target_uid = int(parts[1])
        reply_text = parts[2]
        send_message(
            target_uid,
            f"📩 <b>Ҷавоб аз админ ({BOT_BRAND}):</b>\n\n{reply_text}",
            MAIN_INLINE_KEYBOARD,
        )
        send_message(
            chat_id,
            f"✅ Ҷавоби шумо ба корбари <code>{target_uid}</code> фиристода шуд.",
            MAIN_INLINE_KEYBOARD,
        )
        return "ok", 200

    if text == "/start" or text.startswith("/start "):
        ref_param = ""
        parts = text.split(maxsplit=1)
        if len(parts) == 2:
            ref_param = parts[1].strip()
            if ref_param.startswith("ref_"):
                ref_param = ref_param[4:]

        user["step"] = None

        # Агар корбари нав бо линки рефералӣ омада бошад ва то ҳол даъваткунанда сабт нашуда бошад
        if (
            is_new_user
            and not user.get("referred_by")
            and ref_param.isdigit()
            and ref_param != str(tg_user_id)
            and ref_param in state.get("users", {})
        ):
            user["referred_by"] = ref_param
            inviter = get_user(state, int(ref_param))
            inviter["referrals_count"] = int(inviter.get("referrals_count", 0)) + 1
            if REFERRAL_BONUS_SOMONI > 0:
                inviter["balance"] = round(float(inviter.get("balance", 0.0)) + REFERRAL_BONUS_SOMONI, 2)
                inviter["referral_earned"] = round(float(inviter.get("referral_earned", 0.0)) + REFERRAL_BONUS_SOMONI, 2)
                add_inv_lim = calc_limit_from_amount(REFERRAL_BONUS_SOMONI)
                if add_inv_lim > 0:
                    inviter["limit_total"] = int(inviter.get("limit_total", 0)) + add_inv_lim
            save_state(state)

            if REFERRAL_BONUS_SOMONI > 0:
                send_message(
                    int(ref_param),
                    f"🎉 <b>Дӯсти нав бо линки шумо ворид шуд!</b>\n"
                    f"👤 Корбар: <b>{first_name}</b> (<code>{tg_user_id}</code>)\n"
                    f"💰 Мукофоти шумо: <b>+{REFERRAL_BONUS_SOMONI:.2f} с.</b>\n"
                    f"👥 Ҳамагӣ даъватшудагон: <b>{inviter['referrals_count']}</b>",
                    MAIN_INLINE_KEYBOARD,
                )
        else:
            save_state(state)

        clear_bottom_keyboard(chat_id)
        send_message(
            chat_id,
            main_menu_text(first_name, tg_user_id),
            MAIN_INLINE_KEYBOARD,
        )
        return "ok", 200

    if user.get("step") == "waiting_admin_message":
        if not text and not has_media:
            send_message(
                chat_id,
                "❌ Лутфан паёми матнӣ ё расм фиристед:",
                BACK_ONLY_INLINE_KEYBOARD,
            )
            return "ok", 200

        if ADMIN_ID and ADMIN_ID.isdigit():
            user_tag = f" (@{username})" if username else ""
            header = (
                f"🆘 <b>Муроҷиат ба {BOT_BRAND}</b>\n"
                f"👤 Корбар: {first_name}{user_tag}\n"
                f"🆔 ID: <code>{tg_user_id}</code>\n"
                f"Барои ҷавоб: <code>/reply {tg_user_id} Салом!</code>"
            )
            if text:
                send_message(int(ADMIN_ID), f"{header}\n\n💬 <b>Паём:</b>\n{text}", MAIN_INLINE_KEYBOARD)
            else:
                send_message(int(ADMIN_ID), header, MAIN_INLINE_KEYBOARD)
                if message_id:
                    forward_message(int(ADMIN_ID), chat_id, message_id)

        user["step"] = None
        save_state(state)
        send_message(
            chat_id,
            "✅ Муроҷиати шумо ба админ фиристода шуд! Дар наздиктарин фурсат ҷавоб мегиред.",
            MAIN_INLINE_KEYBOARD,
        )
        return "ok", 200

    if user.get("step") == "waiting_topup_amount":
        min_amt = int(MIN_TOPUP_AMOUNT) if MIN_TOPUP_AMOUNT.is_integer() else MIN_TOPUP_AMOUNT
        try:
            amount = float(text.replace(",", "."))
        except ValueError:
            send_message(
                chat_id,
                f"❌ Танҳо рақам ворид кунед (ҳадди ақал {min_amt}):",
                BACK_ONLY_INLINE_KEYBOARD,
            )
            return "ok", 200

        if amount < MIN_TOPUP_AMOUNT:
            send_message(
                chat_id,
                f"❌ Ҳадди ақал <b>{min_amt}</b> сомонӣ ворид кунед:",
                BACK_ONLY_INLINE_KEYBOARD,
            )
            return "ok", 200

        order_code = create_topup_order_code(state, tg_user_id)
        added_lim = calc_limit_from_amount(amount)
        user["pending_topup"] = round(amount, 2)
        user["pending_order_code"] = order_code
        user["step"] = "waiting_topup_receipt"
        save_state(state)

        caption_text = (
            f"🧾 Ордер: <code>{order_code}</code>\n"
            f"💰 Маблағ: <b>{amount:.2f} с.</b> (+<b>{added_lim}</b> лимит)\n"
            f"🏦 {PAYMENT_BANK} (DC Next)\n"
            f"👤 Соҳиб: {PAYMENT_HOLDER}\n"
            f"💳 Корт (барои копия пахш кунед):\n"
            f"<code>{PAYMENT_CARD}</code>\n\n"
            f"⚠️ Ҳангоми фиристодани пул рақами <b>Ордер</b> (<code>{order_code}</code>)-ро дар <b>Комментарий / Шарҳ</b>-и чек нависед ва чекро ба ҳамин чат фиристед 📸"
        )
        topup_kb = build_topup_keyboard()
        if PAYMENT_GUIDE_PHOTO_URL:
            send_photo(chat_id, PAYMENT_GUIDE_PHOTO_URL, caption_text, topup_kb)
        else:
            send_message(chat_id, caption_text, topup_kb)
        return "ok", 200

    if user.get("step") == "waiting_topup_receipt":
        amount = float(user.get("pending_topup", MIN_TOPUP_AMOUNT))
        added_lim = calc_limit_from_amount(amount)
        order_code = str(user.get("pending_order_code") or "").strip()
        if not order_code:
            order_code = create_topup_order_code(state, tg_user_id)
            user["pending_order_code"] = order_code
            save_state(state)

        if has_media and message_id:
            if ADMIN_ID and ADMIN_ID.isdigit():
                confirm_kb = {
                    "inline_keyboard": [
                        [
                            {
                                "text": f"✅ Тасдиқ (+{amount:g} с.)",
                                "callback_data": f"confirm_topup_{tg_user_id}_{amount:g}",
                            },
                            {
                                "text": "❌ Рад кардан",
                                "callback_data": f"reject_topup_{tg_user_id}",
                            },
                        ]
                    ]
                }
                send_message(
                    int(ADMIN_ID),
                    f"📥 <b>Дархости пуркунии баланс</b>\n"
                    f"🧾 Ордер: <code>{order_code}</code>\n"
                    f"👤 Корбар: {first_name} (<code>{tg_user_id}</code>)\n"
                    f"💰 Маблағ: <b>{amount:.2f} с.</b> (+<b>{added_lim}</b> лимит)\n"
                    f"Барои тасдиқ: <code>/addbal {tg_user_id} {amount:g}</code>",
                    confirm_kb,
                )
                forward_message(int(ADMIN_ID), chat_id, message_id)

            user["step"] = None
            save_state(state)
            send_message(
                chat_id,
                f"✅ <b>Дархост сабт шуд!</b>\n"
                f"🧾 Рақами Ордер: <code>{order_code}</code>\n"
                f"⏳ Баъд аз <b>5 минут</b> пул ба балансатон гузаронида мешавад.",
                {"inline_keyboard": []},
            )
            return "ok", 200

        topup_kb = build_topup_keyboard()
        send_message(
            chat_id,
            f"📸 Лутфан скриншот ё чеки пардохтро (бо ордери <code>{order_code}</code> дар комментарий) ба ҳамин чат фиристед ё <b>«✅ Пардохт кардам»</b>-ро пахш кунед:",
            topup_kb,
        )
        return "ok", 200

    if user.get("step") == "waiting_ff_uid":
        if not text.isdigit():
            send_message(chat_id, "❌ ID-и Free Fire бояд фақат рақам бошад. Дубора нависед:", BACK_ONLY_INLINE_KEYBOARD)
            return "ok", 200

        ff_uid = text
        likes = int(user.get("pending_likes", 200))
        price = float(user.get("pending_price", calc_package_price(200)))
        needed_reqs = calc_package_reqs(likes)

        execute_like_order(chat_id, tg_user_id, ff_uid, likes, price, needed_reqs)
        return "ok", 200

    return "ok", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
