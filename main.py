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

# تطبيع النصوص
def normalize_text(text):
    text = re.sub(r'[^\w\s]', '', text)
    text = re.sub(r'[ًٌٍَُِّْ]', '', text)
    text = text.lower()
    text = text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    return text.strip()

# تحديث التقييم للإجابات
def update_answer_rating(answer_id, is_positive):
    ref = db.reference(f'ratings/{answer_id}')
    current_rating = ref.get() or {"upvotes": 0, "downvotes": 0}

    if is_positive:
        current_rating["upvotes"] += 1
    else:
        current_rating["downvotes"] += 1

    ref.set(current_rating)

# البحث في جميع أقسام Firebase مع ترتيب حسب الشعبية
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
                            ratings_ref = db.reference(f'ratings/{key}')
                            ratings = ratings_ref.get() or {"upvotes": 0, "downvotes": 0}
                            popularity = ratings["upvotes"] - ratings["downvotes"]

                            results.append({
                                'answer': value['answer'],
                                'question': value['question'],
                                'category': category_mapping.get(category, 'غير محدد'),
                                'image_url': value.get('image_url', None),
                                'source_link': value.get('source_link', None),
                                'video_url': value.get('video_url', None),
                                'id': key,
                                'popularity': popularity
                            })
    
    results.sort(key=lambda x: x['popularity'], reverse=True)
    return results

# عرض الإجابة مع السياق
async def display_answer_with_context(update, context, result):
    reply = f"السؤال:
{result['question']}
\nالإجابة:
{result['answer']}\nالقسم: {result['category']}"
    if result['source_link']:
        reply += f"\nالمصدر: <a href='{result['source_link']}'>رابط المصدر</a>"
    if result['video_url']:
        reply += f"\nشاهد: <a href='{result['video_url']}'>رابط الفيديو</a>"

    await update.callback_query.message.reply_text(reply, parse_mode='HTML')

    # عرض أزرار التفاعل
    buttons = [
        [
            InlineKeyboardButton("👍", callback_data=f"upvote_{result['id']}"),
            InlineKeyboardButton("👎", callback_data=f"downvote_{result['id']}")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(buttons)
    await update.callback_query.message.reply_text("هل هذه الإجابة مفيدة؟", reply_markup=reply_markup)

# معالجة الأزرار الخاصة بالتقييم
async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data.startswith("upvote_"):
        answer_id = query.data.split("_")[1]
        update_answer_rating(answer_id, is_positive=True)
        await query.message.reply_text("شكراً على تقييمك الإيجابي! 😊")

    elif query.data.startswith("downvote_"):
        answer_id = query.data.split("_")[1]
        update_answer_rating(answer_id, is_positive=False)
        await query.message.reply_text("شكراً على تقييمك! 🙏")

# تعديل البحث لإظهار الإجابة مع السياق
async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message.text.strip()
    results = search_all_categories_from_firebase(message)
    
    if results:
        context.user_data['results'] = results
        context.user_data['result_index'] = 0
        await display_answer_with_context(update, context, results[0])
    else:
        await update.message.reply_text("لم أجد إجابة. يمكنك محاولة البحث باستخدام كلمات مختلفة.")

# تشغيل البوت
def main():
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_question))
    application.add_handler(CallbackQueryHandler(button))
    application.run_polling()

if __name__ == '__main__':
    main()
