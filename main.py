import requests
import firebase_admin
from firebase_admin import credentials, db
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
import telegram
import re
import openai
import asyncio
from user import add_user_commands, handle_account_buttons, handle_message, confirm_transfer, cancel_transfer 
from specialized_prompt import specialized_prompt
from media_utils import send_images_slideshow
from user import deduct_points  # استيراد وظيفة خصم النقاط
from user import show_account_dashboard  # استيراد دالة عرض الحساب
from voucher import redeem_voucher

# تحميل ملف JSON الخاص بـ serviceAccountKey
cred = credentials.Certificate('serviceAccountKey.json')
firebase_admin.initialize_app(cred, {
    'databaseURL': 'https://moukawil-bot-4279f-default-rtdb.firebaseio.com/'
})

# إعداد المتغيرات البيئية
API_KEY = 'AIzaSyBPaT2G7I8lNVBI5xynGwq9G024MqtOYG8'  # استبدل بـ API Key الخاص بك
CSE_ID = 'b69f2fd9ab753418a'  # استبدل بـ Custom Search Engine ID الخاص بك
TELEGRAM_TOKEN = '7267640407:AAFj9zz6DiOXFUqyiCGExNrD5aT97myv1_c'  # استبدل بـ Token الخاص بك
# TELEGRAM_TOKEN TEST : 7267640407:AAFj9zz6DiOXFUqyiCGExNrD5aT97myv1_c
# TELEGRAM_TOKEN LIVE : 7910114300:AAFBHQd-dtutJ98QYRp9QoD4sZ1T72WxKSY

# استبدل بمفتاح OpenAI الخاص بك
OPENAI_API_KEY = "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"
openai.api_key = OPENAI_API_KEY

# عرض الإجابة بالذكاء الاصطناعي
async def display_ai_answer(update, context, answer, sources, image_url, video_url):
    reply = f"{answer}\n"
    
    # إرسال الرد قبل الأزرار
    await update.message.reply_text(reply, parse_mode='HTML')
    
    # إرسال الصورة إذا توفرت
    if image_url:
        await send_image(update.message, image_url)

        # عرض أزرار التفاعل
        reply_buttons = [
            [InlineKeyboardButton("📚 المصدر", callback_data='show_sources')],
            [InlineKeyboardButton("🔄 سؤال آخر", callback_data='new_ai_question'), InlineKeyboardButton("🚫 انتهى", callback_data='end_ai_session')]
        ]
        reply_markup = InlineKeyboardMarkup(reply_buttons)
        sent_message = await update.message.reply_text("خيارات إضافية متاحة لك:", reply_markup=reply_markup)

        # حفظ معرف الرسالة ليتم حذفها لاحقًا عند سؤال جديد
        context.user_data["last_message_id"] = sent_message.message_id

    # حفظ المصادر في context.user_data لعرضها لاحقًا
    context.user_data['sources'] = sources
    context.user_data['video_url'] = video_url
    context.user_data['image_url'] = image_url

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
google_answers_count = 0
open_ai_answers_count = 0
section_usage = {key: 0 for key in category_mapping.keys()}
popular_questions = {}

# تطبيع النصوص
def normalize_text(text):
    text = re.sub(r'[^\w\s]', '', text)
    text = re.sub(r'[ًٌٍَُِّْ]', '', text)
    text = text.lower()
    text = text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    return text.strip()

# تسجيل الإحصائيات
def log_question(question):
    ref = db.reference('logged_questions')
    normalized_question = normalize_text(question)
    question_data = ref.child(normalized_question).get() or {'count': 0}
    question_data['count'] += 1
    ref.child(normalized_question).set(question_data)

    # تحديث قائمة الأسئلة الأكثر شيوعًا
    popular_questions[normalized_question] = question_data['count']

# دالة لتسجيل الأسئلة التي يتم الإجابة عليها بالذكاء الاصطناعي
def log_question_ai(question):
    ref = db.reference('logged_questions_ai')
    normalized_question = normalize_text(question)
    question_data = ref.child(normalized_question).get() or {'count': 0}
    question_data['count'] += 1
    ref.child(normalized_question).set(question_data)

