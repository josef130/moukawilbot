import requests
import firebase_admin
from firebase_admin import credentials, db
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
import re
import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize

# تحميل بيانات NLTK
nltk.download('punkt')
nltk.download('stopwords')

# إعداد قائمة كلمات التوقف
arabic_stopwords = set(stopwords.words('arabic'))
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
    'category1': 'الرئيسية',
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

# عدادات الإحصائيات
total_answers = 0
section_usage = {key: 0 for key in category_mapping.keys()}
popular_questions = {}

# تطبيع النصوص
def normalize_text(text):
    text = re.sub(r'[^\w\s]', '', text)
    text = re.sub(r'[ًٌٍَُِّْ]', '', text)
    text = text.lower()
    text = text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    return text.strip()

def process_long_text(text):
    # نقوم بتقسيم النص الطويل إلى فقرات صغيرة
    sentences = nltk.sent_tokenize(text)  
    all_keywords = []
    for sentence in sentences:
        keywords = extract_keywords(sentence)
        all_keywords.extend(keywords)
    return all_keywords


# استخراج الكلمات الدلالية
def extract_keywords(text):
    normalized_text = normalize_text(text)
    tokens = word_tokenize(normalized_text)
    keywords = [word for word in tokens if word not in arabic_stopwords and len(word) > 2]
    return keywords

def search_keywords_in_firebase(keywords):
    ref = db.reference('questions')
    all_categories_data = ref.get()
    results = []

    if isinstance(all_categories_data, dict):
        for category, category_data in all_categories_data.items():
            if isinstance(category_data, dict):
                for key, value in category_data.items():
                    if isinstance(value, dict) and 'question' in value and 'answer' in value:
                        normalized_db_question = normalize_text(value['question'])
                        if any(keyword in normalized_db_question for keyword in keywords):
                            results.append({
                                'answer': value['answer'],
                                'category': category_mapping.get(category, 'غير محدد'),
                                'image_url': value.get('image_url', None),
                                'source_link': value.get('source_link', None),
                                'video_url': value.get('video_url', None)
                            })
    return results

# تسجيل الإحصائيات
def log_question(question):
    ref = db.reference('logged_questions')
    normalized_question = normalize_text(question)
    question_data = ref.child(normalized_question).get() or {'count': 0}
    question_data['count'] += 1
    ref.child(normalized_question).set(question_data)

    # تحديث قائمة الأسئلة الأكثر شيوعًا
    popular_questions[normalized_question] = question_data['count']

def update_section_usage(section):
    global section_usage
    if section in section_usage:
        section_usage[section] += 1
        print(f"Section usage updated for {section}: {section_usage[section]}")

def increment_answer_count():
    global total_answers
    total_answers += 1
    print(f"Total answers updated: {total_answers}")

# البحث في جميع أقسام Firebase
def search_all_categories_from_firebase(question):
    ref = db.reference('questions')
    all_categories_data = ref.get()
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
    user = update.message.from_user

    # استخراج البيانات الجديدة
    new_data = {
        'first_name': user.first_name or "unknown",
        'last_name': user.last_name or "unknown",
        'username': user.username or "unknown",
        'language_code': user.language_code or "unknown",
        'added_at': update.message.date.isoformat()
    }

    # إعداد مرجع Firebase
    ref = db.reference(f'bot_users/{user_id}')
    current_data = ref.get()

    # إذا لم يكن المستخدم موجودًا، يتم الإضافة مباشرة
    if not current_data:
        ref.set(new_data)
    else:
        # تحديث فقط عند وجود تغييرات
        updated_data = {key: value for key, value in new_data.items() if current_data.get(key) != value}
        if updated_data:
            ref.update(updated_data)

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
                        'question': value['question'],
                        'answer': value['answer'],
                        'category': category_mapping.get(category, 'غير محدد'),
                        'image_url': value.get('image_url', None),
                        'source_link': value.get('source_link', None),
                        'video_url': value.get('video_url', None)
                    })
    return results

