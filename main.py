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

# البحث في Firebase وترتيب الإجابات حسب الشعبية
def search_all_categories_with_ranking(question):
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

                        if normalized_question in normalized_db_question:
                            results.append({
                                'question': value['question'],
                                'answer': value['answer'],
                                'rating': value.get('rating', 0),
                                'category': category_mapping.get(category, 'غير محدد'),
                                'image_url': value.get('image_url', None),
                                'source_link': value.get('source_link', None),
                                'video_url': value.get('video_url', None)
                            })

    # ترتيب النتائج حسب التقييم
    results.sort(key=lambda x: x['rating'], reverse=True)
    return results

# تحديث التقييم للإجابة
def update_answer_rating(answer_text, increment=1):
    ref = db.reference('questions')
    all_data = ref.get()

    if isinstance(all_data, dict):
        for category, category_data in all_data.items():
            if isinstance(category_data, dict):
                for key, value in category_data.items():
                    if isinstance(value, dict) and value.get('answer') == answer_text:
                        current_rating = value.get('rating', 0)
                        ref.child(category).child(key).update({'rating': current_rating + increment})
                        return

# عرض الإجابة مع السياق
async def display_answer_with_context(update, context, result):
    context_text = f"السؤال:\n{result['question']}\n"
    reply = f"{context_text}الإجابة:\n{result['answer']}\nالقسم: {result['category']}"
    if result['source_link']:
        reply += f"\nالمصدر: <a href='{result['source_link']}'>رابط المصدر</a>"
    if result['video_url']:
        reply += f"\nشاهد: <a href='{result['video_url']}'>رابط الفيديو</a>"

    # إرسال الرد النهائي
    await update.callback_query.message.reply_text(reply, parse_mode='HTML')

    # عرض أزرار التفاعل
    buttons = [
        [
            InlineKeyboardButton("إجابة أخرى", callback_data='next_answer'),
            InlineKeyboardButton("👍", callback_data='upvote'),
            InlineKeyboardButton("👎", callback_data='downvote'),
            InlineKeyboardButton("انتهى", callback_data='end')
        ]
    ]
    reply_markup = InlineKeyboardMarkup(buttons)
    await update.callback_query.message.reply_text("هل هذه الإجابة مفيدة؟", reply_markup=reply_markup)

# التعامل مع التقييم
async def handle_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    results = context.user_data.get('results', [])
    result_index = context.user_data.get('result_index', 0)

    if results and result_index < len(results):
        current_answer = results[result_index]['answer']

        if query.data == 'upvote':
            update_answer_rating(current_answer, increment=1)
            await query.message.reply_text("شكراً لتقييمك! 👍")
        elif query.data == 'downvote':
            update_answer_rating(current_answer, increment=-1)
            await query.message.reply_text("شكراً لملاحظاتك! 👎")

# تشغيل البوت
def main():
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_question))
    application.add_handler(CallbackQueryHandler(button))
    application.add_handler(CallbackQueryHandler(handle_feedback))
    application.run_polling()

if __name__ == '__main__':
    main()
