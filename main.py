from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler
from telegram import BotCommand
from handlers import start, help_command, stats, handle_question, button
from user import add_user_commands
from config import TELEGRAM_TOKEN
import asyncio
from notification import start_scheduler
from user import start_scheduler

# متغير لتتبع حالة المجدول
notification_task = None

async def start_services(application):
    """تشغيل مجدول الإشعارات وإعداد الأوامر."""
    global notification_task
    if notification_task is None or notification_task.done():
        notification_task = asyncio.create_task(start_scheduler())
    
    # إعداد قائمة الأوامر في البوت
    commands = [
        BotCommand("start", "🚀 بدء استخدام البوت"),
        BotCommand("balance", "💰 عرض رصيدك الحالي"),
        BotCommand("dashboard", "📊 عرض لوحة التحكم")
    ]
    await application.bot.set_my_commands(commands)

async def start_services(application):
    """تشغيل مجدول الإشعارات وإعداد الأوامر."""
    global notification_task
    if notification_task is None or notification_task.done():
        notification_task = asyncio.create_task(start_scheduler())  # تشغيل مجدول إلغاء الطلبات


def main():
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    
    # إضافة الـ handlers الأساسية
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_question))
    
    # إضافة handlers الخاصة بـ user.py
    add_user_commands(application)
    
    # إضافة CallbackQueryHandler العام
    application.add_handler(CallbackQueryHandler(button, pattern="^(show_sources|new_ai_question|end_ai_session)$"))
    
    # تشغيل الخدمات بعد بدء التطبيق
    application.post_init = start_services
    
    # تشغيل البوت
    application.run_polling()

if __name__ == '__main__':
    main()
