import requests
import logging
import time
import threading
import re
import json
import os
from datetime import datetime
import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
import pyotp

# --- গ্লোবাল কনফিগারেশন এবং টোকেন ---
TOKEN = "8649024139:AAHy2i3jQJmQfyB7aq3wk_2917M7D6B8iVI" 
ADMIN_ID = 8487823074

bot = telebot.TeleBot(TOKEN)

# -------- MONKEY PATCH CODE --------
from telebot.types import InlineKeyboardButton, KeyboardButton

_old_inline_dict = InlineKeyboardButton.to_dict
def _new_inline_dict(self):
    d = _old_inline_dict(self)
    if hasattr(self, 'style') and self.style:
        d['style'] = self.style
    return d
InlineKeyboardButton.to_dict = _new_inline_dict

_old_kb_dict = KeyboardButton.to_dict
def _new_kb_dict(self):
    d = _old_kb_dict(self)
    if hasattr(self, 'style') and self.style:
        d['style'] = self.style
    return d
KeyboardButton.to_dict = _new_kb_dict

def ibtn(text, callback_data=None, url=None, style=None):
    b = InlineKeyboardButton(text=text, callback_data=callback_data, url=url)
    if style: b.style = style
    return b

def rbtn(text, style=None):
    b = KeyboardButton(text=text)
    if style: b.style = style
    return b
# -----------------------------------

# ফাস্ট সার্ভার কানেকশনের জন্য সেশন অবজেক্ট (স্পিড বুস্টার)
http_session = requests.Session()

# --- ১. NEXA CONFIG ---
NEXA_EMAIL = "siyammia320@gmail.com"
NEXA_PASSWORD = "arafat55779911"
NEXA_BASE_URL = "http://185.190.142.81"
NEXA_TOKEN = None
LOG_GROUP_ID_1 = "-1003538330629" 
OTP_GROUP_URL = "https://t.me/power_otp_botx" # প্রধান ওটিপি গ্রুপ লিংক

# --- ২. STEX CONFIG ---
STEX_EMAIL = "ferojmajumder100@gmail.com"
STEX_PASSWORD = "arafat55779911"
STEX_TOKEN = None

# --- ৩. XMNIT CONFIG ---
XMNIT_BASE_URL = "https://x.mnitnetwork.com"
XMNIT_EMAIL = "minhajurrahmanrabbi20@gmail.com"
XMNIT_PASSWORD = "minhajur_rahman_rabbi_"
XMNIT_TOKEN = None
LOG_GROUP_ID_XMNIT = "-1003838762960"
CHANNEL_URL = "https://t.me/error_official_1234"

# --- মেমোরি ডাটাবেস ---
NEXA_ACTIVE_NUMBERS = {} 
NEXA_SENT_OTPS = set()
nexa_user_range_data = {}

STEX_ACTIVE_NUMBERS = {}
STEX_SENT_OTPS = set()
stex_user_range_data = {}

XMNIT_ACTIVE_NUMBERS = {}
XMNIT_SENT_OTPS = set()
xmnit_user_range_data = {}
LAST_TRACKED_DATE_XMNIT = datetime.now().strftime("%Y-%m-%d")

USER_CURRENT_PANEL = {}

# --- ফাইল বেইজড JSON ডাটাবেস ---
USER_DB = "users.json"
USER_DATA_DB = "user_data.json"
SETTINGS_DB = "settings.json"
WITHDRAWALS_DB = "withdrawals.json"
XMNIT_STATS_DB = "daily_stats.json"
XMNIT_OTP_DB = "sent_otps.json"

def init_databases():
    if not os.path.exists(USER_DB):
        with open(USER_DB, "w") as f: json.dump([], f)
    if not os.path.exists(USER_DATA_DB):
        with open(USER_DATA_DB, "w") as f: json.dump({}, f)
    if not os.path.exists(SETTINGS_DB):
        with open(SETTINGS_DB, "w") as f: 
            json.dump({
                "nexa_price": 5.0, 
                "stex_price": 5.0, 
                "xmnit_price": 0.10, 
                "min_withdraw": 50.0, 
                "withdraw_on": True
            }, f)
    if not os.path.exists(WITHDRAWALS_DB):
        with open(WITHDRAWALS_DB, "w") as f: json.dump([], f)
    if not os.path.exists(XMNIT_STATS_DB):
        with open(XMNIT_STATS_DB, "w") as f: json.dump({}, f)
    if not os.path.exists(XMNIT_OTP_DB):
        with open(XMNIT_OTP_DB, "w") as f: json.dump([], f)

init_databases()

# --- ডাটাবেস হেল্পার ফাংশনসমূহ ---
def save_user(user_id, username="N/A"):
    with open(USER_DB, "r") as f: users = json.load(f)
    if isinstance(users, list):
        if user_id not in users:
            users.append(user_id)
            with open(USER_DB, "w") as f: json.dump(users, f)
    
    with open(USER_DATA_DB, "r") as f: data = json.load(f)
    uid = str(user_id)
    if uid not in data:
        data[uid] = {"balance": 0.0, "username": username, "full_name": "N/A", "bkash": "NOT ADDED", "nagad": "NOT ADDED"}
        with open(USER_DATA_DB, "w") as f: json.dump(data, f)

def update_user_balance(user_id, amount):
    with open(USER_DATA_DB, "r") as f: data = json.load(f)
    uid = str(user_id)
    if uid in data:
        data[uid]["balance"] = round(data[uid]["balance"] + amount, 2)
    else:
        data[uid] = {"balance": round(amount, 2)}
    with open(USER_DATA_DB, "w") as f: json.dump(data, f)

def get_user_balance(user_id):
    with open(USER_DATA_DB, "r") as f: data = json.load(f)
    return data.get(str(user_id), {}).get("balance", 0.0)

def get_settings():
    with open(SETTINGS_DB, "r") as f: return json.load(f)

def save_settings(settings):
    with open(SETTINGS_DB, "w") as f: json.dump(settings, f)

def get_withdrawals():
    with open(WITHDRAWALS_DB, "r") as f: return json.load(f)

def save_withdrawals(withdraws):
    with open(WITHDRAWALS_DB, "w") as f: json.dump(withdraws, f)

# --- এক্সমিনিট স্ট্যাটস সিস্টেম ---
def update_xmnit_daily_stats(user_id, range_code):
    try:
        with open(XMNIT_STATS_DB, "r") as f: daily_stats = json.load(f)
    except: daily_stats = {}
    today = datetime.now().strftime("%Y-%m-%d")
    uid = str(user_id)
    if today not in daily_stats: daily_stats[today] = {}
    if uid not in daily_stats[today]: daily_stats[today][uid] = {"total": 0, "countries": {}}
    country = get_xmnit_country_name(range_code)
    daily_stats[today][uid]["total"] += 1
    if country not in daily_stats[today][uid]["countries"]: daily_stats[today][uid]["countries"][country] = {"total": 0, "ranges": {}}
    daily_stats[today][uid]["countries"][country]["total"] += 1
    if range_code not in daily_stats[today][uid]["countries"][country]["ranges"]: daily_stats[today][uid]["countries"][country]["ranges"][range_code] = 0
    daily_stats[today][uid]["countries"][country]["ranges"][range_code] += 1
    with open(XMNIT_STATS_DB, "w") as f: json.dump(daily_stats, f, indent=4)

