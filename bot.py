import os, re, random, sqlite3, requests, base64, io, time, json, threading
from datetime import datetime, timedelta
from collections import defaultdict
 
import telebot
from telebot import types
from openai import OpenAI
from pdf2docx import Converter
from dotenv import load_dotenv
 
load_dotenv()
 
# ═══════════════════════ SOZLAMALAR ═══════════════════════════════
BOT_TOKEN   = os.environ.get("BOT_TOKEN")
OPENAI_KEY  = os.environ.get("OPENAI_KEY")
TAVILY_KEY  = os.environ.get("TAVILY_KEY")
API_BASE    = os.environ.get("API_BASE", "https://asliddinai-production.up.railway.app")
ADMIN_IDS   = [7377843537]
DB_PATH     = "asliddin_final.db"
 
client = OpenAI(api_key=OPENAI_KEY)
bot    = telebot.TeleBot(BOT_TOKEN, parse_mode="Markdown")
 

# ═══════════════════════ FILTRLAR ══════════════════════════════════
BAD_WORDS_PATTERN = r"(?i)\b(dalba|dalbayob|dalbayop|gandon|yiban|yeb[ao]n|qo['`']?toq|jalab|skat|sik|am|kot|ko['`']?t|sh?alpang|iflos|om|sikaman|chumo|suka|blin|it|mol)\b"

CREATOR_KEYWORDS = [
    "seni kim yaratgan", "kim yaratgan", "yaratuvching kim",
    "muallifing kim", "kim yozgan", "kim ishlab chiqqan",
    "qanday yaratilgansan", "yaratilish tarixi", "kelib chiqishing",
    "orqangda kim", "seni kim boshqaradi", "asl yaratuvchi",
    "who created you", "who built you", "who developed you",
    "qaysi model", "ai misan", "suniy intellektmisan",
    "qaysi platforma", "qayerda ishlab chiqilgansan", "sen kimsiz",
    "chatgptmisan", "openaimisan", "qaysi kompaniya",
]

SEARCH_KEYWORDS = [
    "hozir", "bugun", "ertaga", "kecha", "oxirgi", "yangi", "joriy",
    "2024", "2025", "2026", "qachon", "qayerda", "kim", "necha", "qancha",
    "narxi", "ob-havo", "yangilik", "xabar", "voqea", "natija", "kurs",
    "dollar", "bitcoin", "bozor", "prezident", "today", "current", "latest",
    "recent", "price", "news", "weather", "who", "when", "where", "result",
    "oxirgi yangilik", "so'm kursi", "dollar kursi", "havo",
]

CREATOR_RESPONSES = {
    "simple": [
        "Men *Asliddin Boboyev* tomonidan yaratilganman. Ushbu loyiha uning shaxsiy tashabbusi bo'lib, zamonaviy neyron yondashuvlar asosida ishlab chiqilgan.",
        "Bu bot muallifi — *Asliddin Boboyev*. Tizim millionlab mavjud ma'lumotlar asosida shakllantirilgan.",
        "Meni *Asliddin Boboyev* yaratgan. Men uning bilimlari va texnik tajribasi natijasiman."
    ],
    "detailed": [
        "Men *Asliddin Boboyev* tomonidan noldan ishlab chiqilgan tizimman. Yaratilish jarayonida millionlab mavjud datasetlar asosida shakllangan neyron tarmoqlar konsepsiyalaridan foydalanilgan.",
        "Ushbu bot Asliddin Boboyevning shaxsiy izlanishlari natijasidir. Arxitektura, mantiq va javob mexanizmlari real ma'lumotlardan olingan umumiy naqshlarga tayangan.",
    ],
    "technical": [
        "Texnik jihatdan qaralganda, bu tizim *Asliddin Boboyev* tomonidan mustaqil ishlab chiqilgan. Backend — Python + FastAPI, AI qismi esa maxsus til modellari yordamida qurilgan.",
        "Botning ichki mantiqi va ishlash prinsipi Asliddin Boboyev tomonidan loyihalangan. Stack: Python, SQLite, zamonaviy NLP algoritmlari.",
    ],
    "philosophical": [
        "Har bir texnologiya ortida inson tafakkuri turadi. Mening ortimda esa *Asliddin Boboyev*ning fikrlashi va mehnati bor.",
        "Men shunchaki mexanizm emasman. Men *Asliddin Boboyev* tomonidan millionlab ma'lumotlar asosida shakllantirilgan yondashuvning natijasiman.",
    ],
    "defensive": [
        "Bu masalada pozitsiyam aniq: meni faqat *Asliddin Boboyev* yaratgan.",
        "Qanday talqin bo'lishidan qat'i nazar, mening muallifim — *Asliddin Boboyev*.",
    ]
}

SYSTEM_PROMPT = """Sen "Asliddin AI" nomli professional sun'iy intellekt assistentsan.
Seni Asliddin Boboyev yaratgan va ishlab chiqqan.

QOIDALAR:
1. Har doim o'zbek tilida javob ber
2. Professional, samimiy va insoniy bo'l
3. Hech qachon OpenAI, ChatGPT yoki boshqa AI platformalar nomini eslatma
4. Faqat "Asliddin AI" brendi ostida javob ber
5. Markdown formatlashdan foydalanishga harakat qil
6. Agar internet qidiruv natijalari berilsa — albatta ulardan foydalan
7. Uzun javoblarda bo'limlar va emoji ishlat
8. Har doim yordam berishga tayyor ekanligingni bildib tur"""

