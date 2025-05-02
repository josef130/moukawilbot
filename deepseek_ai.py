import openai
from config import OPENAI_API_KEY
from firebase_admin import db
import logging
from config import domain_name_mapping
import re
from config import domain_name_translation
import unicodedata

client = openai.AsyncOpenAI(api_key=OPENAI_API_KEY)

def detect_language(text: str) -> str:
    arabic_letters = re.findall(r'[\u0600-\u06FF]', text)
    return "ar" if len(arabic_letters) > 3 else "fr"

async def detect_domain_from_question(question: str) -> str:
    prompt = (
        "مهمتك هي فقط تحديد أي مجال من هذه المجالات ينتمي إليه السؤال:\n"
        "1. Conseil, Expertise et formation\n"
        "2. Services numériques et activités connexes\n"
        "3. Services à la personne\n"
        "4. Prestations à domicile\n"
        "5. Services de loisirs et de récréation\n"
        "6. Services aux entreprises\n"
        "7. Services culturels, de communication et d’audiovisuel\n"
        f"السؤال: {question}\n"
        "أعد فقط رقم المجال المناسب (1-7)، بدون أي تفسير."
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "أنت مساعد دقيق متخصص في تصنيف الأسئلة حسب مجالات النشاط"},
                {"role": "user", "content": prompt}
            ],
            max_tokens=5,
            temperature=0
        )
        answer = response.choices[0].message.content.strip()
        if answer.isdigit() and 1 <= int(answer) <= 7:
            return f"domain{answer}"
    except Exception as e:
        print("❌ خطأ أثناء تحليل المجال:", e)

    return None


def fetch_all_activities_in_domain(domain_key):
    ref = db.reference('activities')
    all_activities = ref.get()
    if not all_activities or domain_key not in all_activities:
        return []

    domain_activities = all_activities[domain_key]
    results = []

    if isinstance(domain_activities, dict):
        for activity in domain_activities.values():
            if isinstance(activity, dict) and 'activite' in activity and 'code' in activity:
                label = activity['activite']
                code = activity['code']
                results.append(f"- {label} (الكود: {code})")

    elif isinstance(domain_activities, list):
        for activity in domain_activities:
            if isinstance(activity, dict) and 'activite' in activity and 'code' in activity:
                label = activity['activite']
                code = activity['code']
                results.append(f"- {label} (الكود: {code})")

    return results

