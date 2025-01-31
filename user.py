from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CommandHandler, CallbackContext, CallbackQueryHandler
from firebase_admin import db

DEFAULT_BALANCE = 100  # الرصيد الافتراضي لكل مستخدم جديد

# مساعدة التسجيل والتحقق من وجود المستخدم
async def ensure_user_exists(user_id):
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get()
    
    if not user_data:
        user_data = {
            'balance': DEFAULT_BALANCE,
        }
        user_ref.set(user_data)
    return user_data

# استدعاء الرصيد
async def get_balance(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    user_data = await ensure_user_exists(user_id)
    
    balance = user_data.get('balance', 0)
    await update.message.reply_text(f"رصيدك الحالي: {balance} نقطة")

# لوحة الحساب الشخصي
async def show_account_dashboard(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    user_data = await ensure_user_exists(user_id)
    balance = user_data.get('balance', 0)
    
    keyboard = [
        [InlineKeyboardButton("إعادة شحن الرصيد", callback_data="recharge_balance")],
        [InlineKeyboardButton("عرض سجل العمليات", callback_data="view_history")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(f"رصيدك الحالي: {balance} نقطة", reply_markup=reply_markup)

# التعامل مع أزرار لوحة الحساب الشخصي
async def handle_account_buttons(update: Update, context: CallbackContext):
    query = update.callback_query
    user_id = update.effective_user.id
    user_data = await ensure_user_exists(user_id)

    if query.data == "recharge_balance":
        # مثال لإعادة شحن الرصيد (يجب تعديلها لاحقًا للمنطق المطلوب)
        new_balance = user_data.get('balance', 0) + 10  # إضافة 10 نقاط كمثال
        db.reference(f'bot_users/{user_id}/balance').set(new_balance)
        await query.edit_message_text(f"تمت إعادة شحن رصيدك. الرصيد الجديد: {new_balance} نقطة")
    
    elif query.data == "view_history":
        # عرض سجل العمليات كمثال (السجل غير مضاف في هذا الإصدار)
        await query.edit_message_text("سجل العمليات الخاص بك فارغ حاليًا.")

# خصم النقاط عند طرح سؤال
async def deduct_points(user_id, points=10):
    user_ref = db.reference(f'bot_users/{user_id}/balance')
    current_balance = user_ref.get()

    if current_balance is None:
        return None  # لا يوجد بيانات للمستخدم (يجب إنشاء حساب)

    if current_balance < points:
        return -1  # إشارة إلى أن الرصيد غير كافٍ

    new_balance = current_balance - points
    user_ref.set(new_balance)
    return new_balance

# إضافة الأوامر إلى البوت
def add_user_commands(application):
    application.add_handler(CommandHandler("balance", get_balance))
    application.add_handler(CommandHandler("account", show_account_dashboard))
    application.add_handler(CallbackQueryHandler(handle_account_buttons))

# استدعاء الوظيفة في البرنامج الرئيسي (دمجها مع الكود الأصلي في main.py)
# قم بإضافة add_user_commands(application) إلى وظيفة main قبل application.run_polling().