# --- কান্ট্রি ম্যাপ ---
COUNTRY_MAP = {
    "93": "Afghanistan", "355": "Albania", "213": "Algeria", "376": "Andorra", "244": "Angola",
    "54": "Argentina", "374": "Armenia", "61": "Australia", "43": "Austria", "994": "Azerbaijan",
    "973": "Bahrain", "880": "Bangladesh", "375": "Belarus", "32": "Belgium", "501": "Belize",
    "229": "Benin", "975": "Bhutan", "591": "Bolivia", "387": "Bosnia", "267": "Botswana",
    "55": "Brazil", "673": "Brunei", "359": "Bulgaria", "226": "Burkina Faso", "257": "Burundi",
    "238": "Cabo Verde", "855": "Cambodia", "237": "Cameroon", "236": "CAR", "235": "Chad",
    "56": "Chile", "86": "China", "57": "Colombia", "269": "Comoros", "243": "Congo (DRC)",
    "242": "Congo (Rep)", "506": "Costa Rica", "385": "Croatia", "53": "Cuba", "357": "Cyprus",
    "420": "Czech Rep", "45": "Denmark", "253": "Djibouti", "593": "Ecuador", "20": "Egypt",
    "503": "El Salvador", "240": "Equatorial Guinea", "291": "Eritrea", "372": "Estonia",
    "268": "Eswatini", "251": "Ethiopia", "679": "Fiji", "358": "Finland", "33": "France",
    "241": "Gabon", "220": "Gambia", "995": "Georgia", "49": "Germany", "233": "Ghana",
    "30": "Greece", "502": "Guatemala", "224": "Guinea", "245": "Guinea-Bissau", "592": "Guyana",
    "509": "Haiti", "504": "Honduras", "36": "Hungary", "354": "Iceland", "91": "India",
    "62": "Indonesia", "98": "Iran", "964": "Iraq", "353": "Ireland", "972": "Israel",
    "39": "Italy", "81": "Japan", "962": "Jordan", "77": "Kazakhstan", "254": "Kenya",
    "686": "Kiribati", "850": "North Korea", "82": "South Korea", "383": "Kosovo", "965": "Kuwait",
    "996": "Kyrgyzstan", "856": "Laos", "371": "Latvia", "961": "Lebanon", "266": "Lesotho",
    "231": "Liberia", "218": "Libya", "423": "Liechtenstein", "370": "Lithuania", "352": "Luxembourg",
    "261": "Madagascar", "265": "Malawi", "60": "Malaysia", "960": "Maldives", "223": "Mali",
    "356": "Malta", "692": "Marshall Islands", "222": "Mauritania", "230": "Mauritius", "52": "Mexico",
    "691": "Micronesia", "373": "Moldova", "377": "Monaco", "976": "Mongolia", "382": "Montenegro",
    "212": "Morocco", "258": "Mozambique", "95": "Myanmar", "264": "Namibia", "674": "Nauru",
    "977": "Nepal", "31": "Netherlands", "64": "New Zealand", "505": "Nicaragua", "227": "Niger",
    "234": "Nigeria", "389": "North Macedonia", "47": "Norway", "968": "Oman", "92": "Pakistan",
    "680": "Palau", "970": "Palestine", "507": "Panama", "675": "Papua New Guinea", "595": "Paraguay",
    "51": "Peru", "63": "Philippines", "48": "Poland", "351": "Portugal", "974": "Qatar",
    "40": "Romania", "7": "Russia", "250": "Rwanda", "685": "Samoa", "378": "San Marino",
    "239": "Sao Tome", "966": "Saudi Arabia", "221": "Senegal", "381": "Serbia", "248": "Seychelles",
    "232": "Sierra Leone", "65": "Singapore", "421": "Slovakia", "386": "Slovenia", "677": "Solomon Islands",
    "252": "Somalia", "27": "South Africa", "211": "South Sudan", "34": "Spain", "94": "Sri Lanka",
    "249": "Sudan", "597": "Suriname", "46": "Sweden", "41": "Switzerland", "963": "Syria",
    "886": "Taiwan", "992": "Tajikistan", "255": "Tanzania", "66": "Thailand", "670": "Timor-Leste",
    "228": "Togo", "676": "Tonga", "216": "Tunisia", "90": "Turkey", "993": "Turkmenistan",
    "688": "Tuvalu", "256": "Uganda", "380": "Ukraine", "971": "UAE", "44": "UK", "1": "USA/Canada",
    "598": "Uruguay", "998": "Uzbekistan", "678": "Vanuatu", "379": "Vatican", "58": "Venezuela",
    "84": "Vietnam", "967": "Yemen", "260": "Zambia", "263": "Zimbabwe", "225": "Ivory Coast"
}

def get_xmnit_country_name(range_code):
    clean_range = str(range_code).upper().replace("X", "").strip()
    for length in [3, 2, 1]:
        prefix = clean_range[:length]
        if prefix in COUNTRY_MAP: return COUNTRY_MAP[prefix]
    return "Unknown"

def mask_number_group(phone):
    phone_str = str(phone).replace("+", "")
    if len(phone_str) >= 10:
        return phone_str[:7] + "XXX" + phone_str[-2:]
    elif len(phone_str) >= 8:
        return phone_str[:5] + "XXX" + phone_str[-3:]
    return phone_str

def get_stex_service_name(msg):
    msg_lower = msg.lower()
    if 'instagram' in msg_lower: return "Instagram"
    elif 'whatsapp' in msg_lower: return "WhatsApp"
    elif 'facebook' in msg_lower: return "Facebook"
    elif 'telegram' in msg_lower: return "Telegram"
    elif 'google' in msg_lower: return "Google"
    elif 'apple' in msg_lower: return "Apple"
    elif 'tiktok' in msg_lower: return "TikTok"
    return "Unknown"

def extract_stex_otp(msg):
    patterns = [r'\b(\d{6})\b', r'\b(\d{5})\b', r'\b(\d{4})\b', r'code[:\s]*(\d+)', r'OTP[:\s]*(\d+)']
    for p in patterns:
        m = re.search(p, msg, re.IGNORECASE)
        if m: return m.group(1)
    return "N/A"

# ================= API SYSTEMS (FAST RESPONDING) =================

# --- NEXA API ---
def get_nexa_token():
    global NEXA_TOKEN
    url = f"{NEXA_BASE_URL}/api/auth/login"
    try:
        res = http_session.post(url, json={"email": NEXA_EMAIL, "password": NEXA_PASSWORD}, timeout=5)
        if res.status_code == 200:
            NEXA_TOKEN = res.json().get('token')
            return NEXA_TOKEN
    except: pass
    return None

def get_nexa_headers():
    if not NEXA_TOKEN: get_nexa_token()
    return {"X-Session-Token": NEXA_TOKEN, "Content-Type": "application/json", "Accept": "*/*"}

def fetch_nexa_number(range_code):
    url = f"{NEXA_BASE_URL}/api/user/request-number"
    try:
        res = http_session.post(url, json={"range": range_code, "format": "normal"}, headers=get_nexa_headers(), timeout=5)
        if res.status_code == 200 and res.json().get("success"):
            return res.json().get("number_raw")
    except: pass
    return None

def get_nexa_live_ranges(service):
    url = f"{NEXA_BASE_URL}/api/user/p3/console"
    try:
        res = http_session.get(url, headers=get_nexa_headers(), timeout=5)
        if res.status_code == 200:
            logs = res.json().get("data", {}).get("logs", [])
            ranges = set()
            for l in logs:
                if service.lower() in str(l.get("app_name")).lower():
                    num = str(l.get("number_raw"))
                    if len(num) >= 6: ranges.add(num[:7] + "XXX")
            return sorted(list(ranges))[:20]
    except: pass
    return []

