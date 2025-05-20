from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CommandHandler, CallbackContext, CallbackQueryHandler, Application, MessageHandler, filters, ContextTypes
from telegram.error import BadRequest, Forbidden
from firebase_admin import db
import datetime  # لاستعمال الوقت والتاريخ الحالي
from payment_manual import add_payment_handlers
from config import DEFAULT_BALANCE, ADMIN_ID, PAYMENT_TIMEOUT_HOURS,ANSWER_COST, MONTHLY_SUBSCRIPTION_POINTS, MONTHLY_SUBSCRIPTION_DURATION_DAYS, MONTHLY_SUBSCRIPTION_PRICE_DZD, PAYMENT_ACCOUNTS
from payment_manual import add_payment_handlers  # استيراد وظائف الدفع اليدوي
import time

# مساعدة التسجيل والتحقق من وجود المستخدم
async def ensure_user_exists(user_id):
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get()
    now = datetime.datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    added_daily_points = False

    if not user_data:
        user_data = {
            'balance': DEFAULT_BALANCE,
            'notification_number': 0,  # عدد الإشعارات المرسلة اليوم
            'last_notification_date': today_str,  # تاريخ آخر إشعار
            'last_daily_points_date': None
        }
        user_ref.set(user_data)
    else:
        if 'notification_number' not in user_data:
            user_ref.update({'notification_number': 0})
        if 'last_notification_date' not in user_data:
            user_ref.update({'last_notification_date': today_str})
        if 'last_daily_points_date' not in user_data:
            user_data['last_daily_points_date'] = None
            user_ref.update({'last_daily_points_date': None})
        # منطق النقاط اليومية
        balance = user_data.get('balance', DEFAULT_BALANCE)
        last_daily = user_data.get('last_daily_points_date')
        subscription_type = user_data.get('subscription_type', 'none')
        if balance == 0 and last_daily != today_str and subscription_type != 'monthly':
            user_data['balance'] = 10
            user_data['last_daily_points_date'] = today_str
            user_ref.update({'balance': 10, 'last_daily_points_date': today_str})
            added_daily_points = True
    # أرجع البيانات مع فلاغ
    return user_data, added_daily_points

