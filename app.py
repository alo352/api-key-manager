import json
import math
import os
import requests
import datetime
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
from flask import Flask, jsonify, request

app = Flask(__name__)
application = app

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}" if BOT_TOKEN else ""
BOT_BRAND = os.environ.get("BOT_BRAND", "FF LIKES SHOP").strip()
BOT_USERNAME = os.environ.get("BOT_USERNAME", "").strip().lstrip("@")
TELEGRAM_WEBHOOK_SECRET = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()

RESELLER_API_ENABLED = os.environ.get("RESELLER_API_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
RESELLER_ALLOWED_IPS = {
    ip.strip() for ip in os.environ.get("RESELLER_ALLOWED_IPS", "").split(",") if ip.strip()
}
RESELLER_RATE_LIMIT_PER_MIN = max(1, int(os.environ.get("RESELLER_RATE_LIMIT_PER_MIN", "10")))

LIKE_SERVER_URL = os.environ.get("LIKE_SERVER_URL", "").strip()
LIKE_API_KEY = os.environ.get("LIKE_API_KEY", "").strip()
MASTER_API_URL = os.environ.get("MASTER_API_URL", LIKE_SERVER_URL).strip()
MASTER_API_KEY = os.environ.get("MASTER_API_KEY", LIKE_API_KEY).strip()

# API барои ҷустуҷӯи маълумоти акаунт (Ном, Уровень, Лайк, Регион, Клан) пеш аз задани лайк
PLAYER_INFO_API_URL = os.environ.get("PLAYER_INFO_API_URL", "").strip()
PLAYER_INFO_API_KEY = os.environ.get("PLAYER_INFO_API_KEY", "").strip()
PLAYER_INFO_DEFAULT_REGION = os.environ.get("PLAYER_INFO_DEFAULT_REGION", "RU").strip()

LIMIT_PER_SOMONI = float(os.environ.get("LIMIT_PER_SOMONI", "1.0"))
REFERRAL_BONUS_SOMONI = float(os.environ.get("REFERRAL_BONUS_SOMONI", "0.0"))
REFERRAL_TOPUP_PERCENT = float(os.environ.get("REFERRAL_TOPUP_PERCENT", "0.10"))
REFERRAL_DIAMOND_BONUS = int(os.environ.get("REFERRAL_DIAMOND_BONUS", "12"))
REFERRAL_DIAMOND_GOAL = int(os.environ.get("REFERRAL_DIAMOND_GOAL", "120"))

PRICE_PER_200_LIKES = float(os.environ.get("PRICE_PER_200_LIKES", "2.00"))
PRICE_PER_100_LIKES = PRICE_PER_200_LIKES / 2.0
DISCOUNT_MIN_LIKES = int(os.environ.get("DISCOUNT_MIN_LIKES", "800"))
DISCOUNT_MAX_LIKES = int(os.environ.get("DISCOUNT_MAX_LIKES", "40000"))
EXTRA_REDUCTION_PERCENT = float(os.environ.get("EXTRA_REDUCTION_PERCENT", "0.27"))
DISCOUNT_PERCENT = float(os.environ.get("DISCOUNT_PERCENT", "0.15"))
HIGH_DISCOUNT_MIN_LIKES = int(os.environ.get("HIGH_DISCOUNT_MIN_LIKES", "999999999"))
HIGH_DISCOUNT_PERCENT = float(os.environ.get("HIGH_DISCOUNT_PERCENT", "0.0"))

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

# VIP LIKE: {daily_likes: [days, ...]}
# 600 likes/day up to 10 days (1, 3, 5, 7, 10 days)
# 1200 likes/day up to 15 days (1, 3, 5, 7, 10, 15 days)
VIP_LIKE_TIERS = {
    600: [1, 3, 5, 7, 10],
    1200: [1, 3, 5, 7, 10, 15],
}

ADMIN_ID = os.environ.get("ADMIN_ID", "").strip()
ADMIN_CHAT_URL = os.environ.get("ADMIN_CHAT_URL", "https://t.me/parnetka").strip()
MIN_TOPUP_AMOUNT = float(os.environ.get("MIN_TOPUP_AMOUNT", "10"))
PAYMENT_BANK = os.environ.get("PAYMENT_BANK", "Душанбе Сити").strip()
PAYMENT_HOLDER = os.environ.get("PAYMENT_HOLDER", "@parnetka").strip()
PAYMENT_CARD = os.environ.get("PAYMENT_CARD", "9762000208700509").strip()
PAYMENT_GUIDE_PHOTO_URL = os.environ.get("PAYMENT_GUIDE_PHOTO_URL", "").strip()

UPSTASH_REDIS_REST_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
UPSTASH_REDIS_REST_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "").strip()
REDIS_STATE_KEY = os.environ.get("REDIS_STATE_KEY", "ff_likes_shop_persistent_state").strip()
STATE_FILE = os.environ.get("STATE_FILE", "/tmp/ff_likes_shop_persistent_state.json")

REMOVE_KEYBOARD = {"remove_keyboard": True}

LANGUAGE_SELECT_KEYBOARD = {
    "inline_keyboard": [
        [
            {"text": "🇹🇯 Тоҷикӣ", "callback_data": "set_lang_tg"},
            {"text": "🇷🇺 Русский", "callback_data": "set_lang_ru"},
        ]
    ]
}

LANGUAGE_SELECT_TEXT = (
    "🌐 <b>Забонро интихоб кунед / Выберите язык:</b>\n\n"
    "🇹🇯 Барои идома бо забони тоҷикӣ тугмаи <b>Тоҷикӣ</b>-ро пахш кунед.\n"
    "🇷🇺 Для продолжения на русском языке нажмите кнопку <b>Русский</b>."
)


def norm_lang(lang: str | None) -> str:
    return "ru" if str(lang or "").strip().lower() == "ru" else "tg"


LARGE_PKG_DISCOUNT = 0.3795


def calc_package_price(likes: int) -> float:
    n_likes = int(likes)
    if n_likes == 3000:
        return 25.40
    if n_likes <= 200:
        return round((n_likes / 200.0) * PRICE_PER_200_LIKES, 2)
    base_price = (n_likes / 200.0) * 1.90
    if n_likes >= 5000:
        return round(base_price * (1.0 - LARGE_PKG_DISCOUNT), 2)
    return round(base_price, 2)


def calc_package_reqs(likes: int) -> int:
    return max(1, int(math.ceil(int(likes) / 100.0)))


def calc_limit_from_amount(amount: float) -> int:
    return max(0, int(math.floor(amount * LIMIT_PER_SOMONI)))


def is_autolike_package(likes: int) -> bool:
    return int(likes) >= 400


def calc_autolike_days(likes: int) -> int:
    return max(1, int(math.ceil(int(likes) / 200.0)))


VIP_PRICE_MULTIPLIER = float(os.environ.get("VIP_PRICE_MULTIPLIER", "1.15"))
VIP_600_1DAY_PRICE = float(os.environ.get("VIP_600_1DAY_PRICE", "8.00"))


VIP_1200_FIXED_PRICES = {
    1: 13.70,
    3: 38.52,
    5: 61.77,
    7: 83.99,
    10: 128.79,
    15: 184.33,
}
VIP_600_BASE_1DAY_PRICE = float(os.environ.get("VIP_600_BASE_1DAY_PRICE", "8.00"))
VIP_600_MAX_MARKUP = float(os.environ.get("VIP_600_MAX_MARKUP", "0.30"))


def _vip_600_markup(days: int) -> float:
    n_days = int(days)
    if n_days < 3:
        return 0.0
    max_days = max(VIP_LIKE_TIERS.get(600, [10]))
    if max_days <= 3:
        return VIP_600_MAX_MARKUP
    ratio = min(1.0, max(0.0, (n_days - 3) / float(max_days - 3)))
    return round(VIP_600_MAX_MARKUP * (0.5 + 0.5 * ratio), 4)


def calc_vip_price(daily_likes: int, days: int) -> float:
    d_likes = int(daily_likes)
    n_days = int(days)
    if d_likes == 1200 and n_days in VIP_1200_FIXED_PRICES:
        return round(float(VIP_1200_FIXED_PRICES[n_days]), 2)
    if d_likes == 600:
        units_600 = max(1, int(math.ceil((d_likes * n_days) / 600.0)))
        base_600_total = VIP_600_BASE_1DAY_PRICE * units_600
        markup = _vip_600_markup(n_days)
        return round(base_600_total * (1.0 + markup), 2)
    total_likes = d_likes * n_days
    return round(calc_package_price(total_likes) * VIP_PRICE_MULTIPLIER, 2)


def calc_vip_daily_reqs(daily_likes: int) -> int:
    return max(1, int(math.ceil(int(daily_likes) / 100.0)))


def calc_vip_total_reqs(daily_likes: int, days: int) -> int:
    return calc_vip_daily_reqs(daily_likes) * max(1, int(days))


def build_vip_menu_keyboard(lang: str = "tg") -> dict:
    is_ru = norm_lang(lang) == "ru"
    rows = []
    for daily_likes in sorted(VIP_LIKE_TIERS.keys()):
        days_list = VIP_LIKE_TIERS[daily_likes]
        header_txt = (
            f"👑 {daily_likes}/день • до {max(days_list)}д."
            if is_ru
            else f"👑 {daily_likes}/рӯз • то {max(days_list)}р."
        )
        rows.append([{"text": header_txt, "callback_data": f"vip_info_{daily_likes}"}])
        for d in days_list:
            tot_likes = daily_likes * d
            price = calc_vip_price(daily_likes, d)
            if is_ru:
                lbl = f"👑 {daily_likes}/д × {d}д ({tot_likes}) • {price:.2f}с"
            else:
                lbl = f"👑 {daily_likes}/р × {d}р ({tot_likes}) • {price:.2f}с"
            rows.append([{"text": lbl, "callback_data": f"vip_{daily_likes}_{d}"}])
    rows.append([{"text": "⬅️ Назад" if is_ru else "⬅️ Бозгашт", "callback_data": "back_main"}])
    return {"inline_keyboard": rows}


def get_rules_text(lang: str = "tg") -> str:
    custom = os.environ.get("RULES_TEXT", "").strip()
    if custom:
        return custom
    if norm_lang(lang) == "ru":
        return (
            f"📜 <b>Правила и условия использования {BOT_BRAND}:</b>\n\n"
            "1. <b>Лимит 24 часа:</b> На один ID Free Fire лайки отправляются только <b>1 раз в 24 часа</b>.\n"
            "2. <b>Проверка ID:</b> Вводите ID Free Fire внимательно; ответственность за ошибку несёт пользователь.\n"
            "3. <b>Пакеты и лимит:</b> Доступны пакеты от <b>200 лайков (2.00 с.)</b> до <b>40000 лайков (от 800 до 40000 лайков — дополнительное снижение цены на 27%)</b>.\n"
            "4. <b>Пополнение баланса и лимита:</b> При пополнении баланса автоматически добавляется соответствующий лимит.\n"
            "5. <b>Возврат средств:</b> Средства за успешно выполненные заказы возврату не подлежат.\n"
            "6. <b>Безопасность и правила:</b> Спам, частые запросы или попытки злоупотребления приводят к блокировке доступа."
        )
    return (
        f"📜 <b>Қоидаҳо ва шартҳои истифодаи {BOT_BRAND}:</b>\n\n"
        "1. <b>Маҳдудияти 24 соат:</b> Барои ҳар як ID-и Free Fire танҳо дар <b>24 соат як бор</b> лайк зада мешавад.\n"
        "2. <b>Санҷиши ID:</b> ID-и Free Fire-ро бодиққат ворид кунед; масъулияти хато бар дӯши корбар аст.\n"
        "3. <b>Бастаҳо ва лимит:</b> Бастаҳо аз <b>200 лайк (2.00 с.)</b> то <b>40000 лайк (аз 800 то 40000 лайк — нарх 27% арзонтар карда шуд)</b> пешниҳод мешаванд.\n"
        "4. <b>Пуркунии баланс ва лимит:</b> Ҳангоми пуркунии баланс ба таври худкор мувофиқи маблағ лимит низ илова мешавад.\n"
        "5. <b>Баргашти маблағ:</b> Маблағ барои фармоишҳои бомуваффақият иҷрошуда баргардонида намешавад.\n"
        "6. <b>Амният ва одоб:</b> Спам, дархостҳои пайдарпай ё кӯшиши сӯиистифода боиси баста шудани дастрасӣ мегардад."
    )


def build_like_menu_keyboard(lang: str = "tg") -> dict:
    is_ru = norm_lang(lang) == "ru"
    rows = []
    for likes in LIKE_PACKAGES:
        price = calc_package_price(likes)
        if is_autolike_package(likes):
            days = calc_autolike_days(likes)
            if int(likes) == 3000:
                label = (
                    f"🔥 3000 лайков • {days}д. — {price:.2f} с."
                    if is_ru
                    else f"🔥 3000 лайк • {days}р. — {price:.2f} с."
                )
            else:
                label = (
                    f"🔄 {likes} лайков • {days}д. — {price:.2f} с."
                    if is_ru
                    else f"🔄 {likes} лайк • {days}р. — {price:.2f} с."
                )
        else:
            label = (
                f"⚡ {likes} лайков • 1д. — {price:.2f} с."
                if is_ru
                else f"⚡ {likes} лайк • 1р. — {price:.2f} с."
            )
        rows.append([{"text": label, "callback_data": f"pack_{likes}"}])
    rows.append([{"text": "⬅️ Назад" if is_ru else "⬅️ Бозгашт", "callback_data": "back_main"}])
    return {"inline_keyboard": rows}


