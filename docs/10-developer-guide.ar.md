# بناء وحدة

هذا الدليل لمطوّر ثبّت KazSocial ويريد إضافة منصة من غير أن يعدّل KazSocial.
المنصة قد تكون شبكة عامة أو قناة موظفين. الحزمة حزمتك. يحمّل KazSocial
الحزمة عبر مجموعة المداخل `kazsocial.modules`.

نقطتا البداية هما [templates/network](../templates/network) و
[templates/channel](../templates/channel). انسخ إحداهما بالأمر
[scripts/new_module.py](../scripts/new_module.py). لا تعدّل النسختين في
هذا المستودع. عدّل النسخة التي عندك.

## 1. ما هو KazSocial

KazSocial إطار. تدير المنظمة وكيلا يقرأ ويرد على الشبكات، ويتحكم فيه الموظفون
من تطبيقات المحادثة. المنظمة حدّ كل صف. الإنجليزية والعربية متساويتان.

الطبقات من الأسفل:

1. النواة: ملفات البيان، والمحمّل، والسجلات، و`Permit`، والبوابات.
   انظر [docs/06-architecture.md](06-architecture.md).
2. الوحدات التي يشحنها المنتج: التخزين، والأمن، والمحادثات، والحاكم،
   والتدفقات، والشبكات الموجودة هنا.
3. وحدتك، تُثبَّت بجانبها، لا داخلها.

يجوز للوحدة أن تستورد النواة، وحزمتها، و`ports` لوحدة تسميها في
`requires`. لا يجوز لها أن تستورد محوّل وحدة أخرى أو خدمتها أو خياراتها.
لا يجوز لها أن تستورد حزمة طرف ثالث إلا داخل طريقة محوّل، وفقط عندما تكون
تلك الحزمة حزمة تطوير تلك الوحدة. ولحزمة التطوير مالك واحد: إذا أدرجتها
وحدتان في `sdk_homes` أبلغ الفحص كلتيهما ولم يبدأ KazSocial
(`sdk_has_two_owners`). لا يُعدَّل القلب لأن المنصة الجديدة
بيانات: معرّفات، وعناوين، وجداول، ومحوّل واحد. تمتلئ السجلات من الوحدات
المثبّتة. لا توجد قائمة مركزية تُرقَّع.

## 2. قبل أن تكتب الشفرة

اقرأ شروط مطوّري المنصة الحالية. سجّل كل قاعدة مع الصفحة والتاريخ الذي
قرأته فيه. قرّر أي القواعد قواعد لا تُخفَّض.

**القاعدة** (floor) قاعدة لا يطفئها ملف تعريف ولا إعداد ولا منظمة.
**المعرّف الموقوف** (held) يبقى متوقفا حتى تسجّل قرارا. الملف الذي يشغّله
يُرفض. يجوز ذكره في `options_off`. **القدرة** خيار واحد: معرّف ثابت، وعنوان إنجليزي، وعنوان عربي،
ورابط. **الإجراء العلني** إجراء يراه الجمهور. يعامله الحاكم على أنه علني.
الرد الخاص ليس إجراء علنيا.

أمثلة مكتوبة في [docs/08-modules.md](08-modules.md):

- إكس، تحت «X's rules as floors». الرد فقط بعد أن يبدأ الشخص، ورد واحد
  لكل تفاعل، ولا إشارة بلا دعوة، ورسالة خاصة فقط بعد أن يكتب الشخص، ولا
  تدريب على محتوى المنصة.
- إنستغرام وواتساب وماسنجر، تحت «Instagram, WhatsApp and Messenger as
  floors». نافذة رد، وقالب معتمد حيث تطلبه الشبكة، وطريق إلى شخص.

ملف التعريف واحد لكل الجهات. وحيث يجوز أن تشغّل الجهة خادما خاصا بها بشروطها،
سجّل في الملف شروط البرنامج، واطلب من تلك الجهة إعدادا يقول إنها قرأت قواعد
خادمها، وترفض القاعدة من دونه (يفعل ذلك
[examples/mastodon](../examples/mastodon)).

**كيف تثبت المنصة خطاف الويب.** تحقق من هذا قبل أن تبدأ. تتحقق النواة من
توقيع على المتن، مع الوقت ومعرّف الرسالة والعنوان العام حيث توقّعها المنصة
(HMAC و Ed25519 و RSA و ECDSA P-256)، ومن رمز مشترك، ومن رمز موقّع (JWT) يُفحص
بمجموعة مفاتيح المنصة (انظر «التواقيع»). وتجيب تحديا في الاستعلام أو في متن
JSON يميزه حقل أو ترويسة في الطلب. ولا تستطيع التحقق بمفتاح يُجلب من عنوان
شهادة يسميه الطلب، ولا من توقيع على حقول نموذج مرتبة من جديد، ولا أن تجيب
تحديا في المتن يجب أن تحسب جوابه (صدى موقّع) أو يختلف باختلاف الحساب. والمنصة
التي تحتاج واحدا من هذه تحتاج تغييرا في KazSocial. أما التوقيع المحمول داخل
المتن فيمكن التحقق منه (انظر «توقيع داخل المتن»).

تسجّل وحدتك قواعدها بالطريقة نفسها، في `kinds.py`، مع الصفحة والتاريخ في
الملاحظات. قناة الموظفين لا تعلن معرّف شبكة ولا نوع تفاعل ولا قاعدة (القسم 5).

## 3. ابدأ من القالب

من نسخة KazSocial:

```text
python scripts/new_module.py network river --title-ar نهر --into river
python scripts/new_module.py channel river --title-ar نهر --into river-channel
```

يجب ألا يكون مجلد `--into` موجودا: يرفض الأمر مجلدا قائما. احفظ ملاحظاتك،
ومنها قراءتك لشروط المنصة، خارجه حتى تنسخ.

ويرفض الأمر أيضا اسما أو بادئة تملكها وحدة أخرى: وحدة تشحنها KazSocial، أو
وحدة مثبتة هنا، أو وحدة تحت `examples/`. ويذكر أيها. اختر اسما آخر أو
`--prefix` آخر، أو استعمل تلك الوحدة. مثلا تشحن KazSocial الوحدة
`networks.whatsapp` وهي تملك `whatsapp.`. اعرض المحجوز:

```text
python scripts/new_module.py --taken
```

`river` اسم المنصة. `--title-ar` لازم. الأمر يرفض عنوانا بلا حرف عربي.
وكل معرّف في `NETWORKS` ينتهي بـ `.network`: قواعد الملفات تعرف الشبكة بهذه
النهاية، فالفحص وبدء التشغيل يرفضان تهجئة أخرى.
بادئة الشبكة في الأصل `river.`. وبادئة نسخة القناة في الأصل `riverch.`،
فلا تتداخلان. ومعرّف الوحدة هو البادئة والنوع (`riverch.channel`)، وجداولها
تبدأ بالبادئة أيضا (`riverch_chats`)؛ و `--prefix` يغير الاثنين. كل معرّف
تسجّله يبدأ ببادئتك. الأمر ينسخ
القالب ويستبدل كل اسم عينة حين يكون رمزا كاملا: `PlacePort`، وكل اسم صنف
يحوي `Place` (مثل `SimulatedPlaceNetwork`)، و `place_`، و `place.`، والكلمة
`place` وحدها في مضيف أو مسار. والكلمة الأطول التي تحويه فقط، مثل
`replace_all`، تبقى.

KazSocial غير منشور في فهرس حزم. ثبّت هذه النسخة في بيئة افتراضية من جذر
المستودع. قد تكون البيئة من صنع uv. استخدم الأداة نفسها لـ KazSocial ولحزمتك.

مع uv:

```text
uv venv
uv pip install -e .
uv pip install -e river
```

عندما لا تملك البيئة وحدة `pip`، وجّه uv إلى بايثون البيئة:

```text
uv pip install -e . --python .venv\Scripts\python.exe
uv pip install -e river --python .venv\Scripts\python.exe
```

مع pip:

```text
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\python.exe -m pip install -e river
```

حيث تحفظ البيئة برامجها في `bin`، أمر pip هو
`.venv/bin/python -m pip install -e .` ثم بايثون نفسه مع
`-m pip install -e river`.

التثبيت القابل للتحرير يكتب `<package>.egg-info/`. ملف `.gitignore` في
القالب فيه `*.egg-info/`، لذلك هذا المجلد ليس جزءا من الوحدة. أبق هذا
السطر.

بايثون 3.12 أو أحدث. إصدار الحزمة في `pyproject.toml` لهذا المستودع هو
`0.0.0`. إصدار النواة هو `0.1.0`. حقل `kernel` في الوحدة هو مدى النواة،
وليس إصدار الحزمة. pytest هي الإضافة `test`:
`.venv\Scripts\python.exe -m pip install -e ".[test]"`.

ثبّت حزمتك من مسارها المحلي. المفسّر نفسه يشغّل الفحص:

```text
.venv\Scripts\python.exe -m pip install --no-deps river
.venv\Scripts\python.exe -m kazsocial.testing river.network
.venv\Scripts\python.exe -m pip install --no-deps river-channel
.venv\Scripts\python.exe -m kazsocial.testing riverch.channel
```

نسخة القناة تستخدم بادئتها. لأمر العينة الذي يكتب `river-channel`،
المعرّف هو `riverch.channel` ومسار التثبيت هو `river-channel`.

سمّ الترحيلات `migrations/0001_name.sql` ثم `0002_name.sql` بالترتيب.
لا تغيّر ملفا طُبّق من قبل. أضف الملف التالي. `python -m kazsocial.testing`
يطبّق هذه الملفات على Postgres جديد يستمع على 127.0.0.1. بدء العملية
يشغّل ترتيب الترحيل نفسه بعد تثبيت الحزمة.

`PROFILES` في `profiles.py` يسجّل الملف. الملف هو `profiles/<id>.toml`.
طبّقه بـ `apply_profile` لجهة واحدة. ملف ثان يُرفض. الاستبدال يبدل كل خيار
وحدة وكل خيار. استخدم reset فقط للبدء من جديد.

أضف منصة بـ `add_module`. يجب أن يكون للجهة ملف مسبقا. النداء يشغّل الوحدة،
والخيارات التي يسميها ملفها، أو الخيارات التي تمررها، والإعدادات التي لم
تُضبط بعد. مرّر الملف الذي تشحنه الوحدة، أو اتركه عندما تشحن الوحدة ملفا
واحدا. ملف وحدة أخرى يُرفض. مدخل الأصل يبقى مطلوبا عندما يمدده الفرع،
حتى عندما تمرر الخيارات بنفسك. مرّر `query`. الخدمة تستدعيه بـ
`select kazsocial_tenant_settings_json(<معرّف الجهة>)::text`.
أرجع ذلك النص. الخدمة تقرأ إعدادات الجهة منه. لا تمرّر خريطة إعدادات. مفتاح مضبوط مسبقا يبقى،
بما في ذلك `governor.circuit.default` و `governor.public_approval`. هذان
يغطيان الشبكة الجديدة عندما يكونان مضبوطين مسبقا. النداء لا يوقف ولا يغيّر
خيارا اتخذته الجهة. خيار يذكره الملف في `options_off`، وليس للجهة صف له
بعد، يُخزَّن متوقفا بأصل `organisation`. إضافة لاحقة لا تشغله. لا تكتب
ملفا واحدا مجمّعا.

تُرفض الإضافة، ولا يُكتب شيء، عندما تغيّر إعدادا ضبطته الجهة، أو تشغّل خيارا
موقوفا، أو تخفف قاعدة، أو تترك مدخلا مطلوبا غير مضبوط، أو تسمي وحدة غير
مثبّتة. الرسالة بالإنجليزية والعربية وتقول ماذا تفعل. النداء نفسه مرة أخرى،
بالخيارات نفسها والإعدادات نفسها، لا يكتب شيئا ولا يرفض، حتى حين يسمي الملف
خيارا أوقفته الجهة. ذلك الخيار يبقى متوقفا، والخيارات المعادة لا تذكره.
الخدمة تقرأ `kazsocial_tenant_option_choices_json` لذلك. قاعدة البيانات تقرأ
`kazsocial_tenant_settings_json` مرة أخرى وترفض قيمة مختلفة. وترفض أيضا
اعتمادا ناقصا، ومدخلا مطلوبا تُرك، وخيارا يخص وحدة أخرى.

`remove_module` يوقف تلك الوحدة ويوقف الخيارات التي كانت مضاءة. لا يحذف صفوف
الجهة. `kept_floors` يبقى true، فتبقى قواعد الشبكة سارية على الصفوف التي
تبقى. خيار أوقفته الجهة يبقى متوقفا: `off_cause` له هو `organisation`.
خيار يوقفه هذا النداء هو `removal`، و `removed_with` يسمي الوحدة.
`add_module` لاحقا يشغّل الوحدة ويشغّل تلك الخيارات. لا يشغّل خيارا أوقفته
الجهة نفسها، بما في ذلك خيار أوقفته والوحدة غائبة. خيار أوقف قبل تسجيل
ذلك الأصل، على وحدة أزيلت، `off_cause` له هو `unresolved`.
الترقية تتركه متوقفا. `add_module` لا يشغله، والقيمة المعادة تسميه.
تشغيل ذلك الخيار وحده اختيار مقصود. إيقاف الوحدة بالطريقة
نفسها يبقيها متوقفة حتى reset. وحدة أوقفتها الجهة (`kept_floors` بقيمة false) لا تعود إلا
مع reset. وحدة تحتاج إليها وحدة مضاءة أخرى تبقى مضاءة.

شغّل اختبارات الحزمة نفسها بـ pytest الخاص بالبيئة. اكتشاف pytest في
المستودع يقرأ `tests` في جذر KazSocial، فشغّلها من الجذر ومرّر مسار الحزمة
(ومن داخل الحزمة مرّر `.`):
اكتشاف pytest في المستودع يقرأ `tests` في جذر KazSocial، لذلك مرّر مسار
الحزمة:

```text
.venv\Scripts\python.exe -m pytest river
.venv\Scripts\python.exe -m pytest river-channel
```

انشر عجلة من ذلك المجلد وثبّت العجلة، لا نسخة العمل، في بيئة نظيفة.
`--no-build-isolation` يستخدم خلفية البناء المثبّتة من قبل، فثبّتها أولا:
`setuptools>=68`، وهي التي يعلنها القالب. ابن القناة أيضا؛ توزيعها ومعرّفها مختلفان.

```text
.venv\Scripts\python.exe -m pip install "setuptools>=68"
.venv\Scripts\python.exe -m pip wheel --no-deps --no-build-isolation -w dist river
.venv\Scripts\python.exe -m pip wheel --no-deps --no-build-isolation -w dist river-channel
python -m venv .clean
.clean\Scripts\python.exe -m pip install -e .
.clean\Scripts\python.exe -m pip install --no-deps dist\kazsocial_river_network-0.1.0-py3-none-any.whl
.clean\Scripts\python.exe -m pip install --no-deps dist\kazsocial_river_channel-0.1.0-py3-none-any.whl
.clean\Scripts\python.exe -m kazsocial.testing river.network
.clean\Scripts\python.exe -m kazsocial.testing riverch.channel
```

يجب أن تحوي العجلة `module.toml` وملفات SQL وملفات التعريف. ثم شغّل
`python -m kazsocial.testing river.network` مرة أخرى.

اسم المدخل هو معرّف الوحدة. في قالب الشبكة هذا المعرّف `river.network`.
يجب أن يطابق `id` في `module.toml`.

**ما يحمله قالب الشبكة وهو عينة فقط.** كل سطر شيء واحد يُحذف مع ما يتبعه.
شغّل اختباراتك والفحص بعد كل حذف:

- `simulator.py` مع اختباراته `test_simulator.py`: لا يستورد المحاكي شيء آخر. وفي
  قالب القناة الزوج نفسه؛
- `http_call.py`: لا يستورده شيء، فاحذفه وحده؛
- `checks.py`: يستورد المحول `empty_secret_refused` و `outward_action`. أبقهما،
  أو أخرجهما من المحول أيضا. دوال `demo_` أمثلة الدليل ويجوز حذفها. لا يستورد
  الملفَّ أيُّ اختبار؛
- تنبيهات ملف التعريف: تحيل إلى `example.com` وتاريخ مختلق، وتقول
  `terms_read = false`. اكتب صفحة المنصة واليوم الذي قرأتها فيه؛
- `ports.py` (`PlacePort`) و `read_note` و `migrations/0001_notes.sql` والخيار
  `place.table.notes`: جدول مخزن خاص بك. الوحدة التي لا تخزن محتوى لا تحتاج
  شيئا منها؛
- `place.private_note` وخياره: لشبكة فيها رسائل خاصة فقط. والشبكة العلنية وحدها
  تزيله هنا وفي ترحيلها؛
- `fixtures.py`: القيم التي يستعملها الفحص، تعيد كتابتها.

`test_module.py` يختبر المحول وملف التعريف ولا يستورد شيئا من العينات
أعلاه.

### المعرّفات والبيان والأنواع

البيان هو `module.toml`. `layer` لشبكة أو لقناة موظفين هو 6. اطلب الوحدات التي تستورد منافذها، و`storage` عندما يشير ترحيل إلى `tenants`؛
`requires` هي تلك القائمة. قالب الشبكة يطلب `storage` و
`conversations` و `security`. قالب القناة يطلب `storage` و `channels` و
`security`.

`kinds.py` يحمل الصفوف التي تقرأها السجلات. هذه الكتلة هي العينة. وهي
تعمل:

```python runnable
def demo_kinds() -> None:
    """A network id is a dotted id under the module prefix."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.registry import Declaration

    networks = (Declaration("place.network", B("Place", "مكان")),)
    floors = (
        Declaration(
            "place.floor.one_rule",
            B("One rule", "قاعدة واحدة"),
            "A stated rule of this network.",
        ),
    )
    assert networks[0].id == "place.network"
    assert floors[0].id.startswith("place.")


if __name__ == "guide_example":
    demo_kinds()
```

الملف يعلن أيضا `INTERACTION_KINDS` و `ACTION_KINDS` و `PUBLIC_ACTIONS` و
`HELD`. يجوز أن يجلس معرّف واحد في أكثر من سجل من هذه، وفي `OPTIONS`. لا
يجوز إعلانه مرتين في السجل نفسه. معرّف الإجراء العلني هو أيضا نوع إجراء.
المعرّف الموقوف قد يكون أيضا خيارا. لا تضعه تحت `options_on`. نوع التفاعل
ليس نوع إجراء: ما وصل ليس الإجراء الذي يرسل. يرفض الفحص إجراء علنيا ليس
نوع إجراء، ومعرّفا هو نوع تفاعل ونوع إجراء معا.

`PRIVATE_ACTIONS` بالشكل نفسه الذي لـ `PUBLIC_ACTIONS`، للإجراء الذي يذهب
إلى شخص واحد. لكل إجراء ظهور واحد بالضبط: الإجراء الذي يجوز لتدفق أن يسميه
(في `FLOW_ACTIONS` و `ACTION_KINDS`) يكون في `PUBLIC_ACTIONS` أو في
`PRIVATE_ACTIONS`، ولا يكون في الاثنين، والفحص يرفضه غير ذلك. والإجراء الذي
لا ظهور له يُرفض حين يُطلب إرساله. و `conversations.send_private` معلن خاصا
من قبل: الوحدة التي تربطه في `ACTION_METHODS` لا تعلن شيئا آخر. أما إجراؤها
الخاص بها، مثل `place.whisper`، فيوضع في `ACTION_KINDS` و `PRIVATE_ACTIONS`
و `ACTION_METHODS`.

### الخيارات والإعدادات والمنافذ

`options.py` هو `Option` واحد لكل قدرة. العنوان `Bilingual`. الرابط هو
`py:<module>:<Class>` أو `py:<module>:<name>` أو `table:<name>`. رابط
الصنف يجب أن يكون مسار الصنف الحقيقي.

`settings.py` يعلن حدا أقصى لا يرفعه ملف التعريف. إعداد العينة هو
`place.contact.email`: بلا حد أقصى، لأن المنصة لا تذكر حدا، و `value_type`
هو `email`. إذا لم تذكر
المنصة حدا أقصى، لا تعلن إعدادا لذلك. لا تخترع رقما. الملف لا يستطيع رفع
حد لم تعلنه، ولا يُعطى رقما اخترعته.

السر مرجع خزنة، وليس إعدادا. النص العادي الذي تكتبه المنظمة، مثل عنوان
اتصال مراقب، إعداد للمنظمة. أعلنه في `settings.py` بلا حد أقصى وبلا حد
أدنى. ضع معرّفه في `inputs` في الملف. التثبيت يرفض حتى تقدّمه المنظمة.
القاعدة تطلب هذا النص بإرجاع `allowed` بقيمة false عندما تكون القيمة
المخزّنة فارغة. القراءة الناقصة الرفض نفسه.

`ports.py` يحمل السجلات وأي منفذ يخصك وحدك. النشر والرد والرسالة الخاصة
والحذف تبقى على `NetworkPort`. الإعجاب والمتابعة وأي إجراء خارج آخر ليست
طرقا جديدة على ذلك المنفذ. أعلن المعرّف في `ACTION_KINDS`. أعلنه في
`PUBLIC_ACTIONS` عندما يراه الجمهور، وفي `HELD` عندما يجب أن يبقى متوقفا.
نفّذه كما تنفّذ النشر: KazSocial يصدر الإذن ويسجّل النداء في الدفتر، وإجراءك
يستخدم `HttpClientPort`. إعلان المعرّف لا يضيف طريقة. يشغّله وقت التشغيل
فقط عندما تسمي خريطة الإجراءات طريقة المنفذ.

```python runnable
def demo_like() -> None:
    """Like is an action id. It is not a new method on NetworkPort."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.registry import Declaration

    like = Declaration("place.like", B("Like", "إعجاب"))
    assert like.id != "place.publish"
    assert "." in like.id


if __name__ == "guide_example":
    demo_like()
```

طرق `NetworkPort` بأسماء معاملاتها:

```text
capabilities(ctx, account_id)
floors(ctx)
check(ctx, proposed)
start_connect(ctx, workspace_id, redirect_uri)
finish_connect(ctx, state, code)
connect_with_keys(ctx, workspace_id, keys)
renew_token(ctx, account_id, token)
disconnect(ctx, account_id)
verify_webhook(headers, body)
accept_challenge(query)
receive(headers, body)
fetch_new(ctx, account_id, cursor)
conversation(ctx, account_id, external_id)
publish(ctx, permit, account_id, content)
reply(ctx, permit, account_id, in_reply_to_external_id, content)
send_private(ctx, permit, account_id, conversation_external_id, content)
delete(ctx, permit, account_id, external_id)
reconcile(ctx, account_id, effect_id)
lookup_person(ctx, account_id, external_user_id)
deletions(ctx, account_id, since)
```

أنواعها في كتلة الطرق في القسم 5. `ReceivedInteraction` هو ما يرجعه الإدخال،
و`OutgoingContent` ما يُعطاه الإرسال، و`ConnectedAccount` ما تحفظه:

`ReceivedInteraction`

<!-- contract:received -->
| الحقل | النوع | الافتراضي |
|---|---|---|
| `network` | `NetworkId` | `-` |
| `external_account_id` | `str` | `-` |
| `kind` | `str` | `-` |
| `external_id` | `str` | `-` |
| `external_user_id` | `str` | `-` |
| `occurred_at` | `datetime` | `-` |
| `visibility` | `Visibility` | `-` |
| `text` | `str` | `''` |
| `handle` | `str` | `''` |
| `display_name` | `str` | `''` |
| `language` | `str \| None` | `None` |
| `conversation_external_id` | `str \| None` | `None` |
| `in_reply_to_external_id` | `str \| None` | `None` |
| `reply_window_ends_at` | `datetime \| None` | `None` |
| `reply_token` | `str` | `''` |
| `reply_token_expires_at` | `datetime \| None` | `None` |
| `edited_at` | `datetime \| None` | `None` |
| `edit_external_id` | `str \| None` | `None` |
| `unreadable` | `bool` | `False` |
| `has_attachment` | `bool` | `False` |
| `withdrawals_only` | `bool` | `False` |
| `automated` | `bool` | `False` |
<!-- /contract:received -->

`OutgoingContent`

<!-- contract:outgoing -->
| الحقل | النوع | الافتراضي |
|---|---|---|
| `text` | `str` | `-` |
| `language` | `str` | `-` |
| `media` | `tuple[UUID, ...]` | `()` |
| `template_id` | `MessageTemplateId \| None` | `None` |
| `extras` | `Mapping[str, Any]` | `dict()` |
| `reply_token` | `ReplyToken` | `ReplyToken()` |
<!-- /contract:outgoing -->

`ConnectedAccount`

<!-- contract:account -->
| الحقل | النوع | الافتراضي |
|---|---|---|
| `id` | `ConnectedAccountId` | `-` |
| `workspace_id` | `WorkspaceId` | `-` |
| `network` | `NetworkId` | `-` |
| `external_id` | `str` | `-` |
| `handle` | `str` | `-` |
| `status` | `AccountStatus` | `-` |
| `connected_at` | `datetime` | `-` |
| `display_name` | `str` | `''` |
| `reply_window` | `ReplyWindow` | `ReplyWindow.UNKNOWN` |
| `webhook_secret_ref` | `UUID \| None` | `None` |
| `webhook_challenge_ref` | `UUID \| None` | `None` |
| `address_shared` | `bool` | `False` |
| `first_connection_id` | `ConnectedAccountId \| None` | `None` |
| `closed` | `bool` | `False` |
<!-- /contract:account -->

حقول `OutboundRequest`: method و url و headers و body و timeout_s و
max_bytes و allow_http و allow_private و local_only و
follow_checked_redirects و client_certificate و delivers_nothing. `headers` و `body`
والحقول بعد `body` لها قيم أصلية. `body` أصله `None`. الصنف في
[src/kazsocial/modules/security/ports.py](../src/kazsocial/modules/security/ports.py).
`NetworkPort` في
[src/kazsocial/modules/conversations/ports.py](../src/kazsocial/modules/conversations/ports.py).

`timeout_s` مهلة واحدة للتبادل كله، بما فيه التحويلات وجسم الرد. التحويل إلى
أصل آخر لا يحمل اعتمادا ولا كعكة ولا ترويسة خاصة، ويُرفض 307 أو 308 يحمل
جسما إلى أصل آخر. السجل لا يظهر استعلاما ولا بيانات مستخدم.

جدولك الذي يحفظ كلام شخص، أو نصا مصنوعا منه، يمحوه عند الحذف وانتهاء المدة
وإيقاف الرسائل. حذف الشبكة هو `conv_network_deletions`. والأسباب الأخرى تضع
`conv_interactions.source_erased_at` و `conv_drafts.source_erased_at`: استعمل
مشغّلا على `update of` لذلك العمود.
ما دام تحفّظ قانوني ساريا، يُرفض حذف صف شخص أو تفاعل. وبعد رفعه، يحدّث تشغيل
انتهاء المدة التالي `derived_swept_releases`: امحُ مرة أخرى على ذلك العمود أيضا.

حقول `FloorVerdict`: floor_id و allowed و reason و needs_person و check.

حقول `ProposedAction`: action و account_id و interaction_id و person_id و text و draft_id و draft_version و subject_id.

حقول `NetworkCapabilities`: network و public_replies و private_messages و
edits و deletes و polls و quotes و public_posts و reply_window و
approved_templates و max_text_length و media_kinds و extras.

`text_length(ctx, text)` هو طول النص بوحدات `max_text_length` نفسها. طريقة
المنفذ نفسها تعد وحدات UTF-16، وهكذا يعد مكتب الاعتماد حين لا تضبط المنصة
شيئا. لا تقارن مسودة بـ `max_text_length` إلا عبر `text_length`. منصة يختلف
عدّها، كالطول المرجّح لدى X، تتجاوز الطريقة وتضبط `max_text_length` بتلك
الوحدات.

`reply_window` في `NetworkCapabilities` له ثلاث قيم. `True`: للمنصة نافذة
رد. `False`: صفحة المنصة نفسها تذكر أنه لا نافذة. `None`، وهي الأصل: لم
يُذكر. `False` الصريحة وحدها تعني لا نافذة؛ ومع `None` أو `True` لا يرسل
حسابٌ نافذتُه `unknown` إرسالا حرا. نافذة الحساب نفسه أمر آخر: اضبط
`ConnectedAccount.reply_window` في `finish_connect`؛ وأصلها `unknown`.
`unknown` يرفض إرسالا حرا. `none` يعني أن لا نافذة تسري على الحساب. `timed` يعني أن
النهاية الفارغة نافذة مغلقة.

`reconcile` يرجع `EffectResult` عندما يُوصَّل. الحقول: outcome و
effect_id و external_id و detail. `outcome` هو `done` أو `refused` أو
`unknown`. حتى يوجد النداء، الطريقة ترفع `NotWired`، ككل طريقة تنادي
المنصة.

ينادي العامل `reconcile` لكل إرسال بلا جواب: بعد إرسال رفع استثناءً، أو بعد
60 ثانية من موت عامل أثناء الإرسال. يسأل ثماني مرات على الأكثر، وينتظر أطول
في كل مرة (30 ثانية تتضاعف حتى ساعة)، ولكل نداء حد 30 ثانية ولا معاملة
قاعدة بيانات مفتوحة. لذلك `reconcile` يقرأ فقط: لا يرسل أبدا. أجب بـ
`refused` فقط عندما تُظهر المنصة أن الإرسال لم يحدث، وبـ `unknown` عندما لا
تستطيع الجزم. بعد النداء الأخير يصبح التشغيل `unknown`، ويُبلَّغ الموظفون
بالحدث `flows.run_unknown`، ولا يُرسل شيء مرة أخرى.

**لا تُعد الإرسال بنفسك أبدا،** ولو جعل مفتاحُ منع التكرار في المنصة الإعادةَ
آمنة: لا لاحقا، ولا مرة ثانية داخل النداء نفسه. الطلب الثاني يخرج دون أن يُسأل
من جديد مفتاح الإيقاف ولا الاعتماد ولا طلب الشخص إيقاف الرسائل، وأمان المفتاح
وعد من المنصة لا يستطيع KazSocial التحقق منه. أرجع `UNKNOWN` ودع `reconcile`
يعرف ما جرى.

لا يُعطى `reconcile` المحادثة. صرّح
`runtime_needs = {"journal": ("get",)}` وناد
`await self.config["journal"].get(ctx, effect_id)`: يرجع السجل أدناه أو `None`.
`target` هو معرّف الحساب، ولا حقل يسمي المحادثة. وإن كانت المنصة لا تُسأل إلا
عن محادثة بعينها فدوّنها قبل الإرسال: جدول خاص بك فيه `id uuid` (هو
`effect_id`) و `external_id text` (معرّف المحادثة). إثبات الحذف يقرأ كليهما
معرّفين.

<!-- contract:journal-record -->
| الحقل | النوع | الافتراضي |
|---|---|---|
| `id` | `EffectId` | `-` |
| `kind` | `str` | `-` |
| `target` | `str` | `-` |
| `status` | `EffectStatus` | `-` |
| `idempotency_key` | `str` | `-` |
| `attempt` | `int` | `-` |
| `created_at` | `datetime` | `-` |
| `finished_at` | `datetime \| None` | `None` |
| `external_id` | `str \| None` | `None` |
| `detail` | `str` | `''` |
| `started_at` | `datetime \| None` | `None` |
<!-- /contract:journal-record -->

السطر الأول في توثيق السجل يسمي الجدول بعلامتي backtick على كل جانب، كما
في امتداد الشفرة في Markdown. كل حقل عمود.

### المحوّل والسر وHTTP

يرث المحوّل `Adapter` والمنفذ. يُبنى بلا وسائط لازمة. الطريقة التي تنادي
المنصة ترفع `NotWired` لمعرّف `option_id`، حتى عندما يناديها الفحص بوسائط
واقعية. `floors` و `check` و `capabilities` قرارات خالصة. ترجع قيما. يقبل
الفحص هذه القيم ويرفض شكلا خاطئا. ما زال يرفض طريقة منصة ترجع بدل أن ترفع
`NotWired`.

سر الويب هوك الفارغ يُرفض. الرأس الناقص لا يساوي سرا فارغا:

