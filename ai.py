import openai
from config import OPENAI_API_KEY
from database import fetch_all_sections_from_firebase, deduct_points, log_question_ai, fetch_all_activities_flat
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from media_utils import send_images_slideshow
from specialized_prompt import specialized_prompt
import logging
from datetime import datetime, timedelta
from firebase_admin import db
from config import ANSWER_COST, DAILY_GLOBAL_POINTS_LIMIT
from user import add_subscription_point
import difflib

client = openai.AsyncOpenAI(api_key=OPENAI_API_KEY)

def get_today_key():
    # تعويض الفارق الزمني (الجزائر UTC+1)
    now_algeria = datetime.utcnow() + timedelta(hours=1)
    return now_algeria.strftime('%Y-%m-%d')

def get_total_points_today():
    today_key = get_today_key()
    ref = db.reference(f"global_usage/{today_key}")
    return ref.get() or 0

def increment_total_points_today(amount):
    today_key = get_today_key()
    ref = db.reference(f"global_usage/{today_key}")
    current = ref.get() or 0
    ref.set(current + amount)

# ✅ استخدام `context.bot_data` بدلاً من الاستيراد المباشر
def is_user_in_consultation(context, user_id):
    return context.bot_data.get("active_consultations", {}).get(user_id) is not None

def find_activities_by_keywords(message: str, all_activities: dict, max_results=5) -> list:
    import re

    keywords = re.findall(r'\w{4,}', message.lower())  # كلمات بطول 4+ فقط
    results = []

    for domain_data in all_activities.values():
        if isinstance(domain_data, dict):
            for activity in domain_data.values():
                if not isinstance(activity, dict):
                    continue
                label = activity.get("activite", "").lower()

                # عدد الكلمات المطابقة
                match_count = sum(1 for word in keywords if word in label)

                if match_count >= len(keywords) / 2:  # 50% تطابق على الأقل
                    results.append((match_count, activity))

    # ترتيب حسب عدد الكلمات المطابقة
    sorted_results = sorted(results, key=lambda x: -x[0])
    return [r[1] for r in sorted_results[:max_results]]

def extract_all_activities_dict():
    ref = db.reference('activities')
    all_activities = ref.get()
    all_list = []
    if isinstance(all_activities, dict):
        for domain, acts in all_activities.items():
            # إذا كان acts dict
            if isinstance(acts, dict):
                for act in acts.values():
                    if isinstance(act, dict) and 'activite' in act and 'code' in act:
                        all_list.append({
                            "domain": act.get("domain", domain),
                            "code": act["code"],
                            "activite": act["activite"]
                        })
            # إذا كان acts قائمة
            elif isinstance(acts, list):
                for act in acts:
                    if isinstance(act, dict) and 'activite' in act and 'code' in act:
                        all_list.append({
                            "domain": act.get("domain", domain),
                            "code": act["code"],
                            "activite": act["activite"]
                        })
    return all_list