def build_main_keyboard(lang: str = "tg") -> dict:
    is_ru = norm_lang(lang) == "ru"
    clean_url = ADMIN_CHAT_URL.lstrip("@")
    if clean_url and not clean_url.startswith(("http://", "https://")):
        clean_url = f"https://t.me/{clean_url}"
    support_btn = (
        {"text": "🎧 Support", "url": clean_url}
        if clean_url
        else {"text": "🎧 Support", "callback_data": "menu_admin"}
    )
    if is_ru:
        return {
            "inline_keyboard": [
                [
                    {"text": "🔥 Заказать лайки", "callback_data": "menu_ff_likes"},
                    {"text": "👑 VIP LIKE", "callback_data": "menu_vip_likes"},
                ],
                [
                    {"text": "💰 Пополнить", "callback_data": "menu_topup"},
                    {"text": "💳 Мой баланс", "callback_data": "menu_balance"},
                ],
                [
                    {"text": "👤 Мой профиль", "callback_data": "menu_profile"},
                    {"text": "Алмаз 😱", "callback_data": "menu_referral"},
                ],
                [
                    {"text": "📜 Правила", "callback_data": "menu_rules"},
                    support_btn,
                ],
            ]
        }
    return {
        "inline_keyboard": [
            [
                {"text": "🔥 Задани лайк", "callback_data": "menu_ff_likes"},
                {"text": "👑 VIP LIKE", "callback_data": "menu_vip_likes"},
            ],
            [
                {"text": "💰 Пур кардан", "callback_data": "menu_topup"},
                {"text": "💳 Баланси ман", "callback_data": "menu_balance"},
            ],
            [
                {"text": "👤 Профили ман", "callback_data": "menu_profile"},
                {"text": "Алмаз 😱", "callback_data": "menu_referral"},
            ],
            [
                {"text": "📜 Қонунҳо", "callback_data": "menu_rules"},
                support_btn,
            ],
        ]
    }


def build_back_keyboard(lang: str = "tg") -> dict:
    is_ru = norm_lang(lang) == "ru"
    return {
        "inline_keyboard": [
            [{"text": "⬅️ Назад" if is_ru else "⬅️ Бозгашт", "callback_data": "back_main"}],
        ]
    }


def build_confirm_uid_keyboard(lang: str = "tg") -> dict:
    is_ru = norm_lang(lang) == "ru"
    return {
        "inline_keyboard": [
            [
                {"text": "✅ ДА" if is_ru else "✅ БАЛЕ", "callback_data": "confirm_uid_yes"},
                {"text": "❌ НЕТ" if is_ru else "❌ НЕ", "callback_data": "confirm_uid_no"},
            ]
        ]
    }


DC_PAY_BASE_URL = os.environ.get("DC_PAY_BASE_URL", "https://pay.dc.tj/").strip().rstrip("?")


def build_dc_pay_url(card_number: str, amount: float, comment: str) -> str:
    clean_card = "".join(ch for ch in str(card_number or "") if ch.isdigit())
    amt_str = f"{float(amount):.2f}"
    raw_comment = str(comment or "").strip()
    encoded_comment = quote(raw_comment, safe="").replace("%20", "+")
    sep = "&" if "?" in DC_PAY_BASE_URL else "?"
    return f"{DC_PAY_BASE_URL}{sep}a={clean_card}&c={encoded_comment}&f1=133&s={amt_str}"


def build_topup_keyboard(lang: str = "tg", amount: float = 0.0, order_code: str = "") -> dict:
    is_ru = norm_lang(lang) == "ru"
    rows = []
    if float(amount) > 0:
        comment_txt = str(order_code).strip()
        dc_url = build_dc_pay_url(PAYMENT_CARD, float(amount), comment_txt)
        dc_label = "🏦 Открыть Душанбе Сити" if is_ru else "🏦 Кушодани Душанбе Сити"
        rows.append([{"text": dc_label, "url": dc_url}])
    rows.append([{"text": "✅ Я оплатил" if is_ru else "✅ Пардохт кардам", "callback_data": "topup_paid"}])
    rows.append([{"text": "⬅️ Назад" if is_ru else "⬅️ Бозгашт", "callback_data": "back_main"}])
    return {"inline_keyboard": rows}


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
        "lang": norm_lang(rec.get("lang", "tg")),
        "balance": bal,
        "limit_total": max(0, lim_total),
        "limit_used": max(0, lim_used),
        "orders_count": int(rec.get("orders_count", 0)),
        "step": rec.get("step"),
        "pending_ff_uid": str(rec.get("pending_ff_uid", "")).strip(),
        "pending_likes": int(rec.get("pending_likes", 0)),
        "pending_price": float(rec.get("pending_price", 0.0)),
        "pending_reqs": int(rec.get("pending_reqs", 0)),
        "pending_vip_daily": int(rec.get("pending_vip_daily", 0)),
        "pending_vip_days": int(rec.get("pending_vip_days", 0)),
        "pending_topup": float(rec.get("pending_topup", 0.0)),
        "pending_order_code": str(rec.get("pending_order_code", "")),
        "pending_referral_inviter": str(rec.get("pending_referral_inviter", "")).strip(),
        "referred_by": str(rec.get("referred_by", "")).strip(),
        "referrals_count": int(rec.get("referrals_count", 0)),
        "referral_earned": round(float(rec.get("referral_earned", 0.0)), 2),
        "referral_diamonds": int(rec.get("referral_diamonds", 0)),
        "diamond_goal_notified": bool(rec.get("diamond_goal_notified", False)),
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

    raw_seen_refs = data.get("seen_referral_users", {}) if isinstance(data.get("seen_referral_users"), dict) else {}
    norm_seen_refs = {}
    for k_uid, v_ref in raw_seen_refs.items():
        if str(k_uid).strip():
            norm_seen_refs[str(k_uid).strip()] = str(v_ref).strip()

    return {
        "reseller_used": int(data.get("reseller_used", 0)),
        "order_counter": int(data.get("order_counter", 1000)),
        "bot_username": str(data.get("bot_username", "")).strip().lstrip("@"),
        "users": norm_users,
        "seen_referral_users": norm_seen_refs,
        "api_clients": data.get("api_clients", {}) if isinstance(data.get("api_clients"), dict) else {},
        "uid_like_cooldowns": norm_cd,
        "auto_like_jobs": norm_jobs,
        "api_rate_log": data.get("api_rate_log", {}) if isinstance(data.get("api_rate_log"), dict) else {},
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


_STATE_LOCK = threading.RLock()
_USER_ACTION_TS: dict[str, float] = {}
USER_ACTION_COOLDOWN_SEC = float(os.environ.get("USER_ACTION_COOLDOWN_SEC", "0.8"))


def _is_rate_limited_user(tg_user_id: int | str | None) -> bool:
    if USER_ACTION_COOLDOWN_SEC <= 0 or tg_user_id is None:
        return False
    uid_s = str(tg_user_id).strip()
    if not uid_s:
        return False
    now = time.time()
    with _STATE_LOCK:
        prev = _USER_ACTION_TS.get(uid_s, 0.0)
        if (now - prev) < USER_ACTION_COOLDOWN_SEC:
            return True
        _USER_ACTION_TS[uid_s] = now
        return False


def load_state() -> dict:
    with _STATE_LOCK:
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
    with _STATE_LOCK:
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
            "lang": "tg",
            "balance": INITIAL_USER_BALANCE,
            "limit_total": INITIAL_USER_LIMIT,
            "limit_used": 0,
            "orders_count": 0,
            "step": None,
            "pending_ff_uid": "",
            "pending_likes": 0,
            "pending_price": 0.0,
            "pending_reqs": 0,
            "pending_topup": 0.0,
            "pending_order_code": "",
            "referred_by": "",
            "referrals_count": 0,
            "referral_earned": 0.0,
            "referral_diamonds": 0,
            "diamond_goal_notified": False,
        })
    else:
        state["users"][uid_key] = _normalize_user_record(state["users"][uid_key])
    return state["users"][uid_key]


def apply_referral_topup_bonus(state: dict, target_uid_str: str, topup_amount: float) -> tuple[str, float]:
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


def finalize_referral_after_lang(state: dict, tg_user_id: int, first_name: str) -> None:
    uid_str = str(tg_user_id)
    user = get_user(state, tg_user_id)
    pending_ref = str(user.get("pending_referral_inviter", "")).strip()
    if not pending_ref:
        return

    user["pending_referral_inviter"] = ""
    seen_refs = state.setdefault("seen_referral_users", {})

    if (
        uid_str not in seen_refs
        and not user.get("referred_by")
        and pending_ref.isdigit()
        and pending_ref != uid_str
        and pending_ref in state.get("users", {})
    ):
        user["referred_by"] = pending_ref
        seen_refs[uid_str] = pending_ref
        inviter = get_user(state, int(pending_ref))
        inv_lang = norm_lang(inviter.get("lang", "tg"))
        inviter["referrals_count"] = int(inviter.get("referrals_count", 0)) + 1
        prev_diamonds = min(REFERRAL_DIAMOND_GOAL, int(inviter.get("referral_diamonds", 0)))
        added_diamonds = 0
        if prev_diamonds < REFERRAL_DIAMOND_GOAL and REFERRAL_DIAMOND_BONUS > 0:
            new_diamonds = min(REFERRAL_DIAMOND_GOAL, prev_diamonds + REFERRAL_DIAMOND_BONUS)
            added_diamonds = max(0, new_diamonds - prev_diamonds)
            inviter["referral_diamonds"] = new_diamonds
        else:
            new_diamonds = prev_diamonds

        reached_120_now = (
            prev_diamonds < REFERRAL_DIAMOND_GOAL
            and new_diamonds >= REFERRAL_DIAMOND_GOAL
            and not bool(inviter.get("diamond_goal_notified", False))
        )
        if reached_120_now:
            inviter["diamond_goal_notified"] = True
            inviter["step"] = "waiting_diamond_claim"

        if REFERRAL_BONUS_SOMONI > 0:
            inviter["balance"] = round(float(inviter.get("balance", 0.0)) + REFERRAL_BONUS_SOMONI, 2)
            inviter["referral_earned"] = round(float(inviter.get("referral_earned", 0.0)) + REFERRAL_BONUS_SOMONI, 2)
            add_inv_lim = calc_limit_from_amount(REFERRAL_BONUS_SOMONI)
            if add_inv_lim > 0:
                inviter["limit_total"] = int(inviter.get("limit_total", 0)) + add_inv_lim
        save_state(state)

        if inv_lang == "ru":
            d_line = (
                f"💎 Алмазы: <b>+{added_diamonds} 💎</b> (всего: <b>{new_diamonds} / {REFERRAL_DIAMOND_GOAL} 💎</b>)\n"
                if added_diamonds > 0
                else f"💎 Лимит алмазов: <b>{new_diamonds} / {REFERRAL_DIAMOND_GOAL} 💎</b> (максимум достигнут)\n"
            )
            send_message(
                int(pending_ref),
                f"🎉🔥 <b>Новый друг перешёл по вашей ссылке!</b>\n"
                f"👤 Пользователь: <b>{first_name or 'Пользователь'}</b> (<code>{tg_user_id}</code>)\n"
                f"{d_line}"
                f"👥 Всего приглашённых: <b>{inviter['referrals_count']}</b>",
                build_main_keyboard(inv_lang),
            )
            if reached_120_now:
                send_message(
                    int(pending_ref),
                    f"💎🎉🔥 <b>Поздравляем! Вы достигли {REFERRAL_DIAMOND_GOAL} алмазов по рефералу!</b>\n"
                    f"Пожалуйста, отправьте сюда ваш <b>ID аккаунта</b> вместе с <b>именем вашего аккаунта (ником)</b>!",
                    build_main_keyboard(inv_lang),
                )
        else:
            d_line = (
                f"💎 Алмос: <b>+{added_diamonds} 💎</b> (ҳамагӣ: <b>{new_diamonds} / {REFERRAL_DIAMOND_GOAL} 💎</b>)\n"
                if added_diamonds > 0
                else f"💎 Лимити алмос: <b>{new_diamonds} / {REFERRAL_DIAMOND_GOAL} 💎</b> (ба лимит расидааст)\n"
            )
            send_message(
                int(pending_ref),
                f"🎉🔥 <b>Дӯсти нав бо линки шумо ворид шуд!</b>\n"
                f"👤 Корбар: <b>{first_name or 'Корбар'}</b> (<code>{tg_user_id}</code>)\n"
                f"{d_line}"
                f"👥 Ҳамагӣ даъватшудагон: <b>{inviter['referrals_count']}</b>",
                build_main_keyboard(inv_lang),
            )
            if reached_120_now:
                send_message(
                    int(pending_ref),
                    f"💎🎉🔥 <b>Табрик! Шумо дар реферал ба {REFERRAL_DIAMOND_GOAL} алмос расидед!</b>\n"
                    f"Лутфан <b>ID-и худро</b> равон кунед бо <b>номи акаунтатон</b>!",
                    build_main_keyboard(inv_lang),
                )
    else:
        save_state(state)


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
        "reply_markup": reply_markup if reply_markup is not None else build_main_keyboard("tg"),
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
        "reply_markup": reply_markup if reply_markup is not None else build_main_keyboard("tg"),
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
        "reply_markup": reply_markup if reply_markup is not None else build_main_keyboard("tg"),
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