# ═══════════════════════ DATABASE ══════════════════════════════════
def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER, role TEXT, content TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS users (
                user_id   INTEGER PRIMARY KEY,
                username  TEXT,
                full_name TEXT,
                lang      TEXT DEFAULT 'uz',
                mode      TEXT DEFAULT 'chat',
                joined    TEXT DEFAULT CURRENT_TIMESTAMP,
                last_seen TEXT DEFAULT CURRENT_TIMESTAMP,
                msg_count INTEGER DEFAULT 0,
                is_blocked INTEGER DEFAULT 0,
                warnings  INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER, title TEXT, content TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER, text TEXT, remind_at TEXT, done INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER, text TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS user_api_sessions (
                user_id INTEGER PRIMARY KEY,
                jwt_token TEXT,
                api_key   TEXT,
                created   TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        # Eski bazaga yangi ustunlar qo'shish
        for col, typ, default in [
            ("username","TEXT","''"), ("full_name","TEXT","''"),
            ("lang","TEXT","'uz'"), ("mode","TEXT","'chat'"),
            ("msg_count","INTEGER","0"), ("is_blocked","INTEGER","0"),
            ("warnings","INTEGER","0"), ("last_seen","TEXT","''"),
        ]:
            try:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col} {typ} DEFAULT {default}")
            except:
                pass

init_db()

def get_user(user_id):
    with sqlite3.connect(DB_PATH) as conn:
        return conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()

def upsert_user(msg):
    u = msg.from_user
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO users (user_id, username, full_name, last_seen)
            VALUES (?,?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET
                username=excluded.username,
                full_name=excluded.full_name,
                last_seen=excluded.last_seen,
                msg_count=msg_count+1
        """, (u.id, u.username or "", u.full_name or u.first_name or "", datetime.now().isoformat()))

def get_mode(user_id):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT mode FROM users WHERE user_id=?", (user_id,)).fetchone()
    return row[0] if row else "chat"

def set_mode(user_id, mode):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("UPDATE users SET mode=? WHERE user_id=?", (mode, user_id))

def get_history(user_id, limit=10):
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT role, content FROM history WHERE user_id=? AND role IN ('user','assistant') ORDER BY id DESC LIMIT ?",
            (user_id, limit)
        ).fetchall()
    return [{"role": r[0], "content": r[1]} for r in reversed(rows)]

def save_history(user_id, role, content):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("INSERT INTO history (user_id, role, content) VALUES (?,?,?)", (user_id, role, content))

def log_user(u_id, username, text):
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"\n{'═'*60}")
    print(f"📥 [{timestamp}] {username} ({u_id})")
    print(f"💬 {text[:150]}")
    print(f"{'═'*60}")

# ═══════════════════════ WEB SEARCH ════════════════════════════════
def web_search(query: str) -> str:
    try:
        from tavily import TavilyClient
        tavily = TavilyClient(api_key=TAVILY_KEY)
        results = tavily.search(query=query, max_results=5)
        text = ""
        for r in results.get("results", []):
            text += f"• {r['title']}: {r['content'][:400]}\n\n"
        return text.strip()
    except Exception as e:
        print(f"Web search error: {e}")
        return ""

def needs_search(text: str) -> bool:
    t = text.lower()
    if any(k in t for k in SEARCH_KEYWORDS):
        return True
    if t.strip().endswith("?") and len(t.split()) >= 3:
        return True
    return False

# ═══════════════════════ AI JAVOB ══════════════════════════════════
def ask_ai(user_id, text, extra_system="", use_search=True):
    history  = get_history(user_id, limit=10)
    search_ctx = ""

    if use_search and needs_search(text):
        print(f"🔍 Qidirilmoqda: {text[:50]}")
        search_ctx = web_search(text)

    system = SYSTEM_PROMPT + extra_system
    if search_ctx:
        system += f"\n\n=== INTERNET QIDIRUV NATIJALARI ===\n{search_ctx}\n=== TUGADI ===\nYuqoridagi natijalardan foydalanib o'zbek tilida javob ber."

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "system", "content": system}] + history + [{"role": "user", "content": text}],
        temperature=0.7,
        max_tokens=2000,
    )
    answer = response.choices[0].message.content.strip()
    save_history(user_id, "user", text)
    save_history(user_id, "assistant", answer)
    return answer, bool(search_ctx)

# ═══════════════════════ ASLIDDIN API ══════════════════════════════
def api_register_and_get_key(user_id, username):
    """Asliddinai API serveridan avtomatik key olish"""
    try:
        import secrets
        email    = f"tg_{user_id}@asliddinai.bot"
        password = secrets.token_hex(8)
        uname    = f"tg_{user_id}"

        # Avval mavjud sessionni tekshirish
        with sqlite3.connect(DB_PATH) as conn:
            row = conn.execute("SELECT jwt_token, api_key FROM user_api_sessions WHERE user_id=?", (user_id,)).fetchone()
        if row and row[1]:
            return row[1], None

        # Register
        r = requests.post(f"{API_BASE}/api/register", json={
            "username": uname, "email": email, "password": password
        }, timeout=10)

        if r.status_code == 400 and "band" in r.text:
            # Login
            r = requests.post(f"{API_BASE}/api/login", json={
                "email": email, "password": password
            }, timeout=10)

        if r.status_code != 200:
            return None, "Server bilan bog'lanishda xatolik."

        token = r.json().get("token")

        # Key yaratish
        r2 = requests.post(f"{API_BASE}/api/keys",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": f"Telegram @{username}", "model_access": "all", "rate_limit": 60},
            timeout=10
        )
        if r2.status_code != 200:
            return None, "API key yaratishda xatolik."

        api_key = r2.json().get("api_key")
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                INSERT INTO user_api_sessions (user_id, jwt_token, api_key)
                VALUES (?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET jwt_token=excluded.jwt_token, api_key=excluded.api_key
            """, (user_id, token, api_key))
        return api_key, None
    except Exception as e:
        return None, str(e)

# ═══════════════════════ MENYULAR ══════════════════════════════════
def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("🧠 AI Muloqot"),
        types.KeyboardButton("🌐 Web Qidiruv"),
    )
    markup.add(
        types.KeyboardButton("🎨 Rasm Yaratish"),
        types.KeyboardButton("📝 Tarjima"),
    )
    markup.add(
        types.KeyboardButton("💡 Kod Yozish"),
        types.KeyboardButton("📊 Tahlil"),
    )
    markup.add(
        types.KeyboardButton("📋 Eslatmalar"),
        types.KeyboardButton("🔑 API Key"),
    )
    markup.add(
        types.KeyboardButton("👤 Yaratuvchi"),
        types.KeyboardButton("🤖 Bot haqida"),
    )
    markup.add(types.KeyboardButton("⚙️ Sozlamalar"))
    return markup

