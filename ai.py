import openai
from config import OPENAI_API_KEY
from database import fetch_all_sections_from_firebase, deduct_points, log_question_ai, fetch_all_activities_flat
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from media_utils import send_images_slideshow
from specialized_prompt import specialized_prompt
import logging
from datetime import datetime, timedelta
from firebase_admin import db
from config import ANSWER_COST, DAILY_GLOBAL_POINTS_LIMIT, DEFAULT_BALANCE
from user import add_subscription_point
import difflib
from difflib import get_close_matches

client = openai.AsyncOpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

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

def search_questions(user_query, all_questions, n=1):
    questions_texts = [q['question'] for q in all_questions]
    matches = get_close_matches(user_query, questions_texts, n=n, cutoff=0.7)
    if matches:
        for q in all_questions:
            if q['question'] == matches[0]:
                return q['answer']
    return None

def search_activities(user_query, all_activities, n=5):
    results = []
    uq = user_query.strip().lower()
    for a in all_activities:
        if uq in a['activite'].lower() or uq in a['domain'].lower():
            results.append(a)
    if not results:
        # fallback fuzzy
        activity_names = [a['activite'] for a in all_activities]
        matches = get_close_matches(user_query, activity_names, n=n, cutoff=0.5)
        results = [a for a in all_activities if a['activite'] in matches]
    return results

async def get_ai_response(update, context, message):
    import logging
    from datetime import datetime

    if DAILY_GLOBAL_POINTS_LIMIT is not None:
        total_points_today = get_total_points_today()
        if total_points_today + ANSWER_COST > DAILY_GLOBAL_POINTS_LIMIT:
            await update.message.reply_text("❌ للأسف تم استهلاك الحد اليومي للأسئلة المجانية. يرجى المحاولة غدًا أو شحن الرصيد لطرح المزيد من الأسئلة بدون حدود.")
            return

    user_id = update.effective_user.id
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

    if not is_monthly_active and user_data.get("balance", DEFAULT_BALANCE) < ANSWER_COST:
        await update.message.reply_text("❌ ليس لديك رصيد كافٍ لطرح سؤال. قم بشحن رصيدك أولًا.")
        return

    async def charge_answer():
        if is_monthly_active:
            await add_subscription_point(user_id, amount=10)
        elif deduct_points(user_id, deduction_type="answer") < 0:
            await update.message.reply_text("❌ ليس لديك رصيد كافٍ لطرح سؤال.")
            return False
        increment_total_points_today(ANSWER_COST)
        return True

    if is_user_in_consultation(context, user_id):
        return

    log_question_ai(user_id, message)

    last_question = context.user_data.get("last_question")
    last_answer = context.user_data.get("last_ai_response")
    if last_question == message and last_answer:
        if not await charge_answer():
            return
        await update.message.reply_text(last_answer, parse_mode='HTML')
        return

    # ----------- البحث في الأسئلة الجاهزة أولاً -----------
    firebase_data = fetch_all_sections_from_firebase()
    answer_from_questions = search_questions(message, firebase_data)
    if answer_from_questions:
        if not await charge_answer():
            return
        await update.message.reply_text(answer_from_questions)
        return

    # ----------- البحث في الأنشطة -----------
    all_activities = extract_all_activities_dict()
    activities_found = search_activities(message, all_activities)
    if activities_found:
        activities_list = "\n".join([f"- {a['activite']} ({a['code']}) [مجال: {a['domain']}]" for a in activities_found])
        reply = f"🔎 الأنشطة القريبة من '{message}' المتوفرة في قائمة المقاول الذاتي:\n{activities_list}"
        if not await charge_answer():
            return
        await update.message.reply_text(reply)
        return

    # ----------- إذا لم يوجد أي تطابق، استخدم الذكاء الاصطناعي -----------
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
        prompt_messages.append(msg)

    prompt_messages.append({"role": "user", "content": message})

    try:
        if client is None:
            raise RuntimeError("Missing OPENAI_API_KEY")
        response = await client.chat.completions.create(
            model="gpt-6-luna",
            messages=prompt_messages,
            max_completion_tokens=300,
            reasoning_effort="none",
            stream=False,
            timeout=20
        )

        ai_answer = response.choices[0].message.content.strip()
        if not ai_answer:
            raise ValueError("Empty answer")
        context.user_data["last_question"] = message
        context.user_data["last_ai_response"] = ai_answer
        conversation_history.append({"role": "user", "content": message})
        conversation_history.append({"role": "assistant", "content": ai_answer})
        context.user_data["ai_conversation"] = conversation_history[-6:]

        firebase_data = fetch_all_sections_from_firebase()
        related_data = [
            data for data in firebase_data
            if message.lower() in data['question'].lower() or message.lower() in data['answer'].lower()
        ] if firebase_data else []

        sources = [data['source_link'] for data in related_data if data.get('source_link')]
        image_urls = [data['image_url'] for data in related_data if data.get('image_url')]
        video_urls = [data['video_url'] for data in related_data if data.get('video_url')]

        if not await charge_answer():
            return
        await display_ai_answer(update, context, ai_answer, sources, image_urls, video_urls)

    except Exception as e:
        logging.error("AI answer failed (%s)", type(e).__name__)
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
