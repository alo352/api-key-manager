import json
import math
import os
import requests
import datetime
import time
from urllib.parse import quote
from flask import Flask, jsonify, request

app = Flask(__name__)
application = app

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}" if BOT_TOKEN else ""
BOT_BRAND = os.environ.get("BOT_BRAND", "FF LIKES SHOP").strip()
BOT_USERNAME = os.environ.get("BOT_USERNAME", "").strip().lstrip("@")

LIKE_SERVER_URL = os.environ.get("LIKE_SERVER_URL", "").strip()
LIKE_API_KEY = os.environ.get("LIKE_API_KEY", "").strip()
MASTER_API_URL = os.environ.get("MASTER_API_URL", LIKE_SERVER_URL).strip()
MASTER_API_KEY = os.environ.get("MASTER_API_KEY", LIKE_API_KEY).strip()

LIMIT_PER_SOMONI = float(os.environ.get("LIMIT_PER_SOMONI", "1.0"))
REFERRAL_BONUS_SOMONI = float(os.environ.get("REFERRAL_BONUS_SOMONI", "0.50"))
REFERRAL_TOPUP_PERCENT = float(os.environ.get("REFERRAL_TOPUP_PERCENT", "0.10"))

PRICE_PER_200_LIKES = float(os.environ.get("PRICE_PER_200_LIKES", "2.00"))
PRICE_PER_100_LIKES = PRICE_PER_200_LIKES / 2.0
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

ADMIN_ID = os.environ.get("ADMIN_ID", "").strip()
ADMIN_CHAT_URL = os.environ.get("ADMIN_CHAT_URL", "https://t.me/parnetka").strip()
MIN_TOPUP_AMOUNT = float(os.environ.get("MIN_TOPUP_AMOUNT", "10"))
PAYMENT_BANK = os.environ.get("PAYMENT_BANK", "ÐÑÑÐ°Ð½Ð±Ðµ Ð¡Ð¸ÑÐ¸").strip()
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
            {"text": "ð¹ð¯ Ð¢Ð¾Ò·Ð¸ÐºÓ£", "callback_data": "set_lang_tg"},
            {"text": "ð·ðº Ð ÑÑÑÐºÐ¸Ð¹", "callback_data": "set_lang_ru"},
        ]
    ]
}

LANGUAGE_SELECT_TEXT = (
    "ð <b>ÐÐ°Ð±Ð¾Ð½ÑÐ¾ Ð¸Ð½ÑÐ¸ÑÐ¾Ð± ÐºÑÐ½ÐµÐ´ / ÐÑÐ±ÐµÑÐ¸ÑÐµ ÑÐ·ÑÐº:</b>\n\n"
    "ð¹ð¯ ÐÐ°ÑÐ¾Ð¸ Ð¸Ð´Ð¾Ð¼Ð° Ð±Ð¾ Ð·Ð°Ð±Ð¾Ð½Ð¸ ÑÐ¾Ò·Ð¸ÐºÓ£ ÑÑÐ³Ð¼Ð°Ð¸ <b>Ð¢Ð¾Ò·Ð¸ÐºÓ£</b>-ÑÐ¾ Ð¿Ð°ÑÑ ÐºÑÐ½ÐµÐ´.\n"
    "ð·ðº ÐÐ»Ñ Ð¿ÑÐ¾Ð´Ð¾Ð»Ð¶ÐµÐ½Ð¸Ñ Ð½Ð° ÑÑÑÑÐºÐ¾Ð¼ ÑÐ·ÑÐºÐµ Ð½Ð°Ð¶Ð¼Ð¸ÑÐµ ÐºÐ½Ð¾Ð¿ÐºÑ <b>Ð ÑÑÑÐºÐ¸Ð¹</b>."
)


def norm_lang(lang: str | None) -> str:
    return "ru" if str(lang or "").strip().lower() == "ru" else "tg"


def calc_package_price(likes: int) -> float:
    base_price = (int(likes) / 200.0) * PRICE_PER_200_LIKES
    if int(likes) >= HIGH_DISCOUNT_MIN_LIKES and HIGH_DISCOUNT_PERCENT > 0:
        return round(base_price * (1.0 - HIGH_DISCOUNT_PERCENT), 2)
    if int(likes) >= DISCOUNT_MIN_LIKES and DISCOUNT_PERCENT > 0:
        return round(base_price * (1.0 - DISCOUNT_PERCENT), 2)
    return round(base_price, 2)


def calc_package_reqs(likes: int) -> int:
    return max(1, int(math.ceil(int(likes) / 100.0)))


def calc_limit_from_amount(amount: float) -> int:
    return max(0, int(math.floor(amount * LIMIT_PER_SOMONI)))


def is_autolike_package(likes: int) -> bool:
    return int(likes) >= 400


def calc_autolike_days(likes: int) -> int:
    return max(1, int(math.ceil(int(likes) / 200.0)))


def get_rules_text(lang: str = "tg") -> str:
    custom = os.environ.get("RULES_TEXT", "").strip()
    if custom:
        return custom
    if norm_lang(lang) == "ru":
        return (
            f"ð <b>ÐÑÐ°Ð²Ð¸Ð»Ð° Ð¸ ÑÑÐ»Ð¾Ð²Ð¸Ñ Ð¸ÑÐ¿Ð¾Ð»ÑÐ·Ð¾Ð²Ð°Ð½Ð¸Ñ {BOT_BRAND}:</b>\n\n"
            "1. <b>ÐÐ¸Ð¼Ð¸Ñ 24 ÑÐ°ÑÐ°:</b> ÐÐ° Ð¾Ð´Ð¸Ð½ ID Free Fire Ð»Ð°Ð¹ÐºÐ¸ Ð¾ÑÐ¿ÑÐ°Ð²Ð»ÑÑÑÑÑ ÑÐ¾Ð»ÑÐºÐ¾ <b>1 ÑÐ°Ð· Ð² 24 ÑÐ°ÑÐ°</b>.\n"
            "2. <b>ÐÑÐ¾Ð²ÐµÑÐºÐ° ID:</b> ÐÐ²Ð¾Ð´Ð¸ÑÐµ ID Free Fire Ð²Ð½Ð¸Ð¼Ð°ÑÐµÐ»ÑÐ½Ð¾; Ð¾ÑÐ²ÐµÑÑÑÐ²ÐµÐ½Ð½Ð¾ÑÑÑ Ð·Ð° Ð¾ÑÐ¸Ð±ÐºÑ Ð½ÐµÑÑÑ Ð¿Ð¾Ð»ÑÐ·Ð¾Ð²Ð°ÑÐµÐ»Ñ.\n"
            "3. <b>ÐÐ°ÐºÐµÑÑ Ð¸ Ð»Ð¸Ð¼Ð¸Ñ:</b> ÐÐ¾ÑÑÑÐ¿Ð½Ñ Ð¿Ð°ÐºÐµÑÑ Ð¾Ñ <b>200 Ð»Ð°Ð¹ÐºÐ¾Ð² (2.00 Ñ.)</b> Ð´Ð¾ <b>40000 Ð»Ð°Ð¹ÐºÐ¾Ð² (260.00 Ñ. ÑÐ¾ ÑÐºÐ¸Ð´ÐºÐ¾Ð¹ 35% Ð¾Ñ 20000 Ð»Ð°Ð¹ÐºÐ¾Ð²; Ð¾Ñ 800 Ð»Ð°Ð¹ÐºÐ¾Ð² â ÑÐºÐ¸Ð´ÐºÐ° 13%)</b>.\n"
            "4. <b>ÐÐ¾Ð¿Ð¾Ð»Ð½ÐµÐ½Ð¸Ðµ Ð±Ð°Ð»Ð°Ð½ÑÐ° Ð¸ Ð»Ð¸Ð¼Ð¸ÑÐ°:</b> ÐÑÐ¸ Ð¿Ð¾Ð¿Ð¾Ð»Ð½ÐµÐ½Ð¸Ð¸ Ð±Ð°Ð»Ð°Ð½ÑÐ° Ð°Ð²ÑÐ¾Ð¼Ð°ÑÐ¸ÑÐµÑÐºÐ¸ Ð´Ð¾Ð±Ð°Ð²Ð»ÑÐµÑÑÑ ÑÐ¾Ð¾ÑÐ²ÐµÑÑÑÐ²ÑÑÑÐ¸Ð¹ Ð»Ð¸Ð¼Ð¸Ñ.\n"
            "5. <b>ÐÐ¾Ð·Ð²ÑÐ°Ñ ÑÑÐµÐ´ÑÑÐ²:</b> Ð¡ÑÐµÐ´ÑÑÐ²Ð° Ð·Ð° ÑÑÐ¿ÐµÑÐ½Ð¾ Ð²ÑÐ¿Ð¾Ð»Ð½ÐµÐ½Ð½ÑÐµ Ð·Ð°ÐºÐ°Ð·Ñ Ð²Ð¾Ð·Ð²ÑÐ°ÑÑ Ð½Ðµ Ð¿Ð¾Ð´Ð»ÐµÐ¶Ð°Ñ.\n"
            "6. <b>ÐÐµÐ·Ð¾Ð¿Ð°ÑÐ½Ð¾ÑÑÑ Ð¸ Ð¿ÑÐ°Ð²Ð¸Ð»Ð°:</b> Ð¡Ð¿Ð°Ð¼, ÑÐ°ÑÑÑÐµ Ð·Ð°Ð¿ÑÐ¾ÑÑ Ð¸Ð»Ð¸ Ð¿Ð¾Ð¿ÑÑÐºÐ¸ Ð·Ð»Ð¾ÑÐ¿Ð¾ÑÑÐµÐ±Ð»ÐµÐ½Ð¸Ñ Ð¿ÑÐ¸Ð²Ð¾Ð´ÑÑ Ðº Ð±Ð»Ð¾ÐºÐ¸ÑÐ¾Ð²ÐºÐµ Ð´Ð¾ÑÑÑÐ¿Ð°."
        )
    return (
        f"ð <b>ÒÐ¾Ð¸Ð´Ð°Ò³Ð¾ Ð²Ð° ÑÐ°ÑÑÒ³Ð¾Ð¸ Ð¸ÑÑÐ¸ÑÐ¾Ð´Ð°Ð¸ {BOT_BRAND}:</b>\n\n"
        "1. <b>ÐÐ°Ò³Ð´ÑÐ´Ð¸ÑÑÐ¸ 24 ÑÐ¾Ð°Ñ:</b> ÐÐ°ÑÐ¾Ð¸ Ò³Ð°Ñ ÑÐº ID-Ð¸ Free Fire ÑÐ°Ð½Ò³Ð¾ Ð´Ð°Ñ <b>24 ÑÐ¾Ð°Ñ ÑÐº Ð±Ð¾Ñ</b> Ð»Ð°Ð¹Ðº Ð·Ð°Ð´Ð° Ð¼ÐµÑÐ°Ð²Ð°Ð´.\n"
        "2. <b>Ð¡Ð°Ð½Ò·Ð¸ÑÐ¸ ID:</b> ID-Ð¸ Free Fire-ÑÐ¾ Ð±Ð¾Ð´Ð¸ÒÒÐ°Ñ Ð²Ð¾ÑÐ¸Ð´ ÐºÑÐ½ÐµÐ´; Ð¼Ð°ÑÑÑÐ»Ð¸ÑÑÐ¸ ÑÐ°ÑÐ¾ Ð±Ð°Ñ Ð´Ó¯ÑÐ¸ ÐºÐ¾ÑÐ±Ð°Ñ Ð°ÑÑ.\n"
        "3. <b>ÐÐ°ÑÑÐ°Ò³Ð¾ Ð²Ð° Ð»Ð¸Ð¼Ð¸Ñ:</b> ÐÐ°ÑÑÐ°Ò³Ð¾ Ð°Ð· <b>200 Ð»Ð°Ð¹Ðº (2.00 Ñ.)</b> ÑÐ¾ <b>40000 Ð»Ð°Ð¹Ðº (260.00 Ñ. Ð±Ð¾ 35% ÑÐ°ÑÑÐ¸Ñ Ð°Ð· 20000 Ð»Ð°Ð¹Ðº; Ð°Ð· 800 Ð»Ð°Ð¹Ðº 13% ÑÐ°ÑÑÐ¸Ñ)</b> Ð¿ÐµÑÐ½Ð¸Ò³Ð¾Ð´ Ð¼ÐµÑÐ°Ð²Ð°Ð½Ð´.\n"
        "4. <b>ÐÑÑÐºÑÐ½Ð¸Ð¸ Ð±Ð°Ð»Ð°Ð½Ñ Ð²Ð° Ð»Ð¸Ð¼Ð¸Ñ:</b> Ò²Ð°Ð½Ð³Ð¾Ð¼Ð¸ Ð¿ÑÑÐºÑÐ½Ð¸Ð¸ Ð±Ð°Ð»Ð°Ð½Ñ Ð±Ð° ÑÐ°Ð²ÑÐ¸ ÑÑÐ´ÐºÐ¾Ñ Ð¼ÑÐ²Ð¾ÑÐ¸ÒÐ¸ Ð¼Ð°Ð±Ð»Ð°Ò Ð»Ð¸Ð¼Ð¸Ñ Ð½Ð¸Ð· Ð¸Ð»Ð¾Ð²Ð° Ð¼ÐµÑÐ°Ð²Ð°Ð´.\n"
        "5. <b>ÐÐ°ÑÐ³Ð°ÑÑÐ¸ Ð¼Ð°Ð±Ð»Ð°Ò:</b> ÐÐ°Ð±Ð»Ð°Ò Ð±Ð°ÑÐ¾Ð¸ ÑÐ°ÑÐ¼Ð¾Ð¸ÑÒ³Ð¾Ð¸ Ð±Ð¾Ð¼ÑÐ²Ð°ÑÑÐ°ÒÐ¸ÑÑ Ð¸Ò·ÑÐ¾ÑÑÐ´Ð° Ð±Ð°ÑÐ³Ð°ÑÐ´Ð¾Ð½Ð¸Ð´Ð° Ð½Ð°Ð¼ÐµÑÐ°Ð²Ð°Ð´.\n"
        "6. <b>ÐÐ¼Ð½Ð¸ÑÑ Ð²Ð° Ð¾Ð´Ð¾Ð±:</b> Ð¡Ð¿Ð°Ð¼, Ð´Ð°ÑÑÐ¾ÑÑÒ³Ð¾Ð¸ Ð¿Ð°Ð¹Ð´Ð°ÑÐ¿Ð°Ð¹ Ñ ÐºÓ¯ÑÐ¸ÑÐ¸ ÑÓ¯Ð¸Ð¸ÑÑÐ¸ÑÐ¾Ð´Ð° Ð±Ð¾Ð¸ÑÐ¸ Ð±Ð°ÑÑÐ° ÑÑÐ´Ð°Ð½Ð¸ Ð´Ð°ÑÑÑÐ°ÑÓ£ Ð¼ÐµÐ³Ð°ÑÐ´Ð°Ð´."
    )