# --- STEX API ---
def get_stex_token():
    global STEX_TOKEN
    try:
        res = http_session.post("https://stexsms.com/mapi/v1/mauth/login", json={"email": STEX_EMAIL, "password": STEX_PASSWORD}, timeout=5)
        if res.status_code == 200:
            STEX_TOKEN = res.json()['data']['token']
            return STEX_TOKEN
    except: pass
    return None

def get_stex_headers():
    if not STEX_TOKEN: get_stex_token()
    return {"mauthtoken": STEX_TOKEN, "Content-Type": "application/json"}

def fetch_stex_number(range_code):
    payload = {"range": range_code, "is_national": True, "remove_plus": False}
    try:
        res = http_session.post("https://stexsms.com/mapi/v1/mdashboard/getnum/number", json=payload, headers=get_stex_headers(), timeout=5)
        if res.status_code == 401:
            get_stex_token()
            res = http_session.post("https://stexsms.com/mapi/v1/mdashboard/getnum/number", json=payload, headers=get_stex_headers(), timeout=5)
        if res.status_code == 200:
            d = res.json().get("data", {})
            return d.get("full_number") or d.get("number") or d.get("phone")
    except: pass
    return None

def get_stex_live_ranges(service):
    try:
        res = http_session.get("https://stexsms.com/mapi/v1/mdashboard/console/info", headers=get_stex_headers(), timeout=5)
        if res.status_code == 401:
            get_stex_token()
            res = http_session.get("https://stexsms.com/mapi/v1/mdashboard/console/info", headers=get_stex_headers(), timeout=5)
        if res.status_code == 200:
            logs = res.json().get("data", {}).get("logs", [])
            ranges = set()
            for l in logs:
                sms = str(l.get("sms", "")).lower()
                app_name = str(l.get("app_name", "")).lower()
                if service.lower() in sms or service.lower() in app_name:
                    rng = str(l.get("range", "")).replace('X', '').replace('x', '')
                    if rng and len(rng) >= 4: ranges.add(f"{rng}XXXX")
            return sorted(list(ranges))[:20]
    except: pass
    return []

# --- XMNIT API ---
def get_xmnit_token(force=False):
    global XMNIT_TOKEN
    if XMNIT_TOKEN and not force: return XMNIT_TOKEN
    headers = {
        "Content-Type": "application/json",
        "user-agent": "Mozilla/5.0",
        "origin": XMNIT_BASE_URL
    }
    try:
        res = http_session.post(f"{XMNIT_BASE_URL}/mapi/v1/mauth/login", json={"email": XMNIT_EMAIL, "password": XMNIT_PASSWORD}, headers=headers, timeout=5)
        if res.status_code == 200:
            XMNIT_TOKEN = res.json().get("data", {}).get("token")
            return XMNIT_TOKEN
    except: pass
    return XMNIT_TOKEN

def fetch_xmnit_number(range_code):
    tok = get_xmnit_token()
    if not tok: return None
    headers = {"mauthtoken": tok, "Content-Type": "application/json", "user-agent": "Mozilla/5.0"}
    clean_part = str(range_code).upper().replace("X", "").strip()
    payload = {"range": f"{clean_part}XXXX", "is_national": False, "remove_plus": False}
    try:
        res = http_session.post(f"{XMNIT_BASE_URL}/mapi/v1/mdashboard/getnum/number", json=payload, headers=headers, timeout=5)
        if res.status_code == 401:
            tok = get_xmnit_token(True)
            headers["mauthtoken"] = tok
            res = http_session.post(f"{XMNIT_BASE_URL}/mapi/v1/mdashboard/getnum/number", json=payload, headers=headers, timeout=5)
        if res.status_code == 200:
            d = res.json().get("data", {})
            return d.get("full_number") or d.get("number")
    except: pass
    return None

def get_xmnit_live_ranges(service):
    tok = get_xmnit_token()
    if not tok: return []
    headers = {"mauthtoken": tok}
    try:
        res = http_session.get(f"{XMNIT_BASE_URL}/mapi/v1/mdashboard/console/info", headers=headers, timeout=5)
        if res.status_code == 401:
            tok = get_xmnit_token(True)
            headers["mauthtoken"] = tok
            res = http_session.get(f"{XMNIT_BASE_URL}/mapi/v1/mdashboard/console/info", headers=headers, timeout=5)
        if res.status_code == 200:
            logs = res.json().get("data", {}).get("logs", [])
            ranges = {str(l.get("range", "")).upper().strip() for l in logs if service.lower() in str(l.get("app_name", "")).lower() and l.get("range")}
            return sorted(list(ranges))[:20]
    except: pass
    return []


# ================= KEYBOARD MANAGEMENTS =================

def get_root_start_keyboard(user_id):
    markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
    markup.row(rbtn("🔥 XMNIT PNAL", style="primary"), rbtn("⚡ STEX PNAL", style="primary"))
    
    if user_id == ADMIN_ID:
        markup.row(rbtn("🌟 NEXA PNAL", style="primary"), rbtn("👑 Admin Pnal", style="success"))
    else:
        markup.row(rbtn("🌟 NEXA PNAL", style="primary"))
        
    markup.row(rbtn("💰 𝗕𝗔𝗟𝗔𝗡𝗖𝗘", style="success"), rbtn("💳 𝗪𝗜𝗧𝗛𝗗𝗥𝗔𝗪𝗔𝗟", style="danger"))
    return markup

# --- NEXA KEYBOARDS ---
def get_nexa_main_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
    markup.row(rbtn("🎲 𝗚𝗘𝗧 𝗡𝗨𝗠𝗕𝗘R (NEXA)", style="primary"), rbtn("🔐 𝟮𝗙𝗔 𝗖𝗢𝗗𝗘", style="success"))
    markup.row(rbtn("🔙 Back To Panel", style="danger"))
    return markup

def get_nexa_service_keyboard():
    markup = InlineKeyboardMarkup()
    markup.row(ibtn("📘 𝗙𝗮𝗰𝗲𝗯𝗼𝗼𝗸", callback_data="nx_srv_facebook", style="primary"))
    markup.row(ibtn("🟢 𝗪𝗵𝗮𝘁𝘀App", callback_data="nx_srv_whatsapp", style="success"))
    markup.row(ibtn("❌ 𝗖𝗹𝗼𝘀𝗲", callback_data="close_menu", style="danger"))
    return markup

# --- STEX KEYBOARDS ---
def get_stex_main_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
    markup.row(rbtn("🎲 𝗚𝗘𝗧 𝗡𝗨𝗠𝗕𝗘R (STEX)", style="primary"), rbtn("🔐 𝟮𝗙𝗔 𝗖𝗢𝗗𝗘", style="success"))
    markup.row(rbtn("📩 𝗖𝗢𝗡𝗧𝗔𝗖𝗧 𝗔𝗗𝗠𝗜𝗡", style="primary"), rbtn("🔙 Back To Panel", style="danger"))
    return markup

