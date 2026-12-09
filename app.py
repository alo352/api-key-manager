import json
import math
import os
import requests
from flask import Flask, request

app = Flask(__name__)

# Маълумоти ҳассос аз Environment Variables-и Vercel гирифта мешаванд
BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}" if BOT_TOKEN else ""

MASTER_API_URL = os.environ.get("MASTER_API_URL", "https://api.freefirelike.com/like").strip()
MASTER_API_KEY = os.environ.get("MASTER_API_KEY", "").strip()

# Лимити умумии бастаи реселлер
RESELLER_MAX_REQUESTS = int(os.environ.get("RESELLER_MAX_REQUESTS", "1"))

# Нархи 100 лайк (1 лимит) дар боти реселлер (сомонӣ)
PRICE_PER_100_LIKES = float(os.environ.get("PRICE_PER_100_LIKES", "1.5"))

# Танзимоти админ, реквизитҳои пуркунии баланс ва матни қонунҳо
ADMIN_ID = os.environ.get("ADMIN_ID", "").strip()
MIN_TOPUP_AMOUNT = float(os.environ.get("MIN_TOPUP_AMOUNT", "10"))
PAYMENT_BANK = os.environ.get("PAYMENT_BANK", "Душанбе Сити").strip()
PAYMENT_HOLDER = os.environ.get("PAYMENT_HOLDER", "Соҳиби корт").strip()
PAYMENT_CARD = os.environ.get("PAYMENT_CARD", "9762000239541922").strip()

DEFAULT_RULES_TEXT = (
    "📜 <b>Қонунҳо ва шартҳои истифодаи бот:</b>\n\n"
    "1. <b>Маҳдудияти 24 соат:</b> Барои ҳар як ID-и Free Fire танҳо дар <b>24 соат як бор</b> лайк зада мешавад. Ин қоидаро пешакӣ ба назар гиред.\n"
    "2. <b>ID-и Free Fire-ро бодиққат нависед.</b> Барои хато ворид кардани ID масъулият ба дӯши корбар аст.\n"
    "3. <b>Ҳадди ақали фармоиш</b> дар бахши лайк камаш 100–200 лайк мувофиқи бастаҳо мебошад.\n"
    "4. <b>Пуркунии баланс:</b> ҳадди ақал аз маблағи муқарраршуда оғоз мешавад ва пас аз пардохт чек/скриншотро фиристед.\n"
    "5. <b>Маблағи сарфшуда ё пардохтшуда</b> барои фармоишҳои иҷрошуда баргардонида намешавад.\n"
    "6. <b>Спаму сӯиистифода:</b> фиристодани дархостҳои бефосила ё кӯшиши фиреб боиси маҳдуд шудани дастрасӣ мегардад."
)
RULES_TEXT = os.environ.get("RULES_TEXT", DEFAULT_RULES_TEXT).strip()

# Танзимоти Upstash Redis барои нигоҳдории доимии баланс ва лимит пас аз Redeploy
UPSTASH_REDIS_REST_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
UPSTASH_REDIS_REST_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "").strip()
REDIS_STATE_KEY = os.environ.get("REDIS_STATE_KEY", "auto_like_tj_state").strip()

STATE_FILE = os.environ.get("STATE_FILE", "/tmp/auto_like_tj_state.json")

REMOVE_KEYBOARD = {
    "remove_keyboard": True,
}

MAIN_INLINE_KEYBOARD = {
    "inline_keyboard": [
        [
            {"text": "❤️ Лайки FF", "callback_data": "menu_ff_likes"},
            {"text": "⭐ Stars", "callback_data": "menu_stars"},
        ],
        [
            {"text": "💎 Premium", "callback_data": "menu_premium"},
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
            {"text": "🆘 Админ", "callback_data": "menu_admin"},
        ],
    ]
}

