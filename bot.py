import os
import sys
import time
import json
import threading
import importlib
import telebot
from telebot.types import Message

# ================= CONFIG =================
BOT_TOKEN = "9110173485:AAGFKNJeVxKYbhP6cpXPbThoZBKZRtQTWDE"

# ADMIN IDs — palitan ng Telegram user ID mo (mula sa @userinfobot)
ADMIN_IDS = [
    7266947118,  # <-- PALITAN ITO NG USER ID MO
]

USERS_FILE = "bot_users.json"
ADMINS_FILE = "bot_admins.json"
STATS_FILE = "bot_stats.json"
BANNED_FILE = "bot_banned.json"
COOKIE_FILE = "fresh_cookie.txt"
MAINTENANCE = False
# ==========================================

bot = telebot.TeleBot(BOT_TOKEN)
_processing = {}
_lock = threading.Lock()

# ---------- Storage Helpers ----------
def _load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return default

def _save_json(path, data):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

def load_admins():
    global ADMIN_IDS
    saved = _load_json(ADMINS_FILE, [])
    merged = list(dict.fromkeys([int(x) for x in ADMIN_IDS + saved if str(x).isdigit()]))
    ADMIN_IDS = merged
    return ADMIN_IDS

def save_admins():
    _save_json(ADMINS_FILE, ADMIN_IDS)

def is_admin(user_id: int) -> bool:
    return int(user_id) in [int(x) for x in ADMIN_IDS]

def register_user(message: Message):
    users = _load_json(USERS_FILE, {})
    uid = str(message.from_user.id)
    if uid not in users:
        users[uid] = {
            "username": message.from_user.username or "",
            "first_name": message.from_user.first_name or "",
            "joined": int(time.time()),
        }
        _save_json(USERS_FILE, users)

def bump_stat(key: str):
    stats = _load_json(STATS_FILE, {"checks": 0, "bans_found": 0, "temp_bans": 0, "perm_bans": 0, "cookie_uploads": 0})
    stats[key] = int(stats.get(key, 0)) + 1
    _save_json(STATS_FILE, stats)

def get_stats():
    return _load_json(STATS_FILE, {"checks": 0, "bans_found": 0, "temp_bans": 0, "perm_bans": 0, "cookie_uploads": 0})

def is_banned_user(user_id: int) -> bool:
    banned = _load_json(BANNED_FILE, [])
    return int(user_id) in [int(x) for x in banned]

# ---------- Cookie Helpers ----------
def reload_cookies_in_aeri():
    """I-reload ang cookies sa aeri.py para accurate ang check."""
    try:
        import aeri
        if hasattr(aeri, '_load_session_pool'):
            aeri._load_session_pool()
        if hasattr(aeri, '_load_datadome_seeds'):
            aeri._load_datadome_seeds()
        # Reload CookieManager kung may global instance
        if hasattr(aeri, 'cookie_manager') and hasattr(aeri.cookie_manager, 'load_initial_cookies'):
            aeri.cookie_manager.load_initial_cookies()
        return True
    except Exception:
        return False

def save_fresh_cookies(cookie_text: str) -> int:
    """I-save ang fresh_cookie.txt at i-reload sa aeri.py."""
    lines = [l.strip() for l in cookie_text.splitlines() if l.strip() and not l.strip().startswith('#')]
    with open(COOKIE_FILE, 'w', encoding='utf-8') as f:
        for l in lines:
            f.write(l + '\n')
    reload_cookies_in_aeri()
    return len(lines)

# ---------- Ban Formatter ----------
def format_ban_status(account_data: dict) -> str:
    if not account_data.get('is_banned'):
        return "✅ NOT BANNED"
    reason = str(account_data.get('ban_reason') or 'Banned').strip()
    ban_until = str(account_data.get('ban_until') or 'N/A').strip()
    is_perm = bool(account_data.get('ban_is_perm', False))
    if is_perm or ban_until in ('PERMANENT', '10Y', '10Y / Perm'):
        if ban_until and ban_until not in ('N/A', 'PERMANENT'):
            return f"🚫 BANNED (10Y / Perm) — Until: {ban_until}"
        return f"🚫 BANNED (PERMANENT) — {reason}"
    if ban_until and ban_until != 'N/A':
        return f"🚫 BANNED (Temp) — Unban: {ban_until}"
    return f"🚫 BANNED — {reason}"