INTRO_ANIM_SECONDS = max(0.0, min(5.0, float(os.environ.get("INTRO_ANIM_SECONDS", "4.0"))))
INTRO_ANIM_BRAND = os.environ.get("INTRO_ANIM_BRAND", "PARNETKA LIKES").strip() or "PARNETKA LIKES"
INTRO_ANIMATION_URL = os.environ.get("INTRO_ANIMATION_URL", "").strip()


def clear_bottom_keyboard(chat_id: int) -> None:
    if not TG_API:
        return
    try:
        resp = requests.post(
            f"{TG_API}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": "\u2060",
                "reply_markup": REMOVE_KEYBOARD,
            },
            timeout=8,
        )
        data = resp.json()
        if isinstance(data, dict) and data.get("ok"):
            msg_id = data.get("result", {}).get("message_id")
            if msg_id:
                delete_message(chat_id, msg_id)
    except Exception:
        pass


def play_start_animation(chat_id: int) -> None:
    if INTRO_ANIM_SECONDS <= 0 or not TG_API:
        return

    if INTRO_ANIMATION_URL:
        try:
            resp = requests.post(
                f"{TG_API}/sendAnimation",
                json={
                    "chat_id": chat_id,
                    "animation": INTRO_ANIMATION_URL,
                    "caption": f"💀 <b>{INTRO_ANIM_BRAND.upper()}</b> 💀",
                    "parse_mode": "HTML",
                    "reply_markup": {"inline_keyboard": []},
                },
                timeout=12,
            )
            data = resp.json()
            msg_id = data.get("result", {}).get("message_id") if isinstance(data, dict) and data.get("ok") else None
            time.sleep(INTRO_ANIM_SECONDS)
            if msg_id:
                delete_message(chat_id, msg_id)
            return
        except Exception:
            pass

    brand_upper = INTRO_ANIM_BRAND.upper()
    frames = [
        (
            f"☠️🩸 <b>WARNING // SYSTEM BREACH</b> 🩸☠️\n"
            f"<code>▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒</code>\n"
            f"💀 <b>【 {brand_upper} 】</b> 💀\n"
            f"<code>▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒</code>\n"
            f"<code>[!] SIGNAL DETECTED... 15%</code>"
        ),
        (
            f"🩸🔪 <b>DARK KERNEL INJECTION</b> 🔪🩸\n"
            f"<code>██████████████████████████</code>\n"
            f"💀🔥 <b>【 ━━━ {brand_upper} ━━━ 】</b> 🔥💀\n"
            f"<code>██████████████████████████</code>\n"
            f"<code>[!] OVERRIDE LOCKS... 60%</code>"
        ),
        (
            f"☠️⚡ <b>SHADOW PROTOCOL ACTIVE</b> ⚡☠️\n"
            f"<code>▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓</code>\n"
            f"💀⚡ <b>【 ★ {brand_upper} ★ 】</b> ⚡💀\n"
            f"<code>▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓</code>\n"
            f"<code>[✓] TARGET UNLOCKED... 100%</code>"
        ),
    ]
    step_delay = INTRO_ANIM_SECONDS / len(frames)
    sent = send_message(chat_id, frames[0], {"inline_keyboard": []})
    msg_id = sent.get("result", {}).get("message_id") if isinstance(sent, dict) and sent.get("ok") else None
    if not msg_id:
        return
    for idx in range(1, len(frames)):
        time.sleep(step_delay)
        edit_message(chat_id, msg_id, frames[idx], {"inline_keyboard": []})
    time.sleep(step_delay)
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
    for k in ("LikesbeforeCommand", "likes_before", "before", "BeforeLikes", "likesBefore", "likes", "Likes"):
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
    return PLAYER_INFO_DEFAULT_REGION


def _extract_player_level(data: dict) -> int | str | None:
    for k in ("PlayerLevel", "level", "Level", "lvl", "account_level"):
        val = data.get(k)
        if val is not None and str(val).strip() != "":
            return val
    return None


def _extract_guild_name(data: dict) -> str:
    for k in ("GuildName", "guild_name", "clanName", "clan_name", "guild"):
        val = data.get(k)
        if isinstance(val, dict):
            sub = val.get("clanName") or val.get("name") or val.get("guildName")
            if sub:
                return str(sub).strip()
        elif val is not None and str(val).strip():
            return str(val).strip()
    return ""


