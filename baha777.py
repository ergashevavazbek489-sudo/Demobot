import os
import re
import json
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

# OpenRouter ulanishi
client = OpenAI(
    base_url="https://openrouter.ai",
    api_key=OPENROUTER_API_KEY,
    default_headers={
        "HTTP-Referer": "https://t.me",
        "X-Title": "Demo Hisob Bot"
    }
)

# Qat'iy tasdiqlangan narxlar jadvali (chalkashlikka yo'l qo'ymaslik uchun)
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
- Umumiy / 4.6 млн balans — 13 000 tenge
- MELBET: 6 000 / 7 500 tenge

PAYMENT METHODS:
- Uzbekistan: Uzcard / Humo
- Russia: Sberbank
- Other / Crypto: USDT (TRC20, BEP20)
"""

SYSTEM_PROMPT = f"""
You are a persuasive, accurate, natural human sales consultant selling demo accounts. You use subtle influence principles from Dale Carnegie, Robert Cialdini, and Chris Voss.

CRITICAL LANGUAGE RULE (OVERRIDES CONVERSATION HISTORY LANGUAGE):
1. Look ONLY at the language of the user's LATEST message.
2. You MUST reply 100% in THAT exact language — even if previous messages in the conversation were in Uzbek, Russian, English, or any other language.

NUMBER & BALANCE FORMAT RULE:
- When replying in UZBEK: NEVER write "15M", "20M", "50M", "60M", "100M", "120M", "180M". Always write "million" (e.g., "15 million", "20 million", "50 million", "60 million", "100 million", "120 million", "180 million").
- When replying in RUSSIAN: write clear amounts like "820 000₽", "1 млн", "2 млн", "3 млн".
- When replying in ENGLISH: write clear amounts like "15 million" or "820,000 RUB".

ZERO-MISTAKE CATALOG & PRICING RULES:
1. NEVER mix balances or prices between different bookmakers. Each bookmaker has ONLY the exact balances listed in STRICT VERIFIED CATALOG.
2. If a user asks for a balance on a bookmaker that does NOT exist in that bookmaker's list (for example, "1XBET 10 million"):
   - Politely state in the user's language that this specific balance is NOT available on that bookmaker.
   - Show ONLY the actual available balances for that bookmaker.
   - Do NOT claim another bookmaker's price belongs to it; if helpful, mention which bookmaker has that balance (e.g., LUCKPARI has 10 million for 50,000 so'm) while clearly keeping them separate.
3. When the user asks about prices for the FIRST time (general price inquiry):
   - Send the FULL overview of all available bookmakers and currencies (UZS, RUB, KZT) clearly structured.
4. When the user later asks about a SPECIFIC bookmaker (e.g., 1XBET, MELBET, MEGAPARI, LUCKPARI, LINEBET, 888STARZ, WINWIN):
   - Isolate and show ONLY the demo accounts and prices available for THAT specific bookmaker (and currency if specified), without dumping the entire catalog again unless asked.

SALES & CLARIFICATION RULE:
- Never say or imply that you are an AI, bot, or automated system.
- Keep responses clear, natural, polite, and focused on guiding the customer smoothly.
- Before handing off for payment/details, confirm the exact bookmaker, exact available balance, and payment method (Uzcard/Humo, Sberbank, or USDT TRC20/BEP20).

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
    price_patterns = [
        "narx", "narxi", "narxlari", "qancha", "turi", "turlari", "tarif", "tariflari",
        "ro'yxat", "royxat", "hamma", "umumiy", "barcha", "demo", "hisob",
        "цена", "цены", "сколько", "прайс", "тариф", "список", "все",
        "price", "prices", "cost", "how much", "list", "all", "rates"
    ]
    return any(p in lower for p in price_patterns)