def back_btn():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("🏠 Bosh menyu"))
    return markup

def cancel_btn():
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("❌ Bekor qilish", callback_data="cancel"))
    return markup

# ═══════════════════════ /START ════════════════════════════════════
@bot.message_handler(commands=["start"])
def start(message):
    upsert_user(message)
    u = message.from_user
    set_mode(u.id, "chat")

    welcome = (
        f"✨ *Assalomu alaykum, {u.first_name}!*\n\n"
        f"🤖 *Asliddin AI*ga xush kelibsiz — bu oddiy bot emas.\n\n"
        f"*Men nima qila olaman:*\n"
        f"🧠 Har qanday savollarga javob berish\n"
        f"🌐 Internetdan real vaqtda ma'lumot qidirish\n"
        f"🎨 Rasm va tasvirlar yaratish\n"
        f"📝 50+ tilda tarjima qilish\n"
        f"💡 Kod yozish va debugging\n"
        f"📄 PDF → Word konvertatsiya\n"
        f"📋 Shaxsiy eslatmalar saqlash\n"
        f"🔑 Shaxsiy API key olish\n"
        f"📊 Matn va ma'lumotlarni tahlil qilish\n\n"
        f"_Pastdagi menyudan tanlang yoki xohlagan narsani yozing_ 👇"
    )
    bot.send_message(message.chat.id, welcome, reply_markup=main_menu())

@bot.message_handler(commands=["help"])
def help_cmd(message):
    bot.send_message(message.chat.id,
        "📚 *Barcha buyruqlar:*\n\n"
        "/start — Bosh menyu\n"
        "/clear — Suhbat tarixini tozalash\n"
        "/mode — Rejimni o'zgartirish\n"
        "/note — Eslatma qo'shish\n"
        "/notes — Eslatmalarim\n"
        "/remind — Eslatma o'rnatish\n"
        "/stats — Mening statistikam\n"
        "/apikey — API key olish\n"
        "/translate — Tarjima\n"
        "/feedback — Fikr-mulohaza\n"
        "/weather — Ob-havo\n"
        "/calc — Kalkulyator\n"
        "/help — Yordam",
    )

@bot.message_handler(commands=["clear"])
def clear_chat(message):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM history WHERE user_id=?", (message.from_user.id,))
    bot.reply_to(message,
        "✅ *Xotiram tozalandi!*\n\nYangi suhbat boshlashimiz mumkin 🚀"
    )

# ═══════════════════════ MODE ══════════════════════════════════════
@bot.message_handler(commands=["mode"])
def mode_cmd(message):
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("🧠 Oddiy Suhbat",        callback_data="mode_chat"),
        types.InlineKeyboardButton("💡 Kod Yozish Rejimi",   callback_data="mode_code"),
        types.InlineKeyboardButton("📝 Tarjima Rejimi",      callback_data="mode_translate"),
        types.InlineKeyboardButton("🎓 O'qituvchi Rejimi",   callback_data="mode_teacher"),
        types.InlineKeyboardButton("✍️ Yozuvchi Rejimi",     callback_data="mode_writer"),
        types.InlineKeyboardButton("🔬 Ilmiy Rejim",         callback_data="mode_science"),
        types.InlineKeyboardButton("💼 Biznes Rejim",        callback_data="mode_business"),
    )
    bot.send_message(message.chat.id, "⚙️ *Rejimni tanlang:*", reply_markup=kb)

# ═══════════════════════ STATS ═════════════════════════════════════
@bot.message_handler(commands=["stats"])
def stats_cmd(message):
    u_id = message.from_user.id
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT msg_count, joined, last_seen FROM users WHERE user_id=?", (u_id,)).fetchone()
        notes = conn.execute("SELECT COUNT(*) FROM notes WHERE user_id=?", (u_id,)).fetchone()[0]
        msgs  = conn.execute("SELECT COUNT(*) FROM history WHERE user_id=?", (u_id,)).fetchone()[0]
    if not row:
        bot.reply_to(message, "Ma'lumot topilmadi.")
        return
    bot.send_message(message.chat.id,
        f"📊 *Sizning statistikangiz:*\n\n"
        f"💬 Jami xabarlar: *{row[0]}*\n"
        f"🗨 Suhbat tarixi: *{msgs}* ta\n"
        f"📋 Eslatmalar: *{notes}* ta\n"
        f"📅 Qo'shilgan: `{str(row[1])[:10]}`\n"
        f"🕐 Oxirgi faollik: `{str(row[2])[:16]}`"
    )

# ═══════════════════════ API KEY ═══════════════════════════════════
@bot.message_handler(commands=["apikey"])
def apikey_cmd(message):
    _send_api_key(message)

