# ICU-Vision AI — النسخة التجريبية

**إصدار:** 0.5.0 — Prototype للاختبار التقني فقط  
**الأنظمة:** Windows 10/11 وKali Linux (وأغلب توزيعات Linux)  
**اللغة:** Python 3.11+

## تنبيه سلامة مهم
هذه نسخة تجريبية تعليمية وليست جهازاً طبياً معتمداً، ولا تصلح لمراقبة مرضى حقيقيين أو لاتخاذ قرارات علاجية. بيانات العلامات الحيوية المعروضة مولّدة تجريبياً وليست قياسات من جهاز طبي. اكتشاف الحركة/وجود شخص تجريبي ولا يثبت الوعي أو التنفس أو الحالة السريرية. لا توصل النظام بشبكة المستشفى أو ببيانات مرضى حقيقية.

## ما الذي يعمل الآن؟
- لوحة ويب محلية باللغة العربية (RTL) متعددة الأقسام.
- **محرك التحليل البصري v0.4.0**: تحليل مستمر للوضعية والحركة والثبات وجودة الصورة، مع خط أساس إحصائي وتنبيهات «للمراجعة» — ملخصات رقمية فقط، لا يُخزَّن فيديو.
- **AI Doctor v0.5.0**: مقابلة أعراض تكيفية (نعم/لا/لا أعرف) + تحليل نص حر + احتمالات أمراض مرتبة + مستوى إلحاح + رايات حمراء — قواعد محلية مع LLM اختياري. استرشادي فقط، ليس تشخيصاً.
- ربط الكاميرا بسرير/إدخال لتسجيل الملاحظات البصرية على ملف المريض.
- إدارة الغرف والأسرّة والمرضى والإدخالات (دخول/خروج) عبر API.
- تسجيل القراءات الحيوية والملاحظات السريرية لكل إدخال نشط.
- منع إشغال السرير نفسه أو إدخال المريض نفسه في مكانين.
- بث كاميرا اختياري عبر OpenCV (لا يحفظ الفيديو).
- كشف حركة بسيط + كشف أشخاص عبر نموذج ONNX محلي (عدد الأشخاص ودرجة الثقة).
- بيانات علامات حيوية **وهمية بوضوح** لتجربة الواجهة.
- سجل أحداث محلي SQLite.
- واجهة API محلية موثّقة في `/docs`.
- محولات HL7/FHIR أولية موضّحة كواجهات غير مفعّلة؛ لا يوجد اتصال فعلي بجهاز طبي في هذا الإصدار.

## المتطلبات
- Python 3.11 أو أحدث.
- كاميرا متصلة ومسموح للتطبيق باستخدامها (اختياري).
- Windows: PowerShell.
- Kali/Linux: Terminal.

## التشغيل على Kali Linux
```bash
cd ICU-Vision-AI
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python run.py
```
افتح المتصفح على: http://127.0.0.1:8000

إذا تعذر إنشاء venv في Kali:
```bash
sudo apt update
sudo apt install -y python3-venv python3-full
```

