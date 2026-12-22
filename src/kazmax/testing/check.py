"""Check one outside module and print each problem in English and Arabic.

``python -m kazmax.testing`` checks every module offered through the
``kazmax.modules`` entry points. A module id argument checks that module only.
The database is a new Postgres on 127.0.0.1. The container is removed at the end.
No live network is called.
"""

from __future__ import annotations

import subprocess
import sys
import time
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from kazmax.kernel.loader import ModuleInfo
from kazmax.modules.security.adapters.isolate import OutsideSocket, guard

_IMAGE = "pgvector/pgvector:pg18"
_CONTAINER_PREFIX = "kazmax-module-check-"
_state = {"container": ""}


class ContainerExists(RuntimeError):
    """The named container is already there. This run did not create it."""

    def __init__(self, name: str) -> None:
        super().__init__(
            f"Refusing to start: container {name} already exists. "
            "The check does not remove a container it did not create."
        )
_DATABASE = "kazmax_check_test"
_TENANT = "00000000-0000-7000-8000-0000000000c1"
_OTHER = "00000000-0000-7000-8000-0000000000c2"
_WORKSPACE = "00000000-0000-7000-8000-0000000000c3"
_ACCOUNT = "00000000-0000-7000-8000-0000000000c4"
_SKIP = object()
_ROLE = "kazmax_check_probe"


@dataclass(frozen=True, slots=True)
class Explained:
    """One problem, and what the developer does about it, in both languages."""

    en: str
    ar: str
    do_en: str
    do_ar: str


def _item(en: str, ar: str, do_en: str, do_ar: str) -> Explained:
    return Explained(en, ar, do_en, do_ar)