def get_stex_service_keyboard():
    markup = InlineKeyboardMarkup()
    markup.row(ibtn("📘 𝗙𝗮𝗰𝗲𝗯𝗼𝗼𝗸", callback_data="sx_srv_facebook", style="primary"))
    markup.row(ibtn("🟢 𝗪𝗵𝗮𝘁𝘀App", callback_data="sx_srv_whatsapp", style="success"))
    markup.row(ibtn("❌ 𝗖𝗹𝗼𝘀𝗲", callback_data="close_menu", style="danger"))
    return markup

def get_stex_range_keyboard(service, ranges):
    markup = InlineKeyboardMarkup(row_width=2)
    btns = [ibtn(rng, callback_data=f"sx_rng_{service}_{rng}", style="primary") for rng in ranges]
    markup.add(*btns)
    markup.row(ibtn("🔄 𝗥𝗲𝗳𝗿𝗲𝘀𝗵", callback_data=f"sx_rf_{service}", style="success"))
    markup.row(ibtn("🔙 𝗕𝗮𝗰𝗸", callback_data="sx_back_to_service", style="danger"))
    return markup

def get_stex_count_keyboard():
    markup = InlineKeyboardMarkup(row_width=3)
    counts = ["1", "3", "5", "7", "8", "20"]
    btns = [ibtn(c, callback_data=f"sx_cnt_{c}", style="primary") for c in counts]
    markup.add(*btns)
    markup.row(ibtn("🔙 𝗕𝗮𝗰𝗸 𝘁𝗼 𝗥𝗮𝗻𝗴𝗲𝘀", callback_data="sx_back_to_ranges", style="danger"))
    return markup

# --- XMNIT KEYBOARDS ---
def get_xmnit_main_keyboard(user_id):
    markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
    markup.row(rbtn("🎲 GET NUMBER (XMNIT)", style="primary"), rbtn("🔐 𝟮𝗙𝗔 𝗖𝗢𝗗𝗘", style="success"))
    markup.row(rbtn("🔙 Back To Panel", style="danger"))
    return markup

# --- ADMIN KEYBOARDS ---
def get_unified_admin_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
    markup.row(rbtn("📢 Broadcast", style="primary"), rbtn("📊 Stats", style="success"))
    markup.row(rbtn("💵 Price Edit (Select)", style="primary"), rbtn("📉 Set Min Withdraw", style="success"))
    markup.row(rbtn("📥 Pending Withdrawals", style="primary"), rbtn("🔙 Back To Panel", style="danger"))
    return markup


# ================= COMMAND & MESSAGE HANDLERS =================

@bot.message_handler(commands=['start'])
def root_start(message):
    save_user(message.chat.id, message.from_user.username)
    USER_CURRENT_PANEL[message.chat.id] = "ROOT"
    
    bot.send_message(
        message.chat.id, 
        f"✨ **Welcome {message.from_user.first_name}!** ✨\nSelect the panel you want to use from below:",
        parse_mode="Markdown", 
        reply_markup=get_root_start_keyboard(message.chat.id)
    )

@bot.message_handler(commands=['admin'])
def admin_cmd_trigger(message):
    if message.chat.id == ADMIN_ID:
        USER_CURRENT_PANEL[message.chat.id] = "ADMIN"
        bot.send_message(message.chat.id, "🛠 **Welcome Admin Control Center**", reply_markup=get_unified_admin_keyboard(), parse_mode="Markdown")

# --- প্যানেল নেভিগেশন ও ব্যাক বাটন লজিক ---
@bot.message_handler(func=lambda m: m.text in ["🔥 XMNIT PNAL", "⚡ STEX PNAL", "🌟 NEXA PNAL", "👑 Admin Pnal", "🔙 Back To Panel", "💰 𝗕𝗔𝗟𝗔𝗡𝗖𝗘", "💳 𝗪𝗜𝗧𝗛𝗗𝗥𝗔𝗪𝗔𝗟", "🔐 𝟮𝗙𝗔 𝗖𝗢𝗗𝗘"])
def switch_panels(message):
    uid = message.chat.id
    text = message.text

    if text == "💰 𝗕𝗔𝗟𝗔𝗡𝗖𝗘":
        bot.send_message(uid, f"💰 **Your Current Balance:** `{get_user_balance(uid)}` BDT", parse_mode="Markdown")
        return

    if text == "🔐 𝟮𝗙𝗔 𝗖𝗢𝗗𝗘":
        markup = InlineKeyboardMarkup().row(ibtn("❌ 𝗖𝗮𝗻𝗰𝗲𝗹", callback_data="sx_cancel_2fa", style="danger"))
        msg = bot.send_message(uid, "🔐 **Please send your 2FA Secret Key:**\n\n*(Example: JBSWY3DPEHPK3PXP)*", parse_mode="Markdown", reply_markup=markup)
        bot.register_next_step_handler(msg, process_stex_2fa)
        return

    if text == "💳 𝗪𝗜𝗧𝗛𝗗𝗥𝗔𝗪𝗔𝗟":
        bal = get_user_balance(uid)
        sets = get_settings()
        min_w = sets.get("min_withdraw", 50.0)
        if bal < min_w:
            bot.send_message(uid, f"❌ **Withdrawal Failed!**\n\nMinimum limit is `{min_w}` BDT. Your balance is `{bal}` BDT.", parse_mode="Markdown")
        else:
            msg = bot.send_message(uid, "💳 **আপনার বিকাশ পার্সোনাল নাম্বারটি দিন:**", parse_mode="Markdown")
            bot.register_next_step_handler(msg, process_stex_withdraw_req, bal)
        return

    if text == "🔙 Back To Panel":
        USER_CURRENT_PANEL[uid] = "ROOT"
        bot.send_message(uid, "🏠Main Panels Menu", reply_markup=get_root_start_keyboard(uid))
        return

    if text == "👑 Admin Pnal":
        if uid == ADMIN_ID:
            USER_CURRENT_PANEL[uid] = "ADMIN"
            bot.send_message(uid, "🛠 **Admin Control Panel Loaded**", reply_markup=get_unified_admin_keyboard(), parse_mode="Markdown")
        else:
            bot.send_message(uid, "❌ You are not an admin!")
        return

    if text == "🔥 XMNIT PNAL":
        USER_CURRENT_PANEL[uid] = "XMNIT"
        bot.send_message(uid, f"👋 **Welcome to XMNIT!**", parse_mode="Markdown", reply_markup=get_xmnit_main_keyboard(uid))
    
    elif text == "⚡ STEX PNAL":
        USER_CURRENT_PANEL[uid] = "STEX"
        bot.send_message(uid, f"✨ **Welcome {message.from_user.first_name} to STEX!** ✨\nEarn money by providing OTP.", parse_mode="Markdown", reply_markup=get_stex_main_keyboard())
    
    elif text == "🌟 NEXA PNAL":
        USER_CURRENT_PANEL[uid] = "NEXA"
        bot.send_message(uid, f"✨ **Welcome {message.from_user.first_name} to NEXA!**\nEarn money by providing OTP.", parse_mode="Markdown", reply_markup=get_nexa_main_keyboard())


# ================= NEXA BUTTON LOGIC =================
@bot.message_handler(func=lambda m: m.text == "🎲 𝗚𝗘𝗧 𝗡𝗨𝗠𝗕𝗘R (NEXA)")
def nexa_get_num_trigger(message):
    if USER_CURRENT_PANEL.get(message.chat.id) == "NEXA":
        bot.send_message(message.chat.id, "🔍 **Select Service**", reply_markup=get_nexa_service_keyboard(), parse_mode="Markdown")

