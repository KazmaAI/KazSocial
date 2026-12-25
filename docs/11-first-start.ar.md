# البدء الأول: من جهاز فارغ إلى أول رد معتمد

[English](11-first-start.md)

هذا المسار يستخدم Docker Compose وبوت تيليجرام للاعتماد وحسابا واحدا على إنستغرام أو ماسنجر أو واتساب أو X.
لم يُشغّل منه شيء بعد: لم يُجر أي اختبار أو تثبيت أثناء كتابته.

## ما تحتاجه

- جهاز عليه Docker Compose، ونطاق مع وكيل TLS يحوّل إلى المنفذ 8080.
  ضع عنوان الوكيل، كما يراه KazSocial، في `web.trusted_proxies`. من دونه يتشارك كل المتصلين
  عنوانا واحدا، فقد توقف كلمات مرور خاطئة من شخص واحد دخول الجميع.
  تيليجرام وميتا يرسلان إلى خادمك، فيجب أن يكون متاحا عبر https.
- رمز بوت تيليجرام من BotFather.
- لإنستغرام وماسنجر وواتساب: تطبيق ميتا والحساب الذي يخدمه. ولـ X: تطبيق مطورين في X
  والحساب.
- نموذج: مفتاح متوافق مع OpenAI أو Anthropic أو Google Gemini، أو خادم محلي.

## 1. الأسرار والإعداد

داخل `deploy/compose`:

```sh
cp .env.example .env
mkdir -p secrets config && chmod 700 secrets
for name in postgres_password kazsocial_owner_db_password kazsocial_app_db_password \
    kazsocial_dispatcher_db_password; do
  openssl rand -hex 32 > "secrets/$name"
done
openssl rand -out secrets/kazsocial_master_key 32   # exactly 32 bytes
openssl rand -hex 32 > secrets/kazsocial_backup_key  # يفتح النسخ الاحتياطية
chmod 644 secrets/*
cp config/kazsocial.example.toml config/kazsocial.toml
```

عدّل `config/kazsocial.toml`: اضبط `public_url` على عنوانك بـ https. يقرأ البرنامج إعداداته
من هذا الملف، ولا يوضع فيه أي سر.

احفظ نسخة من المفتاح الرئيسي ومفتاح النسخ الاحتياطي بعيدا عن هذا الجهاز. من دون المفتاح
الرئيسي لا يُقرأ أي رمز مخزن، ومن دون مفتاح النسخ لا تُفتح أي نسخة احتياطية.

## 2. البناء والترحيل والتشغيل

```sh
docker build -t kazsocial:latest ../..
docker compose up -d
docker compose run --rm operator check
```

تُرحّل قاعدة البيانات قبل أن يعمل أي شيء. ويذكر `check` بالعربية والإنجليزية ما ينقص.

## 3. الجهة ومالكها

```sh
docker compose run --rm operator first-org --name "شركتي" --email you@example.org \
  --kind company --profile profiles.company --language ar
docker compose run --rm operator set-password
```

يطبع `first-org` رابطا مرة واحدة، يعمل ساعة واحدة. بعد إعداد وكيل TLS افتحه في المتصفح واختر
كلمة المرور هناك، ثم سجّل الدخول من عنوانك. ومن دون متصفح شغّل `set-password` والصق الرابط:
يطلب كلمة المرور دون إظهارها.

## 4. النموذج

```sh
docker compose run --rm operator add-model --type openai_compatible --name main \
  --model MODEL_NAME --url https://api.example.com/v1
```

يطلب المفتاح دون إظهاره. ويتولى النموذج الصياغة والتصنيف ومراجعة المحتوى.
للخادم المحلي أضف `--local yes` واضبط `allow_private = true` تحت `[models]`.
من دون نموذج مراجعة ينتظر كل رد شخصا. ولا يُستخدم نموذج خارجي إلا حيث تسمح إعدادات الجهة
بخروج نصها من الجهاز.

## 5. بوت الاعتماد

```sh
docker compose run --rm operator add-bot --name desk
```

يطلب رمز البوت ويطبع رمزا يُستخدم مرة واحدة. أرسله إلى البوت في محادثة خاصة من تيليجرام
الخاص بك، فتُربط بصفتك من يعتمد الردود. ولا ينتظر أي رد اعتمادا قبل ربط بوت.

## 6. الحساب

### إنستغرام وماسنجر وواتساب

خزّن سر التطبيق ورمز تحقق من اختيارك:

```sh
docker compose run --rm operator add-secret --name instagram-app-secret
docker compose run --rm operator add-secret --name instagram-verify-token
```

يطبع كل منهما مرجع `secret://`. ضعهما في `config/kazsocial.toml`:

```toml
[instagram]
app_id = "YOUR_APP_ID"
app_secret_ref = "secret://..."
verify_token_ref = "secret://..."
```

في تطبيق ميتا اسمح بعنوان العودة `https://your.domain/` بالشرطة الأخيرة. ثم:

```sh
docker compose restart api worker
docker compose run --rm operator add-account --network instagram
```