# ---------- Checker Core ----------
def check_single_account(account: str, password: str) -> dict:
    import aeri
    importlib.reload(aeri)
    reload_cookies_in_aeri()

    session = aeri._make_session()
    try:
        details, error_reason = aeri.get_account_details(session, account, password)

        try:
            codm_result = aeri.check_codm_account(session, account, password)
            if len(codm_result) == 3:
                has_codm, codm_info, codm_error = codm_result
            else:
                has_codm, codm_info = codm_result
                codm_error = ''
        except Exception as e:
            has_codm, codm_info, codm_error = False, {}, str(e)

        account_data = {
            'account': account,
            'password': password,
            'is_error': details is None,
            'error_reason': error_reason or codm_error or '',
            'is_clean': False,
            'has_codm': has_codm,
            'is_banned': False,
            'ban_reason': '',
            'ban_until': 'N/A',
            'ban_until_date': 'N/A',
            'ban_is_perm': False,
            'ban_code': '',
        }

        if details:
            try:
                parsed = aeri.parse_account_details({'user_info': details})
                account_data.update(parsed)
            except Exception:
                account_data['is_clean'] = details.get('is_clean', False)

        if has_codm and codm_info:
            account_data['codm_level'] = codm_info.get('codm_level', 0) or codm_info.get('level', 0) or 0
            account_data['codm_region'] = codm_info.get('region', 'N/A')
            account_data['codm_nickname'] = codm_info.get('codm_nickname', 'N/A')
            account_data['codm_uid'] = codm_info.get('uid', 'N/A')
            account_data['open_id'] = codm_info.get('open_id', 'N/A')

        ban_text = ' '.join(str(x) for x in [
            error_reason, codm_error,
            account_data.get('error_reason', ''),
            codm_info.get('error', '') if isinstance(codm_info, dict) else '',
        ] if x)
        ban_info = aeri._extract_codm_ban(ban_text)
        if ban_info:
            account_data['is_banned'] = True
            account_data['ban_reason'] = ban_info['ban_reason']
            account_data['ban_until'] = ban_info['ban_until']
            account_data['ban_until_date'] = ban_info['ban_until_date']
            account_data['ban_is_perm'] = ban_info['is_perm']
            account_data['ban_code'] = ban_info['ban_code']
            account_data['is_clean'] = False

        return account_data
    finally:
        try:
            session.close()
        except Exception:
            pass

# ---------- Access Control ----------
def is_allowed(message: Message) -> bool:
    uid = message.from_user.id
    users = _load_json(USERS_FILE, {})
    if str(uid) in users:
        return True
    register_user(message)
    return True

# ---------- Commands ----------
@bot.message_handler(commands=['start', 'help'])
def cmd_start(message: Message):
    if is_banned_user(message.from_user.id):
        bot.reply_to(message, "🚫 You are banned from using this bot.")
        return
    register_user(message)
    admin_txt = "\n👑 Admin commands: /admin" if is_admin(message.from_user.id) else ""
    cookie_count = 0
    if os.path.exists(COOKIE_FILE):
        try:
            with open(COOKIE_FILE, 'r', encoding='utf-8', errors='ignore') as f:
                cookie_count = len([l for l in f if l.strip()])
        except Exception:
            pass
    bot.reply_to(message, (
        "🤖 *CODM Account Checker Bot*\n\n"
        "📌 *Gamit:*\n"
        "`/check email:password`\n"
        "o i-send ang `.txt` combo file.\n\n"
        "🍪 *Cookies:*\n"
        f"• `{cookie_count}` fresh cookies loaded\n"
        "• Admin: `/uploadcookie` (send `fresh_cookie.txt`)\n\n"
        "🔍 *Ban Detection:*\n"
        "• Temp Ban\n"
        "• Perm Ban / 10Y\n"
        "• Error 15035\n\n"
        f"👤 Users: {len(_load_json(USERS_FILE, {}))}"
        f"{admin_txt}"
    ), parse_mode='Markdown')