# البحث في Google
def google_search(query):
    log_question(query)  # تسجيل السؤال
    url = f"https://www.googleapis.com/customsearch/v1?q={query}&key={API_KEY}&cx={CSE_ID}"
    response = requests.get(url)

    if response.status_code == 200:
        data = response.json()
        if 'items' in data:
            return [
                {
                    'snippet': item.get('snippet', 'لم أتمكن من العثور على معلومات.'),
                    'link': item.get('link', '')
                }
                for item in data['items']
            ]
        else:
            return []
    else:
        return []
    
async def show_logged_questions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ref = db.reference('logged_questions')
    logged_questions = ref.get() or {}
    message = "الأسئلة المسجلة:\n"
    for question, data in logged_questions.items():
        message += f"{question}: {data['count']} مرة\n"
    await update.message.reply_text(message)   

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

# التعامل مع الرسائل
async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # تسجيل المستخدم
    await log_user(update)

    # قراءة الرسالة الواردة
    message = update.message.text.strip()

    # تسجيل السؤال
    log_question(message)

    # استخراج الكلمات الدلالية
    keywords = process_long_text(message)
    print(f"Keywords extracted: {keywords}")

    # البحث في Firebase باستخدام الكلمات الدلالية
    firebase_results = search_keywords_in_firebase(keywords)
    if firebase_results:
        context.user_data['results'] = firebase_results
        context.user_data['result_index'] = 0
        await display_answer(update, context, firebase_results[0])
        return

    # إذا لم يتم العثور على نتائج في Firebase، البحث في Google
    google_results = google_search(' '.join(keywords))
    if google_results:
        context.user_data['google_results'] = google_results
        context.user_data['google_index'] = 0
        await display_google_answer(update, context, google_results[0])
        return
    else:
        await update.message.reply_text("لم أتمكن من العثور على معلومات.")

    # تطبيع النص
    normalized_message = normalize_text(message)

    # جلب البيانات من Firebase
    greetings = get_greetings()  # قائمة التحيات من Firebase
    faqs = get_faqs()  # قاموس الأسئلة المتكررة من Firebase

    # التحقق من الأسئلة المتكررة
    for faq_question, faq_answer in faqs.items():
        if normalize_text(faq_question) in normalized_message:
            await update.message.reply_text(faq_answer)
            return

    # التحقق من التحيات
    if normalized_message in greetings:
        await update.message.reply_text("وعليكم السلام! كيف يمكنني مساعدتك؟ 😊")
        return

    # إذا لم يكن السؤال تحية أو سؤال متكرر
    question = message
    context.user_data['current_question'] = question

    # إنشاء أزرار التصنيفات
    category_buttons = [
        [InlineKeyboardButton(category_mapping[key], callback_data=key) for key in list(category_mapping.keys())[:4]],
        [InlineKeyboardButton(category_mapping[key], callback_data=key) for key in list(category_mapping.keys())[4:8]],
        [InlineKeyboardButton(category_mapping[key], callback_data=key) for key in list(category_mapping.keys())[8:11]],
        [InlineKeyboardButton("بحث عام", callback_data='search_general')]
    ]
    reply_markup = InlineKeyboardMarkup(category_buttons)

    # إرسال الرد مع أزرار الخيارات
    await update.message.reply_text("من فضلك اختر القسم الذي تريد البحث فيه:", reply_markup=reply_markup)