# ================= STEX BUTTON LOGIC =================
@bot.message_handler(func=lambda m: m.text == "🎲 𝗚𝗘𝗧 𝗡𝗨𝗠𝗕𝗘R (STEX)")
def stex_get_num_trigger(message):
    if USER_CURRENT_PANEL.get(message.chat.id) == "STEX":
        bot.send_message(message.chat.id, "🔍 **𝐒𝐞𝐥𝐞𝐜𝐭 𝐒𝐞𝐫𝐯𝐢𝐜𝐞**\n\n𝐂𝐡𝐨𝐨𝐬െ which service's ranges you want:", parse_mode="Markdown", reply_markup=get_stex_service_keyboard())

def process_stex_2fa(message):
    if not message.text or message.text == "❌ 𝗖𝗮𝗻𝗰𝗲𝗹": return
    sec = message.text.strip().replace(" ", "")
    try:
        otp_code = pyotp.TOTP(sec).now()
        markup = InlineKeyboardMarkup()
        markup.row(ibtn("🔄 𝗥𝗲𝗴𝗲𝗻𝗲𝗿𝗮𝘁𝗲", callback_data=f"sx_rg2fa_{sec}", style="success"))
        markup.row(ibtn("❌ 𝗖𝗹𝗼𝘀𝗲", callback_data="close_menu", style="danger"))
        bot.send_message(message.chat.id, f"🔐 **Your 2FA OTP Code:**\n\n`{otp_code}`\n\n(Tap to copy code)", parse_mode="Markdown", reply_markup=markup)
    except:
        bot.send_message(message.chat.id, "❌ **Invalid Secret Key!**")

def process_stex_withdraw_req(message, current_balance):
    num = message.text.strip()
    if len(num) < 11 or not num.isdigit():
        bot.send_message(message.chat.id, "❌ অবৈধ বিকাশ নাম্বার! আবার ট্রাই করুন।")
        return
    wd = get_withdrawals()
    new_req = {"id": len(wd)+1, "user_id": message.chat.id, "bkash": num, "amount": current_balance, "status": "pending", "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    wd.append(new_req)
    save_withdrawals(wd)
    update_user_balance(message.chat.id, -current_balance)
    bot.send_message(message.chat.id, f"✅ **Withdrawal Request Submitted!**\n\n💰 Amount: `{current_balance}` BDT\n📱 Account: `{num}`", parse_mode="Markdown")
    bot.send_message(ADMIN_ID, f"🔔 **নতুন উইথড্রাল রিকোয়েস্ট এসেছে!**\nইউজার ID: `{message.chat.id}`\nটাকা: `{current_balance}` BDT\nবিকাশ: `{num}`")

@bot.message_handler(func=lambda m: m.text == "📩 𝗖𝗢𝗡𝗧𝗔𝗖𝗧 𝗔𝗗𝗠𝗜𝗡")
def stex_contact(message):
    if USER_CURRENT_PANEL.get(message.chat.id) == "STEX":
        msg = bot.send_message(message.chat.id, "📝 **Please write your message:**", parse_mode="Markdown")
        bot.register_next_step_handler(msg, stex_forward_to_admin)

def stex_forward_to_admin(message):
    if message.text:
        markup = InlineKeyboardMarkup().row(ibtn(f"💬 Reply to {message.from_user.first_name}", callback_data=f"adm_reply_{message.chat.id}", style="primary"))
        bot.send_message(ADMIN_ID, f"📩 **New Message**\n👤 Name: {message.from_user.first_name}\n🆔 ID: `{message.chat.id}`\n💬 Message:\n{message.text}", parse_mode="Markdown", reply_markup=markup)
        bot.send_message(message.chat.id, "✅ **Message sent to admin!**", parse_mode="Markdown")


# ================= XMNIT BUTTON LOGIC =================
@bot.message_handler(func=lambda m: m.text == "🎲 GET NUMBER (XMNIT)")
def xmnit_get_num_trigger(message):
    if USER_CURRENT_PANEL.get(message.chat.id) == "XMNIT":
        markup = InlineKeyboardMarkup()
        markup.add(ibtn("📘 Facebook", callback_data="xm_srv_fb", style="primary"), ibtn("🟢 WhatsApp", callback_data="xm_srv_wa", style="success"))
        markup.add(ibtn("📸 Instagram", callback_data="xm_srv_ins", style="danger"), ibtn("✈️ Telegram", callback_data="xm_srv_tg", style="primary"))
        bot.send_message(message.chat.id, "🔍 **Select Service:**", reply_markup=markup)


# ================= ADMIN BACKEND HANDLERS =================
@bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text in ["📢 Broadcast", "📊 Stats", "💵 Price Edit (Select)", "📉 Set Min Withdraw", "📥 Pending Withdrawals"])
def admin_button_logic(message):
    if USER_CURRENT_PANEL.get(message.chat.id) != "ADMIN": return

    if message.text == "📢 Broadcast":
        msg = bot.send_message(message.chat.id, "📢 **Send your broadcast message:**", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_admin_broadcast)
    elif message.text == "📊 Stats":
        with open(USER_DB, "r") as f: u_list = json.load(f)
        total_users = len(u_list)
        active_c = len(NEXA_ACTIVE_NUMBERS) + len(STEX_ACTIVE_NUMBERS) + len(XMNIT_ACTIVE_NUMBERS)
        sets = get_settings()
        bot.send_message(message.chat.id, f"📊 **Bot Current Stats:**\n\n👥 Total Users: {total_users}\n📱 Active Numbers: {active_c}\n\n[Prices Set]\nNexa: {sets.get('nexa_price', 5.0)} TK\nStex: {sets.get('stex_price', 5.0)} TK\nXmnit: {sets.get('xmnit_price', 0.10)} TK\n\n📉 Min Withdraw: {sets.get('min_withdraw', 50.0)} TK", parse_mode="Markdown")
    elif message.text == "📉 Set Min Withdraw":
        msg = bot.send_message(message.chat.id, "📉 **সর্বনিম্ন কত টাকা হলে উইথড্র করা যাবে তা নির্ধারণ করুন (যেমন: 20, 30, 50):**", parse_mode="Markdown")
        bot.register_next_step_handler(msg, process_admin_min_withdraw)
    elif message.text == "💵 Price Edit (Select)":
        markup = InlineKeyboardMarkup()
        markup.row(ibtn("🔥 XMNIT Admin", callback_data="adm_pe_xmnit", style="primary"), ibtn("⚡ STEX Admin", callback_data="adm_pe_stex", style="success"))
        markup.row(ibtn("🌟 NEXA Admin", callback_data="adm_pe_nexa", style="danger"))
        bot.send_message(message.chat.id, "⚙️ **কোন সিস্টেমের ওটিপি ব্যালেন্স/প্রাইস পরিবর্তন করতে চান সিলেক্ট করুন:**", reply_markup=markup)
    elif message.text == "📥 Pending Withdrawals":
        wd = get_withdrawals()
        p = [w for w in wd if w["status"] == "pending"]
        if not p:
            bot.send_message(message.chat.id, "🎉 কোনো পেন্ডিং উইথড্র রিকোয়েস্ট নেই।")
            return
        for w in p:
            markup = InlineKeyboardMarkup().row(ibtn("✅ Approve", callback_data=f"adm_wd_approve_{w['id']}", style="success"), ibtn("❌ Reject", callback_data=f"adm_wd_reject_{w['id']}", style="danger"))
            bot.send_message(message.chat.id, f"📥 **Withdrawal Request**\n👤 User ID: `{w['user_id']}`\n📞 Bkash Number: `{w['bkash']}`\n💰 Amount: `{w['amount']}` BDT", parse_mode="Markdown", reply_markup=markup)

