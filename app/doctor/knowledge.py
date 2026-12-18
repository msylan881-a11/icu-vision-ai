"""AI Doctor knowledge base — v0.5.0.

Arabic-language symptom/condition knowledge for a *triage-style* interview.
Everything here is educational reference material for a demonstration system.
It is NOT a medical textbook, NOT validated against clinical guidelines, and
NOT a substitute for professional medical judgment.

Structure:
- SYMPTOMS: id -> {label, keywords, red_flag, category}
- CONDITIONS: id -> {name, symptoms {sid: weight}, red_flags [sid],
                     urgency, advice_ar, suggested_checks_ar}
"""

# ---------------- Symptoms ----------------
# weight hints: 1 = supportive, 2 = characteristic, 3 = strongly suggestive
SYMPTOMS = {
    # general / systemic
    "fever":            {"label": "حمى / ارتفاع درجة الحرارة", "keywords": ["حمى", "حرارة", "سخونة", "fever"], "red_flag": False, "category": "عام"},
    "chills":           {"label": "قشعريرة", "keywords": ["قشعريرة", "يرتجف", "رعشة"], "red_flag": False, "category": "عام"},
    "fatigue":          {"label": "إرهاق عام / تعب شديد", "keywords": ["تعب", "ارهاق", "خمول", "ضعف عام"], "red_flag": False, "category": "عام"},
    "weight_loss":      {"label": "نقص وزن غير مقصود", "keywords": ["نقص وزن", "خسارة وزن"], "red_flag": False, "category": "عام"},
    "night_sweats":     {"label": "تعرق ليلي", "keywords": ["تعرق ليلي", "عرق بالليل"], "red_flag": False, "category": "عام"},
    # respiratory
    "cough":            {"label": "سعال", "keywords": ["سعال", "كحة", "cough"], "red_flag": False, "category": "تنفسي"},
    "dry_cough":        {"label": "سعال جاف", "keywords": ["سعال جاف", "كحة يابسة"], "red_flag": False, "category": "تنفسي"},
    "productive_cough":{"label": "سعال مصحوب ببلغم", "keywords": ["بلغم", "مخاط", "phlegm"], "red_flag": False, "category": "تنفسي"},
    "sore_throat":      {"label": "التهاب / ألم في الحلق", "keywords": ["حلق", "زور", "gorge"], "red_flag": False, "category": "تنفسي"},
    "runny_nose":       {"label": "سيلان الأنف / احتقان", "keywords": ["أنف", "زكام", "احتقان"], "red_flag": False, "category": "تنفسي"},
    "sneezing":         {"label": "عطس متكرر", "keywords": ["عطس", "sneeze"], "red_flag": False, "category": "تنفسي"},
    "shortness_breath": {"label": "ضيق تنفس", "keywords": ["ضيق نفس", "تنفس صعب", "لهاث", "breath"], "red_flag": True, "category": "تنفسي"},
    "wheezing":         {"label": "صفير عند التنفس", "keywords": ["صفير", "أزيز", "wheeze"], "red_flag": False, "category": "تنفسي"},
    "chest_pain":       {"label": "ألم في الصدر", "keywords": ["صدر", "قلب", "chest"], "red_flag": True, "category": "تنفسي"},
    # GI
    "nausea":           {"label": "غثيان", "keywords": ["غثيان", "غثي", "nausea"], "red_flag": False, "category": "هضمي"},
    "vomiting":         {"label": "قيء", "keywords": ["قيء", "يتقيأ", "vomit"], "red_flag": False, "category": "هضمي"},
    "diarrhea":         {"label": "إسهال", "keywords": ["اسهال", "براز سائل", "diarrhea"], "red_flag": False, "category": "هضمي"},
    "constipation":     {"label": "إمساك", "keywords": ["امساك", "constipation"], "red_flag": False, "category": "هضمي"},
    "abdominal_pain":   {"label": "ألم في البطن", "keywords": ["بطن", "معدة", "بطنية", "belly"], "red_flag": False, "category": "هضمي"},
    "severe_abdominal": {"label": "ألم بطني شديد / مفاجئ", "keywords": ["بطن شديد", "الم شديد"], "red_flag": True, "category": "هضمي"},
    "blood_in_stool":   {"label": "دم في البراز", "keywords": ["دم في البراز", "براز دموي"], "red_flag": True, "category": "هضمي"},
    "heartburn":        {"label": "حرقة في المعدة / ارتجاع", "keywords": ["حرقة", "ارتجاع", "حموضة"], "red_flag": False, "category": "هضمي"},
    # GU
    "dysuria":          {"label": "ألم / حرقة عند التبول", "keywords": ["تبول", "حرقة بول", "بول"], "red_flag": False, "category": "بولي"},
    "frequency":        {"label": "تبول متكرر", "keywords": ["تبول كثير", "كثرة التبول", "urgency"], "red_flag": False, "category": "بولي"},
    " cloudy_urine":    {"label": "بول عكر / كريه الرائحة", "keywords": ["بول عكر", "رائحة بول"], "red_flag": False, "category": "بولي"},
    "flank_pain":       {"label": "ألم في الخاصرة / أسفل الظهر", "keywords": ["خاصرة", "كلية", "flank"], "red_flag": False, "category": "بولي"},
    # neuro / pain
    "headache":         {"label": "صداع", "keywords": ["صداع", "رأس", "headache"], "red_flag": False, "category": "عصبي"},
    "throbbing_headache":{"label": "صداع نابض / نصفي", "keywords": ["نابض", "نصفي", "شقيقة", "migraine"], "red_flag": False, "category": "عصبي"},
    "visual_aura":      {"label": "أضواء / هالة بصرية قبل الصداع", "keywords": ["هالة", "وميض", "aura"], "red_flag": False, "category": "عصبي"},
    "nausea_with_headache": {"label": "غثيان مصاحب للصداع", "keywords": ["غثيان مع صداع"], "red_flag": False, "category": "عصبي"},
    "dizziness":        {"label": "دوار / دوخة", "keywords": ["دوار", "دوخة", "vertigo", "dizzy"], "red_flag": False, "category": "عصبي"},
    "fainting":         {"label": "إغماء / فقدان وعي", "keywords": ["اغماء", "فقدان وعي", "أغمي", "faint"], "red_flag": True, "category": "عصبي"},
    "numbness":         {"label": "خدر / تنميل في طرف", "keywords": ["خدر", "تنميل", "numb"], "red_flag": True, "category": "عصبي"},
    "speech_difficulty":{"label": "صعوبة في الكلام", "keywords": ["كلام", "لفظ", "speech"], "red_flag": True, "category": "عصبي"},
    "facial_droop":     {"label": "ارتخاء في جانب الوجه", "keywords": ["وجه", "ارتخاء"], "red_flag": True, "category": "عصبي"},
    "severe_headache":  {"label": "صداع شديد مفاجئ (رعدي)", "keywords": ["صداع شديد", "صداع مفاجئ"], "red_flag": True, "category": "عصبي"},
    # musculoskeletal / skin / eye
    "joint_pain":       {"label": "ألم في المفاصل", "keywords": ["مفاصل", "ركبة", "كتف", "joint"], "red_flag": False, "category": "عضلي"},
    "back_pain":        {"label": "ألم أسفل الظهر", "keywords": ["ظهر", "قطني", "back"], "red_flag": False, "category": "عضلي"},
    "muscle_ache":      {"label": "آلام عضلية / في الجسم", "keywords": ["عضلات", "جسم", "myalgia"], "red_flag": False, "category": "عضلي"},
    "rash":             {"label": "طفح جلدي / احمرار", "keywords": ["طفح", "احمرار", "حكة جلد", "rash"], "red_flag": False, "category": "جلدي"},
    "itching":          {"label": "حكة جلدية", "keywords": ["حكة", "itch"], "red_flag": False, "category": "جلدي"},
    "eye_redness":      {"label": "احمرار / دموع في العين", "keywords": ["عين", "احمرار عين", "دموع"], "red_flag": False, "category": "عيون"},
    "eye_discharge":    {"label": "إفرازات / التصاق الجفون", "keywords": ["افرازات عين", "التهاب عين"], "red_flag": False, "category": "عيون"},
    "photophobia":      {"label": "حساسية من الضوء", "keywords": ["ضوء", "photophobia"], "red_flag": False, "category": "عيون"},
    # cardio / metabolic / other
    "palpitations":     {"label": "خفقان / ضربات قلب سريعة", "keywords": ["خفقان", "قلب", "تسارع قلب", "palpitation"], "red_flag": True, "category": "قلبي"},
    "chest_tightness":  {"label": "ضيق / ضغط في الصدر", "keywords": ["ضيق صدر", "ضغط صدر", "tightness"], "red_flag": True, "category": "قلبي"},
    "excessive_thirst": {"label": "عطش شديد / جفاف", "keywords": ["عطش", "جفاف", "thirst"], "red_flag": False, "category": "استقلابي"},
    "frequent_urination":{"label": "تبول بكثرة غير معتاد", "keywords": ["تبول كثير"], "red_flag": False, "category": "استقلابي"},
    "blurred_vision":   {"label": "رؤية ضبابية", "keywords": ["رؤية ضبابية", "نظارة"], "red_flag": False, "category": "عيون"},
    "insomnia":         {"label": "أرق / صعوبة نوم", "keywords": ["ارق", "نوم", "insomnia"], "red_flag": False, "category": "نفسي"},
    "anxiety":          {"label": "قلق / توتر", "keywords": ["قلق", "توتر", "anxiety"], "red_flag": False, "category": "نفسي"},
    "low_mood":         {"label": "مزاج منخفض / اكتئاب", "keywords": ["حزن", "اكتئاب", "مزاج"], "red_flag": False, "category": "نفسي"},
    "appetite_loss":    {"label": "فقدان الشهية", "keywords": ["شهية", "appetite"], "red_flag": False, "category": "عام"},
    "vision_loss":      {"label": "فقدان الرؤية / ضعفها المفاجئ", "keywords": ["فقدان رؤية", "عمى", "vision loss"], "red_flag": True, "category": "عيون"},
    "confusion":        {"label": "تشوش ذهني / ارتباك", "keywords": ["تشوش", "ارتباك", "confusion"], "red_flag": True, "category": "عصبي"},
    "severe_dizziness": {"label": "دوار شديد", "keywords": ["دوار شديد"], "red_flag": True, "category": "عصبي"},
    "neck_stiffness":   {"label": "تيبس في الرقبة", "keywords": ["رقبة", "تيبس"], "red_flag": False, "category": "عضلي"},
    "stress":           {"label": "ضغط نفسي / توتر", "keywords": ["ضغط نفسي", "توتر"], "red_flag": False, "category": "نفسي"},
    "tearing":          {"label": "دموع غزيرة", "keywords": ["دموع", "tear"], "red_flag": False, "category": "عيون"},
    "dry_mouth":        {"label": "جفاف الفم", "keywords": ["جفاف فم", "فم جاف"], "red_flag": False, "category": "عام"},
    "dark_urine":       {"label": "بول داكن اللون", "keywords": ["بول داكن"], "red_flag": False, "category": "بولي"},
    "limited_movement": {"label": "صعوبة في الحركة", "keywords": ["صعوبة حركة", "تيبس"], "red_flag": False, "category": "عضلي"},
    "severe_eye_pain":  {"label": "ألم شديد في العين", "keywords": ["ألم عين", "عين مؤلمة"], "red_flag": True, "category": "عيون"},
}

