import openai
from config import OPENAI_API_KEY, ANSWER_COST
from database import fetch_all_sections_from_firebase, deduct_points
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from media_utils import send_images_slideshow
from specialized_prompt import specialized_prompt
from database import log_question_ai, fetch_all_sections_from_firebase, log_question_ai
from config import ADMIN_ID  # ✅ إصلاح الخطأ بإضافة هذا السطر
import logging
from datetime import datetime

openai.api_key = OPENAI_API_KEY

# ✅ استخدام `context.bot_data` بدلاً من الاستيراد المباشر
def is_user_in_consultation(context, user_id):
    return context.bot_data.get("active_consultations", {}).get(user_id) is not None

async def get_ai_response(update, context, message):
    """التعامل مع الذكاء الاصطناعي والردود الذكية"""
    user_id = update.effective_user.id

    # ✅ التحقق من رصيد المستخدم قبل الرد
    new_balance = deduct_points(user_id, deduction_type="answer")
    if new_balance < 0:
        await update.message.reply_text("❌ ليس لديك رصيد كافٍ لطرح سؤال. قم بشحن رصيدك أولًا.")
        return  # 🚫 منع الرد إذا لم يكن هناك رصيد كافٍ

    logging.info(f"✅ تم خصم {ANSWER_COST} نقطة من المستخدم {user_id}. الرصيد الجديد: {new_balance}")

    # ✅ منع الذكاء الاصطناعي من الرد أثناء الاستشارة
    if user_id in context.bot_data.get("active_consultations", {}):
        logging.warning(f"⚠ User {user_id} is in consultation. AI response blocked.")
        return  

    logging.info(f"🤖 AI is processing message from user {user_id}: {message}")

    # 🔹 تسجيل السؤال في Firebase
    log_question_ai(message)

    # 🔹 التحقق مما إذا كان نفس السؤال قد تم إرساله من قبل
    last_question = context.user_data.get("last_question")
    last_answer = context.user_data.get("last_ai_response")

    if last_question == message and last_answer:
        logging.info("⚠ نفس السؤال تم إرساله مجددًا، لن يتم تكرار الإجابة.")
        await update.message.reply_text(last_answer, parse_mode='HTML')
        return  # 🚫 إيقاف المعالجة هنا لتجنب الرد مرتين

    # 🔹 تحديث السؤال الأخير
    context.user_data["last_question"] = message

    # 🔹 استرداد بيانات Firebase للإجابة
    firebase_data = fetch_all_sections_from_firebase()
    firebase_context = "\n".join(
        [f"القسم: {data['category']}\nالسؤال: {data['question']}\nالإجابة: {data['answer']}" for data in firebase_data]
    ) if firebase_data else "❌ لا توجد بيانات متاحة في قاعدة المعرفة."

    # 🔹 إدارة المحادثة والسياق
    context.user_data.setdefault("ai_conversation", []).append(message)
    context.user_data["ai_conversation"] = context.user_data["ai_conversation"][-5:]  # الاحتفاظ بآخر 5 أسئلة فقط

    # 🔹 تحضير طلب الذكاء الاصطناعي
    today_date = datetime.today().strftime('%Y-%m-%d')
    prompt_messages = [
        {"role": "system", "content": "أجب فقط عن السؤال الجديد دون تكرار الأجوبة السابقة."},
        {"role": "system", "content": f"تاريخ اليوم هو {today_date}. استخدمه عند الحاجة للإجابة على الأسئلة."},
        {"role": "system", "content": f"المعلومات المتوفرة للإجابة:\n\n{firebase_context}"},
    ]

    # إضافة المحادثة السابقة
    for question in context.user_data["ai_conversation"][:-1]:
        prompt_messages.append({"role": "user", "content": question})

    prompt_messages.append({"role": "user", "content": f"السؤال الجديد فقط: {message}"})

    try:
        client = openai.OpenAI(api_key=OPENAI_API_KEY)  # ✅ تمرير مفتاح API صراحةً

        response = client.chat.completions.create(  # ✅ الاستدعاء الجديد للـ API
          model="gpt-4o-mini",
          messages=prompt_messages,
          max_tokens=500,
           temperature=0.7
        )
        ai_answer = response.choices[0].message.content.strip()

        # ✅ منع إرسال نفس الإجابة مرتين متتاليتين
        if last_answer == ai_answer:
            logging.info("⚠ نفس الإجابة، لن يتم إرسالها مجددًا.")
            return

        # 🔹 تحديث الإجابة الأخيرة
        context.user_data["last_ai_response"] = ai_answer

        # 🔹 البحث عن المصادر والوسائط إن وجدت
        related_data = [
            data for data in firebase_data
            if message.lower() in data['question'].lower() or message.lower() in data['answer'].lower()
        ] if firebase_data else []

        sources = [data['source_link'] for data in related_data if data.get('source_link')]
        image_urls = [data['image_url'] for data in related_data if data.get('image_url')]
        video_urls = [data['video_url'] for data in related_data if data.get('video_url')]

        # 🔹 إرسال الإجابة النهائية
        await display_ai_answer(update, context, ai_answer, sources, image_urls, video_urls)

    except Exception as e:
        logging.error(f"⚠ خطأ أثناء استدعاء OpenAI: {e}")
        await update.message.reply_text("❌ حدث خطأ أثناء البحث الذكي. حاول مرة أخرى.")

async def display_ai_answer(update, context, answer, sources, image_urls, video_urls):
    """يعرض الإجابة + الأزرار التفاعلية"""

    # ✅ حذف الرسالة السابقة إن وجدت
    if "last_message_id" in context.user_data:
        try:
            await context.bot.delete_message(chat_id=update.effective_chat.id, message_id=context.user_data["last_message_id"])
        except Exception as e:
            print(f"تعذر حذف الرسالة السابقة: {e}")

    await update.message.reply_text(answer, parse_mode='HTML')

    # ✅ عرض المصادر مباشرة إذا كان هناك مصدر واحد فقط
    if len(image_urls) == 1:
        await send_images_slideshow(update.message, image_urls, immediate=True)

    if len(video_urls) == 1:
        await update.message.reply_text(f"🎥 <a href='{video_urls[0]}'>مشاهدة الفيديو</a>", parse_mode='HTML')

    if len(sources) == 1:
        await update.message.reply_text(f"🔗 <a href='{sources[0]}'>رابط المصدر</a>", parse_mode='HTML')

    # ✅ إعداد الأزرار التفاعلية بما في ذلك الزر "المصادر" فقط عند وجود أكثر من مصدر
    reply_buttons = []

    if len(sources) > 1 or len(image_urls) > 1 or len(video_urls) > 1:
        reply_buttons.append([InlineKeyboardButton("🔗 المصادر", callback_data='show_sources')])

    reply_buttons.append([
        InlineKeyboardButton("❌ انتهى", callback_data='end_ai_session'),
        InlineKeyboardButton("🔄 سؤال آخر", callback_data='new_ai_question')
    ])

    reply_markup = InlineKeyboardMarkup(reply_buttons)

    sent_message = await update.message.reply_text("خيارات إضافية متاحة لك:", reply_markup=reply_markup)

    context.user_data["last_message_id"] = sent_message.message_id
    context.user_data['sources'] = sources
    context.user_data['video_urls'] = video_urls
    context.user_data['image_urls'] = image_urls