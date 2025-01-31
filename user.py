from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CommandHandler, CallbackContext, CallbackQueryHandler, Application
from firebase_admin import db, initialize_app, credentials
from datetime import datetime

DEFAULT_BALANCE = 100  # الرصيد الافتراضي لكل مستخدم جديد

# مساعدة التسجيل والتحقق من وجود المستخدم
async def ensure_user_exists(user_id):
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get()
    
    if not user_data:
        user_data = {
            'balance': DEFAULT_BALANCE,
            'history': {}  # إضافة حقل history كقاموس فارغ
        }
        user_ref.set(user_data)
    return user_data

# استدعاء الرصيد
async def get_balance(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    user_data = await ensure_user_exists(user_id)
    
    balance = user_data.get('balance', 0)
    await update.message.reply_text(f"رصيدك الحالي: {balance} نقطة")

# عرض لوحة الحساب الشخصي
async def show_account_dashboard(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    user_data = await ensure_user_exists(user_id)
    balance = user_data.get('balance', 0)

    keyboard = [
        [InlineKeyboardButton("💰 إعادة شحن الرصيد", callback_data="recharge_balance")],
        [InlineKeyboardButton("📜 عرض سجل العمليات", callback_data="view_history")],
        [InlineKeyboardButton("💳 الرصيد الحالي", callback_data="current_balance")],
        [InlineKeyboardButton("❌ خروج", callback_data="exit")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(f"رصيدك الحالي: {balance} نقطة\n\nاختر أحد الخيارات:", reply_markup=reply_markup)

# عرض سجل العمليات
async def view_history(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()  # إعلام المستخدم بأن الطلب تم استلامه

    user_id = update.effective_user.id
    user_ref = db.reference(f'bot_users/{user_id}/history')
    history = user_ref.get()

    if not history:
        await query.message.reply_text("❌ لا يوجد سجل عمليات حتى الآن.")
        return

    history_message = "📜 سجل العمليات:\n\n"

    # التحقق من أن history هي قائمة من القواميس
    if isinstance(history, dict):
        for entry_id, entry in history.items():
            if isinstance(entry, dict):  # التأكد من أن كل عنصر هو قاموس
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
        await query.message.reply_text("❌ بنية البيانات غير صحيحة. يرجى التحقق من Firebase.")
        return

    await query.message.reply_text(history_message)

# التعامل مع أزرار لوحة الحساب الشخصي
async def handle_account_buttons(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()  # إعلام المستخدم بأن الطلب تم استلامه

    user_id = update.effective_user.id
    user_data = await ensure_user_exists(user_id)

    if query.data == "recharge_balance":
        # عرض خيارات الدفع الثلاثة
        keyboard = [
            [InlineKeyboardButton("🔄 الشحن اليدوي عبر الإدارة", callback_data="manual_recharge")],
            [InlineKeyboardButton("🎟️ قسيمة شراء", callback_data="voucher_recharge")],
            [InlineKeyboardButton("💳 الدفع الإلكتروني", callback_data="online_payment")],
            [InlineKeyboardButton("❌ خروج", callback_data="exit")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("🔹 اختر طريقة إعادة الشحن:", reply_markup=reply_markup)

    elif query.data == "manual_recharge":
        await query.edit_message_text("🔹 يرجى التواصل مع الإدارة لإعادة شحن رصيدك.")

    elif query.data == "voucher_recharge":
        await query.edit_message_text("🎟️ من فضلك , أدخل كود القسيمة:")
        context.user_data["waiting_for_voucher"] = True  # تفعيل وضع انتظار القسيمة

    elif query.data == "current_balance":
        balance = user_data.get('balance', 0)
        await query.answer(f"رصيدك الحالي: {balance} نقطة", show_alert=True)  # إظهار إشعار بالمبلغ

    elif query.data == "exit":
        await query.message.delete()  # حذف الرسالة وأزرارها

    elif query.data == "back_to_dashboard":
        await show_account_dashboard(update, context)  # العودة إلى القائمة الرئيسية

    elif query.data == "view_history":
        await view_history(update, context)  # عرض سجل العمليات

# خصم النقاط عند طرح سؤال
async def deduct_points(user_id, points=10):
    user_ref = db.reference(f'bot_users/{user_id}/balance')
    history_ref = db.reference(f'bot_users/{user_id}/history')
    current_balance = user_ref.get()

    if current_balance is None:
        return None  # لا يوجد بيانات للمستخدم (يجب إنشاء حساب)

    if current_balance < points:
        return -1  # إشارة إلى أن الرصيد غير كافٍ

    new_balance = current_balance - points
    user_ref.set(new_balance)

    # تسجيل العملية في السجل
    history_entry = {
        'date': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        'type': 'خصم نقاط',
        'points': -points,
        'description': 'تم خصم النقاط لطرح سؤال'
    }
    history_ref.push().set(history_entry)  # استخدام push() لإضافة عنصر جديد

    return new_balance


# إضافة الأوامر إلى البوت
def add_user_commands(application):
    application.add_handler(CommandHandler("balance", get_balance))
    application.add_handler(CommandHandler("dashboard", show_account_dashboard))
    application.add_handler(CallbackQueryHandler(handle_account_buttons))