def build_like_menu_keyboard(lang: str = "tg") -> dict:
    is_ru = norm_lang(lang) == "ru"
    rows = []
    for likes in LIKE_PACKAGES:
        price = calc_package_price(likes)
        if is_autolike_package(likes):
            days = calc_autolike_days(likes)
            label = (
                f"ð {likes} Ð»Ð°Ð¹ÐºÐ¾Ð² â¢ {days}Ð´. â {price:.2f} Ñ."
                if is_ru
                else f"ð {likes} Ð»Ð°Ð¹Ðº â¢ {days}Ñ. â {price:.2f} Ñ."
            )
        else:
            label = (
                f"â¡ {likes} Ð»Ð°Ð¹ÐºÐ¾Ð² â¢ 1Ð´. â {price:.2f} Ñ."
                if is_ru
                else f"â¡ {likes} Ð»Ð°Ð¹Ðº â¢ 1Ñ. â {price:.2f} Ñ."
            )
        rows.append([{"text": label, "callback_data": f"pack_{likes}"}])
    rows.append([{"text": "â¬ï¸ ÐÐ°Ð·Ð°Ð´" if is_ru else "â¬ï¸ ÐÐ¾Ð·Ð³Ð°ÑÑ", "callback_data": "back_main"}])
    return {"inline_keyboard": rows}


def build_main_keyboard(lang: str = "tg") -> dict:
    is_ru = norm_lang(lang) == "ru"
    clean_url = ADMIN_CHAT_URL.lstrip("@")
    if clean_url and not clean_url.startswith(("http://", "https://")):
        clean_url = f"https://t.me/{clean_url}"
    support_btn = (
        {"text": "ð§ Support", "url": clean_url}
        if clean_url
        else {"text": "ð§ Support", "callback_data": "menu_admin"}
    )
    if is_ru:
        return {
            "inline_keyboard": [
                [
                    {"text": "ð¥ ÐÐ°ÐºÐ°Ð·Ð°ÑÑ Ð»Ð°Ð¹ÐºÐ¸", "callback_data": "menu_ff_likes"},
                    {"text": "ð° ÐÐ¾Ð¿Ð¾Ð»Ð½Ð¸ÑÑ", "callback_data": "menu_topup"},
                ],
                [
                    {"text": "ð³ ÐÐ¾Ð¹ Ð±Ð°Ð»Ð°Ð½Ñ", "callback_data": "menu_balance"},
                    {"text": "ð¤ ÐÐ¾Ð¹ Ð¿ÑÐ¾ÑÐ¸Ð»Ñ", "callback_data": "menu_profile"},
                ],
                [
                    {"text": "ð¥ Ð ÐµÑÐµÑÐ°Ð»", "callback_data": "menu_referral"},
                    {"text": "ð ÐÑÐ°Ð²Ð¸Ð»Ð°", "callback_data": "menu_rules"},
                ],
                [
                    support_btn,
                ],
            ]
        }
    return {
        "inline_keyboard": [
            [
                {"text": "ð¥ ÐÐ°Ð´Ð°Ð½Ð¸ Ð»Ð°Ð¹Ðº", "callback_data": "menu_ff_likes"},
                {"text": "ð° ÐÑÑ ÐºÐ°ÑÐ´Ð°Ð½", "callback_data": "menu_topup"},
            ],
            [
                {"text": "ð³ ÐÐ°Ð»Ð°Ð½ÑÐ¸ Ð¼Ð°Ð½", "callback_data": "menu_balance"},
                {"text": "ð¤ ÐÑÐ¾ÑÐ¸Ð»Ð¸ Ð¼Ð°Ð½", "callback_data": "menu_profile"},
            ],
            [
                {"text": "ð¥ Ð ÐµÑÐµÑÐ°Ð»", "callback_data": "menu_referral"},
                {"text": "ð ÒÐ¾Ð½ÑÐ½Ò³Ð¾", "callback_data": "menu_rules"},
            ],
            [
                support_btn,
            ],
        ]
    }


def build_back_keyboard(lang: str = "tg") -> dict:
    is_ru = norm_lang(lang) == "ru"
    return {
        "inline_keyboard": [
            [{"text": "â¬ï¸ ÐÐ°Ð·Ð°Ð´" if is_ru else "â¬ï¸ ÐÐ¾Ð·Ð³Ð°ÑÑ", "callback_data": "back_main"}],
        ]
    }