# تحديث استخدام الأقسام مع الحفظ إلى Firebase
def update_section_usage(section):
    global section_usage
    if section in section_usage:
        section_usage[section] += 1
        print(f"Section usage updated for {section}: {section_usage[section]}")
        save_stats()

# تحميل استخدام الأقسام عند بدء تشغيل التطبيق
def load_section_usage():
    global section_usage
    ref = db.reference('section_usage')
    saved_usage = ref.get()
    if saved_usage:
        section_usage.update(saved_usage)

def increment_answer_count(is_ai=False, is_google=False):
    global total_answers, open_ai_answers_count, google_answers_count
    total_answers += 1
    if is_ai:
        open_ai_answers_count += 1
    if is_google:
        google_answers_count += 1
    save_stats()
    print(f"Total answers updated: {total_answers}, AI answers: {open_ai_answers_count}, Google answers: {google_answers_count}")

# حفظ الإحصائيات إلى Firebase
def save_stats():
    ref = db.reference('stats_number')
    ref.set({
        'total_answers': total_answers,
        'open_ai_answers_count': open_ai_answers_count,
        'google_answers_count': google_answers_count,
        'section_usage': section_usage
    })

# استرجاع الإحصائيات من Firebase عند بدء البوت
def load_stats():
    global total_answers, open_ai_answers_count, google_answers_count, section_usage
    ref = db.reference('stats_number')
    stats = ref.get()

    if stats:
        total_answers = stats.get('total_answers', 0)
        open_ai_answers_count = stats.get('open_ai_answers_count', 0)
        google_answers_count = stats.get('google_answers_count', 0)
        section_usage = stats.get('section_usage', {key: 0 for key in category_mapping.keys()})
    else:
        total_answers = 0
        open_ai_answers_count = 0
        google_answers_count = 0
        section_usage = {key: 0 for key in category_mapping.keys()}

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

    new_data = {
        'first_name': user.first_name or "unknown",
        'last_name': user.last_name or "unknown",
        'username': user.username or "unknown",
        'language_code': user.language_code or "unknown",
        'added_at': update.message.date.isoformat()
    }

    ref = db.reference(f'bot_users/{user_id}')
    current_data = ref.get()

    if not current_data:
        ref.set(new_data)
    else:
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
    category_data = ref.child(category).get()
    results = []

    normalized_question = normalize_text(question)

    if isinstance(category_data, dict):
        for key, value in category_data.items():
            if isinstance(value, dict) and 'question' in value and 'answer' in value:
                normalized_db_question = normalize_text(value['question'])
                normalized_db_answer = normalize_text(value['answer'])

                if normalized_question in normalized_db_question:
                    results.insert(0, {
                        'question': value['question'],
                        'answer': value['answer'],
                        'category': category_mapping.get(category, 'غير محدد'),
                        'image_url': value.get('image_url', None),
                        'source_link': value.get('source_link', None),
                        'video_url': value.get('video_url', None)
                    })
                elif 'tags' in value:
                    normalized_db_tags = [normalize_text(tag) for tag in value['tags']]
                    if normalized_question in normalized_db_tags:
                        results.append({
                            'question': value['question'],
                            'answer': value['answer'],
                            'category': category_mapping.get(category, 'غير محدد'),
                            'image_url': value.get('image_url', None),
                            'source_link': value.get('source_link', None),
                            'video_url': value.get('video_url', None)
                        })
                elif normalized_question in normalized_db_answer:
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
    global google_answers_count
    log_question(query)
    url = f"https://www.googleapis.com/customsearch/v1?q={query}&key={API_KEY}&cx={CSE_ID}"
    response = requests.get(url)

    if response.status_code == 200:
        data = response.json()
        if 'items' in data:
            increment_answer_count(is_google=True)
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

