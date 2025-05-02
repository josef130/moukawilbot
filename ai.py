import openai
from config import OPENAI_API_KEY, ANSWER_COST
from database import fetch_all_sections_from_firebase, deduct_points
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from media_utils import send_images_slideshow
from specialized_prompt import specialized_prompt
from database import log_question_ai, fetch_all_sections_from_firebase
from config import ADMIN_ID  # ✅ إصلاح الخطأ بإضافة هذا السطر
import logging
from datetime import datetime
from config import domain_name_mapping
import re
from database import fetch_all_activities_flat
from firebase_admin import db


client = openai.AsyncOpenAI(api_key=OPENAI_API_KEY)

async def is_activity_related_question(message: str) -> bool:
    prompt = (
        "مهمتك هي تحديد ما إذا كان السؤال التالي يتعلق بالأنشطة (مثل اختيار النشاط المناسب، كود النشاط، أو الوظيفة التي يمارسها المقاول الذاتي). "
        "أجب فقط بكلمة: نعم أو لا.\n\n"
        f"السؤال: {message}"
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "أنت مساعد دقيق جدًا متخصص في تصنيف الأسئلة حسب طبيعتها."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=2,
            temperature=0
        )
        answer = response.choices[0].message.content.strip().lower()
        return answer.startswith("نعم")
    except Exception as e:
        print("❌ خطأ أثناء تصنيف السؤال:", e)
        return False


# ✅ كود منع تكرار الاجابة من البوت
def is_duplicate_response(context, current_question, current_response):
    last_question = context.user_data.get("last_question")
    last_response = context.user_data.get("last_ai_response")
    return (
        last_question == current_question and
        last_response == current_response and
        context.user_data.get("last_question_type") != "activity_search"
    )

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