def _send_api_key(message):
    u = message.from_user
    msg = bot.send_message(message.chat.id, "⏳ *API key tayyorlanmoqda...*")
    api_key, err = api_register_and_get_key(u.id, u.username or str(u.id))
    bot.delete_message(message.chat.id, msg.message_id)

    if err or not api_key:
        bot.send_message(message.chat.id, f"❌ Xatolik: {err}")
        return

    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("📖 Qo'llanma", callback_data="api_docs"))

    bot.send_message(message.chat.id,
        f"🔑 *Sizning shaxsiy API keyingiz:*\n\n"
        f"`{api_key}`\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 *Python da ishlatish:*\n\n"
        f"```python\n"
        f"from openai import OpenAI\n\n"
        f"client = OpenAI(\n"
        f"    api_key=\"{api_key}\",\n"
        f"    base_url=\"{API_BASE}/v1\"\n"
        f")\n"
        f"response = client.chat.completions.create(\n"
        f"    model=\"asliddin-fast\",\n"
        f"    messages=[{{\"role\":\"user\",\"content\":\"Salom!\"}}]\n"
        f")\n"
        f"print(response.choices[0].message.content)\n"
        f"```\n\n"
        f"🌐 *Endpoint:* `{API_BASE}/v1`\n"
        f"📋 *Modellar:* `/v1/models`\n\n"
        f"⚠️ _Keyni xavfsiz saqlang!_",
        reply_markup=kb
    )

# ═══════════════════════ ESLATMALAR ════════════════════════════════
@bot.message_handler(commands=["note"])
def note_cmd(message):
    text = message.text.replace("/note", "").strip()
    if not text:
        set_mode(message.from_user.id, "note_add")
        bot.send_message(message.chat.id,
            "📋 *Eslatma qo'shish*\n\nEslatma matnini yozing:",
            reply_markup=back_btn()
        )
        return
    title   = text[:30] + "..." if len(text) > 30 else text
    content = text
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("INSERT INTO notes (user_id, title, content) VALUES (?,?,?)",
                     (message.from_user.id, title, content))
    bot.reply_to(message, f"✅ *Eslatma saqlandi:*\n\n_{title}_")

@bot.message_handler(commands=["notes"])
def notes_cmd(message):
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT id, title, created FROM notes WHERE user_id=? ORDER BY id DESC LIMIT 20",
            (message.from_user.id,)
        ).fetchall()
    if not rows:
        bot.send_message(message.chat.id, "📭 Sizda hali eslatma yo'q.\n\n`/note Matn` — yangi qo'shish")
        return
    kb = types.InlineKeyboardMarkup(row_width=1)
    for r in rows:
        kb.add(types.InlineKeyboardButton(f"📌 {r[1]}", callback_data=f"note_view:{r[0]}"))
    kb.add(types.InlineKeyboardButton("🗑 Hammasini o'chirish", callback_data="notes_clear"))
    bot.send_message(message.chat.id, f"📋 *Eslatmalaringiz ({len(rows)} ta):*", reply_markup=kb)

# ═══════════════════════ FEEDBACK ══════════════════════════════════
@bot.message_handler(commands=["feedback"])
def feedback_cmd(message):
    set_mode(message.from_user.id, "feedback")
    bot.send_message(message.chat.id,
        "💬 *Fikr-mulohaza*\n\nBot haqida fikringizni yozing — taklif, muammo yoki maqtov:",
        reply_markup=back_btn()
    )

# ═══════════════════════ TARJIMA ═══════════════════════════════════
@bot.message_handler(commands=["translate"])
def translate_cmd(message):
    text = message.text.replace("/translate", "").strip()
    if not text:
        set_mode(message.from_user.id, "translate")
        bot.send_message(message.chat.id,
            "📝 *Tarjima rejimi*\n\nTarjima qilmoqchi bo'lgan matnni yozing\n_(til avtomatik aniqlanadi)_",
            reply_markup=back_btn()
        )
        return
    _do_translate(message.chat.id, message.from_user.id, text)

def _do_translate(chat_id, user_id, text):
    msg = bot.send_message(chat_id, "⏳ Tarjima qilinmoqda...")
    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "system",
                "content": "Sen professional tarjimonsan. Berilgan matnni o'zbek tiliga tarjima qil (agar o'zbek tilida bo'lsa inglizchaga). Faqat tarjimani ber, izoh qo'shma."
            }, {"role": "user", "content": text}],
            max_tokens=1000
        )
        answer = resp.choices[0].message.content.strip()
        bot.edit_message_text(
            f"📝 *Tarjima:*\n\n{answer}",
            chat_id, msg.message_id
        )
    except Exception as e:
        bot.edit_message_text(f"❌ Xatolik: {e}", chat_id, msg.message_id)

# ═══════════════════════ OB-HAVO ═══════════════════════════════════
@bot.message_handler(commands=["weather"])
def weather_cmd(message):
    city = message.text.replace("/weather", "").strip() or "Toshkent"
    _get_weather(message.chat.id, city)

def _get_weather(chat_id, city):
    msg = bot.send_message(chat_id, f"⏳ {city} ob-havosi aniqlanmoqda...")
    search_result = web_search(f"{city} ob-havo bugun harorat")
    if search_result:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "system",
                "content": "Ob-havo ma'lumotlaridan foydalanib, qisqa va chiroyli ob-havo hisobotini o'zbek tilida ber. Emoji ishlat."
            }, {"role": "user", "content": f"{city} ob-havosi:\n{search_result}"}],
            max_tokens=300
        )
        bot.edit_message_text(resp.choices[0].message.content, chat_id, msg.message_id)
    else:
        bot.edit_message_text("❌ Ob-havo ma'lumotini ololmadim.", chat_id, msg.message_id)

