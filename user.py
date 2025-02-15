from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CommandHandler, CallbackContext, CallbackQueryHandler, Application, MessageHandler, filters, ContextTypes
from telegram.error import BadRequest, Forbidden
from firebase_admin import db
import datetime  # لاستعمال الوقت والتاريخ الحالي
from payment_manual import add_payment_handlers
from config import DEFAULT_BALANCE, ADMIN_ID, PAYMENT_TIMEOUT_HOURS
from payment_manual import add_payment_handlers  # استيراد وظائف الدفع اليدوي
import time

# مساعدة التسجيل والتحقق من وجود المستخدم
async def ensure_user_exists(user_id):
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get()

    if not user_data:
        user_data = {
            'balance': DEFAULT_BALANCE,
            'notification_number': 0,  # عدد الإشعارات المرسلة اليوم
            'last_notification_date': datetime.datetime.now().strftime("%Y-%m-%d")  # تاريخ آخر إشعار
        }
        user_ref.set(user_data)
    else:
        if 'notification_number' not in user_data:
            user_ref.update({'notification_number': 0})
        if 'last_notification_date' not in user_data:
            user_ref.update({'last_notification_date': datetime.datetime.now().strftime("%Y-%m-%d")})

    return user_data

# استدعاء الرصيد
async def get_balance(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    user_data = await ensure_user_exists(user_id)
    
    balance = user_data.get('balance', DEFAULT_BALANCE)  # استخدام القيمة الافتراضية إذا لم يكن balance موجودًا
    await update.message.reply_text(f"رصيدك الحالي: {balance} نقطة")

# لوحة الحساب الشخصي
async def show_account_dashboard(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    user_data = await ensure_user_exists(user_id)
    balance = user_data.get('balance', DEFAULT_BALANCE)  # استخدام القيمة الافتراضية إذا لم يكن balance موجودًا

    keyboard = [
        [InlineKeyboardButton("💳 شحن الرصيد", callback_data="recharge_balance")],
        [InlineKeyboardButton("📜 سجل العمليات", callback_data="view_history")],
        [InlineKeyboardButton("💰 الرصيد الحالي", callback_data="current_balance")],
        [InlineKeyboardButton("🧑‍💼 استشارة خبير", callback_data="request_consultation")],
        [InlineKeyboardButton("❌ خروج", callback_data="exit")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(f"رصيدك الحالي: {balance} نقطة\n\nاختر أحد الخيارات:", reply_markup=reply_markup)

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
    user_data = await ensure_user_exists(user_id)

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
        [InlineKeyboardButton("❌ إلغاء", callback_data="cancel")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("🔹 اختر طريقة الدفع:", reply_markup=reply_markup)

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
        context.user_data["waiting_for_username"] = True  # تفعيل وضع انتظار اسم المستخدم

    elif query.data == "request_consultation":
        await request_consultation(update, context)    

# طلب اسم المستخدم وعدد النقاط
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("waiting_for_username"):
        username = update.message.text
        context.user_data["receiver_username"] = username
        context.user_data["waiting_for_username"] = False
        context.user_data["waiting_for_points"] = True
        context.user_data["failed_attempts"] = 0  # إعادة تعيين عدد المحاولات الخاطئة
        try:
            await update.message.reply_text(f"🔹 أدخل عدد النقاط التي تريد إرسالها إلى {username}:")
        except (BadRequest, Forbidden) as e:
            await update.message.reply_text("❌ لا يمكن إرسال الرسالة إلى المستخدم. يرجى التأكد من أن المستخدم قد بدأ محادثة مع البوت.")
        return

    elif context.user_data.get("waiting_for_points"):
        try:
            points = int(update.message.text)
            if points <= 0:
                raise ValueError("عدد النقاط يجب أن يكون أكبر من الصفر.")
            
            context.user_data["points_to_transfer"] = points
            context.user_data["waiting_for_points"] = False
            context.user_data["failed_attempts"] = 0  # إعادة تعيين عدد المحاولات الخاطئة

            # تأكيد عملية التحويل
            keyboard = [
                [InlineKeyboardButton("✅ تأكيد", callback_data="confirm_transfer")],
                [InlineKeyboardButton("❌ إلغاء", callback_data="cancel_transfer")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            try:
                await update.message.reply_text(f"🔹 هل أنت متأكد من أنك تريد إرسال {points} نقطة إلى {context.user_data['receiver_username']}؟", reply_markup=reply_markup)
            except (BadRequest, Forbidden) as e:
                await update.message.reply_text("❌ لا يمكن إرسال الرسالة إلى المستخدم. يرجى التأكد من أن المستخدم قد بدأ محادثة مع البوت.")
        except ValueError:
            # زيادة عدد المحاولات الخاطئة
            context.user_data["failed_attempts"] = context.user_data.get("failed_attempts", 0) + 1
            if context.user_data["failed_attempts"] >= 3:
                await update.message.reply_text("❌ لقد تجاوزت الحد المسموح به من المحاولات الخاطئة. سيتم العودة إلى وضع البحث بالذكاء الاصطناعي.")
                context.user_data.clear()  # إعادة تعيين حالة المستخدم
                # هنا يمكنك إضافة الكود اللازم للعودة إلى وضع البحث بالذكاء الاصطناعي
            else:
                await update.message.reply_text(f"❌ الإدخال غير صالح. لديك {3 - context.user_data['failed_attempts']} محاولات متبقية. الرجاء إدخال عدد صحيح موجب للنقاط.")
        return

    # إذا لم يكن المستخدم في وضع انتظار، يتم تجاهل الرسالة هنا
    # لأن handle_question في main.py سيتعامل معها

# تأكيد عملية التحويل
async def confirm_transfer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    sender_username = update.effective_user.username
    receiver_username = context.user_data.get("receiver_username").lower()
    points_to_transfer = context.user_data.get("points_to_transfer")

    if not receiver_username or not points_to_transfer:
        await query.edit_message_text("❌ بيانات التحويل غير مكتملة. يرجى المحاولة مرة أخرى.")
        return

    if sender_username == receiver_username:
        await query.edit_message_text("❌ لا يمكنك تحويل النقاط إلى نفسك.")
        return

    # 🔹 جلب جميع المستخدمين من Firebase
    all_users = db.reference('bot_users').get()
    receiver_id = None

    # 🔹 البحث عن المستخدم عبر username أو user_id
    for uid, user_data in all_users.items():
        if 'username' in user_data and user_data['username'].lower() == receiver_username:
            receiver_id = uid
            break

    if not receiver_id:
        await query.edit_message_text("❌ المستخدم الذي تحاول التحويل له غير موجود أو ليس لديه اسم مستخدم.")
        return

    # 🔹 التحقق من رصيد المرسل والمستقبل
    receiver_balance_ref = db.reference(f'bot_users/{receiver_id}/balance')
    receiver_balance = receiver_balance_ref.get()

    if receiver_balance is None:
        receiver_balance = DEFAULT_BALANCE  # إذا لم يكن لديه رصيد، يُعطى الرصيد الافتراضي

    sender_balance_ref = db.reference(f'bot_users/{user_id}/balance')
    sender_balance = sender_balance_ref.get()

    if sender_balance is None:
        await query.edit_message_text("❌ خطأ في جلب بيانات الرصيد. يرجى المحاولة لاحقًا.")
        return

    if sender_balance < points_to_transfer:
        await query.edit_message_text(f"❌ رصيدك غير كافٍ. رصيدك الحالي: {sender_balance} نقطة.")
        return

    # 🔹 تنفيذ التحويل
    try:
        sender_balance_ref.set(sender_balance - points_to_transfer)
        receiver_balance_ref.set(receiver_balance + points_to_transfer)  # إصلاح الحساب

        # 🔹 تسجيل العملية في سجل المرسل
        sender_history_ref = db.reference(f'bot_users/{user_id}/history')
        sender_history_ref.push({
            'date': datetime.datetime.now().isoformat(),
            'type': 'تحويل نقاط',
            'points': -points_to_transfer,
            'description': f'تم إرسال {points_to_transfer} نقطة إلى {receiver_username}'
        })

        # 🔹 تسجيل العملية في سجل المستقبل
        receiver_history_ref = db.reference(f'bot_users/{receiver_id}/history')
        receiver_history_ref.push({
            'date': datetime.datetime.now().isoformat(),
            'type': 'استلام نقاط',
            'points': points_to_transfer,
            'description': f'تم استلام {points_to_transfer} نقطة من {sender_username}'
        })

        # 🔹 إعلام المرسل بنجاح العملية
        await query.edit_message_text(f"✅ تم إرسال {points_to_transfer} نقطة إلى {receiver_username} بنجاح.")

        # 🔹 محاولة إرسال رسالة إلى المستقبل
        try:
            await context.bot.send_message(chat_id=receiver_id, text=f"🎉 لقد استلمت {points_to_transfer} نقطة من {sender_username}.")
        except (BadRequest, Forbidden):
            await query.edit_message_text(f"✅ تم إرسال {points_to_transfer} نقطة إلى {receiver_username}، ولكن المستخدم لم يتمكن من استلام الرسالة لأنه لم يبدأ محادثة مع البوت أو قام بحظره.")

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

# خصم النقاط عند طرح سؤال
async def deduct_points(user_id, points=10):
    user_ref = db.reference(f'bot_users/{user_id}/balance')
    current_balance = user_ref.get()

    if current_balance is None:
        current_balance = DEFAULT_BALANCE  # استخدام القيمة الافتراضية إذا لم يكن balance موجودًا
        user_ref.set(current_balance)

    if current_balance < points:
        return -1  # إشارة إلى أن الرصيد غير كافٍ

    new_balance = current_balance - points
    user_ref.set(new_balance)
    return new_balance  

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

# إضافة الأوامر إلى البوت
def add_user_commands(application):
    application.add_handler(CommandHandler("balance", get_balance))
    application.add_handler(CommandHandler("dashboard", show_account_dashboard))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    application.add_handler(CallbackQueryHandler(confirm_transfer, pattern="^confirm_transfer$"))
    application.add_handler(CallbackQueryHandler(cancel_transfer, pattern="^cancel_transfer$"))
    application.add_handler(CallbackQueryHandler(handle_account_buttons, pattern="^(recharge_balance|view_history|current_balance|exit|manual_recharge|voucher_recharge|transfer_points|confirm_transfer|cancel_transfer|back_to_dashboard)$"))

    # 🔹 إضافة دعم الدفع اليدوي
    add_payment_handlers(application)