import re

def normalize_text(text):
    """
    تطبيع النص لتجاهل التشكيل والاختلافات في الحروف.
    """
    text = re.sub(r'[^\w\s]', '', text)
    text = re.sub(r'[ًٌٍَُِّْ]', '', text)
    text = text.lower()
    text = text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    return text.strip()

def extract_keywords(question, min_words=3):
    """
    استخراج الكلمة المفتاحية من السؤال.
    :param question: نص السؤال
    :param min_words: الحد الأدنى لعدد الكلمات لمعالجة السؤال
    :return: الكلمة المفتاحية المبسطة
    """
    words = question.split()
    if len(words) < min_words:
        return normalize_text(question)  # إذا كان السؤال قصيرًا جدًا، يتم إرجاع النص المطبع بالكامل

    # استخدم الكلمات الأطول أو الأكثر أهمية ككلمات مفتاحية
    keywords = [normalize_text(word) for word in words if len(word) > 2]
    return ' '.join(keywords)