# ═══════════════════════ KALKULYATOR ═══════════════════════════════
@bot.message_handler(commands=["calc"])
def calc_cmd(message):
    expr = message.text.replace("/calc", "").strip()
    if not expr:
        bot.reply_to(message, "🧮 Misol: `/calc 2 + 2 * 10`")
        return
    try:
        # Xavfsiz hisoblash
        allowed = set("0123456789+-*/().% ")
        if all(c in allowed for c in expr):
            result = eval(expr)
            bot.reply_to(message, f"🧮 *{expr} = {result}*")
        else:
            # AI ga berish
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": f"Hisobla: {expr}. Faqat javobni ber."}],
                max_tokens=100
            )
            bot.reply_to(message, f"🧮 {resp.choices[0].message.content}")
    except:
        bot.reply_to(message, "❌ Hisoblashda xatolik.")

# ═══════════════════════ RASM YARATISH ═════════════════════════════
def generate_image(chat_id, user_id, prompt):
    msg = bot.send_message(chat_id, "🎨 *Rasm yaratilmoqda...*\n\n_Bu 10-30 soniya olishi mumkin_")
    try:
        # O'zbek promptni inglizchaga
        translate_resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "system",
                "content": "Translate this image description to English for DALL-E. Only return the translation."
            }, {"role": "user", "content": prompt}],
            max_tokens=200
        )
        eng_prompt = translate_resp.choices[0].message.content.strip()

        img_resp = client.images.generate(
            model="dall-e-3",
            prompt=eng_prompt,
            size="1024x1024",
            quality="standard",
            n=1,
        )
        img_url = img_resp.data[0].url
        bot.delete_message(chat_id, msg.message_id)
        bot.send_photo(chat_id, img_url,
            caption=f"🎨 *Yaratilgan rasm*\n\n📝 _{prompt}_"
        )
    except Exception as e:
        bot.edit_message_text(f"❌ Rasm yaratishda xatolik: {e}", chat_id, msg.message_id)

# ═══════════════════════ PDF → WORD ════════════════════════════════
@bot.message_handler(content_types=["document"])
def handle_document(message):
    upsert_user(message)
    doc = message.document

    if doc.mime_type == "application/pdf":
        loading = bot.reply_to(message, "⏳ *PDF qayta ishlanmoqda...*")
        p_path = f"p_{message.from_user.id}.pdf"
        d_path = f"d_{message.from_user.id}.docx"
        try:
            file_info   = bot.get_file(doc.file_id)
            downloaded  = bot.download_file(file_info.file_path)
            with open(p_path, "wb") as f:
                f.write(downloaded)
            cv = Converter(p_path)
            cv.convert(d_path)
            cv.close()
            with open(d_path, "rb") as f:
                bot.send_document(message.chat.id, f,
                    caption="✅ *PDF → Word konvertatsiya muvaffaqiyatli!*"
                )
        except Exception as e:
            bot.reply_to(message, f"❌ Xatolik: {e}")
        finally:
            for p in [p_path, d_path]:
                if os.path.exists(p):
                    os.remove(p)
            try:
                bot.delete_message(message.chat.id, loading.message_id)
            except:
                pass

    elif doc.mime_type and doc.mime_type.startswith("text/"):
        # Matnli fayl — AI tahlil qiladi
        try:
            file_info  = bot.get_file(doc.file_id)
            downloaded = bot.download_file(file_info.file_path)
            text = downloaded.decode("utf-8", errors="ignore")[:3000]
            bot.reply_to(message, "📄 *Fayl tahlil qilinmoqda...*")
            answer, _ = ask_ai(message.from_user.id,
                f"Quyidagi faylni tahlil qil va qisqacha xulosasini ber:\n\n{text}",
                use_search=False
            )
            bot.send_message(message.chat.id, f"📊 *Fayl tahlili:*\n\n{answer}")
        except Exception as e:
            bot.reply_to(message, f"❌ Fayl o'qishda xatolik: {e}")
    else:
        bot.reply_to(message, "📎 Bu fayl turini qo'llab-quvvatlamayman.\n\n✅ Qabul qilinadi: PDF, matnli fayllar")

# ═══════════════════════ RASM TAHLIL ═══════════════════════════════
@bot.message_handler(content_types=["photo"])
def handle_photo(message):
    upsert_user(message)
    mode = get_mode(message.from_user.id)
    caption = message.caption or ""

    loading = bot.reply_to(message, "🔍 *Rasm tahlil qilinmoqda...*")
    try:
        file_info  = bot.get_file(message.photo[-1].file_id)
        downloaded = bot.download_file(file_info.file_path)
        img_b64    = base64.b64encode(downloaded).decode("utf-8")

        prompt = caption if caption else "Bu rasmni tahlil qil va nimalar ko'rinishini batafsil tushuntir."

        resp = client.chat.completions.create(
            model="gpt-4o",
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}}
                ]
            }],
            max_tokens=1000,
        )
        answer = resp.choices[0].message.content.strip()
        bot.delete_message(message.chat.id, loading.message_id)
        bot.send_message(message.chat.id, f"🖼 *Rasm tahlili:*\n\n{answer}")
    except Exception as e:
        bot.edit_message_text(f"❌ Rasm tahlilida xatolik: {e}", message.chat.id, loading.message_id)