@bot.message_handler(commands=['check'])
def cmd_check(message: Message):
    if is_banned_user(message.from_user.id):
        bot.reply_to(message, "🚫 You are banned from using this bot.")
        return
    if not is_allowed(message):
        return
    if MAINTENANCE and not is_admin(message.from_user.id):
        bot.reply_to(message, "🛠️ Bot is under maintenance. Try again later.")
        return

    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or ':' not in parts[1]:
        bot.reply_to(message, "❌ Format: `/check email:password`", parse_mode='Markdown')
        return
    combo = parts[1].strip()
    account, password = combo.split(':', 1)
    account, password = account.strip(), password.strip()

    msg = bot.reply_to(message, f"🔍 Checking `{account}`...", parse_mode='Markdown')
    try:
        result = check_single_account(account, password)
        bump_stat("checks")
        if result.get('is_banned'):
            bump_stat("bans_found")
            if result.get('ban_is_perm'):
                bump_stat("perm_bans")
            else:
                bump_stat("temp_bans")

        ban_txt = format_ban_status(result)
        clean_txt = "✅ Clean" if result.get('is_clean') else "⚠️ NOT CLEAN"
        lvl = result.get('codm_level', 0)
        region = result.get('codm_region', 'N/A')
        ign = result.get('codm_nickname', 'N/A')
        reply = (
            f"📋 *Result*\n"
            f"Account: `{account}`\n"
            f"Account Status: {clean_txt}\n"
            f"Ban Status: {ban_txt}\n"
            f"CODM: {'✅ Yes' if result.get('has_codm') else '❌ No'}\n"
            f"Level: {lvl}\n"
            f"Region: {region}\n"
            f"IGN: {ign}\n"
        )
        if result.get('ban_reason'):
            reply += f"Reason: {result['ban_reason']}\n"
        bot.edit_message_text(reply, message.chat.id, msg.message_id, parse_mode='Markdown')
    except Exception as e:
        bot.edit_message_text(f"❌ Error: `{e}`", message.chat.id, msg.message_id, parse_mode='Markdown')

# ---------- Document Handler (Combo + Cookie Upload) ----------
@bot.message_handler(content_types=['document'])
def handle_document(message: Message):
    if is_banned_user(message.from_user.id):
        return
    try:
        file_info = bot.get_file(message.document.file_id)
        downloaded = bot.download_file(file_info.file_path)
        text = downloaded.decode('utf-8', errors='ignore')
        filename = (message.document.file_name or '').lower()

        # Admin upload fresh_cookie.txt
        if 'cookie' in filename or message.caption and '/uploadcookie' in message.caption:
            if not is_admin(message.from_user.id):
                bot.reply_to(message, "⛔ Admin only para mag-upload ng cookies.")
                return
            count = save_fresh_cookies(text)
            bump_stat("cookie_uploads")
            bot.reply_to(message, f"✅ Saved `{count}` fresh cookies at nireload sa `aeri.py`!\n\n📄 File: `{COOKIE_FILE}`", parse_mode='Markdown')
            return

        if MAINTENANCE and not is_admin(message.from_user.id):
            bot.reply_to(message, "🛠️ Bot is under maintenance.")
            return

        lines = [l.strip() for l in text.splitlines() if ':' in l]
        if not lines:
            bot.reply_to(message, "❌ Walang valid `email:password` sa file.")
            return
        bot.reply_to(message, f"📥 Processing {len(lines)} accounts...")
        results = []
        for idx, line in enumerate(lines[:50], 1):
            acc, pwd = line.split(':', 1)
            res = check_single_account(acc.strip(), pwd.strip())
            bump_stat("checks")
            if res.get('is_banned'):
                bump_stat("bans_found")
                if res.get('ban_is_perm'):
                    bump_stat("perm_bans")
                else:
                    bump_stat("temp_bans")
            ban_txt = format_ban_status(res)
            clean_txt = "✅ Clean" if res.get('is_clean') else "⚠️ NOT CLEAN"
            results.append(f"{idx}. `{acc.strip()}` → {clean_txt} | {ban_txt}")
        reply = "*📊 Batch Results (first 50)*\n\n" + "\n".join(results)
        bot.reply_to(message, reply, parse_mode='Markdown')
    except Exception as e:
        bot.reply_to(message, f"❌ Error: {e}")

