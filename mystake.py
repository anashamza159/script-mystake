import os
import re
import base64
import logging

import requests
from telegram import Update
from telegram.ext import (
    Application, CommandHandler,
    MessageHandler, ContextTypes, filters
)

# ===== LOGGING =====
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ===== CONFIGURATION (من environment variables) =====
# صبّطهم فـ Termux قبل ما تجري:
#   export BOT_TOKEN="..."
#   export GITHUB_TOKEN="..."
#   export GITHUB_USERNAME="anashamza159"
#   export ADMIN_ID="8135760174"
BOT_TOKEN = os.environ.get("BOT_TOKEN")
GITHUB_USERNAME = os.environ.get("GITHUB_USERNAME", "anashamza159")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))

REPO = "script-mystake"
BRANCH = "main"
FILE_PATH = "intercept.js"

API = f"https://api.github.com/repos/{GITHUB_USERNAME}/{REPO}/contents/{FILE_PATH}"

waiting = set()


def github_headers():
    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }


def escape_md(text: str) -> str:
    """تهريب الرموز الخاصة فـ MarkdownV2"""
    escape_chars = r'_*[]()~`>#+-=|{}.!\\'
    return ''.join(f'\\{c}' if c in escape_chars else c for c in text)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    # نص عادي بلا parse_mode => ماكاينش مشكل ديال الرموز
    await update.message.reply_text(
        "🤖 GitHub Email Editor\n\n"
        "أرسل الإيميل الجديد مباشرة هنا لتغييره في الملف، أو استعمل:\n"
        "/setemail لتغيير الإيميل."
    )


async def setemail(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    waiting.add(update.effective_user.id)
    await update.message.reply_text("📧 صيفط الإيميل الجديد:")


async def handle_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != ADMIN_ID or user_id not in waiting:
        return

    email = update.message.text.strip()

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        await update.message.reply_text("❌ الإيميل غير صالح.")
        return

    waiting.discard(user_id)
    await update.message.reply_text("⏳ جاري التعديل فـ GitHub...")

    try:
        # 1. جلب الملف
        response = requests.get(API, headers=github_headers(), timeout=20)
        response.raise_for_status()
        data = response.json()

        b64_clean = data["content"].replace("\n", "")
        content = base64.b64decode(b64_clean).decode("utf-8")

        pattern = r'(?:const\s+E\s*=\s*"[^"]+"|atob\("[^"]+"\))'

        if not re.search(pattern, content):
            await update.message.reply_text(
                "❌ ما لقيتش متغير الإيميل فـ الملف.\n"
                'تأكد أن فيه const E="..." ولا atob("...").'
            )
            return

        email_b64 = base64.b64encode(email.encode()).decode()

        if "atob(" in content:
            new_content = re.sub(pattern, f'atob("{email_b64}")', content, count=1)
        else:
            new_content = re.sub(pattern, f'const E="{email}";', content, count=1)

        if new_content == content:
            await update.message.reply_text("ℹ️ الإيميل هو نفسه، ماكاين حتى تبديل.")
            return

        # 2. الحفظ
        payload = {
            "message": f"Update email to {email}",
            "content": base64.b64encode(new_content.encode("utf-8")).decode("ascii"),
            "sha": data["sha"],
            "branch": BRANCH,
        }

        result = requests.put(API, headers=github_headers(), json=payload, timeout=20)
        result.raise_for_status()

        # 3. إرسال الكود (مع تهريب صحيح لـ MarkdownV2)
        bookmarklet_code = (
            "javascript:fetch('https://raw.githubusercontent.com/"
            "anashamza159/script-mystake/main/intercept.js')"
            ".then(r=>r.text()).then(t=>eval(t))"
        )

        msg_text = (
            "✅ *تم تبديل الإيميل بنجاح فـ GitHub\\!*\n\n"
            f"📧 *الإيميل الجديد:* `{escape_md(email)}`\n\n"
            "👇 *هاهو الكود ديال الـ Bookmark، كليكي عليه باش يتنسخ:*\n\n"
            f"```javascript\n{bookmarklet_code}\n```"
        )

        await update.message.reply_text(msg_text, parse_mode="MarkdownV2")

    except requests.exceptions.RequestException as e:
        await update.message.reply_text(f"❌ مشكل فـ GitHub: {str(e)[:200]}")
    except Exception as error:
        await update.message.reply_text(f"❌ وقع خطأ: {str(error)[:300]}")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    """كيلوگي الأخطاء بدل ما يطيح البوت"""
    logger.error("Exception while handling an update:", exc_info=context.error)


def main():
    if not BOT_TOKEN or not GITHUB_TOKEN or not ADMIN_ID:
        print("❌ خاصك تصبّط BOT_TOKEN و GITHUB_TOKEN و ADMIN_ID فـ environment variables.")
        return

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("setemail", setemail))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_email))
    app.add_error_handler(error_handler)

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
