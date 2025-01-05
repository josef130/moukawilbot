import requests
import firebase_admin
from firebase_admin import credentials, db
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
import re

# تحميل ملف JSON الخاص بـ serviceAccountKey
cred = credentials.Certificate('serviceAccountKey.json')
firebase_admin.initialize_app(cred, {
    'databaseURL': 'https://moukawil-bot-4279f-default-rtdb.firebaseio.com/'
})

# إعداد المتغيرات البيئية
API_KEY = 'AIzaSyBPaT2G7I8lNVBI5xynGwq9G024MqtOYG8'  # استبدل بـ API Key الخاص بك
CSE_ID = 'b69f2fd9ab753418a'  # استبدل بـ Custom Search Engine ID الخاص بك
TELEGRAM_TOKEN = '7910114300:AAFBHQd-dtutJ98QYRp9QoD4sZ1T72WxKSY'  # استبدل بـ Token الخاص بك

# خريطة الأقسام
category_mapping = {
    'category1': 'الصفحة الرئيسية',
    'category2': 'المقاول الذاتي',
    'category3': 'التسجيل',
    'category4': 'الضرائب',
    'category5': 'التأمين',
    'category6': 'البنوك',
    'category7': 'وثائق و أدوات',
    'category8': 'أفكار للمشاريع',
    'category9': 'أخرى',
    'category10': 'من نحن',
    'category11': 'اتصل بنا'
}


# تطبيع النصوص
def normalize_text(text):
    text = re.sub(r'[^\w\s]', '', text)
    text = re.sub(r'[ًٌٍَُِّْ]', '', text)
    text = text.lower()
    text = text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    return text.strip()

# البحث في جميع أقسام Firebase
def search_all_categories_from_firebase(question):
    ref = db.reference('questions')
    all_categories_data = ref.get()  # جلب جميع الأقسام
    results = []

    normalized_question = normalize_text(question)

    if isinstance(all_categories_data, dict):
        for category, category_data in all_categories_data.items():
            if isinstance(category_data, dict):
                for key, value in category_data.items():
                    if isinstance(value, dict) and 'question' in value and 'answer' in value:
                        normalized_db_question = normalize_text(value['question'])
                        normalized_db_answer = normalize_text(value['answer'])

                        if normalized_question in normalized_db_question or normalized_question in normalized_db_answer:
                            results.append({
                                'answer': value['answer'],
                                'category': category_mapping.get(category, 'غير محدد'),
                                'image_url': value.get('image_url', None),
                                'source_link': value.get('source_link', None),
                                'video_url': value.get('video_url', None)
                            })
    return results

# تسجيل المستخدم في Firebase
async def log_user(update: Update):
    user_id = update.message.from_user.id
    user_name = update.message.from_user.username or "unknown"

    ref = db.reference('bot_users')
    users = ref.get() or {}

    if str(user_id) not in users:
        ref.child(str(user_id)).set({
            'username': user_name,
            'added_at': update.message.date.isoformat()
        })

# حساب عدد المستخدمين
def get_user_count():
    ref = db.reference('bot_users')
    users = ref.get() or {}
    return len(users)

# جلب قائمة التحيات من Firebase
def get_greetings():
    ref = db.reference('greetings')
    return ref.get() or []

# جلب الأسئلة المتكررة والردود من Firebase
def get_faqs():
    ref = db.reference('faq')
    return ref.get() or {}

# البحث في Firebase
def get_answers_from_firebase(question, category):
    ref = db.reference('questions')
    category_data = ref.child(category).get()  # البحث في القسم المحدد
    results = []

    normalized_question = normalize_text(question)

    if isinstance(category_data, dict):
        for key, value in category_data.items():
            if isinstance(value, dict) and 'question' in value and 'answer' in value:
                normalized_db_question = normalize_text(value['question'])
                normalized_db_answer = normalize_text(value['answer'])

                if normalized_question in normalized_db_question or normalized_question in normalized_db_answer:
                    results.append({
                        'answer': value['answer'],
                        'category': category_mapping.get(category, 'غير محدد'),
                        'image_url': value.get('image_url', None),
                        'source_link': value.get('source_link', None),
                        'video_url': value.get('video_url', None)
                    })
    return results

