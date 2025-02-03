from utils import normalize_text
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database import log_user, get_user_count, load_stats, fetch_all_sections_from_firebase, log_question_ai, increment_answer_count, save_stats
from ai import get_ai_response
from media_utils import send_images_slideshow
from config import category_mapping
from user import deduct_points, show_account_dashboard  # استيراد وظائف خصم النقاط وعرض الحساب
from voucher import redeem_voucher  # استيراد دالة قسيمة الشراء
from user import handle_message  # استيراد وظيفة معالجة الرسائل
from firebase_admin import db  # استيراد مرجع قاعدة البيانات

total_answers = 0
open_ai_answers_count = 0

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await log_user(update)
    user_name = update.message.from_user.first_name
    await update.message.reply_text(f"السلام عليكم {user_name}, كيف يمكنني مساعدتك اليوم؟")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("أرسل سؤالك، وسأبحث لك عن الإجابة.")

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    load_stats()  # تحميل البيانات من Firebase
    
    global total_answers, open_ai_answers_count  
    stats_ref = db.reference('stats_number').get()
    
    if stats_ref is None:
        stats_ref = {}  # تأكد من وجود القيم كمصفوفة فارغة

    total_answers = int(stats_ref.get('total_answers', 0))
    open_ai_answers_count = int(stats_ref.get('open_ai_answers_count', 0))

    user_count = get_user_count()

    stats_message = (
        f"🔹 عدد المستخدمين الحاليين: {user_count}\n"
        f"📊 عدد الإجابات الكلية: {total_answers}\n"
        f"🤖 إجابات أوبن أي: {open_ai_answers_count}\n"
    )

    print(f"📌 عرض الإحصائيات بعد التحديث - إجمالي الإجابات: {total_answers}, إجابات OpenAI: {open_ai_answers_count}")

    await update.message.reply_text(stats_message)

async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """التعامل مع الأسئلة وإرسالها إلى الذكاء الاصطناعي مع خصم النقاط"""
    await log_user(update)
    user_id = update.message.from_user.id

    # تحميل الإحصائيات قبل تنفيذ أي عمليات
    load_stats()

    # التحقق من تحويل النقاط أو إدخال قسيمة
    if context.user_data.get("waiting_for_username") or context.user_data.get("waiting_for_points"):
        await handle_message(update, context)
        return
    
    if context.user_data.get("waiting_for_voucher"):
        context.user_data["waiting_for_voucher"] = False
        voucher_code = update.message.text.strip()
        await redeem_voucher(user_id, voucher_code, update, context)
        return

    # خصم النقاط قبل الإجابة
    new_balance = await deduct_points(user_id)
    if new_balance == -1:
        await update.message.reply_text("رصيدك غير كافٍ لطرح السؤال. يرجى إعادة شحن رصيدك.")
        await show_account_dashboard(update, context)
        return

    message = update.message.text.strip()
    loading_message = await update.message.reply_text("جاري البحث عن الإجابة...")

    # استدعاء الذكاء الاصطناعي
    await get_ai_response(update, context, message)
   
    # تحديث عدد الإجابات وحفظ الإحصائيات
    increment_answer_count(is_ai=True)
    save_stats()
    
    try:
        await loading_message.delete()
    except Exception as e:
        print(f"تعذر حذف رسالة التحميل: {e}")

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if context.user_data.get("sources_shown", False):
        if query.data == 'show_sources':
            return

    if query.data == 'show_sources':
        # ✅ إضافة رسالة "جاري عرض المصادر..."
        loading_message = await query.message.reply_text("جاري عرض المصادر...")

        sources = context.user_data.get('sources', [])
        video_urls = context.user_data.get('video_urls', [])
        image_urls = context.user_data.get('image_urls', [])

        reply = "**المصادر والمراجع:**\n"
        if sources:
            reply += "\n".join([f"- <a href='{src}'>رابط المصدر {i+1}</a>" for i, src in enumerate(sources[:3])])
        
        if len(video_urls) > 1:
            reply += "\n\n**🎥 الفيديوهات المرفقة:**\n"
            reply += "\n".join([f"- <a href='{url}'>رابط الفيديو {i+1}</a>" for i, url in enumerate(video_urls[:3])])

        if len(image_urls) > 1:
            await send_images_slideshow(query.message, image_urls)

        await query.message.reply_text(reply, parse_mode='HTML')

        # ✅ حذف رسالة "جاري عرض المصادر..." بعد عرض المحتوى
        try:
            await loading_message.delete()
        except Exception as e:
            print(f"تعذر حذف رسالة التحميل: {e}")

        context.user_data["sources_shown"] = True

        new_question_button = InlineKeyboardButton("🔄 سؤال آخر", callback_data='new_ai_question')
        end_button = InlineKeyboardButton("🚫 انتهى", callback_data='end_ai_session')
        reply_markup = InlineKeyboardMarkup([[end_button, new_question_button]])

        await query.edit_message_reply_markup(reply_markup=reply_markup)

    elif query.data == 'new_ai_question':
        context.user_data['ai_session'] = True
        context.user_data['ai_conversation'] = []
        await query.message.reply_text("تم إنهاء الجلسة السابقة. يمكنك الآن كتابة سؤالك الجديد.")
        await query.edit_message_reply_markup(reply_markup=None)

    elif query.data == 'end_ai_session':
        context.user_data['ai_session'] = False
        context.user_data['ai_conversation'] = []
        await query.message.reply_text("إذا احتجت أي شيء في المستقبل، لا تتردد في العودة! 😊 موفق في عملك. 🚀")
        await query.edit_message_reply_markup(reply_markup=None)


