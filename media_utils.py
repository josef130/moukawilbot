from telegram import InputMediaPhoto
import requests

async def send_images_slideshow(message, image_urls, immediate=False):
    """
    إرسال الصور بناءً على عددها:
    - إذا كانت صورة واحدة فقط، يتم إرسالها مباشرة.
    - إذا كانت عدة صور، يتم إرسالها عند الضغط على زر "📚 المصدر".
    """
    if not image_urls:
        await message.reply_text("لم يتم العثور على صور مرفقة.")
        return
    
    if len(image_urls) == 1 and immediate:
        # ✅ إرسال الصورة مباشرة إذا كان immediate=True
        response = requests.get(image_urls[0])
        if response.status_code == 200:
            await message.reply_photo(photo=response.content)
        else:
            await message.reply_text("تعذر تحميل الصورة.")
    elif len(image_urls) > 1:
        # ✅ إرسال الصور كمجموعة فقط عند الضغط على "📚 المصدر"
        media = []
        for url in image_urls:
            response = requests.get(url)
            if response.status_code == 200:
                media.append(InputMediaPhoto(response.content))
        if media:
            await message.reply_media_group(media)
        else:
            await message.reply_text("تعذر تحميل الصور.")
