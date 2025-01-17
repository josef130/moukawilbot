import re
import openai  # إذا كنت تريد استخدام OpenAI

# إعداد API الخاص بـ OpenAI (استبدل المفتاح بمفتاحك)
openai.api_key = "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"

def normalize_text(text):
    """
    تطبيع النص لتجاهل التشكيل والاختلافات في الحروف.
    """
    text = re.sub(r'[^\w\s]', '', text)
    text = re.sub(r'[ًٌٍَُِّْ]', '', text)
    text = text.lower()
    text = text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    return text.strip()

def extract_keywords(question):
    """
    استخراج كلمة البحث الرئيسية أو العبارة الرئيسية من النص.
    :param question: نص السؤال.
    :return: الكلمة أو العبارة الرئيسية.
    """
    # تطبيع النص
    normalized_question = normalize_text(question)

    # تقسيم النص إلى كلمات
    words = normalized_question.split()

    # البحث عن عبارات متصلة تحتوي على كلمتين أو ثلاث كحد أقصى
    if len(words) >= 2:
        for i in range(len(words) - 1):
            # محاولة استخراج عبارات متصلة
            keyword_candidate = " ".join(words[i:i + 2])
            if len(keyword_candidate) > 3:  # تحقق أن العبارة لها معنى
                return keyword_candidate

    # إذا لم يتم العثور على كلمات مفتاحية، يتم استخدام الذكاء الاصطناعي
    return extract_keywords_with_ai(question)

def extract_keywords_with_ai(question):
    """
    استخدام OpenAI لاستخراج الكلمة أو العبارة الرئيسية.
    :param question: نص السؤال.
    :return: الكلمة أو العبارة الرئيسية المستخرجة.
    """
    try:
        response = openai.Completion.create(
            engine="text-davinci-003",  # استخدم النموذج المناسب
            prompt=f"Extract the main keyword or phrase from this question: {question}",
            max_tokens=10,
            temperature=0.3
        )
        return response.choices[0].text.strip()
    except Exception as e:
        print(f"Error using AI: {e}")
        return "غير معروف"  # كإجراء احتياطي إذا فشل الذكاء الاصطناعي