LIKE_MENU_INLINE_KEYBOARD = {
    "inline_keyboard": [
        [{"text": "❤️ 200 лайк — 3 с.", "callback_data": "pack_200"}],
        [{"text": "📅 Ҳафтаина 1400 лайк — 23 с.", "callback_data": "pack_1400"}],
        [{"text": "✍️ Миқдори дилхоҳ", "callback_data": "pack_custom"}],
        [{"text": "⬅️ Бозгашт", "callback_data": "back_main"}],
    ]
}

TOPUP_CONFIRM_INLINE_KEYBOARD = {
    "inline_keyboard": [
        [{"text": "✅ Пардохт кардам", "callback_data": "topup_paid"}],
        [{"text": "⬅️ Бозгашт", "callback_data": "back_main"}],
    ]
}

BACK_ONLY_INLINE_KEYBOARD = {
    "inline_keyboard": [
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


def _load_file_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return {"reseller_used": 0, "users": {}}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return {
                "reseller_used": int(data.get("reseller_used", 0)),
                "users": data.get("users", {}),
            }
    except Exception:
        return {"reseller_used": 0, "users": {}}


def _save_file_state(state: dict) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)


def load_state() -> dict:
    if _redis_enabled():
        try:
            raw = _redis_get(REDIS_STATE_KEY)
            if raw:
                data = json.loads(raw) if isinstance(raw, str) else raw
                if isinstance(data, dict):
                    return {
                        "reseller_used": int(data.get("reseller_used", 0)),
                        "users": data.get("users", {}),
                    }
            return {"reseller_used": 0, "users": {}}
        except Exception:
            return _load_file_state()
    return _load_file_state()


def save_state(state: dict) -> None:
    payload = {
        "reseller_used": int(state.get("reseller_used", 0)),
        "users": state.get("users", {}),
    }
    if _redis_enabled():
        try:
            _redis_set(REDIS_STATE_KEY, json.dumps(payload, ensure_ascii=False))
            return
        except Exception:
            pass
    _save_file_state(payload)


def get_user(state: dict, tg_user_id: int) -> dict:
    uid_key = str(tg_user_id)
    if uid_key not in state["users"]:
        state["users"][uid_key] = {
            "balance": 10.0,
            "step": None,
            "pending_likes": 0,
            "pending_price": 0.0,
            "pending_reqs": 0,
            "pending_topup": 0.0,
        }
    return state["users"][uid_key]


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


def answer_callback(callback_query_id: str) -> None:
    if not TG_API or not callback_query_id:
        return
    try:
        requests.post(
            f"{TG_API}/answerCallbackQuery",
            json={"callback_query_id": callback_query_id},
            timeout=10,
        )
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


def call_master_api(ff_uid: str) -> dict:
    if not MASTER_API_URL or not MASTER_API_KEY:
        return {"error": "Missing API configuration"}
    try:
        resp = requests.get(
            MASTER_API_URL,
            params={"key": MASTER_API_KEY, "uid": ff_uid},
            timeout=25,
        )
        return resp.json()
    except Exception as e:
        return {"error": str(e)}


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

    reseller_remaining = max(0, RESELLER_MAX_REQUESTS - int(state["reseller_used"]))
    if reseller_remaining <= 0:
        user["step"] = None
        save_state(state)
        send_message(
            chat_id,
            "⛔ Лимити умумии бастаи реселлер тамом шуд. Лайк равон карда намешавад.",
            MAIN_INLINE_KEYBOARD,
        )
        return

    if reseller_remaining < needed_reqs:
        user["step"] = None
        save_state(state)
        send_message(
            chat_id,
            f"⚠️ Барои ин фармоиш <b>{needed_reqs}</b> дархост (лимит) лозим аст, аммо танҳо <b>{reseller_remaining}</b> лимит боқӣ мондааст.",
            MAIN_INLINE_KEYBOARD,
        )
        return

    balance = float(user.get("balance", 0.0))
    if balance < price:
        user["step"] = None
        save_state(state)
        send_message(
            chat_id,
            f"❌ Дар баланси шумо маблағ кофӣ нест.\n"
            f"Лозим: <b>{price:.1f} с.</b> | Баланси шумо: <b>{balance:.1f} с.</b>",
            MAIN_INLINE_KEYBOARD,
        )
        return

    success_reqs = 0
    total_likes_given = 0

    for _ in range(needed_reqs):
        api_res = call_master_api(ff_uid)
        if isinstance(api_res, dict) and "error" not in api_res:
            success_reqs += 1
            try:
                total_likes_given += int(api_res.get("LikesGivenByAPI", 0))
            except Exception:
                pass

    if success_reqs > 0:
        state["reseller_used"] = int(state["reseller_used"]) + success_reqs
        actual_price = round((price / needed_reqs) * success_reqs, 2)
        user["balance"] = round(max(0.0, balance - actual_price), 2)
        user["step"] = None
        save_state(state)

        new_rem = max(0, RESELLER_MAX_REQUESTS - int(state["reseller_used"]))
        send_message(
            chat_id,
            f"✅ <b>Фармоиш иҷро шуд!</b>\n"
            f"🆔 ID: <code>{ff_uid}</code>\n"
            f"❤️ Лайк: <b>{likes}</b> (аз API: <b>{total_likes_given}</b>)\n"
            f"💸 Сарф шуд: <b>{actual_price:.1f} с.</b> | Баланс: <b>{user['balance']:.1f} с.</b>\n"
            f"📊 Лимити боқимондаи реселлер: <b>{new_rem}</b> / {RESELLER_MAX_REQUESTS}",
            MAIN_INLINE_KEYBOARD,
        )
    else:
        user["step"] = None
        save_state(state)
        send_message(
            chat_id,
            "❌ Ҳангоми муроҷиат ба сервер хатогӣ рух дод. Баланс ва лимит кам нашуданд.",
            MAIN_INLINE_KEYBOARD,
        )


@app.route("/", methods=["GET"])
def home():
    return "Reseller bot webhook is active."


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

        answer_callback(cq_id)

        state = load_state()
        user = get_user(state, tg_user_id)

        if data == "back_main":
            user["step"] = None
            save_state(state)
            send_message(chat_id, "Интихоб кунед:", MAIN_INLINE_KEYBOARD)
            return "ok", 200

        if data == "menu_rules":
            user["step"] = None
            save_state(state)
            send_message(chat_id, RULES_TEXT, MAIN_INLINE_KEYBOARD)
            return "ok", 200

        if data == "menu_topup":
            user["step"] = "waiting_topup_amount"
            save_state(state)
            min_amt = int(MIN_TOPUP_AMOUNT) if MIN_TOPUP_AMOUNT.is_integer() else MIN_TOPUP_AMOUNT
            send_message(
                chat_id,
                f"Чанд сомонӣ пур мекунед?\n(ҳадди ақал {min_amt})",
                BACK_ONLY_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data == "topup_paid":
            amount = float(user.get("pending_topup", MIN_TOPUP_AMOUNT))
            if ADMIN_ID and ADMIN_ID.isdigit():
                send_message(
                    int(ADMIN_ID),
                    f"📥 <b>Дархости пуркунии баланс (бе расм)</b>\n"
                    f"👤 Корбар: {first_name} (<code>{tg_user_id}</code>)\n"
                    f"💰 Маблағ: <b>{amount:.1f} с.</b>\n"
                    f"Барои тасдиқ фиристед: <code>/addbal {tg_user_id} {amount:g}</code>",
                    MAIN_INLINE_KEYBOARD,
                )
            user["step"] = None
            save_state(state)
            send_message(
                chat_id,
                f"✅ Тасдиқ шуд! Агар чек нафиристода бошед, скриншот ё чекро партоед.\n"
                f"🆔 ID-и шумо: <code>{tg_user_id}</code>",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data == "menu_ff_likes":
            user["step"] = "choosing_pack"
            save_state(state)
            send_message(
                chat_id,
                "• Лимит: камаш 200 лайк дар як фармоиш.\n"
                "• ID-ро бодиққат нависед.\n"
                "Барои хато ё риоя накардани қонунҳо мо ҷавобгар нестем.\n\n"
                "Бастаро интихоб кунед:",
                LIKE_MENU_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data == "pack_200":
            user["step"] = "waiting_ff_uid"
            user["pending_likes"] = 200
            user["pending_price"] = 3.0
            user["pending_reqs"] = 2
            save_state(state)
            send_message(chat_id, "🆔 ID-и Free Fire-ро нависед:", BACK_ONLY_INLINE_KEYBOARD)
            return "ok", 200

        if data == "pack_1400":
            user["step"] = "waiting_ff_uid"
            user["pending_likes"] = 1400
            user["pending_price"] = 23.0
            user["pending_reqs"] = 14
            save_state(state)
            send_message(chat_id, "🆔 ID-и Free Fire-ро нависед:", BACK_ONLY_INLINE_KEYBOARD)
            return "ok", 200

        if data == "pack_custom":
            user["step"] = "waiting_custom_likes"
            save_state(state)
            send_message(
                chat_id,
                f"✍️ Миқдори лайкро нависед (масалан <code>200</code>, <code>300</code>, <code>500</code>):\n"
                f"Нарх: <b>{PRICE_PER_100_LIKES:.1f} с.</b> барои ҳар 100 лайк (1 лимит).",
                BACK_ONLY_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data == "menu_balance":
            rem = max(0, RESELLER_MAX_REQUESTS - int(state["reseller_used"]))
            send_message(
                chat_id,
                f"💳 Баланси шумо: <b>{float(user.get('balance', 0.0)):.1f} с.</b>\n"
                f"📊 Лимити боқимондаи бастаи реселлер: <b>{rem}</b> / {RESELLER_MAX_REQUESTS}",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data == "menu_profile":
            send_message(
                chat_id,
                f"👤 Профили шумо:\n"
                f"🆔 ID: <code>{tg_user_id}</code>\n"
                f"💳 Баланс: <b>{float(user.get('balance', 0.0)):.1f} с.</b>",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        if data in {"menu_stars", "menu_premium", "menu_referral", "menu_admin"}:
            titles = {
                "menu_stars": "⭐ Stars",
                "menu_premium": "💎 Premium",
                "menu_referral": "👥 Реферал",
                "menu_admin": "🆘 Админ",
            }
            send_message(chat_id, f"ℹ️ Бахши <b>{titles[data]}</b> фаъол аст.", MAIN_INLINE_KEYBOARD)
            return "ok", 200

        return "ok", 200

    message = update.get("message") or update.get("edited_message")
    if not message:
        return "ok", 200

    chat_id = message["chat"]["id"]
    tg_user_id = message.get("from", {}).get("id", chat_id)
    first_name = message.get("from", {}).get("first_name", "корбар")
    message_id = message.get("message_id")
    text = (message.get("text") or "").strip()
    has_media = bool(message.get("photo") or message.get("document"))

    state = load_state()
    user = get_user(state, tg_user_id)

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
        target_user["balance"] = new_bal
        save_state(state)

        send_message(
            chat_id,
            f"✅ Баланси корбари <code>{target_uid}</code> <b>+{amount:.1f} с.</b> зиёд шуд.\n"
            f"💳 Баланси нав: <b>{new_bal:.1f} с.</b>",
            MAIN_INLINE_KEYBOARD,
        )
        send_message(
            int(target_uid),
            f"💰 Баланси шумо <b>+{amount:.1f} с.</b> пур карда шуд!\n"
            f"💳 Баланси кунунӣ: <b>{new_bal:.1f} с.</b>",
            MAIN_INLINE_KEYBOARD,
        )
        return "ok", 200

    if text == "/start":
        user["step"] = None
        save_state(state)
        clear_bottom_keyboard(chat_id)
        send_message(
            chat_id,
            f"👋 Хуш омадед, {first_name}, ба боти <b>AUTO Like TJ</b>! ✨\n\n"
            f"🆔 ID-и шумо: <code>{tg_user_id}</code>\n\n"
            f"⚡️ Лайкҳои Free Fire ва хизматҳои Telegram\n"
            f"💳 Пардохти осон\n\n"
            f"Интихоб кунед:",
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

        user["pending_topup"] = round(amount, 2)
        user["step"] = "waiting_topup_receipt"
        save_state(state)

        send_message(
            chat_id,
            f"💰 Маблағ: <b>{amount:.1f} с.</b>\n"
            f"🏦 {PAYMENT_BANK}\n"
            f"👤 Соҳиб: {PAYMENT_HOLDER}\n"
            f"💳 Корт (барои копия пахш кунед):\n"
            f"<code>{PAYMENT_CARD}</code>\n\n"
            f"⚠️ Агар тугмаи пардохт худаш ба барнома набарад, рақами корт-ро копия кунед, барномаи бонкро кушоед, пардохт кунед ва чекро ба ҳамин бот партоед 📸",
            TOPUP_CONFIRM_INLINE_KEYBOARD,
        )
        return "ok", 200

    if user.get("step") == "waiting_topup_receipt":
        amount = float(user.get("pending_topup", MIN_TOPUP_AMOUNT))
        if has_media and message_id:
            if ADMIN_ID and ADMIN_ID.isdigit():
                send_message(
                    int(ADMIN_ID),
                    f"📥 <b>Дархости пуркунии баланс</b>\n"
                    f"👤 Корбар: {first_name} (<code>{tg_user_id}</code>)\n"
                    f"💰 Маблағ: <b>{amount:.1f} с.</b>\n"
                    f"Барои тасдиқ фиристед: <code>/addbal {tg_user_id} {amount:g}</code>",
                    MAIN_INLINE_KEYBOARD,
                )
                forward_message(int(ADMIN_ID), chat_id, message_id)

            user["step"] = None
            save_state(state)
            send_message(
                chat_id,
                f"✅ Чек қабул шуд! Дархости пуркунии <b>{amount:.1f} с.</b> ба админ фиристода шуд.\n"
                f"🆔 ID-и шумо: <code>{tg_user_id}</code>",
                MAIN_INLINE_KEYBOARD,
            )
            return "ok", 200

        send_message(
            chat_id,
            "📸 Лутфан расм/чеки пардохтро ба ҳамин бот партоед ё <b>«✅ Пардохт кардам»</b>-ро пахш кунед:",
            TOPUP_CONFIRM_INLINE_KEYBOARD,
        )
        return "ok", 200

    if user.get("step") == "waiting_custom_likes":
        if not text.isdigit():
            send_message(chat_id, "❌ Танҳо рақам ворид кунед (масалан <code>200</code>):", BACK_ONLY_INLINE_KEYBOARD)
            return "ok", 200

        likes = int(text)
        if likes < 100:
            send_message(chat_id, "❌ Ҳадди ақал <code>100</code> лайк ворид кунед:", BACK_ONLY_INLINE_KEYBOARD)
            return "ok", 200

        needed_reqs = math.ceil(likes / 100)
        calc_price = round(needed_reqs * PRICE_PER_100_LIKES, 2)

        user["step"] = "waiting_ff_uid"
        user["pending_likes"] = likes
        user["pending_price"] = calc_price
        user["pending_reqs"] = needed_reqs
        save_state(state)

        send_message(
            chat_id,
            f"📦 <b>{likes}</b> лайк (<b>{needed_reqs}</b> лимит, нарх: <b>{calc_price:.1f} с.</b>)\n"
            f"🆔 ID-и Free Fire-ро нависед:",
            BACK_ONLY_INLINE_KEYBOARD,
        )
        return "ok", 200

    if user.get("step") == "waiting_ff_uid":
        if not text.isdigit():
            send_message(chat_id, "❌ ID-и Free Fire бояд фақат рақам бошад. Дубора нависед:", BACK_ONLY_INLINE_KEYBOARD)
            return "ok", 200

        ff_uid = text
        likes = int(user.get("pending_likes", 200))
        price = float(user.get("pending_price", 3.0))
        needed_reqs = int(user.get("pending_reqs", 2))

        execute_like_order(chat_id, tg_user_id, ff_uid, likes, price, needed_reqs)
        return "ok", 200

    return "ok", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