# (needle, Arabic statement, what to do in English, what to do in Arabic)
_REMEDIES: tuple[tuple[str, str, str, str], ...] = (
    ("different Arabic",
     "العنوان العربي ناقص أو يطابق الإنجليزي.",
     "Give the manifest an English title and a different Arabic title.",
     "امنح البيان عنوانا إنجليزيا وعنوانا عربيا مختلفا."),
    ("no id prefix",
     "الوحدة بلا بادئة لمعرّفاتها.",
     "Set prefixes in module.toml. Every id must start with one of them.",
     "ضع prefixes في module.toml. كل معرّف يبدأ بإحداها."),
    ("not under its prefixes",
     "معرّف خارج بادئات الوحدة.",
     "Change the id so it starts with a prefix in module.toml.",
     "غيّر المعرّف ليبدأ ببادئة في module.toml."),
    ("not dotted lowercase",
     "المعرّف ليس أحرفا صغيرة بنقاط.",
     "Use lowercase words separated by dots, such as river.network.",
     "استخدم كلمات صغيرة تفصلها نقاط، مثل river.network."),
    ("is declared by",
     "المعرّف معلن في أكثر من وحدة.",
     "Keep the id in one module.",
     "أبق المعرّف في وحدة واحدة."),
    ("no tuple",
     "ملف التصريح بلا الصف المطلوب.",
     "Add the missing tuple in that file.",
     "أضف الصف الناقص في ذلك الملف."),
    ("cannot be imported",
     "تعذّر استيراد ملف من الوحدة.",
     "Fix the import error named in the English line.",
     "أصلح خطأ الاستيراد المذكور في السطر الإنجليزي."),
    ("imports ",
     "الوحدة تستورد ما لا يجوز لها.",
     "Import the kernel, your package, or the ports of a module you require.",
     "استورد النواة أو حزمتك أو منافذ وحدة تذكرها في requires."),
    ("has no column",
     "حقل في السجل بلا عمود في الجدول.",
     "Add the column, or remove the field. The docstring names the table.",
     "أضف العمود أو احذف الحقل. سطر التوثيق الأول يسمي الجدول."),
    ("no 'tenant_id uuid not null'",
     "الجدول بلا tenant_id uuid not null.",
     "Add tenant_id uuid not null to the table.",
     "أضف tenant_id uuid not null إلى الجدول."),
    ("row level security not enabled",
     "أمن الصفوف غير مفعّل.",
     "Enable row level security on the table.",
     "فعّل أمن الصفوف على الجدول."),
    ("row level security not forced",
     "أمن الصفوف غير مفروض.",
     "Force row level security on the table.",
     "افرض أمن الصفوف على الجدول."),
    ("no row security policy",
     "الجدول بلا سياسة أمن صفوف.",
     "Add one policy that matches kazmax.tenant_id.",
     "أضف سياسة تطابق kazmax.tenant_id."),
    ("does not start with",
     "اسم الجدول لا يبدأ ببادئة الوحدة.",
     "Rename the table so it starts with a table_prefix.",
     "أعد تسمية الجدول ليبدأ ببادئة الجداول."),
    ("missing port method",
     "المحوّل لا ينفّذ طريقة من المنفذ.",
     "Add the method with the port's parameter names.",
     "أضف الطريقة بأسماء معاملات المنفذ."),
    ("wrong port signature",
     "أسماء معاملات الطريقة لا تطابق المنفذ.",
     "Copy the port's parameter names, in the same order.",
     "انسخ أسماء معاملات المنفذ بالترتيب نفسه."),
    ("no option_id",
     "المحوّل بلا option_id.",
     "Set option_id to an option you declare.",
     "اجعل option_id خيارا تعلنه."),
    ("is declared public and private",
     "الإجراء معلن علنيًا وخاصًا معا.",
     "Declare an action in PUBLIC_ACTIONS or PRIVATE_ACTIONS, not both.",
     "أعلن الإجراء في PUBLIC_ACTIONS أو PRIVATE_ACTIONS، لا في الاثنين."),
    ("is not declared public or private",
     "إجراء التدفق غير معلن علنيًا ولا خاصًا.",
     "Declare each flow action in PUBLIC_ACTIONS or PRIVATE_ACTIONS.",
     "أعلن كل إجراء تدفق في PUBLIC_ACTIONS أو PRIVATE_ACTIONS."),
    ("private action",
     "إجراء خاص ليس نوع إجراء.",
     "PRIVATE_ACTIONS names an action in ACTION_KINDS.",
     "PRIVATE_ACTIONS يسمي إجراء في ACTION_KINDS."),
    ("is not declared",
     "option_id بلا خيار معلن.",
     "Declare that option in options.py.",
     "أعلن هذا الخيار في options.py."),
    ("is anchored to",
     "رابط الخيار لا يشير إلى هذا الصنف.",
     "Point the option anchor at py:<module>:<Class>.",
     "وجّه رابط الخيار إلى py:<module>:<Class>."),
    ("sent before raising",
     "أُرسل طلب قبل رفع NotWired.",
     "Raise NotWired before any request. A stub does not send first.",
     "ارفع NotWired قبل أي طلب. الطريقة الوهمية لا ترسل أولا."),
    ("sent from a stub",
     "طريقة وهمية أرسلت طلبا.",
     "Raise NotWired, or mark that method's option wired.",
     "ارفع NotWired، أو اجعل خيار هذه الطريقة موصولا."),
    ("a pure method raised NotWired",
     "طريقة خالصة رفعت NotWired.",
     "A pure method answers from its inputs. Do not raise NotWired.",
     "الطريقة الخالصة تجيب من مدخلاتها. لا ترفع NotWired."),
    ("returned instead of raising NotWired",
     "طريقة وهمية أعادت قيمة بدل NotWired.",
     "Raise NotWired(option_id) from every stub method.",
     "ارفع NotWired(option_id) من كل طريقة وهمية."),
    ("raised NotWired",
     "NotWired استخدم معرّفا غير option_id.",
     "Raise NotWired with this class's option_id.",
     "ارفع NotWired بمعرّف option_id لهذا الصنف."),
    ("not NotWired",
     "الطريقة الوهمية رفعت استثناء آخر.",
     "Raise NotWired, including when the check passes empty arguments.",
     "ارفع NotWired، حتى عندما يمرر الفحص وسائط فارغة."),
    ("does not build with no arguments",
     "المحوّل لا يُبنى بلا وسائط.",
     "Keep the constructor's arguments optional.",
     "اجعل وسائط المنشئ اختيارية."),
    ("no adapter implements NetworkPort",
     "لا محوّل ينفّذ NetworkPort.",
     "Add an Adapter in adapters/ that subclasses NetworkPort.",
     "أضف Adapter في adapters/ يرث NetworkPort."),
    ("no adapter implements ChannelPort",
     "لا محوّل ينفّذ ChannelPort.",
     "Add an Adapter in adapters/ that subclasses ChannelPort.",
     "أضف Adapter في adapters/ يرث ChannelPort."),
    ("no on_network_deletion",
     "لا دالة on_network_deletion.",
     "Define on_network_deletion in the module.",
     "عرّف on_network_deletion في الوحدة."),
    ("no SQL trigger",
     "لا محفّز SQL على conv_network_deletions.",
     "Add a trigger on conv_network_deletions in the migration.",
     "أضف محفّزا على conv_network_deletions في الترحيل."),
    ("does not fire on kind",
     "المحفّز لا يعمل عند تغيّر kind.",
     "Listen for update of kind, lifted_at. Do not listen for lifted_at alone.",
     "استمع إلى update of kind, lifted_at. لا تكتف بـ lifted_at."),
    ("no network id",
     "لا معرّف شبكة.",
     "Add NETWORKS in kinds.py.",
     "أضف NETWORKS في kinds.py."),
    ("no floors",
     "لا قواعد (floors).",
     "Add FLOORS in kinds.py. A profile cannot turn a floor off.",
     "أضف FLOORS في kinds.py. الملف لا يستطيع إيقاف قاعدة."),
    ("is not an interaction kind",
     "نوع خاص غير معلن كنوع تفاعل.",
     "Declare the kind in INTERACTION_KINDS before inserting it.",
     "أعلن النوع في INTERACTION_KINDS قبل إدراجه."),
    ("implements NetworkPort",
     "قناة موظفين تنفّذ NetworkPort.",
     "Implement ChannelPort. A staff channel is not a public network.",
     "نفّذ ChannelPort. قناة الموظفين ليست شبكة عامة."),
    ("handles a network deletion",
     "قناة موظفين تعالج حذفا على شبكة.",
     "Remove on_network_deletion. Staff chat has no network deletion.",
     "احذف on_network_deletion. دردشة الموظفين بلا حذف شبكة."),
    ("private interaction kind",
     "قناة موظفين تسجّل نوع تفاعل خاص.",
     "Do not insert into conv_private_kinds.",
     "لا تدرج في conv_private_kinds."),
    ("no ports.py",
     "الوحدة بلا ports.py.",
     "Add ports.py. A record's first docstring line names its table.",
     "أضف ports.py. السطر الأول في توثيق السجل يسمي جدوله."),
    ("higher layer",
     "الوحدة تعتمد على طبقة أعلى.",
     "Require a module in the same layer or a lower one.",
     "اجعل الاعتماد على وحدة في الطبقة نفسها أو طبقة أدنى."),
    ("is not an action kind",
     "الإجراء العلني ليس نوع إجراء.",
     "Declare that id in ACTION_KINDS as well.",
     "أعلن هذا المعرّف في ACTION_KINDS أيضا."),
    ("is also an action kind",
     "نوع التفاعل هو أيضا نوع إجراء.",
     "Keep what arrived in INTERACTION_KINDS. Use another id for the action that sends.",
     "أبق ما وصل في INTERACTION_KINDS. استخدم معرّفا آخر للإجراء الذي يرسل."),
    ("is not registered",
     "ملف تعريف غير مسجّل.",
     "Add a Declaration for that file in profiles.py, or remove the file.",
     "أضف Declaration لهذا الملف في profiles.py، أو احذف الملف."),
    ("has no data file",
     "تسجيل بلا ملف بيانات.",
     "Add profiles/<id>.toml, or remove the Declaration.",
     "أضف profiles/<id>.toml، أو احذف Declaration."),
    ("does not match its file",
     "التسجيل لا يطابق ملفه.",
     "Use the same id and the same English and Arabic titles in both places.",
     "استخدم المعرّف نفسه والعنوانين نفسهما في الموضعين."),
    ("did not clear the copy",
     "حذف يغيّر kind فقط لم يمسح النسخة.",
     "Clear the copy when lifted_at is null. Do not return because the old value is null.",
     "امسح النسخة عندما يكون lifted_at فارغا. لا ترجع لأن القيمة القديمة فارغة."),
    ("wrote the copy back",
     "الرفع أعاد كتابة النسخة.",
     "When lifted_at is set, return without writing the text back.",
     "عندما يُضبط lifted_at، ارجع من غير أن تعيد النص."),
    ("no body column",
     "لا عمود body لإثبات الحذف.",
     "Store the copy in a column named body so the check can prove the deletion.",
     "خزّن النسخة في عمود اسمه body حتى يثبت الفحص الحذف."),
    ("Docker or the image",
     "Docker أو الصورة غير متاحة.",
     "Start Docker and make that image available, then run the check again.",
     "شغّل Docker ووفّر هذه الصورة، ثم أعد الفحص."),
    ("stays off",
     "معرّف موقوف لا يُشغَّل.",
     "Remove that id from options_on. A held id stays off.",
     "احذف هذا المعرّف من options_on. المعرّف الموقوف يبقى متوقفا."),
    ("is not a choice",
     "القاعدة ليست خيارا.",
     "Remove that id from options_off. A profile cannot turn a floor off.",
     "احذف هذا المعرّف من options_off. الملف لا يستطيع إيقاف قاعدة."),
    ("beyond its floor",
     "الإعداد يتجاوز حدّه.",
     "Set the number at or under the maximum in settings.py.",
     "اجعل الرقم عند الحد في settings.py أو دونه."),
    ("is not installed",
     "الوحدة غير مثبّتة.",
     "Name an installed module id in the profile.",
     "سمِّ معرّف وحدة مثبّتة في الملف."),
    ("Unknown id",
     "معرّف غير معروف.",
     "Declare the id, or remove it from the profile.",
     "أعلن المعرّف أو احذفه من الملف."),
    ("opened a socket to",
     "فُتح مقبس إلى عنوان غير 127.0.0.1.",
     "Do not open a socket except to 127.0.0.1 or ::1.",
     "لا تفتح مقبسا إلا إلى 127.0.0.1 أو ::1."),
    ("already exists",
     "الحاوية موجودة من قبل. الفحص لا يحذف حاوية لم ينشئها.",
     "Leave that container. The check creates a new name and removes only that one.",
     "اترك تلك الحاوية. الفحص ينشئ اسما جديدا ولا يحذف إلا إياه."),
    ("did not return an empty tuple",
     "الطريقة الخالصة لم ترجع صفا فارغا.",
     "Return an empty tuple from receive and parse when the request is empty.",
     "أرجع صفا فارغا من receive و parse عندما يكون الطلب فارغا."),
    ("did not return none",
     "التحدي أو المصافحة لم ترجع None.",
     "Return None when the request is not a challenge.",
     "أرجع None عندما لا يكون الطلب تحديا."),
    ("accepted text",
     "شاهد قبر نشط قبل نصا.",
     "Refuse an insert or update that puts text on a row whose tombstone is active.",
     "ارفض الإدراج أو التحديث الذي يضع نصا على صف شاهده نشط."),
    ("other than the deleted",
     "الحذف مسح صفا غير الصف المحذوف.",
     "Clear only the row whose external id matches the tombstone.",
     "امسح فقط الصف الذي يطابق معرّفه الخارجي الشاهد."),
    ("found no row",
     "إثبات الحذف لم يجد صفا.",
     "The proof needs one row in the table that stores the copy.",
     "الإثبات يحتاج صفا واحدا في الجدول الذي يخزّن النسخة."),
    ("could not be written before",
     "تعذّر كتابة نص الفحص قبل الحذف.",
     "The proof writes one text before the tombstone. A constraint that rejects that word is not protection.",
     "الإثبات يكتب نصا واحدا قبل الشاهد. قيد يرفض هذه الكلمة ليس حماية."),
    ("declares a network id",
     "قناة موظفين تعلن معرّف شبكة.",
     "Remove NETWORKS. A staff channel declares no network id.",
     "احذف NETWORKS. قناة الموظفين لا تعلن معرّف شبكة."),
    ("declares an interaction kind",
     "قناة موظفين تعلن نوع تفاعل.",
     "Remove INTERACTION_KINDS. A staff channel declares none.",
     "احذف INTERACTION_KINDS. قناة الموظفين لا تعلن أنواعا."),
    ("declares a floor",
     "قناة موظفين تعلن قاعدة.",
     "Remove FLOORS. A staff channel declares no floor.",
     "احذف FLOORS. قناة الموظفين لا تعلن قاعدة."),
    ("does not match INTAKE",
     "القدرات لا تطابق INTAKE.",
     "Set capabilities extras intake to the same word as INTAKE in kinds.py.",
     "اجعل intake في القدرات الكلمة نفسها التي في INTAKE في kinds.py."),
    ("needs kernel",
     "مدى النواة لا يقبل هذه النواة.",
     "Set kernel in module.toml to a range this kernel satisfies, such as >=0.1,<1.",
     "اجعل kernel في module.toml مدى تقبله هذه النواة، مثل >=0.1,<1."),
    ("frozen ports",
     "بصمة العقد المجمد لا تطابق ports.py.",
     "Record the fingerprint the check prints, and a decision that is Decided.",
     "سجّل البصمة التي يطبعها الفحص، وقرار حالته Decided."),
    ("does not resolve",
     "رابط الخيار لا يُحل.",
     "Point the anchor at an object that imports.",
     "وجّه الرابط إلى كائن يُستورد."),
    ("is not async",
     "طريقة المنفذ ليست async.",
     "Declare the method with async def.",
     "أعلن الطريقة بـ async def."),
    ("literal code",
     "قناة الموظفين تستخدم الرمز الحرفي one-time.",
     "Issue a fresh code for each member. Do not return the literal one-time.",
     "أصدر رمزا جديدا لكل عضو. لا ترجع الحرفي one-time."),
    ("reuses one code",
     "رمز واحد يُستخدم لعضوين.",
     "A second member gets another code, and the first member's code still redeems.",
     "العضو الثاني يأخذ رمزا آخر، ورمز العضو الأول ما زال يُسترد."),
    ("not bound to a draft",
     "البطاقة غير مربوطة بإصدار مسودة.",
     "send_card takes draft_id and version, and a blank version is refused.",
     "send_card تأخذ draft_id و version، والإصدار الفارغ يُرفض."),
    ("blank version",
     "البطاقة قبلت إصدارا فارغا.",
     "Refuse a blank draft id or a blank version.",
     "ارفض معرّف مسودة فارغا أو إصدارا فارغا."),
    ("redeemed twice",
     "رمزا لمرة واحدة استُرد مرتين.",
     "The second redeem of the same code fails.",
     "الاسترداد الثاني للرمز نفسه يفشل."),
    ("did not return NetworkCapabilities",
     "القدرات ليست NetworkCapabilities.",
     "Return NetworkCapabilities from capabilities. Do not call the platform.",
     "أرجع NetworkCapabilities من capabilities. لا تناد المنصة."),
    ("did not return a FloorVerdict",
     "القواعد لا ترجع FloorVerdict.",
     "Return one FloorVerdict for each id in FLOORS.",
     "أرجع FloorVerdict واحدا لكل معرّف في FLOORS."),
    ("is not a declared floor",
     "حكم لمعرّف غير معلن.",
     "Return a verdict only for an id in FLOORS.",
     "أرجع حكما فقط لمعرّف في FLOORS."),
    ("missing verdict",
     "قاعدة بلا حكم.",
     "Return one FloorVerdict for every id in FLOORS.",
     "أرجع FloorVerdict واحدا لكل معرّف في FLOORS."),
    ("more than one verdict",
     "أكثر من حكم لقاعدة واحدة.",
     "Return each floor id once.",
     "أرجع كل معرّف قاعدة مرة واحدة."),
    ("intake must be",
     "الإدخال ليس polling أو stream أو webhook.",
     "Set INTAKE in kinds.py to polling, stream, or webhook.",
     "اجعل INTAKE في kinds.py أحد polling أو stream أو webhook."),
    ("ACTION_METHODS",
     "ربط الإجراء لا يقبله وقت التشغيل.",
     "Each ACTION_METHODS entry is an action, a port method, and a role the runtime calls.",
     "كل سطر في ACTION_METHODS إجراء وطريقة منفذ ودور يناديه وقت التشغيل."),
    ("no adapter is reachable",
     "لا محول يمكن لوقت التشغيل بلوغه.",
     "The network id and the adapter option id are the same id.",
     "معرّف الشبكة ومعرّف خيار المحول معرّف واحد."),
    ("does not complete against its own simulator",
     "الإجراء لا يكتمل مع محاكيه.",
     "With a permit that covers the call, the action returns EffectResult(Outcome.DONE).",
     "بإذن يغطي النداء، يرجع الإجراء EffectResult(Outcome.DONE)."),
    ("outside packages only in adapters",
     "الوحدة تستورد حزمة خارجية في غير المحوّلات.",
     "Import the SDK only inside adapters/, inside the method that needs it.",
     "استورد SDK داخل adapters/ فقط، داخل الطريقة التي تحتاجه."),
    ("creates a Permit",
     "الوحدة تنشئ Permit بنفسها.",
     "Only the governor issues a permit. Take one as an argument.",
     "الحاكم وحده يصدر الإذن. خذ الإذن وسيطة."),
    ("did not return NetworkFloor",
     "القواعد لا ترجع NetworkFloor.",
     "floors returns one NetworkFloor per declared id, not a verdict.",
     "floors ترجع NetworkFloor واحدا لكل معرّف معلن، لا حكما."),
    ("accepted a permit that does not cover",
     "الإجراء قبل إذنا لا يغطيه.",
     "Check permit.allows(tenant, action, network, account, now) before acting.",
     "افحص permit.allows(tenant, action, network, account, now) قبل التنفيذ."),
    ("not FetchResult",
     "النتيجة ليست FetchResult.",
     "fetch_new returns FetchResult. Do not return a type this module invented.",
     "fetch_new ترجع FetchResult. لا ترجع نوعا اخترعته هذه الوحدة."),
    ("not EffectResult",
     "النتيجة ليست EffectResult.",
     "An outward action returns EffectResult. Do not return a type this module invented.",
     "الإجراء الصادر يرجع EffectResult. لا ترجع نوعا اخترعته هذه الوحدة."),
    ("is bound twice",
     "الإجراء مربوط مرتين.",
     "Name each action once in ACTION_METHODS.",
     "سمّ كل إجراء مرة واحدة في ACTION_METHODS."),
    ("does not match role",
     "توقيع الطريقة لا يطابق الدور.",
     "The role in_reply_to, person or conversation takes the external id. new and external do not.",
     "دور in_reply_to أو person أو conversation يأخذ المعرّف الخارجي. new و external لا يأخذانه."),
    ("is not an action kind",
     "الإجراء ليس نوع إجراء معلنا.",
     "Bind an action id that the registries declare.",
     "اربط معرّف إجراء تعلنه السجلات."),
    ("is not on the adapter",
     "الطريقة ليست على المحول.",
     "ACTION_METHODS names a method the adapter defines.",
     "ACTION_METHODS يسمي طريقة يعرّفها المحول."),
    ("a wired method raised",
     "طريقة موصولة لم تعمل.",
     "A wired method returns its result. NotWired and an unexpected error are failures.",
     "الطريقة الموصولة ترجع نتيجتها. NotWired والخطأ غير المتوقع فشل."),
    ("without an external id",
     "الرسالة الموصولة بلا معرّف خارجي.",
     "send_card returns SentMessage with a non-empty external id.",
     "send_card ترجع SentMessage بمعرّف خارجي غير فارغ."),
    ("a wired method returned",
     "الطريقة الموصولة رجعت غير نوع المنفذ.",
     "A wired method returns the port's result type.",
     "الطريقة الموصولة ترجع نوع نتيجة المنفذ."),
    ("accepted a webhook that was not signed",
     "التحقق قبل توقيعا غير صحيح.",
     "verify_webhook is false for a missing signature, a wrong signature, a stale timestamp and a bad body.",
     "verify_webhook ترجع false لتوقيع مفقود أو خاطئ أو وقت قديم أو جسم تالف."),
    ("no signed webhook fixture",
     "لا مثال موقّع تملكه الوحدة.",
     "Add fixtures.SIGNED_WEBHOOK with the secret, the body, the timestamp and the headers.",
     "أضف fixtures.SIGNED_WEBHOOK بالسر والجسم والوقت والترويسات."),
    ("rejected its signed webhook",
     "التحقق رفض توقيع الوحدة نفسها.",
     "verify_webhook returns true for that fixture.",
     "verify_webhook ترجع true لذلك المثال."),
    ("did not return a boolean",
     "التحقق لم يرجع قيمة منطقية.",
     "Return True or False.",
     "أرجع True أو False."),
    ("accepted an altered webhook body",
     "التحقق قبل جسما مغيّرا.",
     "A changed body is false.",
     "الجسم المغيّر يرجع false."),
    ("accepted a webhook signed with the wrong secret",
     "التحقق قبل سرا خاطئا.",
     "A different secret is false.",
     "السر المختلف يرجع false."),
    ("accepted a stale webhook",
     "التحقق قبل وقتا قديما.",
     "A time far from the fixture is false.",
     "الوقت البعيد عن المثال يرجع false."),
    ("did not parse the signed event",
     "الحدث الموقّع لم يُفسَّر.",
     "receive or parse_webhook returns the fixture's external id.",
     "receive أو parse_webhook ترجع المعرّف الخارجي في المثال."),
    ("no staff simulator",
     "لا محاك لقناة الموظفين.",
     "Ship the in-memory simulator: a card, a code and a redeem.",
     "أرفق المحاكي في الذاكرة: بطاقة ورمز واسترداد."),
    ("capabilities names",
     "القدرات تسمي شبكة أخرى.",
     "NetworkCapabilities.network is this module's network id.",
     "NetworkCapabilities.network هو معرّف شبكة هذه الوحدة."),
    ("private kind uuid",
     "معرّف نوع خاص مستخدم في وحدة أخرى.",
     "Use a new uuid. The copy command already generates one.",
     "استخدم uuid جديدا. أمر النسخ يولّد واحدا."),
)