def fetch_all_sections_from_firebase():
    ref = db.reference('questions')
    all_data = ref.get()
    result_data = []

    if isinstance(all_data, dict):
        for category, questions in all_data.items():
            if isinstance(questions, dict):
                for key, value in questions.items():
                    if 'question' in value and 'answer' in value:
                        result_data.append({
                            "category": category_mapping.get(category, 'غير محدد'),
                            "question": value['question'],
                            "answer": value['answer'],
                            "image_url": value.get('image_url', None),
                            "source_link": value.get('source_link', None),
                            "video_url": value.get('video_url', None)
                        })
    return result_data    

# التعامل مع الرسائل
async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await log_user(update)

    # التحقق مما إذا كان المستخدم في وضع انتظار لتحويل النقاط أو إدخال قسيمة
    if context.user_data.get("waiting_for_username") or context.user_data.get("waiting_for_points"):
        await handle_message(update, context)  # توجيه الرسائل المتعلقة بتحويل النقاط إلى handle_message
        return  # إيقاف تنفيذ باقي الكود إذا كان المستخدم في وضع انتظار

    # التحقق مما إذا كان المستخدم في وضع إدخال قسيمة
    if context.user_data.get("waiting_for_voucher"):
        context.user_data["waiting_for_voucher"] = False  # إلغاء وضع الانتظار
        user_id = update.message.from_user.id
        voucher_code = update.message.text.strip()
        
        await redeem_voucher(user_id, voucher_code, update, context)
        return

    user_id = update.message.from_user.id
    new_balance = await deduct_points(user_id)
    if new_balance == -1:
        await update.message.reply_text("رصيدك غير كافٍ لطرح السؤال. يرجى إعادة شحن رصيدك.")
        await show_account_dashboard(update, context)  # استدعاء لوحة الحساب
        return  # إيقاف تنفيذ باقي الكود

    message = update.message.text.strip()
    message = message.replace('\n', ' ').strip()

    # إرسال رسالة أولية "جاري الإجابة..."
    loading_message = await update.message.reply_text("🟢🟢🟢🟢")

    # تحديث الرسالة بإضافة نقاط متزايدة لتوضيح المعالجة
    previous_text = ""  # متغير لحفظ النص السابق
    # تحديث الرسالة بإضافة نقاط متزايدة لتوضيح المعالجة
    previous_text = ""  # متغير لحفظ النص السابق
    num_balls = 5  # عدد الكرات المبدئي

    for i in range(5):  # عدد التحديثات (يمكنك زيادته حسب الحاجة)
        await asyncio.sleep(1.5)  # انتظار 1.5 ثانية
        new_text = "🟢" * (num_balls + i)  # إضافة كرة جديدة في كل تحديث

        if new_text != previous_text:  # تحديث فقط إذا تغير النص
            try:
                await loading_message.edit_text(new_text)
                previous_text = new_text
            except telegram.error.BadRequest:
                pass  # تجاهل الخطأ إذا لم يتمكن من التعديل

    # البحث عن الإجابة في Firebase
    firebase_data = fetch_all_sections_from_firebase()

    # البحث عن السؤال في قاعدة البيانات
    result = None
    for data in firebase_data:
        if normalize_text(message) in normalize_text(data['question']) or normalize_text(message) in normalize_text(data['answer']):
            result = data
            break  # أخذ أول نتيجة تطابق البحث

    # حذف الرسالة السابقة التي تحتوي على الأزرار إن وجدت
    if "last_message_id" in context.user_data:
        try:
            await context.bot.delete_message(
                chat_id=update.effective_chat.id,
                message_id=context.user_data["last_message_id"]
            )
        except Exception as e:
            print(f"تعذر حذف الرسالة السابقة: {e}")

    if "ai_conversation" not in context.user_data:
        context.user_data["ai_conversation"] = [{"role": "system", "content": "أنت مساعد ذكي يقدم إجابات دقيقة وموجزة."}]

    context.user_data["ai_conversation"].append({"role": "user", "content": message})

    if len(context.user_data["ai_conversation"]) > 10:
        context.user_data["ai_conversation"].pop(1)

    try:
        log_question_ai(message)

        # البحث عن البيانات المتعلقة بالسؤال في Firebase
        related_data = [data for data in firebase_data if normalize_text(message) in normalize_text(data['question']) or normalize_text(message) in normalize_text(data['answer'])]

        # تحويل بيانات Firebase إلى نص مناسب لتمريره إلى OpenAI
        firebase_context = "\n".join(
            [f"القسم: {data['category']}\nالسؤال: {data['question']}\nالإجابة: {data['answer']}" for data in firebase_data]
        )

        # إرسال الطلب إلى OpenAI
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "أنت مساعد ذكي يقدم إجابات دقيقة وموجزة."},
                {"role": "system", "content": f"هذه قائمة البيانات المحدثة التي يمكن البحث فيها:\n\n{firebase_context}"}
            ] + context.user_data["ai_conversation"],
            max_tokens=300,
            temperature=0.7
        )

        answer = response.choices[0].message['content'].strip()

        if "last_sent_message" in context.user_data and context.user_data["last_sent_message"] == answer:
            return

        context.user_data["last_sent_message"] = answer  # تحديث الإجابة الأخيرة

        await loading_message.edit_text(answer, parse_mode='HTML')  # إرسال الإجابة فقط مرة واحدة


        increment_answer_count(is_ai=True)

        # حفظ المصادر في context.user_data لعرضها لاحقًا
        context.user_data['sources'] = [data['source_link'] for data in related_data if data.get('source_link')]
        context.user_data['video_urls'] = [data['video_url'] for data in related_data if data.get('video_url')]
        context.user_data['image_urls'] = [data['image_url'] for data in related_data if data.get('image_url')]

        # عرض أزرار التفاعل
        reply_buttons = [
            [InlineKeyboardButton("📚 المصدر", callback_data='show_sources')],
            [InlineKeyboardButton("🔄 سؤال آخر", callback_data='new_ai_question'), InlineKeyboardButton("🚫 انتهى", callback_data='end_ai_session')]
        ]
        reply_markup = InlineKeyboardMarkup(reply_buttons)
        sent_message = await update.message.reply_text("خيارات إضافية متاحة لك:", reply_markup=reply_markup)

        # حفظ معرف الرسالة ليتم حذفها لاحقًا عند سؤال جديد
        context.user_data["last_message_id"] = sent_message.message_id

    except Exception as e:
        print(f"خطأ أثناء استخدام OpenAI: {e}")
        await update.message.reply_text("حدث خطأ أثناء البحث الذكي. حاول مرة أخرى.")


