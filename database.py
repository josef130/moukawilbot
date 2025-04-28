from config import total_answers, open_ai_answers_count, section_usage  # أضف section_usage هنا
from config import category_mapping
from telegram import Update  # أضف هذا السطر
import firebase_admin
from firebase_admin import credentials, db
from utils import normalize_text  # تأكد من استيراد دالة تطبيع النصوص
import re
from datetime import datetime, timezone, timedelta  
<<<<<<< HEAD
import os
from dotenv import load_dotenv
=======
from dotenv import load_dotenv
import os

>>>>>>> 0ff5dee1581cf4be39081732856d9eefad69ddba

# تحديد المنطقة الزمنية المحلية (مثال: GMT+1 أو GMT+2)
LOCAL_TIMEZONE = timezone(timedelta(hours=1))  # ضع هنا فرق التوقيت حسب منطقتك

<<<<<<< HEAD
# تحميل القيم من ملف .env
load_dotenv()

service_account = {
    "type": os.getenv("TYPE"),
    "project_id": os.getenv("PROJECT_ID"),
    "private_key_id": os.getenv("PRIVATE_KEY_ID"),
    "private_key": os.getenv("PRIVATE_KEY").replace("\\n", "\n"),
    "client_email": os.getenv("CLIENT_EMAIL"),
    "client_id": os.getenv("CLIENT_ID"),
    "auth_uri": os.getenv("AUTH_URI"),
    "token_uri": os.getenv("TOKEN_URI"),
    "auth_provider_x509_cert_url": os.getenv("AUTH_PROVIDER_CERT_URL"),
    "client_x509_cert_url": os.getenv("CLIENT_CERT_URL"),
    "universe_domain": os.getenv("UNIVERSE_DOMAIN")
}

cred = credentials.Certificate(service_account)

firebase_admin.initialize_app(cred, {
    'databaseURL': os.getenv("DATABASE_URL")
=======
# تحميل المتغيرات من ملف .env


# استخراج القيم من البيئة
private_key = os.getenv("FIREBASE_PRIVATE_KEY")
client_email = os.getenv("FIREBASE_CLIENT_EMAIL")
project_id = os.getenv("FIREBASE_PROJECT_ID")
database_url = os.getenv("FIREBASE_DATABASE_URL")

# إعداد بيانات الاعتماد
cred = credentials.Certificate({
    "type": "service_account",
    "project_id": project_id,
    "private_key_id": "your-private-key-id",  # يمكنك أخذ هذه البيانات من المتغير
    "private_key": private_key,
    "client_email": client_email,
    "client_id": "your-client-id",  # نفس الأمر هنا
    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
    "token_uri": "https://oauth2.googleapis.com/token",
    "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
    "client_x509_cert_url": "https://www.googleapis.com/robot/v1/metadata/x509/firebase-adminsdk-3uuwy%40moukawil-bot-4279f.iam.gserviceaccount.com"
})

# تهيئة تطبيق Firebase
firebase_admin.initialize_app(cred, {
    'databaseURL': database_url
>>>>>>> 0ff5dee1581cf4be39081732856d9eefad69ddba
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

def log_question_ai(user_id, question):
    ref = db.reference('logged_questions_ai')
    ref_users = db.reference('logged_questions_user')

    normalized_question = normalize_text(question).replace("\n", " _ ")
    normalized_question = re.sub(r'[.#$[\]/]', '', normalized_question)  
    if not normalized_question.strip("_ "):
        normalized_question = "unknown_question"

    question_data = ref.child(normalized_question).get() or {'count': 0}
    question_data['count'] += 1
    ref.child(normalized_question).set(question_data)

    user_ref = ref_users.child(str(user_id))
    logged_questions_user = user_ref.get() or {"questions": []}

    # 🔹 تخزين التوقيت المحلي بدلًا من UTC
    local_time = datetime.now(LOCAL_TIMEZONE).isoformat()

    logged_questions_user["questions"].append({
        "question": normalized_question,
        "timestamp": local_time
    })

    user_ref.set(logged_questions_user)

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

def fetch_activity_from_firebase(activity_name, max_results=5, domain=None):
    ref = db.reference('activities')
    all_activities = ref.get()

    if not all_activities:
        return "❌ لا توجد بيانات متاحة عن النشاطات في الوقت الحالي."

    related_activities = []
    activity_name_lower = activity_name.lower().strip()

    for domain_key, activities_dict in all_activities.items():
        if domain and domain_key != domain:
            continue  # ✅ التقيّد بالمجال المطلوب فقط

        if isinstance(activities_dict, dict):
            for activity in activities_dict.values():
                if isinstance(activity, dict) and 'activite' in activity:
                    activite_text = activity['activite'].lower()

                    # 🔍 تطابق جزئي أو تام بدون كلمات دلالية يدوية
                    if activity_name_lower in activite_text or any(word in activite_text for word in activity_name_lower.split()):
                        related_activities.append((1, activity))

    if related_activities:
        # لا نحتاج إلى ترتيب لأن كل العناصر لها نفس الدرجة (1)
        top_matches = related_activities[:max_results]
        result_text = "\n".join(
            [f"- {act['activite']} (الكود: {act['code']})" for _, act in top_matches]
        )

        more_note = "\n\nهل تريد رؤية المزيد من النشاطات؟ أجب بـ (نعم) لعرض المزيد." if len(related_activities) > max_results else ""
        return f"🔎 الأنشطة الأقرب لما تبحث عنه:\n{result_text}{more_note}"

    return "❌ لم أجد نشاطًا مطابقًا لهذا الاسم في قاعدة البيانات."


def fetch_more_activities(activity_name, skip=5, limit=5, domain=None):
    ref = db.reference('activities')
    all_activities = ref.get()
    if not all_activities:
        return "❌ لا توجد بيانات متاحة عن النشاطات في الوقت الحالي."

    related_activities = []
    activity_name_lower = activity_name.lower().strip()

    for domain_key, activities_dict in all_activities.items():
        if domain and domain_key != domain:
            continue  # ⬆️ البحث فقط في المجال المخزن مسبقًا

        if isinstance(activities_dict, dict):
            for activity in activities_dict.values():
                if isinstance(activity, dict) and 'activite' in activity:
                    activite_text = activity['activite'].lower()

                    # ✔️ تطابق بسيط بواسطة كلمات السؤال
                    if activity_name_lower in activite_text or any(word in activite_text for word in activity_name_lower.split()):
                        related_activities.append((1, activity))

    more_matches = related_activities[skip:skip + limit]

    if more_matches:
        return "\n".join(
            [f"- {act['activite']} (الكود: {act['code']})" for _, act in more_matches]
        )

    return "✅ تم عرض جميع النشاطات المتطابقة مسبقًا."


# ❗️ لضمان الاحتفاظ بالمجال:
# - عند السؤال الأول، خزّن:
#   context.user_data["last_domain"] = domain
# - عند طلب المزيد يجب استعمال domain من context.user_data.get("last_domain")
# - لا تمسح context.user_data["last_domain"] إلا عند ورود سؤال جديد تمامًا



