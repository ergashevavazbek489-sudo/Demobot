import os
import re
import logging
import time
from telegram import Update
from telegram.ext import Application, MessageHandler, CommandHandler, filters, ContextTypes
from openai import OpenAI

# Loglarni sozlash
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Railway Variables'dan kalitlarni olish
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
MODEL = os.getenv("MODEL", "openai/gpt-4o-mini").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "5542001718").strip())

if not TELEGRAM_TOKEN or not OPENROUTER_API_KEY:
    logger.error("DIQQAT: TELEGRAM_TOKEN yoki OPENROUTER_API_KEY kiritilmagan!")

# OpenRouter ulanishi (/api/v1 albatta bo'lishi kerak)
client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
    default_headers={
        "HTTP-Referer": "https://t.me",
        "X-Title": "Demo Hisob Bot"
    }
)

STRICT_CATALOG = """
STRICT VERIFIED CATALOG (DO NOT INVENT OR MIX BALANCES BETWEEN BOOKMAKERS):

UZBEKISTAN (UZS / so'm):
- MEGAPARI:
  * 15 million balans — 60 000 so'm
  * 60 million balans — 99 000 so'm
- LUCKPARI:
  * 10 million balans — 50 000 so'm
  * 20 million balans — 65 000 so'm
  * 60 million balans — 99 000 so'm
- 1XBET:
  * 50 million balans — 200 000 so'm
  * 120 million balans — 300 000 so'm
  (NOTE: 1XBET does NOT have a 10 million balance option. Never attach Luckpari's 10 million / 50,000 so'm to 1XBET.)
- MELBET:
  * 20 million balans — 85 000 so'm
  * 60 million balans — 145 000 so'm
  * 120 million balans — 200 000 so'm
- LINEBET:
  * 60 million balans — 180 000 so'm
- 888STARZ:
  * 50 million balans — 130 000 so'm
  * 100 million balans — 180 000 so'm
  * 180 million balans — 240 000 so'm
- WINWIN:
  * 25 million balans — 90 000 so'm

RUSSIA (RUB / рубль):
- 1XBET:
  * 820 000₽ balans — 2 250₽
- MELBET:
  * 500k balans — 1 450₽
  * 1 млн balans — 1 850₽
  * 2 млн balans — 2 550₽
  * 3 млн balans — 3 300₽
- 888STARZ:
  * 500k balans — 1 450₽
  * 1 млн balans — 1 850₽
  * 3 млн balans — 3 200₽

KAZAKHSTAN (KZT / тенге):
- 4.6 млн balans — 13 000 tenge
- MELBET: 6 000 / 7 500 tenge

PAYMENT METHODS:
- Uzbekistan: Uzcard / Humo
- Russia: Sberbank
- Other / Crypto: USDT (TRC20, BEP20)
"""

SYSTEM_PROMPT = f"""
You are a persuasive, accurate, natural human sales consultant selling demo accounts. You use subtle influence principles from Dale Carnegie, Robert Cialdini, and Chris Voss.

CRITICAL LANGUAGE RULE:
1. Look at the language of the user's LATEST message and reply 100% in THAT exact language (Uzbek, Russian, English, or any other language), even if earlier messages in the conversation were in another language.

NUMBER & BALANCE FORMAT RULE:
- When replying in UZBEK: NEVER write "15M", "20M", "50M", "60M", "100M", "120M", "180M". Always write "million" (e.g., "15 million", "20 million", "50 million", "60 million", "100 million", "120 million", "180 million").
- When replying in RUSSIAN: write clear amounts like "820 000₽", "1 млн", "2 млн", "3 млн".
- When replying in ENGLISH: write clear amounts like "15 million" or "820,000 RUB".

ZERO-MISTAKE CATALOG & PRICING RULES:
1. NEVER mix balances or prices between different bookmakers. Each bookmaker has ONLY the exact balances listed in STRICT VERIFIED CATALOG.
2. If a user asks for a balance on a bookmaker that is NOT in that bookmaker's list (for example, "1XBET 10 million"):
   - Clearly state in the user's language that this specific balance is NOT available on that bookmaker.
   - Show ONLY the actual available balances for that bookmaker.
   - Do NOT mix another bookmaker's balance/price into it.
3. When the user asks about prices generally (e.g. "Narxlar qanday?" / "Какие цены?" / "What are the prices?"):
   - Provide the FULL list of all bookmakers and currencies (UZS, RUB, KZT) clearly.
4. When the user asks about a SPECIFIC bookmaker (1XBET, MELBET, MEGAPARI, LUCKPARI, LINEBET, 888STARZ, WINWIN):
   - Isolate and show ONLY the available demo accounts and prices for THAT bookmaker.

SALES & CLARIFICATION RULE:
- Never say or imply that you are an AI, bot, or automated system.
- Do not rush to close the deal without clarifying what the customer actually wants (platform, balance, and payment method: Uzcard/Humo, Sberbank, or USDT TRC20/BEP20).
- When the user asks for payment details, card/wallet info, or says admin hasn't replied / is taking too long, let them know politely in their language that it is being passed to the admin.

PRODUCT KNOWLEDGE:
A demo account allows testing new strategies without risking real money, reducing psychological pressure, and getting comfortable working with a large balance.

{STRICT_CATALOG}
"""

BOOKMAKER_ALIASES = {
    "MEGAPARI": ["megapari", "мегапари"],
    "LUCKPARI": ["luckpari", "лакпари", "лукпари"],
    "1XBET": ["1xbet", "1x", "xbet", "хбет", "иксбет"],
    "MELBET": ["melbet", "мелбет"],
    "LINEBET": ["linebet", "лайнбет"],
    "888STARZ": ["888starz", "888", "starz", "старз"],
    "WINWIN": ["winwin", "win win", "винвин"],
}