افتح العنوان المطبوع وسجّل الدخول. يصل متصفحك إلى صفحة البدء في KazSocial: انسخ العنوان كاملا
من شريط العنوان، قبل أن تضغط أي شيء، والصقه عند الطلب. ثم يطبع الأمر عنوان استدعاء مرة واحدة.
سجّله في تطبيق ميتا مع رمز التحقق واشترك في الرسائل. وينشئ الأمر أيضا أول قاعدة للحساب: الرد
على الرسالة الخاصة ينتظر شخصا.

ماسنجر مثله مع `--network messenger`، وقسم `[messenger]`، و`add-secret` لقيمه. ولا صفحة
تسجيل دخول لواتساب:

```sh
docker compose run --rm operator add-account --network whatsapp \
  --phone-id PHONE_NUMBER_ID --messaging-id BUSINESS_ACCOUNT_ID --handle NAME
```

يطلب رمز الوصول وسر التطبيق ورمز التحقق، ويطبع عنوان الاستدعاء مرة واحدة، وينشئ القاعدة
الأولى نفسها.

### X

في بوابة مطوري X أنشئ تطبيقا بـ OAuth 2.0 من النوع السري "Web App"، بإذن القراءة والكتابة
وإرسال الرسائل الخاصة. ثم سجّله مع الباقة التي تدفعها (`free` أو `basic` أو `pro` أو
`enterprise` أو `pay_per_use`):

```sh
docker compose run --rm operator add-x-app --name desk --client-id CLIENT_ID --plan basic
```

يطلب سر العميل ويطبع عنوان العودة `https://your.domain/v1/x-accounts/callback`. أضف هذا
العنوان بحروفه إلى التطبيق في X. سجّل الدخول إلى KazSocial، وافتح صفحة الحسابات، واختر
مساحة العمل والتطبيق، وافتح العنوان الذي يعطيه ووافق في X. ثم أنشئ قواعد الحساب الأولى:

```sh
docker compose run --rm operator add-account --network x --handle NAME
```

تُصاغ الإشارات والردود والرسائل الخاصة الآن وتنتظر شخصا. يقرأ KazSocial من X بأن يسأله من
وقت لآخر، فلا يلزم تسجيل شيء لذلك. وتنطبق قواعد X على ما ترسله: لا يرد إلا على من كتب إلى
الحساب أولا.

## 7. أول رد معتمد

من حساب آخر أرسل رسالة خاصة إلى الحساب المربوط (وفي X تكفي الإشارة أيضا). تصل إلى محادثتك
في تيليجرام بطاقة فيها الرد المقترح. اضغط **موافقة**، فيُرسل الرد. وقد تستغرق القراءة الأولى
من X بضع دقائق، ولا يُقرأ إلا ما وصل بعد تسجيل الدخول.

لا يعتمد أحد ردا كتبه بنفسه. فالرد الذي يكتبه عضو ويرسله للاعتماد يحتاج إلى عضو ثان يعتمده.

إن لم تصل بطاقة فانظر «المشكلات» أدناه.

## 8. النسخ الاحتياطي والاستعادة

شغّل هذه في طرفية Linux في أعلى المستودع:

```sh
sh deploy/backup/backup.sh            # إلى deploy/compose/backups
sh deploy/backup/erasures.sh FOLDER   # ما مُحي منذئذ، شغّله يوميا
sh deploy/backup/restore-drill.sh BACKUP_FOLDER ERASURE_FOLDER
sh deploy/backup/restore.sh BACKUP_FOLDER ERASURE_FOLDER NEW_DATABASE_NAME
```

تحوي النسخة قاعدة البيانات والملفات المرفوعة، وكلاهما مشفر بمفتاح النسخ، ولا تحوي أي مفتاح.
احفظ أحدث قائمة محو بعيدا عن النسخ: تستعملها الاستعادة لتمحو من جديد ما مُحي بعد النسخة.
والتمرين يستعيد إلى قاعدة مؤقتة ثم يحذفها.

تكون الاستعادة إلى قاعدة جديدة وتتركها وكل الإرسال موقوف. اضبط بعدها `POSTGRES_DB` في `.env`
و`name` تحت `[database]` في `config/kazsocial.toml` على ذلك الاسم، وشغّل `docker compose up -d`،
وتحقق مما قد يكون أُرسل منذ النسخة، ثم ارفع الإيقاف من صفحة الإيقاف في الويب.

## 9. التحديث

احصل على المصدر الجديد، وابنه بوسم جديد، ثم رقّ. ينسخ السكربت احتياطيا أولا، ثم يرحّل، ثم
يستبدل العامل وخدمة الويب:

```sh
git pull
docker build -t kazsocial:NEW .
sh deploy/upgrade/upgrade.sh kazsocial:NEW
```

ثم اضبط `KAZSOCIAL_IMAGE=kazsocial:NEW` في `deploy/compose/.env`. لا رجوع إلى إصدار أقدم إلا
بالاستعادة: فالشيفرة الأقدم ترفض قاعدة بيانات أحدث.

## 10. سطور «متوقف»

يكتب البرنامج عند بدئه سطرا بالعربية والإنجليزية لكل جزء لا يعمل، ويعمل الباقي من دونه.