# استدعاء الرصيد
async def get_balance(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    user_data, added_daily_points = await ensure_user_exists(user_id)
    balance = user_data.get('balance', DEFAULT_BALANCE)
    # تحقق من الاشتراك الشهري
    sub_validity = ''
    if user_data.get('subscription_type') == 'monthly':
        sub_end = user_data.get('subscription_end')
        try:
            sub_end_dt = datetime.datetime.fromisoformat(sub_end)
            sub_end_str = sub_end_dt.strftime('%d/%m/%Y %H:%M')
        except Exception:
            sub_end_str = sub_end or '---'
        sub_validity = f"\nصلاحية الاشتراك الشهري: {sub_end_str}"
    if added_daily_points:
        await update.message.reply_text(
            "🎁 تم منحك سؤالاً مجانياً اليوم (10 نقاط)!\n\nاستغل الفرصة وجرب الخدمة، وللاستفادة بدون حدود اشترك في الباقة الشهرية المميزة!\n\n🌟 اضغط على زر الاشتراك الشهري في لوحة التحكم.")
    await update.message.reply_text(f"رصيدك الحالي: {balance} نقطة{sub_validity}")

# لوحة الحساب الشخصي
async def show_account_dashboard(update: Update, context: CallbackContext, from_callback=False):
    user_id = update.effective_user.id
    user_data, added_daily_points = await ensure_user_exists(user_id)
    balance = user_data.get('balance', DEFAULT_BALANCE)
    sub_type, sub_points_used = await ensure_user_subscription(user_id)
    sub_status = ''
    sub_validity = ''
    if sub_type == 'monthly':
        sub_status = f"\n🟢 لديك اشتراك شهري: بدون حدود حتى نهاية الاشتراك."
        sub_end = user_data.get('subscription_end')
        try:
            sub_end_dt = datetime.datetime.fromisoformat(sub_end)
            sub_end_str = sub_end_dt.strftime('%d/%m/%Y %H:%M')
        except Exception:
            sub_end_str = sub_end or '---'
        sub_validity = f"\nصلاحية الاشتراك الشهري: {sub_end_str}"
    keyboard = [
        [InlineKeyboardButton("🌟 الاشتراك الشهري", callback_data="monthly_subscription")],
        [InlineKeyboardButton("💳 شحن الرصيد", callback_data="recharge_balance")],
        [InlineKeyboardButton("📜 سجل العمليات", callback_data="view_history")],
        [InlineKeyboardButton("💰 الرصيد الحالي", callback_data="current_balance")],
        [InlineKeyboardButton("🧑‍💼 استشارة خبير", callback_data="request_consultation")],
        [InlineKeyboardButton("❌ خروج", callback_data="exit")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    message_text = f"رصيدك الحالي: {balance} نقطة{sub_validity}{sub_status}\n\nاختر أحد الخيارات:"
    if added_daily_points:
        if from_callback:
            await update.callback_query.message.edit_text(
                "🎁 تم منحك سؤالاً مجانياً اليوم (10 نقاط)!\n\nاستغل الفرصة وجرب الخدمة، وللاستفادة بدون حدود اشترك في الباقة الشهرية المميزة!\n\n🌟 اضغط على زر الاشتراك الشهري في لوحة التحكم.",
                reply_markup=reply_markup)
        else:
            await update.message.reply_text(
                "🎁 تم منحك سؤالاً مجانياً اليوم (10 نقاط)!\n\nاستغل الفرصة وجرب الخدمة، وللاستفادة بدون حدود اشترك في الباقة الشهرية المميزة!\n\n🌟 اضغط على زر الاشتراك الشهري في لوحة التحكم.",
                reply_markup=reply_markup)
    if from_callback:
        await update.callback_query.message.edit_text(message_text, reply_markup=reply_markup)
    else:
        await update.message.reply_text(message_text, reply_markup=reply_markup)

# عرض سجل العمليات
async def view_history(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    user_ref = db.reference(f'bot_users/{user_id}/history')
    history = user_ref.get()

    if not history:
        try:
            await query.message.reply_text("❌ لا يوجد سجل عمليات حتى الآن.")
        except (BadRequest, Forbidden) as e:
            await query.message.reply_text("❌ لا يمكن إرسال الرسالة إلى المستخدم. يرجى التأكد من أن المستخدم قد بدأ محادثة مع البوت.")
        return

    history_message = "📜 سجل العمليات:\n\n"

    # التحقق من أن history هي قائمة من القواميس
    if isinstance(history, dict):
        for entry_id, entry in sorted(history.items(), key=lambda x: x[1].get('date', ''), reverse=True):
            entry_date = entry.get('date', 'غير معروف')
            entry_type = entry.get('type', 'غير معروف')
            entry_points = entry.get('points', 0)
            entry_description = entry.get('description', 'لا يوجد وصف')

            history_message += f"📅 التاريخ: {entry_date}\n"
            history_message += f"📝 النوع: {entry_type}\n"
            history_message += f"💰 النقاط: {entry_points}\n"
            history_message += f"📄 الوصف: {entry_description}\n"
            history_message += "------------------------\n"
    else:
        try:
            await query.message.reply_text("❌ بنية البيانات غير صحيحة. يرجى التحقق من Firebase.")
        except (BadRequest, Forbidden) as e:
            await query.message.reply_text("❌ لا يمكن إرسال الرسالة إلى المستخدم. يرجى التأكد من أن المستخدم قد بدأ محادثة مع البوت.")
        return

    try:
        await query.message.reply_text(history_message)
    except (BadRequest, Forbidden) as e:
        await query.message.reply_text("❌ لا يمكن إرسال الرسالة إلى المستخدم. يرجى التأكد من أن المستخدم قد بدأ محادثة مع البوت.")

# التعامل مع أزرار لوحة الحساب الشخصي
async def handle_account_buttons(update: Update, context: CallbackContext):
    query = update.callback_query
    user_id = update.effective_user.id
    user_data, added_daily_points = await ensure_user_exists(user_id)

    if query.data == "recharge_balance":
        # عرض خيارات الدفع الثلاثة
        keyboard = [
            [InlineKeyboardButton("🔄 الشحن اليدوي عبر الإدارة", callback_data="manual_recharge")],
            [InlineKeyboardButton("🎟️ قسيمة شراء", callback_data="voucher_recharge")],
            [InlineKeyboardButton("🎁 تحويل النقاط", callback_data="transfer_points")],
            [InlineKeyboardButton("❌ خروج", callback_data="exit")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("🔹 اختر طريقة شحن الرصيد:", reply_markup=reply_markup)

    elif query.data == "manual_recharge":
        keyboard = [
        [InlineKeyboardButton("📲 BaridiMob", callback_data="select_method_baridimob")],
        [InlineKeyboardButton("🅿️ PayPal", callback_data="select_method_paypal")],
        [InlineKeyboardButton("₿ Binance", callback_data="select_method_crypto")],
        [InlineKeyboardButton("🔙 رجوع", callback_data="back_to_dashboard")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("🔹 اختر طريقة الدفع:", reply_markup=reply_markup)

    elif query.data == "back_to_dashboard":
        await show_account_dashboard(update, context, from_callback=True)  # العودة إلى القائمة الرئيسية

    elif query.data == "voucher_recharge":
        await query.edit_message_text("🎟️ من فضلك , أدخل كود القسيمة:")
        context.user_data["waiting_for_voucher"] = True  # تفعيل وضع انتظار القسيمة

    elif query.data == "current_balance":
        balance = user_data.get('balance', DEFAULT_BALANCE)  # استخدام القيمة الافتراضية إذا لم يكن balance موجودًا
        await query.answer(f"رصيدك الحالي: {balance} نقطة", show_alert=True)  # إظهار إشعار بالمبلغ

    elif query.data == "exit":
        await query.message.delete()  # حذف الرسالة وأزرارها

    elif query.data == "back_to_dashboard":
        await show_account_dashboard(update, context)  # العودة إلى القائمة الرئيسية

    elif query.data == "view_history":
        await view_history(update, context)  # عرض سجل العمليات

    elif query.data == "transfer_points":
        await query.edit_message_text("🔹 أدخل اسم المستخدم الذي تريد الإرسال إليه:")
        context.user_data["waiting_for_receiver"] = True  # ← ✅ هذا هو المفتاح الصحيح
  
    elif query.data == "request_consultation":
        await request_consultation(update, context)    

    elif query.data == "monthly_subscription":
        account = PAYMENT_ACCOUNTS.get("baridimob", "غير متوفر")
        await query.edit_message_text(
            f"""✅ عرض خاص: 1000 دج لشهر كامل + أسبوع مجاني (30 يوم + 7 أيام مجانية)
💳 <b>طريقة الدفع:</b> 📲 بريدي موب
💰 <b>المبلغ:</b> {MONTHLY_SUBSCRIPTION_PRICE_DZD} دج
🟢 <b>الاشتراك الشهري:</b> العادي  - أسئلة بدون حدود.
📅 <b>المدة:</b> 30 يوم ( + 7 أيام هدية مجانية لأول مرة)

📌 <b>قم بالدفع إلى الحساب التالي:</b>
<pre>{account}</pre>

💡 <i>انسخ الحساب أعلاه وقم بالدفع، ثم اضغط على 'تأكيد الدفع' عند الانتهاء.</i>
⏳ سيتم التحقق من الدفع و يتم معالجة العملية في غضون 30 دقيقة 
🌟 بدفعك الاشتراك الشهري، أنت تساهم في دعم الخدمة ومواصلة تقديم خدمات مبتكرة ومفيدة للجميع. شكرًا لك! 🤍 
""",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ تأكيد الدفع", callback_data="confirm_monthly_payment")],
                [InlineKeyboardButton("❌ إلغاء", callback_data="cancel_monthly_payment")]
            ]),
            parse_mode="HTML"
        )
        return

    elif query.data == "confirm_monthly_payment":
        now = datetime.datetime.now().isoformat()
        user = update.effective_user
        user_id = user.id
        username = user.username or "بدون معرف"
        full_name = user.full_name or "بدون اسم"
        db.reference(f'monthly_subscriptions/{user_id}').set({
            'status': 'pending',
            'request_time': now
        })
        admin_message = (
            f"🔔 إشعار تأكيد استلام الدفع:\n"
            f"👤 المستخدم: {full_name}\n"
            f"📜 المعرف: @{username}\n"
            f"🆔 ID: {user_id}\n"
            f"💳 طريقة الدفع: 📲 بريدي موب\n"
            f"💰 المبلغ: {MONTHLY_SUBSCRIPTION_PRICE_DZD} دج\n"
            f"🟢  الاشتراك الشهري: العادي  - بدون حدود\n"
            f"📅 المدة: 30 يوم ( + 7 أيام هدية مجانية لأول مرة)\n"
            f"❗️ يرجى التأكيد أو الرفض"
        )
        keyboard = [[
            InlineKeyboardButton("✅ تأكيد", callback_data=f"admin_confirm_monthly_{user_id}"),
            InlineKeyboardButton("❌ رفض", callback_data=f"admin_reject_monthly_{user_id}")
        ]]
        await context.bot.send_message(chat_id=ADMIN_ID, text=admin_message, reply_markup=InlineKeyboardMarkup(keyboard))
        await query.edit_message_text(
            "⏳ تم إرسال طلب التأكيد إلى الإدارة، سيتم إشعارك عند الموافقة.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 رجوع", callback_data="back_to_dashboard")]
            ])
        )
        return

    elif query.data == "cancel_monthly_payment":
        user_id = update.effective_user.id
        db.reference(f'monthly_subscriptions/{user_id}').update({"status": "canceled"})
        await query.edit_message_text("❌ تم إلغاء طلب الاشتراك الشهري.")
        return

    elif query.data == "admin_confirm_monthly_":
        await handle_admin_monthly_subscription(update, context)

    elif query.data == "admin_reject_monthly_":
        await handle_admin_monthly_subscription(update, context)

    if added_daily_points:
        await query.answer(
            "🎁 تم منحك سؤالاً مجانياً اليوم (10 نقاط)! جرب الخدمة الآن أو اشترك في الباقة الشهرية للاستفادة بدون حدود.",
            show_alert=True)

# طلب اسم المستخدم وعدد النقاط
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_data, added_daily_points = await ensure_user_exists(user_id)
    user_text = update.message.text.strip()

    # إعلام المستخدم بالنقاط اليومية إذا أضيفت اليوم
    if added_daily_points and not (context.user_data.get("waiting_for_receiver") or context.user_data.get("waiting_for_points")):
        await update.message.reply_text(
            "🎁 تم منحك سؤالاً مجانياً اليوم (10 نقاط)!\n\nاستغل الفرصة وجرب الخدمة، وللاستفادة بدون حدود اشترك في الباقة الشهرية المميزة!\n\n🌟 اضغط على زر الاشتراك الشهري في لوحة التحكم.")

    if context.user_data.get("waiting_for_receiver"):
        receiver_input = user_text  # النص المدخل من المستخدم
        
        # إغلاق حالة waiting_for_receiver بعد إدخال اسم المستخدم أو ID
        context.user_data["waiting_for_receiver"] = False  # إيقاف انتظار اسم المستخدم

        # التحقق مما إذا كان المدخل رقمًا (ID) أم نصًا (Username)
        all_users = db.reference('bot_users').get() or {}

        if receiver_input.isdigit() and receiver_input in all_users:
            # إذا كان ID موجودًا في Firebase
            context.user_data["receiver_id"] = receiver_input
            receiver_username = all_users[receiver_input].get("username", "")
            context.user_data["receiver_username"] = receiver_username
        elif any(user.get("username", "").lower() == receiver_input.lower() for user in all_users.values()):
            # إذا كان اسم المستخدم موجودًا
            for uid, user in all_users.items():
                if user.get("username", "").lower() == receiver_input.lower():
                    context.user_data["receiver_id"] = uid
                    context.user_data["receiver_username"] = receiver_input.lower()
                    break
        else:
            await update.message.reply_text("❌ لم أتمكن من العثور على هذا المستخدم. تأكد من صحة اسم المستخدم أو ID.")
            context.user_data["waiting_for_receiver"] = True  # العودة لوضع الانتظار
            return

        # التحقق إذا كان receiver_username غير موجود أو "unknown"
        receiver = context.user_data.get("receiver_username", receiver_input)
        if receiver == "unknown" or not receiver:
            # إذا كان الـ username هو "unknown" أو فارغ، نعرض الـ ID بدلاً منه
            receiver = receiver_input

        # إذا كان المدخل صالحًا، ننتقل إلى انتظار النقاط
        await update.message.reply_text(f"🔹 أدخل عدد النقاط التي تريد إرسالها إلى {receiver}:")
        context.user_data["waiting_for_points"] = True  # تفعيل وضع انتظار النقاط
        return  # 🛑 لمنع أي معالجة أخرى للرسالة

    elif context.user_data.get("waiting_for_points"):
        try:
            points = int(user_text)
            if points <= 0:
                raise ValueError("عدد النقاط يجب أن يكون أكبر من الصفر.")

            context.user_data["points_to_transfer"] = points
            context.user_data["waiting_for_points"] = False
            context.user_data["failed_attempts"] = 0  # إعادة تعيين المحاولات الخاطئة

            # تأكيد عملية التحويل
            receiver = context.user_data.get("receiver_username", context.user_data.get("receiver_id"))
            # تحقق مما إذا كان الـ receiver هو ID أو username
            receiver_display = receiver if receiver != "unknown" else context.user_data.get("receiver_id", "unknown")
            keyboard = [
                [InlineKeyboardButton("✅ تأكيد", callback_data="confirm_transfer")],
                [InlineKeyboardButton("❌ إلغاء", callback_data="cancel_transfer")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.message.reply_text(f"🔹 هل أنت متأكد من أنك تريد إرسال {points} نقطة إلى {receiver_display}؟", reply_markup=reply_markup)
        except ValueError:
            context.user_data["failed_attempts"] = context.user_data.get("failed_attempts", 0) + 1
            if context.user_data["failed_attempts"] >= 3:
                await update.message.reply_text("❌ لقد تجاوزت الحد المسموح به من المحاولات الخاطئة. سيتم إلغاء العملية.")
                context.user_data.clear()
            else:
                await update.message.reply_text(f"❌ الإدخال غير صالح. لديك {3 - context.user_data['failed_attempts']} محاولات متبقية.")
        return  # 🛑 منع أي معالجة أخرى للرسالة

    from handlers import handle_question
    await handle_question(update, context)

async def confirm_transfer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    sender_username = update.effective_user.username  # الحصول على اسم المستخدم
    receiver_id = context.user_data.get("receiver_id")
    receiver_username = context.user_data.get("receiver_username")
    points_to_transfer = context.user_data.get("points_to_transfer")

    if not receiver_id:
        # 🔹 البحث عن المستخدم باستخدام اسم المستخدم إذا لم يتم إدخال ID
        all_users = db.reference('bot_users').get()
        for uid, user_data in all_users.items():
            if 'username' in user_data and user_data['username'].lower() == receiver_username:
                receiver_id = uid
                break

    if not receiver_id:
        await query.edit_message_text("❌ المستخدم الذي تحاول التحويل له غير موجود أو ليس لديه اسم مستخدم.")
        return

    if sender_username and sender_username.lower() == receiver_username:
        await query.edit_message_text("❌ لا يمكنك تحويل النقاط إلى نفسك.")
        return

    # 🔹 التحقق من الرصيد وإجراء التحويل
    sender_balance_ref = db.reference(f'bot_users/{user_id}/balance')
    receiver_balance_ref = db.reference(f'bot_users/{receiver_id}/balance')

    sender_balance = sender_balance_ref.get() or DEFAULT_BALANCE
    receiver_balance = receiver_balance_ref.get() or DEFAULT_BALANCE

    if sender_balance < points_to_transfer:
        await query.edit_message_text(f"❌ رصيدك غير كافٍ. لديك فقط {sender_balance} نقطة.")
        return

    # 🔹 تنفيذ التحويل
    try:
        sender_balance_ref.set(sender_balance - points_to_transfer)
        receiver_balance_ref.set(receiver_balance + points_to_transfer)

        # 🔹 تسجيل العملية في سجل المرسل والمستلم
        timestamp = datetime.datetime.now().isoformat()
        sender_history_ref = db.reference(f'bot_users/{user_id}/history')
        receiver_history_ref = db.reference(f'bot_users/{receiver_id}/history')

        sender_history_ref.push({
            'date': timestamp,
            'type': 'تحويل نقاط',
            'points': -points_to_transfer,
            'description': f'تم إرسال {points_to_transfer} نقطة إلى {receiver_username or receiver_id}'
        })
        receiver_history_ref.push({
            'date': timestamp,
            'type': 'استلام نقاط',
            'points': points_to_transfer,
            'description': f'تم استلام {points_to_transfer} نقطة من {sender_username}'
        })

        # 🔹 إعلام المرسل بنجاح العملية
        if receiver_username == "unknown" or receiver_username is None:
            receiver_display = f"{receiver_id}"  # إذا لم يكن للمستقبل يوزرنايم، نعرض الأيدي
        else:
            receiver_display = f"@{receiver_username}"

        await query.edit_message_text(f"✅ تم إرسال {points_to_transfer} نقطة إلى {receiver_display} بنجاح!")

        # 🔹 محاولة إرسال رسالة إلى المستقبل
        try:
            # إذا كان المرسل له اسم مستخدم
            sender_display = f"@{sender_username}" if sender_username else f"<a href='tg://user?id={user_id}'>حساب المرسل</a>"
            await context.bot.send_message(
                chat_id=receiver_id, 
                text=f"🎉 لقد استلمت {points_to_transfer} نقطة من {sender_display}.",
                parse_mode="HTML"
            )
        except (BadRequest, Forbidden):
            await query.edit_message_text(
                f"✅ تم إرسال {points_to_transfer} نقطة إلى @{receiver_username}، ولكن المستخدم لم يتمكن من استلام الرسالة لأنه لم يبدأ محادثة مع البوت أو قام بحظره."
                if receiver_username else f"✅ تم إرسال {points_to_transfer} نقطة إلى {receiver_id}، ولكن المستخدم لم يتمكن من استلام الرسالة لأنه لم يبدأ محادثة مع البوت أو قام بحظره."
            )
            
    except Exception as e:
        await query.edit_message_text(f"❌ حدث خطأ أثناء تنفيذ التحويل: {str(e)}")

    # 🔹 مسح بيانات التحويل من السياق
    context.user_data.clear()

# إلغاء عملية التحويل
async def cancel_transfer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    await query.edit_message_text("❌ تم إلغاء عملية التحويل.")
    context.user_data.clear()

async def check_pending_payments():
    """فحص الطلبات المعلقة وإلغاء الطلبات التي لم يتم الدفع لها بعد الوقت المحدد"""
    manual_payments_ref = db.reference('manual_payments')
    payments = manual_payments_ref.get()

    if not payments:
        return

    current_time = int(time.time())

    for user_id, payment in payments.items():
        if payment["status"] == "pending":
            payment_time = payment.get("timestamp", 0)
            elapsed_hours = (current_time - payment_time) / 3600

            if elapsed_hours >= PAYMENT_TIMEOUT_HOURS:
                # تحديث حالة الطلب إلى "canceled"
                manual_payments_ref.child(user_id).update({"status": "canceled"})

                # إرسال إشعار للإدارة والمستخدم
                await db.reference(f'bot_users/{user_id}/notifications').push({
                    "message": "❌ تم إلغاء طلب الشحن لعدم الدفع في الوقت المحدد.",
                    "timestamp": current_time
                })
                await context.bot.send_message(chat_id=user_id, text="❌ تم إلغاء طلب الشحن الخاص بك لعدم الدفع خلال 24 ساعة.")

                await context.bot.send_message(chat_id=ADMIN_ID, text=f"⚠️ تم إلغاء طلب الشحن الخاص بالمستخدم ID: {user_id} بسبب التأخير في الدفع.")

async def start_scheduler():
    """جدولة فحص الطلبات غير المدفوعة كل ساعة"""
    while True:
        await check_pending_payments()
        await asyncio.sleep(3600)  # التحقق كل ساعة

async def ensure_user_subscription(user_id):
    """
    يتأكد من وجود حقول الاشتراك الشهري في بيانات المستخدم ويحدثها إذا انتهت الفترة
    """
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get() or {}
    now = datetime.datetime.now()
    sub_type = user_data.get('subscription_type', 'none')
    sub_start = user_data.get('subscription_start')
    sub_end = user_data.get('subscription_end')
    sub_points_used = user_data.get('subscription_points_used', 0)

    # تحقق من انتهاء الاشتراك
    if sub_type != 'none' and sub_end:
        end_dt = datetime.datetime.fromisoformat(sub_end)
        if now > end_dt:
            # انتهى الاشتراك: أعد ضبط الحقول
            user_ref.update({
                'subscription_type': 'none',
                'subscription_start': None,
                'subscription_end': None,
                'subscription_points_used': 0
            })
            sub_type = 'none'
            sub_points_used = 0
    return sub_type, sub_points_used

async def start_monthly_subscription(user_id):
    """
    تفعيل أو تمديد الاشتراك الشهري للمستخدم
    """
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get() or {}
    now = datetime.datetime.now()
    sub_type = user_data.get('subscription_type', 'none')
    sub_end = user_data.get('subscription_end')
    # إذا كان الاشتراك الشهري نشطًا، أضف 30 يومًا إلى النهاية
    if sub_type == 'monthly' and sub_end:
        try:
            end_dt = datetime.datetime.fromisoformat(sub_end)
            if now <= end_dt:
                new_end = end_dt + datetime.timedelta(days=30)
                user_ref.update({'subscription_end': new_end.isoformat()})
                return
        except Exception:
            pass
    # إذا كان الاشتراك منتهيًا أو غير موجود، ابدأ اشتراكًا جديدًا لمدة 37 يومًا
    end = now + datetime.timedelta(days=MONTHLY_SUBSCRIPTION_DURATION_DAYS)
    user_ref.update({
        'subscription_type': 'monthly',
        'subscription_start': now.isoformat(),
        'subscription_end': end.isoformat(),
        'subscription_points_used': 0
    })

async def add_subscription_point(user_id, amount=1):
    """
    زيادة عدد النقاط المستخدمة في الاشتراك الشهري
    """
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get() or {}
    used = user_data.get('subscription_points_used', 0) + amount
    user_ref.update({'subscription_points_used': used})

# إضافة الأوامر إلى البوت
def add_user_commands(application):
    # 🔹 أضف هاندلر تأكيد/رفض الاشتراك الشهري من الأدمن أولاً
    application.add_handler(CallbackQueryHandler(handle_admin_monthly_subscription, pattern="^(admin_confirm_monthly_|admin_reject_monthly_).*$"))

    application.add_handler(CommandHandler("balance", get_balance))
    application.add_handler(CommandHandler("dashboard", show_account_dashboard))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    application.add_handler(CallbackQueryHandler(confirm_transfer, pattern="^confirm_transfer$"))
    application.add_handler(CallbackQueryHandler(cancel_transfer, pattern="^cancel_transfer$"))
    application.add_handler(CallbackQueryHandler(handle_account_buttons, pattern="^(recharge_balance|view_history|current_balance|exit|manual_recharge|voucher_recharge|transfer_points|confirm_transfer|cancel_transfer|back_to_dashboard|monthly_subscription|confirm_monthly_payment|cancel_monthly_payment)$"))

    # 🔹 إضافة دعم الدفع اليدوي
    add_payment_handlers(application)

# أضف طباعة debug في بداية دالة handle_admin_monthly_subscription
async def handle_admin_monthly_subscription(update: Update, context: CallbackContext):
    query = update.callback_query
    data = query.data
    if data.startswith("admin_confirm_monthly_"):
        user_id = data.split("_")[-1]
        await start_monthly_subscription(user_id)
        db.reference(f'monthly_subscriptions/{user_id}').update({"status": "approved"})
        await query.edit_message_text(f"✅ تم تفعيل الاشتراك الشهري للمستخدم ID: {user_id} بنجاح.")
        user_ref = db.reference(f'bot_users/{user_id}')
        sub_end_raw = user_ref.get().get('subscription_end', '---')
        try:
            sub_end_dt = datetime.datetime.fromisoformat(sub_end_raw)
            sub_end_str = sub_end_dt.strftime('%d/%m/%Y %H:%M')
        except Exception:
            sub_end_str = sub_end_raw
        await context.bot.send_message(
            chat_id=user_id,
            text=f"🎉 تم تفعيل اشتراكك الشهري بنجاح! يمكنك الآن الاستفادة من إجابات غير محدودة إلى غاية {sub_end_str}."
        )
    elif data.startswith("admin_reject_monthly_"):
        user_id = data.split("_")[-1]
        db.reference(f'monthly_subscriptions/{user_id}').update({"status": "rejected"})
        await query.edit_message_text(f"❌ تم رفض طلب الاشتراك الشهري للمستخدم ID: {user_id}.")
        await context.bot.send_message(chat_id=user_id, text="❌ تم رفض طلب اشتراكك الشهري. يرجى التواصل مع الإدارة.")

async def show_monthly_subscription(update, context):
    account = PAYMENT_ACCOUNTS.get("baridimob", "غير متوفر")
    await update.message.reply_text(
        f"""✅ عرض خاص: 1000 دج لشهر كامل + أسبوع مجاني (30 يوم + 7 أيام مجانية)
💳 <b>طريقة الدفع:</b> 📲 بريدي موب
💰 <b>المبلغ:</b> {MONTHLY_SUBSCRIPTION_PRICE_DZD} دج
🟢 <b>الاشتراك الشهري:</b> العادي  - أسئلة بدون حدود.
📅 <b>المدة:</b> 30 يوم ( + 7 أيام هدية مجانية لأول مرة)

📌 <b>قم بالدفع إلى الحساب التالي:</b>
<pre>{account}</pre>

💡 <i>انسخ الحساب أعلاه وقم بالدفع، ثم اضغط على 'تأكيد الدفع' عند الانتهاء.</i>
⏳ سيتم التحقق من الدفع و يتم معالجة العملية في غضون 30 دقيقة 
🌟 بدفعك الاشتراك الشهري، أنت تساهم في دعم الخدمة ومواصلة تقديم خدمات مبتكرة ومفيدة للجميع. شكرًا لك! 🤍 
""",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ تأكيد الدفع", callback_data="confirm_monthly_payment")],
            [InlineKeyboardButton("❌ إلغاء", callback_data="cancel_monthly_payment")]
        ]),
        parse_mode="HTML"
    )