async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()



    if query.data == 'show_sources':
        sources = context.user_data.get('sources', [])
        video_urls = context.user_data.get('video_urls', [])
        image_urls = context.user_data.get('image_urls', [])

        reply = "**المصادر والمراجع:**\n"
        if sources:
            reply += "\n".join([f"- <a href='{src}'>رابط المصدر {i+1}</a>" for i, src in enumerate(sources[:3])])
        
        if video_urls:
            reply += "\n\n**الفيديوهات المرفقة:**\n"
            reply += "\n".join([f"- <a href='{url}'>رابط الفيديو {i+1}</a>" for i, url in enumerate(video_urls[:3])])
        
        # إرسال الصور كـ slideshow أو صورة واحدة
        if image_urls:
            await send_images_slideshow(query.message, image_urls)
        
        await query.message.reply_text(reply, parse_mode='HTML')

    elif query.data == 'new_ai_question':
        context.user_data['ai_session'] = True
        context.user_data['ai_conversation'] = []
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text("تم إنهاء الجلسة السابقة. يمكنك الآن كتابة سؤالك الجديد.")

    elif query.data == 'end_ai_session':
        context.user_data['ai_session'] = False
        context.user_data['ai_conversation'] = []
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text("إذا احتجت أي شيء في المستقبل، لا تتردد في العودة! 😊 موفق في عملك. 🚀")

                                       

    elif query.data == 'category10':
        ref = db.reference('questions/category10/category10_question1')
        data = ref.get()

        if data:
            question = data.get('question', 'السؤال غير متوفر')
            answer = data.get('answer', 'الإجابة غير متوفرة')
            image_url = data.get('image_url', None)
            source_link = data.get('source_link', None)

            reply = f"السؤال: {question}\n\nالإجابة:\n{answer}"
            if source_link:
                reply += f"\nالمصدر: <a href='{source_link}'>رابط المصدر</a>"

            parts = split_message(reply, 1000)
            for part in parts:
                await query.message.reply_text(part, parse_mode='HTML')

            if image_url:
                await send_image(query.message, image_url)
        else:
            await query.message.reply_text("تعذر العثور على المعلومات الخاصة بقسم 'من نحن'.")

    elif query.data == 'category11':
        buttons = [
            [
                InlineKeyboardButton("البريد الإلكتروني", callback_data='email'),
                InlineKeyboardButton("استشارة خبير", callback_data='support')
            ]
        ]
        reply_markup = InlineKeyboardMarkup(buttons)
        await query.message.reply_text("اختر طريقة الاتصال بالدعم:", reply_markup=reply_markup)

    elif query.data == 'email':
        await query.message.reply_text("للتواصل عبر البريد الإلكتروني، يمكنك إرسال رسالة إلى: moukawil.info@gmail.com")

    elif query.data == 'support':
        ref = db.reference('experts')
        experts_data = ref.get()

        if experts_data:
            has_experts = False
            for expert_id, expert_info in experts_data.items():
                if expert_info.get("visible", False):
                    has_experts = True
                    name = expert_info.get("name", "خبير")
                telegram_link = expert_info.get("telegram_link", "#")
                description = expert_info.get("description", "بدون وصف")
                photo_url = expert_info.get("photo_url", None)

                if photo_url:
                    # إعداد أزرار Inline
                    keyboard = [
                        [InlineKeyboardButton("📩 إرسال رسالة", url=telegram_link)]
                    ]
                    reply_markup = InlineKeyboardMarkup(keyboard)

                    # إرسال الرسالة مع الصورة
                    await context.bot.send_photo(
                        chat_id=query.message.chat_id,
                        photo=photo_url,
                        caption=f"👤 <b>{name}</b>\n{description}",
                        parse_mode='HTML',
                        reply_markup=reply_markup
                    )
                else:
                    # إرسال الرسالة بدون صورة إذا لم تكن متوفرة
                    keyboard = [
                        [InlineKeyboardButton("📩 إرسال رسالة", url=telegram_link)]
                    ]
                    reply_markup = InlineKeyboardMarkup(keyboard)

                    await query.message.reply_text(
                        f"👤 <b>{name}</b>\n{description}",
                        parse_mode='HTML',
                        reply_markup=reply_markup
                    )
        
        # إرسال رسالة إذا لم يكن هناك مستشارون مرئيون
        if not has_experts:
            await query.message.reply_text("لا يوجد مستشارون مرئيون في الوقت الحالي.")
        else:
        # إرسال رسالة عند تعذر جلب البيانات من Firebase
          await query.message.reply_text("تعذر جلب قائمة المستشارين.")
 





    # البحث في قسم محدد
    elif query.data in category_mapping:
        selected_category = query.data
        question = context.user_data.get('current_question', "")

        # تسجيل السؤال عند اختيار القسم
        log_question(question)

        # تحديث الإحصائيات
        update_section_usage(selected_category)

        # عرض رسالة البحث
        await query.edit_message_text(f"جاري البحث في القسم: {category_mapping[selected_category]}...")

        # البحث في Firebase
        results = get_answers_from_firebase(question, selected_category)
        context.user_data['results'] = results
        context.user_data['result_index'] = 0

        if results:
            await display_answer(update, context, results[0])
        else:
            google_results = google_search(question)
            context.user_data['google_results'] = google_results
            context.user_data['google_index'] = 0

            if google_results:
                await display_google_answer(update, context, google_results[0])
            else:
                await query.message.reply_text("لم أتمكن من العثور على معلومات.")


    elif query.data == 'search_general':  # زر البحث العام
        question = context.user_data.get('current_question', "")
        all_results = []

        # البحث في جميع الأقسام
        for key in category_mapping.keys():
            results = get_answers_from_firebase(question, key)
            all_results.extend(results)

        # إخفاء الرسالة الأصلية
        await query.edit_message_text("جاري البحث بشكل عام...")

        # ترتيب الأولويات للبحث العام
        priority_results = sorted(
            all_results,
            key=lambda result: (
                'question' in result and normalize_text(question) in normalize_text(result['question']),
                'tags' in result and normalize_text(question) in [normalize_text(tag) for tag in result.get('tags', [])],
                'answer' in result and normalize_text(question) in normalize_text(result['answer'])
            ),
            reverse=True
        )

        if priority_results:
            context.user_data['results'] = priority_results
            context.user_data['result_index'] = 0
            await display_answer(update, context, priority_results[0])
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
        result_index = context.user_data.get('result_index', 0)

        # تحديث المؤشر للانتقال إلى الإجابة التالية
        result_index += 1

        if results and result_index < len(results):
            context.user_data['result_index'] = result_index
             # عرض الإجابة التالية
            await query.edit_message_text("جاري البحث...")  # تعديل الرسالة هنا
            await display_answer(update, context, results[result_index])
        else:
             # إذا لم توجد إجابة أخرى
            await query.edit_message_text("لا توجد إجابة أخرى متوفرة.")  # حذف الرسالة السابقة

    elif query.data == 'google_next_answer':  # عرض الإجابة التالية من Google
        google_results = context.user_data.get('google_results', [])
        google_index = context.user_data.get('google_index', 0) + 1

        if google_index < len(google_results):
            context.user_data['google_index'] = google_index

            # عرض رسالة "جاري البحث" مؤقتًا
            await query.message.reply_text("جاري البحث...")

            # حذف الرسالة التي تحتوي على أزرار التفاعل
            await query.message.delete()

            await display_google_answer(update, context, google_results[google_index])
        
        else:
            # حذف الرسالة التي تحتوي على أزرار التفاعل
            await query.message.delete()

            await query.message.reply_text("لا توجد نتائج إضافية من النيت.")

    if query.data == 'end':  # إنهاء الإجابة
        # حذف الرسالة التي تحتوي على أزرار التفاعل
        await query.message.delete()
        # إرسال رسالة شكر
        await query.message.reply_text("تم إنهاء الإجابة. شكرًا لك!")
    
    elif query.data == 'google_end':  # إنهاء البحث في Google
        # حذف الرسالة التي تحتوي على أزرار التفاعل
        await query.message.delete()
        # إرسال رسالة شكر
        await query.message.reply_text("تم إنهاء الإجابة. شكرًا لك!")