def process_admin_broadcast(message):
    with open(USER_DB, "r") as f: users = json.load(f)
    s, f_c = 0, 0
    for u in users:
        try:
            bot.send_message(u, f"📢 **Broadcast Message**\n━━━━━━━━━━━━━━━━━━━━\n{message.text}", parse_mode="Markdown")
            s += 1
        except: f_c += 1
    bot.send_message(ADMIN_ID, f"✅ **Broadcast Complete!**\n📨 Success: {s}\n❌ Failed: {f_c}")

def process_admin_price_edit_specific(message, key_name):
    try:
        np = float(message.text)
        sets = get_settings()
        sets[key_name] = np
        save_settings(sets)
        bot.send_message(message.chat.id, f"✅ **{key_name.replace('_price','').upper()} OTP Price updated to: {np} TK**")
    except: 
        bot.send_message(message.chat.id, "❌ ভুল ইনপুট! অনুগ্রহ করে সঠিক সংখ্যা লিখুন (যেমন: 0.10, 0.20, 5.50)")

def process_admin_min_withdraw(message):
    try:
        min_w = float(message.text)
        sets = get_settings()
        sets["min_withdraw"] = min_w
        save_settings(sets)
        bot.send_message(message.chat.id, f"✅ **সফলভাবে সর্বনিম্ন উইথড্রাল লিমিট `{min_w}` টাকা সেট করা হয়েছে!**", parse_mode="Markdown")
    except:
        bot.send_message(message.chat.id, "❌ ভুল ইনপুট! অনুগ্রহ করে সঠিক সংখ্যা প্রদান করুন।")


# ================= CALLBACK QUERY ROUTER =================

