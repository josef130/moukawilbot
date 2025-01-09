<<<<<<< HEAD
# keywords.py
from rake_nltk import Rake

def extract_keywords_rake(text):
    """
    Extracts the top 5 keywords or phrases from the given text using RAKE.
    
    Args:
        text (str): The input text to extract keywords from.
        
    Returns:
        list: A list of top 5 keywords or phrases.
    """
    r = Rake(language='arabic')  # Initialize RAKE with Arabic support
    r.extract_keywords_from_text(text)
    keywords = r.get_ranked_phrases()[:5]  # Extract top 5 keywords
    return keywords
=======
import re
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
from collections import Counter

import nltk
nltk.download('stopwords')

# تحميل الكلمات التوقفية
stop_words = set(stopwords.words('arabic'))

def extract_keywords(question, max_keywords=3):
    """
    استخراج الكلمات الدلالية من النص
    :param question: النص المراد تحليله
    :param max_keywords: عدد الكلمات الدلالية المطلوب استخلاصها
    :return: قائمة بالكلمات الدلالية
    """
    # إزالة الرموز الخاصة وتطبيع النص
    question = re.sub(r'[^\w\s]', '', question)
    question = re.sub(r'[ًٌٍَُِّْ]', '', question)
    question = question.lower()

    # إزالة الأحرف الزائدة مثل (أ، إ، آ)
    question = question.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')

    # تقسيم النص إلى كلمات مع حذف الكلمات التوقفية
    words = word_tokenize(question)
    filtered_words = [word for word in words if word not in stop_words]

    # حساب تكرار الكلمات
    word_freq = Counter(filtered_words)

    # استخراج الكلمات الأكثر شيوعًا
    most_common_keywords = [word for word, freq in word_freq.most_common(max_keywords)]
    
    return most_common_keywords
>>>>>>> e14142b9e0cc2805d5ebbb38c56b0cbec1f0d73e
