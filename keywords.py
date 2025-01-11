import re
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
from collections import Counter

# تحميل قائمة الكلمات الشائعة (التي لن تُعتبر كلمات دلالية)
stop_words = set(stopwords.words('arabic'))

def extract_keywords(text):
    """
    Extract keywords from a given text.
    Example implementation: Splitting text into unique words.
    """
    # فصل النص إلى كلمات وإزالة التكرار
    words = text.split()
    unique_keywords = list(set(words))
    return unique_keywords
