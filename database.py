from config import total_answers, open_ai_answers_count, section_usage  # أضف section_usage هنا
from config import category_mapping
from telegram import Update  # أضف هذا السطر
import firebase_admin
from firebase_admin import credentials, db
from utils import normalize_text  # تأكد من استيراد دالة تطبيع النصوص
import re
from config import DEFAULT_BALANCE

cred = credentials.Certificate('serviceAccountKey.json')
firebase_admin.initialize_app(cred, {
    'databaseURL': 'https://moukawil-bot-4279f-default-rtdb.firebaseio.com/'
})

# عدادات الإحصائيات
total_answers = 0
open_ai_answers_count = 0
section_usage = {key: 0 for key in category_mapping.keys()}

async def log_user(update: Update):
    user_id = update.message.from_user.id
    user = update.message.from_user
    new_data = {
        'first_name': user.first_name or "unknown",
        'last_name': user.last_name or "unknown",
        'username': user.username.lower() if user.username else "unknown",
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

def get_user_count():
    ref = db.reference('bot_users')
    users = ref.get() or {}
    return len(users)

# استرجاع الإحصائيات من Firebase عند بدء البوت
def load_stats():
    global total_answers, open_ai_answers_count, section_usage
    ref = db.reference('stats_number')
    stats = ref.get()

    if stats:
        total_answers = stats.get('total_answers', 0)
        open_ai_answers_count = stats.get('open_ai_answers_count', 0)
        section_usage = stats.get('section_usage', {key: 0 for key in category_mapping.keys()})
    else:
        total_answers = 0
        open_ai_answers_count = 0
        section_usage = {key: 0 for key in category_mapping.keys()}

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

def log_question_ai(question):
    ref = db.reference('logged_questions_ai')

    # استخدام دالة normalize_text لتنظيف السؤال قبل حفظه
    normalized_question = normalize_text(question)

    # استبدال الأسطر الجديدة بـ "_"
    normalized_question = normalized_question.replace("\n", " _ ")

    # إزالة الرموز غير المدعومة في Firebase
    normalized_question = re.sub(r'[.#$[\]/]', '', normalized_question)  

    # تجنب استخدام مفتاح فارغ
    if not normalized_question.strip("_ "):
        normalized_question = "unknown_question"

    # استرجاع البيانات الخاصة بالسؤال أو إنشاءها إذا لم تكن موجودة
    question_data = ref.child(normalized_question).get() or {'count': 0}
    question_data['count'] += 1

    # حفظ البيانات المعدلة
    ref.child(normalized_question).set(question_data)

def increment_answer_count(is_ai=False):
    global total_answers, open_ai_answers_count
    total_answers += 1
    if is_ai:
        open_ai_answers_count += 1
    save_stats()
    print(f"Total answers updated: {total_answers}, AI answers: {open_ai_answers_count}")

def save_stats():
    ref = db.reference('stats_number')
    ref.set({
        'total_answers': total_answers,
        'open_ai_answers_count': open_ai_answers_count,
        'section_usage': section_usage
    })

<<<<<<< HEAD
from config import DEFAULT_BALANCE  # ✅ استيراد DEFAULT_BALANCE

from config import DEFAULT_BALANCE, ANSWER_COST, CONSULTATION_COST
from firebase_admin import db

# خصم النقاط عند طرح سؤال
def deduct_points(user_id, deduction_type="answer"):
    """
    دالة موحدة لخصم النقاط بناءً على نوع العملية
    - deduction_type="answer" → خصم `ANSWER_COST`
    - deduction_type="consultation" → خصم `CONSULTATION_COST`
    """
    
    ref = db.reference(f'bot_users/{user_id}/balance')
    balance = ref.get()

    # ✅ إذا لم يكن للمستخدم رصيد، يتم إعطاؤه `DEFAULT_BALANCE`
    if balance is None:
        balance = DEFAULT_BALANCE
        ref.set(balance)

    # ✅ تحديد نوع الخصم
    cost = ANSWER_COST if deduction_type == "answer" else CONSULTATION_COST

    if balance >= cost:
        new_balance = balance - cost
        ref.set(new_balance)  # ✅ تحديث الرصيد الجديد
        return new_balance  # ✅ إرجاع الرصيد الجديد
    
    return -1  # ❌ إرجاع `-1` عند عدم كفاية الرصيد
=======
def get_user_balance(user_id):
    ref = db.reference(f'bot_users/{user_id}/balance')
    balance = ref.get()
    
    if balance is None:
        ref.set(DEFAULT_BALANCE)  # تعيين الرصيد الافتراضي عند أول استدعاء
        return DEFAULT_BALANCE
    
    return balance

def deduct_user_points(user_id, points):
    ref = db.reference(f'bot_users/{user_id}/balance')
    balance = ref.get()

    if balance is None:
        balance = DEFAULT_BALANCE  # تعيين الرصيد الافتراضي للمستخدم الجديد
        ref.set(balance)

    if balance >= points:
        new_balance = balance - points
        ref.set(new_balance)
        return new_balance  # إرجاع الرصيد الجديد بعد الخصم
    
    return -1  # إرجاع -1 عند عدم كفاية الرصيد
>>>>>>> b9ba3d11d215add626546fe75a78b5b19ce51225

async def set_expert_status(user_id, status):
    """ تحديث حالة الاستشارة في Firebase """
    ref = db.reference(f'bot_users/{user_id}/expert_order')
    ref.set(status)

async def get_expert_status(user_id):
    """ استرجاع حالة الاستشارة من Firebase """
    ref = db.reference(f'bot_users/{user_id}/expert_order')
    status = ref.get()
    if status is None:
        return "false"
    return status