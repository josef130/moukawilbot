API_KEY = 'AIzaSyBPaT2G7I8lNVBI5xynGwq9G024MqtOYG8'  # استبدل بـ API Key الخاص بك
CSE_ID = 'b69f2fd9ab753418a'  # استبدل بـ Custom Search Engine ID الخاص بك
TELEGRAM_TOKEN = '7910114300:AAFBHQd-dtutJ98QYRp9QoD4sZ1T72WxKSY'  # استبدل بـ Token الخاص بك
# TELEGRAM_TOKEN TEST : 7267640407:AAFj9zz6DiOXFUqyiCGExNrD5aT97myv1_c
# TELEGRAM_TOKEN LIVE : 7910114300:AAFBHQd-dtutJ98QYRp9QoD4sZ1T72WxKSY
OPENAI_API_KEY = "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"
SENTRY_DSN = "https://35af3c344be822e0ab3f9e4afbf02f29@o4509173789753344.ingest.us.sentry.io/4509174214688768"

DEFAULT_BALANCE = 100  # الرصيد الافتراضي لكل مستخدم جديد
ADMIN_ID = 6642423029  # معرف الأدمن
PAYMENT_TIMEOUT_HOURS = 24  # المدة الزمنية قبل إلغاء الطلبات غير المدفوعة (بالساعات)
CONSULTATION_COST = 50  # تكلفة كل رسالة أثناء الاستشارة
ANSWER_COST = 10


# طرق الدفع المتاحة
PAYMENT_METHODS = {
    "baridimob": "📲 بريدي موب",
    "paypal": "🅿️ PayPal",
    "crypto": "₿ Binance"
}


# الحسابات الخاصة بالدفع لكل طريقة
PAYMENT_ACCOUNTS = {
    "baridimob": "00799999000860330551",
    "paypal": "aymenehocine61@gmail.com",
    "crypto": "391551141"
}

category_mapping = {
    'category1': 'الرئيسية',
    'category2': 'المقاول الذاتي',
    'category3': 'التسجيل',
    'category4': 'الضرائب',
    'category5': 'التأمين',
    'category6': 'البنوك',
    'category7': 'وثائق و أدوات',
    'category8': 'أفكار للمشاريع',
    'category9': 'أخرى',
    'category10': 'من نحن',
    'category11': 'اتصل بنا'
}

# المجالات المتاحة للأنشطة
domain_name_mapping = {
    "domain1": "Conseil, Expertise et formation",
    "domain2": "Services numériques et activités connexes",
    "domain3": "Services à la personne",
    "domain4": "Prestations à domicile",
    "domain5": "Services de loisirs et de récréation",
    "domain6": "Services aux entreprises",
    "domain7": "Services culturels, de communication et d’audiovisuel"
}

domain_name_translation = {
    "domain1": {"ar": "الاستشارات والخبرة والتكوين", "fr": "Conseil, Expertise et formation"},
    "domain2": {"ar": "الخدمات الرقمية والأنشطة ذات الصلة", "fr": "Services numériques et activités connexes"},
    "domain3": {"ar": "الخدمات الشخصية", "fr": "Services à la personne"},
    "domain4": {"ar": "الخدمات المنزلية", "fr": "Prestations à domicile"},
    "domain5": {"ar": "خدمات الترفيه والتسلية", "fr": "Services de loisirs et de récréation"},
    "domain6": {"ar": "خدمات الشركات", "fr": "Services aux entreprises"},
    "domain7": {"ar": "الخدمات الثقافية والاتصال والسمعي البصري", "fr": "Services culturels, de communication et d’audiovisuel"}
}

total_answers = 0
open_ai_answers_count = 0
section_usage = {key: 0 for key in category_mapping.keys()}