async def get_ai_response(update, context, message):
    import logging
    from datetime import datetime

    # ✅ التحقق من الحد اليومي العام للنقاط
    if DAILY_GLOBAL_POINTS_LIMIT is not None:
        total_points_today = get_total_points_today()
        if total_points_today + ANSWER_COST > DAILY_GLOBAL_POINTS_LIMIT:
            await update.message.reply_text("❌ للأسف تم استهلاك الحد اليومي للأسئلة المجانية. يرجى المحاولة غدًا أو شحن الرصيد لطرح المزيد من الأسئلة بدون حدود.")
            return

    user_id = update.effective_user.id

    # --- منطق الاشتراك الشهري ---
    user_ref = db.reference(f'bot_users/{user_id}')
    user_data = user_ref.get() or {}
    sub_type = user_data.get('subscription_type', 'none')
    sub_end = user_data.get('subscription_end')
    now = datetime.now()
    is_monthly_active = False
    if sub_type == 'monthly' and sub_end:
        try:
            end_dt = datetime.fromisoformat(sub_end)
            if now <= end_dt:
                is_monthly_active = True
        except Exception as e:
            is_monthly_active = False

    if is_monthly_active:
        # لا تخصم من الرصيد، اسمح بالسؤال مباشرة
        await add_subscription_point(user_id, amount=10)
    else:
        new_balance = deduct_points(user_id, deduction_type="answer")
        if new_balance < 0:
            await update.message.reply_text("❌ ليس لديك رصيد كافٍ لطرح سؤال. قم بشحن رصيدك أولًا.")
            return

    # ✅ ثالثًا: تسجيل النقاط في العداد العام
    increment_total_points_today(ANSWER_COST)

    if is_user_in_consultation(context, user_id):
        return

    log_question_ai(user_id, message)

    # تأكد من أن السؤال لم يتكرر من قبل
    last_question = context.user_data.get("last_question")
    last_answer = context.user_data.get("last_ai_response")
    if last_question == message and last_answer:
        await update.message.reply_text(last_answer, parse_mode='HTML')
        return

    # ----------- البحث الذكي في الأنشطة -----------
    all_activities = extract_all_activities_dict()
    user_query = message.strip().lower()
    # تطابق تام
    exact = [a for a in all_activities if user_query == a["activite"].strip().lower()]
    if exact:
        act = exact[0]
        reply = f"✅ النشاط '{act['activite']}' متوفر ضمن قائمة الأنشطة (الكود: {act['code']}, المجال: {act['domain']})"
        await update.message.reply_text(reply)
        return
    # بحث تقريبي fuzzy
    activity_names = [a["activite"] for a in all_activities]
    matches = difflib.get_close_matches(message, activity_names, n=5, cutoff=0.5)
    matched_acts = [a for a in all_activities if a["activite"] in matches]
    if matched_acts:
        activities_list = "\n".join([f"- {a['activite']} ({a['code']}) [مجال: {a['domain']}]" for a in matched_acts])
        prompt = f"المستخدم سأل عن: '{message}'\nهذه قائمة الأنشطة القريبة:\n{activities_list}\nأجب للمستخدم بناءً على هذه القائمة فقط، واشرح له إذا كان النشاط متاحًا أو غير متاح."
        firebase_context = prompt
    else:
        firebase_data = fetch_all_sections_from_firebase()
        firebase_questions_text = "\n".join(
            [f"📚 القسم: {data['category']}\nالسؤال: {data['question']}\nالإجابة: {data['answer']}" for data in firebase_data]
        ) if firebase_data else "❌ لا توجد بيانات متاحة في الأسئلة."
        firebase_context = f"{firebase_questions_text}\n\n❌ لا توجد نشاطات مطابقة أو قريبة من سؤالك."

    today_date = datetime.today().strftime('%Y-%m-%d')
    conversation_history = context.user_data.get("ai_conversation", [])

    prompt_messages = [
        {"role": "system", "content": specialized_prompt},
        {"role": "system", "content": f"تاريخ اليوم هو {today_date}. استخدمه عند الحاجة."},
        {"role": "system", "content": f"المعلومات المتوفرة:\n\n{firebase_context}"},
    ]

    for msg in conversation_history:
        prompt_messages.append(msg)  # 🔹 يضيف السؤال السابق + الجواب السابق

    # أخر 6 تبادلات
    prompt_messages.append({"role": "user", "content": message})

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=prompt_messages,
            max_tokens=300,  # 500
            temperature=0.7,
            stream=False,
            timeout=20  # ⏱️ مهلة قصوى بالثواني
        )

        ai_answer = response.choices[0].message.content.strip()

        # احفظ السؤال والإجابة بعد الحصول على الرد
        context.user_data["last_question"] = message
        context.user_data["last_ai_response"] = ai_answer

        # ✅ حفظ الحوار كسؤال + جواب (بحد أقصى 6 رسائل = 3 تبادلات)
        conversation_history.append({"role": "user", "content": message})
        conversation_history.append({"role": "assistant", "content": ai_answer})
        context.user_data["ai_conversation"] = conversation_history[-6:]  # آخر 3 أسئلة وأجوبة فقط

        # عرض الروابط والوسائط إن وجدت
        firebase_data = fetch_all_sections_from_firebase()
        related_data = [
            data for data in firebase_data
            if message.lower() in data['question'].lower() or message.lower() in data['answer'].lower()
        ] if firebase_data else []

        sources = [data['source_link'] for data in related_data if data.get('source_link')]
        image_urls = [data['image_url'] for data in related_data if data.get('image_url')]
        video_urls = [data['video_url'] for data in related_data if data.get('video_url')]

        await display_ai_answer(update, context, ai_answer, sources, image_urls, video_urls)

    except Exception as e:
        logging.error(f"⚠ خطأ أثناء استدعاء OpenAI: {e}")
        await update.message.reply_text("الخدمة قيد الصيانة , يرجى المحاولة بعد قليل. شكرًا لتفهمك.")

def is_activity_explicit_question(message: str) -> bool:
    """تحديد هل السؤال واضح أنه متعلق بالنشاطات"""
    activity_keywords = ["نشاط", "code", "رمز", "الكود", "اختار", "اختيار", "النشاط الرئيسي", "مهنة", "وظيفة"]
    normalized = message.strip().lower()
    return any(word in normalized for word in activity_keywords)

async def display_ai_answer(update, context, answer, sources, image_urls, video_urls):
    """يعرض الإجابة + المصادر إن وُجدت"""

    # ✅ حذف الرسالة السابقة إن وُجدت
    if "last_message_id" in context.user_data:
        try:
            await context.bot.delete_message(chat_id=update.effective_chat.id, message_id=context.user_data["last_message_id"])
        except Exception as e:
            print(f"تعذر حذف الرسالة السابقة: {e}")

    await update.message.reply_text(answer, parse_mode='HTML')

    reply_buttons = []

    # ✅ عرض صورة واحدة فورًا
    if len(image_urls) == 1:
        await send_images_slideshow(update.message, image_urls, immediate=True)

    # ✅ عرض فيديو واحد مباشرة
    if len(video_urls) == 1:
        await update.message.reply_text(f"🎥 <a href='{video_urls[0]}'>مشاهدة الفيديو</a>", parse_mode='HTML')

    # ✅ عرض رابط واحد مباشرة
    if len(sources) == 1:
        await update.message.reply_text(f"🔗 <a href='{sources[0]}'>رابط المصدر</a>", parse_mode='HTML')

    # ✅ زر تفاعلي للمصادر المتعددة
    if len(sources) > 1 or len(image_urls) > 1 or len(video_urls) > 1:
        reply_buttons.append([InlineKeyboardButton("🔗 المصادر", callback_data='show_sources')])

    if reply_buttons:
        reply_markup = InlineKeyboardMarkup(reply_buttons)
        sent_message = await update.message.reply_text("📎 اختر من المصادر المتاحة:", reply_markup=reply_markup)
        context.user_data["last_message_id"] = sent_message.message_id

    # ✅ حفظ المصادر في سياق المستخدم
    context.user_data['sources'] = sources
    context.user_data['video_urls'] = video_urls
    context.user_data['image_urls'] = image_urls