def fetch_all_sections_from_firebase():
    """
    تقوم بجلب جميع بيانات الأقسام من Firebase
    """
    ref = db.reference('questions')  # جذر الأقسام
    all_data = ref.get()
    result_data = []

    if isinstance(all_data, dict):
        for category, questions in all_data.items():
            if isinstance(questions, dict):
                for key, value in questions.items():
                    if 'question' in value and 'answer' in value:
                        result_data.append({
                            "category": category_mapping.get(category, 'غير محدد'),
                            "question": value['question'],
                            "answer": value['answer'],
                            "image_url": value.get('image_url', None),
                            "source_link": value.get('source_link', None),
                            "video_url": value.get('video_url', None)
                        })
    return result_data       

async def display_google_answer(update, context, result):
    snippet = result['snippet']
    link = result['link']

    reply = f"الإجابة المقترحة من النيت:\n{snippet}\n<a href='{link}'>رابط المصدر</a>"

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
    """
    تقسيم الرسالة إلى أجزاء مع مراعاة التوقف عند نهاية الجمل أو الفقرات.
    """
    if len(message) <= max_length:
        return [message]

    # تقسيم الرسالة عند نقاط التوقف الطبيعية (نهاية الجملة: .!؟)
    parts = []
    while len(message) > max_length:
        split_index = message[:max_length].rfind(".")
        if split_index == -1:  # إذا لم توجد نقطة توقف، حاول البحث عن مسافة
            split_index = message[:max_length].rfind(" ")
        if split_index == -1:  # إذا لم توجد مسافة أيضًا، قسّم النص بشكل قسري
            split_index = max_length
        parts.append(message[:split_index + 1].strip())
        message = message[split_index + 1:].strip()

    # إضافة الجزء الأخير
    if message:
        parts.append(message)
    return parts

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

    # تقسيم النص الطويل إلى أجزاء
    parts = split_message(reply, 1000)

    # إرسال كل جزء من النص بشكل منفصل مع تأخير
    for part in parts:
        await update.callback_query.message.reply_text(part, parse_mode='HTML')
        await asyncio.sleep(2)  # تأخير لمدة ثانيتين

    # البحث عن الإجابة في Firebase
    firebase_data = fetch_all_sections_from_firebase()

    # البحث عن السؤال في قاعدة البيانات
    result = None
    for data in firebase_data:
        if normalize_text(message) in normalize_text(data['question']) or normalize_text(message) in normalize_text(data['answer']):
            result = data
            break  # أخذ أول نتيجة تطابق البحث

    # التحقق من أن `result` يحتوي على بيانات قبل محاولة الوصول إلى `image_url`
    if result:
        image_urls = [result['image_url']] if 'image_url' in result and result['image_url'] else []
        if image_urls:
            await send_images_slideshow(update.message, image_urls)

    # عرض أزرار التفاعل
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