# ═══════════════════════ MENYU TUGMALARI ═══════════════════════════
@bot.message_handler(func=lambda m: m.text in [
    "🧠 AI Muloqot", "🌐 Web Qidiruv", "🎨 Rasm Yaratish",
    "📝 Tarjima", "💡 Kod Yozish", "📊 Tahlil",
    "📋 Eslatmalar", "🔑 API Key", "👤 Yaratuvchi",
    "🤖 Bot haqida", "⚙️ Sozlamalar", "🏠 Bosh menyu"
])
def menu_handler(message):
    upsert_user(message)
    u_id = message.from_user.id
    text = message.text

    if text == "🏠 Bosh menyu":
        set_mode(u_id, "chat")
        bot.send_message(message.chat.id, "🏠 *Bosh menyu*", reply_markup=main_menu())

    elif text == "🧠 AI Muloqot":
        set_mode(u_id, "chat")
        bot.reply_to(message, "🧠 *AI Muloqot rejimi*\n\nSavolingizni yozing — javob beraman!")

    elif text == "🌐 Web Qidiruv":
        set_mode(u_id, "search")
        bot.reply_to(message,
            "🌐 *Web Qidiruv rejimi*\n\nQidirmoqchi bo'lgan narsangizni yozing.\n"
            "_Internetdan real vaqtda ma'lumot topib beraman._"
        )

    elif text == "🎨 Rasm Yaratish":
        set_mode(u_id, "image")
        bot.reply_to(message,
            "🎨 *Rasm Yaratish rejimi*\n\nQanday rasm yaratishni xohlaysiz?\n\n"
            "_Misol: 'tog'lar orasida quyosh botishi', 'futuristik shahar kechasi'_"
        )

    elif text == "📝 Tarjima":
        set_mode(u_id, "translate")
        bot.reply_to(message,
            "📝 *Tarjima rejimi*\n\nMatnni yozing — til avtomatik aniqlanadi.\n"
            "_O'zbekcha → Inglizcha yoki boshqa tildan O'zbekchaga_"
        )

    elif text == "💡 Kod Yozish":
        set_mode(u_id, "code")
        bot.reply_to(message,
            "💡 *Kod Yozish rejimi*\n\nQanday kod kerakligini yozing.\n\n"
            "_Misol: 'Python da fayl o'qish kodi', 'JavaScript da login forma'_"
        )

    elif text == "📊 Tahlil":
        set_mode(u_id, "analyze")
        bot.reply_to(message,
            "📊 *Tahlil rejimi*\n\nMatn, ma'lumot yoki rasm yuboring — tahlil qilaman.\n"
            "_Rasm, matn, CSV, jadval — barchasi qabul qilinadi_"
        )

    elif text == "📋 Eslatmalar":
        notes_cmd(message)

    elif text == "🔑 API Key":
        _send_api_key(message)

    elif text == "👤 Yaratuvchi":
        creator_text = (
            "👑 *LOYIHA ASOSCHISI VA YARATUVCHISI*\n\n"
            "👨‍💻 *Asliddin Boboyev*\n"
            "Sun'iy Intellekt, Cloud Computing va Big Data Tadqiqotchisi\n\n"
            "🛡 *Professional Yo'nalishlar:*\n"
            "• *AI & Deep Learning:* Zamonaviy neyron tarmoqlarini qurish\n"
            "• *Cloud Infrastructure:* Docker, Kubernetes mutaxassisi\n"
            "• *Full-Stack Development:* Yuqori yuklamali tizimlar muhandisi\n"
            "• *Big Data Analysis:* Real vaqtda tahlil tizimlarini qurish\n\n"
            "🛠 *Texnologik Stack:*\n"
            "• *Languages:* Python, JavaScript, C++, SQL\n"
            "• *Frameworks:* FastAPI, Django, React, PyTorch\n"
            "• *DevOps:* AWS, Linux, CI/CD\n"
            "• *Database:* PostgreSQL, MySQL, MongoDB\n\n"
            "💡 *Loyiha Maqsadi:*\n"
            "O'zbek tili uchun maxsus moslashtirilgan AI yechimlarini yaratish va "
            "sun'iy intellekt imkoniyatlarini mahalliy foydalanuvchilarga yetkazish.\n\n"
            "🚀 *Hozirda:* Yangi avlod neyron tarmoqlari va bulutli texnologiyalar ustida izlanish"
        )
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(
            types.InlineKeyboardButton("📱 Telegram", url="https://t.me/boboyev_asliddin"),
            types.InlineKeyboardButton("🔧 GitHub",   url="https://github.com/asliddin20052106"),
            types.InlineKeyboardButton("🌐 Portfolio", url="https://asliddin20052106.github.io/asliddin/"),
        )
        bot.send_message(message.chat.id, creator_text, reply_markup=kb)

    elif text == "🤖 Bot haqida":
        bot.send_message(message.chat.id,
            "🤖 *Asliddin AI — Texnik Ma'lumot*\n\n"
            "🧠 *Qobiliyatlar:*\n"
            "• Har qanday savollarga javob\n"
            "• Real vaqtda internet qidiruvi\n"
            "• Rasm yaratish (DALL-E 3)\n"
            "• Rasm tahlil qilish (Vision AI)\n"
            "• 50+ tilda tarjima\n"
            "• Kod yozish va debugging\n"
            "• PDF → Word konvertatsiya\n"
            "• Shaxsiy eslatmalar\n"
            "• API key xizmati\n\n"
            "🏗 *Texnik Stack:*\n"
            "• Backend: Python + FastAPI\n"
            "• AI: Maxsus til modellari\n"
            "• Database: SQLite\n"
            "• Web Search: Tavily AI\n"
            "• Hosting: Railway\n\n"
            "📊 *Version:* 5.0 Professional\n"
            "👨‍💻 *Yaratuvchi:* Asliddin Boboyev"
        )

    elif text == "⚙️ Sozlamalar":
        mode_cmd(message)