# ---------- Admin Commands ----------
@bot.message_handler(commands=['admin'])
def cmd_admin(message: Message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ Admin only.")
        return
    users = _load_json(USERS_FILE, {})
    banned = _load_json(BANNED_FILE, [])
    stats = get_stats()
    cookie_count = 0
    if os.path.exists(COOKIE_FILE):
        try:
            with open(COOKIE_FILE, 'r', encoding='utf-8', errors='ignore') as f:
                cookie_count = len([l for l in f if l.strip()])
        except Exception:
            pass
    txt = (
        "👑 *ADMIN PANEL*\n\n"
        f"👥 Users: `{len(users)}`\n"
        f"🚫 Banned users: `{len(banned)}`\n"
        f"👑 Admins: `{len(ADMIN_IDS)}`\n"
        f"🍪 Fresh cookies: `{cookie_count}`\n"
        f"🛠️ Maintenance: `{'ON' if MAINTENANCE else 'OFF'}`\n\n"
        f"📊 *Stats:*\n"
        f"• Checks: `{stats.get('checks', 0)}`\n"
        f"• Bans found: `{stats.get('bans_found', 0)}`\n"
        f"• Temp bans: `{stats.get('temp_bans', 0)}`\n"
        f"• Perm bans: `{stats.get('perm_bans', 0)}`\n"
        f"• Cookie uploads: `{stats.get('cookie_uploads', 0)}`\n\n"
        "*Admin Commands:*\n"
        "`/addadmin <user_id>`\n"
        "`/deladmin <user_id>`\n"
        "`/admins`\n"
        "`/stats`\n"
        "`/broadcast <message>`\n"
        "`/maintenance on|off`\n"
        "`/banuser <user_id>`\n"
        "`/unbanuser <user_id>`\n"
        "`/users`\n"
        "`/uploadcookie` (send `fresh_cookie.txt`)\n"
        "`/cookies` (view cookie count)"
    )
    bot.reply_to(message, txt, parse_mode='Markdown')

@bot.message_handler(commands=['uploadcookie'])
def cmd_uploadcookie(message: Message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ Admin only.")
        return
    bot.reply_to(message, (
        "🍪 *Upload Fresh Cookies*\n\n"
        "I-send ang `fresh_cookie.txt` file (document) na may cookies bawat linya.\n"
        "Awtomatikong mase-save sa `fresh_cookie.txt` at nire-reload sa `aeri.py`.\n\n"
        "Pwede rin i-send as text: `/setcookie datadome=...`"
    ), parse_mode='Markdown')

@bot.message_handler(commands=['setcookie'])
def cmd_setcookie(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, "❌ Usage: `/setcookie <cookie_line>`", parse_mode='Markdown')
        return
    cookie_text = parts[1].strip()
    count = save_fresh_cookies(cookie_text)
    bump_stat("cookie_uploads")
    bot.reply_to(message, f"✅ Saved `{count}` fresh cookie(s) at nireload sa `aeri.py`!", parse_mode='Markdown')

@bot.message_handler(commands=['cookies'])
def cmd_cookies(message: Message):
    if not is_admin(message.from_user.id):
        return
    count = 0
    sample = []
    if os.path.exists(COOKIE_FILE):
        try:
            with open(COOKIE_FILE, 'r', encoding='utf-8', errors='ignore') as f:
                lines = [l.strip() for l in f if l.strip()]
                count = len(lines)
                sample = lines[:3]
        except Exception:
            pass
    txt = f"🍪 *Fresh Cookies:* `{count}`\n\n"
    if sample:
        txt += "*Sample:*\n" + "\n".join(f"• `{s[:40]}...`" for s in sample)
    bot.reply_to(message, txt, parse_mode='Markdown')

@bot.message_handler(commands=['addadmin'])
def cmd_addadmin(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "❌ Usage: `/addadmin <user_id>`", parse_mode='Markdown')
        return
    uid = int(parts[1])
    if uid not in ADMIN_IDS:
        ADMIN_IDS.append(uid)
        save_admins()
        bot.reply_to(message, f"✅ Added admin: `{uid}`", parse_mode='Markdown')
    else:
        bot.reply_to(message, f"ℹ️ Already admin: `{uid}`", parse_mode='Markdown')

@bot.message_handler(commands=['deladmin'])
def cmd_deladmin(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "❌ Usage: `/deladmin <user_id>`", parse_mode='Markdown')
        return
    uid = int(parts[1])
    if uid in ADMIN_IDS:
        if len(ADMIN_IDS) == 1:
            bot.reply_to(message, "❌ Cannot remove the last admin.")
            return
        ADMIN_IDS.remove(uid)
        save_admins()
        bot.reply_to(message, f"✅ Removed admin: `{uid}`", parse_mode='Markdown')
    else:
        bot.reply_to(message, f"ℹ️ Not an admin: `{uid}`", parse_mode='Markdown')

@bot.message_handler(commands=['admins'])
def cmd_admins(message: Message):
    if not is_admin(message.from_user.id):
        return
    txt = "👑 *Admins:*\n" + "\n".join(f"• `{x}`" for x in ADMIN_IDS)
    bot.reply_to(message, txt, parse_mode='Markdown')

@bot.message_handler(commands=['stats'])
def cmd_stats(message: Message):
    if not is_admin(message.from_user.id):
        return
    stats = get_stats()
    txt = (
        "📊 *Bot Stats*\n\n"
        f"• Checks: `{stats.get('checks', 0)}`\n"
        f"• Bans found: `{stats.get('bans_found', 0)}`\n"
        f"• Temp bans: `{stats.get('temp_bans', 0)}`\n"
        f"• Perm bans: `{stats.get('perm_bans', 0)}`\n"
        f"• Cookie uploads: `{stats.get('cookie_uploads', 0)}`"
    )
    bot.reply_to(message, txt, parse_mode='Markdown')

@bot.message_handler(commands=['broadcast'])
def cmd_broadcast(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, "❌ Usage: `/broadcast <message>`", parse_mode='Markdown')
        return
    text = parts[1]
    users = _load_json(USERS_FILE, {})
    sent = 0
    for uid in users:
        try:
            bot.send_message(int(uid), f"📢 *Broadcast:*\n{text}", parse_mode='Markdown')
            sent += 1
        except Exception:
            pass
    bot.reply_to(message, f"✅ Broadcast sent to `{sent}` users.", parse_mode='Markdown')

@bot.message_handler(commands=['maintenance'])
def cmd_maintenance(message: Message):
    global MAINTENANCE
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split()
    if len(parts) < 2 or parts[1].lower() not in ('on', 'off'):
        bot.reply_to(message, "❌ Usage: `/maintenance on|off`", parse_mode='Markdown')
        return
    MAINTENANCE = parts[1].lower() == 'on'
    bot.reply_to(message, f"🛠️ Maintenance: `{'ON' if MAINTENANCE else 'OFF'}`", parse_mode='Markdown')

@bot.message_handler(commands=['banuser'])
def cmd_banuser(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "❌ Usage: `/banuser <user_id>`", parse_mode='Markdown')
        return
    uid = int(parts[1])
    banned = _load_json(BANNED_FILE, [])
    if uid not in banned:
        banned.append(uid)
        _save_json(BANNED_FILE, banned)
        bot.reply_to(message, f"🚫 Banned user: `{uid}`", parse_mode='Markdown')
    else:
        bot.reply_to(message, f"ℹ️ Already banned: `{uid}`", parse_mode='Markdown')

@bot.message_handler(commands=['unbanuser'])
def cmd_unbanuser(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdig