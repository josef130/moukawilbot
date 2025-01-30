from telegram import InputMediaPhoto
import requests

async def send_images_slideshow(message, image_urls):
    """
    إرسال الصور كمجموعة (سلايد شو) أو صورة تلو الأخرى مع أزرار تحكم.
    """
    if not image_urls:
        await message.reply_text("لم يتم العثور على صور مرفقة.")
        return
    
    if len(image_urls) > 1:
        media = []
        for url in image_urls:
            response = requests.get(url)
            if response.status_code == 200:
                media.append(InputMediaPhoto(response.content))
        if media:
            await message.reply_media_group(media)
        else:
            await message.reply_text("تعذر تحميل الصور.")
    else:
        response = requests.get(image_urls[0])
        if response.status_code == 200:
            await message.reply_photo(photo=response.content)
        else:
            await message.reply_text("تعذر تحميل الصورة.")