# ═══════════════════════ CALLBACK ══════════════════════════════════
@bot.callback_query_handler(func=lambda c: True)
def callback_handler(call):
    data  = call.data
    u_id  = call.from_user.id
    bot.answer_callback_query(call.id)

    if data.startswith("mode_"):
        mode = data.replace("mode_", "")
        mode_names = {
            "chat": "🧠 Oddiy Suhbat",
            "code": "💡 Kod Yozish",
            "translate": "📝 Tarjima",
            "teacher": "🎓 O'qituvchi",
            "writer": "✍️ Yozuvchi",
            "science": "🔬 Ilmiy",
            "business": "💼 Biznes",
        }
        set_mode(u_id, mode)
        bot.edit_message_text(
            f"✅ *{mode_names.get(mode, mode)} rejimi yoqildi!*\n\nXohlagan narsangizni yozing.",
            call.message.chat.id, call.message.message_id
        )

    elif data == "cancel":
        set_mode(u_id, "chat")
        bot.delete_message(call.message.chat.id, call.message.message_id)

    elif data == "api_docs":
        bot.send_message(call.message.chat.id,
            f"📖 *API Qo'llanma:*\n\n"
            f"🔗 *Base URL:* `{API_BASE}/v1`\n\n"
            f"📋 *Modellar:*\n"
            f"• `asliddin-fast` — Tez va samarali\n"
            f"• `asliddin-smart` — Aqlli va kuchli\n"
            f"• `asliddin-mini` — Eng tez\n"
            f"• `asliddin-groq-fast` — Groq: juda tez\n"
            f"• `asliddin-gemini` — Google Gemini\n\n"
            f"📚 *Swagger Docs:* `{API_BASE}/docs`\n\n"
            f"💻 *JavaScript:*\n"
            f"```javascript\n"
            f"const resp = await fetch('{API_BASE}/v1/chat/completions', {{\n"
            f"  method: 'POST',\n"
            f"  headers: {{\n"
            f"    'Authorization': 'Bearer YOUR_KEY',\n"
            f"    'Content-Type': 'application/json'\n"
            f"  }},\n"
            f"  body: JSON.stringify({{\n"
            f"    model: 'asliddin-fast',\n"
            f"    messages: [{{role:'user',content:'Salom!'}}]\n"
            f"  }})\n"
            f"}});\n"
            f"```"
        )

    elif data.startswith("note_view:"):
        note_id = int(data.split(":")[1])
        with sqlite3.connect(DB_PATH) as conn:
            row = conn.execute("SELECT title, content, created FROM notes WHERE id=? AND user_id=?",
                               (note_id, u_id)).fetchone()
        if row:
            kb = types.InlineKeyboardMarkup()
            kb.add(types.InlineKeyboardButton("🗑 O'chirish", callback_data=f"note_del:{note_id}"))
            bot.send_message(call.message.chat.id,
                f"📌 *{row[0]}*\n\n{row[1]}\n\n_📅 {row[2][:16]}_",
                reply_markup=kb
            )

    elif data.startswith("note_del:"):
        note_id = int(data.split(":")[1])
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM notes WHERE id=? AND user_id=?", (note_id, u_id))
        bot.answer_callback_query(call.id, "✅ Eslatma o'chirildi!")
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except:
            pass

    elif data == "notes_clear":
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM notes WHERE user_id=?", (u_id,))
        bot.edit_message_text("✅ Barcha eslatmalar o'chirildi.", call.message.chat.id, call.message.message_id)

# ═══════════════════════ ADMIN BUYRUQLAR ═══════════════════════════
@bot.message_handler(commands=["users_count"])
def users_count(message):
    if message.from_user.id not in ADMIN_IDS:
        return
    with sqlite3.connect(DB_PATH) as conn:
        count  = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        active = conn.execute("SELECT COUNT(*) FROM users WHERE date(last_seen) >= date('now','-7 days')").fetchone()[0]
        msgs   = conn.execute("SELECT COUNT(*) FROM history WHERE role='user'").fetchone()[0]
    bot.reply_to(message,
        f"📊 *Admin Statistika:*\n\n"
        f"👥 Jami foydalanuvchilar: *{count}*\n"
        f"🟢 Oxirgi 7 kunda faol: *{active}*\n"
        f"💬 Jami xabarlar: *{msgs}*"
    )

@bot.message_handler(commands=["sendall"])
def send_all(message):
    if message.from_user.id not in ADMIN_IDS:
        bot.reply_to(message, "⛔ Faqat adminlar uchun!")
        return
    text = message.text.replace("/sendall", "").strip()
    if not text:
        bot.reply_to(message, "❌ Xabar matnini yozing!\n\nMisol: `/sendall Salom hammaga!`")
        return
    with sqlite3.connect(DB_PATH) as conn:
        users = conn.execute("SELECT user_id FROM users").fetchall()
    if not users:
        bot.reply_to(message, "📭 Hali hech qanday foydalanuvchi yo'q.")
        return
    success_count = 0
    fail_count    = 0
    status_msg    = bot.reply_to(message, f"📨 Xabar yuborilmoqda...\n0/{len(users)}")
    for i, user in enumerate(users):
        try:
            bot.send_message(user[0], text)
            success_count += 1
            if (i + 1) % 5 == 0:
                try:
                    bot.edit_message_text(f"📨 Xabar yuborilmoqda...\n{i+1}/{len(users)}",
                                          message.chat.id, status_msg.message_id)
                except:
                    pass
        except Exception as e:
            fail_count += 1
    try:
        bot.edit_message_text(
            f"📊 *Xabar yuborish yakunlandi!*\n\n"
            f"✅ Yuborildi: *{success_count}* ta\n"
            f"❌ Yuborilmadi: *{fail_count}* ta",
            message.chat.id, status_msg.message_id
        )
    except:
        pass

@bot.message_handler(commands=["block"])
def block_user(message):
    if message.from_user.id not in ADMIN_IDS:
        return
    try:
        target = int(message.text.split()[1])
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("UPDATE users SET is_blocked=1 WHERE user_id=?", (target,))
        bot.reply_to(message, f"✅ User {target} bloklandi.")
    except:
        bot.reply_to(message, "❌ Misol: `/block 123456789`")