def fetch_ff_player_info(ff_uid: str) -> dict:
    """Маълумоти акаунти Free Fire-ро аз PLAYER_INFO_API_URL мегирад."""
    info_url = os.environ.get("PLAYER_INFO_API_URL", PLAYER_INFO_API_URL).strip()
    info_key = os.environ.get("PLAYER_INFO_API_KEY", PLAYER_INFO_API_KEY).strip()
    if not info_url:
        return {"ok": False, "error": "PLAYER_INFO_API_URL нест"}

    params = {"uid": ff_uid}
    if info_key:
        params["key"] = info_key

    try:
        resp = requests.get(info_url, params=params, timeout=12)
        data = resp.json()
        if not isinstance(data, dict):
            return {"ok": False, "error": "Ҷавоби нодурусти API"}

        # Баъзе API-ҳо маълумотро дар дохили 'basicInfo' ё 'data' мефиристанд
        nested = {}
        if isinstance(data.get("basicInfo"), dict):
            nested = data["basicInfo"]
        elif isinstance(data.get("data"), dict):
            nested = data["data"]

        merged = {**data, **nested}
        nickname = _extract_player_nickname(merged)
        level = _extract_player_level(merged)
        region = _extract_player_region(merged)
        likes = _extract_likes_before(merged)
        guild = _extract_guild_name(data) or _extract_guild_name(merged)

        if not nickname and level is None and likes is None:
            return {"ok": False, "error": "Маълумоти акаунт ёфт нашуд"}

        return {
            "ok": True,
            "uid": ff_uid,
            "nickname": nickname,
            "level": level,
            "region": region,
            "likes": likes,
            "guild": guild,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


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

        status_str = str(payload.get("status", "")).strip().lower()
        if status_str in ("error", "fail", "failed"):
            return {"error": str(payload.get("error") or payload.get("message") or "Хатогӣ аз сервери лайк")}

        if resp.status_code >= 400 and "LikesGivenByAPI" not in payload and "likes_sent" not in payload:
            return {"error": str(payload.get("error") or payload.get("message") or f"HTTP {resp.status_code}")}

        return payload
    except Exception as e:
        return {"error": str(e)}


def main_menu_text(first_name: str, tg_user_id: int, lang: str = "tg") -> str:
    is_ru = norm_lang(lang) == "ru"
    clean_name = (first_name or ("пользователь" if is_ru else "корбар")).strip()
    pct = int(round(REFERRAL_TOPUP_PERCENT * 100))
    if is_ru:
        return (
            f"🔥 <b>{BOT_BRAND}</b> — 100% официальные и быстрые лайки Free Fire!\n"
            f"Привет, <b>{clean_name}</b>! 🆔 <code>{tg_user_id}</code>\n\n"
            f"⚡ <b>200 лайков за 10 секунд</b> (всего {PRICE_PER_200_LIKES:.2f} с.)\n"
            f"👑 <b>VIP LIKE:</b> <b>600 лайков/день</b> (до 10 дн.) и <b>1200 лайков/день</b> (до 15 дн.)!\n"
            f"🔄 <b>Авто-лайки (400–40 000):</b> каждый день лайки начисляются автоматически!\n"
            f"🎁 <b>Бонус:</b> Приглашайте друзей — получайте <b>{pct}%</b> от их пополнений!\n\n"
            f"👇 Выберите нужный раздел:"
        )
    return (
        f"🔥 <b>{BOT_BRAND}</b> — Лайки 100% расмӣ ва фаврии Free Fire!\n"
        f"Салом, <b>{clean_name}</b>! 🆔 <code>{tg_user_id}</code>\n\n"
        f"⚡ <b>200 лайк дар 10 сония</b> (ҳамагӣ {PRICE_PER_200_LIKES:.2f} с.)\n"
        f"👑 <b>VIP LIKE:</b> <b>600 лайк/рӯз</b> (то 10 рӯз) ва <b>1200 лайк/рӯз</b> (то 15 рӯз)!\n"
        f"🔄 <b>Авто-лайк (400–40 000):</b> ҳар рӯз худкор лайк меравад!\n"
        f"🎁 <b>Бонус:</b> Дӯстонро даъват кунед — <b>{pct}%</b> аз пуркунии онҳо гиред!\n\n"
        f"👇 Бахши дилхоҳро интихоб кунед:"
    )


def execute_like_order(
    chat_id: int,
    tg_user_id: int,
    ff_uid: str,
    likes: int,
    price: float,
    needed_reqs: int,
    vip_daily_likes: int = 0,
    vip_days: int = 0,
) -> None:
    state = load_state()
    user = get_user(state, tg_user_id)
    lang = norm_lang(user.get("lang", "tg"))
    is_ru = lang == "ru"
    main_kb = build_main_keyboard(lang)

    user_remaining = get_user_remaining_limit(user)
    if user_remaining <= 0:
        user["step"] = None
        save_state(state)
        msg = (
            "⛔ <b>Ваш личный лимит исчерпан</b>\n"
            "Чтобы увеличить лимит и баланс, используйте раздел <b>💰 Пополнить</b>."
            if is_ru
            else "⛔ <b>Лимити шахсии шумо тамом шуд</b>\n"
            "Барои зиёд кардани лимит ва баланс бахши <b>💰 Пур кардан</b>-ро истифода баред."
        )
        send_message(chat_id, msg, main_kb)
        return

    if user_remaining < needed_reqs:
        user["step"] = None
        save_state(state)
        msg = (
            f"⚠️ <b>Недостаточно лимита</b>\n"
            f"Для этого заказа требуется <b>{needed_reqs}</b> лимита, но на вашем счёте осталось <b>{user_remaining}</b>."
            if is_ru
            else f"⚠️ <b>Лимити шумо нокифоя аст</b>\n"
            f"Барои ин фармоиш <b>{needed_reqs}</b> лимит лозим аст, аммо дар ҳисоби шумо <b>{user_remaining}</b> лимит боқӣ мондааст."
        )
        send_message(chat_id, msg, main_kb)
        return

    balance = float(user.get("balance", 0.0))
    if balance < price:
        user["step"] = None
        save_state(state)
        msg = (
            f"❌ <b>Недостаточно средств</b>\n"
            f"• Требуется: <b>{price:.2f} с.</b>\n"
            f"• Ваш баланс: <b>{balance:.2f} с.</b>"
            if is_ru
            else f"❌ <b>Маблағ кофӣ нест</b>\n"
            f"• Лозим: <b>{price:.2f} с.</b>\n"
            f"• Баланси шумо: <b>{balance:.2f} с.</b>"
        )
        send_message(chat_id, msg, main_kb)
        return

    is_vip = int(vip_daily_likes) > 0 and int(vip_days) > 0
    now_ts = time.time()

    if is_vip:
        user["balance"] = round(max(0.0, balance - price), 2)
        user["limit_used"] = int(user.get("limit_used", 0)) + needed_reqs
        user["orders_count"] = int(user.get("orders_count", 0)) + 1
        user["step"] = None
        user["pending_ff_uid"] = ""
        user["pending_vip_daily"] = 0
        user["pending_vip_days"] = 0
        save_state(state)

        new_rem = get_user_remaining_limit(user)
        new_tot = int(user.get("limit_total", 0))
        req_likes_today = int(vip_daily_likes)

        if is_ru:
            send_message(
                chat_id,
                f"👑 <b>Заказ VIP LIKE принят!</b>\n"
                f"🆔 UID: <code>{ff_uid}</code>\n"
                f"📦 Тариф: <b>{req_likes_today} лайков/день × {vip_days} дн.</b> (запрос на <b>{req_likes_today}</b> лайков)\n"
                f"💸 С вашего баланса списано: <b>{price:.2f} с.</b> (лимит: <b>-{needed_reqs}</b>)\n"
                f"💳 Остаток баланса: <b>{user['balance']:.2f} с.</b>\n"
                f"📉 Остаток лимита: <b>{new_rem}</b> / {new_tot}\n\n"
                f"⏳ <b>Через 15 минут с сервера на ваш ID будут отправлены лайки.</b>",
                main_kb,
            )
        else:
            send_message(
                chat_id,
                f"👑 <b>Фармоиши VIP LIKE қабул шуд!</b>\n"
                f"🆔 UID: <code>{ff_uid}</code>\n"
                f"📦 Тариф: <b>{req_likes_today} лайк/рӯз × {vip_days} рӯз</b> (дархост барои <b>{req_likes_today}</b> лайк)\n"
                f"💸 Аз баланси шумо гирифта шуд: <b>{price:.2f} с.</b> (лимит: <b>-{needed_reqs}</b>)\n"
                f"💳 Баланси боқимонда: <b>{user['balance']:.2f} с.</b>\n"
                f"📉 Лимити боқимонда: <b>{new_rem}</b> / {new_tot}\n\n"
                f"⏳ <b>Баъд аз 15 дақиқа аз сервер ба ID-и шумо лайк меравад.</b>",
                main_kb,
            )

        if ADMIN_ID and ADMIN_ID.isdigit():
            send_message(
                int(ADMIN_ID),
                f"👑 <b>Дархости нави VIP LIKE!</b>\n"
                f"👤 Корбар ID: <code>{tg_user_id}</code>\n"
                f"🆔 FF UID: <code>{ff_uid}</code>\n"
                f"❤️ Ин нафар <b>{req_likes_today} лайк</b> мехоҳад (тариф: <b>{req_likes_today}/рӯз × {vip_days}р</b>, маблағ: <b>{price:.2f} с.</b>)\n\n"
                f"✍️ Барои ирсоли ҷавоби дастӣ нависед:\n"
                f"<code>/reply {tg_user_id} Лайк зада шуд! Пеш аз лайк буд: ... баъд аз лайк шуд: ...</code>",
                build_main_keyboard("tg"),
            )
        return

    cooldown_sec = 24 * 3600
    uid_cds = state.setdefault("uid_like_cooldowns", {})
    last_like_ts = uid_cds.get(str(ff_uid))
    if isinstance(last_like_ts, (int, float)) and (now_ts - float(last_like_ts)) < cooldown_sec:
        rem_sec = max(1, int(cooldown_sec - (now_ts - float(last_like_ts))))
        rem_h = rem_sec // 3600
        rem_m = (rem_sec % 3600) // 60
        user["step"] = None
        user["pending_ff_uid"] = ""
        save_state(state)
        msg = (
            f"⏳ <b>На этот ID уже были отправлены лайки за последние 24 часа!</b>\n"
            f"🆔 UID: <code>{ff_uid}</code>\n"
            f"🕒 До следующей отправки осталось: <b>{rem_h} ч. {rem_m} мин.</b>\n"
            f"💳 Ваш баланс и лимит не списаны."
            if is_ru
            else f"⏳ <b>Ба ин ID аллакай дар 24 соати охир лайк зада шудааст!</b>\n"
            f"🆔 UID: <code>{ff_uid}</code>\n"
            f"🕒 То имкони лайки навбатӣ: <b>{rem_h} соат {rem_m} дақиқа</b> монд.\n"
            f"💳 Баланс ва лимити шумо бетағйир монд (беҳуда сарф нашуд)."
        )
        send_message(chat_id, msg, main_kb)
        return

    success_reqs = 0
    total_likes_given = 0
    first_before: int | None = None
    last_after: int | None = None
    player_nickname = ""
    player_region = "RU"
    last_error = ""

    is_vip = False
    if is_vip:
        target_reqs = calc_vip_daily_reqs(vip_daily_likes)
    else:
        target_reqs = 2 if is_autolike_package(likes) else max(1, needed_reqs)

    if target_reqs == 1:
        api_results = [call_master_api(ff_uid)]
    else:
        with ThreadPoolExecutor(max_workers=target_reqs) as executor:
            futures = [executor.submit(call_master_api, ff_uid) for _ in range(target_reqs)]
            api_results = [fut.result() for fut in futures]

    for req_idx, api_res in enumerate(api_results):
        if isinstance(api_res, dict) and "error" not in api_res:
            b_val = _extract_likes_before(api_res)
            a_val = _extract_likes_after(api_res)
            s_val = _extract_likes_sent(api_res, b_val, a_val)

            nick_val = _extract_player_nickname(api_res)
            if nick_val and not player_nickname:
                player_nickname = nick_val
            player_region = _extract_player_region(api_res)

            if b_val is not None and (first_before is None or b_val < first_before):
                first_before = b_val
            if a_val is not None and (last_after is None or a_val > last_after):
                last_after = a_val

            if s_val > 0:
                success_reqs += 1
                total_likes_given += s_val
            elif not last_error:
                last_error = str(
                    api_res.get("message")
                    or (
                        "Лайки не отправлены (возможно, лимит ID на 24 часа исчерпан)"
                        if is_ru
                        else "Лайк зада нашуд (эҳтимол лимити 24 соатаи ID пур аст)"
                    )
                )
        elif not last_error:
            last_error = str(
                api_res.get("error")
                if isinstance(api_res, dict)
                else ("Сервер не ответил" if is_ru else "Сервер ҷавоб надод")
            )

    if first_before is not None and total_likes_given > 0:
        calc_after = first_before + total_likes_given
        if last_after is None or calc_after > last_after:
            last_after = calc_after

    if success_reqs > 0 and total_likes_given > 0:
        uid_cds[str(ff_uid)] = now_ts
        user["orders_count"] = int(user.get("orders_count", 0)) + 1
        user["step"] = None
        user["pending_ff_uid"] = ""

        time_str = datetime.datetime.fromtimestamp(now_ts).strftime("%H:%M")

        if is_vip or is_autolike_package(likes):
            total_days = int(vip_days) if is_vip else calc_autolike_days(likes)
            daily_quota = int(vip_daily_likes) if is_vip else 200
            rem_days = max(0, total_days - 1)
            user["limit_used"] = int(user.get("limit_used", 0)) + needed_reqs
            state["reseller_used"] = int(state.get("reseller_used", 0)) + success_reqs
            user["balance"] = round(max(0.0, balance - price), 2)
            user["pending_vip_daily"] = 0
            user["pending_vip_days"] = 0

            if rem_days > 0:
                jobs = state.setdefault("auto_like_jobs", [])
                jobs.append({
                    "chat_id": chat_id,
                    "tg_user_id": tg_user_id,
                    "ff_uid": str(ff_uid),
                    "package_likes": int(likes),
                    "total_days": total_days,
                    "remaining_days": rem_days,
                    "daily_likes": daily_quota,
                    "is_vip": is_vip,
                    "schedule_time": time_str,
                    "next_run_ts": now_ts + 24 * 3600,
                    "nickname": player_nickname,
                    "region": player_region,
                })

            save_state(state)

            new_rem = get_user_remaining_limit(user)
            new_tot = int(user.get("limit_total", 0))

            if is_vip:
                if is_ru:
                    name_line = f"👤 Ник: <b>{player_nickname}</b>\n" if player_nickname else ""
                    region_line = f"🌍 Регион: <b>{player_region}</b>\n"
                    before_line = f"📉 Было лайков: <b>{first_before}</b>\n" if first_before is not None else ""
                    after_line = f"📈 Стало лайков: <b>{last_after}</b>\n" if last_after is not None else ""
                    sched_info = (
                        f"👑 Этот ID будет ежедневно в <b>{time_str}</b> автоматически получать по <b>{daily_quota} VIP-лайков</b> в течение <b>{total_days}</b> дн. (осталось: <b>{rem_days}</b> дн.).\n"
                        if rem_days > 0
                        else f"🏁 <b>Пакет VIP LIKE ({daily_quota} лайков на 1 день) выполнен!</b>\n"
                    )
                    send_message(
                        chat_id,
                        f"👑 <b>VIP LIKE успешно активирован!</b>\n"
                        f"🆔 UID: <code>{ff_uid}</code>\n"
                        f"{name_line}"
                        f"{region_line}"
                        f"{before_line}"
                        f"{after_line}"
                        f"❤️ Отправлено сегодня: <b>+{total_likes_given}</b> VIP-лайков (всего пакет: <b>{likes}</b> лайков / {total_days} дн.)\n"
                        f"{sched_info}"
                        f"💸 Списано: <b>{price:.2f} с.</b> (списано лимита: <b>{needed_reqs}</b>)\n"
                        f"💳 Остаток баланса: <b>{user['balance']:.2f} с.</b>\n"
                        f"📉 Остаток лимита: <b>{new_rem}</b> / {new_tot}\n\n"
                        f"🎁 <i>Приглашайте друзей и получайте бесплатные лайки -> раздел 👥 Реферал!</i>",
                        main_kb,
                    )
                else:
                    name_line = f"👤 Ном: <b>{player_nickname}</b>\n" if player_nickname else ""
                    region_line = f"🌍 Регион: <b>{player_region}</b>\n"
                    before_line = f"📉 Пеш аз лайк буд: <b>{first_before}</b>\n" if first_before is not None else ""
                    after_line = f"📈 Баъд аз лайк шуд: <b>{last_after}</b>\n" if last_after is not None else ""
                    sched_info = (
                        f"👑 Ин ID ҳар рӯз соати <b>{time_str}</b> худкор <b>{daily_quota} VIP-лайк</b> мегирад дар давоми <b>{total_days}</b> рӯз (боқӣ монд: <b>{rem_days}</b> рӯз).\n"
                        if rem_days > 0
                        else f"🏁 <b>Бастаи VIP LIKE ({daily_quota} лайк барои 1 рӯз) иҷро шуд!</b>\n"
                    )
                    send_message(
                        chat_id,
                        f"👑 <b>VIP LIKE бомуваффақият фаъол шуд!</b>\n"
                        f"🆔 UID: <code>{ff_uid}</code>\n"
                        f"{name_line}"
                        f"{region_line}"
                        f"{before_line}"
                        f"{after_line}"
                        f"❤️ Имрӯз рафт: <b>+{total_likes_given}</b> VIP-лайк (ҳамагӣ баста: <b>{likes}</b> лайк / {total_days} рӯз)\n"
                        f"{sched_info}"
                        f"💸 Сарф шуд: <b>{price:.2f} с.</b> (лимити гирифташуда: <b>{needed_reqs}</b>)\n"
                        f"💳 Баланси боқимонда: <b>{user['balance']:.2f} с.</b>\n"
                        f"📉 Лимити боқимонда: <b>{new_rem}</b> / {new_tot}\n\n"
                        f"🎁 <i>Дӯстонро даъват кунед ва лайки ройгон гиред -> бахши 👥 Реферал!</i>",
                        main_kb,
                    )
            elif is_ru:
                name_line = f"👤 Ник: <b>{player_nickname}</b>\n" if player_nickname else ""
                region_line = f"🌍 Регион: <b>{player_region}</b>\n"
                before_line = f"📉 Было лайков: <b>{first_before}</b>\n" if first_before is not None else ""
                after_line = f"📈 Стало лайков: <b>{last_after}</b>\n" if last_after is not None else ""
                send_message(
                    chat_id,
                    f"✅ <b>Авто-лайки активированы!</b>\n"
                    f"🆔 UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"{region_line}"
                    f"{before_line}"
                    f"{after_line}"
                    f"❤️ Отправлено сегодня: <b>+{total_likes_given}</b> лайков (всего пакет: <b>{likes}</b> лайков)\n"
                    f"🔄 Этот ID будет ежедневно в <b>{time_str}</b> автоматически получать <b>200 лайков</b> (в течение <b>{total_days}</b> дн. до завершения пакета <b>{likes}</b> лайков).\n"
                    f"⏳ Осталось дней авто-лайков: <b>{rem_days}</b> дн.\n"
                    f"💸 Списано: <b>{price:.2f} с.</b> (списано лимита: <b>{needed_reqs}</b>)\n"
                    f"💳 Остаток баланса: <b>{user['balance']:.2f} с.</b>\n"
                    f"📉 Остаток лимита: <b>{new_rem}</b> / {new_tot}\n\n"
                    f"🎁 <i>Приглашайте друзей и получайте бесплатные лайки -> раздел 👥 Реферал!</i>",
                    main_kb,
                )
            else:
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
                    main_kb,
                )
        else:
            charged_reqs = min(needed_reqs, max(1, success_reqs))
            user["limit_used"] = int(user.get("limit_used", 0)) + charged_reqs
            state["reseller_used"] = int(state.get("reseller_used", 0)) + success_reqs
            if charged_reqs >= needed_reqs:
                actual_price = price
            else:
                actual_price = round((charged_reqs / max(1, needed_reqs)) * price, 2)
            user["balance"] = round(max(0.0, balance - actual_price), 2)
            save_state(state)

            new_rem = get_user_remaining_limit(user)
            new_tot = int(user.get("limit_total", 0))

            if is_ru:
                name_line = f"👤 Ник: <b>{player_nickname}</b>\n" if player_nickname else ""
                region_line = f"🌍 Регион: <b>{player_region}</b>\n"
                before_line = f"📉 Было лайков: <b>{first_before}</b>\n" if first_before is not None else ""
                after_line = f"📈 Стало лайков: <b>{last_after}</b>\n" if last_after is not None else ""
                send_message(
                    chat_id,
                    f"✅ <b>Результат отправки лайков!</b>\n"
                    f"🆔 UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"{region_line}"
                    f"{before_line}"
                    f"{after_line}"
                    f"❤️ Отправлено ботом: <b>+{total_likes_given}</b> лайков\n"
                    f"💸 Списано: <b>{actual_price:.2f} с.</b>\n"
                    f"💳 Остаток баланса: <b>{user['balance']:.2f} с.</b>\n"
                    f"📉 Остаток лимита: <b>{new_rem}</b> / {new_tot}\n\n"
                    f"🎁 <i>Приглашайте друзей и получайте бесплатные лайки -> раздел 👥 Реферал!</i>",
                    main_kb,
                )
            else:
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
                    main_kb,
                )
    else:
        user["step"] = None
        user["pending_ff_uid"] = ""
        save_state(state)
        if is_ru:
            err_detail = f"\nПричина: <code>{last_error}</code>" if last_error else ""
            send_message(
                chat_id,
                f"⚠️ <b>Лайки не отправлены</b>{err_detail}\n"
                "💳 Ваш баланс и лимит не списаны (остались без изменений).",
                main_kb,
            )
        else:
            err_detail = f"\nСабаб: <code>{last_error}</code>" if last_error else ""
            send_message(
                chat_id,
                f"⚠️ <b>Лайк ирсол нашуд</b>{err_detail}\n"
                "💳 Баланс ва лимити шумо беҳуда сарф нашуд (бетағйир монд).",
                main_kb,
            )


