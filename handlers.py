from utils import normalize_text
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database import log_user, get_user_count, load_stats, log_question_ai, increment_answer_count, save_stats, deduct_points
from ai import get_ai_response
from media_utils import send_images_slideshow
from config import category_mapping
from user import show_account_dashboard  # استيراد وظائف خصم النقاط وعرض الحساب
from voucher import redeem_voucher  # استيراد دالة قسيمة الشراء
from user import handle_message  # استيراد وظيفة معالجة الرسائل
from firebase_admin import db  # استيراد مرجع قاعدة البيانات
from config import CONSULTATION_COST, ADMIN_ID
from database import set_expert_status, get_expert_status
import logging

active_consultations = {}  # {user_id: admin_id}

total_answers = 0
open_ai_answers_count = 0

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_name = update.effective_user.first_name

    # 🧼 إنهاء الجلسة القديمة
    context.user_data.clear()

    # 🧠 بدء جلسة جديدة
    context.user_data['ai_session'] = True
    context.user_data['ai_conversation'] = []

    await update.message.reply_text(f"السلام عليكم {user_name}, كيف يمكنني مساعدتك اليوم؟")

    try:
        await log_user(update)
    except Exception as exc:
        logging.warning("Could not register Telegram user (%s)", type(exc).__name__)

async def end(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['ai_session'] = False
    context.user_data['ai_conversation'] = []
    await update.message.reply_text("إذا احتجت لأسئلة أخرى، لا تتردد في العودة 🚀،  ربي يوفقك 😊.")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("أرسل سؤالك، وسأبحث لك عن الإجابة.")

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    load_stats()  # تحميل البيانات من Firebase
    global total_answers, open_ai_answers_count  
    stats_ref = db.reference('stats_number').get()
    if stats_ref is None:
        stats_ref = {}
    total_answers = int(stats_ref.get('total_answers', 0))
    open_ai_answers_count = int(stats_ref.get('open_ai_answers_count', 0))
    user_count = get_user_count()
    stats_message = (
        f"🔹 عدد المستخدمين الحاليين: {user_count}\n"
        f"📊 عدد الإجابات الكلية: {total_answers}\n"
        f"🤖 إجابات أوبن أي: {open_ai_answers_count}\n"
    )
    await update.message.reply_text(stats_message)

async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id

    # ✅ حذف الرسالة السابقة التي تحتوي على الأزرار إن وجدت
    if "last_message_id" in context.user_data:
        try:
            await context.bot.delete_message(chat_id=update.effective_chat.id, message_id=context.user_data["last_message_id"])
            del context.user_data["last_message_id"]
        except Exception as e:
            print(f"⚠️ لم يتم حذف الرسالة القديمة: {e}")

    if user_id in context.bot_data.get("active_consultations", {}):
        return
    
    # تحميل الإحصائيات قبل تنفيذ أي عمليات
    load_stats()

    # إضافة في بداية الدالة
    if update.message and update.message.text and update.message.text.strip().lower() in ["نعم", "yes", "أجل", "زيد", "عرض المزيد"]:
        from deepseek_ai import fetch_more_activities
        if context.user_data.get("last_question_type") == "activity_search":
            last_question = context.user_data.get("last_activity_question")
            skip = context.user_data.get("activity_skip", 5)
            more_results = fetch_more_activities(last_question, skip=skip, limit=5)
            context.user_data["activity_skip"] = skip + 5
            await update.message.reply_text(more_results)
            return

    # التحقق من تحويل النقاط أو إدخال قسيمة
    if any(key in context.user_data for key in ["waiting_for_username", "waiting_for_points", "waiting_for_receiver"]):
        await handle_message(update, context)
        return
    
    if context.user_data.get("waiting_for_voucher"):
        context.user_data["waiting_for_voucher"] = False
        voucher_code = update.message.text.strip()
        await redeem_voucher(user_id, voucher_code, update, context)
        return
    
    message = update.message.text.strip()
    try:
        loading_message = await update.message.reply_text("🤖 جاري الإجابة...")
    except Exception as e:
        logging.warning(f"⚠️ فشل في إرسال رسالة التحميل: {e}")
        loading_message = None

    # استدعاء الذكاء الاصطناعي
    await get_ai_response(update, context, message)

    # تحديث عدد الإجابات وحفظ الإحصائيات
    increment_answer_count(is_ai=True)
    save_stats()
    
    try:
        await loading_message.delete()
    except Exception:
        pass

async def request_consultation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_username = update.effective_user.username

    # إنشاء رابط المستخدم حسب توفر اليوزرنيم
    if user_username:
        profile_link = f"@{user_username}"
    else:
        profile_link = f"[User{user_id}](tg://user?id={user_id})"  # رابط مباشر للملف الشخصي

    # استرجاع حالة المستخدم من Firebase
    current_status = await get_expert_status(user_id)

    if current_status == "true":
        if update.message:
          await update.message.reply_text("❌ لديك استشارة جارية بالفعل!", reply_to_message_id=update.message.message_id)
        elif update.callback_query:
          await update.callback_query.message.edit_text("❌ لديك استشارة جارية بالفعل!")
        return
    
    # تحديث حالة المستخدم إلى "طلب استشارة قيد الانتظار"
    await set_expert_status(user_id, "true")

    try:
        await update.callback_query.message.delete()
    except Exception:
        pass
    await context.bot.send_message(
        ADMIN_ID,
        text=f"📢 طلب استشارة جديد من المستخدم {profile_link}.",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ موافقة", callback_data=f"approve_{user_id}")],
            [InlineKeyboardButton("❌ رفض", callback_data=f"reject_{user_id}")]
        ])
    )
    await context.bot.send_message(update.effective_user.id, "⏳ تم إرسال طلبك، انتظر موافقة الادارة.")

    # تحقق من أن `expert_order` تم تحديثها في Firebase
    new_status = await get_expert_status(user_id)