# ---------------- Conditions ----------------
# symptoms: {symptom_id: weight}; red_flags: symptom ids that force urgency
CONDITIONS = [
    {
        "id": "influenza-like",
        "name_ar": "عدوى فيروسية شبيهة بالإنفلونزا / كوفيد",
        "symptoms": {"fever": 3, "chills": 2, "cough": 2, "dry_cough": 2,
                     "fatigue": 2, "muscle_ache": 2, "headache": 1,
                     "sore_throat": 1, "runny_nose": 1, "shortness_breath": 2},
        "red_flags": ["shortness_breath", "chest_pain", "fainting"],
        "urgency": "soon",
        "advice_ar": "راحة وسوائل دافئة، ومتابعة درجة الحرارة. راجع الطبيب إذا استمرت الأعراض أكثر من أسبوع أو ساءت.",
        "suggested_checks_ar": "مسحة PCR/أنتيجن لكوفيد والإنفلونزا، صورة صدر إذا وُجد ضيق تنفس.",
    },
    {
        "id": "common-cold",
        "name_ar": "زكام / نزلة برد",
        "symptoms": {"runny_nose": 3, "sneezing": 2, "sore_throat": 2,
                     "cough": 1, "headache": 1, "fatigue": 1},
        "red_flags": [],
        "urgency": "routine",
        "advice_ar": "زكام فيروسي ذاتي المحدود؛ راحة وسوائل دافئة. راجع الطبيب إذا تحولت الأعراض لالتهاب أذن أو جيوب.",
        "suggested_checks_ar": "لا حاجة عادة لفحوصات؛ استشر الطبيب عند الشك في التهاب بكتيري.",
    },
    {
        "id": "allergic-rhinitis",
        "name_ar": "التهاب أنف تحسسي",
        "symptoms": {"sneezing": 3, "runny_nose": 2, "itching": 2,
                     "eye_redness": 1, "sore_throat": 1, "cough": 1},
        "red_flags": ["shortness_breath"],
        "urgency": "routine",
        "advice_ar": "تجنب المثيرات المحتملة؛ مضادات الهيستامين حسب توجيه الطبيب.",
        "suggested_checks_ar": "اختبارات الحساسية الجلدية أو الدم عند تكرار الأعراض.",
    },
    {
        "id": "gastroenteritis",
        "name_ar": "التهاب معدة وأمعاء (gastroenteritis)",
        "symptoms": {"nausea": 2, "vomiting": 2, "diarrhea": 3,
                     "abdominal_pain": 2, "fever": 1, "fatigue": 1,
                     "appetite_loss": 1},
        "red_flags": ["severe_abdominal", "blood_in_stool", "fainting"],
        "urgency": "soon",
        "advice_ar": "ترطيب فموي مكثف؛ راجع الطبيب عند علامات جفاف أو دم في البراز أو ألم شديد.",
        "suggested_checks_ar": "تحليل براز، عد دموي إذا استمر الإسهال.",
    },
    {
        "id": "uti",
        "name_ar": "عدوى المسالك البولية",
        "symptoms": {"dysuria": 3, "frequency": 2, "cloudy_urine": 2,
                     "flank_pain": 2, "fever": 1, "abdominal_pain": 1},
        "red_flags": ["fever", "flank_pain", "fainting"],
        "urgency": "soon",
        "advice_ar": "إكثار من السوائل؛ تحليل بول ومزرعة عند الحاجة. راجع الطبيب فوراً مع حمى أو ألم خاصرة.",
        "suggested_checks_ar": "تحليل بول + مزرعة، صورة كلى/مسالك عند تكرار العدوى.",
    },
    {
        "id": "migraine",
        "name_ar": "صداع نصفي (شقيقة)",
        "symptoms": {"throbbing_headache": 3, "nausea_with_headache": 2,
                     "photophobia": 2, "visual_aura": 2, "nausea": 1,
                     "headache": 1},
        "red_flags": ["severe_headache", "fainting", "numbness", "speech_difficulty"],
        "urgency": "soon",
        "advice_ar": "بيئة هادئة ومظلمة؛ مسكنات حسب توجيه الطبيب. راجع الطوارئ عند صداع رعدي مفاجئ أو أعراض عصبية.",
        "suggested_checks_ar": "عادة سريري؛ تصوير دماغي عند الشك أو أول نوبة شديدة.",
    },
    {
        "id": "tension-headache",
        "name_ar": "صداع توتري",
        "symptoms": {"headache": 3, "neck_stiffness": 0, "stress": 0,
                     "fatigue": 1, "insomnia": 1},
        "red_flags": ["severe_headache", "fainting", "numbness", "speech_difficulty"],
        "urgency": "routine",
        "advice_ar": "راحة، ترطيب، وإدارة التوتر؛ راجع الطبيب إذا تكرر يومياً.",
        "suggested_checks_ar": "لا حاجة عادة؛ فحص سريري عند الشك في سبب ثانوي.",
    },
    {
        "id": "asthma-exacerbation",
        "name_ar": "نوبة ربو / تهيج تنفسي",
        "symptoms": {"shortness_breath": 3, "wheezing": 3, "cough": 2,
                     "chest_tightness": 2, "fatigue": 1},
        "red_flags": ["shortness_breath", "chest_pain", "fainting", "chest_tightness"],
        "urgency": "urgent",
        "advice_ar": "استخدم بخاخة الإنقاذ إن وُجدت؛ راجع الطوارئ فوراً عند ضيق تنفس شديد أو ازرقاق الشفاه.",
        "suggested_checks_ar": "قياس ذروة التدفق، غازات الدم، صورة صدر عند الشدة.",
    },
    {
        "id": "conjunctivitis",
        "name_ar": "التهاب ملتحمة (عين حمراء)",
        "symptoms": {"eye_redness": 3, "eye_discharge": 2, "itching": 1,
                     "tearing": 0, "photophobia": 1},
        "red_flags": ["vision_loss", "severe_eye_pain", "fainting"],
        "urgency": "routine",
        "advice_ar": "غسل يدين متكرر؛ لا تشارك المنشفة. راجع الطبيب عند ألم شديد أو ضعف رؤية.",
        "suggested_checks_ar": "فحص سريري للعين؛ مزرعة عند الشك في بكتيريا شديدة.",
    },
    {
        "id": "back-pain",
        "name_ar": "ألم أسفل الظهر / قطني",
        "symptoms": {"back_pain": 3, "muscle_ache": 1, "limited_movement": 0,
                     "numbness": 1, "fatigue": 1},
        "red_flags": ["numbness", "fainting", "severe_abdominal"],
        "urgency": "routine",
        "advice_ar": "حركة خفيفة وتجنب الجلوس الطويل؛ كمادات. راجع الطبيب عند خدر أو ضعف بالأطراف أو حمى.",
        "suggested_checks_ar": "صورة رنين مغناطيسي عند الشك في انزلاق غضروفي أو أورام.",
    },
    {
        "id": "dehydration",
        "name_ar": "جفاف / نقص سوائل",
        "symptoms": {"excessive_thirst": 3, "fatigue": 2, "dizziness": 2,
                     "dry_mouth": 0, "dark_urine": 0, "headache": 1},
        "red_flags": ["fainting", "confusion", "severe_dizziness"],
        "urgency": "soon",
        "advice_ar": "سوائل فموية تدريجية؛ راجع الطبيب عند دوار شديد أو إغماء أو جفاف عند الأطفال.",
        "suggested_checks_ar": "تحليل دم (إلكتروليتات)، تقييم سريري للجلد والأغشية.",
    },
    {
        "id": "anxiety-episode",
        "name_ar": "نوبة قلق / توتر حاد",
        "symptoms": {"anxiety": 3, "palpitations": 2, "insomnia": 2,
                     "dizziness": 1, "chest_tightness": 1, "fatigue": 1},
        "red_flags": ["chest_pain", "fainting", "speech_difficulty"],
        "urgency": "routine",
        "advice_ar": "تنفس بطيء ومنتظم؛ راجع الطبيب أو أخصائي نفسي عند تكرار النوبات.",
        "suggested_checks_ar": "ECG عند الشك في سبب قلبي؛ تقييم نفسي عند الاستمرار.",
    },
    {
        "id": "pneumonia",
        "name_ar": "التهاب رئوي محتمل",
        "symptoms": {"fever": 3, "productive_cough": 2, "shortness_breath": 2,
                     "chest_pain": 1, "fatigue": 2, "chills": 2},
        "red_flags": ["shortness_breath", "chest_pain", "fainting", "confusion"],
        "urgency": "urgent",
        "advice_ar": "راجع الطبيب خلال 24 ساعة؛ قد يحتاج مضادات حيوية. الطوارئ عند ضيق تنفس شديد أو ازرقاق.",
        "suggested_checks_ar": "صورة صدر، CBC، CRP، مزرعة بلغم عند الحاجة.",
    },
    {
        "id": "angina-acs",
        "name_ar": "ألم صدري قلبي محتمل (ACS)",
        "symptoms": {"chest_pain": 3, "chest_tightness": 3, "shortness_breath": 2,
                     "palpitations": 1, "nausea": 1, "dizziness": 1},
        "red_flags": ["chest_pain", "chest_tightness", "fainting", "speech_difficulty"],
        "urgency": "emergency",
        "advice_ar": "اطلب الإسعاف فوراً — ألم صدري قد يكون نوبة قلبية. لا تنتظر.",
        "suggested_checks_ar": "ECG فوري، إنزيمات قلبية، تروبوبين في الطوارئ.",
    },
    {
        "id": "stroke",
        "name_ar": "سكتة دماغية محتملة",
        "symptoms": {"facial_droop": 3, "speech_difficulty": 3, "numbness": 2,
                     "dizziness": 1, "severe_headache": 1, "vision_loss": 2},
        "red_flags": ["facial_droop", "speech_difficulty", "numbness", "vision_loss", "fainting"],
        "urgency": "emergency",
        "advice_ar": "اطلب الإسعاف فوراً — كل دقيقة تُحدث فرقاً في السكتة الدماغية.",
        "suggested_checks_ar": "CT/MRI دماغ فوري، NIHSS في الطوارئ.",
    },
]

# Symptoms referenced by conditions but not yet defined get auto-registered
# as generic entries so scoring never crashes.
for _c in CONDITIONS:
    for _sid in _c["symptoms"]:
        if _sid not in SYMPTOMS:
            SYMPTOMS[_sid] = {
                "label": _sid.replace("_", " "),
                "keywords": [_sid.replace("_", " ")],
                "red_flag": _sid in _c.get("red_flags", []),
                "category": "أخرى",
            }

CONDITION_MAP = {c["id"]: c for c in CONDITIONS}
SYMPTOM_MAP = SYMPTOMS

URGENCY_LABELS_AR = {
    "emergency": "طوارئ — اطلب الإسعاف فوراً",
    "urgent": "عاجل — راجع الطبيب اليوم",
    "soon": "قريباً — خلال أيام",
    "routine": "روتيني — عند الإمكان",
}

DISCLAIMER_AR = (
    "هذا التقرير استرشادي فقط ومولّد آلياً من قواعد محلية — "
    "ليس تشخيصاً طبياً ولا بديلاً عن تقييم الطبيب. "
    "في الحالات الطارئة اتصل بالإسعاف فوراً."
)