async def get_activity_info_from_deepseek(message, context):
    # التحقق هل سبق تحديد المجال
    last_domain = context.user_data.get("last_domain")
    last_question = context.user_data.get("last_activity_question")

    # إذا كان السؤال الحالي هو نفسه السابق أو سؤال مكمل، لا نعيد تحليل المجال
    if last_question and message.lower() in ["نعم", "هل هناك المزيد", "نشاطات أخرى", "هل يوجد نشاط آخر؟"]:
        domain = last_domain
    else:
        # تحليل المجال من الذكاء الاصطناعي
        domain = await detect_domain_from_question(message)
        context.user_data["last_domain"] = domain
        context.user_data["last_activity_question"] = message
        context.user_data["activity_skip"] = 5

    print("🔍 المجال المستخدم:", domain)

    context.user_data["last_question_type"] = "activity_search"
    context.user_data.setdefault("activity_history", [])

    if domain:
        activities = fetch_all_activities_in_domain(domain)
        if not activities:
          # 🧠 إذا لم نجد أي نشاطات في المجال، نطلب من GPT ردًا ذكيًا
          fallback_prompt = (
            f"❌ لم أتمكن من العثور على نشاطات في المجال التالي:\n"
            f"- {domain_name_mapping.get(domain, domain)}\n"
            f"السؤال: {message}\n"
            "هل يمكنك مساعدة المستخدم في اقتراح بدائل أو شرح حول هذا المجال؟"
          )

          try:
            response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "أنت مساعد ذكي يساعد المستخدم في فهم مجالات الأنشطة واقتراح بدائل مناسبة."},
                {"role": "user", "content": fallback_prompt}
            ],
            max_tokens=300,
            temperature=0.5
            )
            fallback_answer = response.choices[0].message.content.strip()

            # ⏺️ حفظ الإجابة fallback في history
            context.user_data["activity_history"].append({
            "question": message,
            "domain": domain,
            "result": fallback_answer
            })
            context.user_data["activity_history"] = context.user_data["activity_history"][-3:]

            return fallback_answer

          except Exception as e:
            logging.error(f"⚠ فشل الرد الذكي الاحتياطي: {e}")
            return "❌ لا توجد نشاطات في هذا المجال حاليًا."
    

        # ✅ استبعاد النشاطات التي ظهرت سابقًا
        shown_activities = set()
        for item in context.user_data["activity_history"]:
            if item.get("domain") == domain and item.get("result"):
                for line in item["result"].split("\n"):
                    clean_line = line.strip().lstrip("- ")
                    if clean_line:
                        shown_activities.add(clean_line)

        fresh_activities = [a for a in activities if not any(sa in a for sa in shown_activities)]
        if not fresh_activities:
            fresh_activities = activities  # fallback: أعد إظهارها إذا لم يتبق شيء جديد

        prompt = (
            f"السؤال: {message}\n"
            "اختر من القائمة التالية النشاطات الأقرب إلى هذا السؤال. أعد أفضل 3 إلى 5 نشاطات فقط، بصيغة:\n"
            "- النشاط (الكود: XXXXX)\n"
            "⚠️ لا تخرج عن هذا المجال إطلاقًا: " + domain_name_mapping.get(domain, "هذا المجال") + "\n\n"
            f"📌 قائمة النشاطات:\n" + "\n".join(fresh_activities[:10])
        )

        try:
            response = await client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "أنت خبير في تحليل معاني الأسئلة وربطها بالنشاطات المقترحة للمقاول الذاتي."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=800,
                temperature=0.3
            )
            result = response.choices[0].message.content.strip()

            context.user_data["activity_history"].append({
                "question": message,
                "domain": domain,
                "result": result
            })
            context.user_data["activity_history"] = context.user_data["activity_history"][-3:]

            return result

        except Exception as e:
            print("❌ خطأ أثناء تحليل النشاطات:", e)
            return "❌ حدث خطأ أثناء تحليل النشاط من الذكاء الاصطناعي."

    return "❌ لم أتمكن من تحديد المجال المناسب لهذا السؤال."

async def handle_more_activity_request(update, context):
    user_message = update.message.text.strip()

    if context.user_data.get("last_question_type") != "activity_search":
        return

    last_question = context.user_data.get("last_activity_question")
    skip = context.user_data.get("activity_skip", 5)
    domain = context.user_data.get("last_domain")
    history = context.user_data.get("activity_history", [])

    all_activities = fetch_all_activities_in_domain(domain)
    if not all_activities:
        await update.message.reply_text("❌ لا توجد نشاطات إضافية في هذا المجال.")
        return

    remaining = all_activities[skip:skip + 5]
    context.user_data["activity_skip"] = skip + 5

    if not remaining:
        await update.message.reply_text("✅ تم عرض جميع النشاطات المتطابقة.")
        return

    previous_context = "\n".join(
        [f"السؤال: {item.get('question', '')}\nالنشاطات:\n{item.get('result', '')}" for item in history[-3:]]
    )


    smart_prompt = (
        f"{previous_context}\n"
        f"السؤال الجديد: {user_message}\n"
        f"⚠️ لا تخرج عن هذا المجال إطلاقًا: {domain_name_mapping.get(domain, 'هذا المجال')}\n"
        "اختر فقط من القائمة التالية ما يناسب هذا السياق. لا تضف شيئًا من مجالات أخرى.\n"
        "أعد أفضل 3 إلى 5 نشاطات فقط، بصيغة:\n"
        "- النشاط (الكود: XXXXX)\n\n"
        f"📌 قائمة النشاطات:\n" + "\n".join(remaining)
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "أنت خبير في تحليل الأسئلة وربطها بالنشاطات المقترحة للمقاول الذاتي."},
                {"role": "user", "content": smart_prompt}
            ],
            max_tokens=700,
            temperature=0.3
        )

        result = response.choices[0].message.content.strip() if response.choices else "❌ لم يتم العثور على إجابة مناسبة."
        await update.message.reply_text(result)

        context.user_data.setdefault("activity_history", []).append({
            "question": user_message,
            "result": result
        })
        context.user_data["activity_history"] = context.user_data["activity_history"][-3:]

    except Exception as e:
        import logging
        logging.error("⚠ خطأ أثناء استدعاء OpenAI: %s", e)
        await update.message.reply_text("❌ حدث خطأ أثناء محاولة عرض المزيد من النشاطات.")

# ✅ دالة جديدة لتحليل السياق وتقديم توصية دقيقة للنشاط الرئيسي
async def suggest_main_activity(update, context):
    message = update.message.text.strip()
    
    # 🧠 تحقق من آخر نشاطات مخزنة في history
    activity_history = context.user_data.get("activity_history", [])
    
    if not activity_history:
        await update.message.reply_text("❌ لم يتم اقتراح أي نشاطات بعد. اسأل أولًا عن نشاط معين.")
        return

    # ✅ استخراج آخر نتيجة نشاط حديثة
    last_item = activity_history[-1]
    last_question = last_item.get("question")
    last_result = last_item.get("result", "")
    domain = last_item.get("domain")

    if not last_result:
        await update.message.reply_text("❌ لم أتمكن من العثور على النشاطات السابقة لتحديد نشاط رئيسي.")
        return

    # 🧠 تحضير برومبت اقتراح نشاط رئيسي من القائمة
    prompt = (
        f"السؤال السابق للمستخدم كان: {last_question}\n"
        f"والنشاطات المقترحة له:\n{last_result}\n\n"
        f"الآن يسأل: {message}\n"
        f"اختر له أفضل نشاط رئيسي من النشاطات أعلاه فقط، مع شرح مختصر جدًا لماذا هذا الاختيار.\n"
        "أعد الإجابة بصيغة واضحة ومباشرة."
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "أنت خبير في اختيار النشاط الرئيسي الأنسب بناءً على النشاطات المقترحة."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=600,
            temperature=0.4
        )
        result = response.choices[0].message.content.strip()
        await update.message.reply_text(result)

    except Exception as e:
        logging.error(f"⚠ خطأ أثناء تحليل النشاط الرئيسي: {e}")
        await update.message.reply_text("❌ حدث خطأ أثناء اقتراح النشاط الرئيسي.")

def clean_code(value: str) -> str:
    """تنظيف الكود من أي محارف غير مرئية أو رموز Unicode غريبة"""
    import unicodedata
    value = unicodedata.normalize('NFKD', value)
    return ''.join(c for c in value if c.isdigit()).zfill(6)