# معالجة الأزرار
async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data in category_mapping:  # البحث في قسم محدد
        selected_category = query.data
        update_section_usage(selected_category)  # تسجيل استخدام القسم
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
            google_results = google_search(question)
            context.user_data['google_results'] = google_results
            context.user_data['google_index'] = 0

            if google_results:
                await display_google_answer(update, context, google_results[0])
            else:
                await query.message.reply_text("لم أتمكن من العثور على معلومات في Google.")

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
            google_results = google_search(question)
            context.user_data['google_results'] = google_results
            context.user_data['google_index'] = 0

            if google_results:
                await display_google_answer(update, context, google_results[0])
            else:
                await query.message.reply_text("لم أتمكن من العثور على معلومات في Google.")

    elif query.data == 'next_answer':  # عرض الإجابة التالية من Firebase
        results = context.user_data.get('results', [])
        result_index = context.user_data.get('result_index', 0) + 1

        if results and result_index < len(results):
            context.user_data['result_index'] = result_index

            # إخفاء الرسالة السابقة قبل عرض الرسالة الجديدة
            await query.edit_message_text("سيتم اظهار اجابة أخرى...")

            await display_answer(update, context, results[result_index])
        else:
            await query.message.reply_text("لا توجد إجابة أخرى متوفرة.")

    elif query.data == 'google_next_answer':  # عرض الإجابة التالية من Google
        google_results = context.user_data.get('google_results', [])
        google_index = context.user_data.get('google_index', 0) + 1

        if google_index < len(google_results):
            context.user_data['google_index'] = google_index
            await display_google_answer(update, context, google_results[google_index])
        else:
            await query.message.reply_text("لا توجد نتائج إضافية من Google.")

    elif query.data == 'end':  # إنهاء الإجابة
        await query.message.reply_text("تم إنهاء الإجابة. شكرًا لك!")

    elif query.data == 'google_end':  # إنهاء البحث في Google
        await query.message.reply_text("تم إنهاء الإجابة. شكرًا لك!")

async def display_google_answer(update, context, result):
    snippet = result['snippet']
    link = result['link']

    reply = f"إجابة من Google:\n{snippet}\n<a href='{link}'>رابط المصدر</a>"

    # عرض الإجابة
    await update.callback_query.message.reply_text(reply, parse_mode='HTML')

    # عرض أزرار التفاعل
    buttons = [
        [
            InlineKeyboardButton("إجابة أخرى", callback_data='google_next_answer'),
            InlineKeyboardButton("انتهى", callback_data='google_end')
        ]
    ]
    reply_markup = InlineKeyboardMarkup(buttons)
    await update.callback_query.message.reply_text("هل هذه الإجابة مفيدة؟", reply_markup=reply_markup)

# تقسيم النصوص الطويلة
def split_message(message, max_length=4096):
    return [message[i:i + max_length] for i in range(0, len(message), max_length)]

# عرض الإجابة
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
            InlineKeyboardButton("إجابة أخرى", callback_data='next_answer'),
            InlineKeyboardButton("انتهى", callback_data='end')
        ]
    ]
    reply_markup = InlineKeyboardMarkup(buttons)
    await update.callback_query.message.reply_text("هل هذه الإجابة مفيدة؟", reply_markup=reply_markup)

# إرسال الصور
async def send_image(message, image_url):
    """
    إرسال الصور إذا توفرت في الإجابة.
    """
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
    user_count = get_user_count()  # الحصول على عدد المستخدمين
    stats_message = (
        f"عدد المستخدمين الحاليين: {user_count}\n"
        f"عدد الإجابات المقدمة: {total_answers}\n"
        f"الأقسام الأكثر استخدامًا:\n" +
        '\n'.join([f"{category_mapping[key]}: {value}" for key, value in section_usage.items() if value > 0])
    )
    await update.message.reply_text(stats_message)

# عرض الأسئلة الأكثر شيوعًا
async def popular_questions_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    sorted_questions = sorted(popular_questions.items(), key=lambda x: x[1], reverse=True)
    popular_message = "الأسئلة الأكثر شيوعًا:\n"
    for question, count in sorted_questions[:5]:
        popular_message += f"{question}: {count} مرة\n"
    await update.message.reply_text(popular_message)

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
    application.add_handler(CommandHandler("popular", popular_questions_command))
    application.add_handler(CommandHandler("logged_questions", show_logged_questions))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_question))
    application.add_handler(CallbackQueryHandler(button))
    application.run_polling()

if __name__ == '__main__':
    main()