@bot.callback_query_handler(func=lambda call: True)
def global_callback_handler(call):
    chat_id = call.message.chat.id
    msg_id = call.message.message_id
    data = call.data

    if data == "close_menu":
        bot.delete_message(chat_id, msg_id)
        return

    # --- ADMIN CALLBACKS ---
    if data.startswith("adm_pe_"):
        sys_target = data.split("_")[2]
        key_map = {"xmnit": "xmnit_price", "stex": "stex_price", "nexa": "nexa_price"}
        target_key = key_map.get(sys_target)
        
        msg = bot.send_message(chat_id, f"✍️ **{sys_target.upper()} এর জন্য একটি ওটিপির রেট/টাকা লিখুন (যেমন: 0.10, 0.20, 5.0):**")
        bot.register_next_step_handler(msg, process_admin_price_edit_specific, target_key)
        bot.answer_callback_query(call.id)
        return

    if data.startswith("adm_wd_"):
        _, _, action, wd_id = data.split("_")
        wd = get_withdrawals()
        for w in wd:
            if str(w["id"]) == wd_id and w["status"] == "pending":
                if action == "approve":
                    w["status"] = "approved"
                    bot.edit_message_text(f"✅ **Approved Request ID: {wd_id}**", chat_id, msg_id)
                    try: bot.send_message(w["user_id"], f"🎉 **আপনার `{w['amount']}` BDT এর উইথড্রাল রিকোয়েস্টটি সফলভাবে Approve করা হয়েছে!**", parse_mode="Markdown")
                    except: pass
                elif action == "reject":
                    w["status"] = "rejected"
                    update_user_balance(w["user_id"], w["amount"])
                    bot.edit_message_text(f"❌ **Rejected Request ID: {wd_id}**", chat_id, msg_id)
                    try: bot.send_message(w["user_id"], f"❌ **আপনার উইথড্রাল রিকোয়েস্টটি Reject করা হয়েছে! রিফান্ড করা হয়েছে।**", parse_mode="Markdown")
                    except: pass
                break
        save_withdrawals(wd)
        bot.answer_callback_query(call.id)
        return

    if data.startswith("adm_reply_"):
        uid = int(data.split("_")[2])
        msg = bot.send_message(chat_id, f"✍️ **Write your reply for user ID:** `{uid}`", parse_mode="Markdown")
        bot.register_next_step_handler(msg, send_admin_reply_back, uid)
        bot.answer_callback_query(call.id)
        return

    # --- NEXA CALLBACKS ---
    if data.startswith("nx_"):
        if data.startswith("nx_srv_"):
            srv = data.split("_")[2]
            bot.edit_message_text(f"🔄 Fetching Live {srv.capitalize()} Ranges...", chat_id, msg_id)
            ranges = get_nexa_live_ranges(srv)
            if ranges:
                markup = InlineKeyboardMarkup(row_width=2)
                btns = [ibtn(rng, callback_data=f"nx_rng_{srv}_{rng}", style="primary") for rng in ranges]
                markup.add(*btns)
                markup.row(ibtn("🔙 Back", callback_data="nx_back_to_service", style="danger"))
                bot.edit_message_text(f"🔥 **Live {srv.capitalize()} Ranges**", chat_id, msg_id, reply_markup=markup, parse_mode="Markdown")
            else:
                bot.edit_message_text("❌ No active ranges found!", chat_id, msg_id, reply_markup=get_nexa_service_keyboard())
        
        elif data == "nx_back_to_service":
            bot.edit_message_text("🔍 **Select Service**", chat_id, msg_id, reply_markup=get_nexa_service_keyboard(), parse_mode="Markdown")
            
        elif data.startswith("nx_rng_"):
            _, _, srv, rng = data.split("_")
            nexa_user_range_data[chat_id] = {"range": rng, "service": srv}
            markup = InlineKeyboardMarkup(row_width=3).add(*[ibtn(str(i), callback_data=f"nx_cnt_{i}", style="primary") for i in [1, 3, 5, 10]])
            bot.edit_message_text(f"📊 Range: `{rng}`\n**How many numbers?**", chat_id, msg_id, reply_markup=markup, parse_mode="Markdown")
            
        elif data.startswith("nx_cnt_"):
            count = int(data.split("_")[2])
            info = nexa_user_range_data.get(chat_id)
            if not info: return
            bot.edit_message_text(f"⏳ Requesting {count} numbers...", chat_id, msg_id)
            nums = []
            for _ in range(count):
                n = fetch_nexa_number(info['range'])
                if n:
                    nums.append(n)
                    NEXA_ACTIVE_NUMBERS[str(n)] = chat_id
                time.sleep(0.05)
            if nums:
                res = "\n".join([f"✅ `{n}`" for n in nums])
                bot.edit_message_text(f"🎯 **Numbers Received:**\n\n{res}\n\n💡 OTP will appear automatically!", chat_id, msg_id, parse_mode="Markdown")
            else:
                bot.edit_message_text("❌ No numbers available for this range.", chat_id, msg_id, reply_markup=get_nexa_service_keyboard())
        bot.answer_callback_query(call.id)
        return

    # --- STEX CALLBACKS ---
    if data.startswith("sx_"):
        if data == "sx_cancel_2fa":
            bot.clear_step_handler_by_chat_id(chat_id)
            bot.edit_message_text("❌ 2FA Request Cancelled.", chat_id, msg_id)
        elif data.startswith("sx_rg2fa_"):
            sec = data.split("_")[2]
            try:
                otp_code = pyotp.TOTP(sec).now()
                markup = InlineKeyboardMarkup().row(ibtn("🔄 𝗥𝗲𝗴𝗲𝗻𝗲𝗿𝗮𝘁𝗲", callback_data=f"sx_rg2fa_{sec}", style="success"), ibtn("❌ 𝗖𝗹𝗼𝘀𝗲", callback_data="close_menu", style="danger"))
                bot.edit_message_text(f"🔐 **Your 2FA OTP Code (Updated):**\n\n`{otp_code}`", chat_id, msg_id, parse_mode="Markdown", reply_markup=markup)
            except: pass
        elif data == "sx_back_to_service":
            bot.edit_message_text("🔍 **𝐒𝐞𝐥𝐞𝐜𝐭 𝐒𝐞𝐫𝐯𝐢𝐜𝐞**", chat_id, msg_id, reply_markup=get_stex_service_keyboard(), parse_mode="Markdown")
        elif data.startswith("sx_srv_") or data.startswith("sx_rf_"):
            srv = data.split("_")[2]
            bot.edit_message_text(f"🔄 𝐅𝐞𝐭𝐜𝐡𝐢𝐧𝐠 𝐥𝐢𝐯𝐞 {srv.capitalize()} 𝐑𝐚𝐧𝐠... ", chat_id, msg_id)
            ranges = get_stex_live_ranges(srv.capitalize())
            if ranges:
                bot.edit_message_text(f"🔥 **Structuring Live {srv.capitalize()} Ranges**", chat_id, msg_id, reply_markup=get_stex_range_keyboard(srv, ranges), parse_mode="Markdown")
            else:
                bot.edit_message_text("❌ 🇳🇴 🇱🇮🇻🇪 🇷🇦🇳🇬🇪🇸 🇫🇴🇺🇳🇩!", chat_id, msg_id, reply_markup=get_stex_service_keyboard(), parse_mode="Markdown")
        elif data.startswith("sx_rng_"):
            _, _, srv, r_code = data.split("_")
            stex_user_range_data[chat_id] = {"range_code": r_code, "service": srv}
            bot.edit_message_text(f"📊 **𝐒...** `{r_code}`\n\n**𝐇𝐨𝐰 𝐦𝐚𝐧𝐲 𝐧𝐮𝐦𝐛𝐞𝐫𝐬?**", chat_id, msg_id, reply_markup=get_stex_count_keyboard(), parse_mode="Markdown")
        elif data == "sx_back_to_ranges":
            info = stex_user_range_data.get(chat_id)
            if info:
                ranges = get_stex_live_ranges(info['service'].capitalize())
                bot.edit_message_text(f"🔥 **🇱🇮🇻🇪**", chat_id, msg_id, reply_markup=get_stex_range_keyboard(info['service'], ranges))
        elif data.startswith("sx_cnt_") or data.startswith("sx_chg_"):
            count = int(data.split("_")[2])
            info = stex_user_range_data.get(chat_id)
            if not info: return
            bot.edit_message_text(f"⏳ Fetching {count} numbers...", chat_id, msg_id)
            found = []
            for _ in range(count):
                num = fetch_stex_number(info['range_code'])
                if num:
                    found.append(num)
                    STEX_ACTIVE_NUMBERS[str(num)] = chat_id
                time.sleep(0.05)
            if found:
                res_text = "\n".join([f"✅ `{n}`" for n in found])
                markup = InlineKeyboardMarkup().row(ibtn("📢 𝗢𝗧package 𝗚𝗥𝗨package", url=OTP_GROUP_URL, style="primary"), ibtn("🔄 𝗖𝗵𝗮𝗻𝗴е 𝗡𝘂𝗺𝗯𝗲𝗿", callback_data=f"sx_chg_{count}", style="success"))
                bot.edit_message_text(f"🎯 **Numbers received**\n\n{res_text}\n\n💡 OTP will appear automatically!", chat_id, msg_id, reply_markup=markup, parse_mode="Markdown")
            else:
                markup = InlineKeyboardMarkup().row(ibtn("🔄 Try Again", callback_data=f"sx_chg_{count}", style="danger"))
                bot.edit_message_text("❌ No numbers available now!", chat_id, msg_id, reply_markup=markup)
        bot.answer_callback_query(call.id)
        return

    # --- XMNIT CALLBACKS ---
    if data.startswith("xm_"):
        if data.startswith("xm_srv_"):
            srv_raw = data.split("_")[2]
            srv_map = {"fb": "FACEBOOK", "wa": "WHATSAPP", "ins": "INSTAGRAM", "tg": "TELEGRAM"}
            service = srv_map.get(srv_raw)
            ranges = get_xmnit_live_ranges(service)
            if ranges:
                markup = InlineKeyboardMarkup()
                for i, r in enumerate(ranges):
                    s_type = "primary" if i % 2 == 0 else "success"
                    markup.add(ibtn(f"{get_xmnit_country_name(r)} — {r}", callback_data=f"xm_rng_{service}_{r}", style=s_type))
                bot.edit_message_text(f"🔥 **{service} Ranges:**", chat_id, msg_id, reply_markup=markup)
            else: bot.edit_message_text("❌ Currently out of stock!", chat_id, msg_id)
            
        elif data.startswith("xm_rng_"):
            _, _, srv, rng = data.split("_")
            xmnit_user_range_data[chat_id] = {"r": rng, "s": srv}
            markup = InlineKeyboardMarkup().row(ibtn("১টি", callback_data="xm_buy_1", style="primary"), ibtn("৫টি", callback_data="xm_buy_5", style="success"), ibtn("১০টি", callback_data="xm_buy_10", style="danger"))
            bot.edit_message_text(f"🌍 Country: {get_xmnit_country_name(rng)}\n📊 Range: {rng}\nHow many numbers?", chat_id, msg_id, reply_markup=markup)
            
        elif data.startswith("xm_buy_"):
            qty = int(data.split("_")[2])
            info = xmnit_user_range_data.get(chat_id)
            if not info: return
            bot.edit_message_text(f"⏳ Waiting... ({qty})", chat_id, msg_id)
            found = []
            for _ in range(qty):
                num = fetch_xmnit_number(info["r"])
                if num:
                    phone = str(num).replace("+", "")
                    found.append(num)
                    XMNIT_ACTIVE_NUMBERS[phone] = {"uid": chat_id, "rng": info["r"], "s": info["s"]}
                time.sleep(0.05)
            if found:
                res_text = "━━━━━━━━━━━━━━━━━━━\n🎯 **YOUR NUMBERS RECEIVED** 🎯\n━━━━━━━━━━━━━━━━━━━\n\n"
                res_text += "\n".join([f"✨ 🟢 <code>{n}</code>" for n in found])
                res_text += f"\n\n━━━━━━━━━━━━━━━━━━━\n⚙️ Service: **{info['s']}** | Qty: **{len(found)}**\n━━━━━━━━━━━━━━━━━━━\n💡 OTP will appear here automatically!"
                markup = InlineKeyboardMarkup().row(ibtn("📢 OTP GRUP", url=OTP_GROUP_URL, style="primary"), ibtn("🔄 Change", callback_data=f"xm_buy_{qty}", style="success"))
                bot.edit_message_text(res_text, chat_id, msg_id, parse_mode="HTML", reply_markup=markup)
            else: bot.edit_message_text("❌ SERVER Response করেনি!", chat_id, msg_id)
        bot.answer_callback_query(call.id)
        return

