"""Codes for every problem the module check reports.

The English sentence is written at the place that found the problem.
The code selects the Arabic statement and the remedy. Nothing matches
an English substring.
"""

from __future__ import annotations


class Code:
    """Arabic and the remedy for one diagnostic code."""

    __slots__ = ("ar", "do_en", "do_ar")

    def __init__(self, ar: str, do_en: str, do_ar: str) -> None:
        self.ar = ar
        self.do_en = do_en
        self.do_ar = do_ar


class Diagnostic(str):
    """An English problem that already carries its code, its Arabic and its fields."""

    code: str
    ar: str
    do_en: str
    do_ar: str
    fields: dict[str, str]

    def __new__(cls, en: str, code: str, ar: str, do_en: str, do_ar: str,
                fields: dict[str, str] | None = None) -> Diagnostic:
        obj = str.__new__(cls, en)
        obj.code = code
        obj.ar = ar
        obj.do_en = do_en
        obj.do_ar = do_ar
        obj.fields = dict(fields or {})
        return obj


CODES: dict[str, Code] = {
    'different_arabic': Code(
        'العنوان العربي ناقص أو يطابق الإنجليزي.',
        'Give the manifest an English title and a different Arabic title.',
        'امنح البيان عنوانا إنجليزيا وعنوانا عربيا مختلفا.',
    ),
    'no_id_prefix': Code(
        'الوحدة بلا بادئة لمعرّفاتها.',
        'Set prefixes in module.toml. Every id must start with one of them.',
        'ضع prefixes في module.toml. كل معرّف يبدأ بإحداها.',
    ),
    'not_under_its_prefixes': Code(
        'معرّف خارج بادئات الوحدة.',
        'Change the id so it starts with a prefix in module.toml.',
        'غيّر المعرّف ليبدأ ببادئة في module.toml.',
    ),
    'not_dotted_lowercase': Code(
        'المعرّف ليس أحرفا صغيرة بنقاط.',
        'Use lowercase words separated by dots, such as river.network.',
        'استخدم كلمات صغيرة تفصلها نقاط، مثل river.network.',
    ),
    'is_declared_by': Code(
        'المعرّف معلن في أكثر من وحدة.',
        'Keep the id in one module.',
        'أبق المعرّف في وحدة واحدة.',
    ),
    'no_tuple': Code(
        'ملف التصريح بلا الصف المطلوب.',
        'Add the missing tuple in that file.',
        'أضف الصف الناقص في ذلك الملف.',
    ),
    'cannot_be_imported': Code(
        'تعذّر استيراد ملف من الوحدة.',
        'Fix the import error named in the English line.',
        'أصلح خطأ الاستيراد المذكور في السطر الإنجليزي.',
    ),
    'imports': Code(
        'الوحدة تستورد ما لا يجوز لها.',
        'Import the kernel, your package, or the ports of a module you require.',
        'استورد النواة أو حزمتك أو منافذ وحدة تذكرها في requires.',
    ),
    'has_no_column': Code(
        'حقل في السجل بلا عمود في الجدول.',
        'Add the column, or remove the field. The docstring names the table.',
        'أضف العمود أو احذف الحقل. سطر التوثيق الأول يسمي الجدول.',
    ),
    'no_tenant_id_uuid_not_null': Code(
        'الجدول بلا tenant_id uuid not null.',
        'Add tenant_id uuid not null to the table.',
        'أضف tenant_id uuid not null إلى الجدول.',
    ),
    'row_level_security_not_enabled': Code(
        'أمن الصفوف غير مفعّل.',
        'Enable row level security on the table.',
        'فعّل أمن الصفوف على الجدول.',
    ),
    'row_level_security_not_forced': Code(
        'أمن الصفوف غير مفروض.',
        'Force row level security on the table.',
        'افرض أمن الصفوف على الجدول.',
    ),
    'no_row_security_policy': Code(
        'الجدول بلا سياسة أمن صفوف.',
        'Add one policy that matches kazsocial.tenant_id.',
        'أضف سياسة تطابق kazsocial.tenant_id.',
    ),
    'does_not_start_with': Code(
        'اسم الجدول لا يبدأ ببادئة الوحدة.',
        'Rename the table so it starts with a table_prefix.',
        'أعد تسمية الجدول ليبدأ ببادئة الجداول.',
    ),
    'missing_port_method': Code(
        'المحوّل لا ينفّذ طريقة من المنفذ.',
        "Add the method with the port's parameter names.",
        'أضف الطريقة بأسماء معاملات المنفذ.',
    ),
    'wrong_port_signature': Code(
        'أسماء معاملات الطريقة لا تطابق المنفذ.',
        "Copy the port's parameter names, in the same order.",
        'انسخ أسماء معاملات المنفذ بالترتيب نفسه.',
    ),
    'no_option_id': Code(
        'المحوّل بلا option_id.',
        'Set option_id to an option you declare.',
        'اجعل option_id خيارا تعلنه.',
    ),
    'is_declared_public_and_private': Code(
        'الإجراء معلن علنيًا وخاصًا معا.',
        'Declare an action in PUBLIC_ACTIONS or PRIVATE_ACTIONS, not both.',
        'أعلن الإجراء في PUBLIC_ACTIONS أو PRIVATE_ACTIONS، لا في الاثنين.',
    ),
    'is_not_declared_public_or_private': Code(
        'إجراء التدفق غير معلن علنيًا ولا خاصًا.',
        'Declare each flow action in PUBLIC_ACTIONS or PRIVATE_ACTIONS.',
        'أعلن كل إجراء تدفق في PUBLIC_ACTIONS أو PRIVATE_ACTIONS.',
    ),
    'private_action': Code(
        'إجراء خاص ليس نوع إجراء.',
        'PRIVATE_ACTIONS names an action in ACTION_KINDS.',
        'PRIVATE_ACTIONS يسمي إجراء في ACTION_KINDS.',
    ),
    'is_not_declared': Code(
        'option_id بلا خيار معلن.',
        'Declare that option in options.py.',
        'أعلن هذا الخيار في options.py.',
    ),
    'is_anchored_to': Code(
        'رابط الخيار لا يشير إلى هذا الصنف.',
        'Point the option anchor at py:<module>:<Class>.',
        'وجّه رابط الخيار إلى py:<module>:<Class>.',
    ),
    'sent_before_raising': Code(
        'أُرسل طلب قبل رفع NotWired.',
        'Raise NotWired before any request. A stub does not send first.',
        'ارفع NotWired قبل أي طلب. الطريقة الوهمية لا ترسل أولا.',
    ),
    'sent_from_a_stub': Code(
        'طريقة وهمية أرسلت طلبا.',
        "Raise NotWired, or mark that method's option wired.",
        'ارفع NotWired، أو اجعل خيار هذه الطريقة موصولا.',
    ),
    'a_pure_method_raised_notwired': Code(
        'طريقة خالصة رفعت NotWired.',
        'A pure method answers from its inputs. Do not raise NotWired.',
        'الطريقة الخالصة تجيب من مدخلاتها. لا ترفع NotWired.',
    ),
    'returned_instead_of_raising_notwired': Code(
        'طريقة وهمية أعادت قيمة بدل NotWired.',
        'Raise NotWired(option_id) from every stub method.',
        'ارفع NotWired(option_id) من كل طريقة وهمية.',
    ),
    'raised_notwired': Code(
        'NotWired استخدم معرّفا غير option_id.',
        "Raise NotWired with this class's option_id.",
        'ارفع NotWired بمعرّف option_id لهذا الصنف.',
    ),
    'not_notwired': Code(
        'الطريقة الوهمية رفعت استثناء آخر.',
        'Raise NotWired, including when the check passes empty arguments.',
        'ارفع NotWired، حتى عندما يمرر الفحص وسائط فارغة.',
    ),
    'does_not_build_with_no_arguments': Code(
        'المحوّل لا يُبنى بلا وسائط.',
        "Keep the constructor's arguments optional.",
        'اجعل وسائط المنشئ اختيارية.',
    ),
    'no_adapter_implements_networkport': Code(
        'لا محوّل ينفّذ NetworkPort.',
        'Add an Adapter in adapters/ that subclasses NetworkPort.',
        'أضف Adapter في adapters/ يرث NetworkPort.',
    ),
    'no_adapter_implements_channelport': Code(
        'لا محوّل ينفّذ ChannelPort.',
        'Add an Adapter in adapters/ that subclasses ChannelPort.',
        'أضف Adapter في adapters/ يرث ChannelPort.',
    ),
    'no_on_network_deletion': Code(
        'لا دالة on_network_deletion.',
        'Define on_network_deletion in the module.',
        'عرّف on_network_deletion في الوحدة.',
    ),
    'sdk_has_two_owners': Code(
        'حزمة SDK مدرجة في sdk_homes لأكثر من وحدة.',
        'Keep the SDK in the sdk_homes of one module, and reach it through that module\'s port.',
        'أبق الحزمة في sdk_homes لوحدة واحدة، واستعملها عبر منفذ تلك الوحدة.',
    ),
    'stand_in_unobserved': Code(
        'لا يستطيع الفحص رؤية طلبات بديل المنصة، فلا يشهد للمحول.',
        'Give the stand-in an async request method that takes a new attribute, and send only '
        'through it: no __slots__, and no other method called on it.',
        'امنح البديل دالة request غير متزامنة ويقبل إسناد سمة جديدة، ولا ترسل إلا عبرها: '
        'بلا __slots__، وبلا نداء دالة أخرى عليه.',
    ),
    'sent_before_refusing_a_permit': Code(
        'نادى المنصة بتصريح لا يغطي النداء.',
        'Check the permit with Permit.allows before any request, and send nothing when it refuses.',
        'تحقق من التصريح بـ Permit.allows قبل أي طلب، ولا ترسل شيئا حين يرفض.',
    ),
    'intake_did_not_complete': Code(
        'لم يكتمل الاستقبال.',
        'Run the intake against your simulator and fix what it raises. Name this account and '
        'network, and a declared interaction kind.',
        'شغّل الاستقبال على المحاكي وأصلح ما يرفعه. سمّ هذا الحساب وهذه الشبكة ونوع تفاعل معلنا.',
    ),
    'first_poll_lost_a_message': Code(
        'ضيّع الاستطلاع رسالة.',
        'On the first poll (no cursor) return the cursor that means "from now", and keep a cursor '
        'on every later poll, also when nothing arrived.',
        'في الاستطلاع الأول (بلا مؤشر) أرجع المؤشر الذي يعني "من الآن"، وأبق مؤشرا في كل '
        'استطلاع بعده، حتى حين لا يصل شيء.',
    ),
    'sent_before_refusing': Code(
        'نادى المنصة ثم رفض.',
        'Refuse before any request. A refusal says that nothing was sent.',
        'ارفض قبل أي طلب. الرفض يعني أن شيئا لم يُرسل.',
    ),
    'wired_method_raised': Code(
        'رفعت طريقة موصولة خطأ.',
        "Open the line named above. The check lends the adapter what the runtime lends: "
        "config['database'], answering from fixtures.ROWS; config['secrets']; config['http'], "
        "answering fixtures.HTTP_ANSWER; and the calls in runtime_needs.",
        "افتح السطر المسمى أعلاه. يعير الفحص المحوّل ما يعيره وقت التشغيل: "
        "config['database'] ويجيب من fixtures.ROWS، و config['secrets']، و config['http'] "
        "ويجيب بـ fixtures.HTTP_ANSWER، والنداءات المعلنة في runtime_needs.",
    ),
    'no_sql_trigger': Code(
        'لا محفّز SQL على conv_network_deletions.',
        'Add a trigger on conv_network_deletions in the migration.',
        'أضف محفّزا على conv_network_deletions في الترحيل.',
    ),
    'does_not_fire_on_kind': Code(
        'المحفّز لا يعمل عند تغيّر kind.',
        'Listen for update of kind, lifted_at. Do not listen for lifted_at alone.',
        'استمع إلى update of kind, lifted_at. لا تكتف بـ lifted_at.',
    ),
    'no_network_id': Code(
        'لا معرّف شبكة.',
        'Add NETWORKS in kinds.py.',
        'أضف NETWORKS في kinds.py.',
    ),
    'no_floors': Code(
        'لا قواعد (floors).',
        'Add FLOORS in kinds.py. A profile cannot turn a floor off.',
        'أضف FLOORS في kinds.py. الملف لا يستطيع إيقاف قاعدة.',
    ),
    'event_effect': Code(
        'EVENT_EFFECTS غير صالح.',
        'Map each event kind of your own prefix, which is not an interaction kind, to an EventEffect.',
        'اربط كل نوع حدث ببادئة وحدتك، وليس نوع تفاعل، بقيمة من EventEffect.',
    ),
    'unblocking_kind': Code(
        'UNBLOCKING_KINDS يسمي نوعا ليس نوع تفاعل معلنا.',
        'List only declared interaction kinds: your own, or a shared conversations one.',
        'اذكر أنواع التفاعل المعلنة فقط: أنواعك أو المشتركة من conversations.',
    ),
    'is_not_an_interaction_kind': Code(
        'نوع خاص غير معلن كنوع تفاعل.',
        'Declare the kind in INTERACTION_KINDS before inserting it.',
        'أعلن النوع في INTERACTION_KINDS قبل إدراجه.',
    ),
    'implements_networkport': Code(
        'قناة موظفين تنفّذ NetworkPort.',
        'Implement ChannelPort. A staff channel is not a public network.',
        'نفّذ ChannelPort. قناة الموظفين ليست شبكة عامة.',
    ),
    'handles_a_network_deletion': Code(
        'قناة موظفين تعالج حذفا على شبكة.',
        'Remove on_network_deletion. Staff chat has no network deletion.',
        'احذف on_network_deletion. دردشة الموظفين بلا حذف شبكة.',
    ),
    'private_interaction_kind': Code(
        'قناة موظفين تسجّل نوع تفاعل خاص.',
        'Do not insert into conv_private_kinds.',
        'لا تدرج في conv_private_kinds.',
    ),
    'no_ports_py': Code(
        'الوحدة بلا ports.py.',
        "Add ports.py. A record's first docstring line names its table.",
        'أضف ports.py. السطر الأول في توثيق السجل يسمي جدوله.',
    ),
    'higher_layer': Code(
        'الوحدة تعتمد على طبقة أعلى.',
        'Require a module in the same layer or a lower one.',
        'اجعل الاعتماد على وحدة في الطبقة نفسها أو طبقة أدنى.',
    ),
    'is_not_an_action_kind': Code(
        'الإجراء العلني ليس نوع إجراء.',
        'Declare that id in ACTION_KINDS as well.',
        'أعلن هذا المعرّف في ACTION_KINDS أيضا.',
    ),
    'is_also_an_action_kind': Code(
        'نوع التفاعل هو أيضا نوع إجراء.',
        'Keep what arrived in INTERACTION_KINDS. Use another id for the action that sends.',
        'أبق ما وصل في INTERACTION_KINDS. استخدم معرّفا آخر للإجراء الذي يرسل.',
    ),
    'is_not_registered': Code(
        'ملف تعريف غير مسجّل.',
        'Add a Declaration for that file in profiles.py, or remove the file.',
        'أضف Declaration لهذا الملف في profiles.py، أو احذف الملف.',
    ),
    'has_no_data_file': Code(
        'تسجيل بلا ملف بيانات.',
        'Add profiles/<id>.toml, or remove the Declaration.',
        'أضف profiles/<id>.toml، أو احذف Declaration.',
    ),
    'does_not_match_its_file': Code(
        'التسجيل لا يطابق ملفه.',
        'Use the same id and the same English and Arabic titles in both places.',
        'استخدم المعرّف نفسه والعنوانين نفسهما في الموضعين.',
    ),
    'did_not_clear_the_copy': Code(
        'حذف يغيّر kind فقط لم يمسح النسخة.',
        'Clear the copy when lifted_at is null. Do not return because the old value is null.',
        'امسح النسخة عندما يكون lifted_at فارغا. لا ترجع لأن القيمة القديمة فارغة.',
    ),
    'wrote_the_copy_back': Code(
        'الرفع أعاد كتابة النسخة.',
        'When lifted_at is set, return without writing the text back.',
        'عندما يُضبط lifted_at، ارجع من غير أن تعيد النص.',
    ),
    'no_body_column': Code(
        'لا عمود body لإثبات الحذف.',
        'Store the copy in a column named body so the check can prove the deletion.',
        'خزّن النسخة في عمود اسمه body حتى يثبت الفحص الحذف.',
    ),
    'docker_or_the_image': Code(
        'Docker أو الصورة غير متاحة.',
        'Start Docker and make that image available, then run the check again.',
        'شغّل Docker ووفّر هذه الصورة، ثم أعد الفحص.',
    ),
    'stays_off': Code(
        'معرّف موقوف لا يُشغَّل.',
        'Remove that id from options_on. A held id stays off.',
        'احذف هذا المعرّف من options_on. المعرّف الموقوف يبقى متوقفا.',
    ),
    'is_not_a_choice': Code(
        'القاعدة ليست خيارا.',
        'Remove that id from options_off. A profile cannot turn a floor off.',
        'احذف هذا المعرّف من options_off. الملف لا يستطيع إيقاف قاعدة.',
    ),
    'beyond_its_floor': Code(
        'الإعداد يتجاوز حدّه.',
        'Set the number at or under the maximum in settings.py.',
        'اجعل الرقم عند الحد في settings.py أو دونه.',
    ),
    'is_not_installed': Code(
        'الوحدة غير مثبّتة.',
        'Name an installed module id in the profile.',
        'سمِّ معرّف وحدة مثبّتة في الملف.',
    ),
    'unknown_id': Code(
        'معرّف غير معروف.',
        'Declare the id, or remove it from the profile.',
        'أعلن المعرّف أو احذفه من الملف.',
    ),
    'opened_a_socket_to': Code(
        'فُتح مقبس إلى عنوان غير 127.0.0.1.',
        'Do not open a socket except to 127.0.0.1 or ::1.',
        'لا تفتح مقبسا إلا إلى 127.0.0.1 أو ::1.',
    ),
    'already_exists': Code(
        'الحاوية موجودة من قبل. الفحص لا يحذف حاوية لم ينشئها.',
        'Leave that container. The check creates a new name and removes only that one.',
        'اترك تلك الحاوية. الفحص ينشئ اسما جديدا ولا يحذف إلا إياه.',
    ),
    'did_not_return_an_empty_tuple': Code(
        'الطريقة الخالصة لم ترجع صفا فارغا.',
        'Return an empty tuple from receive and parse when the request is empty.',
        'أرجع صفا فارغا من receive و parse عندما يكون الطلب فارغا.',
    ),
    'did_not_return_none': Code(
        'التحدي أو المصافحة لم ترجع None.',
        'Return None when the request is not a challenge.',
        'أرجع None عندما لا يكون الطلب تحديا.',
    ),
    'accepted_text': Code(
        'شاهد قبر نشط قبل نصا.',
        'Refuse an insert or update that puts text on a row whose tombstone is active.',
        'ارفض الإدراج أو التحديث الذي يضع نصا على صف شاهده نشط.',
    ),
    'other_than_the_deleted': Code(
        'الحذف مسح صفا غير الصف المحذوف.',
        'Clear only the row whose external id matches the tombstone.',
        'امسح فقط الصف الذي يطابق معرّفه الخارجي الشاهد.',
    ),
    'found_no_row': Code(
        'إثبات الحذف لم يجد صفا.',
        'The proof needs one row in the table that stores the copy.',
        'الإثبات يحتاج صفا واحدا في الجدول الذي يخزّن النسخة.',
    ),
    'connection_fixture': Code(
        'لا يقرأ الفحص fixtures.CONNECTION.',
        "Give CONNECTION = {'secret_refs': ['<name>'], 'settings': {'<name>': '<text>'}}.",
        "اكتب CONNECTION = {'secret_refs': ['<name>'], 'settings': {'<name>': '<text>'}}.",
    ),
    'parsed_item_type': Code(
        'تعيد parse_webhook ما لا يقرؤه مكتب الموافقة.',
        'Return a tuple of IncomingMessage with each field of the port\'s type.',
        'أعد مجموعة من IncomingMessage، وكل حقل من نوع المنفذ.',
    ),
    'parsed_no_message': Code(
        'لم تُقرأ من التسليم الموقّع أي رسالة، فلم يُفحص ما تعيده parse_webhook.',
        'Give SIGNED_WEBHOOK a body that parse_webhook reads as a message or a button press.',
        'اجعل في SIGNED_WEBHOOK نصا تقرؤه parse_webhook رسالة أو ضغطة زر.',
    ),
    'network_id_suffix': Code(
        'معرف الشبكة لا ينتهي بـ .network.',
        'Name the network, its option and its module <prefix>.network.',
        'سمّ الشبكة وخيارها ووحدتها <prefix>.network.',
    ),
    'global_table_has_tenant': Code(
        'جدول مشترك فيه tenant_id.',
        'Take the table out of global_tables and give it forced row security.',
        'أخرج الجدول من global_tables وافرض عليه أمن الصفوف.',
    ),
    'global_table_writable': Code(
        'جدول مشترك يمكن الكتابة فيه وقت التشغيل.',
        'Fill a global table from a migration only. Grant no write on it.',
        'املأ الجدول المشترك من ترحيل فقط، ولا تمنح عليه كتابة.',
    ),
    'column_not_plain': Code(
        'اسم عمود ليس اسما بسيطا بأحرف صغيرة.',
        'Rename the column to lower-case letters, digits and underscores.',
        'سمّ العمود بأحرف صغيرة وأرقام وشرطات سفلية.',
    ),
    'external_id_refused': Code(
        'تعذّر كتابة معرّف الفحص في external_id.',
        'Make external_id a text column that takes any id the network sends.',
        'اجعل external_id عمودا نصيا يقبل أي معرّف ترسله الشبكة.',
    ),
    'generated_in_rows': Code(
        'عمود مولَّد له قيمة في fixtures.ROWS.',
        'Take the value out of ROWS and give it to the columns it is computed from.',
        'أزل القيمة من ROWS وأعطها للأعمدة التي يُحسب منها.',
    ),
    'could_not_be_written_before': Code(
        'تعذّر كتابة نص الفحص قبل الحذف.',
        'The proof writes one text before the tombstone. '
        'A constraint that rejects that word is not protection. '
        'Give fixtures.ROWS a value the column accepts.',
        'الإثبات يكتب نصا واحدا قبل الشاهد. قيد يرفض هذه الكلمة ليس حماية. '
        'أعط fixtures.ROWS قيمة يقبلها العمود.',
    ),
    'declares_a_network_id': Code(
        'قناة موظفين تعلن معرّف شبكة.',
        'Remove NETWORKS. A staff channel declares no network id.',
        'احذف NETWORKS. قناة الموظفين لا تعلن معرّف شبكة.',
    ),
    'declares_an_interaction_kind': Code(
        'قناة موظفين تعلن نوع تفاعل.',
        'Remove INTERACTION_KINDS. A staff channel declares none.',
        'احذف INTERACTION_KINDS. قناة الموظفين لا تعلن أنواعا.',
    ),
    'declares_a_floor': Code(
        'قناة موظفين تعلن قاعدة.',
        'Remove FLOORS. A staff channel declares no floor.',
        'احذف FLOORS. قناة الموظفين لا تعلن قاعدة.',
    ),
    'does_not_match_intake': Code(
        'القدرات لا تطابق INTAKE.',
        'Set capabilities extras intake to the same word as INTAKE in kinds.py.',
        'اجعل intake في القدرات الكلمة نفسها التي في INTAKE في kinds.py.',
    ),
    'needs_kernel': Code(
        'مدى النواة لا يقبل هذه النواة.',
        'Set kernel in module.toml to a range this kernel satisfies, such as >=0.1,<1.',
        'اجعل kernel في module.toml مدى تقبله هذه النواة، مثل >=0.1,<1.',
    ),
    'frozen_ports': Code(
        'بصمة العقد المجمد لا تطابق ports.py.',
        'Record the fingerprint the check prints, and a decision that is Decided.',
        'سجّل البصمة التي يطبعها الفحص، وقرار حالته Decided.',
    ),
    'does_not_resolve': Code(
        'رابط الخيار لا يُحل.',
        'Point the anchor at an object that imports.',
        'وجّه الرابط إلى كائن يُستورد.',
    ),
    'is_not_async': Code(
        'طريقة المنفذ ليست async.',
        'Declare the method with async def.',
        'أعلن الطريقة بـ async def.',
    ),
    'literal_code': Code(
        'قناة الموظفين تستخدم الرمز الحرفي one-time.',
        'Issue a fresh code for each member. Do not return the literal one-time.',
        'أصدر رمزا جديدا لكل عضو. لا ترجع الحرفي one-time.',
    ),
    'reuses_one_code': Code(
        'رمز واحد يُستخدم لعضوين.',
        "A second member gets another code, and the first member's code still redeems.",
        'العضو الثاني يأخذ رمزا آخر، ورمز العضو الأول ما زال يُسترد.',
    ),
    'not_bound_to_a_draft': Code(
        'البطاقة غير مربوطة بإصدار مسودة.',
        'send_card takes draft_id and version, and a blank version is refused.',
        'send_card تأخذ draft_id و version، والإصدار الفارغ يُرفض.',
    ),
    'blank_version': Code(
        'البطاقة قبلت إصدارا فارغا.',
        'Refuse a blank draft id or a blank version.',
        'ارفض معرّف مسودة فارغا أو إصدارا فارغا.',
    ),
    'redeemed_twice': Code(
        'رمزا لمرة واحدة استُرد مرتين.',
        'The second redeem of the same code fails.',
        'الاسترداد الثاني للرمز نفسه يفشل.',
    ),
    'did_not_return_networkcapabilities': Code(
        'القدرات ليست NetworkCapabilities.',
        'Return NetworkCapabilities from capabilities. Do not call the platform.',
        'أرجع NetworkCapabilities من capabilities. لا تناد المنصة.',
    ),
    'did_not_return_a_floorverdict': Code(
        'القواعد لا ترجع FloorVerdict.',
        'Return one FloorVerdict for each id in FLOORS.',
        'أرجع FloorVerdict واحدا لكل معرّف في FLOORS.',
    ),
    'is_not_a_declared_floor': Code(
        'حكم لمعرّف غير معلن.',
        'Return a verdict only for an id in FLOORS.',
        'أرجع حكما فقط لمعرّف في FLOORS.',
    ),
    'missing_verdict': Code(
        'قاعدة بلا حكم.',
        'Return one FloorVerdict for every id in FLOORS.',
        'أرجع FloorVerdict واحدا لكل معرّف في FLOORS.',
    ),
    'more_than_one_verdict': Code(
        'أكثر من حكم لقاعدة واحدة.',
        'Return each floor id once.',
        'أرجع كل معرّف قاعدة مرة واحدة.',
    ),
    'intake_must_be': Code(
        'الإدخال ليس polling أو stream أو webhook.',
        'Set INTAKE in kinds.py to polling, stream, or webhook.',
        'اجعل INTAKE في kinds.py أحد polling أو stream أو webhook.',
    ),
    'poll_interval': Code(
        'الفترة بين استطلاعين ليست عدد ثوان مقبولا.',
        'Set POLL_INTERVAL_S to a number of seconds from 0 to 86400, or leave it out.',
        'اجعل POLL_INTERVAL_S عدد ثوان من 0 إلى 86400 أو احذفه.',
    ),
    'content_max_age': Code(
        'مدة حفظ المحتوى ليست مدة موجبة.',
        'Set CONTENT_MAX_AGE to a positive datetime.timedelta, or leave it out.',
        'اجعل CONTENT_MAX_AGE مدة موجبة من نوع datetime.timedelta أو احذفه.',
    ),
    'action_methods': Code(
        'ربط الإجراء لا يقبله وقت التشغيل.',
        'Each ACTION_METHODS entry is an action, a port method, and a role the runtime calls.',
        'كل سطر في ACTION_METHODS إجراء وطريقة منفذ ودور يناديه وقت التشغيل.',
    ),
    'no_adapter_is_reachable': Code(
        'لا محول يمكن لوقت التشغيل بلوغه.',
        'The network id and the adapter option id are the same id.',
        'معرّف الشبكة ومعرّف خيار المحول معرّف واحد.',
    ),
    'does_not_complete_against_its_own_simulator': Code(
        'الإجراء لا يكتمل في الفحص.',
        'With a permit that covers the call, the action returns EffectResult(Outcome.DONE). '
        'When the requests need different answers, give the check your own client in for_check.',
        'بإذن يغطي النداء، يرجع الإجراء EffectResult(Outcome.DONE). '
        'وإن احتاجت الطلبات أجوبة مختلفة فأعط الفحص عميلك في for_check.',
    ),
    'outside_packages_only_in_adapters': Code(
        'الوحدة تستورد حزمة خارجية في غير المحوّلات.',
        'Import the SDK only inside adapters/, inside the method that needs it.',
        'استورد SDK داخل adapters/ فقط، داخل الطريقة التي تحتاجه.',
    ),
    'creates_a_permit': Code(
        'الوحدة تنشئ Permit بنفسها.',
        'Only the governor issues a permit. Take one as an argument.',
        'الحاكم وحده يصدر الإذن. خذ الإذن وسيطة.',
    ),
    'did_not_return_networkfloor': Code(
        'القواعد لا ترجع NetworkFloor.',
        'floors returns one NetworkFloor per declared id, not a verdict.',
        'floors ترجع NetworkFloor واحدا لكل معرّف معلن، لا حكما.',
    ),
    'accepted_a_permit_that_does_not_cover': Code(
        'الإجراء قبل إذنا لا يغطيه.',
        'Check permit.allows(tenant, action, network, account, now) before acting.',
        'افحص permit.allows(tenant, action, network, account, now) قبل التنفيذ.',
    ),
    'not_fetchresult': Code(
        'النتيجة ليست FetchResult.',
        'fetch_new returns FetchResult. Do not return a type this module invented.',
        'fetch_new ترجع FetchResult. لا ترجع نوعا اخترعته هذه الوحدة.',
    ),
    'not_effectresult': Code(
        'النتيجة ليست EffectResult.',
        'An outward action returns EffectResult. Do not return a type this module invented.',
        'الإجراء الصادر يرجع EffectResult. لا ترجع نوعا اخترعته هذه الوحدة.',
    ),
    'is_bound_twice': Code(
        'الإجراء مربوط مرتين.',
        'Name each action once in ACTION_METHODS.',
        'سمّ كل إجراء مرة واحدة في ACTION_METHODS.',
    ),
    'does_not_match_role': Code(
        'توقيع الطريقة لا يطابق الدور.',
        'The role in_reply_to, person or conversation takes the external id. new and external do not.',
        'دور in_reply_to أو person أو conversation يأخذ المعرّف الخارجي. new و external لا يأخذانه.',
    ),
    'is_not_an_action_kind_2': Code(
        'الإجراء ليس نوع إجراء معلنا.',
        'Bind an action id that the registries declare.',
        'اربط معرّف إجراء تعلنه السجلات.',
    ),
    'is_not_on_the_adapter': Code(
        'الطريقة ليست على المحول.',
        'ACTION_METHODS names a method the adapter defines.',
        'ACTION_METHODS يسمي طريقة يعرّفها المحول.',
    ),
    'a_wired_method_raised': Code(
        'طريقة موصولة لم تعمل.',
        'A wired method returns its result. NotWired and an unexpected error are failures.',
        'الطريقة الموصولة ترجع نتيجتها. NotWired والخطأ غير المتوقع فشل.',
    ),
    'without_an_external_id': Code(
        'الرسالة الموصولة بلا معرّف خارجي.',
        'send_card returns SentMessage with a non-empty external id.',
        'send_card ترجع SentMessage بمعرّف خارجي غير فارغ.',
    ),
    'a_wired_method_returned': Code(
        'الطريقة الموصولة رجعت غير نوع المنفذ.',
        "A wired method returns the port's result type.",
        'الطريقة الموصولة ترجع نوع نتيجة المنفذ.',
    ),
    'accepted_a_webhook_that_was_not_signed': Code(
        'التحقق قبل توقيعا غير صحيح.',
        'verify_webhook is false for a missing signature, a wrong signature, '
        'a stale timestamp and a bad body.',
        'verify_webhook ترجع false لتوقيع مفقود أو خاطئ أو وقت قديم أو جسم تالف.',
    ),
    'no_signed_webhook_fixture': Code(
        'لا مثال موقّع تملكه الوحدة.',
        'Add fixtures.SIGNED_WEBHOOK with the secret, the body, the timestamp and the headers.',
        'أضف fixtures.SIGNED_WEBHOOK بالسر والجسم والوقت والترويسات.',
    ),
    'bound_action_off': Code(
        'الملف يترك إجراء مربوطا متوقفا.',
        'Turn that action\'s option on in the profile that binds it.',
        'شغّل خيار ذلك الإجراء في الملف الذي يربطه.',
    ),
    'circuit_admits_nobody': Code(
        'دائرة الملف لا تقبل أحدا ممن يكتب، فلا يعمل إجراؤه.',
        'Set governor.circuit.default to open in the profile that binds the action.',
        'اضبط governor.circuit.default على open في الملف الذي يربط الإجراء.',
    ),
    'floor_ignores_a_missing_fact': Code(
        'قاعدة تقرأ حقيقة مخزنة وتسمح حين لا تكون مخزنة.',
        'Refuse when the fact is None or empty: not known is not permission.',
        'ارفض حين تكون الحقيقة None أو فارغة: غير المعروف ليس إذنا.',
    ),
    'private_approval_unset': Code(
        'للوحدة فعل إرسال خاص، والملف لا يضبط governor.private_approval، فلا يُرسل أبدا.',
        'Set governor.private_approval to required or none in the profile.',
        'اضبط governor.private_approval على required أو none في الملف.',
    ),
    'accepted_a_hostile_webhook': Code(
        'قبل ويب هوك معاديا.',
        'Answer false for a body or a header that carries no valid signature.',
        'أجب false لجسم أو ترويسة بلا توقيع صحيح.',
    ),
    'parsed_a_malformed_signed_body': Code(
        'حلّل جسما تالفا موقّعا.',
        'Return an empty read or raise a typed refusal for a body of the wrong shape.',
        'أرجع قراءة فارغة أو ارفع رفضا مصنفا لجسم بشكل خاطئ.',
    ),
    'no_webhook_signer': Code(
        'لا توجد fixtures.sign، فلم يُجرَّب receive بجسم تالف موقّع.',
        'Add fixtures.sign(body) that returns the headers your platform would send.',
        'أضف fixtures.sign(body) التي ترجع الترويسات التي ترسلها منصتك.',
    ),
    'webhook_signer_failed': Code(
        'رفعت fixtures.sign استثناء.',
        'Make fixtures.sign sign any bytes, including bytes that are not UTF-8.',
        'اجعل fixtures.sign توقّع أي بايتات، منها ما ليس UTF-8.',
    ),
    'names_no_timestamp': Code(
        'المثال لا يذكر وقتا ولا يقول إن المنصة لا ترسله.',
        'Give SIGNED_WEBHOOK a timestamp, or no_timestamp with the https page.',
        'أعط SIGNED_WEBHOOK وقتا، أو no_timestamp بصفحة https.',
    ),
    'timestamp_is_not_epoch_seconds': Code(
        'وقت المثال ليس الساعة بالثواني منذ 1970.',
        'Give SIGNED_WEBHOOK timestamp as whole epoch seconds, whatever unit the header uses.',
        'اجعل timestamp في SIGNED_WEBHOOK ثواني صحيحة منذ 1970 مهما كانت وحدة الترويسة.',
    ),
    'reads_a_setting_only_the_check_has': Code(
        'التحقق يقرأ إعداداً لا يوجد إلا في الفحص.',
        'Read the clock as self.config.get("now", time.time()) and the secret with '
        'webhook_secret(self.config).',
        'اقرأ الساعة بـ self.config.get("now", time.time()) والسر بـ webhook_secret(self.config).',
    ),
    'accepted_a_webhook_for_another_address': Code(
        'التوقيع قُبل على عنوان غير العنوان الموقّع.',
        'Name url in SIGNED_WEBHOOK only when the scheme signs {url}.',
        'سمّ url في SIGNED_WEBHOOK فقط حين يوقّع المخطط {url}.',
    ),
    'webhook_need_unknown': Code(
        'الوحدة تعلن حاجة خطاف لا يعرفها النواة.',
        'Declare WEBHOOK_CHALLENGE as a BodyChallenge and WEBHOOK_ANSWER as a DeliveryAnswer, '
        'or leave them out.',
        'أعلن WEBHOOK_CHALLENGE من نوع BodyChallenge و WEBHOOK_ANSWER من نوع DeliveryAnswer '
        'أو لا تعلنهما.',
    ),
    'webhook_arbitrary': Code(
        'جسم موقّع تالف رفع استثناء غير مقصود.',
        'After a valid signature, raise a typed refusal or return an empty read.',
        'بعد توقيع صحيح، ارفع رفضا مصنفا أو أرجع قراءة فارغة.',
    ),
    'accepts_webhook': Code(
        'وحدة بلا ويب هوك قبلت ويب هوك.',
        'Keep verify_webhook returning false. A polling or stream module does not accept a webhook.',
        'أبق verify_webhook ترجع false. وحدة السحب أو البث لا تقبل ويب هوك.',
    ),
    'rejected_its_signed_webhook': Code(
        'التحقق رفض توقيع الوحدة نفسها.',
        'verify_webhook returns true for that fixture.',
        'verify_webhook ترجع true لذلك المثال.',
    ),
    'signed_event_not_stored': Code(
        'الويب هوك الموقّع لم يُخزَّن منه العنصر المتوقع للحساب المسمّى.',
        'Name external_account_id and external_id in fixtures.SIGNED_WEBHOOK, and report '
        'that item from receive for your own network and a registered kind.',
        'سمّ external_account_id و external_id في fixtures.SIGNED_WEBHOOK، وأبلغ عن '
        'ذلك العنصر من receive لشبكتك وبنوع مسجل.',
    ),
    'another_accounts_secret_was_accepted': Code(
        'خُزِّن عنصر لحساب لم يوقّع سره التسليم.',
        'Verify with webhook_secret(self.config) on every call, and keep no secret.',
        'تحقق بـ webhook_secret(self.config) في كل نداء، ولا تحتفظ بأي سر.',
    ),
    'signed_event_names_no_account': Code(
        'المتن الموقّع يسمّي الحساب ولم يسمّه receive.',
        'Set external_account_id from the body on every item receive returns.',
        'اضبط external_account_id من المتن في كل عنصر يرجعه receive.',
    ),
    'delivered_more_than_once': Code(
        'إرسال واحد أرسل النص المعتمد أكثر من مرة.',
        'Send the text in one request. A preparatory request goes to a path of its own.',
        'أرسل النص في طلب واحد. الطلب التحضيري يذهب إلى مسار خاص به.',
    ),
    'sent_again_after_no_answer': Code(
        'أُعيد إرسال النص المعتمد بعد طلب لم يأت له جواب.',
        'Return Outcome.UNKNOWN or let the error rise. Let reconcile find out; never resend.',
        'أرجع Outcome.UNKNOWN أو دع الخطأ يرتفع. دع reconcile يعرف؛ ولا تعد الإرسال أبدا.',
    ),
    'sent_after_the_permit_ended': Code(
        'خرج النص المعتمد بعد انتهاء الإذن.',
        'After the last wait and right before the request, call permit.allows again. If it '
        'is false, raise RefusedBeforeEffect with reason="could_not_tell".',
        'بعد آخر انتظار وقبل الطلب مباشرة ناد permit.allows ثانية. إن أرجعت خطأ فارفع '
        'RefusedBeforeEffect مع reason="could_not_tell".',
    ),
    'writes_passed_each_other': Code(
        'كتابة النسخة وحذفها في الوقت نفسه أبقت النص.',
        'Before a copy stores text, and before a content deletion clears it, take one '
        'transaction lock on tenant, account and external id.',
        'قبل أن تخزّن النسخة نصا، وقبل أن يمسحها حذف المحتوى، خذ قفل معاملة واحدا على '
        'المؤسسة والحساب والمعرف الخارجي.',
    ),
    'sent_an_unavailable_template': Code(
        'أُرسل قالب لم يعد معتمدا.',
        'When template_name returns None, raise RefusedBeforeEffect and send nothing.',
        'عندما ترجع template_name القيمة None ارفع RefusedBeforeEffect ولا ترسل شيئا.',
    ),
    'did_not_return_a_boolean': Code(
        'التحقق لم يرجع قيمة منطقية.',
        'Return True or False.',
        'أرجع True أو False.',
    ),
    'accepted_an_altered_webhook_body': Code(
        'التحقق قبل جسما مغيّرا.',
        'A changed body is false.',
        'الجسم المغيّر يرجع false.',
    ),
    'accepted_a_webhook_signed_with_the_wrong_secret': Code(
        'التحقق قبل سرا خاطئا.',
        'A different secret is false.',
        'السر المختلف يرجع false.',
    ),
    'accepted_a_stale_webhook': Code(
        'التحقق قبل وقتا قديما.',
        'A time far from the fixture is false.',
        'الوقت البعيد عن المثال يرجع false.',
    ),
    'did_not_parse_the_signed_event': Code(
        'الحدث الموقّع لم يُفسَّر.',
        "receive or parse_webhook returns the fixture's external id.",
        'receive أو parse_webhook ترجع المعرّف الخارجي في المثال.',
    ),
    'no_staff_simulator': Code(
        'لا محاك لقناة الموظفين.',
        'Ship the in-memory simulator: a card, a code and a redeem.',
        'أرفق المحاكي في الذاكرة: بطاقة ورمز واسترداد.',
    ),
    'capabilities_names': Code(
        'القدرات تسمي شبكة أخرى.',
        "NetworkCapabilities.network is this module's network id.",
        'NetworkCapabilities.network هو معرّف شبكة هذه الوحدة.',
    ),
    'private_kind_uuid': Code(
        'معرّف نوع خاص مستخدم في وحدة أخرى.',
        'Use a new uuid. The copy command already generates one.',
        'استخدم uuid جديدا. أمر النسخ يولّد واحدا.',
    ),
    'no_profile': Code(
        'الوحدة بلا ملف تعريف.',
        'Add one profile file and register it.',
        'أضف ملف تعريف واحدا وسجّله.',
    ),
    'no_binding': Code(
        'الإجراء بلا ربط.',
        'Add one ACTION_METHODS row for this action.',
        'أضف سطرا في ACTION_METHODS لهذا الإجراء.',
    ),
    'webhook_raised': Code(
        'فحص التوقيع رفع استثناء.',
        'verify_webhook returns false. It does not raise NotWired.',
        'verify_webhook ترجع false. لا ترفع NotWired.',
    ),
    'action_claimed': Code(
        'الإجراء معلن في أكثر من وحدة.',
        'Keep the action kind in the module that owns it.',
        'أبق نوع الإجراء في الوحدة التي تملكه.',
    ),
    'unsupported_schema': Code(
        'مخطط تطبيق غير مدعوم.',
        'Create tables in public.',
        'أنشئ الجداول في public.',
    ),
    'unsupported_relation': Code(
        'نوع العلاقة غير مدعوم.',
        'Use an ordinary or partitioned table.',
        'استخدم جدولا عاديا أو مجزأ.',
    ),
    'unaccounted_relation': Code(
        'علاقة بلا حساب.',
        'Every application relation comes from a module migration.',
        'كل علاقة تطبيق تأتي من ترحيل وحدة.',
    ),
    'platform_layer': Code(
        'الشبكة أو القناة ليست في طبقتها.',
        'Set layer to 6. Layer 7 is the runtime.',
        'اجعل الطبقة 6. الطبقة 7 هي وقت التشغيل.',
    ),
    'adapter_option': Code(
        'خيار المحوّل لا يطابق الإجراء.',
        'Point the adapter option at the action it carries.',
        'وجّه خيار المحوّل إلى الإجراء الذي يحمله.',
    ),
    'intake_call': Code(
        'fetch_new لا تقبل نداء الاستلام.',
        'Give fetch_new the port signature for intake.',
        'امنح fetch_new توقيع المنفذ للاستلام.',
    ),
    'role_fixtures': Code(
        'أمثلة الأدوار غير متمايزة.',
        'Give each role a fixture the others do not use.',
        'امنح كل دور مثالا لا تستخدمه الأدوار الأخرى.',
    ),
    'profile_shape': Code(
        'شكل ملف التعريف غير صالح.',
        'Fix the profile field named in the English line.',
        'أصلح حقل الملف المذكور في السطر الإنجليزي.',
    ),
    'network_option': Code(
        'الملف يستخدم شبكة ولا يشغّل خيارها.',
        'Turn that network option on.',
        'شغّل خيار تلك الشبكة.',
    ),
    'outside_model': Code(
        'نموذج خارجي لا يُشغَّل افتراضيا.',
        'Leave an outside model off unless the organisation turns it on.',
        'اترك النموذج الخارجي متوقفا إلا إذا شغّلته الجهة.',
    ),
    'needs_module': Code(
        'الخيار يحتاج وحدته.',
        'Enable the module that owns that id.',
        'فعّل الوحدة التي تملك هذا المعرّف.',
    ),
    'turns_nothing_on': Code(
        'الملف لا يشغّل شيئا.',
        'Turn on the module and one action.',
        'شغّل الوحدة وإجراءا واحدا.',
    ),
    'not_one_of': Code(
        'الإعداد ليس من قيمه المعلنة.',
        'Use one of the declared choices.',
        'استخدم إحدى القيم المعلنة.',
    ),
    'not_email': Code(
        'الإعداد ليس بريدا صالحا.',
        'Use an email address.',
        'استخدم عنوان بريد.',
    ),
    'not_token': Code(
        'الإعداد ليس رمزا من نوعه.',
        'Use a token of the declared type.',
        'استخدم رمزا من النوع المعلن.',
    ),
    'setting_type': Code(
        'الإعداد لا يطابق نوعه.',
        'Use a value of the declared type.',
        'استخدم قيمة من النوع المعلن.',
    ),
    'network_action': Code(
        'الملف يشغّل شبكة بلا إجراء.',
        'Turn on one action the network declares.',
        'شغّل إجراءا تعلنه الشبكة.',
    ),
    'extends_chain': Code(
        'سلسلة الامتداد مقطوعة.',
        'Point extends at a profile that exists.',
        'وجّه extends إلى ملف موجود.',
    ),
    'no_bilingual_title': Code(
        'عنوان الملف ليس باللغتين.',
        'Give the profile an English title and a different Arabic title.',
        'امنح الملف عنوانا إنجليزيا وعنوانا عربيا مختلفا.',
    ),
    'platform_terms': Code(
        'ملف الشبكة بلا شروط المنصة.',
        'In one notice, write the date you read the terms in both texts, en and ar, set source to '
        'the https page, and set terms_read to that day. A person confirms the page.',
        'في إشعار واحد اكتب تاريخ قراءتك للشروط في النصين en و ar، واجعل source صفحة https، '
        'واضبط terms_read على ذلك اليوم. شخص يؤكد الصفحة.',
    ),
    'platform_terms_unread': Code(
        'الملف لا يسجّل أن شروط المنصة قُرئت، والوحدة تستطيع التصرف خارجيا.',
        'Read the terms, then set terms_read to that day. If you could not, '
        'keep terms_read = false and do not publish.',
        'اقرأ الشروط ثم اضبط terms_read على ذلك اليوم. وإن لم تستطع فأبقِ terms_read = false ولا تنشر.',
    ),
    'no_version': Code(
        'ملف التعريف بلا إصدار صالح.',
        'Set version to text such as 0.1.0.',
        'اجعل الإصدار نصا مثل 0.1.0.',
    ),
    'table_choice': Code(
        'خيار الجدول ليس إجراءا.',
        'Do not list a table option under options_on or options_off.',
        'لا تضع خيار جدول تحت options_on أو options_off.',
    ),
    'cleared_another_account': Code(
        'حذف يغيّر kind فقط مسح حسابا آخر.',
        'A kind change clears only the tombstoned account.',
        'تغيير kind يمسح فقط الحساب الذي له شاهد.',
    ),
    'cleared_a_content_row': Code(
        'حذف شخص مسح صف محتوى.',
        'A person tombstone does not clear a content row.',
        'شاهد الشخص لا يمسح صف محتوى.',
    ),
    'not_the_deletion': Code(
        'قيد آخر، لا الحذف، رفض النص.',
        'The deletion trigger must be what refuses the text.',
        'محفّز الحذف هو الذي يرفض النص.',
    ),
    'registry_refused': Code(
        'بناء السجل رُفض.',
        'Fix the declaration the English line names.',
        'أصلح التصريح الذي يسميه السطر الإنجليزي.',
    ),
    'unclassified': Code(
        'لا يطابق هذا العقد. راجع السطر الإنجليزي.',
        'Open the file named in the English line and fix that check.',
        'افتح الملف المذكور في السطر الإنجليزي وأصلح هذا الفحص.',
    ),
    'option_not_wired': Code(
        'الخيار غير موصول بعد. تشغيله لا يجعله نافذا.',
        'Leave it on only when the profile means to. Do not treat it as running.',
        'اتركه مضاء فقط إن قصده الملف. لا تعامله على أنه يعمل.',
    ),
    'request_window': Code(
        'مهلة الطلب تبلغ التسليم البائد.',
        'Keep every request shorter than the stale-delivery mark.',
        'اجعل كل طلب أقصر من علامة التسليم البائد.',
    ),
}


def note(code: str, en: str, **fields: str) -> Diagnostic:
    """The problem *en*, with the Arabic and the remedy stored for *code*."""
    spec = CODES[code]
    named = {key: str(value) for key, value in fields.items()}
    ar, do_en, do_ar = spec.ar, spec.do_en, spec.do_ar
    if named.get("detail"):
        ar = f"{ar} {named['detail']}"
    if "missing" in named:
        do_en = f"{do_en} {named['missing']}"
        do_ar = f"{do_ar} {named['missing_ar']}"
    return Diagnostic(en, code, ar, do_en, do_ar, named)


def with_module(module_id: str, item: str) -> str:
    """Prefix *item* with the module id and keep its code when it has one."""
    text = f"{module_id}: {item}"
    if isinstance(item, Diagnostic):
        return note(item.code, text, **item.fields)
    return text