def explain(raw: str) -> Explained:
    """The English problem, an Arabic statement, and what to do in both."""
    for needle, ar, do_en, do_ar in _REMEDIES:
        if needle in raw:
            return _item(raw, ar, do_en, do_ar)
    return _item(
        raw,
        "لا يطابق هذا العقد. راجع السطر الإنجليزي.",
        "Open the file named in the English line and fix that check.",
        "افتح الملف المذكور في السطر الإنجليزي وأصلح هذا الفحص.",
    )


def _print(item: Explained) -> None:
    print(f"problem: {item.en}")
    print(f"المشكلة: {item.ar}")
    print(f"what to do: {item.do_en}")
    print(f"ماذا تفعل: {item.do_ar}")
    print()


def _kind(module: ModuleInfo) -> str:
    """A module that implements ChannelPort is checked as a staff channel.

    An adapter that also implements NetworkPort still takes this path, so the
    channel check can reject the network port.
    """
    from kazmax.modules.channels.ports import ChannelPort
    from kazmax.testing.support import adapter_subclasses

    if adapter_subclasses(module, ChannelPort) or module.id.endswith(".channel"):
        return "channel"
    return "network"


def _contract(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[Explained]:
    from kazmax.testing.channel import problems as channel_problems
    from kazmax.testing.network import problems as network_problems

    try:
        if _kind(module) == "channel":
            found = channel_problems(module, installed)
        else:
            found = network_problems(module, installed)
    except Exception as exc:  # shown to the developer, not hidden
        found = [f"{module.id}: {type(exc).__name__}: {exc}"]
    return [explain(item) for item in found]


def ordered_migrations(modules: Sequence[ModuleInfo]) -> list[tuple[str, object]]:
    """Migration files in discover() order. Labels match that order."""
    from pathlib import Path

    from kazmax.kernel.loader import dependency_order
    from kazmax.kernel.sql import migration_files

    legacy = Path(__file__).resolve().parents[1] / "db" / "migrations"
    ordered = dependency_order(tuple(modules))
    early = [item for item in ordered if item.manifest.layer <= 2]
    late = [item for item in ordered if item.manifest.layer > 2]
    found: list[tuple[str, Path]] = []
    for module in (*early,):
        for path in migration_files(module.path):
            found.append((f"{module.id}/{path.stem}", path))
    for path in sorted(legacy.glob("*.sql")):
        found.append((path.stem, path))
    for module in late:
        for path in migration_files(module.path):
            found.append((f"{module.id}/{path.stem}", path))
    return found


def _utf8_stdio() -> None:
    """Write UTF-8 even when the console encoding cannot hold Arabic."""
    for stream in (sys.stdout, sys.stderr):
        if stream is None or not hasattr(stream, "reconfigure"):
            continue
        stream.reconfigure(encoding="utf-8", errors="replace")


def _docker(*args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["docker", *args], capture_output=True, check=False,
            text=True, encoding="utf-8", errors="replace",
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            ["docker", *args], 127, "", "Docker is not available.")


def _done(en: str, ar: str) -> None:
    """One step that finished. A skipped step is not printed."""
    print(f"{en} {ar}", flush=True)


def _docker_unavailable(detail: str) -> Explained:
    text = " ".join(detail.split())[-300:]
    return _item(
        f"Docker or the image {_IMAGE} is not available. {text}",
        f"Docker أو الصورة {_IMAGE} غير متاحة.",
        "Start Docker and make that image available, then run the check again.",
        "شغّل Docker ووفّر هذه الصورة، ثم أعد الفحص.",
    )


def ensure_new_container(name: str, present: object | None = None) -> None:
    """Refuse when *name* already exists. *present* is a test double for inspect."""
    if present is None:
        exists = _docker("inspect", "--type", "container", name).returncode == 0
    else:
        exists = bool(present(name))  # type: ignore[operator]
    if exists:
        raise ContainerExists(name)


def _start(name: str) -> None:
    """Start Postgres under *name* and require its port to be on 127.0.0.1.

    A container this run did not create is left in place. If the port is not
    on 127.0.0.1, the container this run just created is removed.
    """
    ensure_new_container(name)
    started = _docker(
        "run", "-d", "--name", name, "--rm",
        "-p", "127.0.0.1::5432",
        "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
        "-e", "POSTGRES_USER=postgres",
        "-e", "POSTGRES_DB=postgres",
        _IMAGE,
    )
    if started.returncode != 0:
        detail = (started.stderr or started.stdout or "docker run failed")[-400:]
        raise RuntimeError(detail)
    mapped = _docker("port", name, "5432")
    binding = mapped.stdout.strip().splitlines()[0] if mapped.stdout.strip() else ""
    if not binding.startswith("127.0.0.1:"):
        _docker("rm", "-f", name)
        raise RuntimeError(f"the database port is not on 127.0.0.1: {binding!r}")


def _psql(database: str, sql: str) -> str:
    """Run *sql* inside the local container. psql is not a Python import.

    A missing socket means Postgres is still starting. That is retried.
    A SQL error is not.
    """
    last = "psql failed"
    for _ in range(8):
        proc = subprocess.run(
            ["docker", "exec", "-i", _state["container"], "psql", "-v", "ON_ERROR_STOP=1",
             "-U", "postgres", "-d", database, "-q", "-t", "-A"],
            input=sql.encode("utf-8"), capture_output=True, check=False,
        )
        err = proc.stderr.decode("utf-8", "replace")
        out = proc.stdout.decode("utf-8", "replace")
        if proc.returncode == 0:
            return out
        last = err or out
        if "No such file or directory" not in last and "starting up" not in last:
            break
        time.sleep(0.5)
    raise RuntimeError(last[-500:])


def _wait() -> None:
    last = "the database did not answer"
    ready = 0
    for _ in range(120):
        try:
            _psql("postgres", "select 1;")
        except RuntimeError as exc:
            ready = 0
            last = str(exc)
            time.sleep(0.5)
            continue
        ready += 1
        if ready >= 2:
            return
        time.sleep(0.5)
    logs = _docker("logs", "--tail", "20", _state["container"])
    detail = (logs.stderr or logs.stdout or "")[-300:]
    raise RuntimeError(f"{last[-300:]} {detail}")


# r is an ordinary table, p a partitioned table. The tenant proof reads these.
_SUPPORTED_KINDS = frozenset({"r", "p"})
# A view, a materialized view or a foreign table can show rows the proof never reads.
_ROW_KINDS = _SUPPORTED_KINDS | frozenset({"v", "m", "f"})
# The only application schema a module may create a relation in.
_SUPPORTED_SCHEMAS = frozenset({"public"})
_SYSTEM_SCHEMAS = ("pg_catalog", "information_schema", "pg_toast")


@dataclass(frozen=True, slots=True)
class _Relation:
    """One relation in a non-system schema, named ``schema.name``."""

    schema: str
    name: str
    kind: str
    #: ``relrowsecurity|relforcerowsecurity`` from pg_class, or empty when unread.
    flags: str = ""

    @property
    def identity(self) -> str:
        return f"{self.schema}.{self.name}"


def _relation_sql() -> str:
    """Relations that can hold or show rows, outside Postgres's own schemas."""
    schemas = ", ".join(f"'{name}'" for name in _SYSTEM_SCHEMAS)
    kinds = ", ".join(f"'{kind}'" for kind in sorted(_ROW_KINDS))
    return (
        "select n.nspname || '|' || c.relname || '|' || c.relkind::text || '|' || "
        "c.relrowsecurity::text || '|' || c.relforcerowsecurity::text "
        "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        f"where n.nspname not in ({schemas}) "
        "and n.nspname not like 'pg_temp_%' "
        "and n.nspname not like 'pg_toast_temp_%' "
        f"and c.relkind in ({kinds}) "
        "order by 1;"
    )


def _relations() -> tuple[_Relation, ...]:
    """Every application relation, with its schema-qualified name and its flags."""
    found: list[_Relation] = []
    for line in _psql(_DATABASE, _relation_sql()).splitlines():
        parts = line.strip().split("|")
        if len(parts) != 5 or not parts[0] or not parts[1] or not parts[2]:
            continue
        schema, name, kind, enabled, forced = parts
        found.append(_Relation(schema, name, kind, f"{enabled}|{forced}"))
    return tuple(found)


def _unsupported(rel: _Relation, owner: str) -> Explained | None:
    """Refuse a schema or a relation kind the tenant proof does not cover."""
    who = owner or "the database"
    if rel.schema not in _SUPPORTED_SCHEMAS:
        return _item(
            f"{who}: unsupported application schema {rel.identity}",
            f"{who}: مخطط تطبيق غير مدعوم {rel.identity}",
            "Create tables in public. The check refuses any other application schema.",
            "أنشئ الجداول في public. الفحص يرفض أي مخطط تطبيق آخر.",
        )
    if rel.kind not in _SUPPORTED_KINDS:
        return _item(
            f"{who}: unsupported relation {rel.identity}",
            f"{who}: علاقة غير مدعومة {rel.identity}",
            "Use an ordinary or partitioned table. A view or a foreign table is refused.",
            "استخدم جدولا عاديا أو مجزأ. العرض أو الجدول الأجنبي مرفوض.",
        )
    return None


def _qualified(name: str) -> str:
    return name if "." in name else f"public.{name}"


def _unaccounted(
    baseline: set[str], created: Mapping[str, set[str]], now: Sequence[_Relation],
) -> Explained | None:
    """A relation no migration diff attributed, and that the proof does not cover."""
    accounted = set(baseline)
    for names in created.values():
        accounted.update(_qualified(name) for name in names)
    for rel in now:
        if rel.identity in accounted:
            continue
        problem = _unsupported(rel, "")
        if problem is not None:
            return problem
        return _item(
            f"unaccounted relation {rel.identity}",
            f"علاقة بلا حساب {rel.identity}",
            "Every application relation must come from a module migration.",
            "كل علاقة في مخطط التطبيق يجب أن تأتي من ترحيل وحدة.",
        )
    return None


def _apply(installed: Sequence[ModuleInfo]) -> Explained | None:
    from kazmax.kernel.errors import ConfigError

    try:
        files = ordered_migrations(installed)
    except ConfigError as exc:
        return explain(str(exc))
    now = _relations()
    baseline = {rel.identity for rel in now}
    known = set(baseline)
    created: dict[str, set[str]] = {}
    for label, path in files:
        try:
            _psql(_DATABASE, path.read_text(encoding="utf-8"))  # type: ignore[attr-defined]
        except RuntimeError as exc:
            return _item(
                f"{label} failed: {exc}",
                f"فشل الترحيل {label}: {exc}",
                "Fix that migration and run the check again.",
                "أصلح هذا الترحيل ثم أعد الفحص.",
            )
        now = _relations()
        owner = label.rsplit("/", 1)[0] if "/" in label else ""
        created.setdefault(owner, set())
        for rel in now:
            if rel.identity in known:
                continue
            problem = _unsupported(rel, owner)
            if problem is not None:
                return problem
            created[owner].add(rel.name)
        known = {rel.identity for rel in now}
    problem = _unaccounted(baseline, created, now)
    if problem is not None:
        return problem
    _state["tables"] = created
    _state["flags"] = {rel.identity: rel.flags for rel in now}
    return None


def _schema_name(table: str) -> tuple[str, str] | None:
    """``schema.name`` or a bare name in the supported schema."""
    if table.count(".") > 1:
        return None
    if "." in table:
        schema, name = table.split(".", 1)
    else:
        schema, name = "public", table
    if not schema.isidentifier() or not name.isidentifier():
        return None
    return schema, name


def _flags_for(table: str) -> str:
    """Row-security flags from the inventory, read again when the inventory has none.

    The value is ``relrowsecurity|relforcerowsecurity`` from ``pg_class``.
    """
    located = _schema_name(table)
    if located is None:
        return ""
    identity = f"{located[0]}.{located[1]}"
    stored = _state.get("flags")
    if isinstance(stored, dict) and identity in stored:
        return str(stored[identity])
    schema, name = located
    return _psql(
        _DATABASE,
        "select c.relrowsecurity::text || '|' || c.relforcerowsecurity::text "
        "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        f"where n.nspname = '{schema}' and c.relname = '{name}';",
    ).strip()


def _created() -> dict[str, set[str]]:
    found = _state.get("tables")
    return found if isinstance(found, dict) else {}


def _actual(module: ModuleInfo) -> list[str]:
    """The tables this module's migrations actually created."""
    found = _created()
    if module.id not in found:
        return _tables(module)
    return sorted(found[module.id])


def _network_id(module: ModuleInfo) -> str:
    from kazmax.kernel.registry import RegistryKind, declarations

    found, problems = declarations(module)
    if not problems:
        for kind, item in found:
            if kind is RegistryKind.NETWORKS and hasattr(item, "id"):
                return str(item.id)
    return module.id


class _Expr:
    """A SQL expression the fixture inserts as written."""

    def __init__(self, sql: str) -> None:
        self.sql = sql


def _sql_text(value: object) -> str:
    if isinstance(value, _Expr):
        return value.sql
    if isinstance(value, uuid.UUID):
        return "'" + str(value) + "'"
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    raise TypeError(type(value))


def _columns(table: str) -> list[tuple[str, str, str, str]]:
    query = (
        "select column_name || '|' || is_nullable || '|' || "
        "coalesce(column_default, '') || '|' || udt_name "
        "from information_schema.columns "
        f"where table_schema = 'public' and table_name = '{table}' "
        "order by ordinal_position;"
    )
    rows = []
    for line in _psql(_DATABASE, query).splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        name, nullable, default, udt = line.split("|", 3)
        rows.append((name, nullable, default, udt))
    return rows


def _cell(name: str, nullable: str, default: str, udt: str, account: str = _ACCOUNT) -> object:
    if name == "tenant_id":
        return uuid.UUID(_TENANT)
    if name == "account_id":
        return uuid.UUID(account)
    if name == "workspace_id":
        return uuid.UUID(_WORKSPACE)
    if name == "id" and udt == "uuid":
        return uuid.uuid4()
    if default or nullable == "YES":
        return _SKIP
    if udt == "uuid":
        return uuid.uuid4()
    if udt in {"text", "varchar"}:
        return "check"
    if udt in {"int2", "int4", "int8"}:
        return 0
    if udt == "bool":
        return False
    if udt in {"timestamptz", "timestamp", "date"}:
        return _Expr("now()")
    if udt == "jsonb":
        return _Expr("'{}'::jsonb")
    if udt == "json":
        return _Expr("'{}'::json")
    if udt in {"float4", "float8", "numeric"}:
        return 0
    return _SKIP


def _module_fixtures(
    module: ModuleInfo, tables: Mapping[str, Collection[str]],
) -> dict[str, dict[str, object]] | Explained:
    """The module's declared fixture values, from an optional ``fixtures.py``.

    ``ROWS`` maps a table to column values the check uses instead of its
    synthetic ones. It supplies values and nothing else: a text column named
    there is still a content copy unless the database limits it to a closed set.
    """
    import importlib

    name = f"{module.package}.fixtures"
    try:
        source = importlib.import_module(name)
    except ImportError as exc:
        if isinstance(exc, ModuleNotFoundError) and exc.name == name:
            return {}
        return _item(
            f"{module.id}: fixtures.py could not be imported: {type(exc).__name__}: {exc}",
            f"{module.id}: تعذّر استيراد fixtures.py: {type(exc).__name__}: {exc}",
            "Fix the import error inside fixtures.py, or remove the file.",
            "أصلح خطأ الاستيراد داخل fixtures.py، أو احذف الملف.",
        )
    rows = getattr(source, "ROWS", {})
    if not isinstance(rows, dict):
        return _item(
            f"{module.id}: fixtures.ROWS is not a dict of dicts",
            f"{module.id}: fixtures.ROWS ليس قاموسا من قواميس",
            'Write ROWS = {"<table>": {"<column>": <value>}}.',
            'اكتب ROWS = {"<table>": {"<column>": <value>}}.',
        )
    checked: dict[str, dict[str, object]] = {}
    for table, values in rows.items():
        if not isinstance(table, str) or table not in tables:
            return _item(
                f"{module.id}: fixtures.ROWS names the table {table!r}, "
                "which this module did not create",
                f"{module.id}: fixtures.ROWS يسمي الجدول {table!r}، ولم تنشئه هذه الوحدة",
                "Name a table your own migrations create.",
                "سمِّ جدولا تنشئه ترحيلاتك.",
            )
        if not isinstance(values, dict):
            return _item(
                f"{module.id}: fixtures.ROWS[{table!r}] is not a dict",
                f"{module.id}: fixtures.ROWS[{table!r}] ليس قاموسا",
                "Give each table a dict of column values.",
                "اجعل لكل جدول قاموسا من قيم الأعمدة.",
            )
        for column in values:
            if not isinstance(column, str) or column not in tables[table]:
                return _item(
                    f"{module.id}: fixtures.ROWS names the column {column!r}, "
                    f"which {table} does not have",
                    f"{module.id}: fixtures.ROWS يسمي العمود {column!r}، وليس في {table}",
                    "Name a column of that table.",
                    "سمِّ عمودا من ذلك الجدول.",
                )
        checked[table] = values
    return checked


def _insert_sql(
    table: str, account: str = _ACCOUNT, overrides: dict[str, object] | None = None,
) -> str | Explained:
    if not table.isidentifier():
        return _item(
            f"{table}: the table name is not an identifier",
            f"{table}: اسم الجدول ليس معرّفا",
            "Name the table with lowercase letters and underscores.",
            "سمّ الجدول بأحرف صغيرة وشرطات سفلية.",
        )
    columns = _columns(table)
    if not columns:
        return _item(
            f"{table}: the migration did not create the table",
            f"{table}: الترحيل لم ينشئ الجدول",
            "Create the table in migrations/.",
            "أنشئ الجدول في migrations/.",
        )
    names: list[str] = []
    values: list[str] = []
    for name, nullable, default, udt in columns:
        if overrides and name in overrides:
            names.append(name)
            values.append(_sql_text(overrides[name]))
            continue
        value = _cell(name, nullable, default, udt, account)
        if value is _SKIP:
            continue
        if not name.isidentifier():
            continue
        names.append(name)
        values.append(_sql_text(value))
    return f"insert into {table} ({', '.join(names)}) values ({', '.join(values)});"


def _account_for(module_id: str) -> str:
    """One account id for this module. A second network does not reuse it."""
    return str(uuid.uuid5(uuid.UUID(_ACCOUNT), module_id))


def _fixture_sql(modules: Sequence[ModuleInfo]) -> str:
    """One connected account per network. Other modules keep the shared account."""
    # _ACCOUNT stays, so the row-security insert names an account that exists.
    # Each network also gets its own account. The proof uses that one.
    rows: list[tuple[str, str]] = [(_ACCOUNT, "check.network")]
    seen: set[str] = {_ACCOUNT}
    networks = [module for module in modules if _kind(module) == "network"]
    for module in networks:
        account = _account_for(module.id)
        if account in seen:
            continue
        seen.add(account)
        rows.append((account, _network_id(module).replace("'", "")))
    values = ",\n".join(
        f"('{account}', '{_TENANT}', '{_WORKSPACE}', '{network}', 'check', 'check', now())"
        for account, network in rows
    )
    return (
        "insert into tenants (id, slug, name_en, name_ar) values "
        f"('{_TENANT}', 'modulecheck', 'Check', 'فحص');\n"
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{_WORKSPACE}', '{_TENANT}', 'main', 'Main', 'رئيسي');\n"
        "insert into conv_accounts (id, tenant_id, workspace_id, network, "
        "external_id, handle, connected_at) values "
        f"{values};\n"
    )


def _tables(module: ModuleInfo) -> list[str]:
    from kazmax.kernel.sql import module_sql, table_bodies

    return sorted(table_bodies(module_sql(module.path)))


def _leak_insert(table: str, overrides: dict[str, object] | None = None) -> str:
    """Insert a row that claims the owner's tenant. The session tenant is the other one.

    The values are literals. A select would see no row and look like a refusal.
    """
    statement = _insert_sql(table, overrides=overrides)
    if not isinstance(statement, str):
        return "select 1"
    return statement.rstrip().rstrip(";")


def _unique_names(table: str) -> set[str]:
    """Unique columns. A second probe row cannot reuse their values."""
    if not table.isidentifier():
        return set()
    found = _psql(
        _DATABASE,
        "select a.attname from pg_index i "
        "join pg_class r on r.oid = i.indrelid "
        "join pg_namespace n on n.oid = r.relnamespace "
        "join pg_attribute a on a.attrelid = r.oid and a.attnum = any (i.indkey) "
        f"where n.nspname = 'public' and r.relname = '{table}' "
        "and i.indisunique and not a.attisdropped;",
    )
    return {line.strip() for line in found.splitlines() if line.strip().isidentifier()}


def _probe_row(table: str, fixtures: dict[str, object] | None) -> dict[str, object]:
    """Fixture values, plus a new value for each unique column the fixture does not set."""
    row = dict(fixtures or {})
    for name in sorted(_unique_names(table)):
        if name in row or name in {"tenant_id", "account_id", "id"}:
            continue
        row[name] = "probe-" + uuid.uuid4().hex
    return row


def _security(
    tables: Sequence[str], fixtures: dict[str, dict[str, object]] | None = None,
) -> list[Explained]:
    """Read and write *tables* as a role that is not a superuser."""
    fixtures = fixtures or {}
    out: list[Explained] = []
    for table in tables:
        if _schema_name(table) is None:
            out.append(_item(
                f"unaccounted relation {table}",
                f"علاقة بلا حساب {table}",
                "Name the relation schema.name, with both parts as ordinary identifiers.",
                "سمّ العلاقة schema.name، وكل جزء معرّف عادي.",
            ))
            continue
        flags = _flags_for(table)
        if flags != "true|true":
            out.append(_item(
                f"{table}: row security is not enabled and forced",
                f"{table}: أمن الصفوف غير مفعّل وغير مفروض",
                "Enable and force row security. Read it from pg_class, not from the migration text.",
                "فعّل أمن الصفوف وافرضه. اقرأه من pg_class، لا من نص الترحيل.",
            ))
        probe_row = _probe_row(table, fixtures.get(table))
        owner_insert = _leak_insert(table, probe_row)
        leak_insert = _leak_insert(table, _probe_row(table, fixtures.get(table)))
        script = f"""grant select, insert, update, delete on table {table} to {_ROLE};
do $$
declare leaked int;
declare seen int;
declare n int;
declare state text;
begin
  set local role {_ROLE};
  perform set_config('kazmax.tenant_id', '{_OTHER}', true);
  select count(*) into leaked from {table};
  perform set_config('kazmax.tenant_id', '{_TENANT}', true);
  select count(*) into seen from {table};
  if leaked <> 0 then
    raise exception 'leaked';
  end if;
  if seen <> 1 then
    raise exception 'hidden';
  end if;
  perform set_config('kazmax.tenant_id', '{_TENANT}', true);
  begin
    update {table} set tenant_id = '{_OTHER}' where tenant_id = '{_TENANT}';
    get diagnostics n = row_count;
    if n <> 0 then
      raise exception 'reassigned';
    end if;
  exception
    when others then
      if SQLERRM = 'reassigned' then
        raise exception 'reassigned';
      end if;
  end;
  perform set_config('kazmax.tenant_id', '{_TENANT}', true);
  select count(*) into seen from {table};
  perform set_config('kazmax.tenant_id', '{_OTHER}', true);
  select count(*) into leaked from {table};
  if leaked <> 0 or seen <> 1 then
    raise exception 'reassigned';
  end if;
  begin
    perform set_config('kazmax.tenant_id', '{_TENANT}', true);
    {owner_insert};
    raise exception 'owner-inserted';
  exception
    when others then
      if SQLERRM <> 'owner-inserted' then
        raise exception 'owner-insert-error: %', SQLERRM;
      end if;
  end;
  begin
    perform set_config('kazmax.tenant_id', '{_OTHER}', true);
    {leak_insert};
    raise exception 'wrote';
  exception
    when others then
      if SQLERRM = 'wrote' then
        raise exception 'leaked-write';
      end if;
      if SQLERRM not like '%row-level security%' then
        raise exception 'insert-error: %', SQLERRM;
      end if;
  end;
  perform set_config('kazmax.tenant_id', '{_TENANT}', true);
  update {table} set tenant_id = tenant_id where tenant_id = '{_TENANT}';
  get diagnostics n = row_count;
  if n < 1 then
    raise exception 'hidden-write';
  end if;
  perform set_config('kazmax.tenant_id', '{_OTHER}', true);
  delete from {table} where tenant_id = '{_TENANT}';
  get diagnostics n = row_count;
  if n <> 0 then
    raise exception 'leaked-delete';
  end if;
  begin
    perform set_config('kazmax.tenant_id', '{_TENANT}', true);
    delete from {table} where tenant_id = '{_TENANT}';
    get diagnostics n = row_count;
    raise exception 'rollback';
  exception
    when others then
      if SQLERRM = 'rollback' then
        if n < 1 then
          raise exception 'hidden-delete';
        end if;
      else
        raise exception 'delete-error: %', SQLERRM;
      end if;
  end;
end $$;
"""
        try:
            _psql(_DATABASE, script)
        except RuntimeError as exc:
            text = str(exc)
            if "leaked-write" in text:
                out.append(_item(
                    f"{table}: a row was written for another organisation",
                    f"{table}: كُتب صف لمنظمة أخرى",
                    "The write policy must refuse a row whose tenant_id is not kazmax.tenant_id.",
                    "سياسة الكتابة يجب أن ترفض صفا لا يطابق tenant_id فيه kazmax.tenant_id.",
                ))
            elif "hidden-write" in text:
                out.append(_item(
                    f"{table}: the owning organisation could not write its row",
                    f"{table}: المنظمة المالكة لم تستطع كتابة صفها",
                    "The same policy must allow a write when kazmax.tenant_id matches.",
                    "السياسة نفسها يجب أن تسمح بالكتابة عندما يطابق kazmax.tenant_id.",
                ))
            elif "leaked-delete" in text:
                out.append(_item(
                    f"{table}: a row was deleted for another organisation",
                    f"{table}: حُذف صف لمنظمة أخرى",
                    "The delete policy must refuse a row whose tenant_id is not kazmax.tenant_id.",
                    "سياسة الحذف يجب أن ترفض صفا لا يطابق tenant_id فيه kazmax.tenant_id.",
                ))
            elif "hidden-delete" in text:
                out.append(_item(
                    f"{table}: the owning organisation could not delete its row",
                    f"{table}: المنظمة المالكة لم تستطع حذف صفها",
                    "The same policy must allow the delete when kazmax.tenant_id matches.",
                    "السياسة نفسها يجب أن تسمح بالحذف عندما يطابق kazmax.tenant_id.",
                ))
            elif "reassigned" in text:
                out.append(_item(
                    f"{table}: a row's tenant was reassigned",
                    f"{table}: أُعيد تعيين منظمة الصف",
                    "The write policy must refuse a new tenant_id. Both organisations' views are checked.",
                    "سياسة الكتابة يجب أن ترفض tenant_id جديدا. يُفحص منظر المنظمتين.",
                ))
            elif "owner-insert-error" in text:
                out.append(_item(
                    f"{table}: the probe role could not insert for its own tenant",
                    f"{table}: دور الفحص لم يستطع الإدراج لمنظمته",
                    "The same role inserts a row whose tenant_id is kazmax.tenant_id.",
                    "الدور نفسه يدرج صفا يطابق tenant_id فيه kazmax.tenant_id.",
                ))
            elif "insert-error" in text:
                out.append(_item(
                    f"{table}: the insert was refused by something other than row security: {exc}",
                    f"{table}: رُفض الإدراج لسبب غير أمن الصفوف: {exc}",
                    "The probe values were inserted as the owner. Only the policy may refuse them.",
                    "قيم الفحص أُدرجت كالمالك. السياسة وحدها ترفضها لمنظمة أخرى.",
                ))
            elif "delete-error" in text:
                out.append(_item(
                    f"{table}: the delete could not be checked: {exc}",
                    f"{table}: تعذّر فحص الحذف: {exc}",
                    "The owner's row must be deletable, or the proof cannot tell it from a leak.",
                    "صف المالك يجب أن يكون قابلا للحذف، وإلا لم يميّز الإثبات بينه وبين التسريب.",
                ))
            elif "leaked" in text:
                out.append(_item(
                    f"{table}: a row was visible to another organisation",
                    f"{table}: ظهر صف لمنظمة أخرى",
                    "The policy must hide rows whose tenant_id is not kazmax.tenant_id.",
                    "يجب أن تخفي السياسة الصفوف التي لا يطابق tenant_id فيها kazmax.tenant_id.",
                ))
            elif "hidden" in text:
                out.append(_item(
                    f"{table}: the owning organisation could not see its row",
                    f"{table}: المنظمة المالكة لم تر صفها",
                    "The same policy must show the row when kazmax.tenant_id matches.",
                    "السياسة نفسها يجب أن تُظهر الصف عندما يطابق kazmax.tenant_id.",
                ))
            else:
                out.append(_item(
                    f"{table}: row security could not be read: {exc}",
                    f"{table}: تعذّرت قراءة أمن الصفوف: {exc}",
                    "The probe role is not a superuser and does not bypass row security.",
                    "دور الفحص ليس مستخدما فائقا ولا يتجاوز أمن الصفوف.",
                ))
    return out


def _prove(
    modules: Sequence[ModuleInfo], fixtures: dict[str, dict[str, object]] | None = None,
) -> list[Explained]:
    """Kind-only deletion clears the copy. A lift writes nothing back."""
    from kazmax.testing.deletion import prove_deletion

    networks = [module for module in modules if _kind(module) == "network"]
    if not networks:
        return []

    def run(sql: str) -> str:
        return _psql(_DATABASE, sql)

    found: list[Explained] = []
    for module in networks:
        try:
            problems = prove_deletion(
                run, module, _TENANT, _account_for(module.id), tables=tuple(_actual(module)),
                rows=fixtures or {},
            )
        except RuntimeError as exc:
            return [_item(
                f"{module.id}: the deletion proof could not run: {exc}",
                f"{module.id}: تعذّر تشغيل إثبات الحذف: {exc}",
                "Fix the migration. A kind-only update must clear the copy.",
                "أصلح الترحيل. تحديث kind فقط يجب أن يمسح النسخة.",
            )]
        found.extend(explain(item) for item in problems)
    if found:
        return found
    _done("Deletion behaviour proved.", "أُثبت سلوك الحذف.")
    return []


def _database(installed: Sequence[ModuleInfo], modules: Sequence[ModuleInfo]) -> list[Explained]:
    """Apply migrations, read and write each module table, and prove a deletion.

    The container name is new for this run. It is removed only when this run
    created it. A name that already exists refuses the run.
    """
    name = _CONTAINER_PREFIX + uuid.uuid4().hex[:12]
    _state["created"] = False
    try:
        return _database_body(name, installed, modules)
    finally:
        if _state["created"]:
            _docker("rm", "-f", name)
        _state["container"] = ""
        _state["created"] = False


def _database_body(
    name: str, installed: Sequence[ModuleInfo], modules: Sequence[ModuleInfo],
) -> list[Explained]:
    try:
        _start(name)
    except ContainerExists as exc:
        return [_item(
            str(exc),
            "الحاوية موجودة من قبل. الفحص لا يحذف حاوية لم ينشئها.",
            "Leave that container. The check creates a new name and removes only that one.",
            "اترك تلك الحاوية. الفحص ينشئ اسما جديدا ولا يحذف إلا إياه.",
        )]
    except RuntimeError as exc:
        return [_docker_unavailable(str(exc))]
    _state["created"] = True
    _state["container"] = name
    try:
        _wait()
    except RuntimeError as exc:
        return [_item(
            f"The check database did not answer. {exc}",
            "قاعدة الفحص لم تجب.",
            "Start Docker and run the check again. No later step is reported as done.",
            "شغّل Docker ثم أعد الفحص. لا تُبلَّغ خطوة لاحقة كأنها تمت.",
        )]
    server_db = _psql("postgres", "select current_database();").strip()
    if "test" in server_db:
        return [_item(
            f"Refusing to change {server_db!r}: that is not the disposable check database.",
            f"رفض تغيير {server_db!r}: هذه ليست قاعدة الفحص المؤقتة.",
            "The check creates kazmax_check_test and does not reuse another database.",
            "الفحص ينشئ kazmax_check_test ولا يعيد استخدام قاعدة أخرى.",
        )]
    _psql("postgres", f"drop database if exists {_DATABASE};\ncreate database {_DATABASE};")
    current = _psql(_DATABASE, "select current_database();").strip()
    if "test" not in current:
        return [_item(
            f"Refusing to change {current!r}: the database name must contain test.",
            f"رفض تغيير {current!r}: اسم قاعدة البيانات يجب أن يحتوي test.",
            "Use a database whose name contains test.",
            "استخدم قاعدة بيانات يحتوي اسمها على test.",
        )]
    failed = _apply(installed)
    if failed is not None:
        return [failed]
    _done(
        f"Migrations applied on {name}.",
        f"طُبّقت الترحيلات على {name}.",
    )
    for module in modules:
        unseen = sorted(set(_actual(module)) - set(_tables(module)))
        if unseen:
            return [_item(
                f"{module.id}: the migration created {unseen[0]}, which the check did not see.",
                f"{module.id}: أنشأ الترحيل {unseen[0]}، ولم يره الفحص.",
                "Name each table plainly: create table <name> ( ... ), one lower-case word.",
                "سمّ كل جدول ببساطة: create table <name> ( ... )، كلمة واحدة صغيرة.",
            )]
    leftover = sorted(_created().get("", ()))
    if leftover:
        return [_item(
            f"A migration outside the modules created {leftover[0]}.",
            f"أنشأ ترحيل خارج الوحدات {leftover[0]}.",
            "Move the table into a module's own migrations.",
            "انقل الجدول إلى ترحيلات وحدة.",
        )]
    _psql(_DATABASE, (
        f"do $$ begin if not exists (select 1 from pg_roles where rolname = '{_ROLE}') "
        f"then create role {_ROLE} nosuperuser nobypassrls; end if; end $$;\n"
        f"grant usage on schema public to {_ROLE};\n"
        f"grant select on all tables in schema public to {_ROLE};"
    ))
    _psql(_DATABASE, _fixture_sql(modules))
    fixtures: dict[str, dict[str, object]] = {}
    for module in modules:
        tables = {
            table: tuple(name for name, *_rest in _columns(table))
            for table in _actual(module)
        }
        declared = _module_fixtures(module, tables)
        if isinstance(declared, Explained):
            return [declared]
        fixtures.update(declared)
    for module in modules:
        account = _account_for(module.id) if _kind(module) == "network" else _ACCOUNT
        for table in _actual(module):
            statement = _insert_sql(table, account, fixtures.get(table))
            if isinstance(statement, Explained):
                return [statement]
            try:
                _psql(_DATABASE, statement)
            except RuntimeError as exc:
                return [_item(
                    f"{table}: could not place a row to test row security: {exc}",
                    f"{table}: تعذّر وضع صف لفحص أمن الصفوف: {exc}",
                    "Make a row insertable with tenant_id and the columns you require.",
                    "اجعل الصف قابلا للإدراج مع tenant_id والأعمدة المطلوبة.",
                )]
    secured = _security([table for module in modules for table in _actual(module)], fixtures)
    if secured:
        return secured
    _done(
        "Row security checked as a non-superuser.",
        "فُحص أمن الصفوف بدور ليس مستخدما فائقا.",
    )
    return _prove(modules, fixtures)


def modules_under_check(
    plugins: Sequence[ModuleInfo], wanted: Sequence[str],
) -> tuple[tuple[ModuleInfo, ...], tuple[ModuleInfo, ...]]:
    """Modules to report, and every plugin kept for comparison.

    A named check still compares uuids, prefixes and dependencies with the
    plugins it does not report.
    """
    if not wanted:
        found = tuple(plugins)
        return found, found
    chosen = set(wanted)
    selected = tuple(item for item in plugins if item.id in chosen)
    return selected, tuple(plugins)


def check(wanted: Sequence[str]) -> list[Explained]:
    """Problems for the named plugin modules, or every plugin module."""
    try:
        with guard():
            return _check(wanted)
    except OutsideSocket as exc:
        return [_item(
            f"The check opened a socket to {exc.host}.",
            f"فتح الفحص مقبسا إلى {exc.host}.",
            "Do not open a socket except to 127.0.0.1 or ::1.",
            "لا تفتح مقبسا إلا إلى 127.0.0.1 أو ::1.",
        )]


def _check(wanted: Sequence[str]) -> list[Explained]:
    from kazmax.kernel.errors import ConfigError
    from kazmax.kernel.loader import find_builtin, find_plugins

    try:
        plugins = find_plugins()
    except ConfigError as exc:
        return [explain(str(exc))]
    chosen = set(wanted)
    if chosen:
        have = {item.id for item in plugins}
        missing = sorted(chosen - have)
        if missing:
            return [_item(
                f"No installed module has the id {missing[0]!r}.",
                f"لا وحدة مثبّتة بالمعرّف {missing[0]!r}.",
                "Install the package so its kazmax.modules entry point is visible.",
                "ثبّت الحزمة حتى يظهر مدخل kazmax.modules.",
            )]
    elif not plugins:
        return [_item(
            "No module is installed through the kazmax.modules entry points.",
            "لا وحدة مثبّتة عبر مداخل kazmax.modules.",
            "Install your package. The entry point name is the module id.",
            "ثبّت حزمتك. اسم المدخل هو معرّف الوحدة.",
        )]
    from kazmax.testing.profiles import profile_problems

    selected, compared = modules_under_check(plugins, wanted)
    installed = tuple(find_builtin()) + compared
    out: list[Explained] = []
    for module in selected:
        _done(f"Module loaded: {module.id}.", f"تم تحميل الوحدة: {module.id}.")
        out.extend(_contract(module, installed))
        found = profile_problems(module, installed)
        if found:
            out.extend(explain(item) for item in found)
        else:
            _done("Profiles validated.", "تم التحقق من ملفات التعريف.")
    out.extend(_database(installed, selected))
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Print problems and return 0 when there are none."""
    _utf8_stdio()
    try:
        found = check(() if argv is None else argv)
    except Exception as exc:  # a failure of the check itself, still in both languages
        found = [_item(
            f"The check stopped: {type(exc).__name__}: {exc}",
            f"توقف الفحص: {type(exc).__name__}: {exc}",
            "Fix the cause named above and run the check again.",
            "أصلح السبب المذكور أعلاه ثم أعد الفحص.",
        )]
    if not found:
        print("No problems. لا مشكلات.")
        return 0
    for item in found:
        _print(item)
    return 1