def send_admin_reply_back(message, user_id):
    if message.text:
        try:
            bot.send_message(user_id, f"👨‍💻 **Admin Reply:**\n━━━━━━━━━━━━━━━━━━━━\n{message.text}", parse_mode="Markdown")
            bot.send_message(message.chat.id, f"✅ Reply sent to user ID: `{user_id}`")
        except: pass


# ================= BACKGROUND BACKGROUND MONITOR THREADS =================

def nexa_otp_monitor_loop():
    while True:
        try:
            sets = get_settings()
            price = sets.get("nexa_price", 5.0)
            url = f"{NEXA_BASE_URL}/api/user/history?page=1&status=success&limit=50&date_filter=today"
            res = http_session.get(url, headers=get_nexa_headers(), timeout=5)
            if res.status_code == 200:
                items = res.json().get("data", [])
                for phone in list(NEXA_ACTIVE_NUMBERS.keys()):
                    for item in items:
                        raw_num = str(item.get("number"))
                        if phone in raw_num or raw_num in phone:
                            msg = item.get("message")
                            if msg:
                                ukey = f"{phone}_{msg[:30]}"
                                if ukey not in NEXA_SENT_OTPS:
                                    NEXA_SENT_OTPS.add(ukey)
                                    c_id = NEXA_ACTIVE_NUMBERS.get(phone)
                                    if c_id:
                                        update_user_balance(c_id, price)
                                        masked = phone[:7] + "XXX" + phone[-2:]
                                        otp_val = item.get('otp') or 'N/A'
                                        g_msg = f"✅ **NEXA OTP RECEIVED!**\n📱 Number: `{masked}`\n🎯 Service: {item.get('service') or 'Nexa'}\n🔐 Code: `{otp_val}`"
                                        try: bot.send_message(LOG_GROUP_ID_1, g_msg, parse_mode="Markdown")
                                        except: pass
                                        dm = f"✅ **NEXA OTP RECEIVED!**\n📱 Number: `{phone}`\n🔐 Code: `{otp_val}`\n💰 Added: `{price}` BDT"
                                        bot.send_message(c_id, dm, parse_mode="Markdown")
        except: pass
        time.sleep(3)

def stex_otp_monitor_loop():
    while True:
        try:
            sets = get_settings()
            price = sets.get("stex_price", 5.0)
            today = datetime.now().strftime("%Y-%m-%d")
            res = http_session.get(f"https://stexsms.com/mapi/v1/mdashboard/getnum/info?date={today}&page=1&search=&status=success", headers=get_stex_headers(), timeout=5)
            if res.status_code == 401:
                get_stex_token()
                res = http_session.get(f"https://stexsms.com/mapi/v1/mdashboard/getnum/info?date={today}&page=1&search=&status=success", headers=get_stex_headers(), timeout=5)
            if res.status_code == 200:
                numbers = res.json().get("data", {}).get("numbers", [])
                for phone in list(STEX_ACTIVE_NUMBERS.keys()):
                    for item in numbers:
                        if phone in str(item.get("full_number")) or phone in str(item.get("number")):
                            msg = item.get("message")
                            if msg:
                                ukey = f"{phone}_{msg[:50]}"
                                if ukey not in STEX_SENT_OTPS:
                                    STEX_SENT_OTPS.add(ukey)
                                    c_id = STEX_ACTIVE_NUMBERS.get(phone)
                                    if c_id:
                                        update_user_balance(c_id, price)
                                        otp_code = extract_stex_otp(msg)
                                        srv_name = get_stex_service_name(msg)
                                        msk = mask_number_group(phone)
                                        g_text = f"✅ **STEX OTP RECEIVED!**\n📱 Number: `{msk}`\n🎯 Service: {srv_name}\n🔐 OTP Code: `{otp_code}`\n📩 Message:\n`{msg}`"
                                        try: bot.send_message(LOG_GROUP_ID_1, g_text, parse_mode="Markdown")
                                        except: pass
                                        dm_text = f"✅ **STEX OTP RECEIVED!**\n📱 Number: `{phone}`\n🎯 Service: {srv_name}\n🔐 OTP Code: `{otp_code}`\n💰 Income added: `{price}` BDT"
                                        bot.send_message(c_id, dm_text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup().add(ibtn("📢 𝗢𝗧package 𝗚𝗥𝗨package", url=OTP_GROUP_URL, style="primary")))
        except: pass
        time.sleep(3)

def xmnit_otp_monitor_loop():
    global LAST_TRACKED_DATE_XMNIT, XMNIT_SENT_OTPS
    while True:
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            if today != LAST_TRACKED_DATE_XMNIT:
                XMNIT_SENT_OTPS.clear()
                with open(XMNIT_OTP_DB, "w") as f: json.dump([], f)
                LAST_TRACKED_DATE_XMNIT = today
            tok = get_xmnit_token()
            if tok:
                res = http_session.get(f"{XMNIT_BASE_URL}/mapi/v1/mdashboard/getnum/info?date={today}&status=success", headers={"mauthtoken": tok}, timeout=5)
                if res.status_code == 200:
                    nums_list = res.json().get("data", {}).get("numbers", [])
                    for item in nums_list:
                        phone = str(item.get("number")).replace("+", "")
                        if phone in XMNIT_ACTIVE_NUMBERS:
                            msg = item.get("message", "")
                            otp = re.findall(r"\b\d{4,6}\b", msg)
                            otp_code = otp[0] if otp else "N/A"
                            ukey = f"{phone}_{otp_code}"
                            if ukey not in XMNIT_SENT_OTPS:
                                XMNIT_SENT_OTPS.add(ukey)
                                with open(XMNIT_OTP_DB, "w") as f: json.dump(list(XMNIT_SENT_OTPS), f)
                                info = XMNIT_ACTIVE_NUMBERS[phone]
                                sets = get_settings()
                                rate = sets.get("xmnit_price", 0.10)
                                update_user_balance(info["uid"], rate)
                                update_xmnit_daily_stats(info["uid"], info["rng"])
                                c_name = get_xmnit_country_name(info["rng"])
                                
                                dm = f"✅ **XMNIT OTP RECEIVED!**\n📱 Number: `{phone}`\n🎯 Service: {info['s']}\n🌍 Country: {c_name}\n🔐 OTP Code: `{otp_code}`\n💰 Income added: `{rate:.2f}` TK"
                                bot.send_message(info["uid"], dm, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup().add(ibtn("📢 OTP GRUP", url=OTP_GROUP_URL, style="primary")))
                                
                                msk = mask_number_group(phone)
                                g_txt = f"✅ **XMNIT OTP RECEIVED!**\n📱 Number: `{msk}`\n🎯 Service: {info['s']}\n🌍 Country: {c_name}\n🔐 OTP Code: `{otp_code}`\n📩 Message:\n`{msg}`"
                                try: bot.send_message(LOG_GROUP_ID_XMNIT, g_txt, parse_mode="Markdown")
                                except: pass
        except: pass
        time.sleep(2)

# --- থ্রেড স্টার্টারস ---
threading.Thread(target=nexa_otp_monitor_loop, daemon=True).start()
threading.Thread(target=stex_otp_monitor_loop, daemon=True).start()
threading.Thread(target=xmnit_otp_monitor_loop, daemon=True).start()

if __name__ == "__main__":
    print("🤖 Combined Bot (Super-Fast Optimized) is running...")
    bot.infinity_polling()