# البحث في Google
def google_search(query):
    url = f"https://www.googleapis.com/customsearch/v1?q={query}&key={API_KEY}&cx={CSE_ID}"
    response = requests.get(url)

    if response.status_code == 200:
        data = response.json()
        if 'items' in data:
            first_result = data['items'][0]
            return first_result.get('snippet', 'لم أتمكن من العثور على معلومات.'), first_result.get('link', '')
        else:
            return "لم أتمكن من العثور على معلومات.", ""
    else:
        return "حدث خطأ أثناء الاتصال بـ Google.", ""

# التعامل مع الرسائل
async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await log_user(update)
    message = update.message.text.strip()

    # تطبيع النص
    normalized_message = normalize_text(message)

    # جلب البيانات من Firebase
    greetings = get_greetings()
    faqs = get_faqs()

    # التحقق من الأسئلة المتكررة
    for faq_question, faq_answer in faqs.items():
        if normalize_text(faq_question) in normalized_message:
            await update.message.reply_text(faq_answer)
            return

    # التحقق من التحيات
    if normalized_message in greetings:
        await update.message.reply_text("وعليكم السلام! كيف يمكنني مساعدتك؟ 😊")
        return

    # متابعة العملية العادية إذا لم تكن تحية أو سؤال متكرر
    question = message
    context.user_data['current_question'] = question

    category_buttons = [
        [InlineKeyboardButton(category_mapping[key], callback_data=key) for key in list(category_mapping.keys())[:4]],
        [InlineKeyboardButton(category_mapping[key], callback_data=key) for key in list(category_mapping.keys())[4:8]],
        [InlineKeyboardButton(category_mapping[key], callback_data=key) for key in list(category_mapping.keys())[8:11]],
        [InlineKeyboardButton("بحث عام", callback_data='search_general')]
    ]
    reply_markup = InlineKeyboardMarkup(category_buttons)

    await update.message.reply_text("من فضلك اختر القسم الذي تريد البحث فيه:", reply_markup=reply_markup)

# معالجة الأزرار
async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data in category_mapping:
        selected_category = query.data
        question = context.user_data.get('current_question', "")
        
        # إخفاء الرسالة الأصلية
        await query.edit_message_text(f"جاري البحث في القسم: {category_mapping[selected_category]}...")

        # البحث في القسم المحدد
        results = get_answers_from_firebase(question, selected_category)
        context.user_data['results'] = results
        context.user_data['result_index'] = 0

        if results:
            # عرض الإجابة الأولى
            await display_answer(update, context, results[0])
        else:
            # إذا لم يتم العثور على نتائج في Firebase، البحث في Google
            answer, link = google_search(question)
            await query.message.reply_text(f"من جوجل:\n{answer}\n{link}")

    elif query.data == 'search_general':  # زر البحث العام
        question = context.user_data.get('current_question', "")
        all_results = []

        # البحث في جميع الأقسام
        for key in list(category_mapping.keys())[:8]:
            results = get_answers_from_firebase(question, key)
            all_results.extend(results)

        # إخفاء الرسالة الأصلية
        await query.edit_message_text("جاري البحث بشكل عام...")

        if all_results:
            context.user_data['results'] = all_results
            context.user_data['result_index'] = 0
            await display_answer(update, context, all_results[0])
        else:
            answer, link = google_search(question)
            await query.message.reply_text(f"من جوجل:\n{answer}\n{link}")

    elif query.data == 'next_answer':  # عرض الإجابة التالية
        results = context.user_data.get('results', [])
        result_index = context.user_data.get('result_index', 0) + 1

        if results and result_index < len(results):
            context.user_data['result_index'] = result_index
            await display_answer(update, context, results[result_index])
        else:
            await query.message.reply_text("لا توجد إجابة أخرى متوفرة.")

    elif query.data == 'end':  # إنهاء الإجابة
        await query.message.reply_text("تم إنهاء الإجابة. شكرًا لك!")