@app.route("/", methods=["GET"])
def home():
    return f"{BOT_BRAND} webhook is active."


def _get_client_ip() -> str:
    xff = (request.headers.get("X-Forwarded-For") or "").strip()
    if xff:
        return xff.split(",")[0].strip()
    return (request.remote_addr or "").strip()


@app.route("/reseller-api", methods=["GET", "POST"])
def reseller_api():
    if not RESELLER_API_ENABLED:
        return jsonify({"status": "error", "error": "Reseller API is disabled"}), 403

    caller_ip = _get_client_ip()
    if RESELLER_ALLOWED_IPS and caller_ip not in RESELLER_ALLOWED_IPS:
        return jsonify({"status": "error", "error": "IP not allowed"}), 403

    client_key = (request.values.get("key") or "").strip()
    ff_uid = (request.values.get("uid") or "").strip()

    if not client_key:
        return jsonify({"status": "error", "error": "Missing API key"}), 401

    if not ff_uid or not ff_uid.isdigit():
        return jsonify({"status": "error", "error": "UID must be a numeric string"}), 400

    state = load_state()
    now_ts = time.time()
    rate_log = state.setdefault("api_rate_log", {})
    rate_key = f"{client_key}:{caller_ip or 'unknown'}"
    raw_hits = rate_log.get(rate_key, [])
    recent_hits = [float(t) for t in raw_hits if isinstance(t, (int, float)) and (now_ts - float(t)) < 60.0]
    if len(recent_hits) >= RESELLER_RATE_LIMIT_PER_MIN:
        rate_log[rate_key] = recent_hits
        save_state(state)
        return jsonify({"status": "error", "error": "Rate limit exceeded"}), 429

    api_clients = state.get("api_clients", {})
    client_info = api_clients.get(client_key)

    if not isinstance(client_info, dict) or client_info.get("disabled") is True:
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

    req_count_raw = (request.values.get("count") or request.values.get("reqs") or "").strip()
    if req_count_raw.isdigit():
        desired_calls = max(1, int(req_count_raw))
    else:
        desired_calls = 2 if client_remaining >= 2 else 1

    calls_to_make = min(desired_calls, client_remaining)

    if calls_to_make == 1:
        raw_results = [call_master_api(ff_uid)]
    else:
        with ThreadPoolExecutor(max_workers=calls_to_make) as executor:
            futs = [executor.submit(call_master_api, ff_uid) for _ in range(calls_to_make)]
            raw_results = [fut.result() for fut in futs]

    success_calls = 0
    total_likes_given = 0
    first_before: int | None = None
    last_after: int | None = None
    player_nickname = ""
    player_level = None
    player_region = "RU"
    last_error = ""

    for api_res in raw_results:
        if isinstance(api_res, dict) and "error" not in api_res:
            b_val = _extract_likes_before(api_res)
            a_val = _extract_likes_after(api_res)
            s_val = _extract_likes_sent(api_res, b_val, a_val)

            nick_val = _extract_player_nickname(api_res)
            if nick_val and not player_nickname:
                player_nickname = nick_val
            if "PlayerLevel" in api_res and api_res["PlayerLevel"] is not None:
                player_level = api_res["PlayerLevel"]
            player_region = _extract_player_region(api_res)

            if b_val is not None and (first_before is None or b_val < first_before):
                first_before = b_val
            if a_val is not None and (last_after is None or a_val > last_after):
                last_after = a_val

            if s_val > 0:
                success_calls += 1
                total_likes_given += s_val
            elif not last_error:
                last_error = str(api_res.get("message") or "Likes not sent (possibly 24h ID limit)")
        elif not last_error:
            last_error = str(api_res.get("error") if isinstance(api_res, dict) else "Upstream API error")

    if first_before is not None and total_likes_given > 0:
        calc_after = first_before + total_likes_given
        if last_after is None or calc_after > last_after:
            last_after = calc_after

    if success_calls <= 0 or total_likes_given <= 0:
        return jsonify({
            "status": "error",
            "error": last_error or "Upstream API error",
        }), 502

    recent_hits.append(now_ts)
    rate_log[rate_key] = recent_hits
    client_info["used"] = client_used + success_calls
    api_clients[client_key] = client_info
    state["api_clients"] = api_clients
    state["reseller_used"] = int(state.get("reseller_used", 0)) + success_calls
    save_state(state)

    new_client_remaining = max(0, client_limit - int(client_info["used"]))

    return jsonify({
        "status": "success",
        "uid": ff_uid,
        "LikesGivenByAPI": total_likes_given,
        "LikesbeforeCommand": first_before,
        "LikesafterCommand": last_after,
        "PlayerNickname": player_nickname,
        "PlayerLevel": player_level,
        "PlayerRegion": player_region,
        "requests_used": success_calls,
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

        u_rec = state.get("users", {}).get(str(uid_int), {})
        u_lang = norm_lang(u_rec.get("lang", "tg") if isinstance(u_rec, dict) else "tg")
        is_ru = u_lang == "ru"

        daily_quota = int(job.get("daily_likes", 200))
        daily_reqs = max(1, int(math.ceil(daily_quota / 100.0)))
        day_success_reqs = 0
        day_likes_sent = 0
        b_val = None
        a_val = None
        nick_val = str(job.get("nickname", ""))
        reg_val = str(job.get("region", "RU"))
        had_api_error = False

        if daily_reqs == 1:
            cron_results = [call_master_api(ff_uid)]
        else:
            with ThreadPoolExecutor(max_workers=daily_reqs) as executor:
                futs = [executor.submit(call_master_api, ff_uid) for _ in range(daily_reqs)]
                cron_results = [f.result() for f in futs]

        for api_res in cron_results:
            if isinstance(api_res, dict) and "error" not in api_res:
                cur_b = _extract_likes_before(api_res)
                cur_a = _extract_likes_after(api_res)
                cur_s = _extract_likes_sent(api_res, cur_b, cur_a)
                nick_val = _extract_player_nickname(api_res) or nick_val
                reg_val = _extract_player_region(api_res)
                if cur_b is not None and (b_val is None or cur_b < b_val):
                    b_val = cur_b
                if cur_a is not None and (a_val is None or cur_a > a_val):
                    a_val = cur_a
                if cur_s > 0:
                    day_success_reqs += 1
                    day_likes_sent += cur_s
            else:
                had_api_error = True

        if b_val is not None and day_likes_sent > 0:
            calc_a = b_val + day_likes_sent
            if a_val is None or calc_a > a_val:
                a_val = calc_a

        if day_success_reqs > 0 and day_likes_sent > 0:
            uid_cds[ff_uid] = now_ts
            state["reseller_used"] = int(state.get("reseller_used", 0)) + day_success_reqs
            rem_days -= 1
            processed += 1

            if is_ru:
                name_line = f"👤 Ник: <b>{nick_val}</b>\n" if nick_val else ""
                before_line = f"📉 Было лайков: <b>{b_val}</b>\n" if b_val is not None else ""
                after_line = f"📈 Стало лайков: <b>{a_val}</b>\n" if a_val is not None else ""
                is_vip_job = bool(job.get("is_vip")) or daily_quota > 200
                title_ru = "👑 <b>Ежедневные VIP LIKE выполнены!</b>" if is_vip_job else "🔄 <b>Ежедневные авто-лайки выполнены!</b>"
                if rem_days > 0:
                    status_line = f"🔄 Этот ID ежедневно в <b>{sched_time}</b> автоматически получает <b>{daily_quota} лайков</b> (осталось: <b>{rem_days}</b> дн.).\n"
                else:
                    status_line = f"🏁 <b>Пакет на {pkg_likes} лайков полностью завершён!</b>\n"

                send_message(
                    c_id,
                    f"{title_ru}\n"
                    f"🆔 UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"🌍 Регион: <b>{reg_val}</b>\n"
                    f"{before_line}"
                    f"{after_line}"
                    f"❤️ Отправлено ботом: <b>+{day_likes_sent}</b> лайков\n"
                    f"{status_line}",
                    build_main_keyboard(u_lang),
                )
            else:
                is_vip_job = bool(job.get("is_vip")) or daily_quota > 200
                title_tg = "👑 <b>VIP LIKE-и ҳаррӯза иҷро шуд!</b>" if is_vip_job else "🔄 <b>Авто-лайки ҳаррӯза иҷро шуд!</b>"
                name_line = f"👤 Ном: <b>{nick_val}</b>\n" if nick_val else ""
                before_line = f"📉 Пеш аз лайк буд: <b>{b_val}</b>\n" if b_val is not None else ""
                after_line = f"📈 Баъд аз лайк шуд: <b>{a_val}</b>\n" if a_val is not None else ""
                if rem_days > 0:
                    status_line = f"🔄 Ин ID ҳар рӯз соати <b>{sched_time}</b> худкор <b>{daily_quota} лайк</b> мегирад (боқӣ монд: <b>{rem_days}</b> рӯз).\n"
                else:
                    status_line = f"🏁 <b>Бастаи {pkg_likes} лайк ба пуррагӣ тамом шуд!</b>\n"

                send_message(
                    c_id,
                    f"{title_tg}\n"
                    f"🆔 UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"🌍 Регион: <b>{reg_val}</b>\n"
                    f"{before_line}"
                    f"{after_line}"
                    f"❤️ Аз бот рафт: <b>+{day_likes_sent}</b> лайк\n"
                    f"{status_line}",
                    build_main_keyboard(u_lang),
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
    if TELEGRAM_WEBHOOK_SECRET:
        header_secret = (request.headers.get("X-Telegram-Bot-Api-Secret-Token") or "").strip()
        if header_secret != TELEGRAM_WEBHOOK_SECRET:
            return jsonify({"status": "error", "error": "Unauthorized"}), 401
    update = request.get_json(silent=True) or {}

    callback_query = update.get("callback_query")
    if callback_query:
        cq_id = callback_query.get("id", "")
        data = callback_query.get("data", "")
        from_user = callback_query.get("from", {})
        tg_user_id = from_user.get("id")
        first_name = from_user.get("first_name", "")
        cq_msg = callback_query.get("message", {})
        chat_id = cq_msg.get("chat", {}).get("id", tg_user_id)
        cq_msg_id = cq_msg.get("message_id")

        answer_callback(cq_id)
        if _is_rate_limited_user(tg_user_id):
            return "ok", 200

        state = load_state()
        user = get_user(state, tg_user_id)

        if data in ("set_lang_tg", "set_lang_ru"):
            chosen_lang = "ru" if data == "set_lang_ru" else "tg"
            user["lang"] = chosen_lang
            user["step"] = None
            save_state(state)
            finalize_referral_after_lang(state, tg_user_id, first_name)
            edit_message(
                chat_id,
                cq_msg_id,
                main_menu_text(first_name, tg_user_id, chosen_lang),
                build_main_keyboard(chosen_lang),
            )
            return "ok", 200

        lang = norm_lang(user.get("lang", "tg"))
        is_ru = lang == "ru"
        main_kb = build_main_keyboard(lang)
        back_kb = build_back_keyboard(lang)
        save_state(state)

        if data == "back_main":
            user["step"] = None
            user["pending_ff_uid"] = ""
            save_state(state)
            edit_message(chat_id, cq_msg_id, main_menu_text(first_name, tg_user_id, lang), main_kb)
            return "ok", 200

        if data == "confirm_uid_yes":
            ff_uid = str(user.get("pending_ff_uid", "")).strip()
            if not ff_uid or not ff_uid.isdigit():
                user["step"] = "waiting_ff_uid"
                user["pending_ff_uid"] = ""
                save_state(state)
                msg = (
                    "❌ ID не найден. Пожалуйста, введите ID Free Fire заново:"
                    if is_ru
                    else "❌ ID ёфт нашуд. Лутфан ID-и Free Fire-ро дубора ворид кунед:"
                )
                edit_message(chat_id, cq_msg_id, msg, back_kb)
                return "ok", 200

            likes = int(user.get("pending_likes", 200))
            price = float(user.get("pending_price", calc_package_price(200)))
            v_daily = int(user.get("pending_vip_daily", 0))
            v_days = int(user.get("pending_vip_days", 0))
            if v_daily > 0 and v_days > 0:
                needed_reqs = calc_vip_total_reqs(v_daily, v_days)
            else:
                needed_reqs = int(user.get("pending_reqs", 0)) or calc_package_reqs(likes)

            user["step"] = None
            user["pending_ff_uid"] = ""
            save_state(state)

            proc_txt = (
                f"⏳ <b>Подтверждено!</b> Отправляем лайки на ID <code>{ff_uid}</code>..."
                if is_ru
                else f"⏳ <b>Тасдиқ шуд!</b> Ба ID <code>{ff_uid}</code> лайк зада шуда истодааст..."
            )
            edit_message(chat_id, cq_msg_id, proc_txt, {"inline_keyboard": []})
            execute_like_order(chat_id, tg_user_id, ff_uid, likes, price, needed_reqs, v_daily, v_days)
            return "ok", 200

        if data == "confirm_uid_no":
            user["pending_ff_uid"] = ""
            user["step"] = "waiting_ff_uid"
            save_state(state)
            msg = (
                "🔄 Хорошо! Введите правильный ID игрока Free Fire заново:"
                if is_ru
                else "🔄 Хуб! ID-и дурусти Free Fire-ро дубора нависед:"
            )
            edit_message(chat_id, cq_msg_id, msg, back_kb)
            return "ok", 200

        if data == "menu_rules":
            user["step"] = None
            save_state(state)
            edit_message(chat_id, cq_msg_id, get_rules_text(lang), back_kb)
            return "ok", 200

        if data == "menu_admin":
            user["step"] = "waiting_admin_message"
            save_state(state)
            msg = (
                "🎧 <b>Служба поддержки (Support)</b>\n"
                "✍️ Напишите ваш вопрос или обращение прямо в этот чат (можно прикрепить фото или скриншот):"
                if is_ru
                else "🎧 <b>Маркази дастгирӣ (Support)</b>\n"
                "✍️ Савол ё муроҷиати худро дар ҳамин чат нависед (метавонед расм ё скриншот ҳам фиристед):"
            )
            edit_message(chat_id, cq_msg_id, msg, back_kb)
            return "ok", 200

        if data == "menu_topup":
            user["step"] = "waiting_topup_amount"
            save_state(state)
            min_amt = int(MIN_TOPUP_AMOUNT) if MIN_TOPUP_AMOUNT.is_integer() else MIN_TOPUP_AMOUNT
            msg = (
                f"💰 <b>Пополнение баланса и лимита</b>\n"
                f"На какую сумму вы хотите пополнить баланс?\n"
                f"• Минимум: <b>{min_amt} с.</b> (1 с. = 1 лимит = 100 лайков)\n"
                f"• Для каждого пополнения выдаётся уникальный код <b>Ордера</b>."
                if is_ru
                else f"💰 <b>Пуркунии баланс ва лимит</b>\n"
                f"Чанд сомонӣ пур мекунед?\n"
                f"• Ҳадди ақал: <b>{min_amt} с.</b> (1 с. = 1 лимит = 100 лайк)\n"
                f"• Барои ҳар пуркунӣ рамзи махсуси <b>Ордер</b> дода мешавад."
            )
            edit_message(chat_id, cq_msg_id, msg, back_kb)
            return "ok", 200

        if data == "topup_paid":
            order_code = str(user.get("pending_order_code") or "").strip()
            if not order_code:
                order_code = create_topup_order_code(state, tg_user_id)
                user["pending_order_code"] = order_code
            user["step"] = "waiting_topup_receipt"
            save_state(state)
            msg = (
                f"📸 <b>Пожалуйста, отправьте чек!</b>\n"
                f"🧾 Номер Ордера: <code>{order_code}</code>\n\n"
                f"Отправьте фото или скриншот чека об оплате (с ордером <code>{order_code}</code> в комментарии) прямо в этот чат."
                if is_ru
                else f"📸 <b>Лутфан чекро фиристед!</b>\n"
                f"🧾 Рақами Ордер: <code>{order_code}</code>\n\n"
                f"Акс ё скриншоти чеки пардохтро (бо ордери <code>{order_code}</code> дар комментарий) ба ҳамин чат равон кунед."
            )
            edit_message(chat_id, cq_msg_id, msg, {"inline_keyboard": []})
            return "ok", 200

        if data == "menu_ff_likes":
            user["step"] = "choosing_pack"
            save_state(state)
            msg = (
                "🔥 <b>Официальные лайки Free Fire</b>\n"
                "⚡ <b>Мгновенно (200 лайков):</b> приходят на профиль за 10 секунд\n"
                "🔄 <b>Авто-лайки (400–40 000):</b> каждый день в назначенное время автоматически начисляется по 200 лайков!\n"
                "⚠️ На один UID лайки отправляются 1 раз в 24 часа.\n\n"
                "👇 Выберите нужный пакет:"
                if is_ru
                else "🔥 <b>Лайки расмии Free Fire</b>\n"
                "⚡ <b>Якбора (200 лайк):</b> дар 10 сония ба профил меравад\n"
                "🔄 <b>Авто-лайк (400–40 000):</b> ҳар рӯз соати муайян 200 лайк худкор меравад!\n"
                "⚠️ Барои ҳар UID дар 24 соат 1 бор зада мешавад.\n\n"
                "👇 Бастаи дилхоҳро интихоб кунед:"
            )
            edit_message(chat_id, cq_msg_id, msg, build_like_menu_keyboard(lang))
            return "ok", 200

        if data == "menu_vip_likes":
            user["step"] = "choosing_vip_pack"
            save_state(state)
            msg = (
                "👑 <b>VIP LIKE — Усиленные ежедневные пакеты!</b>\n\n"
                "🔥 <b>600 лайков в день</b> — выберите срок от <b>1 до 10 дней</b>\n"
                "💎 <b>1200 лайков в день</b> — выберите срок от <b>1 до 15 дней</b>\n"
                "⚡ Первый день начисляется сразу, далее каждый день автоматически в это же время!\n\n"
                "👇 Выберите VIP-тариф:"
                if is_ru
                else "👑 <b>VIP LIKE — Бастаҳои пурқуввати ҳаррӯза!</b>\n\n"
                "🔥 <b>600 лайк дар як рӯз</b> — мӯҳлат аз <b>1 то 10 рӯз</b>\n"
                "💎 <b>1200 лайк дар як рӯз</b> — мӯҳлат аз <b>1 то 15 рӯз</b>\n"
                "⚡ Рӯзи якум фавран меравад, рӯзҳои баъдӣ ҳар рӯз худкор дар ҳамин соат!\n\n"
                "👇 Тарифи VIP-ро интихоб кунед:"
            )
            edit_message(chat_id, cq_msg_id, msg, build_vip_menu_keyboard(lang))
            return "ok", 200

        if data.startswith("vip_info_"):
            return "ok", 200

        if data.startswith("vip_"):
            parts_v = data.split("_")
            if len(parts_v) == 3 and parts_v[1].isdigit() and parts_v[2].isdigit():
                v_daily = int(parts_v[1])
                v_days = int(parts_v[2])
                if v_daily in VIP_LIKE_TIERS and v_days in VIP_LIKE_TIERS[v_daily]:
                    tot_likes = v_daily * v_days
                    v_price = calc_vip_price(v_daily, v_days)
                    v_reqs = calc_vip_total_reqs(v_daily, v_days)
                    user["step"] = "waiting_ff_uid"
                    user["pending_ff_uid"] = ""
                    user["pending_likes"] = tot_likes
                    user["pending_price"] = v_price
                    user["pending_reqs"] = v_reqs
                    user["pending_vip_daily"] = v_daily
                    user["pending_vip_days"] = v_days
                    save_state(state)
                    msg = (
                        f"👑 Тариф: <b>VIP LIKE — {v_daily} лайков/день × {v_days} дн. ({tot_likes} лайков — {v_price:.2f} с.)</b>\n"
                        f"🆔 Введите ID игрока Free Fire:"
                        if is_ru
                        else f"👑 Тариф: <b>VIP LIKE — {v_daily} лайк/рӯз × {v_days} рӯз ({tot_likes} лайк — {v_price:.2f} с.)</b>\n"
                        f"🆔 ID-и Free Fire-ро нависед:"
                    )
                    edit_message(chat_id, cq_msg_id, msg, back_kb)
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
                user["pending_ff_uid"] = ""
                user["pending_likes"] = selected_likes
                user["pending_price"] = pkg_price
                user["pending_reqs"] = pkg_reqs
                user["pending_vip_daily"] = 0
                user["pending_vip_days"] = 0
                save_state(state)
                msg = (
                    f"📦 Пакет: <b>{selected_likes} лайков ({pkg_price:.2f} с.)</b>\n"
                    f"🆔 Введите ID игрока Free Fire:"
                    if is_ru
                    else f"📦 Баста: <b>{selected_likes} лайк ({pkg_price:.2f} с.)</b>\n"
                    f"🆔 ID-и Free Fire-ро нависед:"
                )
                edit_message(chat_id, cq_msg_id, msg, back_kb)
            return "ok", 200

        if data == "menu_balance":
            rem = get_user_remaining_limit(user)
            tot = int(user.get("limit_total", 0))
            msg = (
                f"💳 <b>Мой баланс</b>\n"
                f"💰 Текущий баланс: <b>{float(user.get('balance', 0.0)):.2f} с.</b>\n"
                f"📊 Ваш остаток лимита: <b>{rem}</b> / {tot}"
                if is_ru
                else f"💳 <b>Баланси ман</b>\n"
                f"💰 Баланси ҷорӣ: <b>{float(user.get('balance', 0.0)):.2f} с.</b>\n"
                f"📊 Лимити боқимондаи шумо: <b>{rem}</b> / {tot}"
            )
            edit_message(chat_id, cq_msg_id, msg, main_kb)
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
                auto_lines = ["\n🔄 <b>Активные авто-лайки:</b>" if is_ru else "\n🔄 <b>Авто-лайкҳои фаъол:</b>"]
                for j in user_jobs:
                    j_uid = str(j.get("ff_uid", ""))
                    j_rem = int(j.get("remaining_days", 0))
                    j_pkg = int(j.get("package_likes", 0))
                    j_time = str(j.get("schedule_time") or "—")
                    j_nick = str(j.get("nickname") or "")
                    nick_part = f" ({j_nick})" if j_nick else ""
                    j_daily = int(j.get("daily_likes", 200))
                    j_tag = "👑 VIP" if (j.get("is_vip") or j_daily > 200) else "🔄"
                    if is_ru:
                        auto_lines.append(
                            f"• {j_tag} UID <code>{j_uid}</code>{nick_part} — <b>{j_daily}/день</b> (пакет <b>{j_pkg}</b>), время <b>{j_time}</b>, осталось: <b>{j_rem}</b> дн."
                        )
                    else:
                        auto_lines.append(
                            f"• {j_tag} UID <code>{j_uid}</code>{nick_part} — <b>{j_daily}/рӯз</b> (бастаи <b>{j_pkg}</b>), соати <b>{j_time}</b>, монд: <b>{j_rem}</b> рӯз"
                        )
                auto_section = "\n".join(auto_lines)
            else:
                auto_section = (
                    "\n🔄 Активные авто-лайки: <b>нет</b>"
                    if is_ru
                    else "\n🔄 Авто-лайкҳои фаъол: <b>нест</b>"
                )

            if is_ru:
                msg = (
                    f"👤 <b>Мой профиль</b>\n"
                    f"• Имя: <b>{first_name or 'Пользователь'}</b>\n"
                    f"• ID: <code>{tg_user_id}</code>\n"
                    f"• Баланс: <b>{float(user.get('balance', 0.0)):.2f} с.</b>\n"
                    f"• Лимит: <b>{rem}</b> / {tot}\n"
                    f"• Выполненных заказов: <b>{orders_cnt}</b>\n"
                    f"• Приглашённых друзей: <b>{ref_cnt}</b> (доход: <b>{ref_earn:.2f} с.</b>)"
                    f"{auto_section}"
                )
            else:
                msg = (
                    f"👤 <b>Профили ман</b>\n"
                    f"• Ном: <b>{first_name or 'Корбар'}</b>\n"
                    f"• ID: <code>{tg_user_id}</code>\n"
                    f"• Баланс: <b>{float(user.get('balance', 0.0)):.2f} с.</b>\n"
                    f"• Лимит: <b>{rem}</b> / {tot}\n"
                    f"• Фармоишҳои иҷрошуда: <b>{orders_cnt}</b>\n"
                    f"• Дӯстони даъватшуда: <b>{ref_cnt}</b> (даромад: <b>{ref_earn:.2f} с.</b>)"
                    f"{auto_section}"
                )
            edit_message(chat_id, cq_msg_id, msg, main_kb)
            return "ok", 200

        if data == "menu_referral":
            bot_uname = get_bot_username(state)
            ref_cnt = int(user.get("referrals_count", 0))
            ref_earn = float(user.get("referral_earned", 0.0))
            ref_diamonds = min(REFERRAL_DIAMOND_GOAL, int(user.get("referral_diamonds", 0)))
            pct = int(round(REFERRAL_TOPUP_PERCENT * 100))
            goal_reached = ref_diamonds >= REFERRAL_DIAMOND_GOAL

            if bot_uname:
                ref_link = f"https://t.me/{bot_uname}?start={tg_user_id}"
                share_text = (
                    f"💎🔥 Забирай алмазы и лайки Free Fire в {BOT_BRAND}! Заходи по ссылке: {ref_link}"
                    if is_ru
                    else f"💎🔥 Дар {BOT_BRAND} алмос ва лайки Free Fire гир! Бо ин линк даро: {ref_link}"
                )
                share_url = f"https://t.me/share/url?url={quote(ref_link)}&text={quote(share_text)}"
                ref_kb = {
                    "inline_keyboard": [
                        [{"text": "📤 Отправить друзьям" if is_ru else "📤 Фиристодан ба дӯстон", "url": share_url}],
                        [{"text": "⬅️ Назад" if is_ru else "⬅️ Бозгашт", "callback_data": "back_main"}],
                    ]
                }
                link_block = (
                    f"🔗 <b>Ваша личная ссылка (нажмите, чтобы скопировать):</b>\n<code>{ref_link}</code>"
                    if is_ru
                    else f"🔗 <b>Линки шахсии шумо (барои копия пахш кунед):</b>\n<code>{ref_link}</code>"
                )
            else:
                ref_kb = back_kb
                link_block = (
                    f"🆔 Ваш код приглашения: <code>/start {tg_user_id}</code>"
                    if is_ru
                    else f"🆔 Рамзи даъвати шумо: <code>/start {tg_user_id}</code>"
                )

            if is_ru:
                claim_note = (
                    "\n\n🎉🔥 <b>Вы достигли лимита 120 алмазов!</b>\n"
                    "Пожалуйста, отправьте сюда ваш <b>ID аккаунта Free Fire</b> вместе с <b>ником (именем аккаунта)</b>!"
                    if goal_reached
                    else ""
                )
                msg = (
                    f"💎🔥 <b>Алмаз Реферал — {BOT_BRAND}</b> 🔥💎\n\n"
                    f"🚀 Зовите друзей и собирайте алмазы на прокачку:\n"
                    f"• За каждого вошедшего друга: <b>+{REFERRAL_DIAMOND_BONUS} 💎 алмазов</b> (лимит до <b>{REFERRAL_DIAMOND_GOAL} 💎</b>)!\n"
                    f"• Дополнительно: <b>+{pct}%</b> с пополнений!\n\n"
                    f"📊 <b>Ваша статистика:</b>\n"
                    f"• Приглашено: <b>{ref_cnt}</b> чел.\n"
                    f"• Собрано алмазов: <b>{ref_diamonds} / {REFERRAL_DIAMOND_GOAL} 💎</b>\n"
                    f"• Доход с баланса: <b>{ref_earn:.2f} с.</b>"
                    f"{claim_note}\n\n"
                    f"{link_block}"
                )
            else:
                claim_note = (
                    "\n\n🎉🔥 <b>Шумо ба лимити 120 алмос расидед!</b>\n"
                    "Лутфан <b>ID-и акаунти худро</b> якҷоя бо <b>номи акаунтатон (ник)</b> ба ҳамин чат равон кунед!"
                    if goal_reached
                    else ""
                )
                msg = (
                    f"💎🔥 <b>Алмаз Реферал — {BOT_BRAND}</b> 🔥💎\n\n"
                    f"🚀 Дӯстонро даъват кунед ва алмос ҷамъ кунед:\n"
                    f"• Барои ҳар одами даромадагӣ: <b>+{REFERRAL_DIAMOND_BONUS} 💎 алмос</b> (лимит то <b>{REFERRAL_DIAMOND_GOAL} 💎</b>)!\n"
                    f"• Инчунин: <b>+{pct}%</b> аз пуркунӣ!\n\n"
                    f"📊 <b>Омори шумо:</b>\n"
                    f"• Даъватшудагон: <b>{ref_cnt}</b> нафар\n"
                    f"• Алмосҳои ҷамъшуда: <b>{ref_diamonds} / {REFERRAL_DIAMOND_GOAL} 💎</b>\n"
                    f"• Даромади балансӣ: <b>{ref_earn:.2f} с.</b>"
                    f"{claim_note}\n\n"
                    f"{link_block}"
                )
            if goal_reached and not user.get("step"):
                user["step"] = "waiting_diamond_claim"
                save_state(state)
            edit_message(chat_id, cq_msg_id, msg, ref_kb)
            return "ok", 200

        if data.startswith("confirm_topup_"):
            if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
                send_message(chat_id, "⛔ Ин амал танҳо барои админ дастрас аст.", main_kb)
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
                    t_lang = norm_lang(target_u.get("lang", "tg"))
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
                    if t_lang == "ru":
                        send_message(
                            int(target_uid_str),
                            f"✅ <b>Оплата подтверждена!</b>\n"
                            f"💰 На ваш баланс зачислено <b>+{amt_val:.2f} с.</b> и <b>+{add_l}</b> лимита.\n"
                            f"💳 Текущий баланс: <b>{new_b:.2f} с.</b>\n"
                            f"📊 Ваш остаток лимита: <b>{new_r}</b> / {new_t}",
                            build_main_keyboard(t_lang),
                        )
                    else:
                        send_message(
                            int(target_uid_str),
                            f"✅ <b>Пулатон гузашт!</b>\n"
                            f"💰 Ба балансатон <b>+{amt_val:.2f} с.</b> ва лимитатон <b>+{add_l}</b> илова шуд.\n"
                            f"💳 Баланси кунунӣ: <b>{new_b:.2f} с.</b>\n"
                            f"📊 Лимити боқимондаи шумо: <b>{new_r}</b> / {new_t}",
                            build_main_keyboard(t_lang),
                        )
                    if ref_id_str and ref_bonus > 0:
                        ref_u = get_user(state, int(ref_id_str))
                        r_lang = norm_lang(ref_u.get("lang", "tg"))
                        if r_lang == "ru":
                            send_message(
                                int(ref_id_str),
                                f"🎁 <b>Реферальный бонус!</b>\n"
                                f"Ваш друг (<code>{target_uid_str}</code>) пополнил баланс, и вам начислено <b>+{ref_bonus:.2f} с.</b>!",
                                build_main_keyboard(r_lang),
                            )
                        else:
                            send_message(
                                int(ref_id_str),
                                f"🎁 <b>Бонуси рефералӣ!</b>\n"
                                f"Дӯсти шумо (<code>{target_uid_str}</code>) балансашро пур кард ва ба шумо <b>+{ref_bonus:.2f} с.</b> гузашт!",
                                build_main_keyboard(r_lang),
                            )
            return "ok", 200

        if data.startswith("reject_topup_"):
            if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
                send_message(chat_id, "⛔ Ин амал танҳо барои админ дастрас аст.", main_kb)
                return "ok", 200
            target_uid_str = data.split("reject_topup_", 1)[1].strip()
            if target_uid_str.isdigit():
                target_u = get_user(state, int(target_uid_str))
                t_lang = norm_lang(target_u.get("lang", "tg"))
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
                if t_lang == "ru":
                    send_message(
                        int(target_uid_str),
                        "❌ <b>Заявка на пополнение баланса отклонена.</b>\n"
                        "Пожалуйста, проверьте сумму, номер карты или ордер и попробуйте снова или обратитесь в Support.",
                        build_main_keyboard(t_lang),
                    )
                else:
                    send_message(
                        int(target_uid_str),
                        "❌ <b>Дархости пуркунии баланс рад карда шуд.</b>\n"
                        "Лутфан маблағ, рақами корт ё ордерро санҷида, дубора кӯшиш кунед ё ба Support муроҷиат намоед.",
                        build_main_keyboard(t_lang),
                    )
            return "ok", 200

        return "ok", 200

    message = update.get("message") or update.get("edited_message")
    if not message:
        return "ok", 200

    chat_id = message["chat"]["id"]
    tg_user_id = message.get("from", {}).get("id", chat_id)
    first_name = message.get("from", {}).get("first_name", "")
    username = message.get("from", {}).get("username", "")
    message_id = message.get("message_id")
    text = (message.get("text") or "").strip()
    has_media = bool(message.get("photo") or message.get("document"))

    if not text.startswith("/") and _is_rate_limited_user(tg_user_id):
        return "ok", 200

    state = load_state()
    is_new_user = str(tg_user_id) not in state.get("users", {})
    user = get_user(state, tg_user_id)
    lang = norm_lang(user.get("lang", "tg"))
    is_ru = lang == "ru"
    main_kb = build_main_keyboard(lang)
    back_kb = build_back_keyboard(lang)
    save_state(state)

    if text.startswith("/setlimit"):
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "⛔ Ин фармон танҳо барои админ дастрас аст.", main_kb)
            return "ok", 200

        parts = text.split()
        if len(parts) != 3 or not parts[2].isdigit():
            send_message(
                chat_id,
                "⚠️ Истифодаи дуруст:\n"
                "<code>/setlimit CLIENT_7942_FF 50</code>\n"
                "(Барои бастани дастрасӣ: <code>/setlimit CLIENT_7942_FF 0</code> ё пурра хориҷ кардан: <code>/dellimit CLIENT_7942_FF</code>)",
                main_kb,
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
            main_kb,
        )
        return "ok", 200

    if text == "/listlimits":
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "⛔ Ин фармон танҳо барои админ дастрас аст.", main_kb)
            return "ok", 200

        api_clients = state.get("api_clients", {})
        if not api_clients:
            send_message(
                chat_id,
                "📭 Ҳоло ягон калиди API сохта нашудааст.\n"
                "Барои сохтан: <code>/setlimit CLIENT_7942_FF 50</code>",
                main_kb,
            )
            return "ok", 200

        lines = ["🔑 <b>Рӯйхати калидҳои API:</b>\n"]
        for k, info in api_clients.items():
            lim = int(info.get("limit", 0))
            usd = int(info.get("used", 0))
            rem = max(0, lim - usd)
            lines.append(f"• <code>{k}</code> — боқимонда: <b>{rem}</b> (истифода: {usd}/{lim})")

        send_message(chat_id, "\n".join(lines), main_kb)
        return "ok", 200

    if text.startswith("/dellimit"):
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "⛔ Ин фармон танҳо барои админ дастрас аст.", main_kb)
            return "ok", 200

        parts = text.split()
        if len(parts) != 2:
            send_message(
                chat_id,
                "⚠️ Истифодаи дуруст:\n"
                "<code>/dellimit CLIENT_2</code>",
                main_kb,
            )
            return "ok", 200

        c_key = parts[1].strip()
        api_clients = state.get("api_clients", {})
        existed = c_key in api_clients
        if existed:
            api_clients.pop(c_key, None)
            state["api_clients"] = api_clients

        rate_log = state.get("api_rate_log", {})
        if isinstance(rate_log, dict):
            keys_to_del = [rk for rk in rate_log if rk == c_key or rk.startswith(f"{c_key}:")]
            for rk in keys_to_del:
                rate_log.pop(rk, None)
            state["api_rate_log"] = rate_log

        save_state(state)
        if existed:
            send_message(
                chat_id,
                f"🗑 Реселлер <code>{c_key}</code> пурра аз рӯйхати API хориҷ карда шуд!\n"
                f"Акнун бо калиди <code>{c_key}</code> ҳеҷ дархосте қабул намешавад.",
                main_kb,
            )
        else:
            send_message(
                chat_id,
                f"ℹ️ Калиди <code>{c_key}</code> дар рӯйхати API ёфт нашуд.",
                main_kb,
            )
        return "ok", 200

    if text.startswith("/addbal"):
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "⛔ Ин фармон танҳо барои админ дастрас аст.", main_kb)
            return "ok", 200

        parts = text.split()
        if len(parts) != 3 or not parts[1].isdigit():
            send_message(
                chat_id,
                "⚠️ Истифодаи дуруст: <code>/addbal USER_ID 10</code>",
                main_kb,
            )
            return "ok", 200

        target_uid = parts[1]
        try:
            amount = float(parts[2].replace(",", "."))
        except ValueError:
            send_message(chat_id, "❌ Маблағ бояд рақам бошад (масалан <code>10</code> ё <code>5.5</code>).", main_kb)
            return "ok", 200

        if amount <= 0:
            send_message(chat_id, "❌ Маблағ бояд аз 0 калон бошад.", main_kb)
            return "ok", 200

        target_user = get_user(state, int(target_uid))
        t_lang = norm_lang(target_user.get("lang", "tg"))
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
            main_kb,
        )
        if t_lang == "ru":
            send_message(
                int(target_uid),
                f"✅ <b>Оплата подтверждена!</b>\n"
                f"💰 На ваш баланс зачислено <b>+{amount:.2f} с.</b> и <b>+{added_limit}</b> лимита.\n"
                f"💳 Текущий баланс: <b>{new_bal:.2f} с.</b>\n"
                f"📊 Ваш остаток лимита: <b>{new_rem}</b> / {new_tot}",
                build_main_keyboard(t_lang),
            )
        else:
            send_message(
                int(target_uid),
                f"✅ <b>Пулатон гузашт!</b>\n"
                f"💰 Ба балансатон <b>+{amount:.2f} с.</b> ва лимитатон <b>+{added_limit}</b> илова шуд.\n"
                f"💳 Баланси кунунӣ: <b>{new_bal:.2f} с.</b>\n"
                f"📊 Лимити боқимондаи шумо: <b>{new_rem}</b> / {new_tot}",
                build_main_keyboard(t_lang),
            )
        if ref_id_str and ref_bonus > 0:
            ref_u = get_user(state, int(ref_id_str))
            r_lang = norm_lang(ref_u.get("lang", "tg"))
            if r_lang == "ru":
                send_message(
                    int(ref_id_str),
                    f"🎁 <b>Реферальный бонус!</b>\n"
                    f"Ваш друг (<code>{target_uid}</code>) пополнил баланс, и вам начислено <b>+{ref_bonus:.2f} с.</b>!",
                    build_main_keyboard(r_lang),
                )
            else:
                send_message(
                    int(ref_id_str),
                    f"🎁 <b>Бонуси рефералӣ!</b>\n"
                    f"Дӯсти шумо (<code>{target_uid}</code>) балансашро пур кард ва ба шумо <b>+{ref_bonus:.2f} с.</b> гузашт!",
                    build_main_keyboard(r_lang),
                )
        return "ok", 200

    if text.startswith("/reply"):
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "⛔ Ин фармон танҳо барои админ дастрас аст.", main_kb)
            return "ok", 200

        parts = text.split(maxsplit=2)
        if len(parts) < 3 or not parts[1].isdigit():
            send_message(
                chat_id,
                "⚠️ Истифодаи дуруст: <code>/reply USER_ID Матни ҷавоб</code>",
                main_kb,
            )
            return "ok", 200

        target_uid = int(parts[1])
        reply_text = parts[2]
        t_user = get_user(state, target_uid)
        t_lang = norm_lang(t_user.get("lang", "tg"))
        header = (
            f"📩 <b>Ответ от Support ({BOT_BRAND}):</b>\n\n{reply_text}"
            if t_lang == "ru"
            else f"📩 <b>Ҷавоб аз Support ({BOT_BRAND}):</b>\n\n{reply_text}"
        )
        send_message(target_uid, header, build_main_keyboard(t_lang))
        send_message(
            chat_id,
            f"✅ Ҷавоби шумо ба корбари <code>{target_uid}</code> фиристода шуд.",
            main_kb,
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
        user["pending_ff_uid"] = ""

        seen_refs = state.setdefault("seen_referral_users", {})
        uid_str = str(tg_user_id)
        already_counted_ref = uid_str in seen_refs

        if (
            is_new_user
            and not already_counted_ref
            and not user.get("referred_by")
            and ref_param.isdigit()
            and ref_param != uid_str
            and ref_param in state.get("users", {})
        ):
            user["pending_referral_inviter"] = ref_param
            save_state(state)
        else:
            if user.get("referred_by") and uid_str not in seen_refs:
                seen_refs[uid_str] = str(user.get("referred_by"))
            save_state(state)

        clear_bottom_keyboard(chat_id)
        play_start_animation(chat_id)
        send_message(
            chat_id,
            LANGUAGE_SELECT_TEXT,
            LANGUAGE_SELECT_KEYBOARD,
        )
        return "ok", 200

    if user.get("step") == "waiting_admin_message":
        if not text and not has_media:
            msg = (
                "❌ Пожалуйста, отправьте текстовое сообщение или фото:"
                if is_ru
                else "❌ Лутфан паёми матнӣ ё расм фиристед:"
            )
            send_message(chat_id, msg, back_kb)
            return "ok", 200

        if ADMIN_ID and ADMIN_ID.isdigit():
            user_tag = f" (@{username})" if username else ""
            header = (
                f"🎧 <b>Муроҷиат ба Support ({BOT_BRAND})</b>\n"
                f"👤 Корбар: {first_name}{user_tag}\n"
                f"🆔 ID: <code>{tg_user_id}</code>\n"
                f"Барои ҷавоб: <code>/reply {tg_user_id} Салом!</code>"
            )
            if text:
                send_message(int(ADMIN_ID), f"{header}\n\n💬 <b>Паём:</b>\n{text}", build_main_keyboard("tg"))
            else:
                send_message(int(ADMIN_ID), header, build_main_keyboard("tg"))
                if message_id:
                    forward_message(int(ADMIN_ID), chat_id, message_id)

        user["step"] = None
        save_state(state)
        msg = (
            "✅ Ваше обращение отправлено в Support! Мы ответим вам в ближайшее время."
            if is_ru
            else "✅ Муроҷиати шумо ба Support фиристода шуд! Дар наздиктарин фурсат ҷавоб мегиред."
        )
        send_message(chat_id, msg, main_kb)
        return "ok", 200

    if user.get("step") == "waiting_topup_amount":
        min_amt = int(MIN_TOPUP_AMOUNT) if MIN_TOPUP_AMOUNT.is_integer() else MIN_TOPUP_AMOUNT
        try:
            amount = float(text.replace(",", "."))
        except ValueError:
            msg = (
                f"❌ Введите только число (минимум {min_amt}):"
                if is_ru
                else f"❌ Танҳо рақам ворид кунед (ҳадди ақал {min_amt}):"
            )
            send_message(chat_id, msg, back_kb)
            return "ok", 200

        if amount < MIN_TOPUP_AMOUNT:
            msg = (
                f"❌ Введите минимум <b>{min_amt}</b> сомони:"
                if is_ru
                else f"❌ Ҳадди ақал <b>{min_amt}</b> сомонӣ ворид кунед:"
            )
            send_message(chat_id, msg, back_kb)
            return "ok", 200

        order_code = create_topup_order_code(state, tg_user_id)
        added_lim = calc_limit_from_amount(amount)
        user["pending_topup"] = round(amount, 2)
        user["pending_order_code"] = order_code
        user["step"] = "waiting_topup_receipt"
        save_state(state)

        if is_ru:
            caption_text = (
                f"🧾 Ордер: <code>{order_code}</code>\n"
                f"💰 Сумма: <b>{amount:.2f} с.</b> (+<b>{added_lim}</b> лимита)\n"
                f"🏦 {PAYMENT_BANK} (DC Next)\n"
                f"👤 Получатель: {PAYMENT_HOLDER}\n"
                f"💳 Карта (нажмите, чтобы скопировать):\n"
                f"<code>{PAYMENT_CARD}</code>\n\n"
                f"⚠️ При переводе укажите номер <b>Ордера</b> (<code>{order_code}</code>) в <b>Комментарии</b> к платежу и отправьте чек в этот чат 📸"
            )
        else:
            caption_text = (
                f"🧾 Ордер: <code>{order_code}</code>\n"
                f"💰 Маблағ: <b>{amount:.2f} с.</b> (+<b>{added_lim}</b> лимит)\n"
                f"🏦 {PAYMENT_BANK} (DC Next)\n"
                f"👤 Соҳиб: {PAYMENT_HOLDER}\n"
                f"💳 Корт (барои копия пахш кунед):\n"
                f"<code>{PAYMENT_CARD}</code>\n\n"
                f"⚠️ Ҳангоми фиристодани пул рақами <b>Ордер</b> (<code>{order_code}</code>)-ро дар <b>Комментарий / Шарҳ</b>-и чек нависед ва чекро ба ҳамин чат фиристед 📸"
            )
        topup_kb = build_topup_keyboard(lang, amount=amount, order_code=order_code)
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
            msg = (
                f"✅ <b>Заявка принята!</b>\n"
                f"🧾 Номер Ордера: <code>{order_code}</code>\n"
                f"⏳ Через <b>5 минут</b> средства будут зачислены на ваш баланс."
                if is_ru
                else f"✅ <b>Дархост сабт шуд!</b>\n"
                f"🧾 Рақами Ордер: <code>{order_code}</code>\n"
                f"⏳ Баъд аз <b>5 минут</b> пул ба балансатон гузаронида мешавад."
            )
            send_message(chat_id, msg, {"inline_keyboard": []})
            return "ok", 200

        topup_kb = build_topup_keyboard(lang)
        msg = (
            f"📸 Пожалуйста, отправьте скриншот или чек об оплате (с ордером <code>{order_code}</code> в комментарии) в этот чат или нажмите <b>«✅ Я оплатил»</b>:"
            if is_ru
            else f"📸 Лутфан скриншот ё чеки пардохтро (бо ордери <code>{order_code}</code> дар комментарий) ба ҳамин чат фиристед ё <b>«✅ Пардохт кардам»</b>-ро пахш кунед:"
        )
        send_message(chat_id, msg, topup_kb)
        return "ok", 200

    if user.get("step") == "waiting_diamond_claim":
        if not text and not has_media:
            msg = (
                "❌ Пожалуйста, отправьте ID вашего аккаунта и имя аккаунта (ник):"
                if is_ru
                else "❌ Лутфан ID-и худро ва номи акаунтатонро равон кунед:"
            )
            send_message(chat_id, msg, back_kb)
            return "ok", 200

        ref_diamonds = min(REFERRAL_DIAMOND_GOAL, int(user.get("referral_diamonds", 0)))
        ref_count = int(user.get("referrals_count", 0))
        if ADMIN_ID and ADMIN_ID.isdigit():
            user_tag = f" (@{username})" if username else ""
            admin_msg = (
                f"💎🎉 <b>Дархости гирифтани {ref_diamonds} алмос (Реферал)!</b>\n"
                f"👤 Корбар: {first_name}{user_tag} (<code>{tg_user_id}</code>)\n"
                f"👥 Шумораи рефералҳо: <b>{ref_count}</b>\n"
                f"💎 Алмос: <b>{ref_diamonds} / {REFERRAL_DIAMOND_GOAL}</b>\n"
                f"📝 <b>ID ва номи акаунт:</b> {text or '[расм/медиа]'}\n"
                f"Барои ҷавоб: <code>/reply {tg_user_id} Алмосҳо фиристода шуданд!</code>"
            )
            send_message(int(ADMIN_ID), admin_msg, build_main_keyboard("tg"))
            if not text and message_id:
                forward_message(int(ADMIN_ID), chat_id, message_id)

        user["step"] = None
        save_state(state)
        done_msg = (
            f"✅ <b>Данные отправлены на сервер!</b>\n"
            f"Ваш ID и имя аккаунта отправлены на сервер для начисления <b>{ref_diamonds} 💎 алмазов</b>.\n"
            f"⏳ Через <b>25 минут</b> алмазы будут зачислены на ваш аккаунт и отправлены в этот чат."
            if is_ru
            else f"✅ <b>Маълумотатон ба сервер равона карда шуд!</b>\n"
            f"ID ва номи акаунтатон барои додани <b>{ref_diamonds} 💎 алмос</b> ба сервер равона карда шуд.\n"
            f"⏳ Баъд аз <b>25 минут</b> алмос ба акаунтатон гузаронида мешавад ва дар ҳамин чат равон карда мешавад."
        )
        send_message(chat_id, done_msg, main_kb)
        return "ok", 200

    if user.get("step") == "waiting_ff_uid":
        if not text.isdigit():
            msg = (
                "❌ ID Free Fire должен состоять только из цифр. Введите заново:"
                if is_ru
                else "❌ ID-и Free Fire бояд фақат рақам бошад. Дубора нависед:"
            )
            send_message(chat_id, msg, back_kb)
            return "ok", 200

        ff_uid = text
        user["pending_ff_uid"] = ff_uid
        user["step"] = "confirm_ff_uid"
        save_state(state)

        info = fetch_ff_player_info(ff_uid)
        confirm_kb = build_confirm_uid_keyboard(lang)

        if info.get("ok"):
            nick = info.get("nickname") or "—"
            lvl = info.get("level")
            reg = info.get("region") or PLAYER_INFO_DEFAULT_REGION
            cur_likes = info.get("likes")
            guild = info.get("guild")

            if is_ru:
                lvl_line = f"🏅 Уровень: <b>{lvl}</b>\n" if lvl is not None else ""
                likes_line = f"❤️ Текущие лайки: <b>{cur_likes}</b>\n" if cur_likes is not None else ""
                guild_line = f"🛡 Клан/Гильдия: <b>{guild}</b>\n" if guild else ""
                check_msg = (
                    f"🔍 <b>Проверка аккаунта Free Fire</b>\n\n"
                    f"🆔 UID: <code>{ff_uid}</code>\n"
                    f"👤 Ник: <b>{nick}</b>\n"
                    f"{lvl_line}"
                    f"🌍 Регион: <b>{reg}</b>\n"
                    f"{likes_line}"
                    f"{guild_line}\n"
                    f"❓ <b>Это ваш аккаунт?</b>"
                )
            else:
                lvl_line = f"🏅 Уровень: <b>{lvl}</b>\n" if lvl is not None else ""
                likes_line = f"❤️ Лайкҳои ҳозира: <b>{cur_likes}</b>\n" if cur_likes is not None else ""
                guild_line = f"🛡 Клан/Гильдия: <b>{guild}</b>\n" if guild else ""
                check_msg = (
                    f"🔍 <b>Санҷиши акаунти Free Fire</b>\n\n"
                    f"🆔 UID: <code>{ff_uid}</code>\n"
                    f"👤 Ном: <b>{nick}</b>\n"
                    f"{lvl_line}"
                    f"🌍 Регион: <b>{reg}</b>\n"
                    f"{likes_line}"
                    f"{guild_line}\n"
                    f"❓ <b>Оё ин акаунт аз шумо аст?</b>"
                )
        else:
            if is_ru:
                check_msg = (
                    f"🔍 <b>Проверка ID Free Fire</b>\n\n"
                    f"🆔 UID: <code>{ff_uid}</code>\n"
                    f"⚠️ Не удалось загрузить данные профиля сейчас (проверьте цифры ID).\n\n"
                    f"❓ <b>Это точно ваш ID?</b>"
                )
            else:
                check_msg = (
                    f"🔍 <b>Санҷиши ID-и Free Fire</b>\n\n"
                    f"🆔 UID: <code>{ff_uid}</code>\n"
                    f"⚠️ Ҳоло маълумоти профил бор нашуд (рақамҳои ID-ро бодиққат санҷед).\n\n"
                    f"❓ <b>Оё ин ID аниқ аз шумо аст?</b>"
                )

        send_message(chat_id, check_msg, confirm_kb)
        return "ok", 200

    if user.get("step") == "confirm_ff_uid":
        msg = (
            "👇 Пожалуйста, нажмите кнопку <b>«✅ ДА»</b> или <b>«❌ НЕТ»</b> выше:"
            if is_ru
            else "👇 Лутфан дар боло тугмаи <b>«✅ БАЛЕ»</b> ё <b>«❌ НЕ»</b>-ро пахш кунед:"
        )
        send_message(chat_id, msg, build_confirm_uid_keyboard(lang))
        return "ok", 200

    return "ok", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