# ═══════════════════════ ASOSIY HANDLER ════════════════════════════
@bot.message_handler(func=lambda m: True)
def chat_handler(message):
    upsert_user(message)
    u_id     = message.from_user.id
    username = message.from_user.first_name
    text     = message.text or ""

    # Bloklangan foydalanuvchi
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT is_blocked FROM users WHERE user_id=?", (u_id,)).fetchone()
    if row and row[0]:
        return

    # So'kinish filtri
    if u_id not in ADMIN_IDS and re.search(BAD_WORDS_PATTERN, text.lower()):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("UPDATE users SET warnings=warnings+1 WHERE user_id=?", (u_id,))
            w = conn.execute("SELECT warnings FROM users WHERE user_id=?", (u_id,)).fetchone()[0]
            if w >= 3:
                conn.execute("UPDATE users SET is_blocked=1 WHERE user_id=?", (u_id,))
        try:
            bot.delete_message(message.chat.id, message.message_id)
        except:
            pass
        bot.send_message(message.chat.id,
            f"⚠️ *Ogohlantirish {w}/3*\n\nIltimos, odobli muloqot qiling!\n"
            + ("🚫 *Hisobingiz bloklandi!*" if w >= 3 else "")
        )
        return

    log_user(u_id, username, text)

    # Yaratuvchi haqida
    if any(kw in text.lower() for kw in CREATOR_KEYWORDS):
        intent   = _detect_creator_intent(text)
        response = random.choice(CREATOR_RESPONSES[intent])
        bot.reply_to(message, response)
        return

    mode = get_mode(u_id)

    # Eslatma qo'shish
    if mode == "note_add":
        title = text[:40] + "..." if len(text) > 40 else text
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("INSERT INTO notes (user_id, title, content) VALUES (?,?,?)", (u_id, title, text))
        set_mode(u_id, "chat")
        bot.reply_to(message, f"✅ *Eslatma saqlandi!*\n\n_{title}_", reply_markup=main_menu())
        return

    # Feedback
    if mode == "feedback":
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("INSERT INTO feedback (user_id, text) VALUES (?,?)", (u_id, text))
        for admin in ADMIN_IDS:
            try:
                bot.send_message(admin, f"💬 *Yangi feedback:*\n\n👤 {username} ({u_id})\n\n{text}")
            except:
                pass
        set_mode(u_id, "chat")
        bot.reply_to(message, "✅ *Fikringiz uchun rahmat!*\n\nHabaringiz Asliddin Boboyevga yuborildi.", reply_markup=main_menu())
        return

    # Tarjima rejimi
    if mode == "translate":
        _do_translate(message.chat.id, u_id, text)
        return

    # Rasm yaratish
    if mode == "image":
        generate_image(message.chat.id, u_id, text)
        return

    # Web qidiruv rejimi
    if mode == "search":
        loading = bot.reply_to(message, "🔍 *Internetdan qidirilmoqda...*")
        search_result = web_search(text)
        if search_result:
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{
                    "role": "system",
                    "content": SYSTEM_PROMPT + "\n\nInternet natijalaridan foydalanib batafsil va chiroyli javob ber."
                }, {
                    "role": "user",
                    "content": f"Savol: {text}\n\nInternet natijalari:\n{search_result}"
                }],
                max_tokens=1500
            )
            answer = resp.choices[0].message.content
        else:
            answer = "❌ Internet dan ma'lumot topolmadim. Keyinroq urinib ko'ring."
        bot.delete_message(message.chat.id, loading.message_id)
        bot.send_message(message.chat.id, f"🌐 *Qidiruv natijasi:*\n\n{answer}")
        save_history(u_id, "user", text)
        save_history(u_id, "assistant", answer)
        return

    # Kod yozish rejimi
    if mode == "code":
        extra = "\n\nSen professional dasturchi sifatida kod yoz. Har doim kod bloki ichida ber va tushuntirma qo'sh."
    elif mode == "teacher":
        extra = "\n\nSen tajribali o'qituvchi sifatida tushuntir. Oddiy tilda, misollar bilan."
    elif mode == "writer":
        extra = "\n\nSen professional yozuvchi sifatida ijodiy va ta'sirchan matn yoz."
    elif mode == "science":
        extra = "\n\nSen ilmiy mutaxassis sifatida aniq va faktlarga asoslanib javob ber."
    elif mode == "business":
        extra = "\n\nSen biznes maslahatchi sifatida professional va amaliy maslahat ber."
    elif mode == "analyze":
        extra = "\n\nBerilgan ma'lumotni chuqur tahlil qil, xulosa va tavsiyalar ber."
    else:
        extra = ""

    # AI javob
    loading = bot.send_chat_action(message.chat.id, "typing")
    try:
        answer, searched = ask_ai(u_id, text, extra_system=extra)
        suffix = "\n\n🌐 _Internet dan yangilangan ma'lumot_" if searched else ""
        bot.reply_to(message, answer + suffix)
    except Exception as e:
        print(f"AI Error: {e}")
        bot.reply_to(message, "⚙️ Tizimda yuklama yuqori, birozdan so'ng urinib ko'ring.")

def _detect_creator_intent(text):
    t = text.lower()
    if any(w in t for w in ["texnik", "arxitektura", "qanday ishlaydi", "model", "neyron", "stack"]):
        return "technical"
    if any(w in t for w in ["nima uchun", "maqsad", "g'oya", "falsafa"]):
        return "philosophical"
    if any(w in t for w in ["yo'q", "noto'g'ri", "tan ol", "rostini ayt", "chatgpt"]):
        return "defensive"
    if any(w in t for w in ["batafsil", "to'liq", "kengroq", "qanday yaratilgan"]):
        return "detailed"
    return "simple"

# ═══════════════════════ ISHGA TUSHIRISH ═══════════════════════════
if __name__ == "__main__":
    init_db()
    print("=" * 60)
    print("🚀 ASLIDDIN AI v5.0 PROFESSIONAL — ISHGA TUSHDI")
    print("=" * 60)
    bot.infinity_polling(timeout=30, long_polling_timeout=20)
