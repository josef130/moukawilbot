from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler
from telegram import BotCommand
from handlers import start, end, help_command, stats, handle_question, button, handle_admin_response, consultation_chat, request_consultation, end_consultation, expert
from user import add_user_commands
from config import TELEGRAM_TOKEN
import asyncio
from notification import start_scheduler
from user import start_scheduler
import sentry_sdk
from config import SENTRY_DSN
import requests

notification_task = None

# خذف الهوك لجميع السيرفيرات الأخرى
def delete_webhook():
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/deleteWebhook"
        response = requests.get(url)
        result = response.json()
        print("Webhook deleted:", result)
    except Exception as e:
        print("Error deleting webhook:", e)

sentry_sdk.init(
    dsn=SENTRY_DSN,
    # Add data like request headers and IP for users,
    # see https://docs.sentry.io/platforms/python/data-management/data-collected/ for more info
    send_default_pii=True,
)

async def start_services(application):
    global notification_task
    if notification_task is None or notification_task.done():
        notification_task = asyncio.create_task(start_scheduler())
    commands = [
        BotCommand("start", "🚀 بدء استخدام البوت"),
        BotCommand("end", "🛑 إنهاء الدردشة"),
        BotCommand("balance", "💰 عرض رصيدك الحالي"),
        BotCommand("dashboard", "📊 عرض لوحة التحكم"),
        BotCommand("expert", "🧑‍💼 استشارة خبير")
    ]
    await application.bot.set_my_commands(commands)

def main():
    delete_webhook()  # ⬅️ حذف الـ Webhook دائماً أولاً
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("end", end))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("stats", stats))

    application.add_handler(CallbackQueryHandler(handle_admin_response, pattern="^(approve|reject)_\d+$"))
    application.add_handler(CallbackQueryHandler(request_consultation, pattern="^request_consultation$"))
    application.add_handler(CallbackQueryHandler(end_consultation, pattern="^end_consultation$"))

    application.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, consultation_chat))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_question))
    application.add_handler(CommandHandler("expert", expert))

    add_user_commands(application)
    application.add_handler(CallbackQueryHandler(button, pattern="^(show_sources|new_ai_question|end_ai_session)$"))
    
    application.post_init = start_services
    application.run_polling()

if __name__ == '__main__':
    main()
