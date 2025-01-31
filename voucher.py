from firebase_admin import db
from datetime import datetime
from user import handle_account_buttons  # استيراد دالة الأزرار من user.py
from telegram import Update
from telegram.ext import CallbackContext
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

async def redeem_voucher(user_id, code, update, context):
    voucher_ref = db.reference('vouchers')
    vouchers = voucher_ref.get()

    if not vouchers:
        await update.message.reply_text("❌ لا توجد قسائم متاحة.")
        await show_recharge_options(update)
        return

    for voucher_id, data in vouchers.items():
        if data.get('code') == code:
            current_date = datetime.now()

            start_str = data.get('start', '').strip()
            end_str = data.get('end', '').strip()

            try:
                start_date = datetime.strptime(start_str, "%d.%m.%Y")
                end_date = datetime.strptime(end_str, "%d.%m.%Y")
            except ValueError:
                await update.message.reply_text("❌ تنسيق التاريخ غير صحيح في بيانات القسيمة.")
                await show_recharge_options(update)
                return

            if current_date < start_date or current_date > end_date:
                await update.message.reply_text("❌ القسيمة منتهية الصلاحية أو غير صالحة بعد.")
                await show_recharge_options(update)
                return

            used_count = int(data.get('used', 0))
            max_uses = int(data.get('use', 1))

            if used_count >= max_uses:
                await update.message.reply_text("❌ عذرا , تم استخدام الحد الأقصى لهذه القسيمة.")
                await show_recharge_options(update)
                return

            user_ref = db.reference(f'bot_users/{user_id}/balance')
            history_ref = db.reference(f'bot_users/{user_id}/history')
            current_balance = user_ref.get() or 0
            new_balance = current_balance + int(data.get('credit', 0))
            user_ref.set(new_balance)

            # تسجيل العملية في السجل
            history_entry = {
                'date': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'type': 'إضافة نقاط عبر قسيمة',
                'points': int(data.get('credit', 0)),
                'description': f"تم إضافة النقاط عبر القسيمة {code}"
            }
            history_ref.push().set(history_entry)  # استخدام push() لإضافة عنصر جديد

            voucher_ref.child(voucher_id).update({'used': used_count + 1})

            await update.message.reply_text(f"✅ تمت إضافة {data.get('credit')} نقطة إلى رصيدك بنجاح!")
            return

    await update.message.reply_text("❌ القسيمة غير صحيحة.")
    await show_recharge_options(update)


async def show_recharge_options(update):
    """عرض خيارات إعادة الشحن"""
    keyboard = [
        [InlineKeyboardButton("🔄 الشحن اليدوي عبر الإدارة", callback_data="manual_recharge")],
        [InlineKeyboardButton("🎟️ قسيمة شراء", callback_data="voucher_recharge")],
        [InlineKeyboardButton("💳 الدفع الإلكتروني", callback_data="online_payment")],
        [InlineKeyboardButton("🔙 العودة", callback_data="back_to_dashboard")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("🔹 اختر طريقة إعادة الشحن:", reply_markup=reply_markup)