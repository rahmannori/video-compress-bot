import os
import logging
import subprocess
import tempfile
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    filters, ContextTypes
)

logging.basicConfig(
    format="%(asctime)s - %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)

TOKEN = os.environ.get("TOKEN")
MAX_MB = int(os.environ.get("MAX_MB", "200"))


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "سلام! 👋\n\n"
        "من ربات فشرده‌ساز ویدیو هستم.\n"
        "ویدیو رو برام بفرست، من کم‌حجمش می‌کنم و می‌فرستم back.\n\n"
        "⚙️ تنظیمات: /settings"
    )


async def settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"حداکثر حجم فعلی: {MAX_MB} مگابایت\n"
        f"کیفیت فعلی: {context.user_data.get('quality', 'medium')}\n\n"
        "برای تغییر، از دکمه‌های زیر استفاده کن:"
    )


def compress(input_path: str, output_path: str, quality: str) -> bool:
    crf = {"low": "28", "medium": "23", "high": "18"}.get(quality, "23")
    cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-c:v", "libx264", "-preset", "veryfast",
        "-crf", crf,
        "-c:a", "aac", "-b:a", "128k",
        "-vf", "scale=trunc(min(iw\\,1280)/2)*2:-2",
        "-movflags", "+faststart",
        output_path
    ]
    try:
        subprocess.run(cmd, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return os.path.exists(output_path)
    except Exception as e:
        log.error(f"ffmpeg failed: {e}")
        return False


async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("⏳ دارم فشرده می‌کنم...")

    video = update.message.video
    quality = context.user_data.get("quality", "medium")

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.mp4")
        dst = os.path.join(tmp, "out.mp4")

        await video.get_file().download_to_drive(custom_path=src)

        ok = await context.bot.send_chat_action(
            chat_id=update.effective_chat.id,
            action="upload_video"
        )
        # ffmpeg is blocking -> run in thread
        import asyncio
        loop = asyncio.get_running_loop()
        ok = await loop.run_in_executor(None, compress, src, dst, quality)

        if not ok:
            await msg.edit_text("❌ فشرده‌سازی fail شد. یه بار دیگه امتحان کن.")
            return

        size_mb = os.path.getsize(dst) / (1024 * 1024)
        await msg.edit_text(f"✅ آماده شد! حجم: {size_mb:.1f} مگابایت")

        with open(dst, "rb") as f:
            await update.message.reply_video(
                video=f,
                caption=f"✅ فشرده شد — {size_mb:.1f} MB"
            )


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):

def main():
    if not TOKEN:
        raise RuntimeError("TOKEN is missing")

    webhook_secret = os.environ.get("WEBHOOK_SECRET")
    hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME")

    if not webhook_secret or not hostname:
        raise RuntimeError("Webhook configuration is missing")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("settings", settings))
    app.add_handler(MessageHandler(filters.VIDEO, handle_video))
    app.add_handler(
        MessageHandler(filters.Document.MimeType("video/"), handle_document)
    )

    app.run_webhook(
        listen="0.0.0.0",
        port=int(os.environ.get("PORT", "10000")),
        url_path=webhook_secret,
        webhook_url=f"https://{hostname}/{webhook_secret}",
        drop_pending_updates=True
    )


if __name__ == "__main__":
    main()