async def get_ai_response(update, context, message):
    from deepseek_ai import get_activity_info_from_deepseek, suggest_main_activity
    import logging
    from datetime import datetime

    user_id = update.effective_user.id

    new_balance = deduct_points(user_id, deduction_type="answer")
    if new_balance < 0:
        await update.message.reply_text("❌ ليس لديك رصيد كافٍ لطرح سؤال. قم بشحن رصيدك أولًا.")
        return

    if user_id in context.bot_data.get("active_consultations", {}):
        return

    log_question_ai(user_id, message)

    last_question = context.user_data.get("last_question")
    last_answer = context.user_data.get("last_ai_response")

    if last_question == message and last_answer and context.user_data.get("last_question_type") != "activity_search":
        await update.message.reply_text(last_answer, parse_mode='HTML')
        return

    context.user_data["last_question"] = message




    # ✅ مرحلة النشاطات (بعد تخزين السؤال)
    all_activities = db.reference("activities").get()
    matches = find_activities_by_keywords(message, all_activities)

    # 🟢 نستدعي النشاطات فقط لو السؤال واضح فيه كلمات النشاط
    if matches and is_activity_explicit_question(message):
      # استدعاء DeepSeek أو عرض الأنشطة
      activities_text = "\n".join(
        [f"- {a.get('activite', 'غير معروف')} (الكود: {a.get('code', 'XXXXXX')})" for a in matches]
      )

      prompt = (
        f"المستخدم يسأل: {message}\n"
        f"إليك نشاطات مرشحة:\n{activities_text}\n"
        "اختر أفضل نشاط رئيسي بناءً على السؤال واشرح السبب بإيجاز."
      )

      try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "أنت خبير في اقتراح النشاطات المناسبة بناءً على السياق."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=400,
            temperature=0.5
        )
        final_answer = response.choices[0].message.content.strip()
        await update.message.reply_text(final_answer)
        context.user_data["last_ai_response"] = final_answer
        return
      except Exception as e:
        logging.error(f"⚠️ فشل في عرض اقتراحات النشاطات: {e}")



      
    firebase_data = fetch_all_sections_from_firebase()
    activities_data = fetch_all_activities_flat()

    firebase_questions_text = "\n".join(
    [f"📚 القسم: {data['category']}\nالسؤال: {data['question']}\nالإجابة: {data['answer']}" for data in firebase_data]
    ) if firebase_data else "❌ لا توجد بيانات متاحة في الأسئلة."

    firebase_activities_text = "\n".join(activities_data) if activities_data else "❌ لا توجد نشاطات متاحة."

    firebase_context = (
    f"{firebase_questions_text}\n\n"
    f"📋 قائمة مختصرة من النشاطات للمقاول الذاتي:\n{firebase_activities_text}"
    )

    context.user_data.setdefault("ai_conversation", []).append(message)
    context.user_data["ai_conversation"] = context.user_data["ai_conversation"][-5:]

    today_date = datetime.today().strftime('%Y-%m-%d')
    prompt_messages = [
        {"role": "system", "content": specialized_prompt},
        {"role": "system", "content": f"تاريخ اليوم هو {today_date}. استخدمه عند الحاجة."},
        {"role": "system", "content": f"المعلومات المتوفرة:\n\n{firebase_context}"},
        {"role": "system", "content": "إذا كان السؤال يتعلق برموز أو أسماء أو وظائف أنشطة المقاول الذاتي، أجب فقط بكلمة: USE_DEEPSEEK."}
    ]

    for question in context.user_data["ai_conversation"][:-1]:
        prompt_messages.append({"role": "user", "content": question})

    # 🧠 سياق DeepSeek إن وجد
    deepseek_context = ""
    if context.user_data.get("activity_history"):
        deepseek_context = "\n\n".join(
            [f"السؤال: {item['question']}\nالنشاطات المقترحة:\n{item['result']}" for item in context.user_data["activity_history"] if item.get("question") and item.get("result")]
        )
        prompt_messages.append({"role": "system", "content": f"سياق الأسئلة السابقة المتعلقة بالنشاطات:\n{deepseek_context}"})

    # 🧠 فحص نوع السؤال (نشاط رئيسي أو المزيد)
    is_more_request = any(key in message.lower() for key in ["نشاطات أخرى", "هل هناك المزيد", "زيد", "أنشطة أخرى", "المزيد", "نشاطات مشابهة"])
    is_main_activity_request = any(key in message.lower() for key in ["النشاط الرئيسي", "الرئيسي", "أضع كنشاط", "اختار نشاط"])

    if is_main_activity_request:
        deepseek_activities = context.user_data.get("last_deepseek_activities")
        if deepseek_activities:
            activities_text = "\n".join(deepseek_activities)
            prompt_messages.append({
                "role": "user",
                "content": (
                    f"سأل المستخدم سابقًا عن الأنشطة المناسبة وتم اقتراح ما يلي:\n{activities_text}\n\n"
                    f"الآن يسأل: {message}\n"
                    "ساعده على اختيار النشاط الرئيسي الأنسب له بناءً على النشاطات المقترحة."
                )
            })
        else:
            prompt_messages.append({"role": "user", "content": f"السؤال الجديد فقط: {message}"})

    elif is_more_request:
        previous_domain = context.user_data.get("last_domain")
        previous_question = context.user_data.get("last_activity_question")
        all_activities = context.user_data.get("last_deepseek_activities", [])

        if previous_domain and all_activities and previous_question:
            activities_text = "\n".join(all_activities)
            prompt_messages.append({
                "role": "user",
                "content": (
                    f"المستخدم سأل سابقًا عن النشاطات التالية:\n"
                    f"السؤال: {previous_question}\n"
                    f"المجال: {previous_domain}\n"
                    f"الأنشطة المقترحة:\n{activities_text}\n\n"
                    f"الآن يسأل: {message}\n"
                    "أعد فقط أفضل 3 إلى 5 نشاطات أخرى مرتبطة بنفس المجال، لا تخرج عنه."
                )
            })
        else:
            prompt_messages.append({"role": "user", "content": f"السؤال الجديد فقط: {message}"})
    else:
      activity_keywords = ["نشاط", "code", "رمز", "الكود", "أختار", "اختار", "اختيار", "النشاط الرئيسي"]
      if any(word in message.lower() for word in activity_keywords):
        prompt_messages.append({
            "role": "user",
            "content": f"⚠️ هذا السؤال يحتوي على كلمات قد تشير إلى نشاط مستقل: {message}"
        })
      else:
        prompt_messages.append({
            "role": "user",
            "content": f"السؤال الجديد فقط: {message}"
        })

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=prompt_messages,
            max_tokens=500,
            temperature=0.7,
            stream=False
        )

        ai_answer = response.choices[0].message.content.strip()

        if "USE_DEEPSEEK" in ai_answer.upper():
            context.user_data["last_question_type"] = "activity_search"

            # إذا كان في الرسالة كود دقيق، فاشرحه مباشرة بدل الاقتراحات
            if re.search(r'\b\d{6}\b', message):
                print("✅ تم التعرف على كود نشاط مكون من 6 أرقام داخل الرسالة.")
                from deepseek_ai import evaluate_specific_activity
                ai_answer = await evaluate_specific_activity(message, context)
                print("✅ رد evaluate_specific_activity:", ai_answer)
            else:
                ai_answer = await get_activity_info_from_deepseek(message, context)


            # ❗ إذا لم يجد شيء مفيد، استعن بـ OpenAI للرد عوضًا عن رسالة جامدة
            if not ai_answer or "❌" in ai_answer or "لم أتمكن" in ai_answer:
                prompt_messages.append({"role": "user", "content": f"السؤال: {message}\nلم أتمكن من العثور على النشاط. هل يمكنك مساعدتي؟"})
                try:
                    fallback = await client.chat.completions.create(
                        model="gpt-4o-mini",
                        messages=prompt_messages,
                        max_tokens=400,
                        temperature=0.7
                    )
                    ai_answer = fallback.choices[0].message.content.strip()
                except Exception as e:
                    logging.error(f"❌ فشل الذكاء الاحتياطي: {e}")
                    ai_answer = "❌ لم أتمكن من تقديم إجابة الآن. حاول لاحقًا."
        else:
            if context.user_data.get("activity_history") and not any(key in message.lower() for key in ["نشاط", "code", "رمز", "الكود"]):
                # تلخيص سياق النشاطات بشكل مختصر
                summarized_domains = {item['domain'] for item in context.user_data["activity_history"]}
                domain_names = [domain_name_mapping.get(d, d) for d in summarized_domains]
                deepseek_context = f"🧠 ناقش المستخدم سابقًا نشاطات تتعلق بالمجالات التالية: {', '.join(domain_names)}.\n"
                prompt_messages.append({"role": "system", "content": deepseek_context})


        # ✅ منع تكرار نفس الرد على نفس السؤال
        if is_duplicate_response(context, message, ai_answer):
            return

        context.user_data["last_ai_response"] = ai_answer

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
        await update.message.reply_text("❌ حدث خطأ أثناء البحث الذكي. حاول مرة أخرى.")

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
