from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler
from telegram import BotCommand
from handlers import start, end, help_command, stats, handle_question, button, handle_admin_response, consultation_chat, request_consultation, end_consultation, expert
from user import add_user_commands, show_monthly_subscription
from config import TELEGRAM_TOKEN
import asyncio
from notification import start_scheduler
from user import start_scheduler
import logging
import sentry_sdk
from config import SENTRY_DSN

notification_task = None

if SENTRY_DSN:
    try:
        sentry_sdk.init(dsn=SENTRY_DSN)
    except Exception as exc:
        logging.warning("Sentry initialization failed (%s). Monitoring disabled.", type(exc).__name__)

async def start_services(application):
    global notification_task
    if notification_task is None or notification_task.done():
        notification_task = asyncio.create_task(start_scheduler())
    commands = [
        BotCommand("start", "🚀 بدء استخدام البوت"),
        BotCommand("end", "🛑 إنهاء الدردشة"),
        BotCommand("subscription", "🌟 الاشتراك الشهري"),
        BotCommand("balance", "💰 عرض رصيدك الحالي"),
        BotCommand("dashboard", "📊 عرض لوحة التحكم"),
        BotCommand("expert", "🧑‍💼 استشارة خبير")
    ]
    await application.bot.set_my_commands(commands)

async def report_error(update, context):
    logging.error("Update failed (%s)", type(context.error).__name__)
    if update and update.effective_message:
        await update.effective_message.reply_text(
            "تعذر إتمام الطلب حاليًا. يرجى المحاولة لاحقًا."
        )

def main():
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    
    application.add_error_handler(report_error)
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("end", end))
    application.add_handler(CommandHandler("subscription", show_monthly_subscription))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("stats", stats))

    application.add_handler(CallbackQueryHandler(handle_admin_response, pattern=r"^(approve|reject)_\d+$"))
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