```python runnable
def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is empty or blank."""
    return not bool(secret and secret.strip())


def header_absent(headers: dict[str, str], name: str) -> bool:
    """True when the header is not in the request. An empty value is present."""
    return name not in headers


def demo_secret() -> None:
    """An empty secret is refused. A missing header is not an empty secret."""
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False
    assert header_absent({}, "x-place-secret") is True
    assert header_absent({"x-place-secret": ""}, "x-place-secret") is False


if __name__ == "guide_example":
    demo_secret()
```

طريق واحد يقرأ سرا. حلّل `secret://<uuid>`، ثم ناد
`SecretStorePort.resolve(ctx, ref)`. يرجع ذلك `SecretValue`. ناد
`reveal` على تلك القيمة، ومرّر النص مباشرة إلى الفحص الذي يحتاجه. لا تناد
`reveal` على المخزن. مكتب الاعتماد يستخدم هذا الطريق. مرجع ليس
`secret://<uuid>` لا يغيّر شيئا.

```python runnable
def demo_resolve() -> None:
    """Resolve a vault reference. The store method is resolve, not reveal."""
    from kazsocial.modules.security.ports import SecretRef, SecretValue, parse_secret_uri

    ref = parse_secret_uri("secret://00000000-0000-7000-8000-0000000000aa")
    assert isinstance(ref, SecretRef)
    assert ref.uri() == "secret://00000000-0000-7000-8000-0000000000aa"
    value = SecretValue("s3cret")
    assert value.reveal() == "s3cret"
    assert "s3cret" not in repr(value)


if __name__ == "guide_example":
    demo_resolve()
```

**توجيه الجهة قبل الويب هوك.** يصل الويب هوك قبل معرفة أي جهة. يقرأ
الموجّه المفتاح من الطلب (جزء المسار المجزّأ، ومعرّف تطبيق المحادثة)
وينادي `TenantRoutesPort.resolve(kind, key)` على `PostgresTenantRoutes`.
ثم يبني `Context` من الجهة التي يسميها النداء. المفتاح غير المعروف يُرفض،
ولا يُخمَّن. على `tenant_routes` أمن صفوف مفروض: الجهة تقرأ توجيهاتها
وحدها وتغيرها وحدها. `resolve` عليها `@tenantless`: تعمل عبر معاملة المنفذ
بلا جهة وتنادي `kazsocial_route_tenant`، التي تجيب عن مفتاح واحد بمعرّف
جهته النشطة ولا تسرد شيئا. `add` يرفض مفتاحا موجها إلى جهة أخرى دون أن
يسميها. الجهة التي يوجَّه إليها المفتاح وحدها تحذفه.


الرأس الناقص ليس سرا فارغا. قالب الشبكة يرجع false عندما يغيب رأسه،
وعندما تكون القيمة فارغة أو فراغا. قالب القناة يستلم السر
وسيطة ولا يبحث عن رأس. إذا لم يكن للمنصة ويب هوك وارد، قل ذلك. أبق
`verify_webhook` يرفض سرا فارغا، ولا تخترع اسم رأس لا
تستخدمه المنصة. عندما لا توجد مصافحة، `accept_challenge` يرجع `None`.

الطريقة النقية تجيب؛ لا ترفع `NotWired` أبدا. كل واحدة ترجع القيمة المغلقة
عندما لا يكون لدى المنصة ما تقوله:

| الطريقة النقية | الجواب المغلق |
|---|---|
| `verify_webhook` | `False` لتوقيع ناقص، أو توقيع خاطئ، أو طابع زمني قديم، أو جسم ليس نصا. |
| `handshake`، `accept_challenge` | `None` عندما لا يكون الطلب مصافحة، أو لا تكون للمنصة مصافحة. |
| `parse_webhook`، `receive` | `()` عندما لا يوجد ما يُقرأ، ومنه جسم بشكل غير متوقع. الحقل من نوع خاطئ لا يعطي رسالة. |
| `floors`، `check` | قيمة لكل معرّف قاعدة معلن؛ وصف فارغ فقط عندما تكون `FLOORS` فارغة. |
| `capabilities` | `NetworkCapabilities` لهذه الشبكة. |

كل طريقة تنادي المنصة ترفع `NotWired` حتى تُوصَّل، بمعرّف `option_id` للمحوّل.

المنصة التي لا تنادي عنوانا لديك تُستطلع (`fetch_new`)، أو تسلّم على اتصال تمسكه
مفتوحا (`stream`، أدناه). سجّل الإدخال كـ `INTAKE` في `kinds.py`، أحد `polling` أو
`stream` أو `webhook`. يقرأ الفحص هذا الاسم. `capabilities` يكرره في `extras` تحت
`intake`. لا تخترع واجهة دردشة. الرسالة الخاصة، عندما تكون للمنصة واحدة،
نوع تفاعل خاص ومعرّف إجراء منفصل لإرسالها.

ما يفعله وقت التشغيل بكل إدخال:

| `INTAKE` | ما يفعله وقت التشغيل |
|---|---|
| `polling` | `poll` ينادي `fetch_new` بالمؤشر المخزّن. |
| `webhook` | `webhook` ينادي `verify_webhook` ثم `receive`. |
| `stream` | يمسك العامل `open_stream` لكل حساب متصل. |

**الاستطلاع يعمل وحده.** `runtime.start()` ينادي `poll` لكل حساب متصل في شبكة
مستطلعة، في كل جهة يخدمها العامل. والفترة بين استطلاعين لحساب هي
`RuntimeNeeds.poll_s` (`runtime.poll.interval_s`، ستون ثانية، ولا تقل عن عشر).
وإن احتاجت منصتك أطول منها فأعلنه على المحوّل: `POLL_INTERVAL_S = 900`، ويؤخذ
الأطول منهما. وهو عدد ثوان من 0 إلى 86400: فحص الوحدة وبدء التشغيل يرفضان
غير ذلك. ولا يُستطلع حساب مرتين معا، ولو من عاملين، ويبقى موعده التالي بعد
إعادة التشغيل. ويُحفظ الموعد التالي قبل أن تُسأل منصتك، فلا يجعلها عامل توقف
تُسأل أبكر منه. وما يعمله `fetch_new` في القاعدة عبر `config["database"]` يدخل
في حد المستطلع، وهو ثلث مجمع الاتصالات، ولا تكتب له شيئا. ولا تترك معاملة
مفتوحة وأنت تسأل المنصة. ولكل استطلاع مهلة ستين ثانية: دع `asyncio.CancelledError` يمر.
والفشل يضاعف الانتظار، إلى ساعة على الأكثر. وارفع `RefusedBeforeEffect` مع
`not_before` حين تقول المنصة متى تعود؛ ويُحترم إلى أربع وعشرين ساعة. والتيار لا
يُستطلع.

**اتصال يبقى مفتوحا** (بوابة أو وضع المقبس). اضبط `INTAKE = "stream"` للشبكة، أو
`STREAMS = True` على صنف قناة الموظفين، واكتب `open_stream`؛ ويأخذ في القناة
الاتصال مكان `account_id`، ويعيد عناصر `IncomingMessage`.

```text
async def open_stream(self, ctx, account_id, cursor):
    token = ...                    # your reference, from the vault
    socket = await self.config["http"].socket(ctx, OutboundRequest(method="GET", url=URL))
    try:
        await socket.send(hello(token, resume_from=cursor))
        while True:
            said = await socket.receive()      # None: the platform closed
            if said is None:
                return
            event = json.loads(said)
            yield StreamEvent(items=self.read(event), cursor=event["seq"])
            await socket.send(acknowledge(event))    # runs after it is stored
    finally:
        await socket.close()
```

و `StreamEvent` في `kazsocial.modules.conversations.ports`. تخزن النواة العناصر،
والمؤشر معها في الكتابة نفسها، قبل أن يمضي مولدك، فأقر الاستلام بعد `yield`. ورسالة
المحادثة يُعمل بها أولا ثم يحفظ مؤشرها. والرسالة نفسها مرتين رسالة واحدة بمعرفها
`external_id`. ويمسك عامل واحد الاتصال الواحد بمطالبة يجددها، ولا يمسكه اثنان. وحين
ينتهي أو يرفع خطأ تعيد النواة الاتصال من آخر مؤشر، وتطيل الانتظار بعد كل فشل سريع
حتى خمس دقائق. أعد `StreamEvent` فارغا لكل نبضة تجيبها المنصة: بعد `STREAM_IDLE_S`
(120) ثانية من الصمت يترك الاتصال. وأرسل نبضاتك من مهمة تنهيها في `finally`. وارفع
`CredentialsRefused` لطلب دخول جديد. ويغلقه خلال 15 ثانية حساب مغلق أو مسحوب
الموافقة، ووحدة موقفة، ومؤسسة معلقة، وإيقاف التشغيل؛ ولا يغلقه مفتاح الإيقاف كما لا
يوقف الاستطلاع: الاستقبال لا يرسل شيئا يراه أحد.

و `socket` يأخذ `wss://` (و `ws://` يحتاج `allow_http`)، ويفحص العنوان ويثبته كأي
طلب، ولا يتبع تحويلا، ويبقي أسرار العنوان خارج السجلات. و `timeout_s` يحد الفتح و
`max_bytes` الرسالة الواحدة، و `socket.close_code` سبب المنصة. ولا وسيط خروج، كما
في الطلبات. والمنصة التي اتصالها ليس WebSocket تبقي عميلها في محول الوحدة، مع سطرها
في `SDK_HOMES`.

وللفحص يعطي `fixtures.py` `STREAM = {"frames": [...], "external_ids": [...]}`:
إطارات مختلقة لاتصال واحد. يشغلها ثم يقطع الاتصال ويعيده من آخر مؤشر لك.

**ما يجوز للإدخال أن يكتبه.** لا يرسل `fetch_new` كتابة إلى المنصة إلا حين
لا يستقبل الحساب شيئا من دونها ولا يراها أي شخص، مثل تسجيل اشتراك أو الإقرار
باستلام ما سُلّم. ولا يرسل أبدا شيئا يراه شخص، ولا ما يغيّر من هو في محادثة.
قبول الدعوة يراه أعضاؤها: لا تفعله من `fetch_new`. يقبلها شخص في تطبيق المنصة
نفسه. والسبب: لا ينادي KazSocial `fetch_new` إلا لحساب متصل وحدته وخياره
مشغّلان، لكن مفتاح الإيقاف لا يمنع الاستطلاع، والكتابة من الإدخال لا تمر
بسجل الأثر ولا بالمفتاح، ووحدتك لا تستطيع قراءة المفتاح. و`receive` لا يكتب
شيئا.

**ما ترجعه.** ما هو موجه للحساب فقط: ما يسميه أو يرد عليه أو يُكتب له، مع الحذف
والحظر وطلبات التوقف. في محادثة جماعية أو قناة اترك كل رسالة سواها: ما ترجعه يُخزَّن.
واترك ما كتبه الحساب نفسه؛ فالنواة لا تجيبه، وتحفظه رسالة شخص. ولا تُعطى المسودة
المنشور الذي يتدلى تحته التعليق: لا حقل له، والنواة لا تنادي `conversation`.
والمؤشر ملكك وقد يكون أي نص، كموضع لكل منشور من منشوراتك بصيغة JSON.

**الاستطلاع الأول، ومؤشر ترفضه المنصة.** كل ما ترجعه يُخزَّن ويُسلَّم للتدفقات
مهما كان قديما، لكن ما تؤرخه المنصة قبل أول وصل للحساب في هذه الجهة لا يُسلَّم
للتدفقات. ففي الاستطلاع الأول (`cursor` هو `None`) أرجع كل ما وصل منذ وُصل الحساب، أو خذ المؤشر حين تصله
واقرأ منه. ولا تُرجع أبدا المؤشر الذي معناه «من الآن» وحده: يضيع ما وصل بين
الوصل وأول استطلاع، ومنه طلب الإيقاف. ويجب ألا يكون المؤشر الذي ترجعه `None`،
وإلا كان الاستطلاع التالي أول استطلاع أيضا (وحدها المنصة التي تحفظ موضعك
بنفسها، وتسلم كل رسالة مرة واحدة، لا تحتاج مؤشرا). والنواة تحفظ ما هو أقدم من
الوصل بلا عمل، فلا حاجة إلى تصفيته، ويبقى ما فيه من سحب محترما. والاستطلاع الذي
يرفع استثناء يبقي المؤشر القديم، فالمؤشر الذي ترفضه المنصة يفشل إلى الأبد: التقط ذلك الرفض وحده وابدأ من جديد.
فإن كانت المنصة تسرد من وقت أو من معرّف رسالة فاقرأ من آخر ما وصلك (الرسالة
المخزنة لا تُخزَّن ولا يُرد عليها مرتين). وإلا فافعل كما في الاستطلاع الأول:
ما وصل بينهما ضائع، فسجّل تحذيرا بلا محتوى.

**الإدخال خطوة بخطوة.** `Host.poll` (أو `Host.webhook`) هو الطريق الواحد
من حدث المنصة إلى تشغيل تدفق:

1. `fetch_new(ctx, account_id, cursor)` (الاستطلاع)، أو `verify_webhook` ثم
   `receive(headers, body)` (ويب هوك)، يرجع عناصر `ReceivedInteraction`.
2. كل عنصر يُفحص: شبكته شبكة الحساب، ونوعه نوع تفاعل مثبّت، ورؤيته من نوع
   المنفذ نفسه. دفعة تسمي حسابا آخر أو شبكة أخرى تُرفض، ولا تُخزَّن نصفها.
3. يُلاحَظ الشخص بـ `observe_person`. الإدخال لا يكتب وسما ولا تقييدا ولا
   مجموعة. والاستثناء الوحيد كلمة إيقاف في رسالة خاصة (أدناه).
4. يُخزَّن التفاعل ومحادثته: محادثة واحدة لكل حساب ومعرّف خارجي.
5. `advance_intake` يخزّن التفاعلات وصف عمل معلّقا لكل منها والمؤشر الجديد
   في معاملة واحدة. المؤشر المثبّت لا يتخطى عملا غير منته: فشل نموذج يحرر
   ذلك الصف ويستمر بقية الدفعة.
6. كل صف معلّق يشغّل أول تدفق مطابق، بترتيب الأولوية في المخزن. والتدفق يصوغ
   ويسأل الحاكم ويرسل الإجراء عبر دفتر الآثار.

**المغلق ليس كالمجهول.** يعود `Host.webhook` حين تُخزَّن الدفعة، أو حين تُرفض
نهائيا: توقيع لا يصح، أو حساب غير متصل، أو وحدة أو خيار متوقف. وحين يتعذر
عليه أن يعرف، كعطل في قاعدة البيانات أثناء قراءة الحساب أو الملف أو المؤشر، أو
أثناء التخزين، يرفع استثناء. فيجيب المسار بخطأ يقبل الإعادة (HTTP 503)، لا
بالنجاح أبدا ولا برفض دائم، لتعيد المنصة تسليم الحدث. وكذلك `verify_webhook`
أو `receive` الذي لا يستطيع الإتمام يرفع استثناء، ولا يرجع `False` أو `()` بسبب
عطل. ويرفع `Host.poll` بالطريقة نفسها ويبقي المؤشر. والرسالة المخزنة التي تتعذر
قراءة حسابها تحتفظ بنصها: يعود الحجز مع انتظار متزايد.

**لكل عنصر مهلة.** يمنح وقت التشغيل الرسالة المخزنة الواحدة، ومرور أعمال
الإتمام الواحد، 300 ثانية. وبعدها يلغي المهمة ويعود الحجز لإعادة المحاولة. دالة
المحوّل تترك `asyncio.CancelledError` يمر ولا تلتقطه لتستمر. والإرسال المقطوع لا
يُعاد: يبقى أثره `running` أو `unknown` في الدفتر، وتُعرف نتيجته عبر `reconcile`.

**عنصر واحد معيب لا يوقف الحساب.** يحذف المخزن محرف NUL من كل نص مستلم. والمعرّف
الظاهر أو الاسم أو اللغة الذي لا يمكن حفظه يُصلَح. أما العنصر الذي يزيد نصه على
200000 محرف أو فيه محرف بديل مفرد، أو الذي يزيد معرّفه على 1024 بايتا أو فيه
مثل ذلك، أو الذي وقته مفقود أو لا يُقرأ، فيُسجَّل دون نصه ويوسم عمله `failed`،
وتمضي بقية الدفعة والمؤشر. ولا تزال الدفعة التي تسمي حسابا أو شبكة أخرى، أو
نوعا غير مسجل، أو ظهورا ليس من نوع المنفذ، تُرفض كلها. ومع ذلك تُحترم كلمات الإيقاف
والتعديلات وعمليات الحذف التي تخص هذا الحساب فيها. أما عنوان خطاف الويب
(`receive_webhook`) فيُسقط ذلك العنصر وحده، ويحصيه في `reply.dropped`، ويُبقي الباقي.

وقت التشغيل هو الذي يبني Host؛ وحدتك لا تبنيه. المحوّل الذي يستخدمه وقت
التشغيل هو ما يرجه السجل لشبكة الحساب.

**الأحداث.** المتابعة والحظر والحذف ليست رسائل. أعلن كل نوع منها في محوّل
المنصة: `EVENT_EFFECTS = {"yours.block": EventEffect.BLOCKS}` بإحدى القيم
`NOTHING` أو `BLOCKS` أو `UNBLOCKS` أو `DELETES` أو `DELIVERY_FAILED`، وأبلغ عنه من `receive` أو
`fetch_new` في صورة `ReceivedInteraction` من ذلك النوع. لا يُخزَّن الحدث رسالة
ولا يبدأ مسودة. في الحذف يكون `external_id` معرّف الرسالة المحذوفة.
و`occurred_at` هو وقت المنصة: الأحدث من الحظر أو إلغائه هو النافذ. ضع في
`UNBLOCKING_KINDS` أنواع الرسائل التي تدل على أن الشخص لم يعد يحظرك. ويرفض فحص
الوحدة نوعا في `EVENT_EFFECTS` ليس تحت بادئتك أو هو أيضا نوع تفاعل، وقيمة ليست
`EventEffect`، وعنصرا في `UNBLOCKING_KINDS` ليس نوع تفاعل معلنا، لك أو مشتركا.

**من رحل.** `BLOCKS` يوقف أيضا ردا ينتظر: يُقرأ الشخص من جديد قبل الإرسال،
فالاعتماد بعده لا يرسل شيئا وينتهي التشغيل مرفوضا
(`conversations.person.blocked`). و`UNBLOCKS` يرفعه. استعمله لشخص تقول المنصة
إنه لم يعد يمكن الكتابة إليه. وحين لا تبلّغ المنصة أن حسابا عُطّل أو حُذف فلا
تبلّغ شيئا: لا تخمّن `DELETES_PERSON` من الصمت ولا من إرسال فاشل، فهو يمحو.

**تسليم تعذّر بعد قبول الإرسال.** تقبل بعض المنصات الإرسال ثم تبلّغ لاحقا أنه لم
يُسلَّم. أعلن نوعا قيمته `EventEffect.DELIVERY_FAILED` وأبلغ عنه من `receive` أو
`fetch_new`: ‏`external_id` هو المعرّف الذي أعاده إرسالك، و`text` هو سبب المنصة.
تجد النواة المنشور بالحساب وذلك المعرّف، وتعلّمه `failed` بالسبب (مقصوصا إلى 500
محرف)، وتخبر الموظفين بحدث `flows.run_refused`. ولا تعيد الإرسال أبدا. ويبقى سجل
الأثر `done` لأن المنصة قبلت الإرسال فعلا. والبلاغ المكرر لا يغيّر شيئا. والبلاغ
الذي يصل قبل أن يحمل المنشور معرّفه يُحفظ حتى 30 يوما ويُطبَّق عند كتابة المعرّف.
والبلاغ عن معرّف لم ننشره لا يغيّر شيئا.

**حذف منشورنا.** حدث `DELETES` الذي `external_id` فيه هو معرّف أحد منشورات
الحساب يعلّم ذلك المنشور `deleted` أيضا.

**شخص محذوف.** قد تبلّغ المنصة أن حساب الشخص نفسه قد زال، لا رسالة واحدة. أعلن
نوعا قيمته `EventEffect.DELETES_PERSON` وأبلغ عنه والشخص في `external_user_id`.
تمحو النواة ما تحفظه عن ذلك الشخص في هذا الحساب: كلمات كل رسالة والمسودات المشتقة
منها، والردود المنتظرة، ورموز الرد، والمعرّف والاسم وسجل المعرّفات. ولا يُرسل شيء
كان ينتظره. والرسالة المؤرخة قبل البلاغ أو في وقته لا تحفظ كلمة ولو وصلت بعده.
وأي رسالة لاحقة هي من شخص جديد، بلا وسم ولا ذاكرة من القديم. ويبقى الحظر:
يظل الشخص الجديد محظورا حتى يأتي رفع حظر أحدث. ويبقى طلب الإيقاف:
يُحتفظ بسطر من طلبه، بمعرّفه في الشبكة ودون اسم، فلا يُرد عليه، ولا يأخذ اسما
بعدها. ولا يكتب اسما ولا معرّفا أي بلاغ مؤرخ قبل الحذف أو في وقته، أو بلا وقت.
ويُحترم البلاغ والحساب أو الوحدة متوقفان.

**كلمات الإيقاف.** في كل شبكة فيها رسائل خاصة تسجّل النواة طلب الإيقاف. تعلّم
الرسالة الخاصة مرسلها `never_reply`، في المعاملة نفسها التي تخزنها وقبل صياغة أي
شيء، عندما تطلب وقف الرسائل. تكفي `unsubscribe` وكلمات الجهة في أول الرسالة. وكذلك `stop` و`توقف`
و`إيقاف` و`ايقاف` حين تنتهي الرسالة بالكلمة، أو تليها علامة ترقيم أو شرطة أو سطر
جديد («توقف، لا أريد هذا»، "stop, I don't want this")، أو يليها ما لا يكون إلا عن
التواصل مع الشخص («توقف عن مراسلتي»، "stop contacting me"). ويجوز أن تسبقها
مجاملة. أما «توقف الجهاز» و"stop by tomorrow" فلا تُحتسب. وبقية الكلمات من الكلام
المعتاد أيضا («إلغاء الطلب من فضلك»)، فلا تُحتسب إلا حين لا تقول الرسالة شيئا غيرها:
يجوز أن يصحبها ترقيم أو مجاملة قصيرة («من فضلك»، «شكرا»، "please") أو كلمات تسمّي
الرسائل. ولا تخفي الكلمةَ شرطةٌ مائلة أو علامة قبلها (`/stop`، `/stop@some_bot`).
وعند الشك تُعد الرسالة طلب إيقاف. وما يوشك المحوّل أن يرسله يرفضه `is_opt_out` الأشد،
الذي يحتسب أي كلمة منها في أول النص.
وتُقارَن الكلمات بـ `kazsocial.kernel.text.fold`. لا يفعل محوّلك شيئا: أبلغ عن
الرسالة كما وصلت، ولا تبلّغ عن طلب الإيقاف على أنه حظر. وتضيف الجهة كلماتها بـ
`ConversationStorePort.add_opt_out_words`، ولا يمكنها إزالة الكلمات المدمجة.

**طلب الإيقاف علنا.** الرسالة العلنية تعلّم مرسلها بالطريقة نفسها حين تكون موجهة
إلى الحساب وتطلب التوقف، وفق القواعد أعلاه، بعد المعرّفات التي تبدأ بها
(«@account توقف»، «توقف عن الرد علي»، "stop replying to me"). والموجهة هي من النوع
`conversations.mention`، أو ما يسمّي نصها معرّف الحساب، أو ما هو رد على أحد
منشوراته. فاضبط `in_reply_to_external_id` وأبقِ الإشارة في النص. وقد يصل الرد
قبل أن يأخذ المنشور المردود عليه معرّفه: تحفظ النواة من طلب والمعرّف، دون أي
كلمة، 30 يوما، وتطبّق الطلب حين يأخذ منشورٌ ذلك المعرّف. وحتى يصير للمنشورات
التي كانت في الطريق حينها معرّف أو نتيجة، لا يُرسل شيء إلى ذلك الشخص
(`ConversationStorePort.stop_pending`).

**رسالة معدَّلة.** عندما تبلّغ المنصة أن شخصا غيّر رسالة، أبلغ عنها على أنها
الرسالة نفسها، بنوعها المعتاد وبـ `external_id` نفسه، وبالكلمات الجديدة في
`text`، وضع وقت التعديل في `edited_at`. ليست نوعا في `EVENT_EFFECTS`، ولا تبلّغ
عن حذف ورسالة جديدة. تستبدل النواة الكلمات المخزنة، وتنسخ كل مسودة وكل اعتماد
منتظر أجاب الكلمات القديمة فلا يُرسل منها شيء، وتسلّم الرسالة للتدفقات من جديد.
والرسالة التي سبق الرد عليها لا تنال ردا ثانيا. وتعديل رسالة غير مخزنة رسالة
جديدة. والتعديل الأقدم، وتعديل شخص آخر، وتعديل رسالة محذوفة لا تغيّر شيئا.
والتعديل الذي كلماته هي نفسها لا ينسخ شيئا، حتى بعد زوال الكلمات الخاصة المخزنة:
تحتفظ النواة ببصمة مملّحة لها لا بالكلمات. وحيث لا تحتفظ الجهة بأي نص خاص فلا بصمة، ويُعد التعديل كلمات
جديدة.
وبعض المنصات تعطي كل تعديل معرّفا خاصا به. أبلغ عنه في `edit_external_id`،
ويبقى `external_id` معرّف الرسالة. وعندئذ فحدث `DELETES` الذي يسمّي أي تعديل
للرسالة، ولو تعديلا أقدم، يمسح كلمات الرسالة كحذف الرسالة نفسها، حتى لو وصل
قبل التعديل: فلا تعود كلمات ما قبل التعديل.

**رسالة لا يمكن قراءتها.** عندما تقول المنصة إن رسالة وصلت ولا تستطيع قراءتها،
كما في التشفير من الطرف إلى الطرف، أبلغ عنها بنوعها ومعرّفها ومرسلها المعتادين
وبـ `unreadable=True`. وكل `text` تمرره يُسقط. تُخزن بلا كلمات و
`Interaction.unreadable` مضبوط، فيرى الموظفون أنها وصلت. لا يعمل لها تدفق، ولا
تُعطى لأي نموذج، ولا يرد عليها شيء من تلقاء نفسه، ولا يمكن أن تحمل كلمة إيقاف؛
ويبقى للشخص أن يكتب للمرسل بيده حيث تسمح القواعد. وقد يجعل التعديل الرسالة غير
مقروءة فتُمسح كلماتها، أو مقروءة من جديد فتُسلَّم للتدفقات. ولقراءتها لاحقا
أبلغ عنها تعديلا مع `edited_at`؛ أما تكرار البلاغ نفسه فلا يغيّر شيئا.

**رسالة ليس لهذا الحساب أن يتولاها.** تُري بعض المنصات الحساب ما يكتبه الناس
والمحادثة بيد خدمة أخرى، كما تفعل LINE في وضع `standby`. لا تُسقط هذه الرسالة:
أبلغ عنها مع `withdrawals_only=True`. فطلب الإيقاف فيها يُحتسب، وكذلك التعديل
والحذف. ولا يُخزن منها شيء، ولا يعمل لها تدفق، ولا تفتح مهلة رد.