def build_topup_keyboard(lang: str = "tg") -> dict:
    is_ru = norm_lang(lang) == "ru"
    return {
        "inline_keyboard": [
            [{"text": "â Ð¯ Ð¾Ð¿Ð»Ð°ÑÐ¸Ð»" if is_ru else "â ÐÐ°ÑÐ´Ð¾ÑÑ ÐºÐ°ÑÐ´Ð°Ð¼", "callback_data": "topup_paid"}],
            [{"text": "â¬ï¸ ÐÐ°Ð·Ð°Ð´" if is_ru else "â¬ï¸ ÐÐ¾Ð·Ð³Ð°ÑÑ", "callback_data": "back_main"}],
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
        "lang": norm_lang(rec.get("lang", "tg")),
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
            "lang": "tg",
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


def clear_bottom_keyboard(chat_id: int) -> None:
    res = send_message(chat_id, "â¨ï¸", REMOVE_KEYBOARD)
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
        return {"error": "LIKE_SERVER_URL Ñ LIKE_API_KEY Ð´Ð°Ñ Environment Variables Ð³ÑÐ·Ð¾ÑÑÐ° Ð½Ð°ÑÑÐ´Ð°Ð°ÑÑ"}
    try:
        resp = requests.get(
            srv,
            params={"key": key, "uid": ff_uid},
            timeout=25,
        )
        try:
            payload = resp.json()
        except Exception:
            return {"error": f"Ò¶Ð°Ð²Ð¾Ð±Ð¸ Ð½Ð¾Ð´ÑÑÑÑÑÐ¸ ÑÐµÑÐ²ÐµÑ (HTTP {resp.status_code})"}

        if not isinstance(payload, dict):
            return {"error": "Ò¶Ð°Ð²Ð¾Ð±Ð¸ Ð½Ð¾Ð´ÑÑÑÑÑÐ¸ ÑÐµÑÐ²ÐµÑ"}

        status_str = str(payload.get("status", "")).strip().lower()
        if status_str in ("error", "fail", "failed"):
            return {"error": str(payload.get("error") or payload.get("message") or "Ð¥Ð°ÑÐ¾Ð³Ó£ Ð°Ð· ÑÐµÑÐ²ÐµÑÐ¸ Ð»Ð°Ð¹Ðº")}

        if resp.status_code >= 400 and "LikesGivenByAPI" not in payload and "likes_sent" not in payload:
            return {"error": str(payload.get("error") or payload.get("message") or f"HTTP {resp.status_code}")}

        return payload
    except Exception as e:
        return {"error": str(e)}


def main_menu_text(first_name: str, tg_user_id: int, lang: str = "tg") -> str:
    is_ru = norm_lang(lang) == "ru"
    clean_name = (first_name or ("Ð¿Ð¾Ð»ÑÐ·Ð¾Ð²Ð°ÑÐµÐ»Ñ" if is_ru else "ÐºÐ¾ÑÐ±Ð°Ñ")).strip()
    pct = int(round(REFERRAL_TOPUP_PERCENT * 100))
    if is_ru:
        return (
            f"ð¥ <b>{BOT_BRAND}</b> â 100% Ð¾ÑÐ¸ÑÐ¸Ð°Ð»ÑÐ½ÑÐµ Ð¸ Ð±ÑÑÑÑÑÐµ Ð»Ð°Ð¹ÐºÐ¸ Free Fire!\n"
            f"ÐÑÐ¸Ð²ÐµÑ, <b>{clean_name}</b>! ð <code>{tg_user_id}</code>\n\n"
            f"â¡ <b>200 Ð»Ð°Ð¹ÐºÐ¾Ð² Ð·Ð° 10 ÑÐµÐºÑÐ½Ð´</b> (Ð²ÑÐµÐ³Ð¾ {PRICE_PER_200_LIKES:.2f} Ñ.)\n"
            f"ð <b>ÐÐ²ÑÐ¾-Ð»Ð°Ð¹ÐºÐ¸ (400â40 000):</b> ÐºÐ°Ð¶Ð´ÑÐ¹ Ð´ÐµÐ½Ñ Ð»Ð°Ð¹ÐºÐ¸ Ð½Ð°ÑÐ¸ÑÐ»ÑÑÑÑÑ Ð°Ð²ÑÐ¾Ð¼Ð°ÑÐ¸ÑÐµÑÐºÐ¸!\n"
            f"ð <b>ÐÐ¾Ð½ÑÑ:</b> ÐÑÐ¸Ð³Ð»Ð°ÑÐ°Ð¹ÑÐµ Ð´ÑÑÐ·ÐµÐ¹ â Ð¿Ð¾Ð»ÑÑÐ°Ð¹ÑÐµ <b>+{REFERRAL_BONUS_SOMONI:.2f} Ñ.</b> Ð¸ <b>{pct}%</b> Ð¾Ñ Ð¸Ñ Ð¿Ð¾Ð¿Ð¾Ð»Ð½ÐµÐ½Ð¸Ð¹!\n\n"
            f"ð ÐÑÐ±ÐµÑÐ¸ÑÐµ Ð½ÑÐ¶Ð½ÑÐ¹ ÑÐ°Ð·Ð´ÐµÐ»:"
        )
    return (
        f"ð¥ <b>{BOT_BRAND}</b> â ÐÐ°Ð¹ÐºÐ¸ 100% ÑÐ°ÑÐ¼Ó£ Ð²Ð° ÑÐ°Ð²ÑÐ¸Ð¸ Free Fire!\n"
        f"Ð¡Ð°Ð»Ð¾Ð¼, <b>{clean_name}</b>! ð <code>{tg_user_id}</code>\n\n"
        f"â¡ <b>200 Ð»Ð°Ð¹Ðº Ð´Ð°Ñ 10 ÑÐ¾Ð½Ð¸Ñ</b> (Ò³Ð°Ð¼Ð°Ð³Ó£ {PRICE_PER_200_LIKES:.2f} Ñ.)\n"
        f"ð <b>ÐÐ²ÑÐ¾-Ð»Ð°Ð¹Ðº (400â40 000):</b> Ò³Ð°Ñ ÑÓ¯Ð· ÑÑÐ´ÐºÐ¾Ñ Ð»Ð°Ð¹Ðº Ð¼ÐµÑÐ°Ð²Ð°Ð´!\n"
        f"ð <b>ÐÐ¾Ð½ÑÑ:</b> ÐÓ¯ÑÑÐ¾Ð½ÑÐ¾ Ð´Ð°ÑÐ²Ð°Ñ ÐºÑÐ½ÐµÐ´ â <b>+{REFERRAL_BONUS_SOMONI:.2f} Ñ.</b> Ð²Ð° <b>{pct}%</b> Ð°Ð· Ð¿ÑÑÐºÑÐ½Ð¸Ð¸ Ð¾Ð½Ò³Ð¾ Ð³Ð¸ÑÐµÐ´!\n\n"
        f"ð ÐÐ°ÑÑÐ¸ Ð´Ð¸Ð»ÑÐ¾Ò³ÑÐ¾ Ð¸Ð½ÑÐ¸ÑÐ¾Ð± ÐºÑÐ½ÐµÐ´:"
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
    lang = norm_lang(user.get("lang", "tg"))
    is_ru = lang == "ru"
    main_kb = build_main_keyboard(lang)

    user_remaining = get_user_remaining_limit(user)
    if user_remaining <= 0:
        user["step"] = None
        save_state(state)
        msg = (
            "â <b>ÐÐ°Ñ Ð»Ð¸ÑÐ½ÑÐ¹ Ð»Ð¸Ð¼Ð¸Ñ Ð¸ÑÑÐµÑÐ¿Ð°Ð½</b>\n"
            "Ð§ÑÐ¾Ð±Ñ ÑÐ²ÐµÐ»Ð¸ÑÐ¸ÑÑ Ð»Ð¸Ð¼Ð¸Ñ Ð¸ Ð±Ð°Ð»Ð°Ð½Ñ, Ð¸ÑÐ¿Ð¾Ð»ÑÐ·ÑÐ¹ÑÐµ ÑÐ°Ð·Ð´ÐµÐ» <b>ð° ÐÐ¾Ð¿Ð¾Ð»Ð½Ð¸ÑÑ</b>."
            if is_ru
            else "â <b>ÐÐ¸Ð¼Ð¸ÑÐ¸ ÑÐ°ÑÑÐ¸Ð¸ ÑÑÐ¼Ð¾ ÑÐ°Ð¼Ð¾Ð¼ ÑÑÐ´</b>\n"
            "ÐÐ°ÑÐ¾Ð¸ Ð·Ð¸ÑÐ´ ÐºÐ°ÑÐ´Ð°Ð½Ð¸ Ð»Ð¸Ð¼Ð¸Ñ Ð²Ð° Ð±Ð°Ð»Ð°Ð½Ñ Ð±Ð°ÑÑÐ¸ <b>ð° ÐÑÑ ÐºÐ°ÑÐ´Ð°Ð½</b>-ÑÐ¾ Ð¸ÑÑÐ¸ÑÐ¾Ð´Ð° Ð±Ð°ÑÐµÐ´."
        )
        send_message(chat_id, msg, main_kb)
        return

    if user_remaining < needed_reqs:
        user["step"] = None
        save_state(state)
        msg = (
            f"â ï¸ <b>ÐÐµÐ´Ð¾ÑÑÐ°ÑÐ¾ÑÐ½Ð¾ Ð»Ð¸Ð¼Ð¸ÑÐ°</b>\n"
            f"ÐÐ»Ñ ÑÑÐ¾Ð³Ð¾ Ð·Ð°ÐºÐ°Ð·Ð° ÑÑÐµÐ±ÑÐµÑÑÑ <b>{needed_reqs}</b> Ð»Ð¸Ð¼Ð¸ÑÐ°, Ð½Ð¾ Ð½Ð° Ð²Ð°ÑÐµÐ¼ ÑÑÑÑÐµ Ð¾ÑÑÐ°Ð»Ð¾ÑÑ <b>{user_remaining}</b>."
            if is_ru
            else f"â ï¸ <b>ÐÐ¸Ð¼Ð¸ÑÐ¸ ÑÑÐ¼Ð¾ Ð½Ð¾ÐºÐ¸ÑÐ¾Ñ Ð°ÑÑ</b>\n"
            f"ÐÐ°ÑÐ¾Ð¸ Ð¸Ð½ ÑÐ°ÑÐ¼Ð¾Ð¸Ñ <b>{needed_reqs}</b> Ð»Ð¸Ð¼Ð¸Ñ Ð»Ð¾Ð·Ð¸Ð¼ Ð°ÑÑ, Ð°Ð¼Ð¼Ð¾ Ð´Ð°Ñ Ò³Ð¸ÑÐ¾Ð±Ð¸ ÑÑÐ¼Ð¾ <b>{user_remaining}</b> Ð»Ð¸Ð¼Ð¸Ñ Ð±Ð¾ÒÓ£ Ð¼Ð¾Ð½Ð´Ð°Ð°ÑÑ."
        )
        send_message(chat_id, msg, main_kb)
        return

    balance = float(user.get("balance", 0.0))
    if balance < price:
        user["step"] = None
        save_state(state)
        msg = (
            f"â <b>ÐÐµÐ´Ð¾ÑÑÐ°ÑÐ¾ÑÐ½Ð¾ ÑÑÐµÐ´ÑÑÐ²</b>\n"
            f"â¢ Ð¢ÑÐµÐ±ÑÐµÑÑÑ: <b>{price:.2f} Ñ.</b>\n"
            f"â¢ ÐÐ°Ñ Ð±Ð°Ð»Ð°Ð½Ñ: <b>{balance:.2f} Ñ.</b>"
            if is_ru
            else f"â <b>ÐÐ°Ð±Ð»Ð°Ò ÐºÐ¾ÑÓ£ Ð½ÐµÑÑ</b>\n"
            f"â¢ ÐÐ¾Ð·Ð¸Ð¼: <b>{price:.2f} Ñ.</b>\n"
            f"â¢ ÐÐ°Ð»Ð°Ð½ÑÐ¸ ÑÑÐ¼Ð¾: <b>{balance:.2f} Ñ.</b>"
        )
        send_message(chat_id, msg, main_kb)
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
        msg = (
            f"â³ <b>ÐÐ° ÑÑÐ¾Ñ ID ÑÐ¶Ðµ Ð±ÑÐ»Ð¸ Ð¾ÑÐ¿ÑÐ°Ð²Ð»ÐµÐ½Ñ Ð»Ð°Ð¹ÐºÐ¸ Ð·Ð° Ð¿Ð¾ÑÐ»ÐµÐ´Ð½Ð¸Ðµ 24 ÑÐ°ÑÐ°!</b>\n"
            f"ð UID: <code>{ff_uid}</code>\n"
            f"ð ÐÐ¾ ÑÐ»ÐµÐ´ÑÑÑÐµÐ¹ Ð¾ÑÐ¿ÑÐ°Ð²ÐºÐ¸ Ð¾ÑÑÐ°Ð»Ð¾ÑÑ: <b>{rem_h} Ñ. {rem_m} Ð¼Ð¸Ð½.</b>\n"
            f"ð³ ÐÐ°Ñ Ð±Ð°Ð»Ð°Ð½Ñ Ð¸ Ð»Ð¸Ð¼Ð¸Ñ Ð½Ðµ ÑÐ¿Ð¸ÑÐ°Ð½Ñ."
            if is_ru
            else f"â³ <b>ÐÐ° Ð¸Ð½ ID Ð°Ð»Ð»Ð°ÐºÐ°Ð¹ Ð´Ð°Ñ 24 ÑÐ¾Ð°ÑÐ¸ Ð¾ÑÐ¸Ñ Ð»Ð°Ð¹Ðº Ð·Ð°Ð´Ð° ÑÑÐ´Ð°Ð°ÑÑ!</b>\n"
            f"ð UID: <code>{ff_uid}</code>\n"
            f"ð Ð¢Ð¾ Ð¸Ð¼ÐºÐ¾Ð½Ð¸ Ð»Ð°Ð¹ÐºÐ¸ Ð½Ð°Ð²Ð±Ð°ÑÓ£: <b>{rem_h} ÑÐ¾Ð°Ñ {rem_m} Ð´Ð°ÒÐ¸ÒÐ°</b> Ð¼Ð¾Ð½Ð´.\n"
            f"ð³ ÐÐ°Ð»Ð°Ð½Ñ Ð²Ð° Ð»Ð¸Ð¼Ð¸ÑÐ¸ ÑÑÐ¼Ð¾ Ð±ÐµÑÐ°ÒÐ¹Ð¸Ñ Ð¼Ð¾Ð½Ð´ (Ð±ÐµÒ³ÑÐ´Ð° ÑÐ°ÑÑ Ð½Ð°ÑÑÐ´)."
        )
        send_message(chat_id, msg, main_kb)
        return

    def _render_progress_bar(pct: int) -> str:
        clamped = max(1, min(100, int(pct)))
        filled = max(1, min(10, round(clamped / 10)))
        return "â" * filled + "â" * (10 - filled)

    def _update_progress(msg_id: int | None, pct: int, stage_text: str) -> int | None:
        bar = _render_progress_bar(pct)
        title = "â³ <b>ÐÑÐ¿ÑÐ°Ð²ÐºÐ° Ð»Ð°Ð¹ÐºÐ¾Ð² Ð² Free Fire...</b>" if is_ru else "â³ <b>ÐÑÑÐ¾Ð»Ð¸ Ð»Ð°Ð¹Ðº Ð±Ð° Free Fire...</b>"
        prog_lbl = "ð ÐÑÐ¾Ð³ÑÐµÑÑ:" if is_ru else "ð ÐÐµÑÑÐ°Ð²Ó£:"
        body = (
            f"{title}\n"
            f"ð UID: <code>{ff_uid}</code>\n"
            f"{prog_lbl} <b>{pct}%</b>\n"
            f"<code>[{bar}]</code>\n"
            f"ð {stage_text}"
        )
        if msg_id:
            edit_message(chat_id, msg_id, body, {"inline_keyboard": []})
            return msg_id
        sent_res = send_message(chat_id, body, {"inline_keyboard": []})
        if isinstance(sent_res, dict) and sent_res.get("ok"):
            return sent_res.get("result", {}).get("message_id")
        return None

    progress_msg_id = _update_progress(
        None,
        1,
        "ÐÐ¾Ð´Ð³Ð¾ÑÐ¾Ð²ÐºÐ° Ð·Ð°Ð¿ÑÐ¾ÑÐ° Ð½Ð° Ð»Ð°Ð¹ÐºÐ¸..." if is_ru else "ÐÐ¼Ð¾Ð´Ð°ÑÐ¾Ð·Ð¸Ð¸ Ð´Ð°ÑÑÐ¾ÑÑÐ¸ Ð»Ð°Ð¹Ðº...",
    )
    time.sleep(1.5)
    progress_msg_id = _update_progress(
        progress_msg_id,
        35,
        "ÐÐ¾Ð´ÐºÐ»ÑÑÐµÐ½Ð¸Ðµ Ðº ÑÐµÑÐ²ÐµÑÑ Ð¸ Ð¾ÑÐ¿ÑÐ°Ð²ÐºÐ° Ð»Ð°Ð¹ÐºÐ¾Ð²..." if is_ru else "ÐÐ°Ð¹Ð²Ð°ÑÑÑÐ°Ð²Ó£ Ð±Ð° ÑÐµÑÐ²ÐµÑ Ð²Ð° Ð¸ÑÑÐ¾Ð»Ð¸ Ð»Ð°Ð¹Ðº...",
    )

    success_reqs = 0
    total_likes_given = 0
    first_before: int | None = None
    last_after: int | None = None
    player_nickname = ""
    player_region = "RU"
    last_error = ""

    reqs_to_send_now = 2 if is_autolike_package(likes) else max(1, needed_reqs)

    for req_idx in range(reqs_to_send_now):
        if req_idx > 0:
            progress_msg_id = _update_progress(
                progress_msg_id,
                70,
                "ÐÐ¶Ð¸Ð´Ð°Ð½Ð¸Ðµ Ð¿ÐµÑÐµÐ´ ÑÐ»ÐµÐ´ÑÑÑÐ¸Ð¼ Ð·Ð°Ð¿ÑÐ¾ÑÐ¾Ð¼ (2.0 Ñ.)..." if is_ru else "ÐÐ½ÑÐ¸Ð·Ð¾ÑÓ£ Ð¿ÐµÑ Ð°Ð· Ð´Ð°ÑÑÐ¾ÑÑÐ¸ Ð½Ð°Ð²Ð±Ð°ÑÓ£ (2.0 Ñ.)...",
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

            if s_val > 0 or b_val is not None or a_val is not None or str(api_res.get("status", "")).lower() in ("success", "ok"):
                success_reqs += 1
                total_likes_given += s_val
                if last_after is None and first_before is not None and total_likes_given > 0:
                    last_after = first_before + total_likes_given
            else:
                last_error = str(
                    api_res.get("message")
                    or (
                        "ÐÐ°Ð¹ÐºÐ¸ Ð½Ðµ Ð¾ÑÐ¿ÑÐ°Ð²Ð»ÐµÐ½Ñ (Ð²Ð¾Ð·Ð¼Ð¾Ð¶Ð½Ð¾, Ð»Ð¸Ð¼Ð¸Ñ ID Ð½Ð° 24 ÑÐ°ÑÐ° Ð¸ÑÑÐµÑÐ¿Ð°Ð½)"
                        if is_ru
                        else "ÐÐ°Ð¹Ðº Ð·Ð°Ð´Ð° Ð½Ð°ÑÑÐ´ (ÑÒ³ÑÐ¸Ð¼Ð¾Ð» Ð»Ð¸Ð¼Ð¸ÑÐ¸ 24 ÑÐ¾Ð°ÑÐ°Ð¸ ID Ð¿ÑÑ Ð°ÑÑ)"
                    )
                )
        else:
            last_error = str(
                api_res.get("error")
                if isinstance(api_res, dict)
                else ("Ð¡ÐµÑÐ²ÐµÑ Ð½Ðµ Ð¾ÑÐ²ÐµÑÐ¸Ð»" if is_ru else "Ð¡ÐµÑÐ²ÐµÑ Ò·Ð°Ð²Ð¾Ð± Ð½Ð°Ð´Ð¾Ð´")
            )

    progress_msg_id = _update_progress(
        progress_msg_id,
        100,
        "ÐÐ¾ÑÐ¾Ð²Ð¾! Ð ÐµÐ·ÑÐ»ÑÑÐ°Ñ ÑÑÐ¾ÑÐ¼Ð¸ÑÐ¾Ð²Ð°Ð½." if is_ru else "ÐÐ½Ò·Ð¾Ð¼ ÑÑÑ! ÐÐ°ÑÐ¸Ò·Ð° Ð¾Ð¼Ð¾Ð´Ð° ÑÑÐ´.",
    )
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

            if is_ru:
                name_line = f"ð¤ ÐÐ¸Ðº: <b>{player_nickname}</b>\n" if player_nickname else ""
                region_line = f"ð Ð ÐµÐ³Ð¸Ð¾Ð½: <b>{player_region}</b>\n"
                before_line = f"ð ÐÑÐ»Ð¾ Ð»Ð°Ð¹ÐºÐ¾Ð²: <b>{first_before}</b>\n" if first_before is not None else ""
                after_line = f"ð Ð¡ÑÐ°Ð»Ð¾ Ð»Ð°Ð¹ÐºÐ¾Ð²: <b>{last_after}</b>\n" if last_after is not None else ""
                send_message(
                    chat_id,
                    f"â <b>ÐÐ²ÑÐ¾-Ð»Ð°Ð¹ÐºÐ¸ Ð°ÐºÑÐ¸Ð²Ð¸ÑÐ¾Ð²Ð°Ð½Ñ!</b>\n"
                    f"ð UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"{region_line}"
                    f"{before_line}"
                    f"{after_line}"
                    f"â¤ï¸ ÐÑÐ¿ÑÐ°Ð²Ð»ÐµÐ½Ð¾ ÑÐµÐ³Ð¾Ð´Ð½Ñ: <b>+{total_likes_given}</b> Ð»Ð°Ð¹ÐºÐ¾Ð² (Ð²ÑÐµÐ³Ð¾ Ð¿Ð°ÐºÐµÑ: <b>{likes}</b> Ð»Ð°Ð¹ÐºÐ¾Ð²)\n"
                    f"ð Ð­ÑÐ¾Ñ ID Ð±ÑÐ´ÐµÑ ÐµÐ¶ÐµÐ´Ð½ÐµÐ²Ð½Ð¾ Ð² <b>{time_str}</b> Ð°Ð²ÑÐ¾Ð¼Ð°ÑÐ¸ÑÐµÑÐºÐ¸ Ð¿Ð¾Ð»ÑÑÐ°ÑÑ <b>200 Ð»Ð°Ð¹ÐºÐ¾Ð²</b> (Ð² ÑÐµÑÐµÐ½Ð¸Ðµ <b>{total_days}</b> Ð´Ð½. Ð´Ð¾ Ð·Ð°Ð²ÐµÑÑÐµÐ½Ð¸Ñ Ð¿Ð°ÐºÐµÑÐ° <b>{likes}</b> Ð»Ð°Ð¹ÐºÐ¾Ð²).\n"
                    f"â³ ÐÑÑÐ°Ð»Ð¾ÑÑ Ð´Ð½ÐµÐ¹ Ð°Ð²ÑÐ¾-Ð»Ð°Ð¹ÐºÐ¾Ð²: <b>{rem_days}</b> Ð´Ð½.\n"
                    f"ð¸ Ð¡Ð¿Ð¸ÑÐ°Ð½Ð¾: <b>{price:.2f} Ñ.</b> (ÑÐ¿Ð¸ÑÐ°Ð½Ð¾ Ð»Ð¸Ð¼Ð¸ÑÐ°: <b>{needed_reqs}</b>)\n"
                    f"ð³ ÐÑÑÐ°ÑÐ¾Ðº Ð±Ð°Ð»Ð°Ð½ÑÐ°: <b>{user['balance']:.2f} Ñ.</b>\n"
                    f"ð ÐÑÑÐ°ÑÐ¾Ðº Ð»Ð¸Ð¼Ð¸ÑÐ°: <b>{new_rem}</b> / {new_tot}\n\n"
                    f"ð <i>ÐÑÐ¸Ð³Ð»Ð°ÑÐ°Ð¹ÑÐµ Ð´ÑÑÐ·ÐµÐ¹ Ð¸ Ð¿Ð¾Ð»ÑÑÐ°Ð¹ÑÐµ Ð±ÐµÑÐ¿Ð»Ð°ÑÐ½ÑÐµ Ð»Ð°Ð¹ÐºÐ¸ -> ÑÐ°Ð·Ð´ÐµÐ» ð¥ Ð ÐµÑÐµÑÐ°Ð»!</i>",
                    main_kb,
                )
            else:
                name_line = f"ð¤ ÐÐ¾Ð¼: <b>{player_nickname}</b>\n" if player_nickname else ""
                region_line = f"ð Ð ÐµÐ³Ð¸Ð¾Ð½: <b>{player_region}</b>\n"
                before_line = f"ð ÐÐµÑ Ð°Ð· Ð»Ð°Ð¹Ðº Ð±ÑÐ´: <b>{first_before}</b>\n" if first_before is not None else ""
                after_line = f"ð ÐÐ°ÑÐ´ Ð°Ð· Ð»Ð°Ð¹Ðº ÑÑÐ´: <b>{last_after}</b>\n" if last_after is not None else ""
                send_message(
                    chat_id,
                    f"â <b>ÐÐ²ÑÐ¾-Ð»Ð°Ð¹Ðº ÑÐ°ÑÐ¾Ð» ÑÑÐ´!</b>\n"
                    f"ð UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"{region_line}"
                    f"{before_line}"
                    f"{after_line}"
                    f"â¤ï¸ ÐÐ¼ÑÓ¯Ð· ÑÐ°ÑÑ: <b>+{total_likes_given}</b> Ð»Ð°Ð¹Ðº (Ò³Ð°Ð¼Ð°Ð³Ó£ Ð±Ð°ÑÑÐ°: <b>{likes}</b> Ð»Ð°Ð¹Ðº)\n"
                    f"ð ÐÐ½ ID Ò³Ð°Ñ ÑÓ¯Ð· ÑÐ¾Ð°ÑÐ¸ <b>{time_str}</b> ÑÑÐ´ÐºÐ¾Ñ <b>200 Ð»Ð°Ð¹Ðº</b> Ð¼ÐµÐ³Ð¸ÑÐ°Ð´ (Ð´Ð°Ñ Ð´Ð°Ð²Ð¾Ð¼Ð¸ <b>{total_days}</b> ÑÓ¯Ð· ÑÐ¾ ÑÐ°Ð¼Ð¾Ð¼ ÑÑÐ´Ð°Ð½Ð¸ <b>{likes}</b> Ð»Ð°Ð¹Ðº).\n"
                    f"â³ Ð Ó¯Ð·Ò³Ð¾Ð¸ Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°Ð¸ Ð°Ð²ÑÐ¾-Ð»Ð°Ð¹Ðº: <b>{rem_days}</b> ÑÓ¯Ð·\n"
                    f"ð¸ Ð¡Ð°ÑÑ ÑÑÐ´: <b>{price:.2f} Ñ.</b> (Ð»Ð¸Ð¼Ð¸ÑÐ¸ Ð³Ð¸ÑÐ¸ÑÑÐ°ÑÑÐ´Ð°: <b>{needed_reqs}</b>)\n"
                    f"ð³ ÐÐ°Ð»Ð°Ð½ÑÐ¸ Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°: <b>{user['balance']:.2f} Ñ.</b>\n"
                    f"ð ÐÐ¸Ð¼Ð¸ÑÐ¸ Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°: <b>{new_rem}</b> / {new_tot}\n\n"
                    f"ð <i>ÐÓ¯ÑÑÐ¾Ð½ÑÐ¾ Ð´Ð°ÑÐ²Ð°Ñ ÐºÑÐ½ÐµÐ´ Ð²Ð° Ð»Ð°Ð¹ÐºÐ¸ ÑÐ¾Ð¹Ð³Ð¾Ð½ Ð³Ð¸ÑÐµÐ´ -> Ð±Ð°ÑÑÐ¸ ð¥ Ð ÐµÑÐµÑÐ°Ð»!</i>",
                    main_kb,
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

            if is_ru:
                name_line = f"ð¤ ÐÐ¸Ðº: <b>{player_nickname}</b>\n" if player_nickname else ""
                region_line = f"ð Ð ÐµÐ³Ð¸Ð¾Ð½: <b>{player_region}</b>\n"
                before_line = f"ð ÐÑÐ»Ð¾ Ð»Ð°Ð¹ÐºÐ¾Ð²: <b>{first_before}</b>\n" if first_before is not None else ""
                after_line = f"ð Ð¡ÑÐ°Ð»Ð¾ Ð»Ð°Ð¹ÐºÐ¾Ð²: <b>{last_after}</b>\n" if last_after is not None else ""
                send_message(
                    chat_id,
                    f"â <b>Ð ÐµÐ·ÑÐ»ÑÑÐ°Ñ Ð¾ÑÐ¿ÑÐ°Ð²ÐºÐ¸ Ð»Ð°Ð¹ÐºÐ¾Ð²!</b>\n"
                    f"ð UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"{region_line}"
                    f"{before_line}"
                    f"{after_line}"
                    f"â¤ï¸ ÐÑÐ¿ÑÐ°Ð²Ð»ÐµÐ½Ð¾ Ð±Ð¾ÑÐ¾Ð¼: <b>+{total_likes_given}</b> Ð»Ð°Ð¹ÐºÐ¾Ð²\n"
                    f"ð¸ Ð¡Ð¿Ð¸ÑÐ°Ð½Ð¾: <b>{actual_price:.2f} Ñ.</b>\n"
                    f"ð³ ÐÑÑÐ°ÑÐ¾Ðº Ð±Ð°Ð»Ð°Ð½ÑÐ°: <b>{user['balance']:.2f} Ñ.</b>\n"
                    f"ð ÐÑÑÐ°ÑÐ¾Ðº Ð»Ð¸Ð¼Ð¸ÑÐ°: <b>{new_rem}</b> / {new_tot}\n\n"
                    f"ð <i>ÐÑÐ¸Ð³Ð»Ð°ÑÐ°Ð¹ÑÐµ Ð´ÑÑÐ·ÐµÐ¹ Ð¸ Ð¿Ð¾Ð»ÑÑÐ°Ð¹ÑÐµ Ð±ÐµÑÐ¿Ð»Ð°ÑÐ½ÑÐµ Ð»Ð°Ð¹ÐºÐ¸ -> ÑÐ°Ð·Ð´ÐµÐ» ð¥ Ð ÐµÑÐµÑÐ°Ð»!</i>",
                    main_kb,
                )
            else:
                name_line = f"ð¤ ÐÐ¾Ð¼: <b>{player_nickname}</b>\n" if player_nickname else ""
                region_line = f"ð Ð ÐµÐ³Ð¸Ð¾Ð½: <b>{player_region}</b>\n"
                before_line = f"ð ÐÐµÑ Ð°Ð· Ð»Ð°Ð¹Ðº Ð±ÑÐ´: <b>{first_before}</b>\n" if first_before is not None else ""
                after_line = f"ð ÐÐ°ÑÐ´ Ð°Ð· Ð»Ð°Ð¹Ðº ÑÑÐ´: <b>{last_after}</b>\n" if last_after is not None else ""
                send_message(
                    chat_id,
                    f"â <b>ÐÐ°ÑÐ¸Ò·Ð°Ð¸ Ð¸ÑÑÐ¾Ð»Ð¸ Ð»Ð°Ð¹Ðº!</b>\n"
                    f"ð UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"{region_line}"
                    f"{before_line}"
                    f"{after_line}"
                    f"â¤ï¸ ÐÐ· Ð±Ð¾Ñ ÑÐ°ÑÑ: <b>+{total_likes_given}</b> Ð»Ð°Ð¹Ðº\n"
                    f"ð¸ Ð¡Ð°ÑÑ ÑÑÐ´: <b>{actual_price:.2f} Ñ.</b>\n"
                    f"ð³ ÐÐ°Ð»Ð°Ð½ÑÐ¸ Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°: <b>{user['balance']:.2f} Ñ.</b>\n"
                    f"ð ÐÐ¸Ð¼Ð¸ÑÐ¸ Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°: <b>{new_rem}</b> / {new_tot}\n\n"
                    f"ð <i>ÐÓ¯ÑÑÐ¾Ð½ÑÐ¾ Ð´Ð°ÑÐ²Ð°Ñ ÐºÑÐ½ÐµÐ´ Ð²Ð° Ð»Ð°Ð¹ÐºÐ¸ ÑÐ¾Ð¹Ð³Ð¾Ð½ Ð³Ð¸ÑÐµÐ´ -> Ð±Ð°ÑÑÐ¸ ð¥ Ð ÐµÑÐµÑÐ°Ð»!</i>",
                    main_kb,
                )
    else:
        user["step"] = None
        save_state(state)
        if is_ru:
            err_detail = f"\nÐÑÐ¸ÑÐ¸Ð½Ð°: <code>{last_error}</code>" if last_error else ""
            send_message(
                chat_id,
                f"â ï¸ <b>ÐÐ°Ð¹ÐºÐ¸ Ð½Ðµ Ð¾ÑÐ¿ÑÐ°Ð²Ð»ÐµÐ½Ñ</b>{err_detail}\n"
                "ð³ ÐÐ°Ñ Ð±Ð°Ð»Ð°Ð½Ñ Ð¸ Ð»Ð¸Ð¼Ð¸Ñ Ð½Ðµ ÑÐ¿Ð¸ÑÐ°Ð½Ñ (Ð¾ÑÑÐ°Ð»Ð¸ÑÑ Ð±ÐµÐ· Ð¸Ð·Ð¼ÐµÐ½ÐµÐ½Ð¸Ð¹).",
                main_kb,
            )
        else:
            err_detail = f"\nÐ¡Ð°Ð±Ð°Ð±: <code>{last_error}</code>" if last_error else ""
            send_message(
                chat_id,
                f"â ï¸ <b>ÐÐ°Ð¹Ðº Ð¸ÑÑÐ¾Ð» Ð½Ð°ÑÑÐ´</b>{err_detail}\n"
                "ð³ ÐÐ°Ð»Ð°Ð½Ñ Ð²Ð° Ð»Ð¸Ð¼Ð¸ÑÐ¸ ÑÑÐ¼Ð¾ Ð±ÐµÒ³ÑÐ´Ð° ÑÐ°ÑÑ Ð½Ð°ÑÑÐ´ (Ð±ÐµÑÐ°ÒÐ¹Ð¸Ñ Ð¼Ð¾Ð½Ð´).",
                main_kb,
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

        u_rec = state.get("users", {}).get(str(uid_int), {})
        u_lang = norm_lang(u_rec.get("lang", "tg") if isinstance(u_rec, dict) else "tg")
        is_ru = u_lang == "ru"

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

            if is_ru:
                name_line = f"ð¤ ÐÐ¸Ðº: <b>{nick_val}</b>\n" if nick_val else ""
                before_line = f"ð ÐÑÐ»Ð¾ Ð»Ð°Ð¹ÐºÐ¾Ð²: <b>{b_val}</b>\n" if b_val is not None else ""
                after_line = f"ð Ð¡ÑÐ°Ð»Ð¾ Ð»Ð°Ð¹ÐºÐ¾Ð²: <b>{a_val}</b>\n" if a_val is not None else ""
                if rem_days > 0:
                    status_line = f"ð Ð­ÑÐ¾Ñ ID ÐµÐ¶ÐµÐ´Ð½ÐµÐ²Ð½Ð¾ Ð² <b>{sched_time}</b> Ð°Ð²ÑÐ¾Ð¼Ð°ÑÐ¸ÑÐµÑÐºÐ¸ Ð¿Ð¾Ð»ÑÑÐ°ÐµÑ <b>200 Ð»Ð°Ð¹ÐºÐ¾Ð²</b> (Ð¾ÑÑÐ°Ð»Ð¾ÑÑ: <b>{rem_days}</b> Ð´Ð½.).\n"
                else:
                    status_line = f"ð <b>ÐÐ°ÐºÐµÑ Ð°Ð²ÑÐ¾-Ð»Ð°Ð¹ÐºÐ¾Ð² Ð½Ð° {pkg_likes} Ð»Ð°Ð¹ÐºÐ¾Ð² Ð¿Ð¾Ð»Ð½Ð¾ÑÑÑÑ Ð·Ð°Ð²ÐµÑÑÑÐ½!</b>\n"

                send_message(
                    c_id,
                    f"ð <b>ÐÐ¶ÐµÐ´Ð½ÐµÐ²Ð½ÑÐµ Ð°Ð²ÑÐ¾-Ð»Ð°Ð¹ÐºÐ¸ Ð²ÑÐ¿Ð¾Ð»Ð½ÐµÐ½Ñ!</b>\n"
                    f"ð UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"ð Ð ÐµÐ³Ð¸Ð¾Ð½: <b>{reg_val}</b>\n"
                    f"{before_line}"
                    f"{after_line}"
                    f"â¤ï¸ ÐÑÐ¿ÑÐ°Ð²Ð»ÐµÐ½Ð¾ Ð±Ð¾ÑÐ¾Ð¼: <b>+{day_likes_sent}</b> Ð»Ð°Ð¹ÐºÐ¾Ð²\n"
                    f"{status_line}",
                    build_main_keyboard(u_lang),
                )
            else:
                name_line = f"ð¤ ÐÐ¾Ð¼: <b>{nick_val}</b>\n" if nick_val else ""
                before_line = f"ð ÐÐµÑ Ð°Ð· Ð»Ð°Ð¹Ðº Ð±ÑÐ´: <b>{b_val}</b>\n" if b_val is not None else ""
                after_line = f"ð ÐÐ°ÑÐ´ Ð°Ð· Ð»Ð°Ð¹Ðº ÑÑÐ´: <b>{a_val}</b>\n" if a_val is not None else ""
                if rem_days > 0:
                    status_line = f"ð ÐÐ½ ID Ò³Ð°Ñ ÑÓ¯Ð· ÑÐ¾Ð°ÑÐ¸ <b>{sched_time}</b> ÑÑÐ´ÐºÐ¾Ñ <b>200 Ð»Ð°Ð¹Ðº</b> Ð¼ÐµÐ³Ð¸ÑÐ°Ð´ (Ð±Ð¾ÒÓ£ Ð¼Ð¾Ð½Ð´: <b>{rem_days}</b> ÑÓ¯Ð·).\n"
                else:
                    status_line = f"ð <b>ÐÐ°ÑÑÐ°Ð¸ {pkg_likes} Ð»Ð°Ð¹ÐºÐ¸ Ð°Ð²ÑÐ¾-Ð»Ð°Ð¹Ðº Ð±Ð° Ð¿ÑÑÑÐ°Ð³Ó£ ÑÐ°Ð¼Ð¾Ð¼ ÑÑÐ´!</b>\n"

                send_message(
                    c_id,
                    f"ð <b>ÐÐ²ÑÐ¾-Ð»Ð°Ð¹ÐºÐ¸ Ò³Ð°ÑÑÓ¯Ð·Ð° Ð¸Ò·ÑÐ¾ ÑÑÐ´!</b>\n"
                    f"ð UID: <code>{ff_uid}</code>\n"
                    f"{name_line}"
                    f"ð Ð ÐµÐ³Ð¸Ð¾Ð½: <b>{reg_val}</b>\n"
                    f"{before_line}"
                    f"{after_line}"
                    f"â¤ï¸ ÐÐ· Ð±Ð¾Ñ ÑÐ°ÑÑ: <b>+{day_likes_sent}</b> Ð»Ð°Ð¹Ðº\n"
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

        state = load_state()
        user = get_user(state, tg_user_id)

        if data in ("set_lang_tg", "set_lang_ru"):
            chosen_lang = "ru" if data == "set_lang_ru" else "tg"
            user["lang"] = chosen_lang
            user["step"] = None
            save_state(state)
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
            save_state(state)
            edit_message(chat_id, cq_msg_id, main_menu_text(first_name, tg_user_id, lang), main_kb)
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
                "ð§ <b>Ð¡Ð»ÑÐ¶Ð±Ð° Ð¿Ð¾Ð´Ð´ÐµÑÐ¶ÐºÐ¸ (Support)</b>\n"
                "âï¸ ÐÐ°Ð¿Ð¸ÑÐ¸ÑÐµ Ð²Ð°Ñ Ð²Ð¾Ð¿ÑÐ¾Ñ Ð¸Ð»Ð¸ Ð¾Ð±ÑÐ°ÑÐµÐ½Ð¸Ðµ Ð¿ÑÑÐ¼Ð¾ Ð² ÑÑÐ¾Ñ ÑÐ°Ñ (Ð¼Ð¾Ð¶Ð½Ð¾ Ð¿ÑÐ¸ÐºÑÐµÐ¿Ð¸ÑÑ ÑÐ¾ÑÐ¾ Ð¸Ð»Ð¸ ÑÐºÑÐ¸Ð½ÑÐ¾Ñ):"
                if is_ru
                else "ð§ <b>ÐÐ°ÑÐºÐ°Ð·Ð¸ Ð´Ð°ÑÑÐ³Ð¸ÑÓ£ (Support)</b>\n"
                "âï¸ Ð¡Ð°Ð²Ð¾Ð» Ñ Ð¼ÑÑÐ¾Ò·Ð¸Ð°ÑÐ¸ ÑÑÐ´ÑÐ¾ Ð´Ð°Ñ Ò³Ð°Ð¼Ð¸Ð½ ÑÐ°Ñ Ð½Ð°Ð²Ð¸ÑÐµÐ´ (Ð¼ÐµÑÐ°Ð²Ð¾Ð½ÐµÐ´ ÑÐ°ÑÐ¼ Ñ ÑÐºÑÐ¸Ð½ÑÐ¾Ñ Ò³Ð°Ð¼ ÑÐ¸ÑÐ¸ÑÑÐµÐ´):"
            )
            edit_message(chat_id, cq_msg_id, msg, back_kb)
            return "ok", 200

        if data == "menu_topup":
            user["step"] = "waiting_topup_amount"
            save_state(state)
            min_amt = int(MIN_TOPUP_AMOUNT) if MIN_TOPUP_AMOUNT.is_integer() else MIN_TOPUP_AMOUNT
            msg = (
                f"ð° <b>ÐÐ¾Ð¿Ð¾Ð»Ð½ÐµÐ½Ð¸Ðµ Ð±Ð°Ð»Ð°Ð½ÑÐ° Ð¸ Ð»Ð¸Ð¼Ð¸ÑÐ°</b>\n"
                f"ÐÐ° ÐºÐ°ÐºÑÑ ÑÑÐ¼Ð¼Ñ Ð²Ñ ÑÐ¾ÑÐ¸ÑÐµ Ð¿Ð¾Ð¿Ð¾Ð»Ð½Ð¸ÑÑ Ð±Ð°Ð»Ð°Ð½Ñ?\n"
                f"â¢ ÐÐ¸Ð½Ð¸Ð¼ÑÐ¼: <b>{min_amt} Ñ.</b> (1 Ñ. = 1 Ð»Ð¸Ð¼Ð¸Ñ = 100 Ð»Ð°Ð¹ÐºÐ¾Ð²)\n"
                f"â¢ ÐÐ»Ñ ÐºÐ°Ð¶Ð´Ð¾Ð³Ð¾ Ð¿Ð¾Ð¿Ð¾Ð»Ð½ÐµÐ½Ð¸Ñ Ð²ÑÐ´Ð°ÑÑÑÑ ÑÐ½Ð¸ÐºÐ°Ð»ÑÐ½ÑÐ¹ ÐºÐ¾Ð´ <b>ÐÑÐ´ÐµÑÐ°</b>."
                if is_ru
                else f"ð° <b>ÐÑÑÐºÑÐ½Ð¸Ð¸ Ð±Ð°Ð»Ð°Ð½Ñ Ð²Ð° Ð»Ð¸Ð¼Ð¸Ñ</b>\n"
                f"Ð§Ð°Ð½Ð´ ÑÐ¾Ð¼Ð¾Ð½Ó£ Ð¿ÑÑ Ð¼ÐµÐºÑÐ½ÐµÐ´?\n"
                f"â¢ Ò²Ð°Ð´Ð´Ð¸ Ð°ÒÐ°Ð»: <b>{min_amt} Ñ.</b> (1 Ñ. = 1 Ð»Ð¸Ð¼Ð¸Ñ = 100 Ð»Ð°Ð¹Ðº)\n"
                f"â¢ ÐÐ°ÑÐ¾Ð¸ Ò³Ð°Ñ Ð¿ÑÑÐºÑÐ½Ó£ ÑÐ°Ð¼Ð·Ð¸ Ð¼Ð°ÑÑÑÑÐ¸ <b>ÐÑÐ´ÐµÑ</b> Ð´Ð¾Ð´Ð° Ð¼ÐµÑÐ°Ð²Ð°Ð´."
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
                f"ð¸ <b>ÐÐ¾Ð¶Ð°Ð»ÑÐ¹ÑÑÐ°, Ð¾ÑÐ¿ÑÐ°Ð²ÑÑÐµ ÑÐµÐº!</b>\n"
                f"ð§¾ ÐÐ¾Ð¼ÐµÑ ÐÑÐ´ÐµÑÐ°: <code>{order_code}</code>\n\n"
                f"ÐÑÐ¿ÑÐ°Ð²ÑÑÐµ ÑÐ¾ÑÐ¾ Ð¸Ð»Ð¸ ÑÐºÑÐ¸Ð½ÑÐ¾Ñ ÑÐµÐºÐ° Ð¾Ð± Ð¾Ð¿Ð»Ð°ÑÐµ (Ñ Ð¾ÑÐ´ÐµÑÐ¾Ð¼ <code>{order_code}</code> Ð² ÐºÐ¾Ð¼Ð¼ÐµÐ½ÑÐ°ÑÐ¸Ð¸) Ð¿ÑÑÐ¼Ð¾ Ð² ÑÑÐ¾Ñ ÑÐ°Ñ."
                if is_ru
                else f"ð¸ <b>ÐÑÑÑÐ°Ð½ ÑÐµÐºÑÐ¾ ÑÐ¸ÑÐ¸ÑÑÐµÐ´!</b>\n"
                f"ð§¾ Ð Ð°ÒÐ°Ð¼Ð¸ ÐÑÐ´ÐµÑ: <code>{order_code}</code>\n\n"
                f"ÐÐºÑ Ñ ÑÐºÑÐ¸Ð½ÑÐ¾ÑÐ¸ ÑÐµÐºÐ¸ Ð¿Ð°ÑÐ´Ð¾ÑÑÑÐ¾ (Ð±Ð¾ Ð¾ÑÐ´ÐµÑÐ¸ <code>{order_code}</code> Ð´Ð°Ñ ÐºÐ¾Ð¼Ð¼ÐµÐ½ÑÐ°ÑÐ¸Ð¹) Ð±Ð° Ò³Ð°Ð¼Ð¸Ð½ ÑÐ°Ñ ÑÐ°Ð²Ð¾Ð½ ÐºÑÐ½ÐµÐ´."
            )
            edit_message(chat_id, cq_msg_id, msg, {"inline_keyboard": []})
            return "ok", 200

        if data == "menu_ff_likes":
            user["step"] = "choosing_pack"
            save_state(state)
            msg = (
                "ð¥ <b>ÐÑÐ¸ÑÐ¸Ð°Ð»ÑÐ½ÑÐµ Ð»Ð°Ð¹ÐºÐ¸ Free Fire</b>\n"
                "â¡ <b>ÐÐ³Ð½Ð¾Ð²ÐµÐ½Ð½Ð¾ (200 Ð»Ð°Ð¹ÐºÐ¾Ð²):</b> Ð¿ÑÐ¸ÑÐ¾Ð´ÑÑ Ð½Ð° Ð¿ÑÐ¾ÑÐ¸Ð»Ñ Ð·Ð° 10 ÑÐµÐºÑÐ½Ð´\n"
                "ð <b>ÐÐ²ÑÐ¾-Ð»Ð°Ð¹ÐºÐ¸ (400â40 000):</b> ÐºÐ°Ð¶Ð´ÑÐ¹ Ð´ÐµÐ½Ñ Ð² Ð½Ð°Ð·Ð½Ð°ÑÐµÐ½Ð½Ð¾Ðµ Ð²ÑÐµÐ¼Ñ Ð°Ð²ÑÐ¾Ð¼Ð°ÑÐ¸ÑÐµÑÐºÐ¸ Ð½Ð°ÑÐ¸ÑÐ»ÑÐµÑÑÑ Ð¿Ð¾ 200 Ð»Ð°Ð¹ÐºÐ¾Ð²!\n"
                "â ï¸ ÐÐ° Ð¾Ð´Ð¸Ð½ UID Ð»Ð°Ð¹ÐºÐ¸ Ð¾ÑÐ¿ÑÐ°Ð²Ð»ÑÑÑÑÑ 1 ÑÐ°Ð· Ð² 24 ÑÐ°ÑÐ°.\n\n"
                "ð ÐÑÐ±ÐµÑÐ¸ÑÐµ Ð½ÑÐ¶Ð½ÑÐ¹ Ð¿Ð°ÐºÐµÑ:"
                if is_ru
                else "ð¥ <b>ÐÐ°Ð¹ÐºÐ¸ ÑÐ°ÑÐ¼Ð¸Ð¸ Free Fire</b>\n"
                "â¡ <b>Ð¯ÐºÐ±Ð¾ÑÐ° (200 Ð»Ð°Ð¹Ðº):</b> Ð´Ð°Ñ 10 ÑÐ¾Ð½Ð¸Ñ Ð±Ð° Ð¿ÑÐ¾ÑÐ¸Ð» Ð¼ÐµÑÐ°Ð²Ð°Ð´\n"
                "ð <b>ÐÐ²ÑÐ¾-Ð»Ð°Ð¹Ðº (400â40 000):</b> Ò³Ð°Ñ ÑÓ¯Ð· ÑÐ¾Ð°ÑÐ¸ Ð¼ÑÐ°Ð¹ÑÐ½ 200 Ð»Ð°Ð¹Ðº ÑÑÐ´ÐºÐ¾Ñ Ð¼ÐµÑÐ°Ð²Ð°Ð´!\n"
                "â ï¸ ÐÐ°ÑÐ¾Ð¸ Ò³Ð°Ñ UID Ð´Ð°Ñ 24 ÑÐ¾Ð°Ñ 1 Ð±Ð¾Ñ Ð·Ð°Ð´Ð° Ð¼ÐµÑÐ°Ð²Ð°Ð´.\n\n"
                "ð ÐÐ°ÑÑÐ°Ð¸ Ð´Ð¸Ð»ÑÐ¾Ò³ÑÐ¾ Ð¸Ð½ÑÐ¸ÑÐ¾Ð± ÐºÑÐ½ÐµÐ´:"
            )
            edit_message(chat_id, cq_msg_id, msg, build_like_menu_keyboard(lang))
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
                msg = (
                    f"ð¦ ÐÐ°ÐºÐµÑ: <b>{selected_likes} Ð»Ð°Ð¹ÐºÐ¾Ð² ({pkg_price:.2f} Ñ.)</b>\n"
                    f"ð ÐÐ²ÐµÐ´Ð¸ÑÐµ ID Ð¸Ð³ÑÐ¾ÐºÐ° Free Fire:"
                    if is_ru
                    else f"ð¦ ÐÐ°ÑÑÐ°: <b>{selected_likes} Ð»Ð°Ð¹Ðº ({pkg_price:.2f} Ñ.)</b>\n"
                    f"ð ID-Ð¸ Free Fire-ÑÐ¾ Ð½Ð°Ð²Ð¸ÑÐµÐ´:"
                )
                edit_message(chat_id, cq_msg_id, msg, back_kb)
            return "ok", 200

        if data == "menu_balance":
            rem = get_user_remaining_limit(user)
            tot = int(user.get("limit_total", 0))
            msg = (
                f"ð³ <b>ÐÐ¾Ð¹ Ð±Ð°Ð»Ð°Ð½Ñ</b>\n"
                f"ð° Ð¢ÐµÐºÑÑÐ¸Ð¹ Ð±Ð°Ð»Ð°Ð½Ñ: <b>{float(user.get('balance', 0.0)):.2f} Ñ.</b>\n"
                f"ð ÐÐ°Ñ Ð¾ÑÑÐ°ÑÐ¾Ðº Ð»Ð¸Ð¼Ð¸ÑÐ°: <b>{rem}</b> / {tot}"
                if is_ru
                else f"ð³ <b>ÐÐ°Ð»Ð°Ð½ÑÐ¸ Ð¼Ð°Ð½</b>\n"
                f"ð° ÐÐ°Ð»Ð°Ð½ÑÐ¸ Ò·Ð¾ÑÓ£: <b>{float(user.get('balance', 0.0)):.2f} Ñ.</b>\n"
                f"ð ÐÐ¸Ð¼Ð¸ÑÐ¸ Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°Ð¸ ÑÑÐ¼Ð¾: <b>{rem}</b> / {tot}"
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
                auto_lines = ["\nð <b>ÐÐºÑÐ¸Ð²Ð½ÑÐµ Ð°Ð²ÑÐ¾-Ð»Ð°Ð¹ÐºÐ¸:</b>" if is_ru else "\nð <b>ÐÐ²ÑÐ¾-Ð»Ð°Ð¹ÐºÒ³Ð¾Ð¸ ÑÐ°ÑÐ¾Ð»:</b>"]
                for j in user_jobs:
                    j_uid = str(j.get("ff_uid", ""))
                    j_rem = int(j.get("remaining_days", 0))
                    j_pkg = int(j.get("package_likes", 0))
                    j_time = str(j.get("schedule_time") or "â")
                    j_nick = str(j.get("nickname") or "")
                    nick_part = f" ({j_nick})" if j_nick else ""
                    if is_ru:
                        auto_lines.append(
                            f"â¢ UID <code>{j_uid}</code>{nick_part} â Ð¿Ð°ÐºÐµÑ <b>{j_pkg}</b>, Ð²ÑÐµÐ¼Ñ <b>{j_time}</b>, Ð¾ÑÑÐ°Ð»Ð¾ÑÑ: <b>{j_rem}</b> Ð´Ð½."
                        )
                    else:
                        auto_lines.append(
                            f"â¢ UID <code>{j_uid}</code>{nick_part} â Ð±Ð°ÑÑÐ°Ð¸ <b>{j_pkg}</b>, ÑÐ¾Ð°ÑÐ¸ <b>{j_time}</b>, Ð¼Ð¾Ð½Ð´: <b>{j_rem}</b> ÑÓ¯Ð·"
                        )
                auto_section = "\n".join(auto_lines)
            else:
                auto_section = (
                    "\nð ÐÐºÑÐ¸Ð²Ð½ÑÐµ Ð°Ð²ÑÐ¾-Ð»Ð°Ð¹ÐºÐ¸: <b>Ð½ÐµÑ</b>"
                    if is_ru
                    else "\nð ÐÐ²ÑÐ¾-Ð»Ð°Ð¹ÐºÒ³Ð¾Ð¸ ÑÐ°ÑÐ¾Ð»: <b>Ð½ÐµÑÑ</b>"
                )

            if is_ru:
                msg = (
                    f"ð¤ <b>ÐÐ¾Ð¹ Ð¿ÑÐ¾ÑÐ¸Ð»Ñ</b>\n"
                    f"â¢ ÐÐ¼Ñ: <b>{first_name or 'ÐÐ¾Ð»ÑÐ·Ð¾Ð²Ð°ÑÐµÐ»Ñ'}</b>\n"
                    f"â¢ ID: <code>{tg_user_id}</code>\n"
                    f"â¢ ÐÐ°Ð»Ð°Ð½Ñ: <b>{float(user.get('balance', 0.0)):.2f} Ñ.</b>\n"
                    f"â¢ ÐÐ¸Ð¼Ð¸Ñ: <b>{rem}</b> / {tot}\n"
                    f"â¢ ÐÑÐ¿Ð¾Ð»Ð½ÐµÐ½Ð½ÑÑ Ð·Ð°ÐºÐ°Ð·Ð¾Ð²: <b>{orders_cnt}</b>\n"
                    f"â¢ ÐÑÐ¸Ð³Ð»Ð°ÑÑÐ½Ð½ÑÑ Ð´ÑÑÐ·ÐµÐ¹: <b>{ref_cnt}</b> (Ð´Ð¾ÑÐ¾Ð´: <b>{ref_earn:.2f} Ñ.</b>)"
                    f"{auto_section}"
                )
            else:
                msg = (
                    f"ð¤ <b>ÐÑÐ¾ÑÐ¸Ð»Ð¸ Ð¼Ð°Ð½</b>\n"
                    f"â¢ ÐÐ¾Ð¼: <b>{first_name or 'ÐÐ¾ÑÐ±Ð°Ñ'}</b>\n"
                    f"â¢ ID: <code>{tg_user_id}</code>\n"
                    f"â¢ ÐÐ°Ð»Ð°Ð½Ñ: <b>{float(user.get('balance', 0.0)):.2f} Ñ.</b>\n"
                    f"â¢ ÐÐ¸Ð¼Ð¸Ñ: <b>{rem}</b> / {tot}\n"
                    f"â¢ Ð¤Ð°ÑÐ¼Ð¾Ð¸ÑÒ³Ð¾Ð¸ Ð¸Ò·ÑÐ¾ÑÑÐ´Ð°: <b>{orders_cnt}</b>\n"
                    f"â¢ ÐÓ¯ÑÑÐ¾Ð½Ð¸ Ð´Ð°ÑÐ²Ð°ÑÑÑÐ´Ð°: <b>{ref_cnt}</b> (Ð´Ð°ÑÐ¾Ð¼Ð°Ð´: <b>{ref_earn:.2f} Ñ.</b>)"
                    f"{auto_section}"
                )
            edit_message(chat_id, cq_msg_id, msg, main_kb)
            return "ok", 200

        if data == "menu_referral":
            bot_uname = get_bot_username(state)
            ref_cnt = int(user.get("referrals_count", 0))
            ref_earn = float(user.get("referral_earned", 0.0))
            pct = int(round(REFERRAL_TOPUP_PERCENT * 100))

            if bot_uname:
                ref_link = f"https://t.me/{bot_uname}?start={tg_user_id}"
                share_text = (
                    f"ð¥ ÐÐ¾Ð»ÑÑÐ°Ð¹ Ð±ÑÑÑÑÑÐµ Ð»Ð°Ð¹ÐºÐ¸ Free Fire Ð² {BOT_BRAND}! ÐÐµÑÐµÑÐ¾Ð´Ð¸ Ð¿Ð¾ ÑÑÑÐ»ÐºÐµ: {ref_link}"
                    if is_ru
                    else f"ð¥ ÐÐ°Ñ {BOT_BRAND} Ð»Ð°Ð¹ÐºÐ¸ ÑÐ°Ð²ÑÐ¸Ð¸ Free Fire Ð³Ð¸Ñ! ÐÐ¾ Ð¸Ð½ Ð»Ð¸Ð½Ðº Ð´Ð°ÑÐ¾: {ref_link}"
                )
                share_url = f"https://t.me/share/url?url={quote(ref_link)}&text={quote(share_text)}"
                ref_kb = {
                    "inline_keyboard": [
                        [{"text": "ð¤ ÐÑÐ¿ÑÐ°Ð²Ð¸ÑÑ Ð´ÑÑÐ·ÑÑÐ¼" if is_ru else "ð¤ Ð¤Ð¸ÑÐ¸ÑÑÐ¾Ð´Ð°Ð½ Ð±Ð° Ð´Ó¯ÑÑÐ¾Ð½", "url": share_url}],
                        [{"text": "â¬ï¸ ÐÐ°Ð·Ð°Ð´" if is_ru else "â¬ï¸ ÐÐ¾Ð·Ð³Ð°ÑÑ", "callback_data": "back_main"}],
                    ]
                }
                link_block = (
                    f"ð <b>ÐÐ°ÑÐ° Ð»Ð¸ÑÐ½Ð°Ñ ÑÑÑÐ»ÐºÐ° (Ð½Ð°Ð¶Ð¼Ð¸ÑÐµ, ÑÑÐ¾Ð±Ñ ÑÐºÐ¾Ð¿Ð¸ÑÐ¾Ð²Ð°ÑÑ):</b>\n<code>{ref_link}</code>"
                    if is_ru
                    else f"ð <b>ÐÐ¸Ð½ÐºÐ¸ ÑÐ°ÑÑÐ¸Ð¸ ÑÑÐ¼Ð¾ (Ð±Ð°ÑÐ¾Ð¸ ÐºÐ¾Ð¿Ð¸Ñ Ð¿Ð°ÑÑ ÐºÑÐ½ÐµÐ´):</b>\n<code>{ref_link}</code>"
                )
            else:
                ref_kb = back_kb
                link_block = (
                    f"ð ÐÐ°Ñ ÐºÐ¾Ð´ Ð¿ÑÐ¸Ð³Ð»Ð°ÑÐµÐ½Ð¸Ñ: <code>/start {tg_user_id}</code>"
                    if is_ru
                    else f"ð Ð Ð°Ð¼Ð·Ð¸ Ð´Ð°ÑÐ²Ð°ÑÐ¸ ÑÑÐ¼Ð¾: <code>/start {tg_user_id}</code>"
                )

            if is_ru:
                msg = (
                    f"ð¥ <b>Ð ÐµÑÐµÑÐ°Ð»ÑÐ½Ð°Ñ Ð¿ÑÐ¾Ð³ÑÐ°Ð¼Ð¼Ð° {BOT_BRAND}</b>\n\n"
                    f"ð ÐÑÐ¸Ð³Ð»Ð°ÑÐ°Ð¹ÑÐµ Ð´ÑÑÐ·ÐµÐ¹ Ð² Ð±Ð¾ÑÐ° Ð¸ Ð¿Ð¾Ð»ÑÑÐ°Ð¹ÑÐµ Ð²Ð¾Ð·Ð½Ð°Ð³ÑÐ°Ð¶Ð´ÐµÐ½Ð¸Ðµ:\n"
                    f"â¢ ÐÐ° ÐºÐ°Ð¶Ð´Ð¾Ð³Ð¾ Ð½Ð¾Ð²Ð¾Ð³Ð¾ Ð´ÑÑÐ³Ð°: <b>+{REFERRAL_BONUS_SOMONI:.2f} Ñ.</b> Ð½Ð° Ð±Ð°Ð»Ð°Ð½Ñ!\n"
                    f"â¢ Ð¡ ÐºÐ°Ð¶Ð´Ð¾Ð³Ð¾ Ð¿Ð¾Ð¿Ð¾Ð»Ð½ÐµÐ½Ð¸Ñ Ð±Ð°Ð»Ð°Ð½ÑÐ° Ð´ÑÑÐ³Ð°: <b>+{pct}%</b> Ð±Ð¾Ð½ÑÑ!\n\n"
                    f"ð <b>ÐÐ°ÑÐ° ÑÑÐ°ÑÐ¸ÑÑÐ¸ÐºÐ°:</b>\n"
                    f"â¢ ÐÑÐ¸Ð³Ð»Ð°ÑÐµÐ½Ð¾: <b>{ref_cnt}</b> ÑÐµÐ».\n"
                    f"â¢ ÐÐ±ÑÐ¸Ð¹ Ð´Ð¾ÑÐ¾Ð´: <b>{ref_earn:.2f} Ñ.</b>\n\n"
                    f"{link_block}"
                )
            else:
                msg = (
                    f"ð¥ <b>ÐÐ°ÑÐ½Ð¾Ð¼Ð°Ð¸ ÑÐµÑÐµÑÐ°Ð»Ð¸Ð¸ {BOT_BRAND}</b>\n\n"
                    f"ð ÐÓ¯ÑÑÐ¾Ð½Ð¸ ÑÑÐ´ÑÐ¾ Ð±Ð° Ð±Ð¾Ñ Ð´Ð°ÑÐ²Ð°Ñ ÐºÑÐ½ÐµÐ´ Ð²Ð° Ð¼ÑÐºÐ¾ÑÐ¾Ñ Ð³Ð¸ÑÐµÐ´:\n"
                    f"â¢ ÐÐ°ÑÐ¾Ð¸ Ò³Ð°Ñ Ð´Ó¯ÑÑÐ¸ Ð½Ð°Ð²: <b>+{REFERRAL_BONUS_SOMONI:.2f} Ñ.</b> Ð±Ð° Ð±Ð°Ð»Ð°Ð½Ñ!\n"
                    f"â¢ ÐÐ· Ò³Ð°Ñ Ð¿ÑÑÐºÑÐ½Ð¸Ð¸ Ð±Ð°Ð»Ð°Ð½ÑÐ¸ Ð´Ó¯ÑÑÐ°ÑÐ¾Ð½: <b>+{pct}%</b> Ð±Ð¾Ð½ÑÑ!\n\n"
                    f"ð <b>ÐÐ¼Ð¾ÑÐ¸ ÑÑÐ¼Ð¾:</b>\n"
                    f"â¢ ÐÐ°ÑÐ²Ð°ÑÑÑÐ´Ð°Ð³Ð¾Ð½: <b>{ref_cnt}</b> Ð½Ð°ÑÐ°Ñ\n"
                    f"â¢ ÐÐ°ÑÐ¾Ð¼Ð°Ð´Ð¸ ÑÐ¼ÑÐ¼Ó£: <b>{ref_earn:.2f} Ñ.</b>\n\n"
                    f"{link_block}"
                )
            edit_message(chat_id, cq_msg_id, msg, ref_kb)
            return "ok", 200

        if data.startswith("confirm_topup_"):
            if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
                send_message(chat_id, "â ÐÐ½ Ð°Ð¼Ð°Ð» ÑÐ°Ð½Ò³Ð¾ Ð±Ð°ÑÐ¾Ð¸ Ð°Ð´Ð¼Ð¸Ð½ Ð´Ð°ÑÑÑÐ°Ñ Ð°ÑÑ.", main_kb)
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
                        f"â Ð¢Ð°ÑÐ´Ð¸Ò ÑÑÐ´! ÐÐ° ÐºÐ¾ÑÐ±Ð°ÑÐ¸ <code>{target_uid_str}</code> <b>+{amt_val:.2f} Ñ.</b> (+<b>{add_l}</b> Ð»Ð¸Ð¼Ð¸Ñ) Ð³ÑÐ·Ð°ÑÐ¾Ð½Ð¸Ð´Ð° ÑÑÐ´.",
                        {"inline_keyboard": []},
                    )
                    if t_lang == "ru":
                        send_message(
                            int(target_uid_str),
                            f"â <b>ÐÐ¿Ð»Ð°ÑÐ° Ð¿Ð¾Ð´ÑÐ²ÐµÑÐ¶Ð´ÐµÐ½Ð°!</b>\n"
                            f"ð° ÐÐ° Ð²Ð°Ñ Ð±Ð°Ð»Ð°Ð½Ñ Ð·Ð°ÑÐ¸ÑÐ»ÐµÐ½Ð¾ <b>+{amt_val:.2f} Ñ.</b> Ð¸ <b>+{add_l}</b> Ð»Ð¸Ð¼Ð¸ÑÐ°.\n"
                            f"ð³ Ð¢ÐµÐºÑÑÐ¸Ð¹ Ð±Ð°Ð»Ð°Ð½Ñ: <b>{new_b:.2f} Ñ.</b>\n"
                            f"ð ÐÐ°Ñ Ð¾ÑÑÐ°ÑÐ¾Ðº Ð»Ð¸Ð¼Ð¸ÑÐ°: <b>{new_r}</b> / {new_t}",
                            build_main_keyboard(t_lang),
                        )
                    else:
                        send_message(
                            int(target_uid_str),
                            f"â <b>ÐÑÐ»Ð°ÑÐ¾Ð½ Ð³ÑÐ·Ð°ÑÑ!</b>\n"
                            f"ð° ÐÐ° Ð±Ð°Ð»Ð°Ð½ÑÐ°ÑÐ¾Ð½ <b>+{amt_val:.2f} Ñ.</b> Ð²Ð° Ð»Ð¸Ð¼Ð¸ÑÐ°ÑÐ¾Ð½ <b>+{add_l}</b> Ð¸Ð»Ð¾Ð²Ð° ÑÑÐ´.\n"
                            f"ð³ ÐÐ°Ð»Ð°Ð½ÑÐ¸ ÐºÑÐ½ÑÐ½Ó£: <b>{new_b:.2f} Ñ.</b>\n"
                            f"ð ÐÐ¸Ð¼Ð¸ÑÐ¸ Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°Ð¸ ÑÑÐ¼Ð¾: <b>{new_r}</b> / {new_t}",
                            build_main_keyboard(t_lang),
                        )
                    if ref_id_str and ref_bonus > 0:
                        ref_u = get_user(state, int(ref_id_str))
                        r_lang = norm_lang(ref_u.get("lang", "tg"))
                        if r_lang == "ru":
                            send_message(
                                int(ref_id_str),
                                f"ð <b>Ð ÐµÑÐµÑÐ°Ð»ÑÐ½ÑÐ¹ Ð±Ð¾Ð½ÑÑ!</b>\n"
                                f"ÐÐ°Ñ Ð´ÑÑÐ³ (<code>{target_uid_str}</code>) Ð¿Ð¾Ð¿Ð¾Ð»Ð½Ð¸Ð» Ð±Ð°Ð»Ð°Ð½Ñ, Ð¸ Ð²Ð°Ð¼ Ð½Ð°ÑÐ¸ÑÐ»ÐµÐ½Ð¾ <b>+{ref_bonus:.2f} Ñ.</b>!",
                                build_main_keyboard(r_lang),
                            )
                        else:
                            send_message(
                                int(ref_id_str),
                                f"ð <b>ÐÐ¾Ð½ÑÑÐ¸ ÑÐµÑÐµÑÐ°Ð»Ó£!</b>\n"
                                f"ÐÓ¯ÑÑÐ¸ ÑÑÐ¼Ð¾ (<code>{target_uid_str}</code>) Ð±Ð°Ð»Ð°Ð½ÑÐ°ÑÑÐ¾ Ð¿ÑÑ ÐºÐ°ÑÐ´ Ð²Ð° Ð±Ð° ÑÑÐ¼Ð¾ <b>+{ref_bonus:.2f} Ñ.</b> Ð³ÑÐ·Ð°ÑÑ!",
                                build_main_keyboard(r_lang),
                            )
            return "ok", 200

        if data.startswith("reject_topup_"):
            if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
                send_message(chat_id, "â ÐÐ½ Ð°Ð¼Ð°Ð» ÑÐ°Ð½Ò³Ð¾ Ð±Ð°ÑÐ¾Ð¸ Ð°Ð´Ð¼Ð¸Ð½ Ð´Ð°ÑÑÑÐ°Ñ Ð°ÑÑ.", main_kb)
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
                    f"â ÐÐ°ÑÑÐ¾ÑÑÐ¸ Ð¿ÑÑÐºÑÐ½Ð¸Ð¸ ÐºÐ¾ÑÐ±Ð°ÑÐ¸ <code>{target_uid_str}</code> ÑÐ°Ð´ ÐºÐ°ÑÐ´Ð° ÑÑÐ´.",
                    {"inline_keyboard": []},
                )
                if t_lang == "ru":
                    send_message(
                        int(target_uid_str),
                        "â <b>ÐÐ°ÑÐ²ÐºÐ° Ð½Ð° Ð¿Ð¾Ð¿Ð¾Ð»Ð½ÐµÐ½Ð¸Ðµ Ð±Ð°Ð»Ð°Ð½ÑÐ° Ð¾ÑÐºÐ»Ð¾Ð½ÐµÐ½Ð°.</b>\n"
                        "ÐÐ¾Ð¶Ð°Ð»ÑÐ¹ÑÑÐ°, Ð¿ÑÐ¾Ð²ÐµÑÑÑÐµ ÑÑÐ¼Ð¼Ñ, Ð½Ð¾Ð¼ÐµÑ ÐºÐ°ÑÑÑ Ð¸Ð»Ð¸ Ð¾ÑÐ´ÐµÑ Ð¸ Ð¿Ð¾Ð¿ÑÐ¾Ð±ÑÐ¹ÑÐµ ÑÐ½Ð¾Ð²Ð° Ð¸Ð»Ð¸ Ð¾Ð±ÑÐ°ÑÐ¸ÑÐµÑÑ Ð² Support.",
                        build_main_keyboard(t_lang),
                    )
                else:
                    send_message(
                        int(target_uid_str),
                        "â <b>ÐÐ°ÑÑÐ¾ÑÑÐ¸ Ð¿ÑÑÐºÑÐ½Ð¸Ð¸ Ð±Ð°Ð»Ð°Ð½Ñ ÑÐ°Ð´ ÐºÐ°ÑÐ´Ð° ÑÑÐ´.</b>\n"
                        "ÐÑÑÑÐ°Ð½ Ð¼Ð°Ð±Ð»Ð°Ò, ÑÐ°ÒÐ°Ð¼Ð¸ ÐºÐ¾ÑÑ Ñ Ð¾ÑÐ´ÐµÑÑÐ¾ ÑÐ°Ð½Ò·Ð¸Ð´Ð°, Ð´ÑÐ±Ð¾ÑÐ° ÐºÓ¯ÑÐ¸Ñ ÐºÑÐ½ÐµÐ´ Ñ Ð±Ð° Support Ð¼ÑÑÐ¾Ò·Ð¸Ð°Ñ Ð½Ð°Ð¼Ð¾ÐµÐ´.",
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
            send_message(chat_id, "â ÐÐ½ ÑÐ°ÑÐ¼Ð¾Ð½ ÑÐ°Ð½Ò³Ð¾ Ð±Ð°ÑÐ¾Ð¸ Ð°Ð´Ð¼Ð¸Ð½ Ð´Ð°ÑÑÑÐ°Ñ Ð°ÑÑ.", main_kb)
            return "ok", 200

        parts = text.split()
        if len(parts) != 3 or not parts[2].isdigit():
            send_message(
                chat_id,
                "â ï¸ ÐÑÑÐ¸ÑÐ¾Ð´Ð°Ð¸ Ð´ÑÑÑÑÑ:\n"
                "<code>/setlimit CLIENT_7942_FF 50</code>\n"
                "(ÐÐ°ÑÐ¾Ð¸ Ð±Ð°ÑÑÐ°Ð½Ð¸ Ð´Ð°ÑÑÑÐ°ÑÓ£: <code>/setlimit CLIENT_7942_FF 0</code>)",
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
            f"â <b>ÐÐ°Ð»Ð¸Ð´Ð¸ API ÑÐ°Ð½Ð·Ð¸Ð¼ ÑÑÐ´!</b>\n\n"
            f"ð ÐÐ°Ð»Ð¸Ð´: <code>{c_key}</code>\n"
            f"ð ÐÐ¸Ð¼Ð¸ÑÐ¸ Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°: <b>{new_limit}</b> (Ð¸ÑÑÐ¸ÑÐ¾Ð´Ð°ÑÑÐ´Ð°: {used_so_far})\n"
            f"ð Ð¡ÑÑÐ¾ÒÐ° Ð±Ð°ÑÐ¾Ð¸ Ð±Ð¾ÑÐ¸ Ó¯:\n"
            f"<code>{host_url}/reseller-api?key={c_key}&amp;uid=ID_ÐÐÐÓ¢</code>",
            main_kb,
        )
        return "ok", 200

    if text == "/listlimits":
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "â ÐÐ½ ÑÐ°ÑÐ¼Ð¾Ð½ ÑÐ°Ð½Ò³Ð¾ Ð±Ð°ÑÐ¾Ð¸ Ð°Ð´Ð¼Ð¸Ð½ Ð´Ð°ÑÑÑÐ°Ñ Ð°ÑÑ.", main_kb)
            return "ok", 200

        api_clients = state.get("api_clients", {})
        if not api_clients:
            send_message(
                chat_id,
                "ð­ Ò²Ð¾Ð»Ð¾ ÑÐ³Ð¾Ð½ ÐºÐ°Ð»Ð¸Ð´Ð¸ API ÑÐ¾ÑÑÐ° Ð½Ð°ÑÑÐ´Ð°Ð°ÑÑ.\n"
                "ÐÐ°ÑÐ¾Ð¸ ÑÐ¾ÑÑÐ°Ð½: <code>/setlimit CLIENT_7942_FF 50</code>",
                main_kb,
            )
            return "ok", 200

        lines = ["ð <b>Ð Ó¯Ð¹ÑÐ°ÑÐ¸ ÐºÐ°Ð»Ð¸Ð´Ò³Ð¾Ð¸ API:</b>\n"]
        for k, info in api_clients.items():
            lim = int(info.get("limit", 0))
            usd = int(info.get("used", 0))
            rem = max(0, lim - usd)
            lines.append(f"â¢ <code>{k}</code> â Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°: <b>{rem}</b> (Ð¸ÑÑÐ¸ÑÐ¾Ð´Ð°: {usd}/{lim})")

        send_message(chat_id, "\n".join(lines), main_kb)
        return "ok", 200

    if text.startswith("/addbal"):
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "â ÐÐ½ ÑÐ°ÑÐ¼Ð¾Ð½ ÑÐ°Ð½Ò³Ð¾ Ð±Ð°ÑÐ¾Ð¸ Ð°Ð´Ð¼Ð¸Ð½ Ð´Ð°ÑÑÑÐ°Ñ Ð°ÑÑ.", main_kb)
            return "ok", 200

        parts = text.split()
        if len(parts) != 3 or not parts[1].isdigit():
            send_message(
                chat_id,
                "â ï¸ ÐÑÑÐ¸ÑÐ¾Ð´Ð°Ð¸ Ð´ÑÑÑÑÑ: <code>/addbal USER_ID 10</code>",
                main_kb,
            )
            return "ok", 200

        target_uid = parts[1]
        try:
            amount = float(parts[2].replace(",", "."))
        except ValueError:
            send_message(chat_id, "â ÐÐ°Ð±Ð»Ð°Ò Ð±Ð¾ÑÐ´ ÑÐ°ÒÐ°Ð¼ Ð±Ð¾ÑÐ°Ð´ (Ð¼Ð°ÑÐ°Ð»Ð°Ð½ <code>10</code> Ñ <code>5.5</code>).", main_kb)
            return "ok", 200

        if amount <= 0:
            send_message(chat_id, "â ÐÐ°Ð±Ð»Ð°Ò Ð±Ð¾ÑÐ´ Ð°Ð· 0 ÐºÐ°Ð»Ð¾Ð½ Ð±Ð¾ÑÐ°Ð´.", main_kb)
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
            f"â ÐÐ°Ð»Ð°Ð½Ñ Ð²Ð° Ð»Ð¸Ð¼Ð¸ÑÐ¸ ÐºÐ¾ÑÐ±Ð°ÑÐ¸ <code>{target_uid}</code> Ð·Ð¸ÑÐ´ ÑÑÐ´!\n"
            f"ð° ÐÐ»Ð¾Ð²Ð° ÑÑÐ´: <b>+{amount:.2f} Ñ.</b> (ÐÐ°Ð»Ð°Ð½ÑÐ¸ Ð½Ð°Ð²: <b>{new_bal:.2f} Ñ.</b>)\n"
            f"ð ÐÐ¸Ð¼Ð¸Ñ: <b>+{added_limit}</b> (ÐÐ¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°: <b>{new_rem}</b> / {new_tot})",
            main_kb,
        )
        if t_lang == "ru":
            send_message(
                int(target_uid),
                f"â <b>ÐÐ¿Ð»Ð°ÑÐ° Ð¿Ð¾Ð´ÑÐ²ÐµÑÐ¶Ð´ÐµÐ½Ð°!</b>\n"
                f"ð° ÐÐ° Ð²Ð°Ñ Ð±Ð°Ð»Ð°Ð½Ñ Ð·Ð°ÑÐ¸ÑÐ»ÐµÐ½Ð¾ <b>+{amount:.2f} Ñ.</b> Ð¸ <b>+{added_limit}</b> Ð»Ð¸Ð¼Ð¸ÑÐ°.\n"
                f"ð³ Ð¢ÐµÐºÑÑÐ¸Ð¹ Ð±Ð°Ð»Ð°Ð½Ñ: <b>{new_bal:.2f} Ñ.</b>\n"
                f"ð ÐÐ°Ñ Ð¾ÑÑÐ°ÑÐ¾Ðº Ð»Ð¸Ð¼Ð¸ÑÐ°: <b>{new_rem}</b> / {new_tot}",
                build_main_keyboard(t_lang),
            )
        else:
            send_message(
                int(target_uid),
                f"â <b>ÐÑÐ»Ð°ÑÐ¾Ð½ Ð³ÑÐ·Ð°ÑÑ!</b>\n"
                f"ð° ÐÐ° Ð±Ð°Ð»Ð°Ð½ÑÐ°ÑÐ¾Ð½ <b>+{amount:.2f} Ñ.</b> Ð²Ð° Ð»Ð¸Ð¼Ð¸ÑÐ°ÑÐ¾Ð½ <b>+{added_limit}</b> Ð¸Ð»Ð¾Ð²Ð° ÑÑÐ´.\n"
                f"ð³ ÐÐ°Ð»Ð°Ð½ÑÐ¸ ÐºÑÐ½ÑÐ½Ó£: <b>{new_bal:.2f} Ñ.</b>\n"
                f"ð ÐÐ¸Ð¼Ð¸ÑÐ¸ Ð±Ð¾ÒÐ¸Ð¼Ð¾Ð½Ð´Ð°Ð¸ ÑÑÐ¼Ð¾: <b>{new_rem}</b> / {new_tot}",
                build_main_keyboard(t_lang),
            )
        if ref_id_str and ref_bonus > 0:
            ref_u = get_user(state, int(ref_id_str))
            r_lang = norm_lang(ref_u.get("lang", "tg"))
            if r_lang == "ru":
                send_message(
                    int(ref_id_str),
                    f"ð <b>Ð ÐµÑÐµÑÐ°Ð»ÑÐ½ÑÐ¹ Ð±Ð¾Ð½ÑÑ!</b>\n"
                    f"ÐÐ°Ñ Ð´ÑÑÐ³ (<code>{target_uid}</code>) Ð¿Ð¾Ð¿Ð¾Ð»Ð½Ð¸Ð» Ð±Ð°Ð»Ð°Ð½Ñ, Ð¸ Ð²Ð°Ð¼ Ð½Ð°ÑÐ¸ÑÐ»ÐµÐ½Ð¾ <b>+{ref_bonus:.2f} Ñ.</b>!",
                    build_main_keyboard(r_lang),
                )
            else:
                send_message(
                    int(ref_id_str),
                    f"ð <b>ÐÐ¾Ð½ÑÑÐ¸ ÑÐµÑÐµÑÐ°Ð»Ó£!</b>\n"
                    f"ÐÓ¯ÑÑÐ¸ ÑÑÐ¼Ð¾ (<code>{target_uid}</code>) Ð±Ð°Ð»Ð°Ð½ÑÐ°ÑÑÐ¾ Ð¿ÑÑ ÐºÐ°ÑÐ´ Ð²Ð° Ð±Ð° ÑÑÐ¼Ð¾ <b>+{ref_bonus:.2f} Ñ.</b> Ð³ÑÐ·Ð°ÑÑ!",
                    build_main_keyboard(r_lang),
                )
        return "ok", 200

    if text.startswith("/reply"):
        if not ADMIN_ID or str(tg_user_id) != ADMIN_ID:
            send_message(chat_id, "â ÐÐ½ ÑÐ°ÑÐ¼Ð¾Ð½ ÑÐ°Ð½Ò³Ð¾ Ð±Ð°ÑÐ¾Ð¸ Ð°Ð´Ð¼Ð¸Ð½ Ð´Ð°ÑÑÑÐ°Ñ Ð°ÑÑ.", main_kb)
            return "ok", 200

        parts = text.split(maxsplit=2)
        if len(parts) < 3 or not parts[1].isdigit():
            send_message(
                chat_id,
                "â ï¸ ÐÑÑÐ¸ÑÐ¾Ð´Ð°Ð¸ Ð´ÑÑÑÑÑ: <code>/reply USER_ID ÐÐ°ÑÐ½Ð¸ Ò·Ð°Ð²Ð¾Ð±</code>",
                main_kb,
            )
            return "ok", 200

        target_uid = int(parts[1])
        reply_text = parts[2]
        t_user = get_user(state, target_uid)
        t_lang = norm_lang(t_user.get("lang", "tg"))
        header = (
            f"ð© <b>ÐÑÐ²ÐµÑ Ð¾Ñ Support ({BOT_BRAND}):</b>\n\n{reply_text}"
            if t_lang == "ru"
            else f"ð© <b>Ò¶Ð°Ð²Ð¾Ð± Ð°Ð· Support ({BOT_BRAND}):</b>\n\n{reply_text}"
        )
        send_message(target_uid, header, build_main_keyboard(t_lang))
        send_message(
            chat_id,
            f"â Ò¶Ð°Ð²Ð¾Ð±Ð¸ ÑÑÐ¼Ð¾ Ð±Ð° ÐºÐ¾ÑÐ±Ð°ÑÐ¸ <code>{target_uid}</code> ÑÐ¸ÑÐ¸ÑÑÐ¾Ð´Ð° ÑÑÐ´.",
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

        if (
            is_new_user
            and not user.get("referred_by")
            and ref_param.isdigit()
            and ref_param != str(tg_user_id)
            and ref_param in state.get("users", {})
        ):
            user["referred_by"] = ref_param
            inviter = get_user(state, int(ref_param))
            inv_lang = norm_lang(inviter.get("lang", "tg"))
            inviter["referrals_count"] = int(inviter.get("referrals_count", 0)) + 1
            if REFERRAL_BONUS_SOMONI > 0:
                inviter["balance"] = round(float(inviter.get("balance", 0.0)) + REFERRAL_BONUS_SOMONI, 2)
                inviter["referral_earned"] = round(float(inviter.get("referral_earned", 0.0)) + REFERRAL_BONUS_SOMONI, 2)
                add_inv_lim = calc_limit_from_amount(REFERRAL_BONUS_SOMONI)
                if add_inv_lim > 0:
                    inviter["limit_total"] = int(inviter.get("limit_total", 0)) + add_inv_lim
            save_state(state)

            if REFERRAL_BONUS_SOMONI > 0:
                if inv_lang == "ru":
                    send_message(
                        int(ref_param),
                        f"ð <b>ÐÐ¾Ð²ÑÐ¹ Ð´ÑÑÐ³ Ð¿ÐµÑÐµÑÑÐ» Ð¿Ð¾ Ð²Ð°ÑÐµÐ¹ ÑÑÑÐ»ÐºÐµ!</b>\n"
                        f"ð¤ ÐÐ¾Ð»ÑÐ·Ð¾Ð²Ð°ÑÐµÐ»Ñ: <b>{first_name or 'ÐÐ¾Ð»ÑÐ·Ð¾Ð²Ð°ÑÐµÐ»Ñ'}</b> (<code>{tg_user_id}</code>)\n"
                        f"ð° ÐÐ°ÑÐµ Ð²Ð¾Ð·Ð½Ð°Ð³ÑÐ°Ð¶Ð´ÐµÐ½Ð¸Ðµ: <b>+{REFERRAL_BONUS_SOMONI:.2f} Ñ.</b>\n"
                        f"ð¥ ÐÑÐµÐ³Ð¾ Ð¿ÑÐ¸Ð³Ð»Ð°ÑÑÐ½Ð½ÑÑ: <b>{inviter['referrals_count']}</b>",
                        build_main_keyboard(inv_lang),
                    )
                else:
                    send_message(
                        int(ref_param),
                        f"ð <b>ÐÓ¯ÑÑÐ¸ Ð½Ð°Ð² Ð±Ð¾ Ð»Ð¸Ð½ÐºÐ¸ ÑÑÐ¼Ð¾ Ð²Ð¾ÑÐ¸Ð´ ÑÑÐ´!</b>\n"
                        f"ð¤ ÐÐ¾ÑÐ±Ð°Ñ: <b>{first_name or 'ÐÐ¾ÑÐ±Ð°Ñ'}</b> (<code>{tg_user_id}</code>)\n"
                        f"ð° ÐÑÐºÐ¾ÑÐ¾ÑÐ¸ ÑÑÐ¼Ð¾: <b>+{REFERRAL_BONUS_SOMONI:.2f} Ñ.</b>\n"
                        f"ð¥ Ò²Ð°Ð¼Ð°Ð³Ó£ Ð´Ð°ÑÐ²Ð°ÑÑÑÐ´Ð°Ð³Ð¾Ð½: <b>{inviter['referrals_count']}</b>",
                        build_main_keyboard(inv_lang),
                    )
        else:
            save_state(state)

        clear_bottom_keyboard(chat_id)
        send_message(
            chat_id,
            LANGUAGE_SELECT_TEXT,
            LANGUAGE_SELECT_KEYBOARD,
        )
        return "ok", 200

    if user.get("step") == "waiting_admin_message":
        if not text and not has_media:
            msg = (
                "â ÐÐ¾Ð¶Ð°Ð»ÑÐ¹ÑÑÐ°, Ð¾ÑÐ¿ÑÐ°Ð²ÑÑÐµ ÑÐµÐºÑÑÐ¾Ð²Ð¾Ðµ ÑÐ¾Ð¾Ð±ÑÐµÐ½Ð¸Ðµ Ð¸Ð»Ð¸ ÑÐ¾ÑÐ¾:"
                if is_ru
                else "â ÐÑÑÑÐ°Ð½ Ð¿Ð°ÑÐ¼Ð¸ Ð¼Ð°ÑÐ½Ó£ Ñ ÑÐ°ÑÐ¼ ÑÐ¸ÑÐ¸ÑÑÐµÐ´:"
            )
            send_message(chat_id, msg, back_kb)
            return "ok", 200

        if ADMIN_ID and ADMIN_ID.isdigit():
            user_tag = f" (@{username})" if username else ""
            header = (
                f"ð§ <b>ÐÑÑÐ¾Ò·Ð¸Ð°Ñ Ð±Ð° Support ({BOT_BRAND})</b>\n"
                f"ð¤ ÐÐ¾ÑÐ±Ð°Ñ: {first_name}{user_tag}\n"
                f"ð ID: <code>{tg_user_id}</code>\n"
                f"ÐÐ°ÑÐ¾Ð¸ Ò·Ð°Ð²Ð¾Ð±: <code>/reply {tg_user_id} Ð¡Ð°Ð»Ð¾Ð¼!</code>"
            )
            if text:
                send_message(int(ADMIN_ID), f"{header}\n\nð¬ <b>ÐÐ°ÑÐ¼:</b>\n{text}", build_main_keyboard("tg"))
            else:
                send_message(int(ADMIN_ID), header, build_main_keyboard("tg"))
                if message_id:
                    forward_message(int(ADMIN_ID), chat_id, message_id)

        user["step"] = None
        save_state(state)
        msg = (
            "â ÐÐ°ÑÐµ Ð¾Ð±ÑÐ°ÑÐµÐ½Ð¸Ðµ Ð¾ÑÐ¿ÑÐ°Ð²Ð»ÐµÐ½Ð¾ Ð² Support! ÐÑ Ð¾ÑÐ²ÐµÑÐ¸Ð¼ Ð²Ð°Ð¼ Ð² Ð±Ð»Ð¸Ð¶Ð°Ð¹ÑÐµÐµ Ð²ÑÐµÐ¼Ñ."
            if is_ru
            else "â ÐÑÑÐ¾Ò·Ð¸Ð°ÑÐ¸ ÑÑÐ¼Ð¾ Ð±Ð° Support ÑÐ¸ÑÐ¸ÑÑÐ¾Ð´Ð° ÑÑÐ´! ÐÐ°Ñ Ð½Ð°Ð·Ð´Ð¸ÐºÑÐ°ÑÐ¸Ð½ ÑÑÑÑÐ°Ñ Ò·Ð°Ð²Ð¾Ð± Ð¼ÐµÐ³Ð¸ÑÐµÐ´."
        )
        send_message(chat_id, msg, main_kb)
        return "ok", 200

    if user.get("step") == "waiting_topup_amount":
        min_amt = int(MIN_TOPUP_AMOUNT) if MIN_TOPUP_AMOUNT.is_integer() else MIN_TOPUP_AMOUNT
        try:
            amount = float(text.replace(",", "."))
        except ValueError:
            msg = (
                f"â ÐÐ²ÐµÐ´Ð¸ÑÐµ ÑÐ¾Ð»ÑÐºÐ¾ ÑÐ¸ÑÐ»Ð¾ (Ð¼Ð¸Ð½Ð¸Ð¼ÑÐ¼ {min_amt}):"
                if is_ru
                else f"â Ð¢Ð°Ð½Ò³Ð¾ ÑÐ°ÒÐ°Ð¼ Ð²Ð¾ÑÐ¸Ð´ ÐºÑÐ½ÐµÐ´ (Ò³Ð°Ð´Ð´Ð¸ Ð°ÒÐ°Ð» {min_amt}):"
            )
            send_message(chat_id, msg, back_kb)
            return "ok", 200

        if amount < MIN_TOPUP_AMOUNT:
            msg = (
                f"â ÐÐ²ÐµÐ´Ð¸ÑÐµ Ð¼Ð¸Ð½Ð¸Ð¼ÑÐ¼ <b>{min_amt}</b> ÑÐ¾Ð¼Ð¾Ð½Ð¸:"
                if is_ru
                else f"â Ò²Ð°Ð´Ð´Ð¸ Ð°ÒÐ°Ð» <b>{min_amt}</b> ÑÐ¾Ð¼Ð¾Ð½Ó£ Ð²Ð¾ÑÐ¸Ð´ ÐºÑÐ½ÐµÐ´:"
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
                f"ð§¾ ÐÑÐ´ÐµÑ: <code>{order_code}</code>\n"
                f"ð° Ð¡ÑÐ¼Ð¼Ð°: <b>{amount:.2f} Ñ.</b> (+<b>{added_lim}</b> Ð»Ð¸Ð¼Ð¸ÑÐ°)\n"
                f"ð¦ {PAYMENT_BANK} (DC Next)\n"
                f"ð¤ ÐÐ¾Ð»ÑÑÐ°ÑÐµÐ»Ñ: {PAYMENT_HOLDER}\n"
                f"ð³ ÐÐ°ÑÑÐ° (Ð½Ð°Ð¶Ð¼Ð¸ÑÐµ, ÑÑÐ¾Ð±Ñ ÑÐºÐ¾Ð¿Ð¸ÑÐ¾Ð²Ð°ÑÑ):\n"
                f"<code>{PAYMENT_CARD}</code>\n\n"
                f"â ï¸ ÐÑÐ¸ Ð¿ÐµÑÐµÐ²Ð¾Ð´Ðµ ÑÐºÐ°Ð¶Ð¸ÑÐµ Ð½Ð¾Ð¼ÐµÑ <b>ÐÑÐ´ÐµÑÐ°</b> (<code>{order_code}</code>) Ð² <b>ÐÐ¾Ð¼Ð¼ÐµÐ½ÑÐ°ÑÐ¸Ð¸</b> Ðº Ð¿Ð»Ð°ÑÐµÐ¶Ñ Ð¸ Ð¾ÑÐ¿ÑÐ°Ð²ÑÑÐµ ÑÐµÐº Ð² ÑÑÐ¾Ñ ÑÐ°Ñ ð¸"
            )
        else:
            caption_text = (
                f"ð§¾ ÐÑÐ´ÐµÑ: <code>{order_code}</code>\n"
                f"ð° ÐÐ°Ð±Ð»Ð°Ò: <b>{amount:.2f} Ñ.</b> (+<b>{added_lim}</b> Ð»Ð¸Ð¼Ð¸Ñ)\n"
                f"ð¦ {PAYMENT_BANK} (DC Next)\n"
                f"ð¤ Ð¡Ð¾Ò³Ð¸Ð±: {PAYMENT_HOLDER}\n"
                f"ð³ ÐÐ¾ÑÑ (Ð±Ð°ÑÐ¾Ð¸ ÐºÐ¾Ð¿Ð¸Ñ Ð¿Ð°ÑÑ ÐºÑÐ½ÐµÐ´):\n"
                f"<code>{PAYMENT_CARD}</code>\n\n"
                f"â ï¸ Ò²Ð°Ð½Ð³Ð¾Ð¼Ð¸ ÑÐ¸ÑÐ¸ÑÑÐ¾Ð´Ð°Ð½Ð¸ Ð¿ÑÐ» ÑÐ°ÒÐ°Ð¼Ð¸ <b>ÐÑÐ´ÐµÑ</b> (<code>{order_code}</code>)-ÑÐ¾ Ð´Ð°Ñ <b>ÐÐ¾Ð¼Ð¼ÐµÐ½ÑÐ°ÑÐ¸Ð¹ / Ð¨Ð°ÑÒ³</b>-Ð¸ ÑÐµÐº Ð½Ð°Ð²Ð¸ÑÐµÐ´ Ð²Ð° ÑÐµÐºÑÐ¾ Ð±Ð° Ò³Ð°Ð¼Ð¸Ð½ ÑÐ°Ñ ÑÐ¸ÑÐ¸ÑÑÐµÐ´ ð¸"
            )
        topup_kb = build_topup_keyboard(lang)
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
                                "text": f"â Ð¢Ð°ÑÐ´Ð¸Ò (+{amount:g} Ñ.)",
                                "callback_data": f"confirm_topup_{tg_user_id}_{amount:g}",
                            },
                            {
                                "text": "â Ð Ð°Ð´ ÐºÐ°ÑÐ´Ð°Ð½",
                                "callback_data": f"reject_topup_{tg_user_id}",
                            },
                        ]
                    ]
                }
                send_message(
                    int(ADMIN_ID),
                    f"ð¥ <b>ÐÐ°ÑÑÐ¾ÑÑÐ¸ Ð¿ÑÑÐºÑÐ½Ð¸Ð¸ Ð±Ð°Ð»Ð°Ð½Ñ</b>\n"
                    f"ð§¾ ÐÑÐ´ÐµÑ: <code>{order_code}</code>\n"
                    f"ð¤ ÐÐ¾ÑÐ±Ð°Ñ: {first_name} (<code>{tg_user_id}</code>)\n"
                    f"ð° ÐÐ°Ð±Ð»Ð°Ò: <b>{amount:.2f} Ñ.</b> (+<b>{added_lim}</b> Ð»Ð¸Ð¼Ð¸Ñ)\n"
                    f"ÐÐ°ÑÐ¾Ð¸ ÑÐ°ÑÐ´Ð¸Ò: <code>/addbal {tg_user_id} {amount:g}</code>",
                    confirm_kb,
                )
                forward_message(int(ADMIN_ID), chat_id, message_id)

            user["step"] = None
            save_state(state)
            msg = (
                f"â <b>ÐÐ°ÑÐ²ÐºÐ° Ð¿ÑÐ¸Ð½ÑÑÐ°!</b>\n"
                f"ð§¾ ÐÐ¾Ð¼ÐµÑ ÐÑÐ´ÐµÑÐ°: <code>{order_code}</code>\n"
                f"â³ Ð§ÐµÑÐµÐ· <b>5 Ð¼Ð¸Ð½ÑÑ</b> ÑÑÐµÐ´ÑÑÐ²Ð° Ð±ÑÐ´ÑÑ Ð·Ð°ÑÐ¸ÑÐ»ÐµÐ½Ñ Ð½Ð° Ð²Ð°Ñ Ð±Ð°Ð»Ð°Ð½Ñ."
                if is_ru
                else f"â <b>ÐÐ°ÑÑÐ¾ÑÑ ÑÐ°Ð±Ñ ÑÑÐ´!</b>\n"
                f"ð§¾ Ð Ð°ÒÐ°Ð¼Ð¸ ÐÑÐ´ÐµÑ: <code>{order_code}</code>\n"
                f"â³ ÐÐ°ÑÐ´ Ð°Ð· <b>5 Ð¼Ð¸Ð½ÑÑ</b> Ð¿ÑÐ» Ð±Ð° Ð±Ð°Ð»Ð°Ð½ÑÐ°ÑÐ¾Ð½ Ð³ÑÐ·Ð°ÑÐ¾Ð½Ð¸Ð´Ð° Ð¼ÐµÑÐ°Ð²Ð°Ð´."
            )
            send_message(chat_id, msg, {"inline_keyboard": []})
            return "ok", 200

        topup_kb = build_topup_keyboard(lang)
        msg = (
            f"ð¸ ÐÐ¾Ð¶Ð°Ð»ÑÐ¹ÑÑÐ°, Ð¾ÑÐ¿ÑÐ°Ð²ÑÑÐµ ÑÐºÑÐ¸Ð½ÑÐ¾Ñ Ð¸Ð»Ð¸ ÑÐµÐº Ð¾Ð± Ð¾Ð¿Ð»Ð°ÑÐµ (Ñ Ð¾ÑÐ´ÐµÑÐ¾Ð¼ <code>{order_code}</code> Ð² ÐºÐ¾Ð¼Ð¼ÐµÐ½ÑÐ°ÑÐ¸Ð¸) Ð² ÑÑÐ¾Ñ ÑÐ°Ñ Ð¸Ð»Ð¸ Ð½Ð°Ð¶Ð¼Ð¸ÑÐµ <b>Â«â Ð¯ Ð¾Ð¿Ð»Ð°ÑÐ¸Ð»Â»</b>:"
            if is_ru
            else f"ð¸ ÐÑÑÑÐ°Ð½ ÑÐºÑÐ¸Ð½ÑÐ¾Ñ Ñ ÑÐµÐºÐ¸ Ð¿Ð°ÑÐ´Ð¾ÑÑÑÐ¾ (Ð±Ð¾ Ð¾ÑÐ´ÐµÑÐ¸ <code>{order_code}</code> Ð´Ð°Ñ ÐºÐ¾Ð¼Ð¼ÐµÐ½ÑÐ°ÑÐ¸Ð¹) Ð±Ð° Ò³Ð°Ð¼Ð¸Ð½ ÑÐ°Ñ ÑÐ¸ÑÐ¸ÑÑÐµÐ´ Ñ <b>Â«â ÐÐ°ÑÐ´Ð¾ÑÑ ÐºÐ°ÑÐ´Ð°Ð¼Â»</b>-ÑÐ¾ Ð¿Ð°ÑÑ ÐºÑÐ½ÐµÐ´:"
        )
        send_message(chat_id, msg, topup_kb)
        return "ok", 200

    if user.get("step") == "waiting_ff_uid":
        if not text.isdigit():
            msg = (
                "â ID Free Fire Ð´Ð¾Ð»Ð¶ÐµÐ½ ÑÐ¾ÑÑÐ¾ÑÑÑ ÑÐ¾Ð»ÑÐºÐ¾ Ð¸Ð· ÑÐ¸ÑÑ. ÐÐ²ÐµÐ´Ð¸ÑÐµ Ð·Ð°Ð½Ð¾Ð²Ð¾:"
                if is_ru
                else "â ID-Ð¸ Free Fire Ð±Ð¾ÑÐ´ ÑÐ°ÒÐ°Ñ ÑÐ°ÒÐ°Ð¼ Ð±Ð¾ÑÐ°Ð´. ÐÑÐ±Ð¾ÑÐ° Ð½Ð°Ð²Ð¸ÑÐµÐ´:"
            )
            send_message(chat_id, msg, back_kb)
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
