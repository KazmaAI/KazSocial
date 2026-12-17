# بناء وحدة

هذا الدليل لمطوّر ثبّت KazmaX ويريد إضافة منصة من غير أن يعدّل KazmaX.
المنصة قد تكون شبكة عامة أو قناة موظفين. الحزمة حزمتك. يحمّل KazmaX
الحزمة عبر مجموعة المداخل `kazmax.modules`.

نقطتا البداية هما [templates/network](../templates/network) و
[templates/channel](../templates/channel). انسخ إحداهما بالأمر
[scripts/new_module.py](../scripts/new_module.py). لا تعدّل النسختين في
هذا المستودع. عدّل النسخة التي عندك.

## 1. ما هو KazmaX

KazmaX إطار. تدير المنظمة وكيلا يقرأ ويرد على الشبكات، ويتحكم فيه الموظفون
من تطبيقات المحادثة. المنظمة حدّ كل صف. الإنجليزية والعربية متساويتان.

الطبقات من الأسفل:

1. النواة: البيانات، والمحمّل، والسجلات، و`Permit`، والبوابات.
   انظر [docs/06-architecture.md](06-architecture.md).
2. الوحدات التي يشحنها المنتج: التخزين، والأمن، والمحادثات، والحاكم،
   والتدفقات، والشبكات الموجودة هنا.
3. وحدتك، تُثبَّت بجانبها، لا داخلها.

يجوز للوحدة أن تستورد النواة، وحزمتها، و`ports` لوحدة تسميها في
`requires`. لا يجوز لها أن تستورد محوّل وحدة أخرى أو خدمتها أو خياراتها.
لا يجوز لها أن تستورد حزمة طرف ثالث إلا داخل طريقة محوّل، وفقط عندما تكون
تلك الحزمة حزمة تطوير تلك الوحدة. لا يُعدَّل القلب لأن المنصة الجديدة
بيانات: معرّفات، وعناوين، وجداول، ومحوّل واحد. تمتلئ السجلات من الوحدات
المثبّتة. لا توجد قائمة مركزية تُرقَّع.

## 2. قبل أن تكتب الشفرة

اقرأ شروط مطوّري المنصة الحالية. سجّل كل قاعدة مع الصفحة والتاريخ الذي
قرأته فيه. قرّر أي القواعد قواعد لا تُخفَّض.

**القاعدة** (floor) قاعدة لا يطفئها ملف تعريف ولا إعداد ولا منظمة.
**المعرّف الموقوف** (held) يبقى متوقفا حتى تسجّل قرارا. الملف الذي يذكره
يُرفض. **القدرة** خيار واحد: معرّف ثابت، وعنوان إنجليزي، وعنوان عربي،
ورابط. **الإجراء العلني** إجراء يراه الجمهور. يعامله الحاكم على أنه علني.
الرد الخاص ليس إجراء علنيا.

أمثلة مكتوبة في [docs/08-modules.md](08-modules.md):

- إكس، تحت «X's rules as floors». الرد فقط بعد أن يبدأ الشخص، ورد واحد
  لكل تفاعل، ولا إشارة بلا دعوة، ورسالة خاصة فقط بعد أن يكتب الشخص، ولا
  تدريب على محتوى المنصة.
- إنستغرام وواتساب وماسنجر، تحت «Instagram, WhatsApp and Messenger as
  floors». نافذة رد، وقالب معتمد حيث تطلبه الشبكة، وطريق إلى شخص.

تسجّل وحدتك قواعدها بالطريقة نفسها، في `kinds.py`، مع الصفحة والتاريخ في
الملاحظات.

## 3. ابدأ من القالب

من نسخة KazmaX:

```text
python scripts/new_module.py network river --title-ar نهر --into river
python scripts/new_module.py channel river --prefix river. --title-ar نهر --into river-channel
```

`river` اسم المنصة. `--title-ar` لازم. الأمر يرفض عنوانا بلا حرف عربي.
البادئة في الأصل `river.`. كل معرّف تسجّله يبدأ بهذه البادئة. الأمر ينسخ
القالب ويستبدل كل اسم عينة: `PlacePort` وكل صنف `Place` آخر، و `place_`
و `place.` والكلمة `place` وحدها في مضيف أو مسار.