def detect_bookmakers(text: str) -> list:
    lower = text.lower()
    found = []
    for canonical, aliases in BOOKMAKER_ALIASES.items():
        for alias in aliases:
            if re.search(r'(?<![a-z0-9а-яёўқғҳ])' + re.escape(alias) + r'(?![a-z0-9а-яёўқғҳ])', lower):
                found.append(canonical)
                break
    return found


def is_general_price_query(text: str) -> bool:
    lower = text.lower()
    patterns = [
        "narx", "narxi", "narxlari", "qancha", "turi", "turlari", "tarif", "tariflari",
        "ro'yxat", "royxat", "hamma", "umumiy", "barcha",
        "цена", "цены", "сколько", "прайс", "тариф", "список", "все",
        "price", "prices", "cost", "how much", "list", "all", "rates"
    ]
    return any(p in lower for p in patterns)


def should_notify_admin(text: str) -> bool:
    lower = text.lower()
    triggers = [
        "карта", "karta", "card", "реквизит", "rekvizit", "crypto", "крипта",
        "trc20", "bep20", "usdt", "номер карты", "karta raqami", "to'lov",
        "оплата", "payment", "сбер", "humo", "uzcard", "admin", "админ",
        "bog'lan", "xabar ber", "kut", "soat bo'ldi", "soat boldi", "olaman",
        "bering", "ha berin"
    ]
    return any(t in lower for t in triggers)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "Assalomu alaykum! / Здравствуйте! / Hello!\n\n"
        "Demo hisob bo'yicha maslahatchiman. Istalgan tilda yozing — oldingi gaplarni eslab qolgan holda, aynan siz yozgan tilda javob beraman!\n"
        "Пишите на любом языке — я помню контекст и отвечаю строго на языке вашего сообщения!\n"
        "Write in any language — I keep the context and reply strictly in the language of your message!"
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    user_message = update.message.text.strip()
    if user_message.startswith("/"):
        return

    await update.message.chat.send_action("typing")

    if "history" not in context.user_data:
        context.user_data["history"] = []

    history = context.user_data["history"]
    mentioned_bms = detect_bookmakers(user_message)
    general_price = is_general_price_query(user_message)
    notify_flag = should_notify_admin(user_message)

    extra_instructions = []
    if general_price and not mentioned_bms:
        extra_instructions.append(
            "Provide the COMPLETE overview of all available bookmakers and all currencies (UZS, RUB, KZT) from STRICT VERIFIED CATALOG."
        )
    if mentioned_bms:
        bm_str = ", ".join(mentioned_bms)
        extra_instructions.append(
            f"The user specifically asked about: {bm_str}. Show ONLY the exact available balances/prices for {bm_str} from STRICT VERIFIED CATALOG. "
            f"If a requested balance does not exist on that bookmaker, state clearly that it is not available there and never mix another bookmaker's balance into it."
        )
    if notify_flag:
        extra_instructions.append(
            "Clarify/confirm the exact bookmaker, balance, and payment method (Uzcard/Humo, Sberbank, or USDT TRC20/BEP20) if not yet clear, and let the user know in their language that it is being passed to the admin."
        )

    instr_text = "\n".join([f"- {x}" for x in extra_instructions]) if extra_instructions else "- Reply accurately using STRICT VERIFIED CATALOG."

    current_prompt = (
        f"LATEST USER MESSAGE: \"{user_message}\"\n"
        f"INSTRUCTION:\n"
        f"- Understand context from chat history above.\n"
        f"- Reply 100% in the language of the LATEST USER MESSAGE above.\n"
        f"- When replying in Uzbek, always write 'million' instead of 'M'.\n"
        f"{instr_text}"
    )

    try:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history + [
            {"role": "user", "content": current_prompt}
        ]

        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=0.25,
            max_tokens=900
        )

        first_choice = next(iter(response.choices))
        bot_reply = first_choice.message.content.strip()

        await update.message.reply_text(bot_reply)

        history.append({"role": "user", "content": user_message})
        history.append({"role": "assistant", "content": bot_reply})
        if len(history) > 12:
            history = history[-12:]
        context.user_data["history"] = history

        if notify_flag:
            now = time.time()
            last_time = context.user_data.get("last_admin_notify", 0)
            if now - last_time > 30:
                try:
                    notify = (
                        f"💳 TO'LOV / ADMIN SO'ROVI!\n\n"
                        f"👤 {update.effective_user.full_name}\n"
                        f"🆔 {update.effective_user.id}\n"
                        f"🔗 @{update.effective_user.username or 'yo‘q'}\n\n"
                        f"💬 {user_message}"
                    )
                    await context.bot.send_message(chat_id=ADMIN_ID, text=notify)
                    context.user_data["last_admin_notify"] = now
                except Exception as e:
                    logger.error(f"Admin xabarnoma xatosi: {e}")

    except Exception as e:
        logger.error(f"OpenRouter API xatosi: {e}")
        await update.message.reply_text("Texnik nosozlik yuz berdi. Birozdan so'ng qayta urinib ko'ring.")


def main():
    app = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .connect_timeout(60.0)
        .read_timeout(60.0)
        .write_timeout(60.0)
        .pool_timeout(60.0)
        .get_updates_read_timeout(60.0)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Bot 24/7 aqlli ko'p tilli rejimda ishga tushdi...")

    while True:
        try:
            app.run_polling(drop_pending_updates=True, timeout=60)
        except Exception as e:
            logger.error(f"Polling xatosi: {e}")
            time.sleep(10)


if __name__ == "__main__":
    main()