# عرض الإجابة
async def display_answer(update, context, result):
    category = result.get('category', 'unknown')
    question_id = result.get('id', 'unknown')

    # جلب القيم الحالية من Firebase
    question_ref = db.reference(f"questions/{category}/{question_id}")
    question_data = question_ref.get() or {}
    likes_count = question_data.get("likes", 0)
    dislikes_count = question_data.get("dislikes", 0)

    # بناء الرد الأساسي
    reply = f"الإجابة:\n{result['answer']}\nالقسم: {category}\n"
    if result['source_link']:
        reply += f"المصدر: <a href='{result['source_link']}'>رابط المصدر</a>\n"
    if result['video_url']:
        reply += f"شاهد: <a href='{result['video_url']}'>رابط الفيديو</a>\n"

    # عرض الإحصائيات
    reply += f"👍 {likes_count} | 👎 {dislikes_count}"

    # إرسال الرد النهائي
    await update.callback_query.message.reply_text(reply, parse_mode='HTML')

    # عرض أزرار التفاعل
    buttons = [
        [
            InlineKeyboardButton("👍", callback_data=f"like:{category}:{question_id}"),
            InlineKeyboardButton("👎", callback_data=f"dislike:{category}:{question_id}")
        ],
        [
            InlineKeyboardButton("إجابة أخرى", callback_data='next_answer'),
            InlineKeyboardButton("انتهى", callback_data='end')
        ]
    ]
    reply_markup = InlineKeyboardMarkup(buttons)
    await update.callback_query.message.reply_text("هل هذه الإجابة مفيدة؟", reply_markup=reply_markup)

# معالجة التقييمات
async def handle_rating(update, context):
    query = update.callback_query
    await query.answer()

    # تقسيم البيانات المستلمة
    try:
        action, category, question_id = query.data.split(":")
    except ValueError:
        await query.message.reply_text("حدث خطأ في البيانات المرسلة.")
        return

    # مرجع Firebase للمسار المحدد
    question_ref = db.reference(f"questions/{category}/{question_id}")

    # جلب القيم الحالية من Firebase
    question_data = question_ref.get()
    if not question_data:
        await query.message.reply_text("لم يتم العثور على السؤال المحدد.")
        return

    # تحديث القيم بناءً على الإجراء (إعجاب أو عدم إعجاب)
    if action == "like":
        current_likes = question_data.get("likes", 0)
        question_ref.update({"likes": current_likes + 1})
    elif action == "dislike":
        current_dislikes = question_data.get("dislikes", 0)
        question_ref.update({"dislikes": current_dislikes + 1})

    # جلب القيم الجديدة من Firebase بعد التحديث
    updated_data = question_ref.get()
    updated_likes = updated_data.get("likes", 0)
    updated_dislikes = updated_data.get("dislikes", 0)

    # تحديث الرسالة الأصلية
    updated_message = re.sub(
        r"👍 \d+ \| 👎 \d+",
        f"👍 {updated_likes} | 👎 {updated_dislikes}",
        query.message.text
    )
    await query.message.edit_text(updated_message, parse_mode='HTML')

# إرسال الصور
async def send_image(message, image_url):
    try:
        response = requests.get(image_url)
        if response.status_code == 200:
            await message.reply_photo(photo=response.content)
        else:
            await message.reply_text("تعذر تحميل الصورة.")
    except Exception as e:
        await message.reply_text(f"حدث خطأ أثناء تحميل الصورة: {e}")

# عرض الإحصائيات
async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_count = get_user_count()
    await update.message.reply_text(f"عدد المستخدمين الحاليين: {user_count}")

# أوامر بدء البوت
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await log_user(update)  # تسجيل المستخدم
    await update.message.reply_text("مرحبًا! اكتب سؤالك.")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("أرسل سؤالك، وسأبحث لك عن الإجابة.")


# تشغيل البوت
def main():
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_question))
    application.add_handler(CallbackQueryHandler(button))
    application.add_handler(CallbackQueryHandler(handle_rating, pattern=r"^(like|dislike):"))
    application.run_polling()

if __name__ == '__main__':
    main()