KazmaX غير منشور في فهرس حزم. ثبّت هذه النسخة في بيئة افتراضية من جذر
المستودع. قد تكون البيئة من صنع uv. استخدم الأداة نفسها لـ KazmaX ولحزمتك.

مع uv:

```text
uv venv
uv pip install -e .
uv pip install -e river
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

اسم المدخل هو معرّف الوحدة. في قالب الشبكة هذا المعرّف `river.network`.
يجب أن يطابق `id` في `module.toml`.

### المعرّفات والبيان والأنواع

البيان هو `module.toml`. `layer` لشبكة أو لقناة موظفين هو 6. `requires`
يسمي الوحدات التي تستورد `ports` منها. قالب الشبكة يطلب `storage` و
`conversations` و `security`. قالب القناة يطلب `storage` و `channels` و
`security`.

`kinds.py` يحمل الصفوف التي تقرأها السجلات. هذه الكتلة هي العينة. وهي
تعمل:

```python runnable
def demo_kinds() -> None:
    """A network id is a dotted id under the module prefix."""
    from kazmax.kernel.i18n import Bilingual as B
    from kazmax.kernel.registry import Declaration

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


demo_kinds()
```

الملف يعلن أيضا `INTERACTION_KINDS` و `ACTION_KINDS` و `PUBLIC_ACTIONS` و
`HELD`. يجوز أن يجلس معرّف واحد في أكثر من سجل من هذه، وفي `OPTIONS`. لا
يجوز إعلانه مرتين في السجل نفسه. معرّف الإجراء العلني هو أيضا نوع إجراء.
المعرّف الموقوف قد يكون أيضا خيارا. لا تضعه تحت `options_on`. نوع التفاعل
ليس نوع إجراء: ما وصل ليس الإجراء الذي يرسل. يرفض الفحص إجراء علنيا ليس
نوع إجراء، ومعرّفا هو نوع تفاعل ونوع إجراء معا.

### الخيارات والإعدادات والمنافذ

`options.py` خيار واحد لكل قدرة. العنوان `Bilingual`. الرابط هو
`py:<module>:<Class>` أو `py:<module>:<name>` أو `table:<name>`. رابط
الصنف يجب أن يكون مسار الصنف الحقيقي.

`settings.py` يعلن حدا أقصى لا يرفعه ملف التعريف. إعداد العينة
`place.reply.max_chars` حدّه 500.

`ports.py` يحمل السجلات وأي منفذ يخصك وحدك. النشر والرد والحذف تبقى على
`NetworkPort` في
[src/kazmax/modules/conversations/ports.py](../src/kazmax/modules/conversations/ports.py).
السطر الأول في توثيق السجل يسمي الجدول بين علامتي اقتباس مزدوجتين. كل حقل
عمود.

### المحوّل والسر وHTTP

يرث المحوّل `Adapter` والمنفذ. يُبنى بلا وسائط لازمة. الطريقة الوهمية ترفع
`NotWired` لمعرّف `option_id`، حتى عندما يناديها الفحص بوسائط فارغة.

سر الويب هوك الفارغ يُرفض. الرأس الناقص لا يساوي سرا فارغا:

```python runnable
def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is missing or blank."""
    return not bool(secret and secret.strip())


def demo_secret() -> None:
    """An empty secret is refused. A real secret is not treated as empty."""
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False


demo_secret()
```

الوهمي لا يدّعي أنه موصول:

```python runnable
def demo_stub() -> None:
    """A stub raises NotWired for its option id."""
    from kazmax.kernel.errors import NotWired, not_wired

    try:
        not_wired("place.network")
    except NotWired as exc:
        assert exc.option_id == "place.network"
    else:
        raise AssertionError("a stub must raise NotWired")


demo_stub()
```

HTTP الخارج يمر عبر `HttpClientPort` في
[src/kazmax/modules/security/ports.py](../src/kazmax/modules/security/ports.py).
مرّر العميل في إعداد المحوّل تحت `http`. لا تستورد `httpx`. العينة لا تفتح
مقبسا:

```python runnable
async def post_json(ctx: object, client: object, url: str, body: bytes) -> object:
    """Send one POST. ``client`` is an HttpClientPort. This function opens no socket."""
    from kazmax.modules.security.ports import OutboundRequest

    request = OutboundRequest(method="POST", url=url, body=body, timeout_s=10.0)
    return await client.request(ctx, request)  # type: ignore[attr-defined]


def demo_http() -> None:
    """A fake client records the request. Nothing is sent."""
    import asyncio

    from kazmax.modules.security.ports import OutboundRequest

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
        await post_json(object(), client, "https://127.0.0.1/place", b"{}")
        assert len(client.calls) == 1
        assert client.calls[0].method == "POST"
        assert client.calls[0].url == "https://127.0.0.1/place"

    asyncio.run(run())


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


demo_simulator()
```

### الترحيلات والحذف والأنواع الخاصة

جدول المنظمة فيه `tenant_id uuid not null`، وأمن الصفوف مفعّل ومفروض،
وسياسة واحدة على الإعداد kazmax.tenant_id. العينة هي
[templates/network/kazmax_place_network/migrations/0001_notes.sql](../templates/network/kazmax_place_network/migrations/0001_notes.sql).

الحذف على الشبكة شاهد في `conv_network_deletions`. لا يخزّن محتوى. محفّزك هو:

```text
after insert or update of kind, lifted_at on conv_network_deletions
```

يجب أن يكون `kind` في تلك القائمة. المحفّز الذي يستمع إلى `lifted_at` وحده
لا يعمل عندما يضبط البيان `kind` فقط. الفحص لا يعدّ قائمة الأعمدة إثباتا.
يطبق SQL، ويخزّن صفا، ويضبط `kind` فقط بينما `lifted_at` ما زال فارغا،
ويطلب أن تُمسح `body`. رفع لاحق لا يكتب شيئا. ارجع بلا مسح فقط عندما
`NEW.lifted_at` ليس فارغا. لا ترجع لأن `OLD.lifted_at` فارغ: ذلك الصف لم
يُرفع قط، وتحديث `kind` فقط يجب أن يمسح النسخة. المسح يفرغ النص. لا يحذف
الشاهد. يبقى الشاهد حتى يُحذف الحساب.

نوع التفاعل الخاص صف في `conv_private_kinds`. يجب أن يكون النوع أيضا معرّف
`INTERACTION_KINDS`. النوع العلني لا يُدرج. الاحتفاظ بالنص الخاص يحتاج سجل
موافقة. لا تستنتج صفة حساسة ولا تخزّنها.

### دفتر الأثر والإذن والحاكم

الإجراء الخارج يمر بدفتر الأثر. يُفحص مفتاح الإيقاف الشامل أولا. إذا كانت
النتيجة غير معروفة، لا تعد المحاولة. طابِق.

`Permit` يصدره الحاكم فقط. يستلم محوّلك الإذن في `publish` و `reply` و
`send_private` و `delete`. لا ينشئ إذنا. انظر
[src/kazmax/kernel/permit.py](../src/kazmax/kernel/permit.py) و
[src/kazmax/modules/effects/permit.py](../src/kazmax/modules/effects/permit.py).

يقرأ الحاكم قواعدك وإجراءاتك العلنية. لا يستورد محوّلك. الجواب الناقص يرفض.
لا يستطيع الملف إطفاء قاعدة، ولا ضبط رقم يتجاوز الحد في `settings.py`.

### تشغيل الوحدة

ملف التعريف يذكر معرّف الوحدة. الوحدات التي تطلبها تعمل لأن البيان يقول
ذلك. القواعد ليست تحت `options_on`. المعرّفات الموقوفة ليست هناك أيضا.
العينة هي
[templates/network/kazmax_place_network/profiles/place.profile.toml](../templates/network/kazmax_place_network/profiles/place.profile.toml).
الإعداد في ذلك الملف 200، تحت الحد 500.

`PROFILES` في `profiles.py`، بجانب `kinds.py`. كل عنصر `Declaration`:
المعرّف، وعنوان بالإنجليزية والعربية. المعرّف هو الملف `profiles/<id>.toml`.
`title_en` و `title_ar` في الملف هما عنوان التصريح. يحمّل الفحص الصف
والملفات. ملف ليس في الصف يُرفض. عنصر في الصف بلا ملف يُرفض. ملف يشغّل
معرّفا موقوفا، أو يطفئ قاعدة، أو يسمي معرّفا غير معروف، أو يضبط رقما فوق
الحد في `settings.py`، يُرفض كما يُرفض ملف مدمج.

## 4. الاختبار

من البيئة التي ثُبّتت فيها حزمتك:

```text
python -m kazmax.testing river.network
```

احذف المعرّف لفحص كل وحدة إضافة مثبّتة. يحمّل الأمر المدخل بجانب الوحدات
المدمجة، ويشغّل
[src/kazmax/testing/network.py](../src/kazmax/testing/network.py) أو
[src/kazmax/testing/channel.py](../src/kazmax/testing/channel.py)، ويطبّق
الترحيلات على Postgres جديد يستمع على 127.0.0.1، ويقرأ كل جدول من جداولك
بدور ليس مستخدما فائقا. يجب أن يستطيع Docker تشغيل
`pgvector/pgvector:pg18`. اسم الحاوية `kazmax-module-check` وتُزال في
النهاية. لا تُستدعى شبكة حية.

يطبع الأمر كل خطوة أنهاها، بالإنجليزية والعربية: تحميل الوحدة، تطبيق
الترحيلات على `kazmax-module-check`، فحص أمن الصفوف بدور ليس مستخدما
فائقا، إثبات سلوك الحذف (لوحدة شبكة فقط)، والتحقق من ملفات التعريف. لا
يطبع خطوة تخطاها. إذا كان Docker أو الصورة غير متاحين، يخرج برمز غير
صفر ويطبع المشكلة باللغتين. لا يطبع `No problems` في تلك الجولة.

عندما تنتهي كل خطوة تنطبق ولا يُرفض شيء، السطر الأخير هو
`No problems. لا مشكلات.`

المشكلة أربعة أسطر: `problem` و `المشكلة` و `what to do` و `ماذا تفعل`.
السطر الإنجليزي نص الفحص نفسه ويسمي المعرّف أو الجدول. الأسطر الأخرى تقول
ما الخطأ وما الذي يُغيَّر. المعتاد منها:

| ما يحويه السطر الإنجليزي | ماذا تفعل |
|---|---|
| `no floors` | أضف `FLOORS` في `kinds.py`. |
| `no network id` | أضف `NETWORKS` في `kinds.py`. |
| `not under its prefixes` | ابدأ المعرّف ببادئتك. |
| `does not fire on kind` | استمع إلى `kind` و `lifted_at`. |
| `is not an interaction kind` | أعلن النوع الخاص في `INTERACTION_KINDS`. |
| `returned instead of raising NotWired` | ارفع `NotWired` من الوهمي. |
| `wrong port signature` | استخدم أسماء معاملات المنفذ. |
| `no 'tenant_id uuid not null'` | أضف هذا العمود. |
| `row level security not forced` | افرض أمن الصفوف. |
| `a row was visible to another organisation` | يجب أن تصفّي السياسة على الإعداد kazmax.tenant_id. |
| `implements NetworkPort` | قناة الموظفين تنفّذ `ChannelPort` فقط. |

اختباراتك تعيش بجانب الحزمة، لا داخلها، حتى لا يستوردها الفحص. اختبارات
القالب هي `templates/network/tests/test_module.py` و
`templates/channel/tests/test_module.py`. تستخدم المحاكي وعميلا مزيفا لـ HTTP. لا
تفتح مقبسا.

## 5. قناة الموظفين

قناة الموظفين هي الطريقة التي يعتمد بها الأعضاء ويتحكمون في الوكيل. ليست
شبكة عامة.

- لا `NETWORKS`، ولا أنواع تفاعل، ولا قواعد خاصة بها، ولا
  `on_network_deletion`، ولا صف في `conv_private_kinds`.
- ينفّذ المحوّل `ChannelPort` في
  [src/kazmax/modules/channels/ports.py](../src/kazmax/modules/channels/ports.py).
  لا ينفّذ `NetworkPort`.
- بطاقة الاعتماد رسالة بأزرار. إرسالها يمر أيضا عبر `HttpClientPort`.
  القرار صف يملكه الحاكم من قبل. محوّلك لا يحسب الأصوات.
- ربط العضو يستخدم رمزا لمرة واحدة. الاسترداد الثاني يفشل. محاكي العينة
  ليس مخزن الربط في الإنتاج. يُظهر القاعدة:

```python runnable
class PlaceChannelSimulator:
    """Approval cards and a one-time link code. A code works once."""

    def __init__(self) -> None:
        self.cards: list[str] = []
        self._codes: dict[str, str] = {}

    def send_card(self, text: str) -> None:
        """Record one approval card. Nothing is sent to a chat app."""
        self.cards.append(text)

    def issue_code(self, member: str) -> str:
        """A one-time code for one member."""
        code = "one-time"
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
    sim = PlaceChannelSimulator()
    sim.send_card("approve")
    assert sim.cards == ["approve"]
    assert sim.issue_code("member-1") == "one-time"
    assert sim.redeem("one-time") == "member-1"
    try:
        sim.redeem("one-time")
    except ValueError as exc:
        assert str(exc) == "unknown code"
    else:
        raise AssertionError("a one-time code was redeemed twice")


demo_simulator()
```

مخزن الربط في الإنتاج هو `ChannelLinkStore` في
`kazmax.modules.channels.ports`. الرمز الذي يُرى مرتين لا يربط أحدا.

## 6. النشر والإصدارات والعقود المجمدة

انشر الحزمة بـ `pyproject.toml`. الإصدار إصدار حزمتك. مجموعة المداخل هي
`kazmax.modules`. اسم المدخل هو معرّف الوحدة. اعتمد على KazmaX. لا تعتمد
على حزمة تطوير المنصة وقت الاستيراد. استوردها داخل طريقة المحوّل التي
تناديها. الحزمة خارج هذا المستودع لا يفحصها بوابة البيوت. أبق الاستيراد
داخل الطريقة على كل حال.

`version` في `module.toml` إصدار الوحدة. ليس إصدار النواة. `kernel` هو
مدى KazmaX الذي يقبله بيانك، مثل `>=0.1,<1`.

العقد `draft` حتى يمر به مسار يعمل. يصبح `frozen` عندما يكون ذلك المسار
حقيقيا: لا تتغير المنافذ إلا مع قرار في
[docs/04-decisions.md](04-decisions.md) وبصمة مسجّلة. يبقى القالب `draft`.

أثبتت الخطوة 9 هذه العقود على المحاكي. هي التي مر بها مسار يعمل:

- `kazmax.start`، بما فيه السجلات والترحيلات وتثبيت الملف.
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
3. اضبط معرّف البيان والبادئة وبادئة الجداول. اطلب فقط الوحدات التي
   تستورد منافذها.
4. أعلن معرّف الشبكة، أو لا تعلن شيئا للقناة. أعلن الأنواع والإجراءات
   العلنية والقواعد والمعرّفات الموقوفة. العناوين بالإنجليزية والعربية.
5. أضف خيارا لكل قدرة. وجّه كل رابط إلى شفرة حقيقية أو جدول حقيقي.
6. أضف إعدادات بحد أقصى. لا تدع الملف يتجاوزه.
7. طابِق كل حقل سجل بعمود.
8. نفّذ المنفذ. الوهمي يرفع `NotWired`. ارفض سر ويب هوك فارغا. أرسل HTTP
   فقط عبر `HttpClientPort`. أبق الأسرار في الخزنة.
9. أضف محاكيا لا يفتح مقبسا. اختبره.
10. للشبكة: `tenant_id`، وأمن صفوف مفروض، ومحفّز الحذف على `kind` و
    `lifted_at`، وأنواع خاصة تعلنها أيضا. للقناة: `tenant_id` وأمن صفوف
    مفروض، ولا شيء من صفوف الشبكة تلك.
11. شغّل `python -m kazmax.testing` واختباراتك. الاثنان نظيفان.
12. انشر الحزمة. اترك العقد `draft` حتى يمر به مسار يعمل.