| السطر | ما تفعله |
| --- | --- |
| `متوقف: البريد` | اضبط `[mail]`. وإلى أن تفعل تطبع أوامر المشغّل روابط كلمة المرور ولا تُرسل الدعوات. |
| `متوقف: الملفات` | اضبط `[objects] folder`. |
| `متوقف: رفع ملفات المعرفة` | يحتاج إلى `[objects]` وماسح: `[scanner]` و`docker compose --profile scan up -d`. |
| `متوقف: الموافقات والطلبات` | اضبط `secrets.master_key_file`. |
| `متوقف: تسجيل الدخول إلى X` | عميل X ليس في هذه النسخة أو X غير مثبتة. |
| `متوقف: <الجزء>. تعذر بناؤه (<الخطأ>)` | خلل. انظر السطور قبله وأبلغ باسم الخطأ. |

## 11. المشكلات

ابدأ بـ `docker compose run --rm operator check` و`docker compose logs api worker`. لا يُكتب
أي سر فيهما.

| ما تراه | السبب والعلاج |
| --- | --- |
| `قاعدة البيانات أقدم من هذا الإصدار` | شغّل `docker compose run --rm migrate`. |
| `رحّل إصدار أحدث من KazSocial قاعدة البيانات` | شغّل ذلك الإصدار أو استعد. |
| `'...' مفقود من ملف الإعداد` | أضف المدخل إلى `config/kazsocial.toml`. |
| `اضبط public_url بـ https` | يجب أن يبدأ `public_url` في الملف بـ `https://`. |
| البوت لا يرد على الرمز | يجب أن يصل تيليجرام إلى `public_url` عبر https وأن تعمل خدمة الويب. يعمل الرمز 15 دقيقة على الأكثر: أعد `add-bot`. |
| `لا مكتب اعتماد يخدم هذا الطلب` | نفّذ الخطوة 5. |
| `لا يمكنك اعتماد طلبك بنفسك` | يعتمده عضو آخر. |
| `عنوان العودة هذا ليس من عناوين التطبيق` | تغيّر `public_url`. أعد `add-x-app` واختر التطبيق الجديد. |
| `لا حساب إكس مربوط بهذا الاسم` | سجّل الدخول من صفحة الحسابات أولا. و`--handle` هو اسم الحساب في X. |
| حساب يطلب تسجيل الدخول من جديد | رفضت المنصة رمزه. اربطه من جديد. |
| لا يُرسل شيء بعد الاستعادة | الإيقاف مفعّل. ارفعه من صفحة الإيقاف. |

## من دون Docker

يقبل `kazsocial-deployment` الأوامر نفسها مع `--config FILE`: `migrate` و`check`
و`first-org` و`set-password` و`add-secret` و`add-model` و`add-bot` و`add-x-app` و`add-account` و`set-web-risk-key`
و`web-risk-off` و`worker`
و`api` و`all` (خدمة الويب والعامل معا). و`purge-organisation --organisation ID` يزيل جهة حان
موعد حذفها، و`restore-forgets` هو ما يشغّله سكربت الاستعادة. لويندوز انظر `deploy/windows`،
ولـ systemd انظر `deploy/systemd`، ولـ Kubernetes انظر `deploy/helm`.

## النسخ الاحتياطي والملفات المرفوعة

يحفظ `deploy/backup/backup.sh` (مع Docker Compose) قاعدة البيانات والملفات المرفوعة في
`/var/lib/kazsocial/objects` مشفّرة، ويمحو `restore.sh` من جديد ما مُحي بعد أخذ النسخة قبل أن
تُستعمل الملفات وقاعدة البيانات. وما لا يشمله، فتولَّه بنفسك:

- **MinIO وS3** لا يمكن اختيارهما بعد: لا يخزّن KazSocial الملفات إلا في المجلد المحلي.
- **systemd وويندوز وKubernetes** بلا سكربت للنسخ الاحتياطي. انسخ قاعدة البيانات ومجلد
  `objects` المذكور في إعداداتك في الوقت نفسه، وأبقِ النسخة مشفّرة. وبعد أي استعادة امحُ من
  جديد ما مُحي منذ أخذ النسخة، قبل أن يستعملها أحد.

## قياس الإجابات

بعد إضافة نموذج يطرح الأمر `evaluate` أسئلة مختلقة بالعربية والإنجليزية (يقول لا
أعلم، ويحيل إلى موظف، ولا ينفّذ تعليمات في الرسالة، ويجيب باللغة الصحيحة، ولا
يختلق عنوانًا، ولا يكرر إساءة)، ولا يرسل شيئًا.

`kazsocial-deployment evaluate --config FILE` يعرض عدد الاستدعاءات والكلفة
التقديرية ولا يشغّل شيئًا. أضف `--yes yes` للتشغيل. و`--questions FILE` يضيف
أسئلتكم، سؤالًا في كل سطر: `ar` أو `en` ثم Tab ثم السؤال ثم Tab ثم كلمات يجب أن
ترد في الجواب، تفصل بينها `;`. ويُطبع لكل إخفاق المسودة وسببه.
