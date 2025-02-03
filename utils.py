import re

def normalize_text(text):
    text = re.sub(r'[^\w\s]', '', text)
    text = re.sub(r'[ًٌٍَُِّْ]', '', text)
    text = text.lower()
    text = text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    return text.strip()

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