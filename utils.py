import re

def normalize_text(text):
    # إزالة الأحرف غير القانونية (علامات الترقيم والعلامات الخاصة)
    text = re.sub(r'[^\w\s-]', '', text)
    
    # إزالة التشكيل في النصوص العربية
    text = re.sub(r'[ًٌٍَُِّْ]', '', text)
    
    # تحويل الأحرف الخاصة العربية إلى شكل موحد
    text = text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    
    # إزالة المسافات المتكررة
    text = re.sub(r'\s+', ' ', text).strip()
    
    # تحويل النص إلى أحرف صغيرة
    text = text.lower()
    
    return text

def split_message(message, max_length=4096):
    if len(message) <= max_length:
        return [message]
    parts = []
    while len(message) > max_length:
        split_index = message[:max_length].rfind(".")
        if split_index == -1:
            split_index = message[:max_length].rfind(" ")
        if split_index == -1:
            split_index = max_length
        parts.append(message[:split_index + 1].strip())
        message = message[split_index + 1:].strip()
    if message:
        parts.append(message)
    return parts