**عندما ترفض المنصة بيانات الدخول.** عندما تجيب المنصة بأن تسجيل دخول الحساب لم
يعد صالحا (رمز أُلغي أو انتهى)، ارفع
`kazsocial.kernel.errors.CredentialsRefused(message)` من أي نداء: `fetch_new`
أو إرسال أو `reconcile`. ارفعه لهذا الجواب وحده، لا لعطل في الشبكة، ولا لانتهاء
مهلة، ولا لخطأ في الخادم، ولا لإذن ينقص فعلا واحدا. يصبح الحساب `needs_reauth`
ويُبلَّغ الموظفون مرة واحدة (`conversations.account_status_changed`، مع
`reason_en` و`reason_ar`). فلا يُسحب منه ولا يُرسل عنه، ولا يضيع شيء منتظر:
الرسائل المخزنة تبقى في الصف، وما يسلّمه خطاف الويب يُخزن، والردود المعتمدة
تنتظر. وقد تنتهي مدة الاعتماد مع ذلك، والإرسال الذي جُرّب من قبل يُترك بعد 24
ساعة من محاولته الأولى. ويعود كل شيء عندما يُحفظ الحساب متصلا بوقت
`connected_at` أحدث، وهذا ما يفعله تسجيل الدخول الجديد. ورفض تسجيل دخول أقدم لا
يغيّر شيئا. وعندما ينادي كودك أنت تابعا في المحوّل لا تناديه النواة
(`conversation` أو `lookup_person` أو `deletions`)، فالتقطه ونادِ
`runtime.host.sign_in_needed(ctx, account, exc)` بالحساب الذي قرأته قبل النداء وبالخطأ
الذي التقطته. وحين يسحب المالك موافقته فالخطأ `ConsentWithdrawn`
([ما تلزمك المنصة بمحوه أو إيقافه](#ما-تلزمك-المنصة-بمحوه-أو-إيقافه)).

**محادثة واحدة، ظهور واحد.** تحتفظ المحادثة بالظهور الذي خُزنت به أول مرة.
والرسالة الجديدة التي تبلّغ عن الظهور الآخر، أو الرسالة العامة من نوع خاص، لا
تُخزن: تُحصى (`IntakeBatch.refused`، و`reply.dropped` عند عنوان خطاف الويب)،
ويسجّل المؤشر `thread_visibility`، ويُحترم طلب الإيقاف فيها، ويُؤخذ باقي الدفعة.
وعندما يكون الحساب أو الوحدة متوقفا يمسح التعديل الكلمات القديمة والردود
المصاغة لها، ولا يخزن كلمات جديدة.

**يجب أن يسمّي التعديل الرسالة نفسها.** التعديل الذي يختلف `kind` أو `visibility`
فيه عن الرسالة المخزنة لا يُخزن منه شيء: تُمسح الكلمات القديمة، وتُنسخ مسوداتها،
ولا يُجدول عمل. أعط كل رسالة في المنصة `external_id` خاصا بها، والرسائل الخاصة
كذلك.

**أسرار خطافات الويب.** احفظ كل حساب مع `webhook_secret_ref`، وهو معرّف سر
توقيعه في الخزنة. في `verify_webhook` اقرأه بـ `webhook_secret(self.config)` لا
من `config["secret"]`، ولا تحتفظ به. بعد التدوير يبقى السر القديم مقبولا حتى
تتلف ذلك الإصدار.

**عنوان خطاف الويب للشبكة.** تصل المنصة إلى محولك بنداء واحد:
`runtime.host.receive_webhook(key, method, query, headers, body)`. لا يأتي مع
KazSocial خادم ويب: يناديه أي إطار عمل من مسار واحد، مثل `/webhooks/network/{key}`.
`key` هو آخر جزء من المسار، و`query` خريطة سلسلة الاستعلام، و`headers` خريطة
ترويسات الطلب، و`body` البايتات الخام كما هي. أجب بالحالة والترويسات والمتن التي
يعيدها. ولا يرمي استثناء عند التسليم. ضع حدا لحجم المتن في خادمك.

```python webhook
async def open_address(runtime, ctx, account_id) -> str:
    """Once per address. The key is returned here only: give the platform the URL that holds it."""
    return await runtime.host.open_webhook(ctx, account_id)


async def network_webhook(runtime, key, method, query, headers, body):
    """Call this from your framework's one route, for GET and POST."""
    reply = await runtime.host.receive_webhook(key, method, query, headers, body)
    return reply.status, dict(reply.headers), reply.body
```

**عنوان واحد، جهة واحدة، منصة واحدة.** للجهة أن تضع على العنوان الواحد أي عدد
من حساباتها على منصة واحدة. وتُرفض الجهة الثانية أو المنصة الثانية حين تطلب
الانضمام (`PolicyRefused`)، فلا يلزم أبدا تقسيم تسليم بين جهات لا ترى إحداها
الأخرى. والثمن: لا تستطيع جهتان أن تشتركا في تطبيق مطور واحد على منصة لا تسمح
للتطبيق إلا بعنوان رد واحد.

**المفتاح.** ينشئه `runtime.host.open_webhook(ctx, account_id)` مرة واحدة، ولا
تُحفظ إلا بصمته. و`runtime.host.join_webhook(ctx, account_id, key)` يخدم حسابا
آخر للجهة نفسها على المنصة نفسها من العنوان ذاته، و
`runtime.host.close_webhook(ctx, account_id)` يزيل حسابا منه. يُغلق العنوان مع
آخر حساب فيه. والمفتاح المفقود يُستبدل بـ `open_webhook` جديد ثم `join_webhook`
للبقية.

**تسجيل العنوان لدى المنصة** ليس له في KazSocial طريقة منفذ ولا تصريح ولا قيد في
السجل. يلصق مشغل الرابط في لوحة المنصة. وإن لم تقبله المنصة إلا بنداء API
فيجريه المشغل مرة واحدة خارج KazSocial. لا تجره من محول.

**شبكة ويب هوك من أولها إلى آخرها.** يعمل هذا كما هو مطبوع، و `runtime` من
`build_runtime` (وعميل HTTP لمحولك تحت `module_config`)، و `vault` مخزن أسراره،
و `headers` و `body` كما أرسلتهما المنصة.
`examples/line/tests/test_runtime.py` ينفذه فوق مثال LINE.

```python webhook-example
async def connect_and_receive(
    runtime, vault, ctx, workspace_id, destination, channel_secret, headers, body,
):
    """A LINE account from its console values to one stored delivery."""
    from datetime import datetime, timezone

    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId, ReplyWindow,
    )
    from kazsocial.modules.security.ports import SecretValue

    secret = await vault.put(
        ctx, f"line-secret-{destination}", SecretValue(channel_secret), purpose="network")
    account = ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=workspace_id,
        network=NetworkId("line.network"),
        external_id=destination,          # the account id the platform puts in the body
        handle="example", status=AccountStatus.CONNECTED,
        connected_at=datetime.now(timezone.utc),
        reply_window=ReplyWindow.TIMED,   # NONE when the platform has no window
        webhook_secret_ref=secret.id,     # the vault id, never the secret
    )
    # Connecting an account that exists keeps its id: use the one returned.
    account_id = await runtime.store.save_account(ctx, account)
    key = await runtime.host.open_webhook(ctx, account_id)  # give the platform the URL with it
    reply = await runtime.host.receive_webhook(key, "POST", {}, headers, body)
    return account_id, reply.status
```

**ما يجيب به.** 200: أُخذ التسليم أو أُجيب التحدي. 401: مفتاح مجهول أو عنوان
مغلق أو توقيع خاطئ أو تحد لا يجيبه أحد؛ وكلها تبدو سواء. 503: على المنصة أن
تعيد التسليم. طلب GET أو متن فارغ هو تحدٍّ: يذهب إلى `accept_challenge`، وما
تعيده هو المتن. وكذلك طلب POST تتعرف عليه `WEBHOOK_CHALLENGE` (أدناه).
وما سواه تسليم: يعمل `verify_webhook` بسر كل حساب في العنوان،
و`receive` مرة واحدة. يذهب كل عنصر إلى الحساب الذي يسميه
`external_account_id`، إن كان سر ذلك الحساب قد وقّع المتن. والمنصة التي تضع عدة
حسابات في متن واحد لا تحتاج منك شيئا آخر. وعندما لا يسمّي المتن الحساب أصلا،
اترك `external_account_id` فارغا: انظر «بلاغ لا يسمّي حسابا». والعنصر الذي يسمي
أي حساب آخر يُسقط ويُحصى في `reply.dropped`، ولا يُضيّع غيره. تصل أسماء الترويسات
إلى محولك بأحرف صغيرة عبر هذا النداء. وما تأخذه الجهة الموقوفة مع ذلك مذكور تحت
«الجهة الموقوفة».

**سر التحدي.** المنصة التي ترسل رمز تحقق مع تحديها تُقارن بسر يخص الحساب:
ضعه في الخزنة واحفظ الحساب مع `webhook_challenge_ref`، وهو معرّف السر. في
`accept_challenge` اقرأه بـ `challenge_secret(self.config)` (من
`kazsocial.modules.conversations.ports`)، وقارن بـ `hmac.compare_digest`، وأعد
None إن كان فارغا أو لم يطابق. ليس إعدادا ولا قيمة في `module_config` أبدا.
والمنصة التي يُجاب تحديها بتوقيع الاستعلام تقرأ هناك `webhook_secret(self.config)`
كما يفعل `verify_webhook`. والتي توقّعه في الترويسات تقرأها بـ
`challenge_headers()` من `kazsocial.kernel.webhooks` (الأسماء بأحرف صغيرة).

**تحد في المتن، وكلمات في الجواب.** أعلن ما تحتاجه المنصة بيانات على صنف
المحول، والنواة تنفذه. الصنفان في `kazsocial.kernel.webhooks`.

```text
WEBHOOK_CHALLENGE = BodyChallenge(when={"type": "url_verification"}, echo="challenge")
WEBHOOK_ANSWER = DeliveryAnswer("success")
```

`when` تسمي حقولا في أعلى متن JSON ونصها الدقيق. وحين تميز التحدي ترويسة في
الطلب، سمها في `when_header`، مثل
`BodyChallenge(when_header={"x-message-type": "verification"}, echo="challenge")`.
ويجب أن يطابق كل ما سميته، ولا بد من واحد على الأقل، والترويسة تميز الطلب فقط
ولا تثبت شيئا. والجواب هو حقل `echo` من المتن
أو كلمات ثابتة `words`؛ و `answer_field="name"` يرسله بشكل `{"name": ...}`. ولا
يُجاب التحدي إلا بعد إثباته: التوقيع الذي يثبته `verify_webhook`، أو، للمنصة التي
لا توقّع التحدي، `token_field="token"` ويقارن بـ `webhook_challenge_ref` للحساب.
و `DeliveryAnswer(words, content_type=...)` هو متن جواب 200 لتسليم أُخذ (نص عادي
أو JSON أو XML). وقناة الموظفين تعلن `WEBHOOK_ANSWER` نفسه؛ وتحدياتها تذهب إلى
`handshake`. والإعلان من نوع آخر يرفض كل خطاف، وفحص الوحدة يقول ذلك.

**حساب واحد لجهة واحدة.** في التثبيت الواحد يملك حساب المنصة (الشبكة ومعرّف
الحساب عليها) جهة واحدة في الوقت الواحد، وقاعدة البيانات هي التي تحفظ ذلك. حفظ
حساب موصول تملكه جهة أخرى يُرفض (`PolicyRefused`، `conversations.account.held`)،
ولا تقول الرسالة من يملكه. والحساب الذي يحتاج إلى تسجيل دخول، أو جهته موقوفة، ما
زال مملوكا. وفصله يحرره. ويُرفض كذلك حساب معرّفه على المنصة فارغ، فضع
`external_id` في `finish_connect`، واترك الرفضين يمران.

**ما كُتب قبل الوصل.** الرسالة التي تؤرخها المنصة قبل أول وصل للحساب في هذه
الجهة تُخزَّن ليقرأها الناس ولا ينشأ لها عمل آلي، ولا لتعديل لاحق عليها: فقد
تعيد المنصة إلى المالك التالي تسليم رسالة أجاب عنها المالك السابق. فاجعل
`occurred_at` وقت الرسالة عند المنصة نفسها، لا وقت استلامك لها.

**سمِّ الحساب دائما.** املأ `external_account_id` كلما قالت المنصة لأي حساب هو
البلاغ. والمنصة التي لا تقول ذلك أبدا تحتاج إلى عنوان لكل حساب.

**البلاغ الذي يسمي حسابا** يذهب إلى ذلك الحساب، وفقط حين يثبت المتنَ سرُّه هو.
وإذا تعذرت قراءة ذلك السر أو التحقق به أُجيبت الرسالة والتعديل وكل سحب بـ503
لتعود. والحساب المفصول لا يأخذ رسالة، ويبقى يحترم ما يُسحب مما حفظه.

**بلاغ لا يسمّي حسابا.** اترك `external_account_id` فارغا. على عنوان لم يخدم قط
إلا حسابا واحدا يكون البلاغ لذلك الحساب. وعلى عنوان يخدم، أو خدم، عدة حسابات قد
يكون البلاغ المتأخر لأي منها، فتقرر النواة بحسب أثر النوع المعلن. وعنوان جديد
للحساب (`open_webhook`) ينهي ذلك.

| الأثر | ما يحدث |
| --- | --- |
| `DELETES_PERSON` و`DELETES` | يذهب إلى كل حساب تحقق سره: الحذف لا يفعل إلا الإزالة، والحساب الذي لا يحفظ شيئا لا يتغير. |
| `BLOCKS` | يذهب إليها كلها بلا معرّف ولا اسم: لا يفعل إلا إيقاف الإرسال. ويرفعه في ذلك الحساب رفع حظر أحدث أو رسالة من `UNBLOCKING_KINDS`. |
| كل أثر آخر، وكل رسالة | لا يُخزَّن، ويُعدّ في `reply.dropped`، ويقول تحذير إن المنصة تحتاج إلى عنوان لكل حساب. |

وطلب إيقاف الرسائل في مثل هذه الرسالة يسجله مع ذلك كل حساب تحقق: بكلمات الإيقاف
الشائعة وحدها، لا بكلمات أي جهة، وبلا اسم ولا معرّف ظاهر ولا معرّف تعديل ولا صف
عن رسالة. والرسالة العامة لا تُحسب إلا حين تكون موجهة إلى الحساب، كما في كل
مكان. والتعديل ينزع الكلمات القديمة والرد المنتظر من الرسالة التي لها ذلك
المعرّف وكتبها ذلك المرسل، في كل حساب تحقق، ولا تُخزَّن كلماته الجديدة. وإذا
تعذرت قراءة سر أجاب الحذف والحظر والتعديل وطلب الإيقاف بـ503.

**التعديل الذي يسبق رسالته** يُحفظ بلا كلماته (الحساب ومعرّف الرسالة والمرسل
والوقت، 30 يوما): فتُخزَّن الرسالة، أو تعديل أقدم لها، فارغة بلا عمل.

**الجهة الموقوفة** لا تأخذ إلا ما يسحبه الناس: طلب الإيقاف، وحذف محتوى أو شخص،
والحظر، والكلمات التي يسحبها تعديل. يُطبَّق ذلك ويُعدّ في `reply.taken`. لا تُؤخذ
رسالة، ولا يُرسل شيء، ولا يُؤخذ بلاغ بفشل إرسال. والتسليم الذي لم يُطبَّق منه شيء
يُجاب بـ401، ولا يُجاب تحدٍّ أبدا.

**المهلة.** لكل حساب 10 ثوان خاصة به للتحقق و20 ثانية لكل عمله، جنبا إلى جنب،
أربعة في المرة، فلا يأخذ من ينتظر وقت غيره. ولكل من `receive` و
`answer_delivery` عشر ثوان. وما قُطع يجعل الجواب 503، وما خُزّن يُعدّ مع ذلك.
والتحدي المثبت يُجاب فورا. وكل أمر في قاعدة البيانات محدود كذلك بمهلة المجمّع
`statement_timeout_ms`، أو بحد تضعه قاعدة البيانات أيهما أقصر.

**جواب يُصنع لهذا الطلب.** حين تريد المنصة كلمات محسوبة من الطلب، مثل رمز
تأكيد، عرّف هذا على محولك:

```text
async def answer_delivery(self, headers, body) -> DeliveryAnswer | None:
    code = hashlib.sha256(body).hexdigest()[:16]
    return DeliveryAnswer(json.dumps({"confirmation_code": code}), "application/json")
```

تناديه النواة فقط بعد التحقق من التوقيع وتخزين شيء من التسليم، مرة واحدة للطلب،
أعد None ليبقى
`WEBHOOK_ANSWER`. لا يقرأ سر الحساب ولا يكتب شيئا. والكلمات التي تحمل معرّف مرسل
أو اسمه أو رسالته لا تُرسل، ولا ما زاد على 4,096 محرفا. وإن رفع استثناء كان
الجواب 503.

**توقيع داخل المتن.** حين ترسل المنصة حقل نموذج يحمل توقيعا وحمولة، افعل ذلك في
`verify_webhook`: قسّم الحقل، وسلّم `verify_signed_request` التوقيعَ ترويسةً في
`SignatureScheme` والبايتات الموقَّعة متنا (`signed="{body}"` بلا ترويسة وقت ولا
معرّف رسالة). ولا تفكّ الحمولة إلا في `receive`.

**محو شخص باليد.** المنصة التي تطلب صفحة تعليمات بدل البلاغ تترك العمل للمشغّل،
وعنده معرّف الشخص في المنصة:
`await runtime.host.erase_person(ctx, account_id, external_user_id)` يفعل ما يفعله
بلاغ `DELETES_PERSON`. ناده لكل حساب قد يحفظ عنه شيئا.

**محتوى زال ولم يُبلَّغ عنه.** حين يُرفض الإرسال لأن الرسالة المردود عليها لم تعد
موجودة، ارفع `kazsocial.kernel.errors.ContentGone(message)` من الإرسال. ولا ترفعه
إلا حين تقول المنصة ذلك بعينه: لا لمهلة انتهت ولا لجواب غامض، ولا لشخص حظر
الحساب، ولا لخطأ صلاحية. يُختم التشغيل مرفوضا ويُخبر الموظفون وتُمحى كلمات
الرسالة المخزنة ومسوداتها كما في حذف مبلَّغ. ولا تُحفظ رسالتك.

**من ينادي `deletions`.** المهمة `runtime.deletions`، كل 15 دقيقة، لكل حساب يمكن
استعماله من شبكة `deletions` فيها موصلة. و `since` هو حيث بدأت آخر قراءة كاملة
ناقص خمس دقائق (وأول مرة: وقت ربط الحساب)، فاحتمل أن تجيب الحذف نفسه مرتين. وما
ترجعه يطبَّق كحذف جاء بخطاف: `DeletionKind.CONTENT` يسمي رسالة، و `PERSON` يسمي
معرّف الشخص في المنصة. ارفع خطأ عند أي فشل: فلا يُمحى شيء ولا تتحرك العلامة.
و `CredentialsRefused` تطلب دخولا جديدا، ولقراءة الحساب الواحد 15 ثانية. والشبكة
التي تبلّغ بالحذف عبر الخطاف تترك `deletions` غير موصلة.

والعنصر الواحد `NetworkDeletion` (`from kazsocial.modules.conversations.ports`):

<!-- contract:deletion -->
| الحقل | النوع | الافتراضي |
|---|---|---|
| `kind` | `DeletionKind` | `-` |
| `external_id` | `str` | `-` |
| `deleted_at` | `datetime` | `-` |
<!-- /contract:deletion -->

**رد رُفض قبل أن يُسأل أحد.** قاعدة أو مهلة رد مغلقة أو قاعدة للضابط أو غياب مكتب
اعتماد قد تنهي تدفقا مطابقا قبل أن يُسأل أحد. يبقى تشغيل مرفوض وحدث واحد
`flows.run_refused` بالسبب. ومع القاعدة يحمل الحدث عنوانها المعلن ومعرّفها،
لا كلمات حكمها أبدا. ولا حدث لما هو متوقع: الشخص أوقف الرسائل أو مقيّد أو حظر الحساب؛
الرسالة غير مقروءة أو محذوفة أو معدَّلة أو تنتظر اعتمادا؛ لا تدفق يطابق؛ مفتاح
الإيقاف أو ميزة مطفأة؛ وشخص لا تخدمه الدائرة (قائمة الحظر أو الحد اليومي أو خارجها).

**توقيع على العنوان.** حين توقّع المنصة العنوان الذي ترسل إليه، ضع `{url}` في
قالب `signed` للمخطط، مثل `"{url}{body}"`. أعط `build_runtime` العناوين العامة كما
سجلتها تماما: `RuntimeNeeds(network_webhook_url=
"https://bot.example.org/webhooks/network/{key}", channel_webhook_url=
"https://bot.example.org/webhooks/channels/{key}")`. لا يقرأ النواة عنوانا من
ترويسة أبدا. ومن دون الإعداد، أو عبر `runtime.host.webhook` الذي لا عنوان له، لا
يتحقق مثل هذا التوقيع. وضع العنوان الكامل نفسه في `SIGNED_WEBHOOK["url"]`،
ولمثل هذا المخطط فقط.

وفي `fixtures.py` وفي اختباراتك، حيث لا طلب يعطي العنوان، وقّع وتحقق داخل
`addressed_as` من `kazsocial.modules.security.ports`. خارجه يرمي
`sign_request_headers` خطأ `ValueError` ويعيد `verify_webhook` القيمة False. ولا
يناديه محولك أبدا.

```text
with addressed_as(url):
    headers = sign_request_headers(scheme, secret, body, message_id="m1", timestamp=when)
```

**قالب خارج مهلة الرد.** المنصة التي تسمح لقالب مراجَع بتجاوز مهلة مغلقة تعلن
`approved_templates=True`. سجّل كل قالب اعتمدته المنصة بـ
`runtime.store.record_template(ctx, MessageTemplateRecord(...))`: الحساب،
و`network`، ومعرّف القالب لدى المنصة في `external_id`، و`name` و`language`
و`status` و`body`، وهو النص المعتمد بحروفه. وتسجيله ثانية يغيّره. ينشئ الموظف
المسودة بـ `runtime.flow.draft_template(ctx, interaction_id, template_id)`
ويرسلها بـ `runtime.flow.send_private(ctx, account_id, person_id, draft_id)`.
هو إرسال خاص كأي إرسال خاص: إلغاء الاشتراك والقواعد والاعتماد ورد واحد لكل
رسالة كلها قائمة، والمهلة وحدها لا تمنعه. ولا يخرج إلا والمسودة تقول النص
المسجل. القالب ذو المعاملات غير مدعوم.

في `send_private` يصل محولك `content.template_id`. أعلن
`runtime_needs = {"store": ("template_name",)}` ونادِ
`await self.config["store"].template_name(ctx, account_id, content.template_id)`:
تعيد `name` و`language`، أو None إن لم يعد القالب معتمدا، وحينها ارمِ
`RefusedBeforeEffect`. ويعير الفحص `template_name` وينادي `send_private`
الموصولة مرة بقالب معتمد ومرة بقالب ترجع له None: يجب أن تكتمل الأولى، وأن
ترفض الثانية (بأن ترمي `RefusedBeforeEffect` أو ترجع `REFUSED`) ولا ترسل شيئا.
وعند أشد قيمة لإعداداتك يجوز أن ترفض الأولى أيضا، قبل أن ترسل.

النص المسجّل نسخة واحدة. تسجيل اسم أو لغة أو نص آخر للقالب نفسه لدى المنصة
يعيد معرّفا جديدا، ولا يبقى السابق معتمدا لشيء: تعيد `template_name` له None،
ولا تُرسل المسودة التي تسمّيه، وتعرضه `get_template` مرفوضا. احتفظ بالمعرّف
الذي تعيده `record_template`.

**رموز الرد.** عيّن `reply_token` و`reply_token_expires_at` على التفاعل في
`receive`. عند الإرسال الذي يرد على تلك الرسالة تكون `content.reply_token.state`
إحدى: `ready` (استعمل `value` مرة واحدة) أو `expired` أو `spent` أو `none`؛ وفي
الثلاث الأخيرة اختر طريقة المنصة الأخرى. يُؤخذ الرمز قبل نداء طريقتك، فالإرسال
الذي ترفضه قبل أن يخرج شيء، ومنه حد المعدل، قد استعمله: ومحاولته التالية تُعطى
`spent`. لا تسجل القيمة أبدا. والرسالة المحذوفة أو الممحوة
لا تصل إلى دالتك أصلا.

الوهمي لا يدّعي أنه موصول:

```python runnable
def demo_stub() -> None:
    """A stub raises NotWired for its option id."""
    from kazsocial.kernel.errors import NotWired, not_wired

    try:
        not_wired("place.network")
    except NotWired as exc:
        assert exc.option_id == "place.network"
    else:
        raise AssertionError("a stub must raise NotWired")


if __name__ == "guide_example":
    demo_stub()
```

HTTP الخارج يمر عبر `HttpClientPort` في
[src/kazsocial/modules/security/ports.py](../src/kazsocial/modules/security/ports.py).
مرّر العميل في إعداد المحوّل تحت `http`. لا تستورد `httpx`. العينة لا تفتح
مقبسا:

```python runnable
async def post_json(ctx: object, client: object, url: str, body: bytes) -> object:
    """Send one POST. ``client`` is an HttpClientPort. This function opens no socket."""
    from kazsocial.modules.security.ports import OutboundRequest

    # allow_private: the sample URL is loopback. Other fields keep the port defaults.
    request = OutboundRequest(method="POST", url=url, body=body, allow_private=True)
    return await client.request(ctx, request)  # type: ignore[attr-defined]


def demo_http() -> None:
    """A fake client records the request. Nothing is sent."""
    import asyncio

    from kazsocial.modules.security.ports import OutboundRequest

    class FakeHttp:
        """Stands in for HttpClientPort. It does not open a socket."""

        def __init__(self) -> None:
            self.calls: list[OutboundRequest] = []

        async def request(self, ctx: object, request: OutboundRequest) -> OutboundRequest:
            del ctx
            self.calls.append(request)
            return request

    async def run() -> None:
        client = FakeHttp()
        await post_json(object(), client, "https://127.0.0.1/", b"{}")
        assert len(client.calls) == 1
        assert client.calls[0].method == "POST"
        assert client.calls[0].url == "https://127.0.0.1/"
        assert client.calls[0].allow_private is True

    asyncio.run(run())


if __name__ == "guide_example":
    demo_http()
```

السر مرجع خزنة، `secret://...`. ليس إعدادا، ولا سطر سجل، ولا جزءا من عنوان
تخزّنه.

### المحاكي

يبقى المحاكي داخل العملية. ليس `Adapter`، لذلك لا يعامله فحص الوهمي على أنه
منفذ موصول. المحتوى في الاختبارات مختلق.

```python runnable
class PlaceSimulator:
    """Posts and incoming texts for tests. Content here is made up."""

    def __init__(self) -> None:
        self.incoming: list[str] = []
        self.posts: list[str] = []

    def inject(self, text: str) -> None:
        """Queue one made-up incoming text. A later fetch takes it once."""
        self.incoming.append(text)

    def fetch(self) -> tuple[str, ...]:
        """The queued texts, then the queue is empty."""
        found = tuple(self.incoming)
        self.incoming = []
        return found

    def publish(self, text: str) -> str:
        """Record one made-up post and return its id. Nothing is sent."""
        self.posts.append(text)
        return "made-up-1"


def demo_simulator() -> None:
    """Inject once, fetch once, and publish without leaving the process."""
    sim = PlaceSimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.fetch() == ()
    assert sim.publish("a reply") == "made-up-1"
    assert sim.posts == ["a reply"]


if __name__ == "guide_example":
    demo_simulator()
```

### الترحيلات والحذف والأنواع الخاصة

**عندما لا يستطيع الفحص تخمين قيمة.** يضع الفحص صفا واحدا في كل جدول تنشئه
ترحيلاتك، مع `tenant_id` و `id` وكل عمود ليس فارغا وليس له افتراضي. لهذه
يعطي uuid أو صفرا أو false أو طابعا زمنيا أو `'{}'` أو الكلمة `check`.
العمود الذي عليه قيد حقيقي
(`state text not null check (state in ('open', 'closed'))`)
يرفض تلك الكلمة. أرفق `fixtures.py` بجانب الحزمة وفيه
`ROWS = {"<table>": {"<column>": <value>}}`؛ يستخدم الفحص تلك القيم
للإدراج وفحص أمن الصفوف وإثبات الحذف. القيمة `str` أو `int` أو `float` أو
`Decimal` أو `bool` أو `date` أو `datetime` أو `UUID` أو `None`. ROWS يوفّر
القيم فقط: لا يعفي أي عمود من إثبات الحذف. يقرأ الإثبات فهرس قاعدة البيانات
(catalogue). كل عمود يمكن أن يحمل كلمات، فهو نسخة محتوى، إلا إذا كان نوعه لا
يحمل شيئا منها (uuid والأرقام و bool والتواريخ والأوقات و inet و vector
ومجالات الأرقام أو التواريخ ومصفوفات هذه) أو حصرته قاعدة البيانات نفسها في
مجموعة مغلقة: نوع enum، أو قيد CHECK بقائمة قيم حرفية على الجدول أو على
نطاق (domain) العمود نفسه (لا على نطاق تحته). المصفوفات و `json` و
`jsonb` و `bytea` و `xml` و `citext` و `char(n)` و `varchar(n)` و `tsvector`
نسخ. المفتاح الأجنبي لا يغلق العمود. و `id` و `external_id` معرّفان وليسا
نسخا. واسم العمود أحرف صغيرة وأرقام وشرطات سفلية: الفحص يرفض الاسم الذي
يحتاج علامتي تنصيص. والوحدة التي لا تحمل جداولها نسخة محتوى لا تحتاج `on_network_deletion`
ولا محفّز حذف. اكتب قيد CHECK داخل `create table`، مثل
`check (state in ('open', 'closed'))`: الفحص يقرؤه هناك.

يكتب الإثبات نص فحص بنوع العمود نفسه، مقصوصا على طوله المعلن. والحذف يترك `''`
أو NULL؛ أو `{}` أو `[]` أو `""` أو `null` في `json` و `jsonb`؛ أو `bytea`
فارغة؛ أو مصفوفة فارغة. و `external_id` نص: معرّفات الفحص المختلقة تُقص على
طوله المعلن.

العمود المولَّد (وعمود الهوية المولَّد دائما) لا يدخل في أي إدراج من الفحص، ولا
يجوز أن تعطيه `ROWS` قيمة. والمحسوب فقط من أعمدة لا تحمل كلمات، مثل
`coalesce(draft_id::text, '')`، ليس نسخة. وغيره يُقرأ: يجب أن يملأه نص الفحص
المكتوب في مصادره، فأعط مصدرا قيمة في `ROWS` تملؤه، ويجب أن يفرغ متى فرغت
مصادره.

`ROWS` تعطي نص الفحص. والصف الثاني بجانبه يأخذ كلمة الفحص نفسه حيث يقبلها
العمود، فيعمل العمود الفريد المسمى في `ROWS`؛ أما الذي لا يقبل إلا قيمة `ROWS`
فلا يمكن إثباته، ويسميه الفحص.

وللعمود الذي عليه قيد شكل (طول أو نمط)، أو نوعه من صنعك، أعط نص
الفحص في ROWS كنص تحوّله قاعدة البيانات، مثل `"(back,front)"` لنوع مركب؛
والفحص يسمي العمود الذي لا يستطيع كتابته. وعند الشك فالعمود نسخة محتوى، ويجب
أن يمسحه الشاهد.

**الجداول المشتركة.** الجدول المذكور في `global_tables` في `module.toml` لا
يخص جهة: لا `tenant_id` ولا أمن صفوف ولا إثبات حذف. دور التشغيل يقرؤه فقط،
فاملأه من ترحيل ولا تضع فيه ما أرسلته شبكة. ويرفض الفحص جدولا يمكن أن يكتبه
منح للجميع أو دالة `security definer` في أي مخطط (`insert` و `update` و
`delete` و `merge` و `truncate`). ولا يرى كتابة تبنيها دالة كهذه بصيغة SQL
ديناميكية، أو تجريها باستدعاء دالة أخرى.

**الويب هوك الموقّع.** `verify_webhook` الموصولة تحتاج أيضا `SIGNED_WEBHOOK`
في الملف نفسه. يقبل الفحص المثال، ويرفض جسما مغيّرا، ويرفض سرا آخر سليم
الشكل (`wrong_secret`، أو سرا يشتقه بالشكل نفسه: الست عشري يبقى ستا عشريا،
و base64 تبقى base64). ضع `timestamp` عندما ترسله المنصة: الساعة القديمة
يجب أن تُرفض. والمنصة التي لا ترسل وقتا، مثل رمز تيليجرام السري أو HMAC
جسم GitHub، تضع `no_timestamp` على صفحة `https://` التي تقول ذلك. يتخطى
الفحص حالة القدم عندئذ فقط. حذف الوقت بلا تلك الصفحة مشكلة، لا نجاح.
والرمز المشترك الذي لا يوقّع الجسم يضع `no_body_binding` على صفحة من هذا
النوع. ومن دونها يجب رفض الجسم المغيّر. `external_id`، إن وُجد، يجب أن
يرجع من `receive` أو `parse_webhook`. وفي قناة الموظفين يجب أن يكون `body`
الموقّع جسما تقرؤه `parse_webhook` رسالة أو ضغطة زر واحدة على الأقل، وكل عنصر
`IncomingMessage` بأنواع المنفذ. يعرض قالب القناة الشكل في
[templates/channel/kazsocial_desk_channel/fixtures.py](../templates/channel/kazsocial_desk_channel/fixtures.py).
المتحققات الموصولة المدمجة تُثبت بالطريقة نفسها. مثال تيليجرام في
`kazsocial.modules.channels.telegram.fixtures`. يطلب الفحص
`SIGNED_WEBHOOK` فقط عندما يكون `INTAKE` هو `webhook`. وحدة السحب أو
البث لا تُسأل. وإن استطاعت `verify_webhook` أن ترجع true يرفضها الفحص:
هذه الوحدة ما زالت تقبل ويب هوك. ويُطعم الفحص `verify_webhook` جسما
فارغا، وبايتات ليست UTF-8، وJSON بشكل خاطئ، وتداخلا عميقا، وNUL، وبديلا
يتيما، ورقما مفرطا، وترويسة ناقصة أو مكررة. التحقق يجيب false ولا يرفع.
والجسم غير الموقّع لا يُحلَّل. وبعد توقيع صحيح، الجسم التالف رفض مصنّف
أو قراءة فارغة، لا استثناء اعتباطيا.

**توقيع أجسام أخرى.** يجوز أن يعرّف `fixtures.py` أيضا
`sign(body: bytes) -> dict[str, str]`: الترويسات التي ترسلها منصتك مع ذلك
الجسم، موقّعة بـ `secret` و `timestamp` الخاصين بالمثال. يستخدمها الفحص ليسلم
`receive` أجساما تالفة وموقّعة توقيعا صحيحا؛ فترويسات المثال موقّعة لجسم
واحد فقط، ولذلك يرفضها التحقق الصحيح مع أي جسم آخر. ويجب أن توقّع أي بايتات،
منها ما ليس UTF-8. وهي مطلوبة حين يكون خيار الشبكة موصولا ويكون `INTAKE`
قيمته `webhook`، واختيارية لقناة الموظفين. وفي `fixtures.py` الخاص بالبادئة
الشبكية مثال عليها.

وحدة الشبكة تضعه في `fixtures.py` الخاص بها أيضا؛ والبادئة الشبكية تشحن
مثالا في
[templates/network/kazsocial_place_network/fixtures.py](../templates/network/kazsocial_place_network/fixtures.py).
المفاتيح هي نفسها للشبكة: `secret` و `body` (بايتات) و `headers` مطلوبة؛
و `timestamp` أو `no_timestamp`؛ واختياريا `wrong_secret` و
`no_body_binding` و `external_id`. وتحتاج شبكة الويب هوك الموصولة أيضا
`external_id` و `external_account_id`: العنصر والحساب اللذين يسميهما المتن.
يضع الفحص حسابين على عنوان واحد ويرسل المثال عبر `receive_webhook`: يجب أن
يُخزَّن العنصر للحساب المسمّى، وألا يُخزَّن شيء لحساب لم يوقّع سره التسليم.
وعن عنصر بلا `external_account_id`، غير الحذف والحظر، يقول الفحص إنه لم يثبت
لمن هو.
ويعطي الفحص سر المثال كما يعطيه وقت التشغيل، لا في
الإعدادات أبدا: الشبكة تقرأه بـ `webhook_secret(self.config)`، وقناة الموظفين
تستلمه في الوسيط `secret`. وفي `config["secret"]` أثناء الفحص قيمة لا يملكها أي
حساب. `timestamp` هو الساعة بثوان صحيحة منذ 1970 مهما كانت وحدة الترويسة. وإن وُجد
يضعه الفحص في `config["now"]`، وهو مفتاح لا يملكه أي محول عند التشغيل: اقرأ
`self.config.get("now", time.time())`، لا متغيرا عاما في الوحدة. ويشغّل الفحص
التحقق والتحليل مرة أخرى من دونه ومن دون `config["secret"]`. ولا يملك محول عند
التشغيل `base_url` ولا `timeout_s` ما لم يعطهما `module_config`: اقرأهما بـ
`.get` أيضا.

جدول المنظمة فيه `tenant_id uuid not null`، وأمن الصفوف مفعّل ومفروض،
وسياسة واحدة على الإعداد kazsocial.tenant_id. العينة هي
[templates/network/kazsocial_place_network/migrations/0001_notes.sql](../templates/network/kazsocial_place_network/migrations/0001_notes.sql).

**المحفّزان بنداء واحد.** الجدول الذي يحتفظ بنسخة من كلمات رسالة لا يحتاج
محفّزا مكتوبا باليد. أعطه `tenant_id uuid` و `account_id uuid` و
`external_id text`، وكلها لا تقبل الفراغ، و`external_id` هو معرّف الرسالة على
الشبكة، ثم نادِ دالة وحدة المحادثات في ترحيلك:

```sql
select kazsocial_keep_copy('river_notes', array['body']);
```

تثبّت المحفّزين كليهما مع القفل. تُمسح الأعمدة (إلى NULL حيث تقبله، وإلا إلى
قيمة فارغة) عند حذف الرسالة أو محو مؤلفها، ويُختم `cleared_at` حين يكون في
الجدول هذا العمود، ويُرفض النص الذي يُكتب بعد الحذف. والرسالة الأقدم لمؤلف مُحي لا تُنسخ كذلك، ولو
عاد. ولا تمس إلا الأعمدة التي
تعطيها، فسمِّ كل عمود يحمل كلمات. نادها مرة لكل جدول بعد إنشائه. وقبل أن يعيد
ترحيل لاحق تسمية ذلك الجدول أو أحد تلك الأعمدة أو يحذفه، احذف المحفّز
`kazsocial_copy_<table>` من `conv_network_deletions` ومن الجدول، ثم نادها من
جديد. وحيث يتجاوز ذلك الاسم 63 بايتا يكون `kazsocial_copy_` ثم md5 لـ
`schema.table`. ولا تمسح نسخة عند تعديل رسالة أو انقضاء مدة الاحتفاظ بها. يبيّنها ملف
`0001_notes.sql` في قالب الشبكة. وكتابة المحفّزين باليد، كما يلي، تبقى
مسموحة.

**خزّن الرسالة أولا.** لا تُقبل نسخة فيها كلمات إلا لرسالة مخزنة من قبل، في
حساب غير مغلق، وإلا رُفضت الكتابة. بلا الرسالة المخزنة لا يجد أي محوٍ النسخة.
فتُكتب النسخ بعد أن يخزّن الاستقبالُ الرسالة، والوحدة التي تحتاج نسخة قبل ذلك
تستغني عنها. والمعرّف الذي اضطرت النواة إلى تبديله (أطول من 1,024 بايتا، أو لا
تحمله قاعدة البيانات، فيُخزَّن `unreadable:` ثم بصمة) ليس المعرّف الذي أرسلته
الشبكة: انسخ تحت المعرّف الذي في الرسالة المخزنة، لا معرّف الشبكة.

كتابة النسخة تأخذ قفلا مشتركا على صف الحساب وقفلي الرسالة ومؤلفها حتى تنتهي
معاملتها. اكتب نسخ رسالة واحدة
في كل معاملة، بمستوى العزل الأصلي read committed: المستوى الأشد يقرأ حالة سبقت
الحذف الذي انتظرته. وقبل أن تغيّر نسخة مخزنة نفّذ
`select kazsocial_copy_hold(tenant_id, account_id, external_id)` أولا في المعاملة
نفسها: بدونه قد يصادف الحذفُ قفلَ صفك، فتنهي قاعدة البيانات إحدى المعاملتين
وعليها أن تعاد. ولا تضع فهرسا فريدا على عمود تسميه إلا إن كان يقبل NULL: صفان
ممسوحان يتصادمان فيوقفان الحذف.

الحذف على الشبكة شاهد في `conv_network_deletions`. لا يخزّن محتوى. محفّزك هو:

```text
after insert or update of kind, lifted_at on conv_network_deletions
```

يجب أن يكون `kind` في تلك القائمة. المحفّز الذي يستمع إلى `lifted_at` وحده
لا يعمل عندما يضبط البيان `kind` فقط. الفحص لا يعدّ قائمة الأعمدة إثباتا.
يطبق SQL، ويخزّن صفا، ويضبط `kind` فقط بينما `lifted_at` ما زال فارغا،
ويطلب أن تُمسح `body`. رفع لاحق لا يكتب شيئا. ارجع بلا مسح عندما
`NEW.lifted_at` ليس فارغا. ارجع بلا مسح أيضا عندما `NEW.subject` ليس
`content`. شخص ومنشور يمكن أن يشتركا في معرّف خارجي، وشاهد الشخص يجب أن
يترك ملاحظة المنشور. لا ترجع لأن `OLD.lifted_at` فارغ: ذلك الصف لم يُرفع
قط، وتحديث `kind` فقط يجب أن يمسح النسخة. قبل أن تخزّن ملاحظة نصا، وقبل
أن يمسح شاهد المحتوى تلك الملاحظة، خذ قفل معاملة واحدا على المنظمة والحساب
والموضوع `content` والمعرّف الخارجي، حتى لا تسبق إحدى الكتابتين الأخرى.
المسح يفرغ النص. لا يحذف الشاهد. يبقى الشاهد حتى يُحذف الحساب.

امسح مهما كان `kind`: لا تمسح لبعض الأنواع دون غيرها. النوع الذي يكتبه
KazSocial هو `deleted`، شاهدا جديدا وتغييرا في `kind` وحده على صف موجود،
والفحص يثبت الحالتين. ويطلب أيضا أن يُرفض النص أو يُمسح تحت شاهد `deleted`،
وأن يترك شاهد شخص من نوع `deleted` صفوف المحتوى عندك. وقد يصل الحذف قبل أول
نسخة عندك من المحتوى، فيجب أن يرفض محفّز الإدراج النص أو يمسحه أيضا: يدرج الفحص
صفا لمعرّف جديد، ثم الصف نفسه لمعرّف جديد آخر تحت شاهد `deleted`. وتحت الشاهد
لا يُحسب رفضا إلا `RAISE` من محفّزك برمز خارج الفئة 23. والقيد الذي يرفض صفا
يكتبه الفحص لا يثبت شيئا وليس خطأك: يقال إن ذلك الجدول لم يثبت، ومثله الجدول
الذي أعمدته أضيق من المعرفات المتمايزة، أو الذي لم تُجب قاعدة البيانات عنه.

أعمدة الشاهد هي `id` و `tenant_id` و `account_id` و `external_id` و
`subject` (`content` أو `person`) و `kind` (`deleted` أو `withheld` أو
`protected` أو `suspended`) و `network_at` و `received_at` و `handled_at`
و `lifted_at` و `post_key` و `created_at` و `updated_at`. تستلم `on_network_deletion` القيم `network` و
`account` و `external_id` و `kind` و `when`. لا تخزّن شيئا. SQL يمسح
كائنا واحدا:

```text
    update place_notes
        set body = '', cleared_at = now()
        where tenant_id = NEW.tenant_id
          and account_id = NEW.account_id
          and external_id = NEW.external_id;
```

نوع التفاعل الخاص صف في `conv_private_kinds`. أمر النسخ يستبدل
`00000000-0000-7000-8000-00000000f101` بـ uuid جديد. يرفض الفحص uuid تدرجه
وحدة مثبّتة أخرى. العمودان اللذان تدرجهما هما `id` و `kind`. يجب أن يكون النوع أيضا معرّف
`INTERACTION_KINDS`. النوع العلني، كإشارة أو رد وصل علنا، لا يُدرج.
الاحتفاظ بالنص الخاص بعد انتهاء أجله يحتاج سجل موافقة. صف له أجل صالح
يبقى حتى ذلك الأجل. لا تستنتج صفة حساسة ولا تخزّنها.

أعط كل جدول `created_at` و `updated_at`، وللثاني محفّزه
(`before update ... execute function kazsocial_touch_updated_at()`) كما في القالب.

### ما تلزمك المنصة بمحوه أو إيقافه

خمسة أمور قد تطلبها شروط المنصة. أعلن ما يخصك أو ارفعه، والنواة تمحو وتوقف.

| قاعدة المنصة | ما تفعله أنت | ما تفعله النواة |
|---|---|---|
| حُذفت رسالة | أبلغ عن نوع معلن `EventEffect.DELETES`، أو ارفع `ContentGone(message)` من الإرسال. وبلا خطاف، وصّل `deletions` (تسأل النواة). | تمحو كلماتها والمسودات المصنوعة منها وبطاقات الموظفين، وتنهي الرد المنتظر عليها. |
| حُذف حساب شخص أو طلب محوه | أبلغ عن نوع معلن `EventEffect.DELETES_PERSON`. وينادي المشغل `runtime.host.erase_person(ctx, account_id, external_user_id)`. | مثل ذلك لكل رسائله، واسمه ومعرّفه. ويبقى طلب الإيقاف والحظر. |
| سحب المالك موافقته | ارفع `kazsocial.kernel.errors.ConsentWithdrawn(message)` من `fetch_new` أو الإرسال أو `reconcile`. وينادي المشغل `runtime.host.erase_account(ctx, account_id)`. | مع `ConsentWithdrawn` يُغلق الربط نهائيا ويُبلّغ الموظفون ويُمحى ما خُزّن كما سبق. والربط من جديد ينشئ حسابا جديدا. |
| لا يُحفظ المحتوى إلا مدة محددة | اضبط `CONTENT_MAX_AGE = timedelta(days=30)` على صنف المحوّل. | تمحو من نفسها كلمات الرسائل الأقدم وما صُنع منها. |
| يجب أن يعتمد شخص ما يخرج | أرجع من `check` القيمة `FloorVerdict(floor_id, False, reason, needs_person=True)`. | ينتظر الرد حتى يعتمده شخص. |

**نسخة احتياطية مستعادة.** قائمة المحو تُبنى من فهرس قاعدة البيانات، فجداولك فيها
ولا تضيف الوحدة شيئا. ويلزم كل جدول مفتاح أساسي، فالقائمة ترفض ما ليس له.

**سحب الموافقة.** ارفع `ConsentWithdrawn` فقط حين تقول المنصة نفسها إن المالك سحب موافقته. الرمز المنتهي، أو أي جواب لا يقول ذلك، هو `CredentialsRefused` ولا يمحو شيئا: يسجل صاحب الحساب دخوله من جديد ويبقى الحساب نفسه.

الربط المسحوبة موافقته يُغلق نهائيا. يُدوَّن الجواب أولا، ومن تلك اللحظة لا يُرسل للحساب شيء ولا يُستقبل. وصف الحساب هو الربط: يُعلَّم، ويصير `disconnected`، ومن حينها ترفض قاعدة البيانات أي رسالة جديدة أو إرسال جديد أو تغيير يعيد فتحه، ومنه حفظ نسخة قديمة (`PolicyRefused`، `conversations.account.closed`). ولا يهم أي تسجيل دخول أُعطي له الجواب. ولا تُسأل المنصة شيئا من خلاله: قبل أن ينادي كودك منصة لحساب ما، كقارئ دوري أو `deletions`، نادِ `conversations.ports.require_open(account)`. ثم يُمحى كل ما كتبه الناس فيه، شخصا شخصا ورسالة رسالة؛ وما انقطع أو تعذر يتمّه العامل في موعده. وتنال كل رسالة شاهد حذف لمحتواها.

وربط حساب المنصة نفسه من جديد ينشئ حسابا جديدا بمعرّف جديد (`first_connection_id` يسمّي الأول). وينتقل ما يخص حساب المنصة: من طلب الإيقاف أو حُظر أو قُيّد، وما قالت المنصة إنه حُذف، وما نُشر هناك، وأي رسائل المنصة لها رد أو رد محجوز؛ فلا تنال تلك الرسالة عملا ولا ردا ثانيا. لذلك احفظ ما يخص ربطا واحدا (رمزا أو سرا أو صفا من جدولك) بمعرّف الحساب، لا بمعرّف الحساب في المنصة.

و`ContentGone` من الإرسال تُدوَّن بالطريقة نفسها ثم تُمحى كلمات الرسالة. والإرسال الذي يتعذر عليه تدوين أي من الجوابين يبقى غير منتهٍ لا مرفوضا: تُسأل دالتك `reconcile` عنه من جديد. وحيث لا تستطيع الجواب يُبلَّغ موظف أن النتيجة مجهولة، ولا يُعرف الجواب إلا حين تقوله المنصة من جديد. الحساب المفصول لا يستقبل رسالة جديدة، لكن الحذف الذي يصله يُنفّذ، وما يُخزّن له حينها معرّفات فقط: لا اسم ولا اسم مستخدم ولا كلام من المنصة. وفصل الحساب يدويا لا يمحو شيئا ويُرجع عنه تسجيل دخول جديد؛ أما `erase_account` فيمحو ما خُزّن قبل أن يبدأ ويترك الحساب كما هو: افصله أولا إن لم يجز أن يدخل جديد. ولا يُمس أي حساب آخر للمنظمة. وجداولك تتبع `conv_network_deletions` كما في أي حذف.

**رسالة بلا صاحب.** `external_user_id` الفارغ لا يسمّي أحدا. تُخزّن الرسالة بلا شخص ولا اسم ولا معرّف ظاهر، وطلب الإيقاف فيها لا يُسجّل على أحد، ولا تنال تلك الرسالة عملا ولا ردا. أبلغ دائما بمعرّف صاحب الرسالة في المنصة.

**مدة الحفظ.** لحد كل شبكة مهلته الخاصة (30 ثانية في المرة)، والذي يفشل أو لا
ينتهي لا يؤخر التالي، ويُمحى الباقي في مرة لاحقة. و`CONTENT_MAX_AGE` مدة `timedelta` موجبة، وإلا رفضها فحص الوحدة و`build_runtime`. يُحسب العمر من وقت تخزين الرسالة. يطبقها العامل في موعد مسح النص الخاص المنتهي، حتى والحساب أو الوحدة متوقفان. يمحو نص الرسالة والمسودات والبطاقات والآثار المصنوعة منها، واسم ومعرّف شخص ليست له رسالة أحدث. ولا يحفظ أي تحفّظ قانوني هذه. ولا يُقال إن الرسالة حُذفت: التعديل الذي تبلّغ به المنصة لاحقا يُخزّن كلمات جديدة. الرد المنتظر ينتهي ويُبلّغ الموظفون بالسبب. وعمود في جداولك ينسخ كلمات أو أسماء أنت من يمسحه.

**اعتماد شخص.** `needs_person` ليس نعم ولا لا، ولا يزيد الأمر إلا شدة. يسري مهما قال إعداد الاعتماد في المنظمة أو ملفها أو التدفق، ومنه `none`، عند القرار وعند آخر فحص قبل الإرسال وفي الاعتماد المحجوز. السياسة التي تعتمد بلا صوت لا تُحسب. وأي قاعدة ترفض تبقى رافضة. و`allowed` صحيحة مع `needs_person` صحيحة حكم خاطئ يرفض. والإرسال الذي لا رسالة يجيبها لا يوجد من يُسأل عنه، فلا يخرج.

**قاعدة عن الكلمات.** حكم `needs_person` قد يسمي في `check` فحص إشراف، مثل
`"impersonation"`. عندها يسأل الحاكم نموذج الإشراف عن كلمات نسخة المسودة
نفسها. ولا يخرج الإرسال بلا شخص إلا بجواب واضح «لا مشكلة» لكل قاعدة تنتظر.
لا نموذج، أو فشل، أو مهلة، أو فحص مجهول، أو نسخة فيها إضافات (قالب أو
تصويت)، أو قاعدة تنتظر بلا `check`: يقرر شخص.

### عمل خاص بك على جدول زمني

ضع `JOBS` في `jobs.py` بجانب بيانك؛ يجده وقت التشغيل دون تغيير في النواة.

```text
from kazsocial.kernel.jobs import Job, JobRun

async def _tidy(ctx, run: JobRun) -> None:
    adapter = run.parts.get("adapters", {}).get("place.network")
    if adapter is None:
        return
    ...                      # قطعة واحدة محدودة من العمل لهذه المنظمة
    run.bookmark = "..."     # تعود إليك في الخطوة التالية

JOBS = (Job("place.tidy", 3600, _tidy, option_id="place.network"),)
```

- يلزمك الفحص بـ: اسم و `option_id` تحت بادئتك، و `every_s` لا يقل عن 60،
  و `step(ctx, run)` غير متزامنة.
- تعمل الخطوة لمنظمة واحدة في المرة، على عامل واحد، ولها 60 ثانية. والخطوة
  الفاشلة تنتظر أطول كل مرة، إلى ساعة، ولا توقف مهمة أخرى. اجعلها آمنة للإعادة.
  وتعمل للمنظمات التي شغّلت الخيار.
- `run.parts` يحمل `database`، ولوحدتك: `adapters` (بمعرّف الشبكة، مهيأة كما في
  وقت التشغيل) و `http` (العميل المثبت) و `secrets` (`put` و `resolve` و `delete`،
  فقط حيث يبدأ الغرض ببادئتك). وليس فيه مخزن وحدة أخرى.
- **المهمة تسأل ولا ترسل أبدا.** الطلب الذي يمكن أن يكتب يُرفض؛ قل
  `delivers_nothing=True` في تجديد رمز أو استعلام يُرسل بـ POST. الإرسال للحاكم.
  وهذا في عميل النواة وحده (انظر ما لا تستطيع النواة إيقافه).

### دفتر الأثر والإذن والحاكم

KazSocial ينادي `Governor.decide` ثم `Governor.permit`. ذلك الإذن وحده يصل
إلى محوّلك. المحوّل لا ينشئ `Permit` أبدا. ثم ينادي KazSocial
`EffectService.perform`. ذلك النداء يفحص مفتاح الإيقاف الشامل، ويسجّل
القصد في الدفتر، ويشغّل إجراءك، ويسجّل النتيجة. النتيجة غير المعروفة لا
تُعاد. وحدتك تنفّذ الإجراء. حتى يُوصَّل `reconcile` يرفع `NotWired`. عندما
يُوصَّل يرجع `EffectResult`، ويجوز أن يكون `outcome` هو `unknown`. جواب
المصالحة لا يدخل الدفتر إلا عبر
`journal_reconciliation(result, checked_by=...)` في
`kazsocial.modules.effects.ports`: `done` حدث، و`refused` لم يحدث، و`unknown`
ما زال لا يستطيع الجزم ولا يكون سببا لإعادة الإرسال أبدا. الإجراء
لا يبني إذنا. يفحص الإذن الذي مرّره KazSocial بـ `Permit.allows`:

`permit.action` هو معرف الإجراء الذي أطلق. طريقة المحول المربوطة بإجرائك
وبإجراء مشترك (`place.reply` و `conversations.reply`) تتلقى تصريحا لأيهما جرى،
فاقبل كل معرف تربطه.

التصريح يدوم ثواني ولا يتجاوز نهاية الاعتماد الذي يقوم عليه. المحول الذي ينتظر
أي شيء بعد فحصه (رمز وصول، أو إعداد، أو عدّ الطلبات) يفحصه من جديد قبل خروج
الطلب مباشرة. إن انتهى فلم يخرج شيء: ارفع
`RefusedBeforeEffect` مع `reason="could_not_tell"`، فيبقى الرد ويعاد.

المحول الذي يتعذر عليه كتابة سجله الخاص لجواب المنصة (صف في دفتر وحدتك) يرفع
`NotRecorded` من `kazsocial.kernel.errors`: يبقى صف الدفتر مبدوءا ويُسأل
`reconcile` من جديد. لا تبلغ `REFUSED` لذلك أبدا.

يرسل المحول النص المعتمد ولا يضيف إليه شيئا: لا توقيعا ولا سطر إفصاح ولا
رابطا. وما تشترطه المنصة في كل رسالة مكانه المسودة، حيث يراه المراجع قبل أن
يعتمد.

**ما توقفه النواة أثناء إرسال محوّلك.** أرسل كل طلب عبر `config["http"]`،
العميل الذي تعطيه النواة. أثناء نداء يحمل إذنا يرفض ذلك العميل، قبل أن يخرج
شيء:

- كتابة توصل شيئا، ما لم تتأكد النواة عند خروجها أن الإرسال ما زال مسموحا
  وتسأل النواة قاعدة البيانات مرة لكل كتابة، بعبارة واحدة: عن المؤسسة
  والحساب وما قالته المنصة عنه أو عن الرسالة ومفاتيح الإيقاف والاعتماد ونسخة
  المسودة وطلب الشخص التوقف وتقييده، ونافذة الرد أو القالب للإرسال الخاص،
  والتدفق، وأن وضع الأزمة والدائرة ومفاتيح الوحدات والخيارات لم تتغير منذ
  التسليم (فإن تغيّر شيء منها انتظر الإرسال وسُئل الضابط من جديد). أما قواعد
  المنصة وساعات الهدوء وفترات التعتيم والسقوف والحصص والمواضيع والإشراف وشروط
  التدفق فتُسأل قبل ذلك، عند التسليم، ولا تُعاد هنا. وعدم الجواب خلال خمس ثوان رفض؛
- أي طلب بعد انتهاء الإذن، بالساعة الحقيقية؛
- أي طلب آخر يمكنه الكتابة بعد طلب لم يأته جواب قاطع (انتهاء المهلة، أو اتصال
  انقطع أو إلغاء قبل قراءة الجواب كله، أو 5xx)؛
- طلبا يمكنه الكتابة مطابقا لطلب أُجيب بنجاح (2xx) أو بتحويل في هذا النداء.
  المطابقة تعني الطريقة والرابط والجسم، والرؤوس التي تسمي عملية أو جزءا
  (`Content-Range` و `Upload-Offset` و `SOAPAction` و `X-Amz-Target` و
  `X-HTTP-Method-Override`). وبيانات الاعتماد ليست جزءا منها، فلا
  يُعيد الرمزُ المجدد الإرسال: رأس `Authorization`، ورمز البوت في المسار
  (`/bot123456:…`، ويبقى رقم البوت)، وكل حقل في الرابط أو النموذج أو المستوى
  الأعلى من JSON اسمه `access_token` أو `refresh_token` أو `api_key` أو
  `apikey` أو `client_secret` أو `password` أو `authorization`. أما الحقل المسمى
  `token` أو `secret` أو `sig` أو `signature` فلا يكون اعتمادا إلا حين لا يحمل
  الطلب شيئا من ذلك، أو حين يكرر القيمة التي في `Authorization`؛ وإلا فهو يسمي
  عملية، وقيمتان كتابتان. فإن كنت تسجل الدخول بحقل كهذا مع اعتماد آخر أيضا،
  فلا تُعد إرسال الطلب أبدا برمز مجدد. وبعد 4xx يجوز أن يخرج الطلب نفسه ثانية، فيعمل
  تجديد رمز منتهٍ ثم الإعادة.

الحالة التي ليست 4xx ولا نجاحا (2xx) ولا تحويلا (301 و302 و303 و307 و308) تُبقي
الكتابة غير معروفة، كما تفعل 5xx.

الطلب يمكنه الكتابة ما لم تكن طريقته GET أو HEAD أو OPTIONS. وطلب POST لا ينشر
ولا يرسل ولا يغيّر شيئا يراه أحد، مثل رفع ملف أو تحضير آخر أو تجديد رمز أو
استعلام عن حالة، يقول ذلك بـ `OutboundRequest(..., delivers_nothing=True)`. فلا
يُلزم حينئذ إلا بالإذن. اضبطه على كل جزء من رفع ملف، وعلى كل خطوة لا تفعل إلا
تحضير الإرسال، وحين تجيب المنصة عن الخطأ بالحالة 200. بدونه يُرفض الطلب المطابق
الثاني (قد يحمل جزآن من ملف البايتات نفسها)، وضياع جوابه يوقف بقية النداء،
ونجاحه يعني أن النداء لا يمكن أن يُرفض بعده. ولا تضبطه أبدا على طلب يوصل شيئا.

الرفض `RefusedBeforeEffect` حين لا يمكن أن يكون طلب يقدر على الكتابة قد فعل شيئا
(لم يخرج أي منها، أو أُجيب كل منها بـ 4xx)، و`DeliveryUnknown` فيما عدا ذلك. دعه
يمر. إن التقطته وأبلغت بالنجاح فلن تصدقك النواة: يُسجَّل النداء مرفوضا أو غير
معروف. وبعد كتابة بلا جواب، يُسجَّل الرفض الذي تبلغه أو ترفعه غير معروف أيضا،
حتى لا يُرسل شيء مرتين.

**متى أُجيب أي طلب يقدر على الكتابة بنجاح فلا رفض بعده.** أرجع `DONE`، وإلا
سُجلت النتيجة غير معروفة، ولو أُجيب طلب لاحق بـ 4xx. وجواب التحويل (301 و302
و303 و307 و308) يُعدّ نجاحا كهذا: قد تكون المنصة كتبت قبل أن تشير إلى مكان آخر.
ولا يكون رفضا إلا حين يتبع العميل نفسه 307 أو 308 بالطلب نفسه فيرفضه الهدف
بـ 4xx.

**بعد النداء لا يُكتب شيء.** المهمة التي تبدؤها داخل إرسال تحتفظ بحارس ذلك
الإرسال. وبعد أن يعود الإرسال يجوز لها أن تقرأ، ويُرفض كل طلب منها يقدر على
الكتابة، ولو كان الإذن ساريا. ابدأ المهمة طويلة العمر، مثل حلقة تجديد رمز،
خارج الإرسال.

**الإرسال يخرج في النداء نفسه.** لا تسلّمه إلى طابور أو عامل خاص بك: لا ترى
النواة ما يرسله ذاك، ولا متى. والنداء الذي يبلغ `DONE` بلا كتابة عبر
`config["http"]` لا يُفعل به إلا تسجيل تحذير.

**ما لا تستطيع النواة إيقافه.** طلب بعميل آخر أيا كان، أو بـ `config["http"]`
خارج النداء المأذون. إرسال بطريقة GET. إعادة يختلف جسمها أو رابطها، كمفتاح
تكرار جديد أو فاصل multipart جديد في كل مرة. إرسال ثانٍ غير مطابق. قراءة مهملة
لجواب 4xx أو لجواب 200 يبلغ عن خطأ. ووحدة مؤذية: فهي تعمل في العملية نفسها مع
النواة وتقدر على ما تقدر عليه. الوحدات القادمة من غرباء تحتاج عملية خاصة بها،
وهي غير موجودة بعد.

**قبل استعمال أي وحدة يراجعها شخص غير مؤلفها.**

يجوز لـ `reconcile` الموصولة أن تجيب `unknown` كل مرة: هذا هو الجواب الصحيح
لمنصة لا سبيل فيها للبحث عن إرسال. لا تخمن أبدا من الزمن المنقضي.

```python runnable
def outward_action(permit: object, ctx: object, action: str, network: str, account: str) -> str:
    """The module's action. KazSocial issued the permit and journals the call.

    This function does not construct a Permit. It uses Permit.allows for the
    tenant, the action, the network, the account and the expiry. Return
    ``refused`` when the permit does not cover this call. An unknown outcome
    is not retried here. ``NetworkPort.reconcile`` raises NotWired until wired.
    """
    from datetime import datetime, timezone

    from kazsocial.kernel.permit import Permit

    tenant = getattr(ctx, "tenant_id", None)
    if not isinstance(permit, Permit) or tenant is None:
        return "refused"
    if permit.allows(tenant, action, network, account, datetime.now(timezone.utc)):
        return "action"
    return "refused"


def demo_journal() -> None:
    """No permit refuses. A permit that does not match refuses.

    A covering permit acts, and the runtime issues it: this block does not
    construct one.
    """
    from uuid import uuid4

    from kazsocial.kernel.ids import TenantId

    tenant = TenantId(uuid4())

    class Ctx:
        tenant_id = tenant

    assert outward_action(None, Ctx(), "place.publish", "place.network", "account") == "refused"
    assert outward_action(object(), Ctx(), "place.publish", "place.network", "account") == "refused"


if __name__ == "guide_example":
    demo_journal()
```

`publish` ينادي `outward_action` قبل أن يلمس HTTP. انظر
[src/kazsocial/kernel/permit.py](../src/kazsocial/kernel/permit.py) و
[src/kazsocial/modules/effects/permit.py](../src/kazsocial/modules/effects/permit.py).

الجواب الناقص يرفض. الحاكم ينادي `NetworkPort.check`. إذا رفع ذلك النداء،
بما فيه `NotWired`، يرفض الحاكم: لم يستطع قراءة قواعد الشبكة.
`floors` يرجع `NetworkFloor` واحدا لكل معرّف في `FLOORS`. `check` يرجع
`FloorVerdict` واحدا لكل معرّف في `FLOORS`، ولا معرّفا آخر. `allowed`
بقيمة false يرفض، ما لم يضبط الحكم `needs_person` ([ما تلزمك المنصة بمحوه أو
إيقافه](#ما-تلزمك-المنصة-بمحوه-أو-إيقافه)). الاستثناء ليس سماحا. الصف الفارغ جواب فقط عندما يكون
`FLOORS` فارغا، وهذه الخطوة تسمح عندئذ. هاتان الطريقتان، و `capabilities`،
لا ترفعان `NotWired`. قيمة تساوي الحد في `settings.py` مسموحة. القيمة
الأكبر تجاوز. لا يستطيع الملف إطفاء قاعدة.

للقاعدة أن تقرأ `answered_kind` و `answered_at` و `reply_window_open` و
`person_blocked` بـ `getattr(proposed, name, None)`. تقرؤها النواة من التخزين،
فوق ما وضعه المنادي. وغيابها (None أو فارغ) يعني أنها غير معروفة: والقاعدة التي
تحتاج إحداها ترفض. ويعرض فحص الوحدة على قواعدك هذه الحقائق كلها معروفة
ومقبولة، ثم ينزع واحدة كل مرة: القاعدة التي ترفض قيمة سيئة لحقيقة وتسمح حين لا
تكون مخزنة تُرفض.

إذا رفضت المنصة قبل أن يخرج شيء وحدّدت وقتا، فارفع
`RefusedBeforeEffect(message, reason="rate_limited", not_before=when)`. ينتظر الرد
وتُسأل كل البوابات من جديد. وتبقى المحاولة المرفوضة مسجّلة، صفا في
`conv_publications` حالته `failed` ومعه رسالتك، وتكتب المحاولة اللاحقة صفا آخر.
لا ينتظر الرد أكثر من 24 ساعة من محاولته الأولى.
والوحدة التي ترفض قبل أن يخرج شيء لأن قراءة فشلت ترفع
`RefusedBeforeEffect("The read failed. تعذّرت القراءة.", reason="could_not_tell")`، فيبقى العمل. ومسك السجلات بعد
إرسال مؤكد لا يرفع أبدا: الرسالة خرجت، فسجّل ما تستطيع وأرجع `DONE`.

القواعد تأتي من صفحات المنصة نفسها. اكتب الصفحة والتاريخ في ملاحظات
التصريح. التصريح الذي يسجّل صفحته وتاريخه هكذا:

```text
Declaration("place.floor.one_rule", B("One rule", "قاعدة واحدة"),
            "Stated at https://example.invalid/terms, read 1 January 2027.")
```

قواعد إكس في [docs/08-modules.md](08-modules.md) ليست قائمة تُنسخ إلى شبكة أخرى. التوصية ليست قاعدة إلا إذا اخترت القراءة الأشد، وقلت ذلك
في الملاحظات.

قراءة واحدة لما تتركه صفحة الشبكة مفتوحا. صفحة لا تذكر رقما ليست إعدادا.
عندما تذكر صفحتان رقمين، استخدم الأصغر وقل ذلك في الملاحظات. لا تنسخ قواعد
شبكة أخرى. واجهة خاصة تسميها المنصة، بلا نافذة وبلا قبول على الصفحات التي
فتحتها، نوع تفاعل خاص وإجراء إرسال ليس علنيا. لا تخترع النافذة. لا تعد
إعلان `conversations.floor.private_opt_out`. `start_connect` و
`finish_connect` يبقيان `NotWired` حتى تذكر صفحة المنصة نفسها المعاملات.
كلمة المرور ليست إعدادا. `fetch_new` يبقى `NotWired` حتى يكون لديك نداء
الاستطلاع الذي ذكرته المنصة. `delete` إجراء علني عندما يرى الجمهور الحذف.
محفّز SQL يمسح النسخة. طريقة الحذف في بايثون ترفع `NotWired` حتى تُوصَّل.
الفحص يثبت SQL. `options_on` يسمي معرّف الوحدة وكل إجراء علني غير موقوف والخيار الذي يحكم كل
إجراء مشترك تربطه الوحدة.
خيار الجدول والمساعد الخالص يبقيان خارج القائمة. خيار لا يزال وهما يجوز
ذكره. تطبيق الملف، وفحصه قبل الكتابة، وفحص الوحدة، يسمي كل واحد بالإنجليزية
والعربية. الرمز `option_not_wired`. التنبيه ليس رفضا. القدرة ليست نافذة
حتى يُوصَّل الخيار. ملف تعريف يشغّل شبكة يسجّل شروط المنصة باللغتين، مع
تاريخ القراءة وصفحة `https://`. الفحص يرى أن الصفحة سليمة وأن تاريخا مكتوب.
لا يستطيع أن يثبت أن الصفحة للمنصة نفسها. شخص يؤكد ذلك. وقناة الموظفين تسمي
معرّف القناة وإجراءاتها العلنية، ولا خيار جدول.

**حين تتعذر قراءة شروط المنصة** (الصفحة ترفض، أو تحتاج دخولا ليس لك)، قل ذلك
في تنبيه ملف التعريف باللغتين، واضبط `terms_read = false` على ذلك التنبيه،
واحجز كل إجراء يعتمد عليها (`HELD`)، ولا تنشر الوحدة. لا تكتبها من الذاكرة
أبدا.

**ساعات الهدوء التي تؤجّل.** جواب `HOLD` ليس رفضا. ينتظر الرد، ويقول
`Decision.not_before` متى تنتهي ساعات الهدوء. ثم يُقرَّر من جديد ويُرسل مرة
واحدة إن كان كل شيء ما يزال يسمح به؛ والرد المعتمد يحتفظ باعتماده ولا يستهلك
محاولة. وللانتظار حدُّ «ليس قبل» نفسه الذي للمنصة
(`kernel.effects.MAX_DEFER_S`)، محسوبا من أول تأجيل ومسؤولا عنه قبل كل محاولة
لاحقة أيا كان القرار حينها؛ وبعده ينتهي الرد مرفوضا. ويُخبَر الموظفون في كل
طريق يُترك فيه رد مؤجّل. وينتهي التأجيل حين يبدأ الرد ينتظر اعتماد شخص: الوقت
الذي يأخذه الشخص لا يُحسب، والتأجيل اللاحق يبدأ حدا جديدا. والاعتماد الذي
تنتهي مدته ورده المعتمد ينتظر الإرسال لا يرسله. الرفض يغلب التأجيل: ساعات الهدوء المضبوطة على
التخطي أو المسودة فقط، وفترة التعتيم، والأزمة القائمة ترفض، أيّ قاعدة جاءت
أولا. وقاعدة مساحة العمل لا تنطبق إلا على مساحتها. والليلة التي تتجاوز منتصف
الليل تتبع يوم الأسبوع الذي بدأت فيه. ووضع المراقبة يحتاج إلى اعتماد شخص،
واعتماد ذلك الشخص يترك الرد يخرج؛ أما السياسة التي لا تحتاج إلى شخص فلا.

### تشغيل الوحدة

الملف الذي يُشحن مع الوحدة يشغّل معرّف الوحدة وكل إجراء علني غير موقوف.
الإجراء المشترك الذي تربطه، مثل `conversations.reply`، يشغّله الخيار الذي
يحكمه (`conversations.approval.reply`). وأضف أي خيار يحتاجه طريق الوحدة، مثل
نموذج محلي: العينة تذكر `model.provider.ollama`. الوحدات التي تطلبها تعمل لأن
البيان يقول ذلك. القواعد ليست تحت
`options_on`. المعرّفات الموقوفة ليست هناك أيضا. خيار الجدول ليس إجراء؛
اتركه.
العينة هي
[templates/network/kazsocial_place_network/profiles/place.profile.toml](../templates/network/kazsocial_place_network/profiles/place.profile.toml).
ملف تعريف يشغّل شبكة يجب أن يضبط `governor.circuit.default` و
`governor.public_approval` في ذلك الملف، و`governor.private_approval` أيضا إذا
كان للوحدة فعل إرسال خاص. العينة تستخدم `open` و
`required`. قيم الدائرة المسموحة هي `open` و `allowlist` و `closed`.
قيم الاعتماد المسموحة هي `none` و `required`. والدائرة تحدد من يستخدم
الوكيل:

- `open`: كل من كتب، إلا من في قائمة الحجب. ويجوز لصف دائرة أن يضيف حدا
  يوميا لكل شخص. يعدّ رسائل الشخص التي سُمح بها، كل رسالة مرة واحدة مهما
  تكررت محاولة ردها.
- `allowlist`: الأشخاص ووسوم الأشخاص الذين يسميهم صف دائرة فقط. وبلا صف
  لا تقبل أحدا.
- `closed`: مثلها، ويجوز أيضا لعضو في الجهة أن يستخدمها إذا سمح الصف
  بالأعضاء. ومن كتب على الشبكة ليس عضوا، فبلا صف لا تجيب أحدا ممن كتب.
  والعضو الذي يطلب ردا يُحكم له بصفته حين يُرسل الرد المعتمد لاحقا، ما دام
  عضوا نشطا.

ملف التعريف لا يستطيع أن يسرد أشخاصا، فالجهة الجديدة التي تطبّق ملفا بدائرة
`allowlist` أو `closed` لا تستطيع الرد أبدا. وفحص الوحدة يرفض مثل هذا الملف
حين يربط `ACTION_METHODS` ردا (`in_reply_to` أو `person` أو `conversation`)،
ويسمي `governor.circuit.default`. والجهة التي تريد دائرة أضيق تحفظ `Circuit`
بالنداء `runtime.governor.save_circuit(ctx, circuit)`
(من `kazsocial.modules.governor.ports`: `Circuit` و `CircuitId` و `CircuitMode`
و `UseKind`؛ صف لكل حساب متصل ولكل استخدام)، ثم تضبط الوضع. والحفظ من جديد
يبدّل كل حقول ذلك الصف ويرجع معرّف الصف المحفوظ، وهو الأول دائما. وإضافة وحدة لا
تغير أبدا إعداد دائرة ضبطته الجهة من قبل. و `governor.private_approval` قيمته
`none` أو `required`. وهو للرد الخاص ما يكونه `governor.public_approval` للرد
العلني. وإذا لم يُضبط يُرفض الإرسال الخاص. ويجوز لتدفق أن يشترط الاعتماد فوق
ذلك، ولا يرفعه أي تدفق. وملف تعريف القناة لا
يضبطهما: القناة ترسل البطاقات وفق إعدادات حاكم الجهة، التي يضبطها ملف
شبكتها أو الجهة نفسها. ملف تعريف لا يشغّل شيئا
يُرفض. عنوان التواصل المراقب مدخل، `place.contact.email`، معلن
بـ `value_type` قيمته `email`. `inputs` مفتاح في أعلى الملف. لا تضعه تحت
`[settings]`. الجهة تقدمه عند التثبيت. نمط الرمز العام
يبقى `[A-Za-z0-9_.]+`. البريد يُفحص كبريد، في بايثون وفي SQL، ولا يُقبل
بتوسيع ذلك النمط.

التنبيه جدول `[[notices]]` فيه `en` و`ar` و`source` اختياري و`terms_read`
اختياري. و`terms_read` هو اليوم الذي قرأت فيه صفحة المنصة (`"2026-12-17"`)، أو
`false` حين لم تستطع. ومتى صار خيار في محولك موصولا ويستطيع الإرسال رفض فحص
الوحدة ملف التعريف (`platform_terms_unread`) إذا قال تنبيه `false`، أو إذا لم
يسجل أي تنبيه يوما في ملف شبكة أو في ملف يستشهد بصفحة `https://`. ولا يستطيع
الفحص أن يثبت صدق اليوم. يذكر `source` أين
قُرئت القاعدة: عنوان صفحة أو مسار مستند. يجوز أن يحمل الملف عدة تنبيهات.
والملف الذي يشغّل شبكة يحتاج تنبيها واحدا على الأقل يختلف فيه `en` عن `ar`،
وفي كل منهما تاريخ قراءة الشروط مكتوبا داخله، ويكون `source` فيه صفحة المنصة
بعنوان `https://`. مسار مستند لا يكفي لهذا التنبيه. ويسمي الفحص ما ينقص كل
تنبيه. وهذا تنبيه كامل:

```toml
[[notices]]
en = "The platform's developer terms were read on 17 December 2026."
ar = "قُرئت شروط المطورين للمنصة في 17 ديسمبر 2026."
source = "https://example.com/developer-terms"
terms_read = "2026-12-17"
```

`PROFILES` في `profiles.py`، بجانب `kinds.py`. كل عنصر `Declaration`:
المعرّف، وعنوان بالإنجليزية والعربية. المعرّف هو الملف `profiles/<id>.toml`.
`title_en` و `title_ar` في الملف هما عنوان التصريح. يحمّل الفحص الصف
والملفات. ملف ليس في الصف يُرفض. عنصر في الصف بلا ملف يُرفض. ملف يشغّل
معرّفا موقوفا، أو يطفئ قاعدة، أو يسمي معرّفا غير معروف، أو يضبط رقما فوق
الحد في `settings.py`، يُرفض كما يُرفض ملف مدمج.

### أجوبة يحتاجها الباني

كل جواب هو القراءة الواحدة التي يقبلها الفحص.

**إضافة وحدة إلى جهة لها ملف تعريف.** ناد
`add_module` في `kazsocial.modules.profiles.services.profiles`:
`add_module(module_id, profiles, modules, registries, tenant_id, write, *,
query, profile_id=None, options_on=None, settings=None, supplied=None,
existing_modules=None, existing_options=None)`. `profiles` هو
`load_registered(modules)`، و `registries` هو
`registries_at_start(modules)`. `query(sql)` يشغّل عبارة واحدة ويرجع نصها:
الخدمة تطلب
`kazsocial_tenant_settings_json(<معرّف الجهة>)::text` و
`kazsocial_tenant_option_choices_json(<معرّف الجهة>)::text`. `write(sql)`
يستلم العبارة؛ تشغيلها خطوتك. و `add_module` متزامنة: كلتا الدالتين دالة عادية لا `async`، وتنادي
`query(sql).strip()`. والملف الذي يعلن `inputs` يحتاج كل واحد منها في
`supplied`، وإلا رُفض النداء. ملف بداية الشبكة يطلب `place.contact.email`
(ببادئة نسختك مكان `place.`)، و `add_place` أدناه يمرره. ومع قاعدة بيانات افتح
اتصال مالك قاعدة البيانات:

```python database
def add_one(
    owner: str, tenant_id: str, module_id: str, supplied: dict[str, object] | None = None,
) -> None:
    """Add a module to an organisation that has a profile, as the database's owner."""
    import json

    import psycopg

    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import add_module, load_registered

    modules = find_modules()
    with psycopg.connect(owner) as connection:  # one transaction for all of it

        def query(sql: str) -> str:
            value = connection.execute(sql).fetchone()[0]
            return value if isinstance(value, str) else json.dumps(value)

        add_module(
            module_id, load_registered(modules), modules, registries_at_start(modules),
            tenant_id, query, query=query, supplied=supplied,
        )


def add_place(owner: str, tenant_id: str) -> None:
    """The network starter's profile asks for one value, a contact address."""
    add_one(owner, tenant_id, "place.network", {"place.contact.email": "ops@example.com"})
```

داخل وقت التشغيل يقرأ المحوّل جداوله ويكتبها بـ `database.read(ctx, work)` و
`database.transaction(ctx, work)`، و `work` دالة تأخذ الجلسة. وكلتاهما غير
متزامنة، فليستا ما تأخذه `add_module`.

المثال أدناه يزيّف `query` بنص إعدادات الملف لأنه لا يشغّل SQL. مفتاح
ضبطته الجهة مسبقا لا يُكتب مرة أخرى،
بما في ذلك `governor.circuit.default` و `governor.public_approval`.
المثال يضيف وحدة إلى جهة طبّقت `profiles.company`:

```python runnable
def demo_add_module() -> None:
    """Add one module to an organisation that already has a profile."""
    import json

    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import add_module, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    written: list[str] = []

    def query(sql: str) -> str:
        """The organisation's settings and choices, as the database returns them."""
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        return json.dumps([
            {"key": key, "value": value}
            for key, value in profiles["profiles.company"].settings
        ])

    resolved = add_module(
        "i18n", profiles, modules, registries,
        "00000000-0000-7000-8000-000000000010", written.append, query=query,
    )
    assert resolved.id
    assert "kazsocial_add_module" in written[0]
    assert "governor.public_approval" not in written[0]


if __name__ == "guide_example":
    demo_add_module()
```

`apply_profile` بالشكل نفسه:
`apply_profile(profile, profiles, modules, registries, tenant_id, write,
reset=False, supplied=None)`. `reset` يبدل كل خيار وحدة وكل خيار.
`supplied` يملأ المدخلات التي يعلنها الملف. بعد الإضافة، الإذن والدفتر هما
مثال `outward_action` أعلاه، والإشارة المختلقة التي يجلبها المحاكي هي
المثال العملي في القسم 4.

```python runnable
def demo_apply_profile() -> None:
    """Apply one profile to an organisation. The input it declares is supplied."""
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.government"], profiles, modules, registries,
        "00000000-0000-7000-8000-000000000010", written.append,
        supplied={"privacy.residency.region": "sa"},
    )
    assert "kazsocial_apply_profile" in written[0]


if __name__ == "guide_example":
    demo_apply_profile()
```

**الوسائط الفارغة.** الفحص ينادي كل طريقة نقية بقيم فارغة:
`body` هي `b""`، و `headers` و `query` هما `{}`، و `secret` هو `""`، وكل
وسيطة أخرى `None`. وينادي كل طريقة منفذ أخرى بقيم واقعية، من أنواع المنفذ
نفسها حيث يوجد نوع، وبعميل HTTP يسجّل تحت مفتاح الإعداد `http`. الوهمي
يرفع `NotWired` في الحالتين، قبل أن يستخدم العميل. الطريقة الموصولة تجيب؛
لا ترفع `NotWired` أبدا، والطريقة النقية لا ترفعه إطلاقا.

**شبكة موسومة موصولة كلها.** حين يكون خيار المحوّل نفسه `WIRED`، يجوز أن تبقى
الطريقة التي ليس لمنصتك نداء لها `self._not_wired()`، دون خيار وهمي خاص بها.
ويرفض الفحص ذلك إذا كان للطريقة خيار خاص، أو ربطها `ACTION_METHODS`، أو كانت
`fetch_new` ولم يكن الإدخال `webhook`. والطريقة المتروكة ترفض وقت التشغيل، ولا
تُحسب منجزة أبدا.

**معرّف الخيار في `NotWired`.** هو `option_id` لصنف المحوّل، لا معرّف خيار
الطريقة نفسها. `self._not_wired()` يفعل ذلك. خيار الطريقة قد يبقى موجودا،
من أجل حالته.

**`accept_challenge` و `receive`.** كلتاهما نقية. بلا مصافحة،
`accept_challenge` يرجع `None`. وعندما لا يوجد ما يُقرأ، `receive` يرجع
`()`. لا ترفعان `NotWired`، ولا تدّعيان أن ويب هوك تُحقّق.

**رأس الويب هوك.** قالب الشبكة يقرأ `x-place-secret`، اسم العينة؛ أمر النسخ
يترك الكلمة الموصولة كما هي (أدناه)، فغيّرها إلى رأس المنصة. يرجع false
عندما يغيب الرأس، أو يكون فارغا، أو فراغا، أو موجودا بلا إثبات: الوهمي بلا
فحص توقيع، فلا يقبل شيئا. عندما لا يكون للمنصة ويب هوك وارد، أبق ذلك
الرفض ولا تخترع رأسا. قالب القناة يستلم السر المحلول كوسيطة `secret` ولا
يقرأ رأسا.

**أنواع النتيجة.** `fetch_new` يرجع
`FetchResult(interactions, cursor=None)`. و `publish` و `reply` و
`send_private` و `delete` و `reconcile` ترجع
`EffectResult(outcome, effect_id, external_id=None, detail="")`. `outcome`
هو `Outcome.DONE` أو `Outcome.REFUSED` أو `Outcome.UNKNOWN`: رفض القاعدة هو
`REFUSED`، ومهلة بعد خروج الطلب هي `UNKNOWN`، لا طلب ثان. وهي في
`kazsocial.modules.conversations.ports` و `kazsocial.kernel.effects`. لا تعرّف نوع
نتيجتك الخاص؛ الفحص يرفضه.

**ما يدين به إرسالٌ نتيجته `DONE`.** أرجع في `external_id` المعرّف الذي أعطته
المنصة لكل منشور ورد عام، وأرجعه كذلك من `reconcile`. فطلب التوقف الذي يرد على
منشور يُطابَق بذلك المعرّف. وإذا خرج منشور بلا معرّف فلا يستطيع KazSocial أن
يعرف أي كلمة «توقف» عامة ترد عليه، فيصير من يومها كل رد عام يقول توقف على منشور
لا يعرفه، في ذلك الحساب، إلغاءً لاشتراك كاتبه. والشبكة التي لا تعطي معرّفات
أبدا لا تحبس بهذا ردود أحد: من كتبوا الكلمة وحدهم يُلغى اشتراكهم.

```python runnable
def demo_results() -> None:
    """fetch_new returns FetchResult. An action returns EffectResult."""
    from uuid import uuid4

    from kazsocial.kernel.effects import EffectResult, Outcome
    from kazsocial.modules.conversations.ports import FetchResult

    page = FetchResult(interactions=())
    assert page.cursor is None
    refused = EffectResult(outcome=Outcome.REFUSED, effect_id=uuid4())
    assert refused.external_id is None
    unknown = EffectResult(outcome=Outcome.UNKNOWN, effect_id=uuid4(), detail="timed out")
    assert unknown.outcome is Outcome.UNKNOWN


if __name__ == "guide_example":
    demo_results()
```

**مفتاح منع التكرار.** `content.extras["effect_id"]` في الإرسال هو معرّف صفه في
دفتر الأثر. أعطه المنصة مفتاحا لمنع التكرار إن كانت تأخذ مفتاحا. وهو نفسه في كل
محاولة للإرسال الواحد، ولإرسال آخر معرّف آخر. وأرجعه `effect_id` في
`EffectResult`.

**من أين تقرأ القاعدة أو الطريقة إعدادا مخزّنا.** لا من `Context`: السياق
يحمل الجهة والمساحة والفاعل واللغة والأثر والأذونات، ولا إعدادات. مع قاعدة
بيانات، يضع `build_runtime` (و `build_registry`) قارئا `SettingReader` في
`config["settings"]` لكل محوّل، محصورا في وحدة ذلك المحوّل:

`async def value(self, ctx: Context, setting_id: str) -> SettingValue`

يجيب بما ينطبق على الجهة التي في `ctx`: القيمة المخزّنة، أو `default` المعلن
عندما لا يُخزَّن شيء، أو `None` عندما لا يُعلن أصل. كل نداء يقرأ التخزين،
فالتغيير يراه النداء التالي. يرفع `SettingRefused` (وهو `RefusedBeforeEffect`)
لمعرّف غير معلن أو لا يحق لوحدتك قراءته، ولقيمة مخزّنة خارج الحدود أو النوع
المعلن، ولقراءة فشلت. لا تمسكه لتستعمل قيمة أصلية. القراءة الفاشلة تحمل السبب
`setting_unreadable`: دعه يخرج من طريقتك، ولو كانت إرسالا، لأن التشغيل يُبقي
العمل ويعيد المحاولة. أي سبب آخر رفض ينهي العمل. والطريقة التي تفشل قراءتها
الخاصة ترفع أيضا، ولا تجيب بالنفي أبدا. غياب القارئ من الإعداد يعني أن شيئا لم
يُقرأ: ارفض. تقرأ وحدتك إعداداتها، وإعدادا تعلنه وحدة أخرى
بقيمة `shared=True` عندما يتطلب بيان وحدتك تلك الوحدة. وبعد تطبيق الملف يغيّر
عضو يحمل `settings.manage` واحدا منها بـ `profiles.settings.change`: وتُرفض
قيمة خارج تصريحك أو أخف مما يضبطه الملف. القيمة التي لا نوع
معلن لها ولا حد هي رمز `[A-Za-z0-9_.]+`، فلا تحمل مسافات. يجوز لـ `check`، طريقة
القواعد، أن تنتظر هذا القارئ، وأن تقرأ ما تحمله جداولك والمخزن من قبل؛ ولا
تنادي خدمة خارجية.

الحد الذي يجوز للجهة خفضه إعداد يكون رقم المنصة فيه هو `maximum` و `default`.
البادئة تعلن `place.reply.max_chars` وتنفّذه قبل أن ترسل:

```python runnable
def demo_setting_limit() -> None:
    """Read the organisation's limit through the port, and refuse past it.

    ``build_runtime`` puts the reader in ``config["settings"]``. This block
    stands in for it: one organisation stored 20, and 500 is the default.
    """
    import asyncio
    from uuid import uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.errors import RefusedBeforeEffect
    from kazsocial.kernel.ids import TenantId

    def organisation() -> Context:
        return Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()),
            trace_id="limit",
        )

    stricter, other = organisation(), organisation()

    class Stored:
        """The runtime passes the real reader instead."""

        async def value(self, ctx, setting_id):
            assert setting_id == "place.reply.max_chars"
            return 20 if ctx.tenant_id == stricter.tenant_id else 500

    settings = Stored()

    async def reply(ctx, text: str) -> str:
        limit = await settings.value(ctx, "place.reply.max_chars")
        if len(text) > limit:
            raise RefusedBeforeEffect("Too long. أطول من الحد.", reason="reply_too_long")
        return "send it"

    assert asyncio.run(settings.value(stricter, "place.reply.max_chars")) == 20
    assert asyncio.run(reply(other, "x" * 21)) == "send it"  # nothing stored: 500
    try:
        asyncio.run(reply(stricter, "x" * 21))
    except RefusedBeforeEffect as exc:
        assert exc.reason == "reply_too_long"
    else:
        raise AssertionError("past the organisation's limit")


if __name__ == "guide_example":
    demo_setting_limit()
```

لا يوجد وقت تشغيل خلف فحص الوحدة. يضع قارئا بديلا في
`config["settings"]`. يجيب القارئ كل `default` معلن (ويجيب `maximum` لإعداد بلا
`default`، كما يضبطه ملف تعريف)، ثم ينادي الفحص
الطرق الموصولة مرة أخرى بأشد قيمة لكل إعداد محدود (`minimum`، أو
`maximum` إن لم يكن له حد أدنى). وعند أشد قيمة يجوز للطريقة أن ترفض، بإرجاع
`Outcome.REFUSED` أو برفع `RefusedBeforeEffect`، وقبل أن تكتب أي شيء إلى
المنصة فقط. مفتاح `settings` محجوز: يعطي الفحص قارئه هو، ولو قدم `for_check`
قاعدة بيانات، ويتجاهل مفتاح `settings` منك. ما زال `for_check` يستطيع تقديم
مفاتيح أخرى، مثل محاك.

ويشغّل الفحص استقبالك أيضا، وعلى الاستقبال الموصول أن يكتمل: يسمي الحساب
والشبكة اللذين سُئل عنهما ونوع تفاعل معلنا، ولا يرفع شيئا. ثم ينادي كل إجراء
مربوط بتصاريح لا تغطي النداء. لا يخرج أي طلب قبل فحص التصريح، مهما أرجعت
الطريقة بعد ذلك. والطريقة الموصولة غير النقية ترجع ما يقوله منفذها، مهما
قال توضيح الإرجاع في طريقتك؛ وتوضيح لا يمكن اختباره، مثل `Any`، لا يُحكم
عليه، والطريقة النقية لا يُفحص منها إلا ما يقوله هذا الدليل عنها. واستطلاع
أو استقبال ويب هوك موصول يرفع `NotWired` أو `CredentialsRefused` أو
`ConsentWithdrawn` أمام بدائل الفحص فشل. ويجب أن يُخزَّن الويب هوك الموقّع
ثم يُجاب بحالة نجاح. ولا يشغّل الفحص البث. والوحدة التي لا تجيب أبدا، مثل
`message_arrives` لا ترجع، تعلّق الفحص: أوقفه بنفسك.

**ما لا يثبته الفحص.** لا يثبت أن الإرسال الواحد يخرج مرة واحدة، ولا أن محولك
ينظر في الإذن ثانية بعد الانتظار، ولا أن كتابتين متزامنتين في قاعدة البيانات
آمنتان (النسخة وحذفها)، ولا لمن الرسالة حين لا يقول مثالك الموقّع. والفحص
الخالي من المشكلات ليس دليلا على شيء من هذه. يراجعها شخص غير مؤلف الوحدة.

**`for_check`.** `@classmethod` اختيارية على المحول ترجع قاموسا بمفاتيح
الإعداد التي تحتاجها وحدتك وحدها، مثل
`{"place.simulator": PlaceSimulator()}`. الفحص يقدم مسبقا `http` (عميل لا
يفتح مقبسا ويجيب بالحالة 200)، و `base_url` (`http://127.0.0.1`)، و
`allow_private` (true)، و `now` (1700000000)، و `timeout_s` (10.0)، و
`settings` (القارئ البديل). ولا يستبدل أيا منها بما تقدمه، باستثناء واحد:
`http` من `for_check` منك، مثل محاكيك، يحل محل العميل، وتعد طلباته بالطريقة
نفسها: `request` فيه دالة غير متزامنة، وكل ما ترسله يمر بها. وعلى كائن لا يقبل
سمة جديدة (`__slots__`) لا تنادِ غير `request`: لا يرى الفحص ما ترسله دالة أخرى،
فيرفض أن يشهد للمحول (`stand_in_unobserved`). وحين يشغّل طرقك
يستعمل الفحص مفاتيح `for_check` لوحدتك وحدها لا لأي وحدة أخرى؛ ابدأ مفاتيحك
ببادئة وحدتك. ويعدّ الطلبات الخارجة عبرها أيضا. و `build_runtime` لا ينادي `for_check`: عند التشغيل تأتي
مفاتيح محولك من `module_config`، وخدمات وقت التشغيل التي تعلنها تأتي من
`runtime_needs` (التركيب المدعوم، أدناه).

**إثبات الاستطلاع الأول.** لشبكة تُستطلع و `fetch_new` فيها موصولة، اجعل
`for_check` يرجع أيضا `message_arrives`، وهي دالة من محاكيك:

```text
def message_arrives(external_account_id: str) -> str:
    """One new message arrives for this account. Returns its external_id."""
```

يستطلع الفحص بلا مؤشر، ويحتفظ بالمؤشر الذي أرجعته كما هو، وينادي
`message_arrives` ثم يستطلع ثانية: يجب أن تصل تلك الرسالة. ثم يستطلع مرة بلا
جديد، ويناديها ثانية ويستطلع: يجب أن تصل الثانية أيضا. ولا يُحسب إلا ما خزّنه
ذلك الاستطلاع نفسه، فأعط كل رسالة معرفا خاصا بها: إن كان للرسالتين معرف
واحد قال الفحص إن الثانية لم تثبت. وبلا `message_arrives`
يقول الفحص إن هذا لم يثبت، ولا يرفض الوحدة.

**ما يعيره الفحص.** محول الشبكة أو القناة لا يحتاج إلى أي شيفرة من أجل الفحص.
كل مفتاح لا يقدمه `for_check` منك يوضع له بديل:

- `database`: لا يخزن شيئا. الجملة على جدول مسمى في `fixtures.ROWS` تجد ذلك
  الصف، وغيرها لا يجد شيئا. صرّح بكل عمود تطلبه جملتك: الصف الذي ينقصه عمود
  لا يوجد، فلا صف حقيقي ينقصه عمود. و `execute` يعدّ صفا واحدا لجدول مصرّح
  به ولا شيء لغيره؛ و `execute_many` يعدّ كل صف من صفوفه بالقاعدة نفسها.
- `connection`: طريقة القناة تأخذ `ChannelConnection` كاملا لخيارك. في
  `secret_refs` منه `bot_token` و `webhook_secret`، ويحلّان في الخزنة البديلة.
  سمّ أي مرجع أو إعداد آخر في `fixtures.py`، مثل
  `CONNECTION = {"secret_refs": ["app_token"], "settings": {"team": "made-up"}}`.
- `secrets`: كل مرجع يحل إلى قيمة مختلقة واحدة. وتعمل أيضا `put` و `rotate`
  و `delete` و `destroy_version` و `seal_value` و `open_value`، فيجري تجديد
  الرمز؛ والقيمة التي وضعت أو دورت هي ما يحل بعدها.
- `store` و `journal` و `flows` و `objects`: النداءات التي تعلنها `runtime_needs` منك فقط.
  `get_account` و `get_interaction` و `get_person` تجيب بسجلات كاملة من أنواع
  منافذها، على شبكتك.
- `http`: الحالة 200. و`HTTP_ANSWER` واحد يجيب كل طلب تطلبه الوحدة، أيا كانت
  طريقته ومساره، فضع في ذلك الجسم الواحد كل حقل يقرؤه أي منها. صرّح به في
  `fixtures.py`:

```python
ROWS = {"place_tokens": {"token_ref": "00000000-0000-7000-8000-0000000000aa"}}
HTTP_ANSWER = {"status": 200, "body": {"messages": [{"id": "made-up"}]}, "headers": {}}
```

المحاكي الذي لا يجيب إلا عن معرفات يعرفها يجب أن يعرف ما يرسله الفحص:
الحساب `harbour-account` (المعرف الظاهر `harbour`)، والشخص `person-harbour`،
والمحادثة `thread-harbour`، والمنشور `post-0` أو `post-1`، وكل وسيطة نصية أخرى
هي اسمها متبوعا بـ `-harbour`، مثل `in_reply_to_external_id-harbour`. المنصة
التي لا تقبل إلا عنوانا من شكلها تعلن عنوانا مختلقا واحدا في `fixtures.ADDRESS`:
يرسل الفحص إليه بدل `person-harbour` أو `thread-harbour`، ويرسل من الحساب الذي
يسميه `SIGNED_WEBHOOK` عندما يسمي ذلك الثابت حسابا.

**وحين تحتاج الطلبات أجوبة مختلفة،** مثل قراءة قبل إرسال، فأعط الفحص عميلك:
يرجعه `for_check` تحت `http`. وفي قالب الشبكة عميل كهذا في `simulator.py`:

```python runnable
class PlaceAnswers:
    """An HTTP client with its own answer for each request, for ``for_check`` and tests.

    ``answers`` maps (method, path) to a JSON body. A request with no answer
    gets 404. It opens no socket.
    """

    def __init__(self, answers: dict[tuple[str, str], object]) -> None:
        self.answers = answers

    async def request(self, ctx: object, request: object) -> object:
        import json
        from urllib.parse import urlsplit

        from kazsocial.modules.security.ports import OutboundResponse

        del ctx
        asked = (request.method, urlsplit(request.url).path)  # type: ignore[attr-defined]
        found = self.answers.get(asked)
        return OutboundResponse(
            status=404 if found is None else 200, headers={},
            body=json.dumps(found).encode("utf-8"),
        )


def demo_answers_by_request() -> None:
    """A read and a send get different answers."""
    import asyncio

    from kazsocial.modules.security.ports import OutboundRequest

    client = PlaceAnswers({
        ("GET", "/rooms/r1/members"): {"member": True},
        ("PUT", "/rooms/r1/send"): {"id": "made-up-1"},
    })

    async def run() -> None:
        read = await client.request(None, OutboundRequest(
            method="GET", url="https://example.invalid/rooms/r1/members"))
        sent = await client.request(None, OutboundRequest(
            method="PUT", url="https://example.invalid/rooms/r1/send", body=b"{}"))
        missing = await client.request(None, OutboundRequest(
            method="GET", url="https://example.invalid/other"))
        assert read.body == b'{"member": true}'
        assert sent.body == b'{"id": "made-up-1"}'
        assert missing.status == 404

    asyncio.run(run())


if __name__ == "guide_example":
    demo_answers_by_request()
```

```python
@classmethod
def for_check(cls):
    return {"http": PlaceAnswers({
        ("GET", "/rooms/r1/members"): {"member": True},
        ("PUT", "/rooms/r1/send"): {"id": "made-up"},
    })}
```

انسخ الصنف إلى حزمة محولك أو أبق `simulator.py`. وحين لا يكتمل نداء يسمي الفحص
الطريقة، وعميل من أجاب (بديل الفحص أم عميل `for_check` منك)، وطريقة كل طلب
ومساره، ورمز الرفض وتفصيله.

منفذك الخاص لا يعار: قدمه من `for_check`.

**مرجع رمز الوصول.** الحساب المتصل لا يحمل رمزا؛ الشبكة تحفظ الرموز في
الخزنة. جدول وحدتك الخاص، بمفتاح الحساب، يحمل مرجع `secret://<uuid>`.
المحوّل يُبنى بخريطة الإعداد: `SecretStorePort` تحت المفتاح الذي يستخدمه
التركيب (`secrets` في إثبات وقت التشغيل) و `HttpClientPort` تحت `http`.
وجدولك الخاص يُقرأ عبر `DatabasePort` تحت المفتاح `database`. حلّل المرجع، ثم `await store.resolve(ctx, ref)`، ثم ناد `reveal` على القيمة.
أرسل النص في الرأس فقط. وحين تأخذ المنصة الرمز في مسار الرابط فاعرف ما
يحجب: العميل المثبت يحجب مقطع المسار الذي يبدأ بـ `/bot` (`/bot<token>`)،
والمقطع الذي طوله 16 حرفا أو أكثر وفيه رقم، وكل مقطع طوله 32 حرفا أو أكثر.
ويسقط الاستعلام وبيانات المستخدم من الروابط التي يسجلها. والرمز الأقصر من ذلك
في المسار يسجل كما هو. لا تنشر وحدة تضعه هناك.

**قيمة لحساب واحد ليست سرا،** مثل عنوان خادمه. ليس في KazSocial إعدادات لكل
حساب: الإعداد للجهة كلها، و`module_config` للتثبيت كله، وعمود النص الحر في
جدولك يُعد محتوى يجب أن يمحوه الحذف. ضع القيمة في الخزنة واحفظ مرجعها، كما في
الرمز. والقيمة من قائمة ثابتة يجوز أن تكون عمودا عليه CHECK بقيم حرفية.

```python runnable
def demo_account_value() -> None:
    """One account's own value that is not a secret, such as its server's address.

    It goes in the vault. Your table keeps the reference, keyed by the account.
    """
    import asyncio
    from uuid import uuid4

    from kazsocial.modules.security.ports import SecretRef, SecretRefId, SecretValue

    class Vault:
        """Stands in for ``config["secrets"]``: the same two calls."""

        def __init__(self) -> None:
            self.held: dict[object, SecretValue] = {}

        async def put(self, ctx, name, value, *, purpose):
            ref = SecretRef(SecretRefId(uuid4()))
            self.held[ref.id] = value
            return ref

        async def resolve(self, ctx, ref):
            return self.held[ref.id]

    async def run() -> None:
        secrets, account_id = Vault(), uuid4()
        ref = await secrets.put(
            None, f"place-server-{account_id}",
            SecretValue("https://example.invalid"), purpose="network")
        stored = ref.uri()  # this string goes in your table
        assert stored.startswith("secret://")
        value = await secrets.resolve(None, ref)
        assert value.reveal() == "https://example.invalid"

    asyncio.run(run())


if __name__ == "guide_example":
    demo_account_value()
```

ثلاثة أسماء متشابهة. `store.resolve(ctx, ref)` هي الطريقة الوحيدة التي يقرأ
بها المحول سرا؛ ليس للمخزن `reveal`. و `value.reveal()` طريقة على
`SecretValue` التي ترجعها `resolve`. أما `reveal_connection(ref)` فليست من
مخزن الأسرار: هي للكائن الصغير الذي يقرأ منه محول قاعدة البيانات نص اتصاله،
قبل أن توجد قاعدة بيانات تحمل خزنة. والمحول لا يناديها أبدا.

**SQL من محولك.** شغله عبر `DatabasePort` في `config["database"]`. الجلسة
محصورة بالجهة التي في `ctx`. الوسائط `%s`، لا نص يلصق بالجملة، والصف `dict`
بأسماء الأعمدة:

```python
async def work(session):
    row = await session.fetch_one(
        "select token_ref from place_tokens where account_id = %s", (account_id,))
    return None if row is None else row["token_ref"]

found = await self.config["database"].transaction(ctx, work)
```

وللجلسة أيضا `fetch_all` و `execute` التي ترجع عدد الصفوف.

**ماذا ترجع `HttpClientPort.request`.** `OutboundResponse`: `status` (عدد
صحيح)، و `headers`، و `body` (بايتات)، و `peer_ip`، و `elapsed_ms`. اقرأ
رؤوس `x-ratelimit-*` منها. المهلة ترفع `ConfigError`؛ أمسكها وأرجع
`Outcome.UNKNOWN`، لا إعادة.

**`ConfigError` ليس رفضا.** كل استثناء من الإرسال غير `RefusedBeforeEffect`
يسجل `unknown`، ولا شيء يعيده على غير هدى. حين تعرف أن شيئا لم يغادر الجهاز
(رمز مفقود، أو قيمة لا يبنى منها طلب) ارفع
`RefusedBeforeEffect` برسالة و `reason`.

```python runnable
def demo_response() -> None:
    """HttpClientPort.request returns OutboundResponse."""
    from kazsocial.modules.security.ports import OutboundResponse

    response = OutboundResponse(
        status=200, headers={"x-ratelimit-remaining": "9"}, body=b"{}",
    )
    assert response.status == 200
    assert response.headers["x-ratelimit-remaining"] == "9"
    assert response.body == b"{}"


if __name__ == "guide_example":
    demo_response()
```

**`FloorVerdict.reason`.** هو `Bilingual` أو `None`. الرفض يجوز أن يسمي
قاعدته باللغتين. والسماح يجوز أن يتركه `None`. ولا يحتفظ
KazSocial بهذه الكلمات، في رسالة خاصة كانت أم عامة، لأنها قد تقتبسها. يُخزَّن
عنوان القاعدة المعلَن ويُخبر به بدلا منها، ويُخبر الموظفون بمعرّف القاعدة. فاكتب
في عنوان القاعدة ما ينبغي أن يقرأه الشخص.

```python runnable
def demo_reason() -> None:
    """FloorVerdict.reason is a Bilingual or None."""
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.modules.conversations.ports import FloorVerdict

    silent = FloorVerdict("place.floor.one_rule", True)
    assert silent.reason is None
    refused = FloorVerdict(
        "place.floor.one_rule", False, Bilingual("Not allowed.", "غير مسموح."),
    )
    assert refused.reason is not None
    assert refused.reason.ar == "غير مسموح."


if __name__ == "guide_example":
    demo_reason()
```

**`options_on` لخيار موصول ليس إجراء علنيا.** `options_on` يشغّل ما يجوز
تنفيذه. اذكر معرّف الوحدة وكل إجراء علني غير موقوف، وللإجراء المشترك الذي
تربطه الخيارَ الذي يحكمه (`conversations.approval.reply`). الإجراء المتروك
يُرفض عند الإرسال. وإذا كانت وحدتك ترسل رسائل خاصة، فاذكر أيضا الخيار الذي
يحكم ذلك الإجراء (`conversations.approval.send_private` للإجراء المشترك؛
و`send_private` ليس إجراء علنيا). `fetch_new` ليس إجراء: اتركه خارجا. وخيار
الجدول والمساعد الخالص يبقيان خارجا أيضا. قناة الموظفين تذكر معرّف قناتها
وإجراءاتها العلنية، ولا خيار جدول.

قد يجيب الفحص و `apply_profile` بأن
`conversations.approval.reply` (أو `.publish`) "غير موصول بعد. تشغيله لا يجعله
نافذا". هذا عن الخيار نفسه: أما انتظار الرد العلني لشخص فيقرره
`governor.public_approval`. أبق المعرف في `options_on`، فهو ما يجيز إرسال
الإجراء المشترك.

**`start_connect` و `finish_connect`.** «حتى» بوابة، لا منع. أبق كليهما
`NotWired` قبل قراءة صفحة المنصة؛ وعندما تذكر المعاملات، وصّلهما بها. كلمة
المرور ليست إعدادا أبدا.

**حفظ حساب أو شخص من جديد.** لا يعيد `save_account` وصل حساب مخزَّن، ولا يستبدل
مرجع سر خطاف الويب المخزَّن، إلا إذا كان `connected_at` فيه أحدث من المخزَّن. اجعله
وقت الآن عندما تعيد الوصل أو تغيّر سرا. ولا يرفع `upsert_person` أبدا `never_reply`
ولا التقييد، والحفظ الذي `last_seen` فيه أقدم لا يغيّر اسم الشخص. والربط الذي أغلقه
سحب الموافقة لا يُحفظ ثانية أبدا: اربط بمعرّف جديد.

**كيف ترسم الشاشات منصتك.** أعلن `CONNECT` على محولك فتظهر المنصة في شاشة
الموظفين وحدها: عنوانها هو `title_en` و `title_ar` لوحدتك. ومن دونه لا تعرض
الشاشة طريقة للربط.

```python
CONNECT = ConnectForm(
    sign_in=False,  # True: تعمل start_connect و finish_connect
    keys=(
        ConnectField("external_id", Bilingual("Box number", "رقم الصندوق")),
        ConnectField("token", Bilingual("Token", "الرمز"), secret=True),
    ),
)
```

تسمي `keys` ما تقرؤه `connect_with_keys`. والحقل المعلَّم `secret` يُكتب ككلمة
مرور، وأنت تضعه في الخزنة. ولا تطلب `verify_token`: تضيفه النواة.

**منصة بلا صفحة دخول** (رمز من لوحتها، أو كلمة مرور بوت). اترك
`start_connect` و `finish_connect` غير موصلتين، ووصّل `connect_with_keys` و
`renew_token`. ليستا مجردتين، فلا يعددهما جدول الطرق المولَّد في القسم 5. في
`connect_with_keys` اسأل المنصة عن صحة القيم، وضع كل سر في الخزنة
(`SecretStorePort.put`)، واحفظ بـ `save_account` وأعد الحساب؛ وعند أي فشل لا
تحفظ شيئا. تناديها النواة من `AccountConnectService`
(`kazsocial.modules.conversations.services.accounts`) التي تفحص حق الموظف وتكتب
سطر التدقيق:

```text
AccountConnectService(runtime.registry, runtime.store, runtime.host.open_webhook)
    .connect_with_keys(ctx, network_id, workspace_id, keys)
```

- سمِّ معرف الحساب لدى المنصة `keys["external_id"]`: ترفض النواة حسابا مربوطا
  من قبل.
- تضيف النواة `keys["verify_token"]`، كلمة أنشأتها. المنصة التي تطلب مثلها
  تعرضها مرة واحدة؛ احفظها `webhook_challenge_ref`.
- مع `INTAKE = "webhook"` تفتح النواة بعدها عنوان الخطاف، وتنادي `disconnect`
  عندك إن تعذر. فوصّل `disconnect` أيضا.
- `renew(ctx, account_id, token=...)` في الخدمة نفسها تنادي `renew_token`.

يبنيها تطبيق الويب ويخدمها (`POST networks/{network_id}/accounts/keys`
وأخواتها)؛ و `build_runtime` وحده لا يبنيها. و `webhook_address` فيها هو المفتاح:
العنوان الذي يُعطى للمنصة هو `<العنوان العام>/v1/hooks/x/<المفتاح>`.
ويبين [examples/line](../examples/line) النصف الآخر: جدولا خاصا بك
لمرجع الرمز (لا الرمز أبدا) يُقرأ عند كل إرسال: `save_token_ref` في
[محوّله](../examples/line/kazsocial_line_network/adapters/network.py).

**`send_private` وإشارة مباشرة.** `conversation_external_id` هو المعرّف
الخارجي للمحادثة المخزّنة (الخيط): `ReceivedInteraction.conversation_external_id`
الذي أبلغت به عند الإدخال. ليس معرّف الحالة الأصل، وليس `in_reply_to_id`.
أبلغ معرّف خيط المنصة (محادثة، دردشة) في ذلك الحقل. بدور الربط
`conversation` يمرر وقت التشغيل ذلك المعرّف المخزّن؛ وبدور `person` يمرر
المعرّف الخارجي للشخص بدلا منه. اربط الدور الذي يخاطبه محوّلك.

**التدفق الذي يجيب رسالة خاصة.** يرسل `flows.answer` الإجراء
`conversations.reply` وهو علني: على تفاعل خاص يرفض تشغيله
(`flows.visibility`). و `flows.send_private` هو `action_id` الذي يرسل
`conversations.send_private`. أول تدفق يطابق التفاعل هو الذي يعمل، فاجعل لكل
تدفق `interaction_kind`:

```python
from kazsocial.kernel.ids import new_id
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus

flow = Flow(
    id=FlowId(new_id()), name="Answer private messages", status=FlowStatus.ACTIVE,
    trigger_id="flows.interaction", action_id="flows.send_private",
    approval=FlowApproval.AUTOMATIC, network_id="place.network",
    interaction_kind="place.private_note",
)
```

`AUTOMATIC` لا يضيف قاعدة خاصة بالتدفق: يبقى القرار لـ
`governor.private_approval`، وملف القالب يضبطه على `required`. و
`FlowApproval.POLICY` يسمي سياسة اعتماد واحدة: التدفق النشط بها وبلا
`approval_policy_id` مرفوض.

`place.private_note` هو النوع الخاص الذي يعلنه قالب الشبكة، والقالب لا يرسل
خاصا بعد. أضف `("conversations.send_private", "send_private", "conversation")`
إلى `ACTION_METHODS`، واكتب `send_private` وصلها، وأعلن `private_messages=True`
في `capabilities`، وضع `conversations.approval.send_private` في `options_on`
بملف التعريف. و [examples/line](../examples/line) مرسل خاص كامل.

**أين كلمات الرسالة الخاصة.** في `conv_interactions.text`؛ لا تحفظ نسخة في
جدول لك. بلا سجل موافقة تفرغ KazSocial ذلك العمود حين ينتهي عمل الاستقبال على
الرسالة، ومنه رد ما زال ينتظر الاعتماد، وفي موعد لا يتجاوز `text_expires_at`.
فوجود `''` هناك بعد ذلك متوقع. ولإثبات أن الحذف يمسح الكلمات، استقبل الرسالة
ولا تشغل العامل: اقرأ النص، ثم أبلغ الحذف (`EventEffect.DELETES`)، ثم اقرأ
`''` مع الصف في `conv_network_deletions`.

قبل الإرسال الخاص، يفحص وقت التشغيل ويرفض عند أول فشل:

- الوحدة وخيار الإجراء والحساب والاتصال مفعّلة؛
- حساب التفاعل هو ما يسميه الإذن، والشخص هو كاتب التفاعل؛
- المسودة تجيب ذلك التفاعل، ومحادثتها محادثة التفاعل؛
- المحادثة تنتمي إلى هذا الحساب وهذا المعرّف الخارجي؛
- الشخص لم ينسحب وليس مقيّدا؛
- نافذة الرد: نافذة مغلقة أو غير معروفة ترفض إرسالا حرا، وقالب معتمد لهذا
  الحساب وحده يعبر المغلقة. والشبكة التي قدرتها `reply_window` هي `False`
  صراحة بلا نافذة ما لم يكن الحساب `timed`؛
- محوّل الشبكة `check` ما زال يسمح.

وحاجة هذه الفحوص إلى محادثة تتبع دور الربط. بدور `conversation` تُرفض المحادثة
الناقصة قبل الإذن، ولا تكتب صفا في الدفتر. وبدور `person` لا حاجة إليها: يمرر
وقت التشغيل معرّف الشخص الخارجي، فالمنصة التي تخاطب الأشخاص لا تحتاج محادثة
مختلقة. ونافذة الرد شرط منفصل في الدورين. لا يمر الإرسال الحر إلا إذا كانت
نافذة الحساب `none`، أو كانت `timed` ولم يأت بعد `reply_window_ends_at` في
المحادثة. وبلا محادثة لا يوجد وقت انتهاء، فالنافذة `timed` ترفض؛ و`unknown`
ترفض دائما.

**المحاكي و 127.0.0.1.** المحاكي يبقى في العملية ولا يفتح مقبسا. «على
127.0.0.1» يعني `OutboundRequest` يسمي عنوانه ذلك المضيف (مع
`allow_private=True`، كما تفعل العينة)، أو Postgres الذي يبدأه الفحص هناك.
لا يعني أن محوّلك يستمع. الاختبار يجوز أن يشغّل مستمعا على 127.0.0.1؛
المحوّل والمحاكي لا يربطان.

**رأس العينة وأمر النسخ.** أمر النسخ يستبدل الرموز الكاملة للعينة:
`PlacePort`، وكل اسم صنف يحوي `Place`، و `place_`، و `place.`، والكلمة `place`
وحدها في مضيف أو مسار. والكلمة الأطول التي تحوي اسم العينة فقط، مثل
`replace_all` أو `workplace.`، تبقى. الرمز الموصول بشرطة مثل `x-place-secret` ليس اسم
عينة ويبقى. غيّر ذلك الرأس إلى رأس المنصة، أو احذفه عندما لا يكون للمنصة
رأس. لا تبق اسما للعينة لا تستخدمه المنصة.

### ما تجيب عنه الرسالة، وإشعار الرد الآلي

الشبكة التي تأتي رسائلها العامة تحت منشور أو مقطع تنفّذ أيضًا
`AnsweredWordsPort.answered(ctx, account_id, external_id)`: كلمات المنشور أو
عنوان المقطع أو التعليق الأعلى، أربعة على الأكثر بدءًا بالأبعد. تُقرأ عند صياغة
المسودة داخل حاجز النص الخارجي ولا تُخزَّن أبدًا، ويؤخذ منشورنا من سجلنا أولًا.
ينفّذها Instagram، أما Messenger وWhatsApp فرسائلهما خاصة والسجل يحفظ ما دار
فيها. والشبكة التي تشترط أن يصرّح الرد الآلي بأنه آلي تضع
`asks_disclosure = True`، فيضيف الوكيل إشعار الشخصية بعد النموذج.

## 4. الاختبار

من البيئة التي ثُبّتت فيها حزمتك:

```text
python -m kazsocial.testing river.network
```

احذف المعرّف لفحص كل وحدة إضافة مثبّتة. يحمّل الأمر المدخل بجانب الوحدات
المدمجة، ويشغّل
[src/kazsocial/testing/network.py](../src/kazsocial/testing/network.py) أو
[src/kazsocial/testing/channel.py](../src/kazsocial/testing/channel.py)، ويطبّق
الترحيلات على Postgres جديد يستمع على 127.0.0.1، ويقرأ كل جدول من جداولك
بدور ليس مستخدما فائقا. يجب أن يستطيع Docker تشغيل
`pgvector/pgvector:pg18`. اسم الحاوية يبدأ بـ `kazsocial-module-check-`
ومعرّف جديد. يزيل الفحص الحاوية التي أنشأتها تلك الجولة فقط. لا تُستدعى
شبكة حية.

يطبع الأمر كل خطوة أنهاها، بالإنجليزية والعربية: تحميل الوحدة، تطبيق
الترحيلات على `kazsocial-module-check`، فحص أمن الصفوف بدور ليس مستخدما
فائقا، إثبات سلوك الحذف (لوحدة شبكة فقط)، والتحقق من ملفات التعريف. لا
يطبع خطوة تخطاها. إذا كان Docker متوقفا، يطبع جملة واحدة بالإنجليزية
والعربية ولا يبلغ أن الوحدة معطوبة، ولا يطبع `No problems`، ويخرج بالرمز 3:
الوحدة لم تُفحص. إذا كانت
الصورة ناقصة، يخرج برمز غير صفر ويطبع تلك المشكلة باللغتين. لا يطبع
`No problems` في تلك الجولة.

عندما تنتهي كل خطوة تنطبق ولا يُرفض شيء، السطر الأخير هو
`No problems. لا مشكلات.`

المشكلة أربعة أسطر: `problem` و `المشكلة` و `what to do` و `ماذا تفعل`.
السطر الإنجليزي نص الفحص نفسه ويسمي المعرّف أو الجدول. الأسطر الأخرى تقول
ما الخطأ وما الذي يُغيَّر. المعتاد منها:

| ما يحويه السطر الإنجليزي | ماذا تفعل |
|---|---|
| `no floors` | الشبكة تضيف `FLOORS` في `kinds.py`. قناة الموظفين لا تعلن قواعد. |
| `no network id` | الشبكة تضيف `NETWORKS` في `kinds.py`. قناة الموظفين لا تعلن معرّف شبكة. |
| `not under its prefixes` | ابدأ المعرّف ببادئتك. |
| `does not fire on kind` | استمع إلى `kind` و `lifted_at`. |
| `is not an interaction kind` | أعلن النوع الخاص في `INTERACTION_KINDS`. |
| `returned instead of raising NotWired` | ارفع `NotWired` من طريقة تنادي المنصة. |
| `did not return a FloorVerdict` | `check` يرجع `FloorVerdict` واحدا لكل معرّف في `FLOORS`. `floors` يرجع `NetworkFloor`. |
| `did not return NetworkCapabilities` | أرجع `NetworkCapabilities` من `capabilities`. |
| `intake must be` | اجعل `INTAKE` في `kinds.py` أحد `polling` أو `stream` أو `webhook`. |
| `POLL_INTERVAL_S is not` | اجعل `POLL_INTERVAL_S` عدد ثوان من 0 إلى 86400 أو احذفه. |
| `private kind uuid` | استخدم uuid جديدا. أمر النسخ يولّد واحدا. |
| `wrong port signature` | استخدم أسماء معاملات المنفذ. |
| `no 'tenant_id uuid not null'` | أضف هذا العمود. |
| `row level security not forced` | افرض أمن الصفوف. |
| `a row was visible to another organisation` | يجب أن تصفّي السياسة على الإعداد kazsocial.tenant_id. |
| `implements NetworkPort` | قناة الموظفين تنفّذ `ChannelPort` فقط. |

اختباراتك تعيش بجانب الحزمة، لا داخلها، حتى لا يستوردها الفحص. اختبارات
القالب هي `templates/network/tests/test_module.py` و
`templates/channel/tests/test_module.py`، وبجانب كل منهما
`test_simulator.py` للمحاكي. لا تفتح مقبسا.

### من القالب إلى طريق يعمل

يفحص الفحص شكل الوحدة. الطريق الذي يعمل يحتاج أيضا أن يجد وقت التشغيل محوّلك،
وربطا للإجراء الذي يشغّله.

- الطريقة تُوصَّل لكل طريقة ولكل صنف. خيار المحوّل في `options.py` حالته
  `Status.WIRED`. خيار طريقة مربوط بـ `py:<module>:<Class>.<method>` يغلب
  خيار الصنف، فتُوصَّل طريقة واحدة والبقية أوهام.
- `ACTION_METHODS` في `kinds.py` هو `(معرّف الإجراء، طريقة المنفذ، الدور)`.
  الدور أحد `in_reply_to` أو `person` أو `conversation` أو `new` أو
  `external`، ويقول أي وسيطة يمررها وقت التشغيل. الربط الناقص رفض قبل وجود
  صف دفتر أو منشور.
- معرّف الإجراء المشترك، مثل `conversations.reply`، يشغّله كل شبكة تربطه.
  ومعرّف الوحدة نفسه، مثل `place.publish`، تربطه تلك الوحدة. والقالب يعلن
  رده إجراء تدفق أيضا، فيجوز للتدفق أن يسمي `place.reply`؛ واختباره يشغّل ذلك
  المسار بإرسال محاكى.
- `build_registry(modules, registries, config)` ينشئ كل محوّل مثبّت بذلك
  الإعداد: قاعدة البيانات والخزنة وعميل HTTP وما يحتاجه محوّلك، مثل محاكي.
  ثم ينادي المضيف `registry.network(<network id>)` و `registry.binding(...)`.

علم الخيار في `options.py`؛ الخيار الجديد غير موصول:

```python
from kazsocial.kernel.options import Option, Status

Option("place.reply", "place.network", B("Reply", "رد"),
       "py:kazsocial_place_network.adapters.network:PlaceNetwork.reply",
       action="place.reply", status=Status.WIRED)
```

مثال الشبكة العملي يوصّل `fetch_new` بالمحاكي ويستقبل عبر `Host`: المحول يحل
معرّف الحساب على المنصة، والمؤشر يتقدم.

```python runnable
def demo_walkthrough() -> None:
    """Wire fetch_new, poll through Host, and keep each event's id stable."""
    import asyncio
    from datetime import datetime, timezone
    from uuid import uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId, WorkspaceId
    from kazsocial.kernel.registry import Registries, Registered, RegistryKind, registries_at_start
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, FetchResult, IntakeBatch,
        NetworkId, ReceivedInteraction, Visibility,
    )
    from kazsocial.modules.runtime.services.host import Host
    from kazsocial.modules.runtime.services.registry import AdapterRegistry
    from kazsocial_place_network.adapters.network import PlaceNetwork
    from kazsocial_place_network.simulator import PlaceSimulator

    class AlwaysOpen:
        """The organisation has the module and its network option on."""

        async def transaction(self, ctx, work):
            del ctx

            class Session:
                async def fetch_value(self, sql, args=()):
                    del sql, args
                    return True

            return await work(Session())

    class StoredConversations:
        """The few store answers one poll needs, and the batch it stored."""

        config = {"database": AlwaysOpen()}

        def __init__(self, account, registries) -> None:
            self.account = account
            self.registries = registries
            self.saved = None
            self.kept = ()

        async def get_account(self, ctx, account_id):
            del ctx
            assert account_id == self.account.id
            return self.account

        async def intake_cursor(self, ctx, account_id, stream):
            del ctx, account_id, stream
            return self.saved

        async def advance_intake(self, ctx, cursor, interactions, *, people=(), conversations=()):
            del ctx, people, conversations
            self.saved = cursor
            self.kept = interactions
            return IntakeBatch(
                cursor=cursor, interaction_ids=tuple(item.id for item in interactions),
            )

    class SimulatedPlaceNetwork(PlaceNetwork):
        """The starter with one capability wired: fetching new interactions."""

        async def fetch_new(self, ctx, account_id, cursor):
            # account_id is KazSocial's internal id. The platform wants its own.
            account = await self.config["accounts"].get_account(ctx, account_id)
            start = 0 if cursor is None else int(cursor)
            events = self.config["simulator"].fetch()
            return FetchResult(
                interactions=tuple(
                    ReceivedInteraction(
                        network=NetworkId("place.network"),
                        external_account_id=account.external_id,
                        kind="conversations.mention",
                        external_id=f"made-up-{start + index}",
                        external_user_id="made-up-user",
                        occurred_at=datetime.now(timezone.utc),
                        visibility=Visibility.PUBLIC,
                        text=text,
                    )
                    for index, text in enumerate(events)
                ),
                cursor=str(start + len(events)),
            )

    base = registries_at_start()
    extra = () if "place.network" in base.ids(RegistryKind.OPTIONS) else (
        Registered(RegistryKind.OPTIONS, "place.network", "kazsocial_place_network", None),
    )
    registries = Registries(base.entries + extra)
    account = ConnectedAccount(
        id=ConnectedAccountId(uuid4()), workspace_id=WorkspaceId(uuid4()),
        network=NetworkId("place.network"), external_id="12345", handle="made-up",
        status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
    )
    assert str(account.id) != account.external_id  # the internal id is not the platform's
    store = StoredConversations(account, registries)
    sim = PlaceSimulator()
    sim.inject("hello")
    adapter = SimulatedPlaceNetwork({"simulator": sim, "accounts": store})
    registry = AdapterRegistry(
        {"place.network": adapter}, {}, {}, {"place.network": "polling"},
    )
    ctx = Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="walkthrough",
    )
    host = Host(registry, store, None)
    assert asyncio.run(host.poll(ctx, account.id)) == 0
    assert [item.external_id for item in store.kept] == ["made-up-0"]
    assert store.saved.cursor == "1"
    sim.inject("again")
    assert asyncio.run(host.poll(ctx, account.id)) == 0
    assert [item.external_id for item in store.kept] == ["made-up-1"]
    assert store.saved.cursor == "2"

```

مثال القناة العملي يوصّل `send_card`:

```python runnable
def demo_walkthrough() -> None:
    """Wire one capability, build the registry, and send a card through it."""
    import asyncio

    from kazsocial.modules.channels.ports import Button, OutgoingCard, SentMessage
    from kazsocial.modules.runtime.services.registry import AdapterRegistry
    from kazsocial_desk_channel.adapters.channel import DeskChannel
    from kazsocial_desk_channel.simulator import DeskChannelSimulator

    class SimulatedDeskChannel(DeskChannel):
        """The starter with one capability wired: sending a card."""

        async def send_card(self, ctx, connection, chat_id, card):
            del ctx, connection
            sim = self.config["simulator"]
            sim.send_card(card.body, "made-up-draft", "1", tuple(b.label for b in card.buttons))
            return SentMessage(external_id=f"made-up-{len(sim.cards)}", chat_id=chat_id)

    sim = DeskChannelSimulator()
    adapter = SimulatedDeskChannel({"simulator": sim})
    registry = AdapterRegistry({}, {"desk.channel": adapter}, {}, {})
    card = OutgoingCard(
        title="Approve", body="hello", buttons=(Button("Approve", "approve:1"),),
    )
    sent = asyncio.run(
        registry.channel("desk.channel").send_card(None, object(), "chat", card)
    )
    assert sent.chat_id == "chat"
    assert sim.cards[0]["buttons"] == ("Approve",)

```

## 5. قناة الموظفين

قناة الموظفين هي الطريقة التي يعتمد بها الأعضاء ويتحكمون في الوكيل. ليست
شبكة عامة.

- لا `NETWORKS`، ولا أنواع تفاعل، ولا قواعد خاصة بها، ولا
  `on_network_deletion`، ولا صف في `conv_private_kinds`.
- ينفّذ المحوّل `ChannelPort` في
  [src/kazsocial/modules/channels/ports.py](../src/kazsocial/modules/channels/ports.py).
  لا ينفّذ `NetworkPort`.
- بطاقة الاعتماد رسالة بأزرار. إرسالها يمر أيضا عبر `HttpClientPort`.
  القرار صف يملكه الحاكم من قبل. محوّلك لا يحسب الأصوات.
- ربط العضو يستخدم رمزا لمرة واحدة. الاسترداد الثاني يفشل، والرمز الجديد لعضو يستبدل رمزه السابق. محاكي العينة
  ليس مخزن الربط في الإنتاج. يُظهر القاعدة:

```python runnable
class DeskChannelSimulator:
    """Approval cards and a one-time link code. A code works once."""

    def __init__(self) -> None:
        self.cards: list[dict[str, object]] = []
        self._codes: dict[str, str] = {}

    def send_card(
        self, text: str, draft_id: str, version: str, buttons: tuple[str, ...] = (),
    ) -> None:
        """Record one approval card bound to the draft version it shows.

        A card has buttons. The labels are the developer's. This records them.
        """
        if not str(draft_id).strip() or not str(version).strip():
            raise ValueError("unbound card")
        if not buttons:
            raise ValueError("card has no buttons")
        self.cards.append({
            "text": text, "draft_id": draft_id, "version": version, "buttons": buttons,
        })

    def issue_code(self, member: str) -> str:
        """A fresh code for one member. It replaces that member's earlier code."""
        import uuid

        if not isinstance(member, str) or not member.strip():
            raise ValueError("unknown member")
        self._codes = {code: held for code, held in self._codes.items() if held != member}
        code = uuid.uuid4().hex
        self._codes[code] = member
        return code

    def redeem(self, code: str) -> str:
        """The member, once. A second redeem of the same code fails."""
        member = self._codes.pop(code, "")
        if not member:
            raise ValueError("unknown code")
        return member


def demo_simulator() -> None:
    """A card stays here. A link code is spent on the first redeem."""
    sim = DeskChannelSimulator()
    sim.send_card("approve", "draft-1", "1", ("approve",))
    assert sim.cards == [{
        "text": "approve", "draft_id": "draft-1", "version": "1", "buttons": ("approve",),
    }]
    try:
        sim.send_card("approve", "draft-1", "1")
    except ValueError as exc:
        assert str(exc) == "card has no buttons"
    else:
        raise AssertionError("a card with no buttons was accepted")
    try:
        sim.send_card("approve", "", "")
    except ValueError as exc:
        assert str(exc) == "unbound card"
    else:
        raise AssertionError("a card accepted a blank version")
    first = sim.issue_code("member-1")
    second = sim.issue_code("member-2")
    assert first != second
    assert len(first) == 32
    assert sim.redeem(first) == "member-1"
    assert sim.redeem(second) == "member-2"
    try:
        sim.redeem(first)
    except ValueError as exc:
        assert str(exc) == "unknown code"
    else:
        raise AssertionError("a one-time code was redeemed twice")


if __name__ == "guide_example":
    demo_simulator()
```

مخزن الربط في الإنتاج هو `PostgresChannelLinks` في الوحدة
`kazsocial.modules.channels.adapters.store_postgres`؛ والمنفذ الذي ينفّذه هو
`ChannelLinkStore` في `kazsocial.modules.channels.ports`. الرمز الذي يُرى مرتين لا يربط أحدا.

قراءة واحدة لقناة الموظفين. قواعد القسم 2 لشبكة. قناة الموظفين لا تعلن
قواعد. صفا `no floors` و `no network id` للشبكة فقط. اطلب `storage` و
`channels` و `security` كما يفعل قالب القناة، لأن الترحيل يحتاج جدول
الجهات. `send_card` الوهمي يرفع
`NotWired` دون أن ينادي المنصة. `OutgoingCard` تحمل `buttons` ولا تحمل معرّف مسودة ولا نسخة؛ والمكتب يخزّن
المسودة والنسخة مع البطاقة. ومحاكي العينة يسجّل `draft_id` و `version` بجانب
الأزرار، ليبيّن لأي مسودة كانت البطاقة. استخدم أسماء
رؤوس المنصة. لا تبق اسما أعاد أمر النسخ كتابته والمنصة لا تستخدمه. `verify_webhook` نقية. ترجع `False` عندما يغيب السر أو رأس مطلوب أو يكون
الطابع قديما أو خاطئا، وترجع قيمة منطقية حقيقية عندما تستطيع التحقق من الطلب.
لا ترفع `NotWired` أبدا. أبق `NotWired` لوهمي صادر، مثل `send_card`. الممارسة
الأفضل ليست قاعدة إلا إذا قالت الملاحظات إنك اخترت القراءة الأشد.
`handshake` يعيد التحدي الذي تعرّفه المنصة، والطلب الفارغ يرجع `None`.
قناة الموظفين لا تضبط `INTAKE`. الوهمي لا يرسل شيئا ولا يسمي مضيفا. `OutboundRequest.timeout_s` أصله 30.0؛
أبق هذا الأصل عندما لا تذكر المنصة مهلة. لا
تخترع معدلا. رقم ذُكر كتوصية يكون حدا أقصى فقط عندما تقول الملاحظات إنك
اخترت القراءة الأشد. قيمة تساوي ذلك الحد مسموحة. لا تعلن رقما لم تذكره
المنصة. `verify_webhook` يستلم السر المحلول، لا مرجع `secret://`. قناة
الموظفين بلا مدخل بريد مراقب إلا إذا طلبته المنصة. إرسال القناة لا يأخذ
`Permit`. KazSocial يسجّل النداء في الدفتر. لا تخزّن النص الوارد على أنه شيء
قاله عضو. الملاحظات والتعليقات يجوز أن تكون بالإنجليزية. العناوين
والتنبيهات بالإنجليزية والعربية. `kernel` هو المدى `>=0.1,<1`. إصدار
الحزمة `0.0.0` ليس ذلك المدى.

**البطاقة التي زال كلامها.** تعرض البطاقة في محادثة الموظفين مسودة الرد،
وقد تنقل كلام شخص. حين يزول الكلام المخزون (حُذفت الرسالة أو عُدّلت، أو مُحي
الشخص أو طلب التوقف، أو انتهى الحق في إبقاء نص خاص) يبدّل المكتب البطاقة،
سواء قُرّر فيها أم لا، ببطاقة تقول ذلك، بلا كلامها ولا مسودة ولا أزرار.
يستدعي `update_card`، أو `delete_message` حيث لا يستطيع التطبيق التعديل.
أعلن `Capability.EDITS` للأولى و`Capability.DELETES` للثانية في `kinds.py`؛
والنوع الذي يعلن أي قدرة تُقرأ قدراته من تلك القائمة وحدها. المحوّل الذي لا
يستطيع أيا منهما يرفع `NotWired` من كليهما، أو لا يعلن أيا منهما: تبقى
البطاقة، ويُكتب الحدث `channel.card_not_cleared` ويُسجَّل تحذير، و**يحذف
المشغّل تلك الرسالة بيده في تطبيق المحادثة**. لا يوقف هذا مفتاحُ إيقاف،
لأنه يزيل الكلام فقط؛ أما الجهة الموقوفة والقناة المطفأة فينتظر عملها.
والاستدعاء الذي يفشل يُعاد في وقت مخزون، ويُترك بعد سبعة أيام مع الحدث
نفسه. ويجب أن يكون تكرار الاستدعاءين آمنا. وتحت تحفّظ قانوني يُبقي نص
البطاقة المخزون تُترك البطاقة حتى ينتهي التحفّظ؛ أما التعديل وحذف الشبكة
فلا يوقفهما تحفّظ. وما ينقله الرد المنشور نفسه على المنصة العامة خارج عن
متناول KazSocial. والبطاقة التي أُرسلت قبيل توقف العملية فلم تُسجَّل لا يمكن
العثور عليها.

### عقود القناة

هذه الجداول من الشفرة: `scripts/gen_guide_contracts.py` يكتبها،
و`tests/test_guide_contracts.py` يفشل عندما يتخلف دليل. الدليلان يطبعان الصفوف نفسها.

**الطرق.** كل طرق `ChannelPort` و`ChannelLinkStore` و`NetworkPort` بمعاملاتها.
المكتب وصندوق الإرسال يستدعيان `ChannelPort.send_message` عبر السجل: المكتب
يجيب أمرا مكتوبا، والصندوق يرسل رسالة مصفوفة. مفتاح الإيقاف يمسك الاثنين.

<!-- contract:methods -->
`ChannelPort`

```text
verify_webhook(headers: Mapping[str, str], body: bytes, secret: str) -> bool
handshake(headers: Mapping[str, str], query: Mapping[str, str], body: bytes) -> WebhookReply | None
parse_webhook(headers: Mapping[str, str], body: bytes) -> tuple[IncomingMessage, ...]
connect(ctx: Context, connection: ChannelConnection, webhook_url: str) -> ConnectionCheck
disconnect(ctx: Context, connection: ChannelConnection) -> None
health(ctx: Context, connection: ChannelConnection) -> ConnectionCheck
start_receiving(ctx: Context, connection: ChannelConnection) -> None
stop_receiving(ctx: Context, connection: ChannelConnection) -> None
register_commands(ctx: Context, connection: ChannelConnection, commands: tuple[CommandSpec, ...]) -> None
send_message(ctx: Context, connection: ChannelConnection, chat_id: str, message: OutgoingMessage) -> SentMessage
send_card(ctx: Context, connection: ChannelConnection, chat_id: str, card: OutgoingCard) -> SentMessage
update_card(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, card: OutgoingCard) -> None
edit_message(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, message: OutgoingMessage) -> None
delete_message(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str) -> None
acknowledge(ctx: Context, connection: ChannelConnection, callback_ref: str, text: str | None = None) -> None
send_file(ctx: Context, connection: ChannelConnection, chat_id: str, file: OutgoingFile) -> SentMessage
download_file(ctx: Context, connection: ChannelConnection, file: FileRef, max_bytes: int) -> bytes
send_typing(ctx: Context, connection: ChannelConnection, chat_id: str) -> None
react(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, emoji: str) -> None
start_thread(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, title: str) -> str
open_direct_chat(ctx: Context, connection: ChannelConnection, chat_user_id: str) -> str
chat_info(ctx: Context, connection: ChannelConnection, chat_id: str) -> ChatInfo
user_info(ctx: Context, connection: ChannelConnection, chat_user_id: str) -> ChatUser
delivery_status(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str) -> DeliveryReceipt
leave_chat(ctx: Context, connection: ChannelConnection, chat_id: str) -> None
```

`ChannelLinkStore`

```text
issue_code(ctx: Context, member_id: MemberId, kind: str, connection_id: ChannelConnectionId) -> LinkCode
redeem_code(ctx: Context, connection_id: ChannelConnectionId, code: str, chat_user_id: str, chat_type: ChatType, direct_chat_id: str) -> ChannelLink | None
take_attempt(ctx: Context, kind: str, chat_user_id: str) -> bool
member_for(ctx: Context, kind: str, chat_user_id: str) -> MemberId | None
links_of(ctx: Context, member_id: MemberId) -> tuple[ChannelLink, ...]
card_recipients(ctx: Context, connection_id: ChannelConnectionId) -> tuple[ChannelLink, ...]
list_links(ctx: Context, page: PageRequest, kind: str | None = None) -> PageOf[ChannelLink]
unlink(ctx: Context, link_id: ChannelLinkId) -> None
set_direct_chat(ctx: Context, link_id: ChannelLinkId, direct_chat_id: str) -> None
```

`NetworkPort`

```text
capabilities(ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities
text_length(ctx: Context, text: str) -> int
floors(ctx: Context) -> tuple[NetworkFloor, ...]
check(ctx: Context, proposed: ProposedAction) -> tuple[FloorVerdict, ...]
start_connect(ctx: Context, workspace_id: WorkspaceId, redirect_uri: str) -> ConnectStart
finish_connect(ctx: Context, state: str, code: str) -> ConnectedAccount
disconnect(ctx: Context, account_id: ConnectedAccountId) -> None
verify_webhook(headers: Mapping[str, str], body: bytes) -> bool
accept_challenge(query: Mapping[str, str]) -> str | None
receive(headers: Mapping[str, str], body: bytes) -> tuple[ReceivedInteraction, ...]
fetch_new(ctx: Context, account_id: ConnectedAccountId, cursor: str | None) -> FetchResult
conversation(ctx: Context, account_id: ConnectedAccountId, external_id: str) -> tuple[ReceivedInteraction, ...]
publish(ctx: Context, permit: Permit, account_id: ConnectedAccountId, content: OutgoingContent) -> EffectResult
reply(ctx: Context, permit: Permit, account_id: ConnectedAccountId, in_reply_to_external_id: str, content: OutgoingContent) -> EffectResult
send_private(ctx: Context, permit: Permit, account_id: ConnectedAccountId, conversation_external_id: str, content: OutgoingContent) -> EffectResult
delete(ctx: Context, permit: Permit, account_id: ConnectedAccountId, external_id: str) -> EffectResult
reconcile(ctx: Context, account_id: ConnectedAccountId, effect_id: EffectId) -> EffectResult
lookup_person(ctx: Context, account_id: ConnectedAccountId, external_user_id: str) -> PersonProfile | None
deletions(ctx: Context, account_id: ConnectedAccountId, since: datetime) -> tuple[NetworkDeletion, ...]
```
<!-- /contract:methods -->

**الاتصال.** كل طريقة في `ChannelPort` تأخذه، عدا الثلاث التي تقرأ webhook قبل
معرفة المؤسسة: `verify_webhook` و`handshake` و`parse_webhook`. و`secret_refs` فيه مراجع خزنة، لا
أسرارا؛ المكتب يقرأ منها `bot_token` و`webhook_secret`. وكل طريقة يعلنها المنفذ
مطلوبة: التطبيق الذي تنقصه قدرة يرفضها قبل أن يعمل (النقية ترجع الجواب المغلق،
والصادرة ترفع `NotWired`). لا شيء منها اختياري.

<!-- contract:connection -->
| الحقل | النوع | الافتراضي |
|---|---|---|
| `id` | `ChannelConnectionId` | `-` |
| `kind` | `str` | `-` |
| `name` | `str` | `-` |
| `adapter` | `str` | `-` |
| `workspace_id` | `WorkspaceId \| None` | `None` |
| `bot_identity` | `str` | `''` |
| `settings` | `Mapping[str, str]` | `dict()` |
| `secret_refs` | `Mapping[str, str]` | `dict()` |
| `mention_gated` | `bool` | `True` |
| `groups_allowed` | `bool` | `False` |
| `linked_only` | `bool` | `True` |
| `enabled` | `bool` | `True` |
| `default_locale` | `Locale` | `Locale.EN` |
<!-- /contract:connection -->

**القدرات.** تطبيق الدردشة يعلن ما يدعمه فعلا في `kinds.py` الخاص به، كعناصر
`ChannelCapability(id, title, capability)`. الخريطة المركزية احتياطي مدمج فقط.
هذه القائمة المغلقة للقيم:

<!-- contract:capabilities -->
| العضو | القيمة |
|---|---|
| `BUTTONS` | `buttons` |
| `FORMS` | `forms` |
| `THREADS` | `threads` |
| `FILES` | `files` |
| `VOICE_NOTES` | `voice_notes` |
| `EDITS` | `edits` |
| `DELETES` | `deletes` |
| `REACTIONS` | `reactions` |
| `DELIVERY_RECEIPTS` | `delivery_receipts` |
| `READ_RECEIPTS` | `read_receipts` |
| `TYPING` | `typing` |
| `MENTIONS` | `mentions` |
| `GROUPS` | `groups` |
| `COMMAND_MENU` | `command_menu` |
| `RICH_TEXT` | `rich_text` |
| `WEBHOOKS` | `webhooks` |
| `LONG_POLLING` | `long_polling` |
| `LENGTH` | `length` |
| `SOCKET` | `socket` |
| `PROACTIVE` | `proactive` |
| `END_TO_END` | `end_to_end` |
<!-- /contract:capabilities -->

**البطاقة وأزرارها.** حقل معرّف الزر هو `payload`: مرجع غامض موقّع، لا تعليمة.
والبطاقة لا تحمل معرّف مسودة ولا نسخة. طلب الاعتماد يحمل المسودة والنسخة،
والمكتب يخزنهما مع البطاقة (`channel_approval_cards.draft_id`،
`draft_version`)؛ لا ترمزهما في نص الزر.

<!-- contract:card -->
`OutgoingCard`

| الحقل | النوع | الافتراضي |
|---|---|---|
| `title` | `str` | `-` |
| `body` | `str` | `-` |
| `locale` | `Locale` | `Locale.EN` |
| `facts` | `tuple[tuple[str, str], ...]` | `()` |
| `buttons` | `tuple[Button, ...]` | `()` |
| `text_fallback` | `str` | `''` |
| `image_ref` | `str \| None` | `None` |
| `thread_ref` | `str \| None` | `None` |
| `expires_at` | `datetime \| None` | `None` |

`Button`

| الحقل | النوع | الافتراضي |
|---|---|---|
| `label` | `str` | `-` |
| `payload` | `str` | `-` |
| `style` | `ButtonStyle` | `ButtonStyle.DEFAULT` |
| `url` | `str \| None` | `None` |
<!-- /contract:card -->

تدوم البطاقة ما دام طلب اعتمادها. والنواة تملأ `expires_at` منه؛ والضغط بعد
انتهاء البطاقة يُرفض برسالة (`PolicyRefused`، السياسة `approval.member`).

**الرسالة المحللة.** `parse_webhook` يرجع عناصر `IncomingMessage`، لا سجلا من عندك.
`button_payload` ما حمله الزر، و`callback_ref` ما يأخذه `acknowledge`. وللشبكة يرجع
`receive` عناصر `ReceivedInteraction` بدلا منها.

**الخيوط.** حيث يتدلى الخيط تحت رسالة واحدة (Slack و Teams و Discord)، اضبط
`THREADS_UNDER_MESSAGES = True` على الصنف وصل `start_thread`: يعيد الخيط تحت تلك
الرسالة، والموجود إن وُجد. ويرسل `send_message` و `send_card` داخل `thread_ref`،
ويبلّغ `parse_webhook` عن رسالة داخل خيط بالمحادثة الأم في `chat_id` وبالخيط في
`thread_ref`. فيبقي المكتب الاعتماد الواحد وتعديله وبطاقته الجديدة في خيط واحد،
ويجيب الأمر حيث كتب. وتعذّر فتح الخيط لا يحبس رسالة. وبلا العلم، كما في Telegram،
لا يتغير شيء. و `runtime.channels.reply_in_thread(ctx, connection_id, chat_id,
thread_ref, message)` يرسل داخل خيط.

<!-- contract:parsed-message -->
| الحقل | النوع | الافتراضي |
|---|---|---|
| `kind` | `MessageKind` | `-` |
| `chat_id` | `str` | `-` |
| `chat_type` | `ChatType` | `-` |
| `sender_id` | `str` | `-` |
| `external_id` | `str` | `-` |
| `received_at` | `datetime` | `-` |
| `sender_name` | `str` | `''` |
| `text` | `str` | `''` |
| `thread_ref` | `str \| None` | `None` |
| `reply_to` | `str \| None` | `None` |
| `mentions_bot` | `bool` | `False` |
| `command` | `str \| None` | `None` |
| `args` | `tuple[str, ...]` | `()` |
| `button_payload` | `str \| None` | `None` |
| `callback_ref` | `str \| None` | `None` |
| `form_values` | `Mapping[str, str]` | `dict()` |
| `files` | `tuple[FileRef, ...]` | `()` |
| `receipt_state` | `DeliveryState \| None` | `None` |
| `locale_hint` | `Locale \| None` | `None` |
| `connection_id` | `ChannelConnectionId \| None` | `None` |
<!-- /contract:parsed-message -->

**الإقرار بضغطة.** `acknowledge` يجيب ضمن مهلة التطبيق. لا يرجع شيئا: الإقرار هو
الجواب. `callback_ref` يأتي من الرسالة المحللة، و`text` اختياري. وينادي
`ApprovalDesk.receive` الطريقة مرة واحدة لكل ضغطة تحمل `callback_ref`، بعد حفظ
القرار، بنص `text` قصير بالإنجليزية والعربية يقول هل حُسبت الضغطة. ينتظر 2.5 ثانية
على الأكثر. والفشل أو انتهاء المهلة يُسجَّل في السجل ولا يغيّر القرار. والتطبيق الذي
لا يحتاج إقرارا يترك الطريقة `NotWired`، وهميا صادرا. أما التطبيق الذي يجب أن
يُجاب في متن رد HTTP، بلا نداء منه، فغير مدعوم.

<!-- contract:acknowledge -->
`acknowledge(ctx, connection, callback_ref, text=None)`

| الوسيطة | النوع | الافتراضي |
|---|---|---|
| `ctx` | `Context` | `-` |
| `connection` | `ChannelConnection` | `-` |
| `callback_ref` | `str` | `-` |
| `text` | `str \| None` | `None` |
<!-- /contract:acknowledge -->

**ربط عضو.** `ApprovalDesk.issue_code(ctx, member_id)` يصدر الرمز لمرة واحدة؛
يكتبه العضو في دردشة مباشرة، و`ApprovalDesk.receive` يقرأه ويستهلكه. اضبط
`chat_type` على `ChatType.DIRECT` لدردشة لا يقرؤها غير المرسل وحده: الرمز الذي
يُرى في أي مكان آخر يُستهلك ولا يربط أحدا، وبطاقات الموافقة تذهب إلى الدردشة التي
رُبطت. والنوع الذي لا تعرفه ليس مباشرا. مخزن الإنتاج هو
`PostgresChannelLinks` في
[kazsocial.modules.channels.adapters.store_postgres](../src/kazsocial/modules/channels/adapters/store_postgres.py)،
وينفّذ `ChannelLinkStore`: `issue_code` و`redeem_code` و`take_attempt` و`member_for`
و`links_of` و`card_recipients` و`list_links` و`unlink` و`set_direct_chat`. الرمز
يُستهلك مرة: الاستهلاك الثاني لا يربط أحدا. ينتهي الرمز بعد 15 دقيقة
(`CODE_TTL`)، والرمز الجديد يستبدل رمز ذلك العضو السابق على ذلك الاتصال.

**من الضغطة إلى الحاكم.** محولك لا ينادي الحاكم. `parse_webhook` يحول الضغطة إلى
`IncomingMessage` حمولته `button_payload` حمولة البطاقة. و`ApprovalDesk.receive`
يحل الرابط والبطاقة ويكتب القرار (`approval_decisions`). العامل يستأنف التشغيل
المنتظر، والحاكم يأذن، والرد يُرسل. لا شيء في محولك يحسب القرار.

**"سر" الويب هوك.** `verify_webhook(headers, body, secret)` يستلم القيمة المحلولة من
مرجع `webhook_secret` في الاتصال. بعض التطبيقات توقّع بمفتاح علني، لا بسر: يبقى هو
القيمة عند ذلك المرجع، ولا يُظهر في أي مكان، والقيمة الفارغة أو غير المثبتة `False`.

**التوقيعات.** لا أحد يكتب التشفير في وحدة. في `verify_webhook` صرّح بـ
`SignatureScheme` الخاص بالمنصة وأرجع
`verify_signed_request(scheme, secret, headers, body, now=…, tolerance_s=…)`
من `kazsocial.modules.security.ports`؛ تغطي HMAC (مع SHA-256، أو SHA-1 أو SHA-512 بـ `digest=SignatureDigest...`) و Ed25519، ومع
`algorithm=PublicKeyAlgorithm...` تغطي RSA (`RSA_PKCS1V15` و `RSA_PSS`) و
`ECDSA_P256` (DER، أو 64 بايتا خاما مع `ecdsa_raw=True`). وفي هذه الثلاثة يكون
سر خطاف الحساب هو مفتاح المنصة العام، بصيغة PEM مع
`secret_encoding=SignatureEncoding.TEXT`، ويسمي المثال `wrong_secret`. وترجع `False`
عند كل فشل. `verify_signed_request` يقارن في زمن ثابت؛ لا تقارن التوقيع
بنفسك. أما `RequestSignerPort` (`security.signing.ed25519`
و`security.signing.hmac_sha256`) فللشفرة التي تحمل `Context` و `SecretRef`.

**رمز موقّع.** المنصة التي ترسل JWT بدل توقيع المتن: أعلن `WEBHOOK_KEYS` على
صنف محوّلك ومرر الكائن نفسه إلى `verify_signed_request` في `verify_webhook`.

```text
WEBHOOK_KEYS = TokenScheme(
    algorithm=TokenAlgorithm.RS256, keys_url="https://place.example/.well-known/jwks.json",
    issuer="https://place.example", body_claim="")
```

الخوارزمية من عندك (`RS256` و `PS256` و `ES256` و `EdDSA`)، لا من الرمز. وسر خطاف
الحساب هو الجمهور الذي يجب أن يسميه الرمز (معرّف تطبيقك هناك). تقرأ النواة مجموعة
المفاتيح بالعميل المثبت، وتحفظها ساعة، وتقرؤها من جديد، مرة كل خمس دقائق على
الأكثر، حين لا يتحقق رمز. ويحتاج الرمز `exp`؛ و `tolerance_s` هو سماحة الساعة.
وبلا `body_claim` (مطالبة تحمل SHA-256 للمتن بالست عشري) يثبت من أرسل الطلب لا
ما يقوله: فيسمي المثال عندها `no_body_binding` بصفحة المنصة. و `keys` في المثال
هي المجموعة التي يستعملها الفحص. وقناة الموظفين لا تقرأ مفاتيح كهذه بعد.

التوقيع لا يرفض إعادة الإرسال. الطلب الموقّع نفسه داخل نافذة السماح يتحقق مرة أخرى،
لأن المتحقق لا يحفظ حالة. الذي يرفضها هو المتلقي الذي يخزّن الأثر: مكتب الاعتماد
يحسم البطاقة مرة واحدة (صفها يغادر `pending`)، وسجل الآثار يحجز مفتاح طلب ورابط
واحد مرة واحدة. خزّن الأثر تحت معرّف المنصة ودع ذلك المخزن يرفض الثاني.

**مثال لمفتاح عام أو رمز موقع.** لا يستورد `fixtures.py` مكتبة توقيع. وقّع بمفتاح
مختلق بـ`fixture_signature` و`fixture_public_key` من
`kazsocial.modules.security.ports`:

```text
SEED = "00" * 32   # Ed25519: 64 محرفا ستعشريا. RSA و ECDSA: مفتاح خاص بصيغة PEM.

def sign(body):
    signature = fixture_signature(SignatureAlgorithm.ED25519, SEED, TIMESTAMP + body)
    return {"x-place-signature": signature.hex(), "x-place-timestamp": TIMESTAMP.decode()}

SIGNED_WEBHOOK = {"secret": fixture_public_key(SignatureAlgorithm.ED25519, SEED),
                  "wrong_secret": fixture_public_key(SignatureAlgorithm.ED25519, "11" * 32),
                  ...}
```

مثال قابل للتشغيل لكل خوارزمية، من قالب القناة: HMAC-SHA256 بمتجه RFC 4231،
وEd25519 بمتجه RFC 8032. المخطط بيانات: تتغير بين المنصات هذه الحقول فقط.

```python runnable
def demo_hmac() -> None:
    """RFC 4231, case 2: HMAC-SHA256("Jefe", "what do ya want for nothing?")."""
    from kazsocial.modules.security.ports import (
        SignatureEncoding,
        SignatureScheme,
        verify_signed_request,
    )

    scheme = SignatureScheme(
        signature_header="x-signature",
        timestamp_header=None,
        message_id_header=None,
        signed="{body}",
        signature_encoding=SignatureEncoding.HEX,
        signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT,
        secret_prefix="",
    )
    headers = {
        "x-signature": "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843",
    }
    body = b"what do ya want for nothing?"
    assert verify_signed_request(
        scheme, "Jefe", headers, body, now=0, tolerance_s=0,
    ) is True
    assert verify_signed_request(
        scheme, "Jefe", headers, body + b" ", now=0, tolerance_s=0,
    ) is False


if __name__ == "guide_example":
    demo_hmac()
```

```python runnable
def demo_ed25519() -> None:
    """RFC 8032, section 7.1, test 1: the public key, the empty message, the signature."""
    from kazsocial.modules.security.ports import (
        SignatureAlgorithm,
        SignatureEncoding,
        SignatureScheme,
        verify_signed_request,
    )

    scheme = SignatureScheme(
        algorithm=SignatureAlgorithm.ED25519,
        signature_header="x-signature",
        timestamp_header=None,
        message_id_header=None,
        signed="{body}",
        signature_encoding=SignatureEncoding.HEX,
        signature_prefix="",
        secret_encoding=SignatureEncoding.HEX,
        secret_prefix="",
    )
    public_key = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    signature = (
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
        "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
    )
    headers = {"x-signature": signature}
    assert verify_signed_request(
        scheme, public_key, headers, b"", now=0, tolerance_s=0,
    ) is True
    assert verify_signed_request(
        scheme, public_key, headers, b"x", now=0, tolerance_s=0,
    ) is False


if __name__ == "guide_example":
    demo_ed25519()
```

**يُرفض المخطط الذي لا يثبت شيئاً.** يفحص `SignatureScheme` نفسه حيث يُكتب،
بـ`ConfigError` بالإنجليزية والعربية: يجب أن يتضمن القالب `{body}`؛ وترويسة
الوقت أو معرّف الرسالة المعلنة يجب أن تظهر في القالب؛ ولكل حقل وقت أو معرّف رسالة في القالب
ترويسة معلنة؛ وأي حقل غير `body` و`timestamp` و`message_id` و`url` مجهول، وكذلك أي خوارزمية أو ترميز أو وحدة وقت مجهولة؛ ويجب أن
يُغلق كل قوس؛ ولا يجوز أن تكون ترويسة التوقيع أو الفاصل فارغة؛ والرمز المشترك
لا يوقّع شيئاً، فلا يعلن ترويسة وقت ولا ترويسة معرّف رسالة وقالباً فارغاً.
والمنصة التي تحتاج واحداً من هذه تُسمّى مع صفحتها بدلاً من إرخاء القاعدة.

**رمز البوت.** اتصال القناة لا يحمل رمزا. `secret_refs["bot_token"]` هو مرجع الخزنة
`secret://<uuid>`. حله بـ`SecretStorePort.resolve`، و`reveal` فقط في رأس
Authorization. لا تخزّن الرمز ولا نسخة منه في صف.

**`INTAKE` وخطاف القناة.** `INTAKE` هو وضع استقبال الشبكة (`polling` و`webhook`
و`stream`). قناة الموظفين لا تضبطه. خطاف القناة غايته `ApprovalDesk.receive`،
الذي ينادي `verify_webhook` ثم `parse_webhook`. والمكتب لا ينادي `receive`: ذلك
للشبكة. و`ChannelService.receive_webhook`، وهي `runtime.channels` في وقت التشغيل،
تأخذ الطلب الخام: مفتاح الخطاف يسمي جهة واحدة واتصالا واحدا، ومكتب ذلك الاتصال
يعالجه. وترجع `connections.create_connection` المفتاح مرة واحدة في
`settings["webhook_key"]`، ولا تُحفظ إلا بصمته. المفتاح المجهول والتوقيع الخاطئ
والوقت القديم لها الرد 401 نفسه، ولا يُحفظ شيء. والضغطة أو الرسالة التي ترفضها
قواعد الجهة لا ترفع استثناء: يُجاب التسليم بـ200، وتُعالج بقية رسائله، ويُبلَّغ
الضاغط عبر `acknowledge`. أما القرار النصي (`approve <id>`) فلا يُجاب،
احتُسب أو رُفض. وعطل قاعدة البيانات يرفع
استثناء: أجب عنه بـHTTP 503 ليعيد التطبيق الإرسال. ويخدمه تطبيق الويب على
`hooks/channels/{webhook_key}`؛ ومن دونه ينادي خادم HTTP لديك `receive_webhook`.

**نبضة تحقق.** `handshake` تحسب الجواب: أرجع `WebhookReply` يقبله التطبيق، ويرجع
`parse_webhook` `()` للنبضة. و`handshake` نقية: الطلب الفارغ يرجع `None`.
و`receive_webhook` تناديها. الطلب الذي له متن يُتحقق منه أولا، والنبضة منه، فالنبضة
غير الموقعة لها 401 بلا جواب. والتحدي الذي هو استعلام فقط لا متن له ليُتحقق منه،
فتجيبه `handshake` مباشرة.

**نقطة نهاية الإرسال.** الوهمي لا يرسل شيئا ولا يسمي مضيفا. لا مفتاح قياسيا
اسمه `endpoint`، ومحاكي العينة لا يجيب أي عنوان. عندما توصّل إرسالا، اقرأ
العنوان من إعداد المحوّل تحت مفتاح تختاره. `build_runtime` يمرر `database` و
`http` و `secrets` و `allow_private` و `settings`؛ وأعط مفتاحك في
`module_config={"desk.channel": {"base_url": ...}}` بمعرّف قناتك. الاختبارات تمرر
عنوان الحلقة المحلية.

**بطاقة مرفوضة.** الطريقة الموصلة التي ترفض وسيطة قبل أن يخرج شيء، مثل بطاقة
بلا نص، ترفع `RefusedBeforeEffect`، ويسجّله سجل الإجراءات مرفوضا. لا ترفع
`NotWired` لذلك: الفحص يرفض طريقة قناة موصولة ترفع `NotWired`، وعند التشغيل
تُسجَّل المرفوعة داخل إرسال كنتيجة مجهولة لا تُعاد المحاولة لها أبدا. ينادي
الفحص الطريقة الموصولة ببطاقة كاملة وينتظر جوابا.
بعد `RefusedBeforeEffect` تُعاد محاولة البطاقة. ارفعها أيضا لرمز تعذرت قراءته
ولجواب "طلبات كثيرة". وعندما يجيب تطبيق المحادثة ويكون سيرفض النداء نفسه ثانية
(بوت محظور، دردشة غير موجودة) ارفع `RefusedByApp` من
`kazsocial.modules.channels.ports`: تُحسم البطاقة ولا تُعاد محاولتها. وإذا لم
يُعرف هل وصلت البطاقة (انتهاء مهلة، خطأ في الخادم، جواب لا يُقرأ) فارفع غير ذلك:
الإرسال المجهول لا يُكرَّر أبدا.

**سياسة خصوصية.** الوحدة لا تشحن واحدة. المؤسسة تنشر سياستها؛ والوحدة تسجل شروط
المنصة وواجبات بياناتها في `TERMS.md`.

### التركيبة المدعومة

لا تجمع زمن التشغيل بيدك. `build_runtime` في
[src/kazsocial/composition](../src/kazsocial/composition/__init__.py) يبني زمن التشغيل كله
من الوحدات المثبتة ومن مجموعة اعتماديات موثقة: المخازن، والحاكم، وخدمة الأثر،
وخدمة الصياغة، وحلقة التدفق، و`Host`، والعامل الواحد، ومكتبا واحدا لكل اتصال
دردشة.

```python
from kazsocial.composition import RuntimeNeeds, build_runtime

runtime = build_runtime(RuntimeNeeds(
    database=database,         # المخزن العلائقي (storage)
    registries=registries,     # registries_at_start(loader.find_modules())
    modules=modules,           # الوحدات المثبتة
    secrets=secrets,           # مخزن الأسرار الذي تحل به المحولات المراجع
    models=models,             # النموذج الذي تسأله خدمة الصياغة
    policies=policies,         # اختياري: مخزن قواعد المؤسسة
    moderation=moderation,     # اختياري: مخزن الإشراف للمؤسسة
    connections=connections,   # اتصالات الدردشة، مكتب لكل واحد
))
await runtime.start()          # العامل الواحد يشغل العمل المخزّن
# ...
await runtime.stop()           # لا يبقى شيء مفتوحا أو محجوزا
```

`http` افتراضيا عميل HTTP المثبت، و`registry` سجل محولات مبني من الوحدات.
`clock` و`allow_private` و`lease_s` هي ساعة العامل وعلم العناوين المحلية
للمحولات ومدة حجز المهمة.

`module_config` إعدادات كل محول الخاصة: `endpoint` و `base_url` و `secret`
و `now` و `http`، وكل ما يقرؤه محولك غيرها. مفاتيحه معرّف وحدة أو معرّف شبكة
أو قناة، مثل `"channel.telegram"`؛ ومعرّف المحول يغلب معرّف الوحدة. وعنوان
المضيف الحقيقي للمنصة يوضع هناك، باسم `base_url` (أو المفتاح الذي يقرؤه
محولك). يحصل المحول على الإعدادات المشتركة (`database` و `http` و `secrets`
و `allow_private` و `settings`) وعلى مدخلاته هو فقط، فلا يصل سر وحدة إلى
أخرى أبدا. والمفتاح الذي لا يسمي وحدة أو محولا مثبتا يُرفض، ولا يمكن
استبدال `settings`. و `build_registry(modules, registries, config,
module_config=...)` يأخذ الخريطة نفسها. وتمرير `registry` مبني هو الطريقة
الأخرى لضبط محول؛ أعط هذا أو ذاك، لا الاثنين.

محول الشبكة الذي يحتاج إلى إحدى خدمات وقت التشغيل لا يأخذها من
`module_config`. بل يعلن ذلك في صنفه، فيعيره `build_runtime` تلك الاستدعاءات
وحدها قبل أن يعود:

```python
class PlaceNetwork(Adapter, NetworkPort):
    runtime_needs = {"store": ("save_account", "get_account"), "journal": ("get",)}
```

كل اسم يصير `self.config[name]`. `store` يعير `save_account` و `get_account` و
`get_person` و `get_interaction` و `template_name`؛ و `journal` يعير `get`؛ و `flows` يعير
`runs_for_interaction`؛ و `objects` يعير `get`. وأي اسم أو استدعاء آخر يوقف البناء. والقيمة التي
أعطيتها في `module_config` بالاسم نفسه تبقى. والمحول الذي لا يعلن شيئا لا
يحصل على شيء جديد.

أنت تملك قاعدة البيانات وعميل HTTP والسجلات التي تمررها: أغلقها عندما تنتهي.
وزمن التشغيل لا يملك إلا مهمة العامل، و`stop` ينهيها.

`policies` و`moderation` افتراضيا مخازن Postgres المدمجة. تقرأ القواعد التي
يحتاجها القرار: سياسات الموضوع، وساعات الهدوء، وفترات التعتيم، وسقوف النشر،
ووضع الأزمة؛ وسياسات الإشراف ومطابقات قوائم الحظر. لا قاعدة مخزنة جواب فارغ،
وقراءة تفشل ترفع الخطأ، فيمنع الحاكم. والمخزن نفسه يكتب ساعات الهدوء وفترات
التعتيم وسقوف النشر وقواعد الرد ووضع الأزمة والتصعيدات، ويكتب
`PostgresApprovalStore` سياسات الاعتماد. وكل كتابة تفحص الحق وتترك سطر تدقيق
في المعاملة نفسها. والإرسال المتجاوز لسقف النشر يُؤجَّل حتى يسمح السقف. وسياسات
الموضوع تُكتب هناك أيضا؛ أما قواعد التصعيد فلا بعد (`NotWired`). والخدمات التي
تكتب القواعد مبنية في `runtime.rules`. ومخزن الإشراف يحفظ السياسات والأحكام وقوائم
الحظر. ويعطي `build_runtime` الحاكم فحوص الصادر (`publish=`) التي تسمح أو تطلب
شخصا أو ترفض كما تقول السياسة وقوائم الحظر، ويعطي `FlowService` `triage=` الذي
يفرز كل رسالة جديدة أولا. والتركيبة التي من صنعك تعطي الاثنين أو لا تعطي أيا منهما.

الاتصال هو `ChannelConnection`. `secret_refs` فيه يسمي رمز البوت وسر الخطاف في
الخزنة؛ والتركيبة تمرر المراجع لا السر. الطلب للمؤسسة: يفتح مرة واحدة، وبطاقاته
تذهب إلى كل مراجع مؤهل عبر الاتصال الذي هو مرتبط فيه، في كل اتصال نشط. وكل
مكتب هو `runtime.desk_for(connection_id)`.

الضغطة قرار يخزنه المكتب. العامل يستأنف التشغيل المنتظر، والحاكم يأذن، والإرسال
يحدث. لا شيء في محولك يحسب القرار أو يرسل الرد.

المثال التالي يمضي من رسالة واردة إلى رد واحد معتمد ومرسل. وهو ليس أول تشغيل
للتثبيت: يفشل على قاعدة بيانات ليس فيها إلا المخطط. يجب أن تكون هذه الصفوف
موجودة من قبل:

- الجهة وأول أعضائها (`create_tenant`)؛
- ملف تعريفها، وفيه الشبكة وقناة الموظفين والاعتماد مشغلة (`apply_profile`)؛
- مساحة عمل (`create_workspace`)؛
- المراجع: عضو يحق له الاعتماد (`add_member` و `grant`)؛
- اتصال موظفين نشط بأسراره (`create_connection`)؛
- دردشة المراجع مربوطة بذلك الاتصال (`issue_code` ثم `/link <code>`).

[scripts/first_reply.py](../scripts/first_reply.py)، المطبوع تحت عنوان "من قاعدة
بيانات فارغة إلى رد واحد معتمد"، ينشئها كلها: ابدأ به أول مرة. وينشئ المثال
الحساب والتفاعل والمسودة بنداءات موثقة فقط، ويعمل كما هو مطبوع:
`tests/test_runtime_repair.py` (`test_the_composition_example_in_both_guides_runs`)
ينفذه فوق تلك الصفوف، مع محاكيات للشبكة وقناة الموظفين.

```python runtime
async def demo(
    database, registries, modules, secrets, models, registry,
    ctx, account, cursor, interaction, draft, version, press,
) -> None:
    """From one incoming message to one approved, sent reply."""
    from kazsocial.composition import RuntimeNeeds, build_runtime

    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=registries, modules=modules,
        secrets=secrets, models=models, registry=registry,
    ))
    await runtime.store.save_account(ctx, account)
    batch = await runtime.store.advance_intake(ctx, cursor, (interaction,))
    draft_id = await runtime.store.create_draft(ctx, draft, version)
    await runtime.flow.reply_now(ctx, batch.interaction_ids[0], draft_id)  # asks
    await press(draft_id)            # the reviewer approves in their chat app
    await runtime.worker.pass_once()  # resumes the waiting run, then sends the reply
```

`account` و`cursor` و`interaction` و`draft` و`version` هي الصفوف الجديدة:
الحساب الموصل، ومؤشر الاستقبال، والتفاعل الوارد، والمسودة التي ترد عليه. `press`
تطبيق دردشة المراجع: يحسم البطاقة. `reply_now` يسأل الحاكم؛ والرد العلني الذي
يحتاج اعتمادا يخزّن التشغيل المنتظر، ويفتح الطلب مرة واحدة، ويرسل بطاقة كل مراجع
عبر الاتصال الذي هو مرتبط فيه. وهو يعمل للمسودة العلنية والخاصة، ومنها أفعال
الوحدة نفسها، ويُرجع `EffectResult`، أو `ApprovalPending` (ومعه معرّف التشغيل)
ما دام الاعتماد مطلوبا. وكل رفض بعد الاعتماد يُسجَّل في الحدث `flows.run_refused`
بسببه. و`runtime.worker.pass_once()` يشغل مرة واحدة
للعامل، فتستأنف التشغيل المنتظر وترسل الرد.

لإضافة وحدة إلى مؤسسة لها ملف تعريف، أعط `add_module` دالتي `query` و`write`
الخاصتين بالمؤسسة: في الاختبار نص إعدادات الملف، ومع قاعدة بيانات اتصال
المالك كما في القسم 2.
والإرسال الموصل يستخدم محول الاتصال، بالعنوان من إعدادات ذلك المحول؛
والاختبارات تمرر عنوان الحلقة المحلية.

### من قاعدة بيانات فارغة إلى رد واحد معتمد

السكربت أدناه هو الطريق كله من Postgres فارغة إلى رد واحد اعتمده شخص. وهو
محفوظ في [scripts/first_reply.py](../scripts/first_reply.py)، ويشغّله
`tests/test_empty_to_reply.py` كما هو مطبوع تماما. يحتاج إلى حزمة `kazsocial`
المثبتة وإلى Postgres فيها pgvector. ويستخدم `x.network` المدمجة بمحاكيها في
الذاكرة، وقناة Telegram المدمجة أمام بديل على 127.0.0.1، وبديلا لنموذج محلي.

ولتحصل على قاعدة كهذه على جهازك بـ Docker (كلمة المرور لهذا الخادم المؤقت
وحده):

```text
docker run -d --name kazsocial-pg -p 127.0.0.1:5432:5432 -e POSTGRES_PASSWORD=local-only pgvector/pgvector:pg18
docker exec kazsocial-pg createdb -U postgres kazsocial
```

ونص الاتصال عندئذ
`host=127.0.0.1 port=5432 dbname=kazsocial user=postgres password=local-only`.
و `docker rm -f kazsocial-pg` يزيله.

ضع نص اتصال المالك في ملف، بصيغة الكلمات المفتاحية
(`host=... port=... dbname=... user=... password=...`)، ثم شغّل
`python first_reply.py owner.dsn`. يطبع ثلاثة أسطر: `linked` و
`card sent; nothing published yet` و `replied: A made-up answer.`

لا يلزم أن يكون المالك مستخدما فائقا. يلزمه:

- أن يملك قاعدة البيانات (ويتبعها مخطط `public`)؛
- صلاحية `CREATEROLE` حتى ينشئ `prepare_runtime_role` دور وقت التشغيل. الدور
  الذي أنشأه غيره لا يهيأ إلا إذا مُنح للمالك `with admin option`، ويجب ألا
  يتجاوز أمن الصفوف؛
- امتدادا `vector` و`pg_trgm`. امتداد `vector` ليس موثوقا، فإن لم يكن المالك مستخدما
  فائقا شغّل مسؤول `create extension vector` و`create extension pg_trgm` مرة واحدة في
  قاعدة البيانات قبل أول تشغيل.

أثناء تنفيذ الترحيل يرفع المالك غير الفائق إلزام أمن الصفوف عن جداوله داخل
المعاملة نفسها ثم يلزمه من جديد قبل تثبيتها، فيصل التحديث إلى صفوف كل جهة.
وتبقى الجداول مقفلة في تلك المدة: أوقف وقت التشغيل أثناء الترقية.

ما تفعله الخطوات، وما تغيره في تثبيت حقيقي:

1. **مالك قاعدة البيانات.** `kazsocial.start` يطبق ترحيلات كل وحدة مثبتة ويثبت
   القواعد.
2. **مالك قاعدة البيانات.** `prepare_runtime_role` ينشئ الدور الذي يتصل به وقت
   التشغيل: ليس مستخدما فائقا، وليس له `bypassrls`، ولا يحق له إنشاء جهة. أمن
   الصفوف لا يسري على المالك، فلا تشغّل وقت التشغيل بصفة المالك أبدا. ناده
   من جديد بعد كل ترقية: فهو يمنح ما هو موجود الآن. الجدول الذي بلا
   `tenant_id` (من `global_tables` لوحدة) تشترك فيه كل الجهات، فلا يملك الدور
   إلا قراءته: تدخل صفوفه بترحيل، بصفة المالك. وليس للدور أي حق على `users`
   وجداول تسجيل الدخول؛ تصل الوحدة إلى الشخص عبر نداءات identity.

   ويرفض الدور، ولا يغير شيئا، إذا بقي الدور يصل إلى أكثر من ذلك: عبر دور آخر
   يرث منه أو يستطيع `SET ROLE` إليه، أو بمنح لـ `public` أو على عمود، أو
   بملكية أي كائن، أو بصلاحية افتراضية على الجداول أو المخططات، أو بـ
   `CREATEROLE` أو `REPLICATION` أو دور `pg_` مسبق التعريف، أو بـ `CREATE` على
   مخطط أو على قاعدة البيانات، أو عبر عرض أو جدول أجنبي بلا `security_invoker`.
   اسحب ذلك الحق ثم ناده من جديد.
3. **مالك قاعدة البيانات.** `PostgresTenantStore.create_tenant`، على اتصال
   المالك، ينشئ الجهة وأدوارها المدمجة وأول أعضائها، وله دور `owner`، في معاملة
   واحدة. وترفض قاعدة البيانات أي دور آخر، ولا يقرأ ذلك الدور إلا الجهة
   المرتبط بها. و `set_status` للمالك أيضا.
4. **مالك قاعدة البيانات.** `apply_profile` يشغّل الوحدات والخيارات. لإضافة
   وحدتك إلى جهة لها ملف تعريف ناد `add_module`.

   ثم **دور وقت التشغيل، بصفة أول أعضاء الجهة:** `create_workspace` و
   `create_user` و `add_member` و `grant`. كل تغيير يسمي العضو الفاعل، ويجب أن
   يحمل صلاحيته، ويُدوَّن في سجل التدقيق في المعاملة نفسها. ولا يمنح أحد صلاحية
   لا يملكها. ولا يمكن إيقاف آخر مسؤول نشط أو إزالته أو سحب منحته. والعضو
   الموقوف لا يملك شيئا من تلك اللحظة، وتُرفض ضغطته على بطاقة وصلته من قبل.
5. **دور وقت التشغيل.** `BuiltinVault.put` يختم السر في قاعدة البيانات بالمفتاح
   الذي في ملف المفتاح الرئيسي (32 بايتا عشوائيا). احتفظ بذلك الملف وانسخه
   احتياطيا، ولا تضعه أبدا في قاعدة البيانات ولا في المستودع. والسكربت ينشئ
   ملفا جديدا في مجلد مؤقت لأن قاعدة بياناته تُرمى معه. ونص اتصال قاعدة
   البيانات لا يُقرأ من الخزنة: صنفك أنت يجيب `reveal_connection`.
6. **دور وقت التشغيل،** وكذلك كل خطوة بعدها. `build_runtime` يبني وقت التشغيل.
   `module_config` يعطي كل محول إعداداته الخاصة: ضع هناك مضيف المنصة الحقيقي.
   وما يعلنه المحول في `runtime_needs` يُعار له قبل أن يعود هذا الاستدعاء.
7. `runtime.connections.create_connection` يحفظ اتصال الموظفين ويرجع مفتاح
   خطاف الويب مرة واحدة. `desk.issue_code` يعطي العضو رمزا؛ يرسل العضو
   `/link <code>` إلى البوت، و `runtime.channels.receive_webhook` يستلم تلك
   الرسالة وكل ضغطة زر بعدها.
8. `start_connect` و `finish_connect` يحفظان حساب الشبكة.
   و `runtime.flow.create` يحفظ تدفقا واحدا.
9. `runtime.start()` يشغّل العامل الوحيد. تدخل رسالة، فيكتب التدفق مسودة،
   ويطلب الحاكم الاعتماد، وتذهب البطاقة إلى المراجع. لم يُنشر شيء بعد.
10. **المراجع** يضغط ضغطة واحدة، فينشر العامل الرد.


لشبكتك أنت، استبدل أسطر `x.network`: أعط محولك محاكيه في إعداداته، واربط
حسابه، واستقبل عبر `runtime.host.poll` أو `runtime.host.webhook` بدل خدمة
الإشارات.

```python script
"""From an empty database to one approved reply.

Run it as:  python first_reply.py owner.dsn

``owner.dsn`` is a file that holds one libpq connection string in keyword form
(``host=... port=... dbname=... user=... password=...``) for the owner of an
empty Postgres database that has pgvector. The network, the chat app and the
model are simulators on this machine. Nothing leaves it.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from kazsocial import start
from kazsocial.composition import RuntimeNeeds, build_runtime, prepare_runtime_role
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import new_id
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.identity.adapters.users_postgres import PostgresUserStore
from kazsocial.modules.models.adapters.ollama import OllamaProvider
from kazsocial.modules.networks.x.adapters.simulator import FakeX
from kazsocial.modules.networks.x.ports import XPostRef
from kazsocial.modules.networks.x.services.mentions import XMentionService
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.security.adapters.vault import BuiltinVault
from kazsocial.modules.security.ports import SecretValue
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresRoleStore
from kazsocial.modules.tenancy.adapters.tenancy_postgres import (
    PostgresMemberStore,
    PostgresOrgStore,
    PostgresTenantStore,
)
from kazsocial.modules.tenancy.ports import (
    GrantId,
    Principal,
    PrincipalKind,
    RoleGrant,
    Scope,
    ScopeKind,
    TenantKind,
    TenantRequest,
)

HOOK_SECRET = "made-up-webhook-secret"
BOT_TOKEN = "made-up-bot-token"
REVIEWER = 4242


class Connections:
    """Where the database connection strings are kept. Replace it with yours."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def reveal_connection(self, ref: str) -> str:
        return self.values[ref]


class Stand(BaseHTTPRequestHandler):
    """The chat app and the local model, on 127.0.0.1."""

    cards: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/chat":
            answer = {"message": {"role": "assistant", "content": "A made-up answer."},
                      "done": True}
        else:
            Stand.cards.append(body)
            answer = {"ok": True, "result": {"message_id": len(Stand.cards)}}
        data = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args: object) -> None:
        del fmt, args


def chat_update(number: int, **payload: object) -> tuple[dict[str, str], bytes]:
    """One signed update from the chat app."""
    headers = {"x-telegram-bot-api-secret-token": HOOK_SECRET}
    return headers, json.dumps({"update_id": number, **payload}).encode()


async def until(found):
    """Wait, at most thirty seconds, for *found* to answer."""
    for _ in range(300):
        value = found()
        if value:
            return value
        await asyncio.sleep(0.1)
    raise TimeoutError("The approval card did not arrive.")


async def main(owner: str, key_file: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stand = f"http://127.0.0.1:{server.server_address[1]}"

    # 1. The database: migrations and rules, as the owner.
    connections = Connections()
    connections.values["secret://owner"] = owner
    migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": connections})
    started = await start(migrator, migrator)

    # 2. The role the runtime uses. Row security holds only for a role like this.
    #    A role belongs to the whole Postgres server, so this example makes one of
    #    its own and never changes another installation's. Drop it when you are
    #    done. A real installation keeps one name and one password.
    role = f"kazsocial_example_{secrets.token_hex(8)}"
    password = secrets.token_hex(16)
    await prepare_runtime_role(migrator, role, password)
    connections.values["secret://app"] = f"{owner} user={role} password={password}"
    database = PostgresDatabase({"dsn_ref": "secret://app", "secrets": connections})

    # 3. The organisation and its first member, who owns it. Only the database's
    #    owner may create one.
    tenants = PostgresTenantStore({
        "database": PostgresDatabase({"dsn_ref": "secret://owner", "secrets": connections}),
    })
    tenant = await tenants.create_tenant(TenantRequest(
        name="Made Up Co", name_ar="شركة وهمية", slug="made-up", kind=TenantKind.COMPANY,
        owner_email="owner@example.test",
    ))

    # 4. The organisation's profile: which modules and options are on.
    profiles = load_registered(started.modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, started.modules, started.registries,
        str(tenant.id), written.append,
    )
    await migrator.execute(written[0])

    # From here the runtime's role does everything. The owner adds a workspace
    # and a second person, who reviews.
    stores = {"database": database}
    users, members = PostgresUserStore(stores), PostgresMemberStore(stores)
    org, roles = PostgresOrgStore(stores), PostgresRoleStore(stores)
    ctx = Context(
        tenant_id=tenant.id, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="first-reply",
        permissions=frozenset({"behaviour.manage"}))  # it creates the flow below
    person = await users.find_by_email("owner@example.test")
    first = await members.member_for_user(ctx, person.id)
    admin = Context(
        tenant_id=tenant.id, actor=Actor(ActorKind.MEMBER, first.id), trace_id="first-reply")
    # A new organisation starts held: nothing is sent until someone starts it.
    async def held(session):
        return await session.fetch_value(
            "select id from kill_switches where tenant_id = %s and scope = 'tenant'", (tenant.id,))

    await PostgresKillSwitch(stores).release(
        admin, await database.transaction(admin, held), "Start")
    workspace = await org.create_workspace(admin, "Main", name_ar="الرئيسي")
    ctx = ctx.in_workspace(workspace.id)
    person = await users.create_user("reviewer@example.test", "Reviewer", Locale.EN)
    member = await members.add_member(
        admin, person.id, email=person.email, display_name="Reviewer")
    reviewer = await roles.role_by_key(ctx, "reviewer")
    await roles.grant(admin, RoleGrant(
        id=GrantId(new_id()), principal=Principal(PrincipalKind.MEMBER, member.id),
        role_id=reviewer.id, scope=Scope(ScopeKind.TENANT),
    ))

    # 5. Secrets, sealed in the database under a key that stays in a local file.
    key_file.write_bytes(secrets.token_bytes(32))
    vault = BuiltinVault({"database": database, "master_key_path": str(key_file)})
    bot = await vault.put(ctx, "chat-bot-token", SecretValue(BOT_TOKEN), purpose="channel")
    hook = await vault.put(ctx, "chat-webhook", SecretValue(HOOK_SECRET), purpose="channel")

    # 6. The runtime, and each adapter's own configuration. A real deployment
    #    puts the platform's host here, such as https://api.telegram.org.
    http = PinnedHttpClient()
    api = FakeX()
    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=started.registries, modules=started.modules,
        secrets=vault, http=http, allow_private=True, idle_s=0.2,
        models=OllamaProvider({"base_url": stand, "model": "local", "http": http}),
        module_config={"channel.telegram": {"base_url": stand}, "x.network": {"api": api}},
    ))
    network = runtime.registry.network("x.network")

    # 7. The staff connection, and the reviewer linked through it.
    connection = await runtime.connections.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
        adapter="channel.telegram", enabled=True,
        secret_refs={"bot_token": bot.uri(), "webhook_secret": hook.uri()},
    ))
    webhook_key = connection.settings["webhook_key"]  # shown once: put it in the webhook URL
    desk = await runtime.directory.desk_for(ctx)
    code = await desk.issue_code(ctx, member.id)
    person = {"id": REVIEWER, "is_bot": False, "first_name": "Reviewer"}
    room = {"id": REVIEWER, "type": "private"}
    await runtime.channels.receive_webhook(webhook_key, *_split(chat_update(1, message={
        "message_id": 1, "date": 0, "chat": room, "from": person, "text": f"/link {code}",
    })))
    print("linked")

    # 8. The network account and one flow.
    await api.sim_seed_account(ctx, "madeup")
    begun = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, begun.state, "made-up-code")
    await runtime.flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC, network_id="x.network",
    ))

    # 9. Start the worker. One message in: the flow drafts, the governor asks,
    #    and a card goes to the reviewer.
    await runtime.start()
    post = await api.sim_inject_post(ctx, "sam", "A made-up post.")
    await api.sim_inject_mention(
        ctx, account.id, "nina", "Please help, @madeup.", in_reply_to=XPostRef(str(post.id)))
    mentions = XMentionService(api, None, None, None, None, None, None, runtime.store)
    await mentions.poll(ctx, account.id)

    def approve_button() -> str | None:
        return next((
            button["callback_data"]
            for card in Stand.cards if "reply_markup" in card
            for row in card["reply_markup"]["inline_keyboard"]
            for button in row if button["callback_data"].startswith("approve:")
        ), None)

    press = await until(approve_button)
    assert await api.sim_published(ctx, account.id) == (), "sent before a person approved"
    print("card sent; nothing published yet")

    # 10. One press, one reply.
    await runtime.channels.receive_webhook(webhook_key, *_split(chat_update(2, callback_query={
        "id": "made-up-press", "from": person, "data": press,
        "message": {"message_id": 2, "chat": room, "date": 0},
    })))
    for _ in range(300):
        published = await api.sim_published(ctx, account.id)
        if published:
            break
        await asyncio.sleep(0.1)
    await runtime.stop()
    assert len(published) == 1, published
    print(f"replied: {published[0].text}")
    server.shutdown()


def _split(update: tuple[dict[str, str], bytes]) -> tuple[dict[str, str], dict[str, str], bytes]:
    """receive_webhook takes the headers, the query and the body."""
    headers, body = update
    return headers, {}, body


if __name__ == "__main__":
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(
            main(Path(sys.argv[1]).read_text(encoding="utf-8").strip(), Path(folder) / "master.key"),
            loop_factory=factory,
        )
```

## 6. النشر والإصدارات والعقود المجمدة

انشر الحزمة بـ `pyproject.toml`. الإصدار إصدار حزمتك. مجموعة المداخل هي
`kazsocial.modules`. اسم المدخل هو معرّف الوحدة. اعتمد على KazSocial. لا تعتمد
على حزمة تطوير المنصة وقت الاستيراد. استوردها داخل طريقة المحوّل التي
تناديها.

بوابة استيراد هذا المستودع لا تفحص حزمة خارجية. فحص الوحدة ما زال يفحص
استيراد تلك الحزمة لوحدات KazSocial الأخرى. أبق أي استيراد لحزمة تطوير داخل
طريقة المحوّل على كل حال. لا تعدّل بوابة KazSocial، ولا تضف سطر `sdk_homes`
لحزمة لا يفحصها هذا المستودع.

`version` في `module.toml` إصدار الوحدة. ليس إصدار النواة. `kernel` هو
مدى KazSocial الذي يقبله بيانك، مثل `>=0.1,<1`.

حالة العقد على البيان. المفاتيح هي `contract` و `contract_fingerprint` و
`contract_decision`. إذا حُذفت، `contract` هو `draft`. `frozen` يحتاج
بصمة و `contract_decision` أكبر من صفر. يعرف الفحص أرقام قرارات KazSocial من
الحزمة المثبّتة، فلا يحتاج نسخة المستودع. والوحدة الخارجية تسجّل قرارها في
`decisions.md` بجانب `module.toml`، بالجدول نفسه: صف أول خانة فيه الرقم
وآخر خانة تقول **Decided**. القالب يحذف المفاتيح، فيبقى
`draft`. لا ملف منفصل يحمل العقد. يصبح `frozen` فقط عندما يمر به مسار
يعمل.

أثبتت الخطوة 9 هذه العقود على المحاكي. هي التي مر بها مسار يعمل:

- `kazsocial.start`، بما فيه السجلات والترحيلات وتثبيت الملف.
- `DatabasePort.transaction` على محوّل Postgres.
- تطبيق الملف للشخصي وللشركة.
- طرق مخزن المحادثات التي يناديها ذلك المسار: الحسابات، والأشخاص،
  والإدخال، والمسودات، والإصدارات، والمنشورات.
- دفتر الأثر: البدء، والإنهاء، والتنفيذ، والمطابقة.
- `FlowService.run` وخانة الجواب.
- `Governor.decide` و `Governor.permit`، بما فيه دالة قاعدة البيانات التي
  تقول هل يجوز للطلب أن يأذن.
- `NetworkPort` على محاكي إكس: القدرات، والقواعد، والفحص، والربط، والرد،
  والرسالة الخاصة، والمطابقة.
- سياج البيانات وصياغة الرد.
- فحص ويب هوك تيليغرام، وقراءته، وإرسال البطاقة، وجداول بطاقات الاعتماد.
- عميل HTTP المثبت، بما فيه فحص العنوان وإخفاء رمز البوت.
- سر ويب هوك فارغ، وهو يرفض التحديث.

ما زال غير مثبت، لذلك ليس مجمدا: حساب حي، وعميل إكس الرسمي، و`fetch_new`،
والحذف، والنشر، وويب هوك ذلك العميل، والذاكرة، والمعرفة، وواجهة HTTP،
وواجهة الاستخدام.

## 7. قائمة التحقق

1. اقرأ الشروط الحالية. اكتب الصفحة والتاريخ. علّم القواعد.
2. انسخ قالب الشبكة أو قالب القناة. املأ الاسم والبادئة.
3. اضبط معرّف البيان والبادئة وبادئة الجداول. اطلب الوحدات التي تستورد
   منافذها، و`storage` عندما يشير ترحيل إلى `tenants`.
4. للشبكة أعلن معرّف الشبكة والأنواع والإجراءات العلنية والقواعد.
   قناة الموظفين لا تعلن معرّف شبكة ولا نوع تفاعل ولا قاعدة. أعلن المعرّفات
   الموقوفة. العناوين بالإنجليزية والعربية.
5. أضف خيارا لكل قدرة. وجّه كل رابط إلى شفرة حقيقية أو جدول حقيقي.
6. أضف إعدادا بحد أقصى فقط عندما تذكر المنصة الرقم. لا تدع الملف يتجاوزه.
7. طابِق كل حقل سجل بعمود.
8. نفّذ المنفذ. الوهمي يرفع `NotWired`. ارفض سر ويب هوك فارغا. أرسل HTTP
   فقط عبر `HttpClientPort`. أبق الأسرار في الخزنة.
9. أضف محاكيا لا يفتح مقبسا. اختبره.
10. للشبكة: `tenant_id`، وأمن صفوف مفروض، ومحفّز الحذف على `kind` و
    `lifted_at`، وأنواع خاصة تعلنها أيضا. للقناة: `tenant_id` وأمن صفوف
    مفروض، ولا شيء من صفوف الشبكة تلك.
11. شغّل `python -m kazsocial.testing` واختباراتك. الاثنان نظيفان.
12. انشر الحزمة. اترك العقد `draft` حتى يمر به مسار يعمل.
13. يراجع الوحدةَ شخصٌ غير مؤلفها قبل استعمالها.
