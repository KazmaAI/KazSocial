# البدء الأول: من جهاز فارغ إلى أول رد معتمد

[English](11-first-start.md)

هذا المسار يستخدم Docker Compose وبوت تيليجرام للاعتماد وحساب إنستغرام واحدا.
لم يُشغّل منه شيء بعد: لم يُجر أي اختبار أو تثبيت أثناء كتابته.

## ما تحتاجه

- جهاز عليه Docker Compose، ونطاق مع وكيل TLS يحوّل إلى المنفذ 8080.
  تيليجرام وميتا يرسلان إلى خادمك، فيجب أن يكون متاحا عبر https.
- رمز بوت تيليجرام من BotFather.
- تطبيق ميتا فيه مراسلة إنستغرام، والحساب المهني الذي يخدمه.
- نموذج: مفتاح متوافق مع OpenAI أو Anthropic أو Google Gemini، أو خادم محلي.

لا تربط هذه الأوامر X. تُربط عبر واجهة الويب البرمجية (`x-accounts/connect`)، ولا يشملها
هذا المسار.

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
chmod 644 secrets/*
cp config/kazsocial.example.toml config/kazsocial.toml
```

عدّل `config/kazsocial.toml`: اضبط `public_url` على عنوانك بـ https. لا يوضع أي سر في هذا
الملف.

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
الخاص بك، فتُربط بصفتك من يعتمد الردود.

## 6. حساب إنستغرام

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

ماسنجر مثله مع `--network messenger`. وواتساب هو
`add-account --network whatsapp --phone-id ID --messaging-id ID --handle NAME`، ويطلب رمز
الوصول وسر التطبيق ورمز التحقق.

## 7. أول رد معتمد

أرسل رسالة خاصة إلى حساب إنستغرام من حساب آخر. تصل إلى محادثتك في تيليجرام بطاقة فيها الرد
المقترح. اضغط **موافقة**، فيُرسل الرد.

إن لم تصل بطاقة، فإن `docker compose logs api worker` يبين السبب. لا يُكتب فيه أي سر.

## من دون Docker

يقبل `kazsocial-deployment` الأوامر نفسها مع `--config FILE`: `migrate` و`check`
و`first-org` و`set-password` و`add-secret` و`add-model` و`add-bot` و`add-account` و`worker`
و`api` و`all` (خدمة الويب والعامل معا). و`purge-organisation --organisation ID` يزيل جهة حان
موعد حذفها، و`restore-forgets` هو ما يشغّله سكربت الاستعادة. لويندوز انظر `deploy/windows`،
ولـ systemd انظر `deploy/systemd`، ولـ Kubernetes انظر `deploy/helm`.

## النسخ الاحتياطي والملفات المرفوعة

يحفظ `deploy/backup/backup.sh` (مع Docker Compose) قاعدة البيانات والملفات المرفوعة في
`/var/lib/kazsocial/objects` مشفّرة، ويمحو `restore.sh` من جديد ما مُحي بعد أخذ النسخة قبل أن
تُستعمل الملفات وقاعدة البيانات. وما لا يشمله، فتولَّه بنفسك:

- **MinIO وS3** لا يمكن اختيارهما بعد: لا يخزّن KazSocial الملفات إلا في المجلد المحلي. خدمة
  MinIO في ملف Compose، و`objects.s3` في قيم Helm، لا تخزّنان شيئا اليوم.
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