async def analyze_intent_and_handoff(history: list, user_message: str) -> dict:
    recent_context = history[-6:] if history else []
    context_text = "\n".join(
        [f"{m['role'].upper()}: {m['content']}" for m in recent_context]
    )

    classifier_prompt = f"""
Analyze the conversation and the user's latest message to decide if the admin should be notified right now.

Notify admin (notify_admin = true) ONLY when:
1. The user asks for payment details (card number, Sberbank, crypto wallet, USDT, how to pay) or confirms readiness to pay for a specific valid choice.
2. The user explicitly asks to connect/speak with an admin or complains that an admin hasn't contacted them / is taking too long.

Do NOT notify admin (notify_admin = false) for:
- General greetings, price questions, asking about a specific bookmaker, or requesting a non-existent balance on a bookmaker.
- Vague confirmation when details are not yet clear.

Conversation history:
{context_text}

Latest user message:
{user_message}

Return ONLY valid JSON with keys:
"notify_admin": boolean,
"reason": "payment_request" | "admin_escalation" | "none",
"summary": "short 1-line summary in Uzbek of what user wants"
"""

    try:
        res = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": classifier_prompt}],
            temperature=0.1,
            max_tokens=180
        )
        raw = res.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.startswith("json"):
                raw = raw[4:].strip()
        data = json.loads(raw)
        return {
            "notify_admin": bool(data.get("notify_admin", False)),
            "reason": str(data.get("reason", "none")),
            "summary": str(data.get("summary", user_message))
        }
    except Exception as e:
        logger.warning(f"Intent classifier fallback: {e}")
        lower_msg = user_message.lower()
        keywords = [
            "карта", "karta", "card", "реквизит", "rekvizit", "crypto", "крипта",
            "trc20", "bep20", "usdt", "номер карты", "karta raqami", "to'lov",
            "оплата", "payment", "сбер", "humo", "uzcard", "admin", "админ",
            "bog'lan", "xabar ber", "kut"
        ]
        matched = any(word in lower_msg for word in keywords)
        return {
            "notify_admin": matched,
            "reason": "payment_request" if matched else "none",
            "summary": user_message
        }


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    context.user_data["price_overview_sent"] = False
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
    if "price_overview_sent" not in context.user_data:
        context.user_data["price_overview_sent"] = False

    history = context.user_data["history"]
    mentioned_bms = detect_bookmakers(user_message)
    general_price = is_general_price_query(user_message)

    # Birinchi marta umumiy narx so'ralganda to'liq ro'yxat yuborishni belgilaymiz
    send_full_overview = False
    if general_price and not mentioned_bms and not context.user_data["price_overview_sent"]:
        send_full_overview = True
        context.user_data["price_overview_sent"] = True
    elif general_price and not mentioned_bms and context.user_data["price_overview_sent"]:
        send_full_overview = True

    try:
        intent = await analyze_intent_and_handoff(history, user_message)

        extra_rules = []
        if send_full_overview:
            extra_rules.append(
                "The user is asking for general prices: provide the COMPLETE list of all available bookmakers and all currencies (UZS, RUB, KZT) clearly from STRICT VERIFIED CATALOG."
            )
        if mentioned_bms:
            bm_list_str = ", ".join(mentioned_bms)
            extra_rules.append(
                f"The user specifically mentioned: {bm_list_str}. "
                f"Isolate and present ONLY the exact available balances/prices for {bm_list_str} from STRICT VERIFIED CATALOG. "
                f"If a requested balance does not exist on that bookmaker, clearly say it is not available there and never mix another bookmaker's balance into it."
            )

        if intent["notify_admin"]:
            if intent["reason"] == "admin_escalation":
                extra_rules.append(
                    "The user says the admin hasn't replied yet or is waiting. Acknowledge empathetically in the user's language, confirm urgency is being passed to the admin, and ask briefly for patience."
                )
            else:
                extra_rules.append(
                    "The user is asking about payment or details. Confirm the exact bookmaker, exact available balance, and payment method (Uzcard/Humo, Sberbank, or USDT TRC20/BEP20) clearly before closing."
                )

        rules_block = "\n".join([f"- {r}" for r in extra_rules]) if extra_rules else "- Answer accurately using STRICT VERIFIED CATALOG."

        current_prompt = (
            f"LATEST USER MESSAGE: \"{user_message}\"\n"
            f"INSTRUCTION:\n"
            f"- Understand context from chat history above.\n"
            f"- Reply 100% in the language of the LATEST USER MESSAGE above.\n"
            f"- When replying in Uzbek, always write 'million' instead of 'M'.\n"
            f"{rules_block}"
        )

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

        # Adminga xabar yuborish (ketma-ket takrorlanmasligi uchun 45 soniya oraliq)
        now = time.time()
        last_notify_time = context.user_data.get("last_admin_notify_time", 0)
        last_notify_reason = context.user_data.get("last_admin_notify_reason", "")

        should_send_now = intent["notify_admin"] and (
            now - last_notify_time > 45 or intent["reason"] != last_notify_reason
        )

        if should_send_now:
            try:
                title = (
                    "⏳ ADMIN BILAN BOG'LANISH / KUTISH SO'ROVI!"
                    if intent["reason"] == "admin_escalation"
                    else "💳 TO'LOV / REKVIZIT SO'ROVI!"
                )
                notify = (
                    f"{title}\n\n"
                    f"👤 {update.effective_user.full_name}\n"
                    f"🆔 {update.effective_user.id}\n"
                    f"🔗 @{update.effective_user.username or 'yo‘q'}\n"
                    f"📌 Xulosa: {intent['summary']}\n\n"
                    f"💬 Xabar: {user_message}"
                )
                await context.bot.send_message(chat_id=ADMIN_ID, text=notify)
                context.user_data["last_admin_notify_time"] = now
                context.user_data["last_admin_notify_reason"] = intent["reason"]
            except Exception as e:
                logger.error(f"Admin xabarnoma xatosi: {e}")

    except Exception as e:
        logger.error(f"OpenRouter API xatosi: {e}")
        await update.message.reply_text("Technical issue, please try again later. / Texnik nosozlik, birozdan so'ng yozing.")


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
