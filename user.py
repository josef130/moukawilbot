from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CommandHandler, CallbackContext, CallbackQueryHandler
from firebase_admin import db
import openai  # استيراد مكتبة OpenAI

DEFAULT_BALANCE = 100  # الرصيد الافتراضي لكل مستخدم جديد
AI_QUERY_COST = 10  # تكلفة البحث باستخدام OpenAI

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

# البحث المتقدم باستخدام OpenAI
async def advanced_search(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    user_data = await ensure_user_exists(user_id)
    balance = user_data.get('balance', 0)

    if balance < AI_QUERY_COST:
        await update.callback_query.message.reply_text("رصيدك غير كافٍ. يجب شحن رصيدك لاستخدام الخدمة.", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("شحن الرصيد", callback_data="recharge_balance")]
        ]))
        return

    # تخفيض الرصيد
    new_balance = balance - AI_QUERY_COST
    db.reference(f'bot_users/{user_id}/balance').set(new_balance)

    # تنفيذ البحث باستخدام OpenAI
    query = context.user_data.get('current_question', "")
    from openai_module import execute_openai_query  # يتم تنفيذ البحث في openai.py
    result = execute_openai_query(query)

    await update.callback_query.message.reply_text(f"نتيجة البحث المتقدم:
{result}\nرصيدك المتبقي: {new_balance} نقطة")

# تعديل الأزرار لتضمين "البحث المتقدم"
async def display_answer(update, context, result):
    global total_answers  # استخدم المتغير العام
    increment_answer_count()  # زيادة عدد الإجابات المقدمة

    original_question = result.get('question', 'السؤال غير متوفر')

    reply = (
        f"السؤال الأصلي: {original_question}\n\n"
        f"الإجابة:\n{result['answer']}\n"
        f"القسم: {result['category']}"
    )
    if result['source_link']:
        reply += f"\nالمصدر: <a href='{result['source_link']}'>رابط المصدر</a>"
    if result['video_url']:
        reply += f"\nشاهد: <a href='{result['video_url']}'>رابط الفيديو</a>"

    parts = split_message(reply, 1000)

    for part in parts:
        await update.callback_query.message.reply_text(part, parse_mode='HTML')

    if result['image_url']:
        await send_image(update.callback_query.message, result['image_url'])

    buttons = [
        [
            InlineKeyboardButton("بحث متقدم", callback_data='advanced_search'),
            InlineKeyboardButton("إجابة أخرى", callback_data='next_answer'),
            InlineKeyboardButton("انتهى", callback_data='end')
        ]
    ]
    reply_markup = InlineKeyboardMarkup(buttons)
    await update.callback_query.message.reply_text(f"رصيدك: {context.user_data.get('balance', DEFAULT_BALANCE)} نقطة\nهل هذه الإجابة مفيدة؟", reply_markup=reply_markup)

# إضافة الأوامر إلى البوت
def add_user_commands(application):
    application.add_handler(CommandHandler("balance", get_balance))
    application.add_handler(CommandHandler("account", show_account_dashboard))
    application.add_handler(CallbackQueryHandler(handle_account_buttons))
    application.add_handler(CallbackQueryHandler(advanced_search, pattern='advanced_search'))

# استدعاء الوظيفة في البرنامج الرئيسي (دمجها مع الكود الأصلي في main.py)
# قم بإضافة add_user_commands(application) إلى وظيفة main قبل application.run_polling().