async def send_images_slideshow(message, image_urls):
    """
    إرسال الصور كمجموعة (سلايد شو) أو صورة تلو الأخرى مع أزرار تحكم.
    """
    if not image_urls:
        await message.reply_text("لم يتم العثور على صور مرفقة.")
        return
    
    if len(image_urls) > 1:
        media = []
        for url in image_urls:
            response = requests.get(url)
            if response.status_code == 200:
                media.append(InputMediaPhoto(response.content))
        if media:
            await message.reply_media_group(media)
        else:
            await message.reply_text("تعذر تحميل الصور.")
    else:
        response = requests.get(image_urls[0])
        if response.status_code == 200:
            await message.reply_photo(photo=response.content)
        else:
            await message.reply_text("تعذر تحميل الصورة.")

# عرض الإحصائيات
async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # تحميل الإحصائيات المحدثة من Firebase
    load_stats()
    
    # حساب عدد المستخدمين
    user_count = get_user_count()

    stats_message = (
        f"عدد المستخدمين الحاليين: {user_count}\n"
        f"عدد الإجابات الكلية: {total_answers}\n"
        f"عدد الإجابات بالبحث العادي: {total_answers - open_ai_answers_count - google_answers_count}\n"
        f"عدد الإجابات بالبحث من جوجل: {google_answers_count}\n"
        f"إجابات أوبن أي: {open_ai_answers_count}\n"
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
    
    # الحصول على اسم المستخدم
    user_name = update.message.from_user.first_name
    
    # إرسال الرسالة المعدلة
    await update.message.reply_text(f"السلام عليكم {user_name}, كيف يمكنني مساعدتك اليوم؟")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("أرسل سؤالك، وسأبحث لك عن الإجابة.")

# تشغيل البوت
def main():
    # تحميل الإحصائيات المحفوظة
    load_stats()
    load_section_usage()

    application = Application.builder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(CommandHandler("popular", popular_questions_command))
    application.add_handler(CommandHandler("logged_questions", show_logged_questions))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_question))
    application.add_handler(CallbackQueryHandler(confirm_transfer, pattern="^confirm_transfer$"))
    application.add_handler(CallbackQueryHandler(cancel_transfer, pattern="^cancel_transfer$"))
    application.add_handler(CallbackQueryHandler(handle_account_buttons))
    application.add_handler(CallbackQueryHandler(button))
    add_user_commands(application)
    application.run_polling()

if __name__ == '__main__':
    main()