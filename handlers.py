from utils import normalize_text
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database import log_user, get_user_count, load_stats, log_question_ai, increment_answer_count, save_stats
from ai import get_ai_response
from media_utils import send_images_slideshow
from config import category_mapping
from user import deduct_points, show_account_dashboard  # استيراد وظائف خصم النقاط وعرض الحساب
from voucher import redeem_voucher  # استيراد دالة قسيمة الشراء
from user import handle_message  # استيراد وظيفة معالجة الرسائل
from firebase_admin import db  # استيراد مرجع قاعدة البيانات
from config import CONSULTATION_COST, ADMIN_ID
from database import get_user_balance, deduct_user_points

active_consultations = {}  # {user_id: admin_id}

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
        stats_ref = {}
    total_answers = int(stats_ref.get('total_answers', 0))
    open_ai_answers_count = int(stats_ref.get('open_ai_answers_count', 0))
    user_count = get_user_count()
    stats_message = (
        f"🔹 عدد المستخدمين الحاليين: {user_count}\n"
        f"📊 عدد الإجابات الكلية: {total_answers}\n"
        f"🤖 إجابات أوبن أي: {open_ai_answers_count}\n"
    )
    print(f"عرض الإحصائيات - إجمالي الإجابات: {total_answers}, إجابات OpenAI: {open_ai_answers_count}")
    await update.message.reply_text(stats_message)

async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    if user_id in context.bot_data.get("active_consultations", {}):
        return
    message = update.message.text.strip()
    loading_message = await update.message.reply_text("🤖 جاري الإجابة...")
    await get_ai_response(update, context, message)
    try:
        await loading_message.delete()
    except Exception:
        pass

from database import set_expert_status, get_expert_status  # استيراد الدوال الجديدة

async def request_consultation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_username = update.effective_user.username or f"User{user_id}"

    # ✅ التحقق من حالة المستخدم في Firebase
    if get_expert_status(user_id) == "true":
        # ✅ حذف لوحة التحكم إذا كانت موجودة
        try:
            await update.callback_query.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass  # تجاهل أي خطأ إذا لم تكن هناك لوحة تحكم

        # ✅ إرسال رسالة واضحة للمستخدم بدلًا من إشعار سريع يختفي
        await update.callback_query.message.reply_text("❌ لديك استشارة جارية بالفعل! لا يمكنك تقديم طلب جديد حتى تنهي الاستشارة الحالية.")
        return

    try:
        await update.callback_query.message.delete()
    except Exception:
        pass

    # ✅ تعيين `expert_status = "true"` لمنع الطلبات المتكررة
    set_expert_status(user_id, "true")

    # ✅ إرسال الطلب إلى الأدمن
    await context.bot.send_message(
        ADMIN_ID,
        text=f"📢 طلب استشارة جديد من المستخدم {user_username}.",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ موافقة", callback_data=f"approve_{user_id}")],
            [InlineKeyboardButton("❌ رفض", callback_data=f"reject_{user_id}")]
        ])
    )

    # ✅ إرسال رسالة التأكيد للمستخدم وحفظ معرف الرسالة
    request_message = await context.bot.send_message(user_id, "⏳ تم إرسال طلبك، انتظر موافقة الإدارة.")
    context.bot_data[f"consultation_request_{user_id}"] = request_message.message_id