async def handle_admin_response(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    action, user_id = query.data.split("_")
    user_id = int(user_id)
    user_chat = await context.bot.get_chat(user_id)
    user_username = user_chat.username

    # إنشاء رابط المستخدم حسب توفر اليوزرنيم
    if user_username:
        profile_link = f"@{user_username}"
    else:
        profile_link = f"[User{user_id}](tg://user?id={user_id})"
    
    if action == "approve":
        context.bot_data.setdefault("active_consultations", {})[user_id] = ADMIN_ID
        context.bot_data["active_consultations"][ADMIN_ID] = user_id
        active_consultations[user_id] = ADMIN_ID  
        active_consultations[ADMIN_ID] = user_id  
        keyboard = [[InlineKeyboardButton("🚫 إنهاء الاستشارة", callback_data="end_consultation")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await set_expert_status(user_id, "false")
        await context.bot.send_message(user_id, "✅ تم قبول استشارتك، يمكنك الآن الدردشة مباشرة مع المستشار.", reply_markup=reply_markup)
        await context.bot.send_message(ADMIN_ID, f"📢 المستخدم {profile_link} بدأ استشارة معك.", reply_markup=reply_markup, parse_mode="Markdown")
        await query.message.edit_text("🟢 استشارة جارية مع المستخدم.")
    
    elif action == "reject":
        await set_expert_status(user_id, "false")  # إعادة الحالة إلى False
        # هنا يتم التعامل مع رفض الاستشارة
        await context.bot.send_message(user_id, "❌ تم رفض طلب الاستشارة الخاص بك من قبل الإدارة.")
        await query.message.edit_text(f"❌ تم رفض طلب {profile_link}.", parse_mode="Markdown")

from config import CONSULTATION_COST, ADMIN_ID
from database import deduct_points
import logging
from telegram import Update
from telegram.ext import ContextTypes

async def consultation_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    active_consultations = context.bot_data.get("active_consultations", {})

    # ✅ التحقق مما إذا كان المستخدم داخل استشارة نشطة قبل خصم `CONSULTATION_COST`
    if user_id in active_consultations and active_consultations[user_id] == ADMIN_ID:
        new_balance = deduct_points(user_id, deduction_type="consultation")
        if new_balance < 0:
            await update.message.reply_text("❌ ليس لديك نقاط كافية لمواصلة الاستشارة. سيتم إنهاء الجلسة.")
            await end_consultation(update, context)
            return  # 🚫 إنهاء الجلسة

        logging.info(f"✅ تم خصم {CONSULTATION_COST} نقطة من المستخدم {user_id}. الرصيد الجديد: {new_balance}")

    def has_media(message):
        media_fields = ['photo', 'audio', 'voice', 'document', 'video', 'video_note', 'animation', 'sticker']
        return any(getattr(message, field, None) for field in media_fields)

    chat_id = update.effective_chat.id

    # ✅ إرسال الرسائل إلى المستشار إذا كان المستخدم في استشارة نشطة
    if user_id in active_consultations and active_consultations[user_id] == ADMIN_ID:
        if has_media(update.message):
            await context.bot.forward_message(
                chat_id=ADMIN_ID,
                from_chat_id=chat_id,
                message_id=update.message.message_id
            )
        else:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"📩 {update.effective_user.first_name}: {update.message.text}"
            )
        return

    # ✅ إرسال الرسائل من المستشار إلى المستخدم أثناء الاستشارة
    if user_id == ADMIN_ID and ADMIN_ID in active_consultations:
        user_in_chat = active_consultations[ADMIN_ID]
        if has_media(update.message):
            await context.bot.forward_message(
                chat_id=user_in_chat,
                from_chat_id=chat_id,
                message_id=update.message.message_id
            )
        else:
            await context.bot.send_message(
                chat_id=user_in_chat,
                text=f"🧑‍💼 المستشار: {update.message.text}"
            )
        return

    # ✅ إذا لم يكن المستخدم في استشارة، يتم التعامل مع السؤال بشكل عادي (بدون خصم `CONSULTATION_COST`)
    await handle_question(update, context)

async def end_consultation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    user_username = query.from_user.username

    # تحديث حالة الاستشارة إلى False في Firebase
    await set_expert_status(user_id, "false")

    # إنشاء رابط المستخدم حسب توفر اليوزرنيم
    if user_username:
        profile_link = f"@{user_username}"
    else:
        profile_link = f"[User{user_id}](tg://user?id={user_id})"

    active_consultations = context.bot_data.get("active_consultations", {})
    if user_id in active_consultations and active_consultations[user_id] == ADMIN_ID:
        admin_id = active_consultations.pop(user_id, None)
        if admin_id is not None:
            active_consultations.pop(admin_id, None)
            context.bot_data["active_consultations"] = active_consultations
            try:
                await query.message.edit_reply_markup(reply_markup=None)
                await context.bot.send_message(admin_id, f"🛑 المستخدم {profile_link} أنهى الاستشارة. يمكنك الآن العودة للإجابات الذكية.", parse_mode="Markdown")
            except Exception:
                pass
        await context.bot.send_message(user_id, "🛑 تم إنهاء الاستشارة. يمكنك طلب استشارة جديدة الآن.")
    elif user_id == ADMIN_ID:
        user_in_chat = active_consultations.get(ADMIN_ID)
        if user_in_chat is not None:
            active_consultations.pop(ADMIN_ID, None)
            active_consultations.pop(user_in_chat, None)
            context.bot_data["active_consultations"] = active_consultations
            try:
                await query.message.edit_reply_markup(reply_markup=None)
                await context.bot.send_message(user_in_chat, "🛑  تم انهاء الاستشارة من المستشار , يمكنك العودة للإجابات الذكية .")
            except Exception:
                pass
        await context.bot.send_message(user_id, "❌ جميع الاستشارات مغلقة.")
    else:
        await context.bot.send_message(user_id, "❌ لا يوجد استشارة نشطة.")

    # تحقق من أن expert_order تم تحديثها في Firebase
    new_status = await get_expert_status(user_id)

async def expert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_username = update.effective_user.username

    # إنشاء رابط المستخدم حسب توفر اليوزرنيم
    if user_username:
        profile_link = f"@{user_username}"
    else:
        profile_link = f"[User{user_id}](tg://user?id={user_id})"

    active_consultations = context.bot_data.get("active_consultations", {})

    # التحقق مما إذا كان المستخدم لديه استشارة جارية بالفعل
    current_status = await get_expert_status(user_id)

    if current_status == "true":
        await update.message.reply_text("❌ لديك استشارة جارية بالفعل!")
        return

    # تحديث expert_order إلى "true" في Firebase
    await set_expert_status(user_id, "true")
    
    await context.bot.send_message(
        ADMIN_ID,
        text=f"📢 طلب استشارة جديد من المستخدم {profile_link}.",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ موافقة", callback_data=f"approve_{user_id}")],
            [InlineKeyboardButton("❌ رفض", callback_data=f"reject_{user_id}")]
        ])
    )
    await update.message.reply_text("⏳ تم إرسال طلبك، انتظر موافقة الادارة.")

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == 'show_sources':
        loading_message = await query.message.reply_text("جاري عرض المصادر...")
        sources = context.user_data.get('sources', [])
        video_urls = context.user_data.get('video_urls', [])
        image_urls = context.user_data.get('image_urls', [])
        reply = "**المصادر والمراجع:**\n"
        if sources:
            reply += "\n".join([f"- <a href='{src}'>رابط المصدر {i+1}</a>" for i, src in enumerate(sources)])
        if video_urls:
            reply += "\n\n**🎥 الفيديوهات المرفقة:**\n"
            reply += "\n".join([f"- <a href='{url}'>رابط الفيديو {i+1}</a>" for i, url in enumerate(video_urls)])
        if image_urls:
            reply += "\n\n**🖼 الصور المرفقة:**\n"
            await send_images_slideshow(query.message, image_urls)
        await query.message.reply_text(reply, parse_mode='HTML')
        try:
            await loading_message.delete()
        except Exception:
            pass
        context.user_data["sources_shown"] = True
    elif query.data == 'new_ai_question':
        context.user_data['ai_session'] = True
        context.user_data['ai_conversation'] = []
        await query.message.reply_text("تم إنهاء الجلسة السابقة. يمكنك الآن كتابة سؤالك الجديد.")
        await query.edit_message_reply_markup(reply_markup=None)
    elif query.data == 'end_ai_session':
        context.user_data['ai_session'] = False
        context.user_data['ai_conversation'] = []
        await query.message.reply_text("إذا احتجت لأسئلة أخرى، لا تتردد في العودة 🚀،  ربي يوفقك 😊.")
        await query.edit_message_reply_markup(reply_markup=None)
