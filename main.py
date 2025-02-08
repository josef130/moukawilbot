from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler
from telegram import BotCommand
from handlers import start, help_command, stats, handle_question, button
from user import add_user_commands
from config import TELEGRAM_TOKEN
import asyncio
from notification import start_scheduler

# دالة إعداد قائمة الأوامر في البوت (Bot Menu)
async def set_bot_commands(application):
    commands = [
        BotCommand("start", "🚀 بدء استخدام البوت"),
        BotCommand("balance", "💰 عرض رصيدك الحالي"),
        BotCommand("dashboard", "📊 عرض لوحة التحكم")
    ]
    await application.bot.set_my_commands(commands)

async def start_services(application):
    asyncio.create_task(start_scheduler())   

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
    
    # إعداد قائمة الأوامر عند بدء تشغيل البوت
    application.post_init = set_bot_commands


    # تشغيل مجدول الإشعارات بشكل متزامن
    application.post_init = start_services

    # تشغيل البوت
    application.run_polling()

if __name__ == '__main__':
    main()