async def handle_admin_response(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    action, user_id = query.data.split("_")
    user_id = int(user_id)
    user_chat = await context.bot.get_chat(user_id)
    user_username = query.from_user.username
    if not user_username:
        user_username = f"User{user_id}"  # استخدام معرف المستخدم في حالة عدم توفر اسم المستخدم
    else:
        user_username = f"@{user_username}"  # إضافة "@" قبل اسم المستخدم

    if action == "approve":
      set_expert_status(user_id, "true")  # تأكيد أن المستخدم في حالة استشارة
      context.bot_data.setdefault("active_consultations", {})[user_id] = ADMIN_ID
      context.bot_data["active_consultations"][ADMIN_ID] = user_id

      # ✅ إنشاء زر إنهاء الاستشارة للأدمن والمستخدم
      keyboard = [[InlineKeyboardButton("🚫 إنهاء الاستشارة", callback_data="end_consultation")]]
      reply_markup = InlineKeyboardMarkup(keyboard)

      # ✅ حذف رسالة الطلب إن كانت موجودة
      request_message_id = context.bot_data.get(f"consultation_request_{user_id}")
      if request_message_id:
        try:
            await context.bot.delete_message(chat_id=user_id, message_id=request_message_id)
            del context.bot_data[f"consultation_request_{user_id}"]
        except Exception:
            pass

      # ✅ إرسال رسالة القبول مع زر إنهاء الاستشارة للمستخدم
      await context.bot.send_message(user_id, "✅ تم قبول استشارتك، يمكنك الآن الدردشة مباشرة مع المستشار.", reply_markup=reply_markup)

      # ✅ إرسال نفس الزر إلى الأدمن
      await context.bot.send_message(ADMIN_ID, f"📢 المستخدم {user_username} بدأ استشارة معك.", reply_markup=reply_markup)

      await query.message.edit_text("🟢 استشارة جارية مع المستخدم.")

    elif action == "reject":
      set_expert_status(user_id, "false")  # إرجاع الحالة إلى false للسماح بتقديم طلب جديد

      # حذف رسالة الطلب إذا كانت موجودة
      request_message_id = context.bot_data.get(f"consultation_request_{user_id}")
      if request_message_id:
        try:
            await context.bot.delete_message(chat_id=user_id, message_id=request_message_id)
            del context.bot_data[f"consultation_request_{user_id}"]
        except Exception:
            pass

      # إرسال إشعار الرفض للمستخدم
      await context.bot.send_message(user_id, "❌ تم رفض طلب الاستشارة الخاص بك من قبل الإدارة.")
      await query.message.edit_text("❌ تم رفض الطلب.")

async def consultation_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    new_balance = deduct_user_points(user_id, CONSULTATION_COST)
    if new_balance < 0:
        await update.message.reply_text("❌ انتهت نقاطك للاستشارة. سيتم إنهاء الجلسة تلقائيًا.")
        await end_consultation(update, context)
        return
    active_consultations = context.bot_data.get("active_consultations", {})
    def has_media(message):
        media_fields = ['photo', 'audio', 'voice', 'document', 'video', 'video_note', 'animation', 'sticker']
        return any(getattr(message, field, None) for field in media_fields)
    chat_id = update.effective_chat.id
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
    await handle_question(update, context)

async def end_consultation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = query.from_user.id
    user_username = query.from_user.username
    if not user_username:
        user_username = f"User{user_id}"  # استخدام معرف المستخدم في حالة عدم توفر اسم المستخدم
    else:
        user_username = f"@{user_username}"  # إضافة "@" قبل اسم المستخدم

    active_consultations = context.bot_data.get("active_consultations", {})

    if user_id in active_consultations:
        user_in_chat = active_consultations.get(ADMIN_ID)
        admin_id = active_consultations.pop(user_id, None)
        if admin_id:
            active_consultations.pop(admin_id, None)
            context.bot_data["active_consultations"] = active_consultations

        # ✅ تحديث حالة المستخدم في Firebase للسماح بطلب جديد
        set_expert_status(user_in_chat, "false")

        try:
            await query.message.edit_reply_markup(reply_markup=None)
            await context.bot.send_message(admin_id, f"🛑 المستخدم {user_username} أنهى الاستشارة. يمكنك الآن العودة للإجابات الذكية.")
        except Exception:
            pass

        await query.answer("🔚 تم إنهاء الاستشارة. يمكنك طلب استشارة جديدة الآن.")

    elif user_id == ADMIN_ID:
        user_in_chat = active_consultations.get(ADMIN_ID)
        if user_in_chat:
            active_consultations.pop(ADMIN_ID, None)
            active_consultations.pop(user_in_chat, None)
            context.bot_data["active_consultations"] = active_consultations

            # ✅ تحديث `expert_status` للمستخدم الذي كان في الاستشارة
            set_expert_status(user_in_chat, "false")

            try:
                await query.message.edit_reply_markup(reply_markup=None)
                await context.bot.send_message(user_in_chat, "🛑  تم إنهاء الاستشارة من المستشار، يمكنك طلب استشارة جديدة.")
            except Exception:
                pass

        await query.answer("✅ جميع الاستشارات مغلقة.")

async def expert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_username = update.effective_user.username
    if not user_username:
        user_username = f"User{user_id}"  # استخدام معرف المستخدم في حالة عدم توفر اسم المستخدم
    else:
        user_username = f"@{user_username}"  # إضافة "@" قبل اسم المستخدم

    # ✅ التحقق من حالة المستخدم في Firebase
    if get_expert_status(user_id) == "true":
        await update.message.reply_text("❌ لديك استشارة جارية بالفعل! لا يمكنك تقديم طلب جديد حتى تنهي الاستشارة الحالية.")
        return

    # ✅ تعيين `expert_status = "true"` لمنع الطلبات المتكررة
    set_expert_status(user_id, "true")

    # ✅ إرسال الطلب إلى الأدمن
    await context.bot.send_message(
        ADMIN_ID,
        text=f"📢 طلب استشارة جديد من المستخدم {user_username}.",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ موافقة", callback_data=f"approve_{user_id}")],
            [InlineKeyboardButton("❌ رفض", callback_data=f"reject_{user_id}")]
        ])
    )

    # ✅ إرسال رسالة التأكيد للمستخدم وحفظ معرف الرسالة
    request_message = await update.message.reply_text("⏳ تم إرسال طلبك، انتظر موافقة الإدارة.")
    context.bot_data[f"consultation_request_{user_id}"] = request_message.message_id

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
        await query.message.reply_text("إذا احتجت لأسئلة أخرى، لا تتردد في العودة 🚀،  ربي يوفقك 😊.")
        await query.edit_message_reply_markup(reply_markup=None)
