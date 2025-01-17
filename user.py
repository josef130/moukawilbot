from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CommandHandler, CallbackContext, CallbackQueryHandler
from firebase_admin import db

DEFAULT_BALANCE = 100  # الرصيد الافتراضي لكل مستخدم جديد

# التحقق من وجود المستخدم أو تسجيله برصيد افتراضي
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

# خصم الرصيد
def deduct_points(user_id, points):
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get() or {}
    
    current_balance = user_data.get('balance', DEFAULT_BALANCE)
    if current_balance >= points:
        new_balance = current_balance - points
        user_ref.update({'balance': new_balance})
        return True
    return False

# إعادة شحن الرصيد
def recharge_balance(user_id, amount):
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get() or {}
    
    current_balance = user_data.get('balance', DEFAULT_BALANCE)
    new_balance = current_balance + amount
    user_ref.update({'balance': new_balance})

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
        # إعادة شحن الرصيد بمقدار محدد (يمكن تعديل المقدار لاحقًا أو إضافة منطق أكثر تفصيلًا)
        recharge_amount = 10  # كمثال، يتم شحن 10 نقاط
        recharge_balance(user_id, recharge_amount)
        new_balance = user_data.get('balance', 0) + recharge_amount
        await query.edit_message_text(f"تمت إعادة شحن رصيدك. الرصيد الجديد: {new_balance} نقطة")
    
    elif query.data == "view_history":
        # عرض سجل العمليات (يمكن تطويره لاحقًا لإظهار تفاصيل السجل)
        await query.edit_message_text("سجل العمليات الخاص بك فارغ حاليًا.")

# إضافة الأوامر إلى البوت
def add_user_commands(application):
    application.add_handler(CommandHandler("balance", get_balance))
    application.add_handler(CommandHandler("account", show_account_dashboard))
    application.add_handler(CallbackQueryHandler(handle_account_buttons))
