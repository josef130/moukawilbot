from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackContext, CallbackQueryHandler
from firebase_admin import db
from config import DEFAULT_BALANCE, ADMIN_ID,  PAYMENT_ACCOUNTS, PAYMENT_ACCOUNTS, PAYMENT_METHODS  # استيراد طرق الدفع من config.py

import time  # لاستعمال دالة time.time()

EXCHANGE_RATE = {  # معدل تحويل النقاط
    "dzd": (1000, 200),  # 1000 دج = 200 نقطة
    "usd": (5, 200),  # 5 دولار = 200 نقطة
    "eur": (5, 200)  # 5 يورو = 200 نقطة
}

async def request_manual_recharge(update: Update, context: CallbackContext):
    keyboard = [[InlineKeyboardButton(name, callback_data=f"select_method_{key}")]
                for key, name in PAYMENT_METHODS.items()]
    keyboard.append([InlineKeyboardButton("❌ إلغاء", callback_data="cancel")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.callback_query.message.edit_text("🔹 اختر طريقة الدفع:", reply_markup=reply_markup)

async def select_payment_method(update: Update, context: CallbackContext):
    query = update.callback_query
    method_key = query.data.split("_")[-1]
    context.user_data["payment_method"] = method_key  # حفظ طريقة الدفع

    # 🔹 تحديد الأزرار حسب طريقة الدفع
    if method_key == "baridimob":
        keyboard = [
            [InlineKeyboardButton("1000 دج - 200 نقطة", callback_data="select_amount_dzd_1000")],
            [InlineKeyboardButton("2000 دج - 500 نقطة", callback_data="select_amount_dzd_2000")],
            [InlineKeyboardButton("4000 دج - 1000 نقطة", callback_data="select_amount_dzd_4000")],
        ]
    else:
        keyboard = [
            [InlineKeyboardButton("5 أورو - 200 نقطة", callback_data="select_amount_eur_5")],
            [InlineKeyboardButton("10 أورو - 500 نقطة", callback_data="select_amount_eur_10")],
            [InlineKeyboardButton("20 أورو - 1000 نقطة", callback_data="select_amount_eur_20")],
        ]

    keyboard.append([InlineKeyboardButton("🔙 رجوع", callback_data="manual_recharge")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(f"✅ اختر المبلغ المراد شحنه عن طريق {PAYMENT_METHODS[method_key]}", reply_markup=reply_markup)

import datetime
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackContext
from firebase_admin import db
from config import PAYMENT_ACCOUNTS, PAYMENT_METHODS

async def select_payment_amount(update: Update, context: CallbackContext):
    query = update.callback_query
    user = update.effective_user
    user_id = user.id

    # 🔍 التحقق مما إذا كان للمستخدم طلب شحن سابق في Firebase
    user_ref = db.reference(f'manual_payments/{user_id}')
    existing_payment = user_ref.get()

    if existing_payment:
        status = existing_payment.get("status")
        
        if status == "pending":
            await query.answer("⚠️ لديك طلب شحن معلق بالفعل. يرجى انتظار رد الإدارة قبل تقديم طلب جديد.", show_alert=True)
            return  
        elif status == "canceled":
            user_ref.delete()  # إزالة الطلب الملغى للسماح بطلب جديد

    # 🔹 استخراج تفاصيل المبلغ والعملة من callback_data
    data = query.data.split("_")
    currency = data[2]
    amount = int(data[3])

    # 🔹 تعريف خريطة تحويل النقاط حسب العملة والمبلغ
    POINTS_MAP = {
        "dzd": {1000: 200, 2000: 500, 4000: 1000},
        "eur": {5: 200, 10: 500, 20: 1000}
    }

    # 🔍 التحقق من أن المبلغ موجود في الخريطة
    if amount not in POINTS_MAP[currency]:
        await query.edit_message_text("❌ مبلغ غير صالح. الرجاء المحاولة مرة أخرى.")
        return

    points = POINTS_MAP[currency][amount]
    method_key = context.user_data["payment_method"]
    method = PAYMENT_METHODS[method_key]
    payment_account = PAYMENT_ACCOUNTS.get(method_key, "❌ لم يتم تحديد حساب للدفع.")

    # 🔹 تسجيل وقت الطلب الحالي (UTC) في Firebase
    request_time = datetime.datetime.utcnow().isoformat()

    # 🔹 حفظ بيانات الشحن في Firebase
    user_ref.set({
        "payment_method": method,
        "amount": amount,
        "currency": currency,
        "points": points,
        "status": "pending",
        "request_time": request_time  # وقت الطلب للتعامل مع الإلغاء التلقائي
    })

    # 🔹 إرسال إشعار إلى الأدمن مع تفاصيل الطلب
    message_to_admin = (
        f"🔔 طلب شحن يدوي:\n"
        f"👤 المستخدم: {user.full_name}\n"
        f"📜 المعرف: @{user.username}\n"
        f"🆔 ID: {user.id}\n"
        f"💳 طريقة الدفع: {method}\n"
        f"💰 المبلغ: {amount} {currency}\n"
        f"🟢 النقاط المستلمة: {points} نقطة\n"
        f"✅ في انتظار الدفع..."
    )
    await context.bot.send_message(chat_id=ADMIN_ID, text=message_to_admin)

    # 🔹 إضافة زر "تأكيد الدفع" و "إلغاء" في واجهة الدفع
    reply_markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تأكيد الدفع", callback_data="confirm_payment")],
        [InlineKeyboardButton("❌ إلغاء", callback_data="cancel")]
    ])

    # 🔹 إرسال رسالة الدفع للمستخدم مع الحساب المحدد
    await query.edit_message_text(
        f"✅ تم إرسال طلبك إلى الإدارة.\n"
        f"💳 <b>طريقة الدفع:</b> {method}\n"
        f"💰 <b>المبلغ:</b> {amount} {currency}\n"
        f"🟢 <b>النقاط المستلمة:</b> {points} نقطة\n\n"
        f"📌 <b>قم بالدفع إلى الحساب التالي:</b>\n"
        f"<pre>{payment_account}</pre>\n\n"
        f"💡 <i> انسخ الحساب أعلاه وقم بالدفع، ثم اضغط على ' تأكيد الدفع'.</i>",
        reply_markup=reply_markup,
        parse_mode="HTML"
    )

async def confirm_payment(update: Update, context: CallbackContext):
    query = update.callback_query
    user = update.effective_user

    # استرجاع البيانات المحفوظة
    user_ref = db.reference(f'manual_payments/{user.id}')
    payment_data = user_ref.get()

    if not payment_data:
        await query.edit_message_text("❌ لم يتم العثور على طلب الدفع. الرجاء المحاولة مرة أخرى.")
        return

    method = payment_data["payment_method"]
    amount = payment_data["amount"]
    currency = payment_data["currency"]
    points = payment_data["points"]

    # إرسال إشعار جديد للإدارة مع زر التأكيد أو الرفض
    admin_message = (
        f"🔔 إشعار تأكيد استلام الدفع:\n"
        f"👤 المستخدم: {user.full_name}\n"
        f"📜 المعرف: @{user.username}\n"
        f"🆔 ID: {user.id}\n"
        f"💳 طريقة الدفع: {method}\n"
        f"💰 المبلغ: {amount} {currency}\n"
        f"🟢 النقاط المطلوبة: {points} نقطة\n"
        f"❗ يرجى التأكيد أو الرفض"
    )

    keyboard = [[
        InlineKeyboardButton("✅ تأكيد", callback_data=f"admin_confirm_{user.id}"),
        InlineKeyboardButton("❌ رفض", callback_data=f"admin_reject_{user.id}")
    ]]
    await context.bot.send_message(chat_id=ADMIN_ID, text=admin_message, reply_markup=InlineKeyboardMarkup(keyboard))
    await query.edit_message_text("⏳ تم إرسال طلب التأكيد إلى الإدارة، سيتم إشعارك عند الموافقة.")

async def cancel_payment(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    payment_ref = db.reference(f'manual_payments/{user_id}')
    payment_data = payment_ref.get()

    if payment_data:
        # 🔹 تحديث الحالة إلى "canceled" بدلًا من حذف الطلب
        payment_ref.update({"status": "canceled"})

        # 🔹 إرسال إشعار للإدارة بأن المستخدم ألغى الطلب
        admin_message = (
            f"⚠️ إشعار إلغاء الدفع:\n"
            f"👤 المستخدم: {update.effective_user.full_name}\n"
            f"📜 المعرف: @{update.effective_user.username}\n"
            f"🆔 ID: {user_id}\n"
            f"💳 طريقة الدفع: {payment_data['payment_method']}\n"
            f"💰 المبلغ: {payment_data['amount']} {payment_data['currency']}\n"
            f"🟢 النقاط: {payment_data['points']} نقطة\n"
            f"❌ تم إلغاء عملية الدفع من قبل المستخدم."
        )
        await context.bot.send_message(chat_id=ADMIN_ID, text=admin_message)

    # 🔹 تعديل الرسالة للمستخدم
    await query.edit_message_text("❌ تم إلغاء عملية الشحن بنجاح.")

async def admin_confirm_payment(update: Update, context: CallbackContext):
    query = update.callback_query
    user_id = query.data.split("_")[-1]
    
    # 🔹 استرجاع بيانات الدفع من Firebase
    payment_ref = db.reference(f'manual_payments/{user_id}')
    payment_data = payment_ref.get()

    if not payment_data:
        await query.edit_message_text("❌ لم يتم العثور على بيانات الدفع.")
        return

    method = payment_data["payment_method"]
    amount = payment_data["amount"]
    points = payment_data["points"]

    # 🔹 جلب بيانات المستخدم
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get()

    if not user_data:
        user_data = {"balance": DEFAULT_BALANCE}  # إذا لم يكن المستخدم مسجلاً، نضع له الرصيد الافتراضي

    # 🔹 تحديث الرصيد
    current_balance = user_data.get("balance", DEFAULT_BALANCE)
    new_balance = current_balance + points
    user_ref.update({"balance": new_balance})

    # 🔹 حذف طلب الدفع بعد التأكيد
    payment_ref.delete()

    # 🔹 إرسال إشعار للمستخدم بأن الرصيد تم شحنه
    await context.bot.send_message(chat_id=user_id, text=f"✅ تم شحن رصيدك ({points} نقطة) عبر {method}. رصيدك الجديد: {new_balance} نقطة.")

    # 🔹 تأكيد العملية للأدمن
    await query.edit_message_text("✅ تم تأكيد الدفع وإضافة النقاط للمستخدم.")

async def admin_reject_payment(update: Update, context: CallbackContext):
    query = update.callback_query
    user_id = query.data.split("_")[-1]

    # 🔹 تحديث حالة الطلب إلى "canceled" في Firebase
    payment_ref = db.reference(f'manual_payments/{user_id}')
    payment_data = payment_ref.get()

    if not payment_data:
        await query.edit_message_text("❌ لم يتم العثور على بيانات الدفع.")
        return

    payment_ref.update({"status": "canceled"})  # تحديث الحالة

    # 🔹 إرسال إشعار للمستخدم بأن الطلب قد تم إلغاؤه
    await context.bot.send_message(
        chat_id=user_id,
        text="❌ تم رفض طلب الشحن من قبل الإدارة. يمكنك محاولة الشحن مجددًا."
    )

    # 🔹 إرسال تأكيد للأدمن
    await query.edit_message_text("❌ تم رفض عملية الشحن بنجاح.")

# إضافة المعالجات إلى البوت
def add_payment_handlers(application):
    application.add_handler(CallbackQueryHandler(request_manual_recharge, pattern="^manual_recharge$"))
    application.add_handler(CallbackQueryHandler(select_payment_method, pattern="^select_method_.*"))
    application.add_handler(CallbackQueryHandler(select_payment_amount, pattern="^select_amount_.*"))
    application.add_handler(CallbackQueryHandler(confirm_payment, pattern="^confirm_payment$"))
    application.add_handler(CallbackQueryHandler(cancel_payment, pattern="^cancel$"))
    application.add_handler(CallbackQueryHandler(admin_confirm_payment, pattern="^admin_confirm_.*"))
    application.add_handler(CallbackQueryHandler(admin_reject_payment, pattern="^admin_reject_.*"))
