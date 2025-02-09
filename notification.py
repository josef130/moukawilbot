import asyncio
import datetime
import pytz
import threading
from telegram import Bot, InputMediaPhoto
from firebase_admin import db
from config import TELEGRAM_TOKEN
from telegram.error import Forbidden, BadRequest

bot = Bot(token=TELEGRAM_TOKEN)
ALGERIA_TZ = pytz.timezone("Africa/Algiers")

MAX_NOTIFICATIONS_PER_DAY = 1  # الحد الأقصى اليومي لكل مستخدم، يمكن تغييره عند الحاجة

async def send_notification(user_id, notification, category, index):
    """إرسال إشعار إلى مستخدم معين مع التأكد من عدم تجاوز الحد اليومي"""
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get() or {}

    today_date = datetime.datetime.now().strftime("%Y-%m-%d")
    
    # إعادة تعيين العداد إذا كان اليوم مختلفًا عن اليوم المسجل
    if user_data.get("last_notification_date") != today_date:
        user_ref.update({"notification_number": 0, "last_notification_date": today_date})

    # التحقق من الحد اليومي
    if user_data.get("notification_number", 0) >= MAX_NOTIFICATIONS_PER_DAY:
        print(f"⚠️ تجاوز المستخدم {user_id} الحد اليومي للإشعارات ({MAX_NOTIFICATIONS_PER_DAY}).")
        return False

    message = (f"\U0001F514 *{notification.get('title', 'بدون عنوان')}*\n\n"
               f"{notification.get('description', 'لا يوجد وصف')}\n\n"
               f"[\U0001F517 مزيد من التفاصيل]({notification.get('link', '#')})")
    media = [InputMediaPhoto(notification['image_url'])] if notification.get('image_url') else []

    try:
        await bot.send_message(chat_id=user_id, text=message, parse_mode="Markdown", disable_web_page_preview=False)
        if media:
            await bot.send_media_group(chat_id=user_id, media=media)

        # تحديث عدد الإشعارات المرسلة اليوم
        user_ref.update({"notification_number": user_data.get("notification_number", 0) + 1})

        return True  # نجاح الإرسال
    except (Forbidden, BadRequest) as e:
        print(f"⚠️ لم يتمكن المستخدم {user_id} من استقبال الإشعار: {e}")
    except Exception as e:
        print(f"⚠️ خطأ غير متوقع أثناء إرسال الإشعار إلى {user_id}: {e}")

    return False  # فشل الإرسال

async def check_notifications():
    """التحقق من الإشعارات المخزنة في Firebase"""
    try:
        now_local = datetime.datetime.now(pytz.utc).astimezone(ALGERIA_TZ)
        current_year = now_local.year

        users = db.reference('bot_users').get() or {}
        notifications_ref = db.reference('notifications')
        all_notifications = notifications_ref.get() or {}

        # التحقق من السنة الجديدة وإعادة تعيين sent إلى False
        last_checked_year_ref = db.reference('last_checked_year')
        last_checked_year = last_checked_year_ref.get() or 0

        if last_checked_year < current_year:
            print(f"🔄 تحديث الإشعارات للسنة الجديدة {current_year}...")
            for category, notifications in all_notifications.items():
                if isinstance(notifications, dict):
                    for index, notification in notifications.items():
                        notifications_ref.child(category).child(str(index)).update({"sent": False})
            last_checked_year_ref.set(current_year)

        urgent_notifications = []
        normal_notifications = []

        for category, notifications in all_notifications.items():
            if isinstance(notifications, list):
                print(f"⚠️ الإشعارات في القسم {category} مخزنة كمصفوفة، تحويلها إلى كائن...")
                notifications = {str(i): notif for i, notif in enumerate(notifications)}
            
            if not isinstance(notifications, dict):
                print(f"⚠️ الإشعارات في القسم {category} ليست بتنسيق مدعوم بعد التحويل!")
                continue

            for index, notification in notifications.items():
                if notification.get("sent", False):
                    continue

                date_send_str = notification.get("date_send")
                date_final_str = notification.get("date_final", "")

                if not date_send_str:
                    continue

                try:
                    date_send = datetime.datetime.strptime(date_send_str, "%d-%m %H:%M").replace(year=now_local.year)
                except ValueError:
                    print(f"⚠️ خطأ في تحليل تاريخ الإرسال: {date_send_str}")
                    continue

                date_send = ALGERIA_TZ.localize(date_send)

                if date_final_str:
                    try:
                        if len(date_final_str) == 10:
                            date_final = datetime.datetime.strptime(date_final_str, "%d-%m-%Y %H:%M")
                        else:
                            date_final = datetime.datetime.strptime(date_final_str, "%d-%m %H:%M").replace(year=now_local.year)
                        date_final = ALGERIA_TZ.localize(date_final)
                    except ValueError:
                        print(f"⚠️ خطأ في تحليل تاريخ الانتهاء: {date_final_str}")
                        continue
                else:
                    date_final = None  # بدون تاريخ انتهاء

                if now_local >= date_send and (date_final is None or now_local <= date_final):
                    if notification.get("urgent", False):
                        urgent_notifications.append((category, index, notification, date_send))
                    else:
                        normal_notifications.append((category, index, notification, date_send))
                elif date_final and now_local > date_final:
                    print(f"⚠️ الإشعار {index} في القسم {category} انتهت صلاحيته ولن يتم إرساله.")
                    notifications_ref.child(category).child(str(index)).update({"sent": True})

        urgent_notifications.sort(key=lambda x: x[3])
        normal_notifications.sort(key=lambda x: x[3])

        sleep_time = 10 if urgent_notifications else 60

        for category, index, notification, _ in urgent_notifications:
            # تأكيد أن الإشعار لم يتم إرساله بالفعل
            notification_ref = notifications_ref.child(category).child(str(index))
            notification_data = notification_ref.get()
            if notification_data.get("sent", False):
                continue

            success_count = sum([await send_notification(user_id, notification, category, index) for user_id in users.keys()])
            notification_ref.update({"delivered": success_count, "sent": True})

        if urgent_notifications and normal_notifications:
            await asyncio.sleep(30)

        for category, index, notification, _ in normal_notifications:
            # تأكيد أن الإشعار لم يتم إرساله بالفعل
            notification_ref = notifications_ref.child(category).child(str(index))
            notification_data = notification_ref.get()
            if notification_data.get("sent", False):
                continue

            success_count = sum([await send_notification(user_id, notification, category, index) for user_id in users.keys()])
            notification_ref.update({"delivered": success_count, "sent": True})

        await asyncio.sleep(sleep_time)
    except Exception as e:
        print(f"⚠️ خطأ أثناء التحقق من الإشعارات: {e}")

async def start_scheduler():
    while True:
        try:
            await check_notifications()
        except Exception as e:
            print(f"⚠️ خطأ أثناء تشغيل المجدول: {e}")
        await asyncio.sleep(10)

__all__ = ["start_scheduler"]