## التشغيل على Windows
افتح PowerShell داخل مجلد المشروع:
```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python run.py
```
إذا منع PowerShell تفعيل البيئة، نفّذ في نافذة PowerShell الحالية:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```
ثم افتح http://127.0.0.1:8000

## تشغيل الكاميرا
من لوحة التحكم اضغط «تشغيل الكاميرا». إذا لم تعمل:
- تأكد أن التطبيقات الأخرى لا تستخدم الكاميرا.
- Windows: اسمح للكاميرا لتطبيقات سطح المكتب من إعدادات الخصوصية.
- Linux: افحص `ls -l /dev/video*`، وثبّت `v4l-utils` عند الحاجة.
- جرّب تغيير رقم الكاميرا في `config.py` من 0 إلى 1.
الكاميرا اختيارية؛ تبقى لوحة التحكم وبيانات المحاكاة قابلة للتجربة دونها.

## النشر على Firebase (مجاني — يعمل فوراً)

الموقع مباشر: **https://prefab-groove-472801-a3.web.app**

يعمل **بالكامل داخل المتصفح** — لا يحتاج خادماً:
- `static/doctor_data.js` + `doctor_engine.js`: محرك AI Doctor كاملاً (قاعدة المعرفة + المقابلة التكيفية + التقارير).
- `static/localdb.js`: قاعدة بيانات محلية في `localStorage` تحاكي كل واجهات API (غرف/أسرّة/مرضى/إدخالات/قراءات/ملاحظات/جلسات).
- `static/config.js`: `USE_LOCAL_BACKEND=true` للنسخة الثابتة.

```bash
firebase deploy --only hosting --project prefab-groove-472801-a3
```

ملاحظات:
- **البيانات محلية لكل متصفح** (localStorage) — لا تتزامن بين الأجهزة وتُفقد بمسح بيانات الموقع. مناسب للتجربة والعروض.
- **الكاميرا/التحليل البصري** يتطلبان الخادم المحلي (`run.py`) — غير متاحين على الاستضافة الثابتة.
- للنشر بخادم حقيقي (Render): اضبط `USE_LOCAL_BACKEND=false` و`API_BASE=<رابط Render>` في `config.js`.

## النشر على Render (بديل — backend حقيقي)

## اختبار API
```bash
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/status
curl http://127.0.0.1:8000/api/dashboard
curl http://127.0.0.1:8000/api/rooms
curl http://127.0.0.1:8000/api/beds
curl http://127.0.0.1:8000/api/patients
curl http://127.0.0.1:8000/api/events
curl http://127.0.0.1:8000/api/visual/status
curl http://127.0.0.1:8000/api/visual/observations
curl http://127.0.0.1:8000/api/visual/admissions/1/summary
curl http://127.0.0.1:8000/api/doctor/meta
curl -X POST http://127.0.0.1:8000/api/doctor/sessions -H "Content-Type: application/json" -d '{"age":30}'
```
التوثيق التفاعلي: http://127.0.0.1:8000/docs

مثال دورة عمل كاملة (بيانات اصطناعية فقط):
```bash
# إنشاء غرفة وسرير ومريض
curl -X POST http://127.0.0.1:8000/api/rooms -H "Content-Type: application/json" -d '{"room_code":"R1","display_name":"غرفة 1"}'
curl -X POST http://127.0.0.1:8000/api/beds -H "Content-Type: application/json" -d '{"room_id":1,"bed_code":"B1"}'
curl -X POST http://127.0.0.1:8000/api/patients -H "Content-Type: application/json" -d '{"patient_code":"P1","display_name":"مريض تجريبي"}'
# إدخال ثم قراءة حيوية ثم ملاحظة ثم خروج
curl -X POST http://127.0.0.1:8000/api/admissions -H "Content-Type: application/json" -d '{"patient_id":1,"bed_id":1}'
curl -X POST http://127.0.0.1:8000/api/admissions/1/vitals -H "Content-Type: application/json" -d '{"vital_type":"heart_rate","value":80,"unit":"bpm","source_type":"simulated","source_label":"test"}'
curl -X POST http://127.0.0.1:8000/api/admissions/1/notes -H "Content-Type: application/json" -d '{"author_role":"nurse","note_type":"check","note_text":"ملاحظة"}'
curl -X POST http://127.0.0.1:8000/api/admissions/1/discharge
```

اختبارات تلقائية:
```bash
pip install pytest httpx
python -m pytest tests -q
```

## هيكل المشروع
```text
ICU-Vision-AI/
├── app/
│   ├── main.py
│   ├── camera.py
│   ├── database.py
│   ├── demo_data.py
│   ├── person_detector.py
│   ├── visual_engine.py
│   ├── doctor/
│   │   ├── __init__.py
│   │   ├── knowledge.py
│   │   ├── engine.py
│   │   └── llm.py
│   └── routers/
│       ├── api.py
│       ├── visual.py
│       └── doctor.py
├── adapters/
│   ├── hl7/
│   └── fhir/
├── static/
│   ├── index.html
│   ├── app.js
│   └── style.css
├── models/
│   └── ssd_mobilenet_v1_10.onnx
├── tests/
├── config.py
├── requirements.txt
└── run.py
```

## حدود النسخة الحالية والخطوات التالية
1. التحقق من الكاميرات والأداء على أجهزة التشغيل المستهدفة.
2. إضافة موصلات أجهزة محددة بعد معرفة الشركة والطراز والبروتوكول ووثائق التكامل الرسمية.
3. تنفيذ تحقق HL7/FHIR وفق الإصدارات والملفات التعريفية التي يدعمها الجهاز/نظام المستشفى.
4. مراجعة الأمن والخصوصية وإدارة الهوية والتدقيق والنسخ الاحتياطي.
5. تقييم سريري وتنظيمي مستقل قبل أي استخدام سريري.

لا تستخدم بيانات تعريفية حقيقية. استخدم بيئة معزولة وبيانات اصطناعية فقط.