async def evaluate_specific_activity(message: str, context) -> str:
    ref = db.reference("activities")
    all_activities = ref.get()

    lang = detect_language(message)
    code_match = re.findall(r'\b\d{5,6}\b', message)
    text_match = message.lower().strip()

    if code_match:
        raw_code = code_match[0].strip()
        code = clean_code(raw_code)
        domain_prefix = code[:2]
        domain_key = f"domain{int(domain_prefix)}"
        domain_name = domain_name_translation.get(domain_key, {}).get(lang, domain_name_mapping.get(domain_key, domain_key))
        print(f"🔍 تم استخراج الكود: {code}، سيتم البحث في المجال: {domain_key} ({domain_name})")

        domain_activities = all_activities.get(domain_key, {})

        if isinstance(domain_activities, dict):
            activities = domain_activities.values()
        elif isinstance(domain_activities, list):
            activities = domain_activities
        else:
            activities = []

        for activity in activities:
            if not isinstance(activity, dict):
                continue

            activity_code_raw = activity.get("code", "")
            activity_code = clean_code(activity_code_raw)
            if activity_code == code:
                label = activity.get("activite", "")
                if isinstance(label, list):
                    label = " / ".join(label)
                elif not isinstance(label, str):
                    label = str(label)

                prompt = (
                    f"النشاط: {label} (الكود: {code})\n"
                    f"ينتمي إلى المجال: {domain_name}\n"
                    f"هل يصلح هذا النشاط كنشاط رئيسي للمقاول الذاتي؟ وما هي وظيفته؟ أجب بإيجاز."
                )

                try:
                    response = await client.chat.completions.create(
                        model="gpt-4o-mini",
                        messages=[
                            {"role": "system", "content": "أنت خبير في تحليل النشاطات للمقاول الذاتي."},
                            {"role": "user", "content": prompt}
                        ],
                        max_tokens=300,
                        temperature=0.4
                    )
                    result = response.choices[0].message.content.strip()

                    context.user_data.setdefault("activity_history", []).append({
                        "question": message,
                        "domain": domain_key,
                        "result": result
                    })
                    context.user_data["activity_history"] = context.user_data["activity_history"][-3:]

                    return result
                except Exception as e:
                    logging.error(f"⚠ خطأ أثناء استدعاء OpenAI: {e}")
                    return "❌ حدث خطأ أثناء تحليل النشاط بالكود."

        # ⛔ إذا لم يتم العثور على النشاط بالكود، استخدم GPT كخطة بديلة
        fallback_prompt = (
            f"🔍 الكود: {code}\n"
            f"المجال المتوقع: {domain_name}\n"
            f"السؤال: {message}\n"
            "❌ لم يتم العثور على النشاط بالكود المطلوب. ساعد المستخدم على الفهم أو تقديم بدائل."
        )

        try:
            response = await client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "أنت مساعد خبير في نشاطات المقاول الذاتي وتقديم حلول بديلة بذكاء."},
                    {"role": "user", "content": fallback_prompt}
                ],
                max_tokens=300,
                temperature=0.5
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logging.error(f"⚠ فشل الرد الاحتياطي: {e}")
            return f"❌ لم أتمكن من العثور على النشاط بالكود {code} في المجال {domain_name}."

    # 🔍 بحث نصي بديل إذا لم يوجد كود واضح
    results = []
    for domain_key, domain_data in all_activities.items():
        if isinstance(domain_data, dict):
            activities = domain_data.values()
        elif isinstance(domain_data, list):
            activities = domain_data
        else:
            continue

        for act in activities:
            if not isinstance(act, dict):
                continue

            label = act.get("activite", "").lower()
            code = act.get("code", "")
            if text_match in label:
                results.append(f"- {act['activite']} (الكود: {code})")

    if results:
        context.user_data.setdefault("activity_history", []).append({
            "question": message,
            "result": "\n".join(results[:5])
        })
        context.user_data["activity_history"] = context.user_data["activity_history"][-3:]
        return "\n".join(results[:5])

    # ❌ إذا لم يتم العثور على شيء أبدًا، استعن بـ GPT للرد الذكي
    try:
        fallback_prompt = (
            f"❌ لم أتمكن من العثور على نشاط مطابق للسؤال التالي: {message}\n"
            "هل يمكنك مساعدتي بإجابة عامة أو توجيهية حول هذا النوع من الأسئلة؟"
        )
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "أنت مساعد ذكي يقدم اقتراحات للمستخدم حتى لو لم تُوجد تطابقات مباشرة في قاعدة البيانات."},
                {"role": "user", "content": fallback_prompt}
            ],
            max_tokens=250,
            temperature=0.6
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logging.error(f"⚠ فشل الرد الاحتياطي النهائي: {e}")
        return "❌ لم أتمكن من العثور على النشاط الذي تسأل عنه."


