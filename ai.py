import openai
from config import OPENAI_API_KEY
from database import fetch_all_sections_from_firebase
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from media_utils import send_images_slideshow
from specialized_prompt import specialized_prompt
from database import log_question_ai

openai.api_key = OPENAI_API_KEY

async def get_ai_response(update, context, message):
    """يجلب الإجابة باستخدام Firebase + الذكاء الاصطناعي دون تكرار الأجوبة السابقة"""

    # 🔹 تسجيل السؤال في Firebase
    log_question_ai(message)

    # 🔹 استرداد البيانات من Firebase لاستخدامها كمرجع
    firebase_data = fetch_all_sections_from_firebase()
    firebase_context = "\n".join(
        [f"القسم: {data['category']}\nالسؤال: {data['question']}\nالإجابة: {data['answer']}" for data in firebase_data]
    )

    # 🔹 تهيئة المحادثة إذا لم تكن موجودة
    if "ai_conversation" not in context.user_data:
        context.user_data["ai_conversation"] = []

    # 🔹 إضافة السؤال الحالي فقط إلى المحادثة
    context.user_data["ai_conversation"].append(message)

    # 🔹 الاحتفاظ بآخر 5 أسئلة فقط
    context.user_data["ai_conversation"] = context.user_data["ai_conversation"][-5:]

    # 🔹 بناء طلب الذكاء الاصطناعي
    prompt_messages = [
        {"role": "system", "content": "أجب فقط عن السؤال الجديد دون إعادة الأجوبة السابقة."},
        {"role": "system", "content": f"المعلومات المتوفرة للإجابة:\n\n{firebase_context}"},
    ]

    # 🔹 إضافة الأسئلة السابقة للسياق دون إجابات
    for question in context.user_data["ai_conversation"][:-1]:  # جميع الأسئلة باستثناء الأخيرة
        prompt_messages.append({"role": "user", "content": question})

    # 🔹 إضافة السؤال الأخير فقط للحصول على إجابة مباشرة دون تكرار
    prompt_messages.append({"role": "user", "content": f"السؤال الجديد فقط: {context.user_data['ai_conversation'][-1]}"})

    try:
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=prompt_messages,
            max_tokens=300,
            temperature=0.7
        )
        ai_answer = response.choices[0].message['content'].strip()

        related_data = [
            data for data in firebase_data
            if message.lower() in data['question'].lower() or message.lower() in data['answer'].lower()
        ]
        sources = [data['source_link'] for data in related_data if data.get('source_link')]
        image_urls = [data['image_url'] for data in related_data if data.get('image_url')]
        video_urls = [data['video_url'] for data in related_data if data.get('video_url')]

        # 🔹 إرسال الإجابة
        await display_ai_answer(update, context, ai_answer, sources, image_urls, video_urls)

    except Exception as e:
        print(f"خطأ أثناء استخدام OpenAI: {e}")
        await update.message.reply_text("حدث خطأ أثناء البحث الذكي. حاول مرة أخرى.")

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