# Options catalogue

Generated from `src/kazsocial/options/` and the modules' `options.py` by
`scripts/gen_catalog.py`. Do not edit by hand.

Every option KazSocial offers has its place in the code from day 0.
**wired** means it works. **stub** means its contract and class exist, and
calling it raises `NotWired`.

## Summary

| Area | Options | Wired | Stub |
|---|---:|---:|---:|
| core | 19 | 17 | 2 |
| tenancy | 152 | 61 | 91 |
| identity | 158 | 36 | 122 |
| agent | 82 | 60 | 22 |
| behaviour | 56 | 27 | 29 |
| memory | 102 | 50 | 52 |
| knowledge | 103 | 46 | 57 |
| models | 107 | 27 | 80 |
| tools | 43 | 4 | 39 |
| moderation | 97 | 27 | 70 |
| channels | 105 | 24 | 81 |
| notifications | 32 | 11 | 21 |
| scheduling | 20 | 0 | 20 |
| jobs | 40 | 0 | 40 |
| effects | 9 | 6 | 3 |
| security | 58 | 11 | 47 |
| privacy | 46 | 19 | 27 |
| audit | 22 | 10 | 12 |
| events | 29 | 1 | 28 |
| api | 63 | 1 | 62 |
| ui | 191 | 50 | 141 |
| i18n | 40 | 14 | 26 |
| accessibility | 29 | 1 | 28 |
| analytics | 87 | 4 | 83 |
| storage | 59 | 13 | 46 |
| observability | 19 | 4 | 15 |
| metering | 30 | 0 | 30 |
| deployment | 35 | 7 | 28 |
| plugins | 11 | 4 | 7 |
| conversations | 82 | 44 | 38 |
| evals | 41 | 0 | 41 |
| flows | 26 | 16 | 10 |
| governor | 185 | 65 | 120 |
| networks.instagram | 29 | 18 | 11 |
| networks.messenger | 17 | 8 | 9 |
| networks.whatsapp | 26 | 22 | 4 |
| networks.x | 605 | 24 | 581 |
| profiles | 18 | 8 | 10 |
| runtime | 1 | 0 | 1 |
| **all** | **2874** | **740** | **2134** |

## core

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `core.context` | Request context with a required organisation | سياق الطلب مع جهة إلزامية | wired | `py:kazsocial.kernel.context:Context` |
| `core.effects.result` | Action outcome: done, refused or unknown | نتيجة الإجراء: تم أو رُفض أو غير معروف | wired | `py:kazsocial.kernel.effects:EffectResult` |
| `core.errors` | Safe, coded errors | أخطاء آمنة برموز ثابتة | wired | `py:kazsocial.kernel.errors:KazSocialError` |
| `core.errors.not_wired` | Declared-but-not-wired signal | إشارة خيار معلن وغير موصول | wired | `py:kazsocial.kernel.errors:NotWired` |
| `core.i18n.bilingual` | English and Arabic text pairs | نصوص مزدوجة بالعربية والإنجليزية | wired | `py:kazsocial.kernel.i18n:Bilingual` |
| `core.ids.uuid7` | Time-sorted identifiers (UUID v7) | معرّفات مرتبة زمنيًا (UUID v7) | wired | `py:kazsocial.kernel.ids:new_id` |
| `core.modules.gates` | Gates holding modules to their contract | بوابات تُلزم الوحدات بعقودها | wired | `py:kazsocial.kernel.gates:import_problems` |
| `core.modules.kernel_version` | Kernel versions a module accepts | إصدارات النواة التي تقبلها الوحدة | wired | `py:kazsocial.kernel.versions:satisfies` |
| `core.modules.loader` | Finding built-in and plugin modules | العثور على الوحدات المدمجة ووحدات الإضافات | wired | `py:kazsocial.kernel.loader:find_modules` |
| `core.modules.manifest` | Module manifests | ملفات تعريف الوحدات | wired | `py:kazsocial.kernel.manifest:ModuleManifest` |
| `core.modules.order` | Ordering modules by their dependencies | ترتيب الوحدات حسب اعتمادياتها | wired | `py:kazsocial.kernel.loader:dependency_order` |
| `core.modules.registries` | Registries that modules fill | سجلات تملؤها الوحدات | wired | `py:kazsocial.kernel.registry:build_registries` |
| `core.options.gates` | Gates holding catalogue, code and schema together | بوابات تربط الفهرس بالشيفرة والمخطط | wired | `py:kazsocial.options.gates:stub_problems` |
| `core.options.registry` | Catalogue of every option | فهرس كل الخيارات | wired | `py:kazsocial.options.registry:all_options` |
| `core.permit` | Permit for one outward action | إذن لإجراء خارجي واحد | wired | `py:kazsocial.kernel.permit:Permit` |
| `core.ports.base` | Port and adapter contracts | عقود المنافذ والمحوّلات | wired | `py:kazsocial.kernel.base:Port` |
| `core.text.direction` | Text direction from its own language | اتجاه النص حسب لغته | stub | `py:kazsocial.kernel.text:direction_of_text` |
| `core.text.fold` | One text normaliser for English and Arabic | موحِّد نصوص واحد للعربية والإنجليزية | wired | `py:kazsocial.kernel.text:fold` |
| `core.text.same_name` | Name matching without the prefix trap | مطابقة الأسماء دون فخ السوابق | stub | `py:kazsocial.kernel.text:same_name` |

## tenancy

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `authz.access_review` | Access reviews | مراجعات الصلاحيات | stub | `py:kazsocial.modules.identity.services.access:AuthzService.start_access_review` |
| `authz.check` | Access decision | قرار الوصول | wired | `py:kazsocial.modules.identity.services.access:AuthzService.check` |
| `authz.conditions.ip_range` | Grants limited to networks | صلاحيات مقيّدة بشبكات | stub | `py:kazsocial.modules.tenancy.ports:ConditionKind.IP_RANGE` |
| `authz.conditions.risk` | Grants up to a risk level | صلاحيات حتى مستوى مخاطر محدد | stub | `py:kazsocial.modules.tenancy.ports:ConditionKind.RISK_AT_MOST` |
| `authz.conditions.second_factor` | Grants that need a recent second step | صلاحيات تتطلب تحققًا حديثًا بخطوتين | stub | `py:kazsocial.modules.tenancy.ports:ConditionKind.SECOND_FACTOR_WITHIN` |
| `authz.conditions.time_window` | Grants limited to days and hours | صلاحيات مقيّدة بأيام وساعات | stub | `py:kazsocial.modules.tenancy.ports:ConditionKind.TIME_WINDOW` |
| `authz.conditions.trusted_device` | Grants for trusted devices only | صلاحيات للأجهزة الموثوقة فقط | stub | `py:kazsocial.modules.tenancy.ports:ConditionKind.TRUSTED_DEVICE` |
| `authz.conditions.validity` | Grants with start and end dates | صلاحيات بتاريخ بدء وانتهاء | stub | `py:kazsocial.modules.tenancy.ports:ConditionKind.VALID_UNTIL` |
| `authz.directory_groups` | Roles held by directory groups | أدوار تحملها مجموعات الدليل | stub | `py:kazsocial.modules.tenancy.ports:PrincipalKind.DIRECTORY_GROUP` |
| `authz.effective_permissions` | Effective permissions | الصلاحيات الفعلية | wired | `py:kazsocial.modules.identity.services.access:AuthzService.effective_permissions` |
| `authz.elevation` | Just-in-time elevated access | صلاحيات أعلى مؤقتة عند الحاجة | stub | `py:kazsocial.modules.identity.services.access:AuthzService.request_elevation` |
| `authz.engine.builtin` | Built-in role-based decisions | قرارات مدمجة قائمة على الأدوار | stub | `py:kazsocial.modules.tenancy.adapters.authz_engines:BuiltinRbacEngine` |
| `authz.engine.cedar` | Decisions by Cedar policies | القرارات عبر سياسات Cedar | stub | `py:kazsocial.modules.tenancy.adapters.authz_engines:CedarEngine` |
| `authz.engine.opa` | Decisions by Open Policy Agent | القرارات عبر محرك السياسات المفتوح (OPA) | stub | `py:kazsocial.modules.tenancy.adapters.authz_engines:OpaEngine` |
| `authz.engine.openfga` | Decisions by OpenFGA relationships | القرارات عبر علاقات OpenFGA | stub | `py:kazsocial.modules.tenancy.adapters.authz_engines:OpenFgaEngine` |
| `authz.engine.spicedb` | Decisions by SpiceDB relationships | القرارات عبر علاقات SpiceDB | stub | `py:kazsocial.modules.tenancy.adapters.authz_engines:SpiceDbEngine` |
| `authz.explain` | Explain an access decision | شرح قرار الوصول | wired | `py:kazsocial.modules.identity.services.access:AuthzService.explain` |
| `authz.four_eyes` | Four-eyes rules | قواعد العينين الأربع | stub | `py:kazsocial.modules.identity.services.access:AuthzService.four_eyes_needed` |
| `authz.grants` | Role grants at a scope | منح الأدوار على نطاق محدد | wired | `py:kazsocial.modules.identity.services.access:AuthzService.grant_role` |
| `authz.permissions` | Permission catalogue | فهرس الصلاحيات | wired | `py:kazsocial.modules.tenancy.services.permissions:PERMISSIONS` |
| `authz.role.admin` | Administrator | المسؤول | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.admin` |
| `authz.role.analyst` | Analyst | المحلّل | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.analyst` |
| `authz.role.auditor` | Auditor | المدقّق | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.auditor` |
| `authz.role.crisis_manager` | Crisis manager | مدير الأزمات | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.crisis_manager` |
| `authz.role.drafter` | Drafter | المحرّر | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.drafter` |
| `authz.role.operator` | Install operator | مشغّل المنصّة | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.operator` |
| `authz.role.owner` | Owner | المالك | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.owner` |
| `authz.role.privacy_officer` | Privacy officer | مسؤول الخصوصية | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.privacy_officer` |
| `authz.role.publisher` | Publisher | الناشر | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.publisher` |
| `authz.role.reviewer` | Reviewer | المراجع | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.reviewer` |
| `authz.role.security_officer` | Security officer | مسؤول الأمن | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.security_officer` |
| `authz.role.viewer` | Viewer | المطّلع | wired | `py:kazsocial.modules.tenancy.services.roles:BuiltinRoles.viewer` |
| `authz.roles.builtin` | Built-in roles | الأدوار المدمجة | wired | `py:kazsocial.modules.tenancy.services.roles:BUILTIN_ROLES` |
| `authz.roles.custom` | Custom roles | الأدوار المخصّصة | wired | `py:kazsocial.modules.identity.services.access:AuthzService.create_custom_role` |
| `authz.roles.custom.change` | Change a custom role | تغيير دور مخصّص | wired | `py:kazsocial.modules.identity.services.access:AuthzService.update_custom_role` |
| `authz.roles.custom.delete` | Delete a custom role | حذف دور مخصّص | wired | `py:kazsocial.modules.identity.services.access:AuthzService.delete_custom_role` |
| `authz.roles.custom.version` | Role versions for changes | إصدار الدور للتغيير | wired | `py:kazsocial.modules.identity.services.access:AuthzService.role_version` |
| `authz.scope.account` | Permissions per connected account | صلاحيات لكل حساب متصل | stub | `py:kazsocial.modules.tenancy.ports:ScopeKind.ACCOUNT` |
| `authz.scope.org_unit` | Roles for one unit and everything under it | أدوار لوحدة واحدة وما يتبعها | stub | `py:kazsocial.modules.tenancy.ports:ScopeKind.ORG_UNIT` |
| `authz.scope.tenant` | Roles across the whole organisation | أدوار على مستوى الجهة كلها | stub | `py:kazsocial.modules.tenancy.ports:ScopeKind.TENANT` |
| `authz.scope.workspace` | Roles per workspace | أدوار لكل مساحة عمل | stub | `py:kazsocial.modules.tenancy.ports:ScopeKind.WORKSPACE` |
| `authz.separation_of_duties` | Separation of duties | الفصل بين المهام | stub | `py:kazsocial.modules.identity.services.access:AuthzService.check_separation` |
| `authz.store.governance` | Access governance records in Postgres | سجلات حوكمة الوصول في Postgres | stub | `py:kazsocial.modules.tenancy.adapters.authz_postgres:PostgresAccessGovernance` |
| `authz.store.roles` | Roles and grants in Postgres | الأدوار والصلاحيات الممنوحة في Postgres | wired | `py:kazsocial.modules.tenancy.adapters.authz_postgres:PostgresRoleStore` |
| `authz.table.access_review_items` | Table: access review items | جدول: بنود مراجعات الصلاحيات | stub | `table:access_review_items` |
| `authz.table.access_reviews` | Table: access reviews | جدول: مراجعات الصلاحيات | stub | `table:access_reviews` |
| `authz.table.role_elevations` | Table: temporary elevations | جدول: الصلاحيات المرفوعة مؤقتًا | stub | `table:role_elevations` |
| `authz.table.separation_rules` | Table: separation-of-duties rules | جدول: قواعد الفصل بين المهام | stub | `table:separation_rules` |
| `tenancy.domain.admin_email` | Domain proof by email to its administrator | إثبات ملكية النطاق برسالة إلى مسؤوله | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_domains:AdminEmailDomainCheck` |
| `tenancy.domain.dns_txt` | Domain proof by DNS record | إثبات ملكية النطاق بسجل DNS | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_domains:DnsTxtDomainCheck` |
| `tenancy.domain.http_file` | Domain proof by a web file | إثبات ملكية النطاق بملف على الموقع | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_domains:HttpFileDomainCheck` |
| `tenancy.domains.add` | Add email domains | إضافة نطاقات البريد | stub | `py:kazsocial.modules.tenancy.services.domains:DomainService.add_domain` |
| `tenancy.domains.auto_join` | Auto-join through a verified domain | الانضمام التلقائي عبر نطاق موثّق | stub | `py:kazsocial.modules.tenancy.services.members:MemberService.join_by_domain` |
| `tenancy.domains.join_policy` | Who may join through a domain | من يمكنه الانضمام عبر النطاق | stub | `py:kazsocial.modules.tenancy.services.domains:DomainService.set_join_policy` |
| `tenancy.domains.remove` | Remove domains | إزالة النطاقات | stub | `py:kazsocial.modules.tenancy.services.domains:DomainService.remove_domain` |
| `tenancy.domains.reverify` | Re-check verified domains | إعادة فحص النطاقات الموثّقة | stub | `py:kazsocial.modules.tenancy.services.domains:DomainService.reverify_all` |
| `tenancy.domains.verify` | Verify domain ownership | التحقق من ملكية النطاق | stub | `py:kazsocial.modules.tenancy.services.domains:DomainService.verify_domain` |
| `tenancy.flags.builtin` | Built-in feature switches | مفاتيح الميزات المدمجة | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_flags:BuiltinFeatureFlags` |
| `tenancy.flags.check` | Check a feature switch | فحص مفتاح ميزة | stub | `py:kazsocial.modules.tenancy.services.settings:SettingsService.feature_enabled` |
| `tenancy.flags.flagsmith` | Feature switches through Flagsmith | مفاتيح الميزات عبر Flagsmith | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_flags:FlagsmithFlags` |
| `tenancy.flags.growthbook` | Feature switches through GrowthBook | مفاتيح الميزات عبر GrowthBook | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_flags:GrowthBookFlags` |
| `tenancy.flags.launchdarkly` | Feature switches through LaunchDarkly | مفاتيح الميزات عبر LaunchDarkly | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_flags:LaunchDarklyFlags` |
| `tenancy.flags.openfeature` | Feature switches through OpenFeature | مفاتيح الميزات عبر OpenFeature | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_flags:OpenFeatureFlags` |
| `tenancy.flags.set` | Turn features on and off, with gradual roll-out | تشغيل الميزات وإيقافها مع إطلاق تدريجي | stub | `py:kazsocial.modules.tenancy.services.settings:SettingsService.set_feature` |
| `tenancy.flags.unleash` | Feature switches through Unleash | مفاتيح الميزات عبر Unleash | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_flags:UnleashFlags` |
| `tenancy.hosting.multi_tenant` | Many organisations in one database | عدة جهات في قاعدة بيانات واحدة | wired | `py:kazsocial.modules.tenancy.adapters.tenancy_postgres:PostgresTenantStore` |
| `tenancy.hosting.silo` | One database per organisation | قاعدة بيانات مستقلة لكل جهة | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_silo:SiloTenantStore` |
| `tenancy.hosting.single_tenant` | One organisation, self-hosted | جهة واحدة باستضافة ذاتية | stub | `py:kazsocial.modules.tenancy.adapters.tenancy_single:SingleTenantStore` |
| `tenancy.invitations.accept` | Accept an invitation | قبول دعوة | wired | `py:kazsocial.modules.tenancy.services.members:MemberService.accept_invitation` |
| `tenancy.invitations.bulk` | Invite many at once | دعوة عدة أشخاص معًا | stub | `py:kazsocial.modules.tenancy.services.members:MemberService.bulk_invite` |
| `tenancy.invitations.email` | Invite by email | الدعوة عبر البريد الإلكتروني | wired | `py:kazsocial.modules.tenancy.services.members:MemberService.invite_by_email` |
| `tenancy.invitations.link` | Invite by link | الدعوة عبر رابط | stub | `py:kazsocial.modules.tenancy.services.members:MemberService.create_invite_link` |
| `tenancy.invitations.resend` | Resend invitations | إعادة إرسال الدعوات | wired | `py:kazsocial.modules.tenancy.services.members:MemberService.resend_invitation` |
| `tenancy.invitations.revoke` | Revoke invitations | إلغاء الدعوات | wired | `py:kazsocial.modules.tenancy.services.members:MemberService.revoke_invitation` |
| `tenancy.join_requests.create` | Ask to join | طلب الانضمام | stub | `py:kazsocial.modules.tenancy.services.members:MemberService.request_to_join` |
| `tenancy.join_requests.decide` | Decide join requests | البتّ في طلبات الانضمام | stub | `py:kazsocial.modules.tenancy.services.members:MemberService.decide_join_request` |
| `tenancy.kind.company` | Companies | الشركات | stub | `py:kazsocial.modules.tenancy.ports:TenantKind.COMPANY` |
| `tenancy.kind.education` | Education | المؤسسات التعليمية | stub | `py:kazsocial.modules.tenancy.ports:TenantKind.EDUCATION` |
| `tenancy.kind.government` | Government bodies | الجهات الحكومية | stub | `py:kazsocial.modules.tenancy.ports:TenantKind.GOVERNMENT` |
| `tenancy.kind.individual` | Individuals | الأفراد | stub | `py:kazsocial.modules.tenancy.ports:TenantKind.INDIVIDUAL` |
| `tenancy.kind.non_profit` | Non-profit organisations | المنظمات غير الربحية | stub | `py:kazsocial.modules.tenancy.ports:TenantKind.NON_PROFIT` |
| `tenancy.member_kind.agency` | Agency partners | الوكالات الشريكة | stub | `py:kazsocial.modules.tenancy.ports:MemberKind.AGENCY_PARTNER` |
| `tenancy.member_kind.guest` | Guest members (outside reviewers) | أعضاء ضيوف (مراجعون من الخارج) | stub | `py:kazsocial.modules.tenancy.ports:MemberKind.GUEST` |
| `tenancy.members.change` | Change a member | تعديل عضو | wired | `py:kazsocial.modules.tenancy.services.members:MemberService.change_member` |
| `tenancy.members.offboard` | Offboard members and hand over their work | إنهاء عضوية الأعضاء وتسليم أعمالهم | wired | `py:kazsocial.modules.tenancy.services.members:MemberService.offboard` |
| `tenancy.members.org_unit` | Place members in units | إلحاق الأعضاء بالوحدات | stub | `py:kazsocial.modules.tenancy.services.members:MemberService.set_unit` |
| `tenancy.members.reactivate` | Reactivate members | إعادة تفعيل الأعضاء | wired | `py:kazsocial.modules.tenancy.services.members:MemberService.reactivate` |
| `tenancy.members.suspend` | Suspend members | تعليق الأعضاء | wired | `py:kazsocial.modules.tenancy.services.members:MemberService.suspend` |
| `tenancy.notices.read` | See your notice choices | عرض خيارات الإشعارات | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.notices` |
| `tenancy.notices.update` | Choose your notices | اختيار الإشعارات | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.update_notices` |
| `tenancy.org_unit_kinds` | Unit kinds: ministry, authority, department, team | أنواع الوحدات: وزارة وهيئة وإدارة وفريق | stub | `py:kazsocial.modules.tenancy.ports:OrgUnitKind` |
| `tenancy.org_units.create` | Add organisational units | إضافة وحدات تنظيمية | stub | `py:kazsocial.modules.tenancy.services.org:OrgService.add_unit` |
| `tenancy.org_units.delete` | Remove organisational units | إزالة الوحدات التنظيمية | stub | `py:kazsocial.modules.tenancy.services.org:OrgService.remove_unit` |
| `tenancy.org_units.import` | Import an organisation chart | استيراد الهيكل التنظيمي | stub | `py:kazsocial.modules.tenancy.services.org:OrgService.import_tree` |
| `tenancy.org_units.move` | Move units within the tree | نقل الوحدات داخل الهيكل | stub | `py:kazsocial.modules.tenancy.services.org:OrgService.move_unit` |
| `tenancy.org_units.tree` | Organisation tree (ministries, departments, teams) | الهيكل التنظيمي (وزارات وإدارات وفرق) | stub | `py:kazsocial.modules.tenancy.services.org:OrgService.tree` |
| `tenancy.org_units.update` | Rename organisational units | إعادة تسمية الوحدات التنظيمية | stub | `py:kazsocial.modules.tenancy.services.org:OrgService.update_unit` |
| `tenancy.preferences` | Member preferences | تفضيلات الأعضاء | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.update_preferences` |
| `tenancy.preferences.accessibility` | Text size, reduced motion and screen-reader hints | حجم النص وتقليل الحركة وتلميحات قارئ الشاشة | stub | `py:kazsocial.modules.tenancy.ports:MemberPreferences.text_scale` |
| `tenancy.preferences.calendar` | Calendar per member (Gregorian or Hijri) | التقويم لكل عضو (ميلادي أو هجري) | stub | `py:kazsocial.modules.tenancy.ports:MemberPreferences.calendar` |
| `tenancy.preferences.hour_cycle` | 12- or 24-hour clock per member | نظام ١٢ أو ٢٤ ساعة لكل عضو | stub | `py:kazsocial.modules.tenancy.ports:MemberPreferences.hour_cycle` |
| `tenancy.preferences.language` | Language per member | اللغة لكل عضو | stub | `py:kazsocial.modules.tenancy.ports:MemberPreferences.locale` |
| `tenancy.preferences.numerals` | Digits per member | نظام الأرقام لكل عضو | stub | `py:kazsocial.modules.tenancy.ports:MemberPreferences.numerals` |
| `tenancy.preferences.read` | See your preferences | عرض تفضيلاتك | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.preferences` |
| `tenancy.preferences.theme` | Theme per member | السمة لكل عضو | stub | `py:kazsocial.modules.tenancy.ports:MemberPreferences.theme` |
| `tenancy.preferences.time_zone` | Time zone per member | المنطقة الزمنية لكل عضو | stub | `py:kazsocial.modules.tenancy.ports:MemberPreferences.time_zone` |
| `tenancy.preferences.week_start` | First day of the week per member | أول أيام الأسبوع لكل عضو | stub | `py:kazsocial.modules.tenancy.ports:MemberPreferences.first_day_of_week` |
| `tenancy.resolve.host` | Organisation by its address (subdomain or own domain) | تحديد الجهة من عنوانها (نطاق فرعي أو نطاق خاص) | stub | `py:kazsocial.modules.tenancy.ports:TenantStore.resolve_host` |
| `tenancy.settings.export` | Export settings | تصدير الإعدادات | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.export_settings` |
| `tenancy.settings.import` | Import settings | استيراد الإعدادات | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.import_settings` |
| `tenancy.settings.read` | See the settings | عرض الإعدادات | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.tenant_settings` |
| `tenancy.settings.tenant` | Organisation settings | إعدادات الجهة | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.update_tenant_settings` |
| `tenancy.settings.workspace` | Workspace settings | إعدادات مساحة العمل | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.update_workspace_settings` |
| `tenancy.settings.workspace.read` | See the settings of a workspace | عرض إعدادات مساحة العمل | wired | `py:kazsocial.modules.tenancy.services.settings:SettingsService.workspace_settings` |
| `tenancy.store.members` | Members and invitations in Postgres | الأعضاء والدعوات في Postgres | wired | `py:kazsocial.modules.tenancy.adapters.tenancy_postgres:PostgresMemberStore` |
| `tenancy.store.org` | Organisation tree and workspaces in Postgres | الهيكل التنظيمي ومساحات العمل في Postgres | wired | `py:kazsocial.modules.tenancy.adapters.tenancy_postgres:PostgresOrgStore` |
| `tenancy.store.settings` | Settings and preferences in Postgres | الإعدادات والتفضيلات في Postgres | wired | `py:kazsocial.modules.tenancy.adapters.tenancy_postgres:PostgresSettingsStore` |
| `tenancy.table.feature_flags` | Table: feature switches | جدول: مفاتيح الميزات | stub | `table:feature_flags` |
| `tenancy.table.invitations` | Table: invitations and join requests | جدول: الدعوات وطلبات الانضمام | stub | `table:invitations` |
| `tenancy.table.member_preferences` | Table: member preferences | جدول: تفضيلات الأعضاء | stub | `table:member_preferences` |
| `tenancy.table.member_roles` | Table: role grants (members, service accounts, keys, groups) at a scope | جدول: منح الأدوار (للأعضاء وحسابات الخدمة والمفاتيح والمجموعات) على نطاق | stub | `table:member_roles` |
| `tenancy.table.members` | Table: members | جدول: الأعضاء | stub | `table:members` |
| `tenancy.table.org_units` | Table: organisation units | جدول: الوحدات التنظيمية | stub | `table:org_units` |
| `tenancy.table.role_permissions` | Table: permissions of each role | جدول: صلاحيات كل دور | stub | `table:role_permissions` |
| `tenancy.table.roles` | Table: built-in and custom roles | جدول: الأدوار المدمجة والمخصّصة | stub | `table:roles` |
| `tenancy.table.tenant_domains` | Table: verified email domains | جدول: نطاقات البريد الموثّقة | stub | `table:tenant_domains` |
| `tenancy.table.tenant_settings` | Table: organisation settings | جدول: إعدادات الجهة | stub | `table:tenant_settings` |
| `tenancy.table.tenants` | Table: organisations | جدول: الجهات | stub | `table:tenants` |
| `tenancy.table.workspace_settings` | Table: workspace settings | جدول: إعدادات مساحات العمل | stub | `table:workspace_settings` |
| `tenancy.table.workspaces` | Table: workspaces | جدول: مساحات العمل | stub | `table:workspaces` |
| `tenancy.tenant.branding` | Logo and colours | الشعار والألوان | stub | `py:kazsocial.modules.tenancy.services.tenants:TenantService.set_branding` |
| `tenancy.tenant.cancel_deletion` | Cancel a scheduled deletion | إلغاء حذف مجدول | wired | `py:kazsocial.modules.tenancy.services.tenants:TenantService.cancel_deletion` |
| `tenancy.tenant.data_region` | Data residency region | منطقة حفظ البيانات | stub | `py:kazsocial.modules.tenancy.services.tenants:TenantService.set_data_region` |
| `tenancy.tenant.delete` | Delete an organisation under retention | حذف جهة وفق قواعد الاحتفاظ | wired | `py:kazsocial.modules.tenancy.services.tenants:TenantService.schedule_deletion` |
| `tenancy.tenant.export` | Export all of an organisation's data | تصدير جميع بيانات الجهة | stub | `py:kazsocial.modules.tenancy.services.tenants:TenantService.export_all` |
| `tenancy.tenant.kind_defaults` | Defaults by kind of organisation | إعدادات افتراضية حسب نوع الجهة | stub | `py:kazsocial.modules.tenancy.services.tenants:TenantService.apply_kind_defaults` |
| `tenancy.tenant.profile` | Organisation profile in both languages | ملف الجهة باللغتين | wired | `py:kazsocial.modules.tenancy.services.tenants:TenantService.update_profile` |
| `tenancy.tenant.provision` | Create an organisation | إنشاء جهة | wired | `py:kazsocial.modules.tenancy.services.tenants:TenantService.provision` |
| `tenancy.tenant.purge` | Purge a deleted organisation | الإزالة النهائية لبيانات جهة محذوفة | wired | `py:kazsocial.modules.tenancy.services.tenants:TenantService.purge_due` |
| `tenancy.tenant.resume` | Resume an organisation | استئناف جهة | wired | `py:kazsocial.modules.tenancy.services.tenants:TenantService.resume` |
| `tenancy.tenant.suspend` | Suspend an organisation | تعليق جهة | wired | `py:kazsocial.modules.tenancy.services.tenants:TenantService.suspend` |
| `tenancy.tenant.transfer_ownership` | Transfer ownership | نقل الملكية | wired | `py:kazsocial.modules.tenancy.services.tenants:TenantService.transfer_ownership` |
| `tenancy.tenant.trial` | Trials | الفترات التجريبية | stub | `py:kazsocial.modules.tenancy.services.tenants:TenantService.convert_trial` |
| `tenancy.workspaces.archive` | Archive workspaces | أرشفة مساحات العمل | wired | `py:kazsocial.modules.tenancy.services.org:OrgService.archive_workspace` |
| `tenancy.workspaces.clone` | Workspace templates | قوالب مساحات العمل | stub | `py:kazsocial.modules.tenancy.services.org:OrgService.clone_workspace` |
| `tenancy.workspaces.contents` | What a workspace holds | محتويات مساحة العمل | wired | `py:kazsocial.modules.tenancy.services.org:OrgService.workspace_contents` |
| `tenancy.workspaces.create` | Create workspaces | إنشاء مساحات العمل | wired | `py:kazsocial.modules.tenancy.services.org:OrgService.create_workspace` |
| `tenancy.workspaces.delete` | Delete workspaces | حذف مساحات العمل | wired | `py:kazsocial.modules.tenancy.services.org:OrgService.delete_workspace` |
| `tenancy.workspaces.list` | List workspaces | قائمة مساحات العمل | wired | `py:kazsocial.modules.tenancy.services.org:OrgService.list_workspaces` |
| `tenancy.workspaces.restore` | Restore archived workspaces | استعادة مساحات العمل المؤرشفة | wired | `py:kazsocial.modules.tenancy.services.org:OrgService.restore_workspace` |
| `tenancy.workspaces.update` | Change a workspace | تغيير مساحة عمل | wired | `py:kazsocial.modules.tenancy.services.org:OrgService.update_workspace` |
| `tenancy.workspaces.version` | Workspace versions for changes | إصدار مساحة العمل للتغيير | wired | `py:kazsocial.modules.tenancy.services.org:OrgService.workspace_version` |

## identity

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `identity.access.require` | Refuse without a right | الرفض دون صلاحية | wired | `py:kazsocial.modules.identity.services.access:AuthzService.require` |
| `identity.access.roles.revoke` | Take a role back | سحب دور | wired | `py:kazsocial.modules.identity.services.access:AuthzService.revoke_role` |
| `identity.account.delete` | Delete your own account | حذف حسابك | stub | `py:kazsocial.modules.identity.services.accounts:AccountService.delete_my_account` |
| `identity.account.email` | Change your email address | تغيير البريد الإلكتروني | stub | `py:kazsocial.modules.identity.services.accounts:AccountService.change_email` |
| `identity.account.export` | Export your own data | تصدير بياناتك | stub | `py:kazsocial.modules.identity.services.accounts:AccountService.export_my_data` |
| `identity.account.linked_identities` | Linked sign-ins | حسابات الدخول المرتبطة | stub | `py:kazsocial.modules.identity.services.accounts:AccountService.linked_identities` |
| `identity.account.organisations` | Your organisations | الجهات التي تنتمي إليها | wired | `py:kazsocial.modules.identity.services.accounts:AccountService.organisations` |
| `identity.account.passkeys` | Manage your passkeys | إدارة مفاتيح المرور | stub | `py:kazsocial.modules.identity.services.accounts:AccountService.add_passkey` |
| `identity.account.password` | Change your password | تغيير كلمة المرور | wired | `py:kazsocial.modules.identity.services.accounts:AccountService.change_password` |
| `identity.account.profile` | Edit your own profile | تعديل ملفك الشخصي | wired | `py:kazsocial.modules.identity.services.accounts:AccountService.update_profile` |
| `identity.account.recovery_codes` | Make new recovery codes | إنشاء رموز استرداد جديدة | wired | `py:kazsocial.modules.identity.services.accounts:AccountService.new_recovery_codes` |
| `identity.account.totp` | Add an authenticator app | إضافة تطبيق مصادقة | wired | `py:kazsocial.modules.identity.services.accounts:AccountService.enrol_totp` |
| `identity.account.totp.confirm` | Confirm an authenticator app | تأكيد تطبيق المصادقة | wired | `py:kazsocial.modules.identity.services.accounts:AccountService.confirm_totp` |
| `identity.account.totp.remove` | Turn the second step off | إيقاف خطوة التحقق الثانية | wired | `py:kazsocial.modules.identity.services.accounts:AccountService.remove_totp` |
| `identity.account.totp.status` | Whether the second step is on | هل الخطوة الثانية مفعلة | wired | `py:kazsocial.modules.identity.services.accounts:AccountService.second_step_on` |
| `identity.account.view` | See your own profile | عرض ملفك الشخصي | wired | `py:kazsocial.modules.identity.services.accounts:AccountService.profile` |
| `identity.api_keys` | API keys with scopes | مفاتيح الواجهة البرمجية مع النطاقات | wired | `py:kazsocial.modules.identity.services.machine:MachineAccessService.create_api_key` |
| `identity.api_keys.change` | Change an API key | تعديل مفتاح واجهة برمجية | wired | `py:kazsocial.modules.identity.services.machine:MachineAccessService.change_api_key` |
| `identity.api_keys.expiry` | API key expiry | انتهاء صلاحية مفاتيح الواجهة البرمجية | stub | `py:kazsocial.modules.identity.services.machine:MachineAccessService.expire_due_keys` |
| `identity.api_keys.list` | List API keys | قائمة مفاتيح الواجهة البرمجية | wired | `py:kazsocial.modules.identity.services.machine:MachineAccessService.list_api_keys` |
| `identity.api_keys.personal` | Personal API keys | مفاتيح واجهة برمجية شخصية | wired | `py:kazsocial.modules.identity.services.machine:MachineAccessService.create_personal_key` |
| `identity.api_keys.revoke` | Revoke API keys | إلغاء مفاتيح الواجهة البرمجية | wired | `py:kazsocial.modules.identity.services.machine:MachineAccessService.revoke_api_key` |
| `identity.api_keys.rotate` | Rotate API keys | تدوير مفاتيح الواجهة البرمجية | wired | `py:kazsocial.modules.identity.services.machine:MachineAccessService.rotate_api_key` |
| `identity.break_glass` | Emergency (break-glass) access, audited | الوصول الطارئ مع التدقيق | stub | `py:kazsocial.modules.identity.services.admin_access:AdminAccessService.open_break_glass` |
| `identity.break_glass.setup` | Prepare emergency access | تهيئة الوصول الطارئ | stub | `py:kazsocial.modules.identity.services.admin_access:AdminAccessService.prepare_break_glass` |
| `identity.code.email` | One-time codes by email | رموز لمرة واحدة عبر البريد | stub | `py:kazsocial.modules.identity.ports:CodeDelivery.EMAIL` |
| `identity.code.sms` | One-time codes by SMS | رموز لمرة واحدة عبر الرسائل النصية | stub | `py:kazsocial.modules.identity.ports:CodeDelivery.SMS` |
| `identity.code.voice` | One-time codes by voice call | رموز لمرة واحدة عبر مكالمة صوتية | stub | `py:kazsocial.modules.identity.ports:CodeDelivery.VOICE` |
| `identity.code.whatsapp` | One-time codes by a chat app | رموز لمرة واحدة عبر تطبيق محادثة | stub | `py:kazsocial.modules.identity.ports:CodeDelivery.WHATSAPP` |
| `identity.devices` | Device management | إدارة الأجهزة | stub | `py:kazsocial.modules.identity.services.sessions:SessionService.devices` |
| `identity.directory.entra_graph` | Microsoft Entra directory sync | مزامنة دليل مايكروسوفت إنترا | stub | `py:kazsocial.modules.identity.adapters.directory_entra:EntraDirectory` |
| `identity.directory.google` | Google Workspace directory sync | مزامنة دليل جوجل ورك سبيس | stub | `py:kazsocial.modules.identity.adapters.directory_google:GoogleDirectory` |
| `identity.directory.sync` | Directory sync | مزامنة الدليل | stub | `py:kazsocial.modules.identity.services.sso:SsoService.sync_directory` |
| `identity.email_verification` | Email verification | التحقق من البريد الإلكتروني | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.verify_email` |
| `identity.home_realm_discovery` | Find the sign-in method from the email address | تحديد طريقة الدخول من البريد الإلكتروني | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.discover` |
| `identity.human_check.altcha` | Human check (ALTCHA, self-hosted) | التحقق البشري (ALTCHA باستضافة ذاتية) | stub | `py:kazsocial.modules.identity.adapters.human_altcha:AltchaHumanCheck` |
| `identity.human_check.hcaptcha` | Human check (hCaptcha) | التحقق البشري (hCaptcha) | stub | `py:kazsocial.modules.identity.adapters.human_hcaptcha:HCaptchaHumanCheck` |
| `identity.human_check.recaptcha` | Human check (reCAPTCHA) | التحقق البشري (reCAPTCHA) | stub | `py:kazsocial.modules.identity.adapters.human_recaptcha:RecaptchaHumanCheck` |
| `identity.human_check.turnstile` | Human check (Cloudflare Turnstile) | التحقق البشري (Cloudflare Turnstile) | stub | `py:kazsocial.modules.identity.adapters.human_turnstile:TurnstileHumanCheck` |
| `identity.impersonation` | Act as a member with their consent, audited | التصرّف بصفة عضو بموافقته مع التدقيق | stub | `py:kazsocial.modules.identity.services.admin_access:AdminAccessService.impersonate` |
| `identity.ldap.active_directory` | Active Directory | أكتيف دايركتوري | stub | `py:kazsocial.modules.identity.adapters.active_directory:ActiveDirectory` |
| `identity.ldap.generic` | LDAP directory | دليل LDAP | stub | `py:kazsocial.modules.identity.adapters.ldap:LdapDirectory` |
| `identity.lockout` | Lockout after repeated failures | القفل بعد محاولات فاشلة متكررة | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.check_lockout` |
| `identity.magic_link` | Sign in with an emailed link | الدخول برابط عبر البريد | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.send_magic_link` |
| `identity.mail.smtp` | Account mail over SMTP with TLS | بريد الحساب عبر SMTP مع TLS | wired | `py:kazsocial.modules.identity.adapters.mail_smtp:SmtpMail` |
| `identity.mfa.challenge` | Two-step sign-in | التحقق بخطوتين | wired | `py:kazsocial.modules.identity.services.sign_in:SignInService.second_factor` |
| `identity.mfa.phishing_resistant` | Phishing-resistant factors only | عوامل مقاومة للتصيّد فقط | stub | `py:kazsocial.modules.identity.ports:MfaPolicy.phishing_resistant_only` |
| `identity.mfa.recovery_codes` | Recovery codes | رموز الاسترداد | wired | `py:kazsocial.modules.identity.adapters.recovery_codes:BuiltinRecoveryCodes` |
| `identity.mfa.remember_device` | Remember trusted devices | تذكّر الأجهزة الموثوقة | stub | `py:kazsocial.modules.identity.ports:MfaPolicy.remember_device_days` |
| `identity.mfa.step_up` | Step-up before sensitive actions | تأكيد إضافي قبل الإجراءات الحساسة | stub | `py:kazsocial.modules.identity.services.sessions:SessionService.step_up` |
| `identity.mfa.totp` | Authenticator app codes (TOTP) | رموز تطبيق المصادقة (TOTP) | wired | `py:kazsocial.modules.identity.adapters.totp:BuiltinTotp` |
| `identity.national.ae_uae_pass` | UAE PASS | الهوية الرقمية الإماراتية (UAE PASS) | stub | `py:kazsocial.modules.identity.adapters.national_ae_uae_pass:UaePass` |
| `identity.national.bh_ekey` | Bahrain eKey | المفتاح الإلكتروني (البحرين) | stub | `py:kazsocial.modules.identity.adapters.national_bh_ekey:BahrainEKey` |
| `identity.national.eu_eidas` | EU eIDAS and EUDI Wallet | الهوية الأوروبية eIDAS ومحفظة الهوية الرقمية | stub | `py:kazsocial.modules.identity.adapters.national_eu_eidas:EidasIdentity` |
| `identity.national.kw_mobile_id` | Kuwait Mobile ID | الهوية المدنية عبر الجوال (الكويت) | stub | `py:kazsocial.modules.identity.adapters.national_kw_mobile_id:KuwaitMobileId` |
| `identity.national.om_eid` | Oman eID | الهوية الإلكترونية (سلطنة عُمان) | stub | `py:kazsocial.modules.identity.adapters.national_om_eid:OmanEid` |
| `identity.national.qa_nas` | Qatar national authentication | نظام التوثيق الوطني (قطر) | stub | `py:kazsocial.modules.identity.adapters.national_qa_nas:QatarNationalAuth` |
| `identity.national.sa_nafath` | Nafath (Saudi Arabia) | نفاذ (المملكة العربية السعودية) | stub | `py:kazsocial.modules.identity.adapters.national_sa_nafath:Nafath` |
| `identity.national.sg_singpass` | Singpass (Singapore) | سينغباس (سنغافورة) | stub | `py:kazsocial.modules.identity.adapters.national_sg_singpass:Singpass` |
| `identity.national.uk_one_login` | GOV.UK One Login | الدخول الموحّد للحكومة البريطانية (GOV.UK One Login) | stub | `py:kazsocial.modules.identity.adapters.national_uk_one_login:GovUkOneLogin` |
| `identity.national.us_login_gov` | Login.gov (United States) | Login.gov (الولايات المتحدة) | stub | `py:kazsocial.modules.identity.adapters.national_us_login_gov:LoginGov` |
| `identity.network.surfaces` | Allowlists for web, API, SCIM and chat webhooks | قوائم مسموحة للويب والواجهة البرمجية وSCIM وخطافات المحادثة | stub | `py:kazsocial.modules.identity.ports:NetworkSurface` |
| `identity.new_device_alert` | New-device sign-in alerts | تنبيهات الدخول من جهاز جديد | stub | `py:kazsocial.modules.identity.services.sessions:SessionService.alert_new_device` |
| `identity.oauth.apps` | Register third-party apps | تسجيل التطبيقات الخارجية | stub | `py:kazsocial.modules.identity.services.oauth_apps:OAuthAppService.register_app` |
| `identity.oauth.consent` | Member consent to apps | موافقة الأعضاء على التطبيقات | stub | `py:kazsocial.modules.identity.services.oauth_apps:OAuthAppService.consent` |
| `identity.oauth.device` | Device sign-in for the command line | تسجيل دخول الأجهزة لسطر الأوامر | stub | `py:kazsocial.modules.identity.services.oauth_apps:OAuthAppService.approve_device` |
| `identity.oauth.dynamic_registration` | Dynamic app registration | التسجيل التلقائي للتطبيقات | stub | `py:kazsocial.modules.identity.services.oauth_apps:OAuthAppService.allow_dynamic_registration` |
| `identity.oauth.grants` | Take back an app's access | سحب صلاحية تطبيق | stub | `py:kazsocial.modules.identity.services.oauth_apps:OAuthAppService.revoke_app_access` |
| `identity.oauth.pkce` | PKCE required for every app | اشتراط PKCE لكل تطبيق | stub | `py:kazsocial.modules.identity.ports:OAuthClient.pkce_required` |
| `identity.oauth.server` | OAuth 2.0 server for third-party apps | خادم OAuth 2.0 للتطبيقات الخارجية | stub | `py:kazsocial.modules.identity.adapters.oauth_server:BuiltinOAuthServer` |
| `identity.oidc.auth0` | Auth0 | أوث زيرو | stub | `py:kazsocial.modules.identity.adapters.oidc_auth0:Auth0Oidc` |
| `identity.oidc.authentik` | authentik | أوثنتيك | stub | `py:kazsocial.modules.identity.adapters.oidc_authentik:AuthentikOidc` |
| `identity.oidc.entra_id` | Microsoft Entra ID | مايكروسوفت إنترا آي دي | stub | `py:kazsocial.modules.identity.adapters.oidc_entra_id:EntraIdOidc` |
| `identity.oidc.generic` | OpenID Connect (any provider) | OpenID Connect (أي مزوّد) | stub | `py:kazsocial.modules.identity.adapters.oidc_generic:GenericOidc` |
| `identity.oidc.google_workspace` | Google Workspace | جوجل ورك سبيس | stub | `py:kazsocial.modules.identity.adapters.oidc_google:GoogleWorkspaceOidc` |
| `identity.oidc.jumpcloud` | JumpCloud | جمب كلاود | stub | `py:kazsocial.modules.identity.adapters.oidc_jumpcloud:JumpCloudOidc` |
| `identity.oidc.keycloak` | Keycloak | كيكلوك | stub | `py:kazsocial.modules.identity.adapters.oidc_keycloak:KeycloakOidc` |
| `identity.oidc.okta` | Okta | أوكتا | stub | `py:kazsocial.modules.identity.adapters.oidc_okta:OktaOidc` |
| `identity.oidc.onelogin` | OneLogin | ون لوجين | stub | `py:kazsocial.modules.identity.adapters.oidc_onelogin:OneLoginOidc` |
| `identity.oidc.ping` | Ping Identity | بينغ آيدنتيتي | stub | `py:kazsocial.modules.identity.adapters.oidc_ping:PingOidc` |
| `identity.oidc.zitadel` | ZITADEL | زيتادل | stub | `py:kazsocial.modules.identity.adapters.oidc_zitadel:ZitadelOidc` |
| `identity.passkeys` | Passkeys and security keys | مفاتيح المرور ومفاتيح الأمان | stub | `py:kazsocial.modules.identity.adapters.passkeys:WebAuthnPasskeys` |
| `identity.password.argon2` | Passwords hashed with Argon2id | كلمات مرور محفوظة بتجزئة Argon2id | stub | `py:kazsocial.modules.identity.adapters.password_argon2:Argon2Passwords` |
| `identity.password.breach.hibp` | Breached-password check (Have I Been Pwned) | فحص كلمات المرور المسرّبة (Have I Been Pwned) | stub | `py:kazsocial.modules.identity.adapters.breach_hibp:HibpBreachCheck` |
| `identity.password.breach.offline` | Breached-password check (offline list) | فحص كلمات المرور المسرّبة (قائمة محلية) | stub | `py:kazsocial.modules.identity.adapters.breach_offline:OfflineBreachList` |
| `identity.password.expiry` | Password expiry | انتهاء صلاحية كلمة المرور | stub | `py:kazsocial.modules.identity.ports:PasswordPolicy.max_age_days` |
| `identity.password.history` | No reuse of recent passwords | منع إعادة استخدام كلمات المرور الأخيرة | stub | `py:kazsocial.modules.identity.ports:PasswordPolicy.history` |
| `identity.password.length` | Minimum password length | الحد الأدنى لطول كلمة المرور | stub | `py:kazsocial.modules.identity.ports:PasswordPolicy.min_length` |
| `identity.password.pbkdf2` | Passwords hashed with PBKDF2 (FIPS) | كلمات مرور محفوظة بتجزئة PBKDF2 (FIPS) | wired | `py:kazsocial.modules.identity.adapters.password_pbkdf2:Pbkdf2Passwords` |
| `identity.password_reset` | Password reset | إعادة تعيين كلمة المرور | wired | `py:kazsocial.modules.identity.services.sign_in:SignInService.forgot_password` |
| `identity.password_reset.complete` | Set a password from a reset link | ضبط كلمة المرور من رابط الاستعادة | wired | `py:kazsocial.modules.identity.services.sign_in:SignInService.reset_password` |
| `identity.policy.ip_allowlist` | IP allowlists | قوائم عناوين IP المسموحة | stub | `py:kazsocial.modules.identity.services.policies:AccessPolicyService.save_ip_allowlist` |
| `identity.policy.methods` | Allowed sign-in methods | طرق الدخول المسموحة | stub | `py:kazsocial.modules.identity.services.policies:AccessPolicyService.set_allowed_methods` |
| `identity.policy.mfa` | Two-step sign-in policy | سياسة التحقق بخطوتين | wired | `py:kazsocial.modules.identity.services.policies:AccessPolicyService.set_mfa_policy` |
| `identity.policy.network_check` | Network check on every request | فحص الشبكة في كل طلب | stub | `py:kazsocial.modules.identity.services.policies:AccessPolicyService.check_network` |
| `identity.policy.password` | Password policy | سياسة كلمات المرور | stub | `py:kazsocial.modules.identity.services.policies:AccessPolicyService.set_password_policy` |
| `identity.policy.self_sign_up` | Self sign-up into an organisation | التسجيل الذاتي في الجهة | stub | `py:kazsocial.modules.identity.services.policies:AccessPolicyService.set_self_sign_up` |
| `identity.policy.session` | Session timeout policy | سياسة مهلة الجلسات | stub | `py:kazsocial.modules.identity.services.policies:AccessPolicyService.set_session_policy` |
| `identity.saml.adfs` | Active Directory Federation Services | خدمات اتحاد Active Directory | stub | `py:kazsocial.modules.identity.adapters.saml_adfs:AdfsSaml` |
| `identity.saml.generic` | SAML 2.0 (any provider) | SAML 2.0 (أي مزوّد) | stub | `py:kazsocial.modules.identity.adapters.saml_generic:Saml2` |
| `identity.saml.shibboleth` | Shibboleth and research federations | شيبوليث واتحادات البحث العلمي | stub | `py:kazsocial.modules.identity.adapters.saml_shibboleth:ShibbolethSaml` |
| `identity.scim` | SCIM 2.0 provisioning | تزويد المستخدمين عبر SCIM 2.0 | stub | `py:kazsocial.modules.identity.adapters.scim:Scim2Provisioning` |
| `identity.scim.tokens` | SCIM tokens | رموز SCIM | stub | `py:kazsocial.modules.identity.services.sso:SsoService.issue_scim_token` |
| `identity.service_accounts` | Service accounts | حسابات الخدمة | stub | `py:kazsocial.modules.identity.services.machine:MachineAccessService.create_service_account` |
| `identity.service_accounts.disable` | Disable service accounts | تعطيل حسابات الخدمة | stub | `py:kazsocial.modules.identity.services.machine:MachineAccessService.disable_service_account` |
| `identity.session.absolute_timeout` | Absolute session timeout | المهلة القصوى للجلسة | stub | `py:kazsocial.modules.identity.ports:SessionPolicy.absolute_hours` |
| `identity.session.idle_timeout` | Idle session timeout | مهلة الجلسة عند الخمول | stub | `py:kazsocial.modules.identity.ports:SessionPolicy.idle_minutes` |
| `identity.session.ip_binding` | Sessions bound to their network | ربط الجلسات بشبكتها | stub | `py:kazsocial.modules.identity.ports:SessionPolicy.bind_to_ip` |
| `identity.session.limit` | Session limit per person | حد الجلسات لكل شخص | stub | `py:kazsocial.modules.identity.ports:SessionPolicy.max_sessions` |
| `identity.sessions.list` | See your sessions | عرض جلساتك | wired | `py:kazsocial.modules.identity.services.sessions:SessionService.my_sessions` |
| `identity.sessions.postgres` | Sessions in Postgres | الجلسات في Postgres | wired | `py:kazsocial.modules.identity.adapters.sessions_postgres:PostgresSessionStore` |
| `identity.sessions.redis` | Sessions in Redis | الجلسات في Redis | stub | `py:kazsocial.modules.identity.adapters.sessions_redis:RedisSessionStore` |
| `identity.sessions.revoke` | End a session | إنهاء جلسة | wired | `py:kazsocial.modules.identity.services.sessions:SessionService.revoke_session` |
| `identity.sessions.revoke_all` | Sign a member out everywhere | إخراج عضو من جميع الجلسات | stub | `py:kazsocial.modules.identity.services.sessions:SessionService.revoke_member_sessions` |
| `identity.sessions.revoke_others` | Sign out everywhere else | الخروج من كل مكان آخر | wired | `py:kazsocial.modules.identity.services.sessions:SessionService.revoke_other_sessions` |
| `identity.sessions.timeout` | Idle and absolute session timeouts | مهلة الخمول والمهلة القصوى للجلسات | stub | `py:kazsocial.modules.identity.services.sessions:SessionService.enforce_policy` |
| `identity.sign_in.code` | Sign in with a one-time code | الدخول برمز لمرة واحدة | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.send_sign_in_code` |
| `identity.sign_in.directory` | Sign in with a directory account | الدخول بحساب الدليل | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.sign_in_directory` |
| `identity.sign_in.federated` | Sign in through an identity provider | الدخول عبر مزوّد هوية | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.begin_federated` |
| `identity.sign_in.passkey` | Passwordless sign-in with passkeys | الدخول دون كلمة مرور بمفاتيح المرور | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.sign_in_passkey` |
| `identity.sign_in.password` | Sign in with a password | الدخول بكلمة المرور | wired | `py:kazsocial.modules.identity.services.sign_in:SignInService.sign_in_password` |
| `identity.sign_in.push_approval` | Sign in by approving in an identity app | الدخول بالموافقة في تطبيق الهوية | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.poll_federated` |
| `identity.sign_in_events` | Sign-in events | أحداث تسجيل الدخول | stub | `py:kazsocial.modules.identity.services.sessions:SessionService.sign_in_events` |
| `identity.sign_out` | Sign out | تسجيل الخروج | wired | `py:kazsocial.modules.identity.services.sign_in:SignInService.sign_out` |
| `identity.sign_out.federated` | Single logout with the identity provider | الخروج الموحّد مع مزوّد الهوية | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.handle_provider_logout` |
| `identity.sign_up` | Sign up | إنشاء حساب | stub | `py:kazsocial.modules.identity.services.sign_in:SignInService.sign_up` |
| `identity.social.apple` | Sign in with Apple | الدخول بحساب آبل | stub | `py:kazsocial.modules.identity.adapters.social_apple:AppleSignIn` |
| `identity.social.github` | Sign in with GitHub | الدخول بحساب جت هب | stub | `py:kazsocial.modules.identity.adapters.social_github:GitHubSignIn` |
| `identity.social.google` | Sign in with Google | الدخول بحساب جوجل | stub | `py:kazsocial.modules.identity.adapters.social_google:GoogleSignIn` |
| `identity.social.linkedin` | Sign in with LinkedIn | الدخول بحساب لينكدإن | stub | `py:kazsocial.modules.identity.adapters.social_linkedin:LinkedInSignIn` |
| `identity.social.microsoft` | Sign in with Microsoft | الدخول بحساب مايكروسوفت | stub | `py:kazsocial.modules.identity.adapters.social_microsoft:MicrosoftAccountSignIn` |
| `identity.social.x` | Sign in with a public network | الدخول بحساب شبكة عامة | stub | `py:kazsocial.modules.identity.adapters.social_x:XSignIn` |
| `identity.sso.connections` | Single sign-on connections | اتصالات الدخول الموحّد | stub | `py:kazsocial.modules.identity.services.sso:SsoService.add_connection` |
| `identity.sso.enforcement` | Require single sign-on | فرض الدخول الموحّد | stub | `py:kazsocial.modules.identity.services.policies:AccessPolicyService.enforce_sso` |
| `identity.sso.group_mapping` | Directory groups to roles | ربط مجموعات الدليل بالأدوار | stub | `py:kazsocial.modules.identity.services.sso:SsoService.map_groups` |
| `identity.sso.jit` | Member created at first sign-in | إنشاء العضو عند أول دخول | stub | `py:kazsocial.modules.identity.services.sso:SsoService.provision_just_in_time` |
| `identity.sso.key_rotation` | Provider key rotation | تدوير مفاتيح المزوّد | stub | `py:kazsocial.modules.identity.services.sso:SsoService.rotate_provider_keys` |
| `identity.sso.metadata` | Service provider metadata | البيانات الوصفية لمزوّد الخدمة | stub | `py:kazsocial.modules.identity.services.sso:SsoService.provider_metadata` |
| `identity.sso.test` | Test a sign-in connection | اختبار اتصال الدخول | stub | `py:kazsocial.modules.identity.services.sso:SsoService.test_connection` |
| `identity.store.access_policies` | Sign-in policies and SSO connections in Postgres | سياسات الدخول واتصالات الدخول الموحّد في Postgres | wired | `py:kazsocial.modules.identity.adapters.policies_postgres:PostgresAccessPolicies` |
| `identity.store.machine_access` | API keys and service accounts in Postgres | مفاتيح الواجهة البرمجية وحسابات الخدمة في Postgres | wired | `py:kazsocial.modules.identity.adapters.machine_postgres:PostgresMachineAccess` |
| `identity.store.users` | Users and linked identities in Postgres | المستخدمون والهويات المرتبطة في Postgres | wired | `py:kazsocial.modules.identity.adapters.users_postgres:PostgresUserStore` |
| `identity.table.api_keys` | Table: API keys | جدول: مفاتيح الواجهة البرمجية | stub | `table:api_keys` |
| `identity.table.ip_allowlists` | Table: IP allowlists | جدول: قوائم العناوين المسموحة | stub | `table:ip_allowlists` |
| `identity.table.mfa_policies` | Table: two-step sign-in policies | جدول: سياسات التحقق بخطوتين | stub | `table:mfa_policies` |
| `identity.table.oauth_clients` | Table: third-party apps | جدول: التطبيقات الخارجية | stub | `table:oauth_clients` |
| `identity.table.oauth_grants` | Table: apps' authorisations | جدول: تفويضات التطبيقات | stub | `table:oauth_grants` |
| `identity.table.scim_tokens` | Table: SCIM tokens | جدول: رموز SCIM | stub | `table:scim_tokens` |
| `identity.table.service_accounts` | Table: service accounts | جدول: حسابات الخدمة | stub | `table:service_accounts` |
| `identity.table.sso_connections` | Table: SSO and directory connections | جدول: اتصالات الدخول الموحّد والأدلة | stub | `table:sso_connections` |
| `identity.table.user_credentials` | Table: credentials (hashes and digests only) | جدول: بيانات الاعتماد (تجزئات وملخّصات فقط) | stub | `table:user_credentials` |
| `identity.table.user_identities` | Table: linked provider identities | جدول: هويات المزوّدين المرتبطة | stub | `table:user_identities` |
| `identity.table.user_sessions` | Table: sessions and devices | جدول: الجلسات والأجهزة | stub | `table:user_sessions` |
| `identity.table.users` | Table: users (global) | جدول: المستخدمون (عامة) | stub | `table:users` |
| `identity.table.workload_identities` | Table: workload identities | جدول: هويات أعباء العمل | stub | `table:workload_identities` |
| `identity.tenant_switch` | Switch between organisations | التنقّل بين الجهات | wired | `py:kazsocial.modules.identity.services.sign_in:SignInService.switch_organisation` |
| `identity.tokens.builtin` | One-time tokens and codes | الرموز والأكواد لمرة واحدة | wired | `py:kazsocial.modules.identity.adapters.tokens:BuiltinOneTimeTokens` |
| `identity.workload_identity` | Workload identity, with no stored keys | هوية أعباء العمل دون مفاتيح مخزّنة | stub | `py:kazsocial.modules.identity.services.machine:MachineAccessService.add_workload_identity` |

## agent

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `agent.citations` | Internal citations | الاستشهادات الداخلية | wired | `py:kazsocial.modules.agent.services.grounding:GroundingChecker.cite` |
| `agent.context.budget` | Context budget | ميزانية السياق | wired | `py:kazsocial.modules.agent.services.context_window:ContextWindow.budget` |
| `agent.context.build` | Context building | بناء السياق | wired | `py:kazsocial.modules.agent.services.context_window:ContextWindow.build` |
| `agent.context.cost` | The cost of a turn | تكلفة الجولة | wired | `py:kazsocial.modules.agent.services.context_window:ContextWindow.cost` |
| `agent.context.fit` | Whether a turn fits the window | هل تتسع الجولة في النافذة | wired | `py:kazsocial.modules.agent.services.context_window:ContextWindow.fit` |
| `agent.context.summarise` | Summary of what no longer fits | تلخيص ما لم يعد يتسع | wired | `py:kazsocial.modules.agent.services.context_window:ContextWindow.summarise_overflow` |
| `agent.context.trim` | Context trimming by priority | تقليص السياق حسب الأولوية | wired | `py:kazsocial.modules.agent.services.context_window:ContextWindow.trim` |
| `agent.data.prompt_versions` | Prompt versions | إصدارات التعليمات | stub | `table:prompt_versions` |
| `agent.data.prompts` | Prompt templates | قوالب التعليمات | stub | `table:prompts` |
| `agent.data.runs` | Agent runs | سجل تشغيل الوكيل | stub | `table:agent_runs` |
| `agent.data.steps` | Agent steps | خطوات الوكيل | stub | `table:agent_steps` |
| `agent.data.tool_calls` | Tool calls | استدعاءات الأدوات | stub | `table:tool_calls` |
| `agent.dialect.camel_tools` | CAMeL Tools dialect identification | تحديد اللهجة بأدوات CAMeL | stub | `py:kazsocial.modules.agent.adapters.dialect:CamelToolsDialect` |
| `agent.dialect.gulf_lexicon` | Gulf dialect lexicon | معجم اللهجات الخليجية | stub | `py:kazsocial.modules.agent.adapters.dialect:GulfLexiconDialect` |
| `agent.dialect.model` | Dialect by a model | تحديد اللهجة بنموذج | wired | `py:kazsocial.modules.agent.adapters.dialect:ModelDialect` |
| `agent.dialect.read` | Arabic dialect reading | قراءة اللهجات العربية | wired | `py:kazsocial.modules.agent.services.language:LanguageService.read_dialect` |
| `agent.dialect.reply_register` | Arabic register of replies | مستوى العربية في الردود | wired | `py:kazsocial.modules.agent.services.language:LanguageService.reply_register` |
| `agent.dialect.standardise` | Dialect to Modern Standard for checks | تحويل اللهجة إلى الفصحى للفحص | wired | `py:kazsocial.modules.agent.services.language:LanguageService.standardise` |
| `agent.draft.alternatives` | Alternative wordings | صيغ بديلة | wired | `py:kazsocial.modules.agent.services.drafting:DraftingService.alternatives` |
| `agent.draft.dm` | Direct message drafts | مسودات الرسائل الخاصة | wired | `py:kazsocial.modules.agent.services.drafting:DraftingService.draft_dm` |
| `agent.draft.post` | Post drafts | مسودات المنشورات | wired | `py:kazsocial.modules.agent.services.drafting:DraftingService.draft_post` |
| `agent.draft.quote` | Quote drafts | مسودات الاقتباسات | wired | `py:kazsocial.modules.agent.services.drafting:DraftingService.draft_quote` |
| `agent.draft.reply` | Reply drafts | مسودات الردود | wired | `py:kazsocial.modules.agent.services.drafting:DraftingService.draft_reply` |
| `agent.draft.rewrite` | Rewrite after findings | إعادة الصياغة بعد الملاحظات | wired | `py:kazsocial.modules.agent.services.drafting:DraftingService.rewrite` |
| `agent.draft.staff_answer` | Answers to members | إجابات الأعضاء | wired | `py:kazsocial.modules.agent.services.drafting:DraftingService.answer_member` |
| `agent.draft.structured` | Structured draft output | مخرجات المسودة المنظَّمة | wired | `py:kazsocial.modules.agent.services.drafting:DraftingService.parse_structured` |
| `agent.draft.thread` | Thread drafts | مسودات السلاسل | wired | `py:kazsocial.modules.agent.services.drafting:DraftingService.draft_thread` |
| `agent.engine.google_adk` | Google Agent Development Kit engine | محرك Google ADK | stub | `py:kazsocial.modules.agent.adapters.engines:GoogleAdkEngine` |
| `agent.engine.langgraph` | LangGraph engine | محرك LangGraph | stub | `py:kazsocial.modules.agent.adapters.engines:LangGraphEngine` |
| `agent.engine.openai_agents` | OpenAI Agents SDK engine | محرك OpenAI Agents SDK | stub | `py:kazsocial.modules.agent.adapters.engines:OpenAIAgentsEngine` |
| `agent.engine.own` | KazSocial's own loop | حلقة كازسوشال | wired | `py:kazsocial.modules.agent.adapters.engines:OwnLoopEngine` |
| `agent.engine.pydantic_ai` | Pydantic AI engine | محرك Pydantic AI | stub | `py:kazsocial.modules.agent.adapters.engines:PydanticAIEngine` |
| `agent.engine.semantic_kernel` | Microsoft Semantic Kernel engine | محرك Semantic Kernel من مايكروسوفت | stub | `py:kazsocial.modules.agent.adapters.engines:SemanticKernelEngine` |
| `agent.fence` | Data fence for outside text | حاجز البيانات للنصوص الخارجية | wired | `py:kazsocial.modules.agent.services.fence:DataFence.fence` |
| `agent.fence.audit` | Unfenced text check before every call | فحص النص غير المحجوز قبل كل طلب | wired | `py:kazsocial.modules.agent.services.fence:DataFence.holds_unfenced_outside_text` |
| `agent.fence.markers` | Fence marker neutralising | تحييد علامات الحاجز | wired | `py:kazsocial.modules.agent.services.fence:DataFence.neutralise_markers` |
| `agent.fence.sources` | Outside text sources | مصادر النصوص الخارجية | stub | `py:kazsocial.modules.agent.ports:FenceSource` |
| `agent.grounding` | Grounding check against knowledge | التحقق من الاستناد إلى المعرفة | wired | `py:kazsocial.modules.agent.services.grounding:GroundingChecker.check` |
| `agent.grounding.claims` | Claim finding | استخراج الادعاءات | wired | `py:kazsocial.modules.agent.services.grounding:GroundingChecker.claims` |
| `agent.injection.examine` | Examine text for hidden instructions | فحص النص عن تعليمات مخفية | wired | `py:kazsocial.modules.agent.services.injection:InjectionScreen.examine` |
| `agent.injection_screen` | Prompt-injection screening | فحص حقن التعليمات | wired | `py:kazsocial.modules.agent.services.injection:InjectionScreen.screen` |
| `agent.injection_screen.hidden_text` | Hidden character removal | إزالة الأحرف المخفية | wired | `py:kazsocial.modules.agent.services.injection:InjectionScreen.strip_hidden` |
| `agent.language.detect` | Language detection | تحديد اللغة | wired | `py:kazsocial.modules.agent.services.language:LanguageService.detect` |
| `agent.language.reply_in_asker_language` | Reply in the asker's language | الرد بلغة السائل | wired | `py:kazsocial.modules.agent.services.language:LanguageService.reply_language` |
| `agent.language.translate` | Translation for reviewers | الترجمة للمراجعين | wired | `py:kazsocial.modules.agent.services.language:LanguageService.translate` |
| `agent.limits` | Turn limits per kind of run | حدود التشغيل حسب نوعه | wired | `py:kazsocial.modules.agent.services.limits:TurnLimiter.limits_for` |
| `agent.limits.check` | Stop at the first limit | التوقف عند أول حدّ | wired | `py:kazsocial.modules.agent.services.limits:TurnLimiter.reached` |
| `agent.limits.cost` | Run limit: Cost | حدّ التشغيل: التكلفة | stub | `py:kazsocial.modules.agent.ports:LimitKind.COST` |
| `agent.limits.input_tokens` | Run limit: Input tokens | حدّ التشغيل: رموز الإدخال | stub | `py:kazsocial.modules.agent.ports:LimitKind.INPUT_TOKENS` |
| `agent.limits.output_tokens` | Run limit: Output tokens | حدّ التشغيل: رموز الإخراج | stub | `py:kazsocial.modules.agent.ports:LimitKind.OUTPUT_TOKENS` |
| `agent.limits.steps` | Run limit: Steps | حدّ التشغيل: الخطوات | stub | `py:kazsocial.modules.agent.ports:LimitKind.STEPS` |
| `agent.limits.time` | Run limit: Time | حدّ التشغيل: الوقت | stub | `py:kazsocial.modules.agent.ports:LimitKind.TIME` |
| `agent.limits.tool_calls` | Run limit: Tool calls | حدّ التشغيل: استدعاءات الأدوات | stub | `py:kazsocial.modules.agent.ports:LimitKind.TOOL_CALLS` |
| `agent.prompts.ab_test` | Prompt A/B tests | اختبارات المقارنة للتعليمات | wired | `py:kazsocial.modules.agent.services.prompts:PromptService.choose_version` |
| `agent.prompts.experiments` | Prompt experiments | تجارب التعليمات | wired | `py:kazsocial.modules.agent.services.prompts:PromptService.start_experiment` |
| `agent.prompts.files` | Prompt files in a folder | ملفات التعليمات في مجلد | stub | `py:kazsocial.modules.agent.adapters.prompts:FilePromptRegistry` |
| `agent.prompts.langfuse` | Langfuse prompt management | إدارة التعليمات في Langfuse | stub | `py:kazsocial.modules.agent.adapters.prompts:LangfusePromptRegistry` |
| `agent.prompts.outcomes` | Prompt version outcomes | نتائج إصدارات التعليمات | wired | `py:kazsocial.modules.agent.services.prompts:PromptService.outcomes` |
| `agent.prompts.postgres` | Prompt versions in Postgres | نسخ التعليمات في Postgres | wired | `py:kazsocial.modules.agent.adapters.prompts:PostgresPromptRegistry` |
| `agent.prompts.render` | Prompt rendering | تجهيز التعليمات | wired | `py:kazsocial.modules.agent.services.prompts:PromptService.render` |
| `agent.prompts.rollback` | Prompt rollback | الرجوع إلى إصدار سابق من التعليمات | wired | `py:kazsocial.modules.agent.services.prompts:PromptService.roll_back` |
| `agent.prompts.versions` | Versioned prompt templates | قوالب تعليمات بإصدارات | wired | `py:kazsocial.modules.agent.services.prompts:PromptService.publish` |
| `agent.reasoning_level` | Reasoning level | مستوى الاستدلال | stub | `py:kazsocial.modules.models.ports:ReasoningLevel` |
| `agent.records.postgres` | Agent runs in Postgres | سجل تشغيل الوكيل في Postgres | wired | `py:kazsocial.modules.agent.adapters.records:PostgresAgentRecords` |
| `agent.reviewer` | Reviewer agent | وكيل المراجعة | wired | `py:kazsocial.modules.agent.services.review:ReviewerAgent.review` |
| `agent.reviewer.revise` | Reviewer's revision | تعديل المراجع | wired | `py:kazsocial.modules.agent.services.review:ReviewerAgent.revise` |
| `agent.runtime.cancel` | Cancel a run | إلغاء التشغيل | wired | `py:kazsocial.modules.agent.services.runtime:AgentRuntime.cancel` |
| `agent.runtime.engines` | Hand a turn to another engine | إسناد الدور إلى محرك آخر | wired | `py:kazsocial.modules.agent.services.runtime:AgentRuntime.run_on_engine` |
| `agent.runtime.events` | Live run events | أحداث التشغيل المباشرة | wired | `py:kazsocial.modules.agent.services.runtime:AgentRuntime.events` |
| `agent.runtime.replay` | Replay a past run | إعادة تشغيل سابق | wired | `py:kazsocial.modules.agent.services.runtime:AgentRuntime.replay` |
| `agent.runtime.resume` | Resume after a decision | الاستئناف بعد القرار | wired | `py:kazsocial.modules.agent.services.runtime:AgentRuntime.resume` |
| `agent.runtime.run` | Agent loop | حلقة الوكيل | wired | `py:kazsocial.modules.agent.services.runtime:AgentRuntime.run` |
| `agent.tools.approval` | Tool call approval | الموافقة على استدعاء الأدوات | wired | `py:kazsocial.modules.agent.services.tools:ToolRegistry.request_approval` |
| `agent.tools.approve_call` | Record that a person approved one tool call | تسجيل اعتماد شخص لاستدعاء أداة | wired | `py:kazsocial.modules.agent.services.tools:ToolRegistry.approve` |
| `agent.tools.default_deny` | Default-deny tool decisions | رفض الأدوات افتراضيًا | wired | `py:kazsocial.modules.agent.services.tools:ToolRegistry.decide` |
| `agent.tools.invoke` | Tool calls through the journal | استدعاء الأدوات عبر السجل | wired | `py:kazsocial.modules.agent.services.tools:ToolRegistry.invoke` |
| `agent.tools.mcp` | MCP server tools | أدوات خوادم MCP | wired | `py:kazsocial.modules.agent.services.tools:ToolRegistry.register_mcp_server` |
| `agent.tools.mcp_describe` | Describe one MCP tool | وصف أداة MCP | wired | `py:kazsocial.modules.agent.services.tools:_McpTool.describe` |
| `agent.tools.mcp_invoke` | Call one MCP tool | استدعاء أداة MCP | wired | `py:kazsocial.modules.agent.services.tools:_McpTool.invoke` |
| `agent.tools.policies` | Tool policies | سياسات الأدوات | wired | `py:kazsocial.modules.agent.services.tools:ToolRegistry.set_policy` |
| `agent.tools.registry` | Tool registry | سجل الأدوات | wired | `py:kazsocial.modules.agent.services.tools:ToolRegistry.available` |
| `agent.try.answer` | Try an answer without sending it | تجربة إجابة دون إرسالها | wired | `py:kazsocial.modules.agent.services.trying:TryAnswer.answer` |

## behaviour

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `behaviour.archive` | Archive behaviour rules | أرشفة قواعد السلوك | wired | `py:kazsocial.modules.behaviour.services.profile:BehaviourService.archive` |
| `behaviour.automation_disclosure` | Automated account notice | التنويه بأن الحساب آلي | wired | `py:kazsocial.modules.behaviour.services.profile:BehaviourService.automation_disclosure` |
| `behaviour.brand_voice` | Brand voice | أسلوب الهوية | wired | `py:kazsocial.modules.behaviour.services.profile:BehaviourService.save_brand_voice` |
| `behaviour.brand_voice.check` | Brand voice check | فحص أسلوب الهوية | wired | `py:kazsocial.modules.behaviour.services.style:StyleService.check_voice` |
| `behaviour.data.brand_voices` | Brand voices | أساليب الهوية | stub | `table:brand_voices` |
| `behaviour.data.occasions` | Confirmed occasions | المناسبات المؤكدة | stub | `table:behaviour_occasions` |
| `behaviour.data.personas` | Personas | الشخصيات | stub | `table:personas` |
| `behaviour.data.reply_styles` | Reply styles | أنماط الردود | stub | `table:reply_styles` |
| `behaviour.data.response_templates` | Response templates | قوالب الردود | stub | `table:response_templates` |
| `behaviour.data.stances` | Stances | المواقف | stub | `table:stances` |
| `behaviour.data.versions` | Versions of behaviour records | إصدارات سجلات السلوك | stub | `table:behaviour_versions` |
| `behaviour.dialect.reply.always_msa` | Arabic in replies: Always Modern Standard | العربية في الردود: الفصحى دائمًا | stub | `py:kazsocial.modules.behaviour.ports:DialectReplyPolicy.ALWAYS_MSA` |
| `behaviour.dialect.reply.light_gulf` | Arabic in replies: Light Gulf | العربية في الردود: خليجية خفيفة | stub | `py:kazsocial.modules.behaviour.ports:DialectReplyPolicy.LIGHT_GULF` |
| `behaviour.dialect.reply.mirror_asker` | Arabic in replies: Like the asker | العربية في الردود: مثل السائل | stub | `py:kazsocial.modules.behaviour.ports:DialectReplyPolicy.MIRROR_ASKER` |
| `behaviour.disclaimers` | Legal disclaimers | إخلاء المسؤولية القانونية | wired | `py:kazsocial.modules.behaviour.services.style:StyleService.add_disclaimer` |
| `behaviour.history` | Who changed a behaviour record | من غيّر سجل السلوك | wired | `py:kazsocial.modules.behaviour.services.profile:BehaviourService.history` |
| `behaviour.language.reply.account_default` | Reply language: The account's language | لغة الرد: لغة الحساب | stub | `py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.ACCOUNT_DEFAULT` |
| `behaviour.language.reply.arabic` | Reply language: Arabic | لغة الرد: العربية | stub | `py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.ARABIC` |
| `behaviour.language.reply.both` | Reply language: Both languages | لغة الرد: اللغتان معًا | stub | `py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.BOTH` |
| `behaviour.language.reply.english` | Reply language: English | لغة الرد: الإنجليزية | stub | `py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.ENGLISH` |
| `behaviour.language.reply.match_asker` | Reply language: The asker's language | لغة الرد: لغة السائل | stub | `py:kazsocial.modules.behaviour.ports:ReplyLanguagePolicy.MATCH_ASKER` |
| `behaviour.occasion.custom` | Occasion: Other occasion | مناسبة: مناسبة أخرى | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.CUSTOM` |
| `behaviour.occasion.day_of_arafah` | Occasion: Day of Arafah | مناسبة: يوم عرفة | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.DAY_OF_ARAFAH` |
| `behaviour.occasion.eid_al_adha` | Occasion: Eid al-Adha | مناسبة: عيد الأضحى | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.EID_AL_ADHA` |
| `behaviour.occasion.eid_al_fitr` | Occasion: Eid al-Fitr | مناسبة: عيد الفطر | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.EID_AL_FITR` |
| `behaviour.occasion.election` | Occasion: Election | مناسبة: انتخابات | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.ELECTION` |
| `behaviour.occasion.hijri_new_year` | Occasion: Hijri New Year | مناسبة: رأس السنة الهجرية | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.HIJRI_NEW_YEAR` |
| `behaviour.occasion.mourning` | Occasion: Mourning | مناسبة: حداد | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.MOURNING` |
| `behaviour.occasion.national_day` | Occasion: National Day | مناسبة: اليوم الوطني | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.NATIONAL_DAY` |
| `behaviour.occasion.public_holiday` | Occasion: Public holiday | مناسبة: عطلة رسمية | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.PUBLIC_HOLIDAY` |
| `behaviour.occasion.ramadan` | Occasion: Ramadan | مناسبة: شهر رمضان | stub | `py:kazsocial.modules.behaviour.ports:OccasionKind.RAMADAN` |
| `behaviour.occasion_tone` | Ramadan and occasion tone | نبرة رمضان والمناسبات | wired | `py:kazsocial.modules.behaviour.services.style:StyleService.occasion_voice` |
| `behaviour.occasions` | Occasions calendar | تقويم المناسبات | wired | `py:kazsocial.modules.behaviour.services.occasions:OccasionService.current` |
| `behaviour.occasions.calendarific` | Public holidays: Calendarific | العطل الرسمية: Calendarific | stub | `py:kazsocial.modules.behaviour.adapters.occasions:CalendarificOccasions` |
| `behaviour.occasions.calendars` | The organisation's calendars | تقويمات الجهة | stub | `py:kazsocial.modules.behaviour.adapters.occasions:CalendarTableOccasions` |
| `behaviour.occasions.change` | Change an occasion | تغيير مناسبة | wired | `py:kazsocial.modules.behaviour.services.occasions:OccasionService.change` |
| `behaviour.occasions.confirm` | Confirming an occasion date | تأكيد تاريخ المناسبة | wired | `py:kazsocial.modules.behaviour.services.occasions:OccasionService.confirm` |
| `behaviour.occasions.greeting` | Occasion greetings | التهاني بالمناسبات | wired | `py:kazsocial.modules.behaviour.services.occasions:OccasionService.greeting` |
| `behaviour.occasions.islamic` | Islamic occasions | المناسبات الإسلامية | wired | `py:kazsocial.modules.behaviour.adapters.occasions:IslamicOccasions` |
| `behaviour.occasions.nager_date` | Public holidays: Nager.Date | العطل الرسمية: Nager.Date | stub | `py:kazsocial.modules.behaviour.adapters.occasions:NagerDateOccasions` |
| `behaviour.occasions.ramadan_hours` | Ramadan posting hours | ساعات النشر في رمضان | stub | `py:kazsocial.modules.behaviour.services.occasions:OccasionService.ramadan_hours` |
| `behaviour.occasions.remove` | Remove an occasion | إزالة مناسبة | wired | `py:kazsocial.modules.behaviour.services.occasions:OccasionService.remove` |
| `behaviour.personas` | Personas | الشخصيات | wired | `py:kazsocial.modules.behaviour.services.profile:BehaviourService.save_persona` |
| `behaviour.policy.emoji` | Emoji rule | قاعدة الرموز التعبيرية | wired | `py:kazsocial.modules.behaviour.services.style:StyleService.check_emoji` |
| `behaviour.policy.hashtags` | Hashtag rule | قاعدة الوسوم | wired | `py:kazsocial.modules.behaviour.services.style:StyleService.check_hashtags` |
| `behaviour.policy.links` | Link rule | قاعدة الروابط | wired | `py:kazsocial.modules.behaviour.services.style:StyleService.check_links` |
| `behaviour.profile` | Behaviour profile per account | ملف السلوك لكل حساب | wired | `py:kazsocial.modules.behaviour.services.profile:BehaviourService.profile_for` |
| `behaviour.reply_style` | Reply style choice | اختيار نمط الرد | wired | `py:kazsocial.modules.behaviour.services.style:StyleService.choose_style` |
| `behaviour.reply_styles` | Reply styles | أنماط الردود | wired | `py:kazsocial.modules.behaviour.services.profile:BehaviourService.save_reply_style` |
| `behaviour.response_templates` | Response templates | قوالب الردود | wired | `py:kazsocial.modules.behaviour.services.profile:BehaviourService.save_template` |
| `behaviour.restore` | Restoring an earlier version | استعادة إصدار سابق | wired | `py:kazsocial.modules.behaviour.services.profile:BehaviourService.restore` |
| `behaviour.stances` | Declared stances: no invented opinions | المواقف المعلنة: لا آراء مختلقة | wired | `py:kazsocial.modules.behaviour.services.stances:StanceService.stance_for` |
| `behaviour.stances.declare` | Declare a stance | إعلان موقف | wired | `py:kazsocial.modules.behaviour.services.stances:StanceService.declare` |
| `behaviour.stances.no_opinion` | No-opinion reply | رد عدم إبداء الرأي | wired | `py:kazsocial.modules.behaviour.services.stances:StanceService.no_opinion_reply` |
| `behaviour.store.postgres` | Behaviour rules in Postgres | قواعد السلوك في Postgres | wired | `py:kazsocial.modules.behaviour.adapters.behaviour_store:PostgresBehaviourStore` |
| `behaviour.templates.fill` | Template filling | تعبئة القوالب | wired | `py:kazsocial.modules.behaviour.services.style:StyleService.fill_template` |

## memory

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `memory.attribution.own_words` | The person's own words | كلام الشخص نفسه | wired | `py:kazsocial.modules.memory.services.extract:FactExtractor.own_words` |
| `memory.attribution.provenance` | Provenance of outside text | مصدر النصوص الخارجية | wired | `py:kazsocial.modules.memory.services.extract:FactExtractor.provenance_of` |
| `memory.attribution.speaker` | Speaker attribution | نسبة القول إلى قائله | wired | `py:kazsocial.modules.memory.services.extract:FactExtractor.speaker_of` |
| `memory.audience.card` | Person card | بطاقة الشخص | wired | `py:kazsocial.modules.memory.services.audience:AudienceService.card` |
| `memory.audience.handles` | Handle history | سجل أسماء المستخدم | stub | `py:kazsocial.modules.memory.services.audience:AudienceService.handles` |
| `memory.audience.list` | Audience list | قائمة الجمهور | stub | `py:kazsocial.modules.memory.services.audience:AudienceService.people` |
| `memory.audience.see` | Audience memory keyed by network user id | ذاكرة الجمهور حسب معرّف المستخدم على المنصة | stub | `py:kazsocial.modules.memory.services.audience:AudienceService.see_person` |
| `memory.changes` | Facts changing over time | تغيّر الحقائق مع الوقت | wired | `py:kazsocial.modules.memory.services.writer:MemoryWriter.apply_change` |
| `memory.changes.end` | Facts that stopped being true | حقائق لم تعد صحيحة | wired | `py:kazsocial.modules.memory.services.writer:MemoryWriter.end_fact` |
| `memory.data.entities` | Entities | الكيانات | stub | `table:memory_entities` |
| `memory.data.entity_links` | Entity links | روابط الكيانات | stub | `table:memory_entity_links` |
| `memory.data.episodes` | Interactions | التفاعلات | stub | `table:memory_episodes` |
| `memory.data.fact_history` | Fact history | سجل الحقائق | stub | `table:memory_fact_history` |
| `memory.data.facts` | Facts | الحقائق | stub | `table:memory_facts` |
| `memory.data.forget_ledger` | Forget ledger | سجل النسيان | stub | `table:forget_ledger` |
| `memory.data.notes` | Staff notes | ملاحظات الموظفين | stub | `table:audience_notes` |
| `memory.data.summaries` | Person summaries | ملخصات الأشخاص | stub | `table:memory_summaries` |
| `memory.data.vectors` | Memory vectors | متجهات الذاكرة | stub | `table:memory_vectors` |
| `memory.data_classes` | Memory data classes | فئات بيانات الذاكرة | stub | `py:kazsocial.modules.memory.ports:MemoryDataClass` |
| `memory.entities.graph` | Entity graph | مخطط الكيانات | wired | `py:kazsocial.modules.memory.services.entities:EntityService.graph` |
| `memory.entities.link` | Entity links | روابط الكيانات | wired | `py:kazsocial.modules.memory.services.entities:EntityService.link` |
| `memory.entities.merge_review` | Entity merge review | مراجعة دمج الكيانات | stub | `py:kazsocial.modules.memory.services.entities:EntityService.pending_merges` |
| `memory.entities.resolve` | Entity resolution | تحديد الكيانات | wired | `py:kazsocial.modules.memory.services.entities:EntityService.resolve` |
| `memory.export.access_report` | What we keep about a person | ما نحتفظ به عن الشخص | wired | `py:kazsocial.modules.memory.services.export:MemoryExportService.access_report` |
| `memory.export.file` | Data subject access file | ملف طلب الوصول إلى البيانات | stub | `py:kazsocial.modules.memory.services.export:MemoryExportService.export_file` |
| `memory.export.person` | Per-person export | تصدير بيانات الشخص | wired | `py:kazsocial.modules.memory.services.export:MemoryExportService.export_person` |
| `memory.extract.deep` | Deep fact extraction | الاستخراج العميق للحقائق | wired | `py:kazsocial.modules.memory.services.extract:FactExtractor.deep_pass` |
| `memory.extract.filler` | Filler detection | كشف الكلام العابر | wired | `py:kazsocial.modules.memory.services.extract:FactExtractor.is_filler` |
| `memory.extract.quick` | Quick fact extraction | الاستخراج السريع للحقائق | wired | `py:kazsocial.modules.memory.services.extract:FactExtractor.quick_pass` |
| `memory.forget.converge` | Forget convergence | استكمال النسيان | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.converge` |
| `memory.forget.episode` | Forget an interaction | نسيان تفاعل | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.forget_episode` |
| `memory.forget.fact` | Forget a fact | نسيان حقيقة | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.forget_fact` |
| `memory.forget.form.article` | Forget by text: With or without the article | النسيان حسب النص: مع أداة التعريف أو بدونها | stub | `py:kazsocial.modules.memory.ports:MatchForm.ARTICLE` |
| `memory.forget.form.exact` | Forget by text: Exactly as written | النسيان حسب النص: كما كُتب تمامًا | stub | `py:kazsocial.modules.memory.ports:MatchForm.EXACT` |
| `memory.forget.form.joined` | Forget by text: Joined or split | النسيان حسب النص: متصلًا أو منفصلًا | stub | `py:kazsocial.modules.memory.ports:MatchForm.JOINED` |
| `memory.forget.form.prefixed` | Forget by text: With a prefix | النسيان حسب النص: مع سابقة | stub | `py:kazsocial.modules.memory.ports:MatchForm.PREFIXED` |
| `memory.forget.form.spelling` | Forget by text: Another spelling | النسيان حسب النص: بتهجئة أخرى | stub | `py:kazsocial.modules.memory.ports:MatchForm.SPELLING` |
| `memory.forget.keys` | Forget ledger keys | مفاتيح سجل النسيان | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.keys_for` |
| `memory.forget.ledger` | Forget ledger every writer checks | سجل النسيان الذي يراجعه كل كاتب | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.ledger_refuses` |
| `memory.forget.note` | Forget a staff note | نسيان ملاحظة موظف | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.forget_note` |
| `memory.forget.person` | Forget a person | نسيان شخص | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.forget_person` |
| `memory.forget.preview` | Forget preview by form | معاينة النسيان حسب الصيغة | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.preview_text` |
| `memory.forget.text` | Forget by text | النسيان حسب النص | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.forget_text` |
| `memory.forget.x_deletion_sync` | Network deletion sync | مزامنة الحذف من الشبكة | wired | `py:kazsocial.modules.memory.services.forget:ForgetService.apply_network_deletions` |
| `memory.graph.apache_age` | Entity graph with Apache AGE | مخطط الكيانات عبر Apache AGE | stub | `py:kazsocial.modules.memory.adapters.age_graph:ApacheAgeGraph` |
| `memory.index` | Memory index | فهرس الذاكرة | wired | `py:kazsocial.modules.memory.services.writer:MemoryWriter.index` |
| `memory.notes` | Staff notes | ملاحظات الموظفين | wired | `py:kazsocial.modules.memory.services.audience:AudienceService.add_note` |
| `memory.provenance` | Memory provenance | مصدر الذاكرة | stub | `py:kazsocial.modules.memory.ports:Provenance` |
| `memory.quality` | Memory quality checks | فحوص جودة الذاكرة | wired | `py:kazsocial.modules.memory.services.quality:MemoryQualityService.run_checks` |
| `memory.quality.check.contradictions` | Memory check: Contradictions | فحص الذاكرة: تناقضات | stub | `py:kazsocial.modules.memory.ports:QualityCheck.CONTRADICTIONS` |
| `memory.quality.check.duplicate_facts` | Memory check: Duplicate facts | فحص الذاكرة: حقائق مكررة | stub | `py:kazsocial.modules.memory.ports:QualityCheck.DUPLICATE_FACTS` |
| `memory.quality.check.handle_keyed` | Memory check: Keyed by handle | فحص الذاكرة: مفهرسة باسم المستخدم | stub | `py:kazsocial.modules.memory.ports:QualityCheck.HANDLE_KEYED` |
| `memory.quality.check.ledger_breach` | Memory check: Forgotten memory came back | فحص الذاكرة: عودة ذاكرة منسيّة | stub | `py:kazsocial.modules.memory.ports:QualityCheck.LEDGER_BREACH` |
| `memory.quality.check.missing_provenance` | Memory check: Missing source | فحص الذاكرة: مصدر مفقود | stub | `py:kazsocial.modules.memory.ports:QualityCheck.MISSING_PROVENANCE` |
| `memory.quality.check.orphan_vectors` | Memory check: Orphan vectors | فحص الذاكرة: متجهات يتيمة | stub | `py:kazsocial.modules.memory.ports:QualityCheck.ORPHAN_VECTORS` |
| `memory.quality.check.sensitive_leak` | Memory check: Sensitive data stored | فحص الذاكرة: بيانات حساسة مخزنة | stub | `py:kazsocial.modules.memory.ports:QualityCheck.SENSITIVE_LEAK` |
| `memory.quality.check.stale_summaries` | Memory check: Out-of-date summaries | فحص الذاكرة: ملخصات قديمة | stub | `py:kazsocial.modules.memory.ports:QualityCheck.STALE_SUMMARIES` |
| `memory.quality.check.unsynced_network_deletions` | Memory check: network deletions not applied | فحص الذاكرة: عمليات حذف من الشبكة لم تُطبَّق | stub | `py:kazsocial.modules.memory.ports:QualityCheck.UNSYNCED_NETWORK_DELETIONS` |
| `memory.quality.check.wrong_speaker` | Memory check: Wrong speaker | فحص الذاكرة: نسبة القول لغير قائله | stub | `py:kazsocial.modules.memory.ports:QualityCheck.WRONG_SPEAKER` |
| `memory.quality.repair` | Memory repair | إصلاح الذاكرة | wired | `py:kazsocial.modules.memory.services.quality:MemoryQualityService.repair` |
| `memory.recall` | Memory recall | استرجاع الذاكرة | wired | `py:kazsocial.modules.memory.services.recall:RecallService.recall` |
| `memory.recall.as_of` | Facts at a point in time | الحقائق في وقت محدد | wired | `py:kazsocial.modules.memory.services.recall:RecallService.facts_as_of` |
| `memory.recall.fenced_block` | Memory read back as data | الذاكرة المسترجعة بوصفها بيانات | wired | `py:kazsocial.modules.memory.services.recall:RecallService.as_fenced` |
| `memory.recall.full_text` | Recall by words | الاسترجاع بالكلمات | wired | `py:kazsocial.modules.memory.services.recall:RecallService.word_hits` |
| `memory.recall.graph` | Recall through links | الاسترجاع عبر الروابط | wired | `py:kazsocial.modules.memory.services.recall:RecallService.graph_hits` |
| `memory.recall.query_terms` | Question words | كلمات السؤال | wired | `py:kazsocial.modules.memory.services.recall:RecallService.content_terms` |
| `memory.recall.rerank` | Recall reranking | إعادة ترتيب نتائج الاسترجاع | wired | `py:kazsocial.modules.memory.services.recall:RecallService.rerank` |
| `memory.recall.time_words` | Dates and time words | التواريخ وكلمات الزمن | wired | `py:kazsocial.modules.memory.services.recall:RecallService.read_time` |
| `memory.recall.vector` | Recall by meaning | الاسترجاع بالمعنى | wired | `py:kazsocial.modules.memory.services.recall:RecallService.meaning_hits` |
| `memory.retention` | Retention per data class | الاحتفاظ حسب فئة البيانات | wired | `py:kazsocial.modules.memory.services.retention:MemoryRetentionService.apply_retention` |
| `memory.retention.legal_hold` | Legal hold and retention | الحجز القانوني والاحتفاظ | wired | `py:kazsocial.modules.memory.services.retention:MemoryRetentionService.held` |
| `memory.sensitive.biometric` | Never stored: Biometric data | لا يُخزَّن أبدًا: البيانات الحيوية | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.BIOMETRIC` |
| `memory.sensitive.children` | Never stored: Child | لا يُخزَّن أبدًا: قاصر | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.CHILDREN` |
| `memory.sensitive.criminal_record` | Never stored: Criminal record | لا يُخزَّن أبدًا: السجل الجنائي | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.CRIMINAL_RECORD` |
| `memory.sensitive.disability` | Never stored: Disability | لا يُخزَّن أبدًا: الإعاقة | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.DISABILITY` |
| `memory.sensitive.ethnicity` | Never stored: Ethnicity | لا يُخزَّن أبدًا: الأصل العرقي | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.ETHNICITY` |
| `memory.sensitive.financial_hardship` | Never stored: Financial hardship | لا يُخزَّن أبدًا: الضائقة المالية | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.FINANCIAL_HARDSHIP` |
| `memory.sensitive.gender_identity` | Never stored: Gender identity | لا يُخزَّن أبدًا: الهوية الجندرية | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.GENDER_IDENTITY` |
| `memory.sensitive.genetic` | Never stored: Genetic data | لا يُخزَّن أبدًا: البيانات الوراثية | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.GENETIC` |
| `memory.sensitive.health` | Never stored: Health | لا يُخزَّن أبدًا: الصحة | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.HEALTH` |
| `memory.sensitive.immigration_status` | Never stored: Residence or immigration status | لا يُخزَّن أبدًا: وضع الإقامة أو الهجرة | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.IMMIGRATION_STATUS` |
| `memory.sensitive.nationality` | Never stored: Nationality | لا يُخزَّن أبدًا: الجنسية | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.NATIONALITY` |
| `memory.sensitive.politics` | Never stored: Political opinion | لا يُخزَّن أبدًا: الرأي السياسي | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.POLITICS` |
| `memory.sensitive.religion` | Never stored: Religion | لا يُخزَّن أبدًا: الدين | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.RELIGION` |
| `memory.sensitive.sect` | Never stored: Sect | لا يُخزَّن أبدًا: المذهب | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.SECT` |
| `memory.sensitive.sex_life` | Never stored: Sex life | لا يُخزَّن أبدًا: الحياة الجنسية | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.SEX_LIFE` |
| `memory.sensitive.sexual_orientation` | Never stored: Sexual orientation | لا يُخزَّن أبدًا: الميول الجنسية | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.SEXUAL_ORIENTATION` |
| `memory.sensitive.trade_union` | Never stored: Trade union membership | لا يُخزَّن أبدًا: العضوية النقابية | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.TRADE_UNION` |
| `memory.sensitive.tribe_or_lineage` | Never stored: Tribe or lineage | لا يُخزَّن أبدًا: القبيلة أو النسب | stub | `py:kazsocial.modules.memory.ports:SensitiveTrait.TRIBE_OR_LINEAGE` |
| `memory.sensitive_guard` | Sensitive-trait guard | حماية السمات الحساسة | wired | `py:kazsocial.modules.memory.services.sensitive:SensitiveTraitGuard.screen` |
| `memory.sensitive_guard.facts` | No sensitive facts | لا حقائق حساسة | wired | `py:kazsocial.modules.memory.services.sensitive:SensitiveTraitGuard.allows_fact` |
| `memory.sensitive_guard.lexicon` | Sensitive-trait word lists | قوائم كلمات السمات الحساسة | wired | `py:kazsocial.modules.memory.adapters.sensitive:LexiconSensitiveGuard` |
| `memory.sensitive_guard.model` | Sensitive traits by a model | كشف السمات الحساسة بنموذج | wired | `py:kazsocial.modules.memory.adapters.sensitive:ModelSensitiveGuard` |
| `memory.sensitive_guard.redact` | Sensitive spans removed | حذف المقاطع الحساسة | wired | `py:kazsocial.modules.memory.services.sensitive:SensitiveTraitGuard.without_sensitive` |
| `memory.speakers` | Memory speakers | قائلو الأقوال في الذاكرة | stub | `py:kazsocial.modules.memory.ports:Speaker` |
| `memory.store.in_memory` | Audience memory in the process | ذاكرة الجمهور داخل العملية | stub | `py:kazsocial.modules.memory.adapters.in_memory:InMemoryMemoryStore` |
| `memory.store.postgres` | Audience memory in Postgres | ذاكرة الجمهور في Postgres | wired | `py:kazsocial.modules.memory.adapters.postgres:PostgresMemoryStore` |
| `memory.summaries` | Per-person summaries | ملخص لكل شخص | wired | `py:kazsocial.modules.memory.services.summaries:SummaryService.summarise` |
| `memory.summaries.refresh` | Summary refresh | تحديث الملخصات | wired | `py:kazsocial.modules.memory.services.summaries:SummaryService.refresh_stale` |
| `memory.write.episode` | Interaction memory | ذاكرة التفاعلات | wired | `py:kazsocial.modules.memory.services.writer:MemoryWriter.record_episode` |
| `memory.write.fact` | Facts with provenance and speaker | حقائق مع مصدرها وقائلها | wired | `py:kazsocial.modules.memory.services.writer:MemoryWriter.file_fact` |
| `memory.write.org_post` | Our own posts as our statements | منشوراتنا بوصفها تصريحاتنا | wired | `py:kazsocial.modules.memory.services.writer:MemoryWriter.record_org_post` |

## knowledge

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `knowledge.answers.approve` | Approve an answer | اعتماد إجابة | wired | `py:kazsocial.modules.knowledge.services.answers:ApprovedAnswerService.approve` |
| `knowledge.answers.from_approved_reply` | Answers from approved replies | إجابات من الردود المعتمدة | stub | `py:kazsocial.modules.knowledge.services.answers:ApprovedAnswerService.from_approved_reply` |
| `knowledge.answers.match` | Approved answer matching | مطابقة الإجابات المعتمدة | wired | `py:kazsocial.modules.knowledge.services.answers:ApprovedAnswerService.match` |
| `knowledge.answers.offer_correction` | A corrected reply as a draft answer | رد مصحح كمسودة إجابة | wired | `py:kazsocial.modules.knowledge.services.answers:ApprovedAnswerService.offer_correction` |
| `knowledge.answers.propose` | Propose an approved answer | اقتراح إجابة معتمدة | wired | `py:kazsocial.modules.knowledge.services.answers:ApprovedAnswerService.propose` |
| `knowledge.answers.withdraw` | Withdraw an answer | سحب إجابة | wired | `py:kazsocial.modules.knowledge.services.answers:ApprovedAnswerService.withdraw` |
| `knowledge.ask` | Ask and see | اسأل وانظر | wired | `py:kazsocial.modules.knowledge.services.admin:KnowledgeAdminService.ask` |
| `knowledge.audience.internal` | Knowledge audience: Internal: informs drafts only | جمهور المعرفة: داخلي: للاستئناس في المسودات فقط | wired | `py:kazsocial.modules.knowledge.ports:KnowledgeAudience.INTERNAL` |
| `knowledge.audience.public` | Knowledge audience: Public: may be quoted | جمهور المعرفة: عام: يجوز الاقتباس منه | wired | `py:kazsocial.modules.knowledge.ports:KnowledgeAudience.PUBLIC` |
| `knowledge.audience.restricted` | Knowledge audience: Restricted: staff only | جمهور المعرفة: مقيَّد: للموظفين فقط | wired | `py:kazsocial.modules.knowledge.ports:KnowledgeAudience.RESTRICTED` |
| `knowledge.chunking` | Chunking | تقسيم المستندات | wired | `py:kazsocial.modules.knowledge.services.ingest:IngestService.chunk` |
| `knowledge.chunking.strategy.fixed_tokens` | Chunking: Fixed size | التقسيم: حجم ثابت | wired | `py:kazsocial.modules.knowledge.ports:ChunkingStrategy.FIXED_TOKENS` |
| `knowledge.chunking.strategy.pages` | Chunking: By pages | التقسيم: حسب الصفحات | stub | `py:kazsocial.modules.knowledge.ports:ChunkingStrategy.PAGES` |
| `knowledge.chunking.strategy.question_answer` | Chunking: Question and answer pairs | التقسيم: أزواج سؤال وجواب | stub | `py:kazsocial.modules.knowledge.ports:ChunkingStrategy.QUESTION_ANSWER` |
| `knowledge.chunking.strategy.semantic` | Chunking: By meaning | التقسيم: حسب المعنى | stub | `py:kazsocial.modules.knowledge.ports:ChunkingStrategy.SEMANTIC` |
| `knowledge.chunking.strategy.sentences` | Chunking: By sentences | التقسيم: حسب الجمل | wired | `py:kazsocial.modules.knowledge.ports:ChunkingStrategy.SENTENCES` |
| `knowledge.chunking.strategy.structure` | Chunking: By headings | التقسيم: حسب العناوين | wired | `py:kazsocial.modules.knowledge.ports:ChunkingStrategy.STRUCTURE` |
| `knowledge.chunking.strategy.table_rows` | Chunking: By table rows | التقسيم: حسب صفوف الجدول | wired | `py:kazsocial.modules.knowledge.ports:ChunkingStrategy.TABLE_ROWS` |
| `knowledge.citations` | Knowledge citations | الاستشهاد بالمعرفة | wired | `py:kazsocial.modules.knowledge.services.search:KnowledgeSearch.cite` |
| `knowledge.collections` | Knowledge collections | مجموعات المعرفة | wired | `py:kazsocial.modules.knowledge.services.collections:CollectionService.save` |
| `knowledge.collections.archive` | Collection archive | أرشفة المجموعات | wired | `py:kazsocial.modules.knowledge.services.collections:CollectionService.archive` |
| `knowledge.collections.audience` | Who may see a collection | من يحق له رؤية المجموعة | wired | `py:kazsocial.modules.knowledge.services.collections:CollectionService.set_audience` |
| `knowledge.connector.azure_blob` | Azure Blob Storage | تخزين Azure Blob | stub | `py:kazsocial.modules.knowledge.adapters.connectors:AzureBlobConnector` |
| `knowledge.connector.box` | Box | خدمة Box | stub | `py:kazsocial.modules.knowledge.adapters.connectors:BoxConnector` |
| `knowledge.connector.confluence` | Confluence | كونفلونس | stub | `py:kazsocial.modules.knowledge.adapters.connectors:ConfluenceConnector` |
| `knowledge.connector.dropbox` | Dropbox | دروب بوكس | stub | `py:kazsocial.modules.knowledge.adapters.connectors:DropboxConnector` |
| `knowledge.connector.folder` | Server folder | مجلد على الخادم | stub | `py:kazsocial.modules.knowledge.adapters.connectors:FolderConnector` |
| `knowledge.connector.freshdesk_solutions` | Freshdesk solutions | حلول Freshdesk | stub | `py:kazsocial.modules.knowledge.adapters.connectors:FreshdeskSolutionsConnector` |
| `knowledge.connector.github` | GitHub repository | مستودع GitHub | stub | `py:kazsocial.modules.knowledge.adapters.connectors:GitHubConnector` |
| `knowledge.connector.google_cloud_storage` | Google Cloud Storage | تخزين Google Cloud | stub | `py:kazsocial.modules.knowledge.adapters.connectors:GcsConnector` |
| `knowledge.connector.google_drive` | Google Drive | جوجل درايف | stub | `py:kazsocial.modules.knowledge.adapters.connectors:GoogleDriveConnector` |
| `knowledge.connector.notion` | Notion | نوشن | stub | `py:kazsocial.modules.knowledge.adapters.connectors:NotionConnector` |
| `knowledge.connector.rss` | News feed | موجز أخبار | stub | `py:kazsocial.modules.knowledge.adapters.connectors:RssConnector` |
| `knowledge.connector.s3` | S3 folder | مجلد S3 | stub | `py:kazsocial.modules.knowledge.adapters.connectors:S3Connector` |
| `knowledge.connector.servicenow_kb` | ServiceNow knowledge base | قاعدة معارف ServiceNow | stub | `py:kazsocial.modules.knowledge.adapters.connectors:ServiceNowKbConnector` |
| `knowledge.connector.sharepoint` | SharePoint and OneDrive | شيربوينت وون درايف | stub | `py:kazsocial.modules.knowledge.adapters.connectors:SharePointConnector` |
| `knowledge.connector.zendesk_guide` | Zendesk help centre | مركز مساعدة Zendesk | stub | `py:kazsocial.modules.knowledge.adapters.connectors:ZendeskGuideConnector` |
| `knowledge.data.approved_answers` | Approved answers | الإجابات المعتمدة | stub | `table:approved_answers` |
| `knowledge.data.chunks` | Document chunks | مقاطع المستندات | stub | `table:kb_chunks` |
| `knowledge.data.collections` | Knowledge collections | مجموعات المعرفة | stub | `table:kb_collections` |
| `knowledge.data.document_versions` | Document versions | إصدارات المستندات | stub | `table:kb_document_versions` |
| `knowledge.data.documents` | Knowledge documents | مستندات المعرفة | stub | `table:kb_documents` |
| `knowledge.data.file_deletions` | Files waiting to be removed | ملفات تنتظر الحذف | stub | `table:kb_file_deletions` |
| `knowledge.data.vectors` | Knowledge vectors | متجهات المعرفة | stub | `table:kb_vectors` |
| `knowledge.document.refresh` | Refresh a document | تحديث مستند | wired | `py:kazsocial.modules.knowledge.services.admin:KnowledgeAdminService.refresh` |
| `knowledge.document.remove` | Remove a document | حذف مستند | wired | `py:kazsocial.modules.knowledge.services.admin:KnowledgeAdminService.remove_document` |
| `knowledge.document.version` | Document versions for changes | إصدار المستند للتغيير | wired | `py:kazsocial.modules.knowledge.services.admin:KnowledgeAdminService.version` |
| `knowledge.embeddings` | Knowledge embeddings | التمثيلات المتجهية للمعرفة | wired | `py:kazsocial.modules.knowledge.services.ingest:IngestService.embed` |
| `knowledge.expiry` | Knowledge expiry | انتهاء صلاحية المعرفة | wired | `py:kazsocial.modules.knowledge.services.lifecycle:KnowledgeLifecycle.expire_due` |
| `knowledge.expiry.reminders` | Expiry reminders | التذكير بانتهاء الصلاحية | stub | `py:kazsocial.modules.knowledge.services.lifecycle:KnowledgeLifecycle.remind_owners` |
| `knowledge.files.removal` | Removing the files of deleted documents | حذف ملفات المستندات المحذوفة | wired | `py:kazsocial.modules.knowledge.services.lifecycle:KnowledgeLifecycle.remove_deleted_files` |
| `knowledge.index.azure_ai_search` | Knowledge index on Azure AI Search | فهرس المعرفة على Azure AI Search | stub | `py:kazsocial.modules.knowledge.adapters.search_engines:AzureAISearchIndex` |
| `knowledge.index.elasticsearch` | Knowledge index on Elasticsearch | فهرس المعرفة على Elasticsearch | stub | `py:kazsocial.modules.knowledge.adapters.search_engines:ElasticsearchIndex` |
| `knowledge.index.opensearch` | Knowledge index on OpenSearch | فهرس المعرفة على OpenSearch | stub | `py:kazsocial.modules.knowledge.adapters.search_engines:OpenSearchIndex` |
| `knowledge.index.vector_store` | Knowledge index on the vector store | فهرس المعرفة على مخزن المتجهات | stub | `py:kazsocial.modules.knowledge.adapters.search_engines:VectorStoreIndex` |
| `knowledge.ingest.malware_scan` | Malware scan before reading | فحص البرمجيات الخبيثة قبل القراءة | wired | `py:kazsocial.modules.knowledge.services.ingest:IngestService.scan` |
| `knowledge.ingest.ocr` | Arabic OCR | التعرّف الضوئي على النص العربي | stub | `py:kazsocial.modules.knowledge.services.ingest:IngestService.recognise` |
| `knowledge.ingest.parse` | Document parsing | قراءة المستندات | wired | `py:kazsocial.modules.knowledge.services.ingest:IngestService.parse` |
| `knowledge.ingest.sitemap` | Sitemap crawl | الزحف عبر خريطة الموقع | stub | `py:kazsocial.modules.knowledge.services.ingest:IngestService.crawl_sitemap` |
| `knowledge.ingest.sync` | Connector sync | مزامنة الموصلات | stub | `py:kazsocial.modules.knowledge.services.ingest:IngestService.sync_source` |
| `knowledge.ingest.upload` | Document upload | رفع المستندات | wired | `py:kazsocial.modules.knowledge.services.ingest:IngestService.upload` |
| `knowledge.ingest.web_page` | Web page import | استيراد صفحات الويب | wired | `py:kazsocial.modules.knowledge.services.ingest:IngestService.import_page` |
| `knowledge.ocr.aws_textract` | Amazon Textract | خدمة Amazon Textract | stub | `py:kazsocial.modules.knowledge.adapters.ocr:AwsTextractOcr` |
| `knowledge.ocr.azure` | Azure AI Document Intelligence Read | القراءة عبر Azure AI Document Intelligence | stub | `py:kazsocial.modules.knowledge.adapters.ocr:AzureReadOcr` |
| `knowledge.ocr.easyocr` | EasyOCR | التعرّف الضوئي عبر EasyOCR | stub | `py:kazsocial.modules.knowledge.adapters.ocr:EasyOcr` |
| `knowledge.ocr.google` | Google Cloud Vision OCR | التعرّف الضوئي عبر Google Cloud Vision | stub | `py:kazsocial.modules.knowledge.adapters.ocr:GoogleVisionOcr` |
| `knowledge.ocr.mistral` | Mistral OCR | التعرّف الضوئي عبر Mistral OCR | stub | `py:kazsocial.modules.knowledge.adapters.ocr:MistralOcr` |
| `knowledge.ocr.model` | Text recognition by a vision model | التعرّف على النص بنموذج رؤية | stub | `py:kazsocial.modules.knowledge.adapters.ocr:ModelOcr` |
| `knowledge.ocr.paddle` | PaddleOCR | التعرّف الضوئي عبر PaddleOCR | stub | `py:kazsocial.modules.knowledge.adapters.ocr:PaddleOcr` |
| `knowledge.ocr.tesseract` | Tesseract OCR | التعرّف الضوئي عبر Tesseract | stub | `py:kazsocial.modules.knowledge.adapters.ocr:TesseractOcr` |
| `knowledge.parser.azure_document_intelligence` | Azure AI Document Intelligence layout | تحليل التخطيط عبر Azure AI Document Intelligence | stub | `py:kazsocial.modules.knowledge.adapters.parsers:AzureLayoutParser` |
| `knowledge.parser.csv` | CSV reader | قارئ جداول CSV | wired | `py:kazsocial.modules.knowledge.adapters.parsers:CsvParser` |
| `knowledge.parser.docling` | Docling | مكتبة Docling | stub | `py:kazsocial.modules.knowledge.adapters.parsers:DoclingParser` |
| `knowledge.parser.docx` | Word reader | قارئ مستندات Word | wired | `py:kazsocial.modules.knowledge.adapters.parsers:DocxParser` |
| `knowledge.parser.email` | Email reader | قارئ رسائل البريد الإلكتروني | stub | `py:kazsocial.modules.knowledge.adapters.parsers:EmailParser` |
| `knowledge.parser.epub` | E-book reader | قارئ الكتب الإلكترونية | stub | `py:kazsocial.modules.knowledge.adapters.parsers:EpubParser` |
| `knowledge.parser.google_document_ai` | Google Document AI layout | تحليل التخطيط عبر Google Document AI | stub | `py:kazsocial.modules.knowledge.adapters.parsers:GoogleDocumentAiParser` |
| `knowledge.parser.html` | Web page reader | قارئ صفحات الويب | wired | `py:kazsocial.modules.knowledge.adapters.parsers:HtmlParser` |
| `knowledge.parser.json` | JSON reader | قارئ ملفات JSON | wired | `py:kazsocial.modules.knowledge.adapters.parsers:JsonParser` |
| `knowledge.parser.legacy_office` | Older Office files reader | قارئ ملفات Office القديمة | stub | `py:kazsocial.modules.knowledge.adapters.parsers:LegacyOfficeParser` |
| `knowledge.parser.llamaparse` | LlamaParse | خدمة LlamaParse | stub | `py:kazsocial.modules.knowledge.adapters.parsers:LlamaParseParser` |
| `knowledge.parser.markdown` | Markdown reader | قارئ نصوص Markdown | wired | `py:kazsocial.modules.knowledge.adapters.parsers:MarkdownParser` |
| `knowledge.parser.opendocument` | OpenDocument reader | قارئ مستندات OpenDocument | stub | `py:kazsocial.modules.knowledge.adapters.parsers:OpenDocumentParser` |
| `knowledge.parser.pdf` | PDF reader | قارئ ملفات PDF | wired | `py:kazsocial.modules.knowledge.adapters.parsers:PdfParser` |
| `knowledge.parser.pptx` | PowerPoint reader | قارئ عروض PowerPoint | stub | `py:kazsocial.modules.knowledge.adapters.parsers:PptxParser` |
| `knowledge.parser.rtf` | Rich text reader | قارئ النصوص المنسّقة RTF | stub | `py:kazsocial.modules.knowledge.adapters.parsers:RtfParser` |
| `knowledge.parser.text` | Plain text reader | قارئ النصوص العادية | wired | `py:kazsocial.modules.knowledge.adapters.parsers:TextParser` |
| `knowledge.parser.tika` | Apache Tika | خادم Apache Tika | stub | `py:kazsocial.modules.knowledge.adapters.parsers:TikaParser` |
| `knowledge.parser.unstructured` | Unstructured | مكتبة Unstructured | stub | `py:kazsocial.modules.knowledge.adapters.parsers:UnstructuredParser` |
| `knowledge.parser.xlsx` | Excel reader | قارئ مصنفات Excel | stub | `py:kazsocial.modules.knowledge.adapters.parsers:XlsxParser` |
| `knowledge.reindex` | Reindexing | إعادة الفهرسة | wired | `py:kazsocial.modules.knowledge.services.ingest:IngestService.reindex` |
| `knowledge.retention` | Knowledge retention | الاحتفاظ بالمعرفة | stub | `py:kazsocial.modules.knowledge.services.lifecycle:KnowledgeLifecycle.apply_retention` |
| `knowledge.search` | Hybrid knowledge search | البحث المختلط في المعرفة | wired | `py:kazsocial.modules.knowledge.services.search:KnowledgeSearch.search` |
| `knowledge.search.fenced_context` | Knowledge read as data | المعرفة المقروءة بوصفها بيانات | wired | `py:kazsocial.modules.knowledge.services.search:KnowledgeSearch.as_fenced` |
| `knowledge.search.mode.full_text` | Search: Words | البحث: بالكلمات | wired | `py:kazsocial.modules.knowledge.ports:SearchMode.FULL_TEXT` |
| `knowledge.search.mode.hybrid` | Search: Words and meaning | البحث: بالكلمات والمعنى | wired | `py:kazsocial.modules.knowledge.ports:SearchMode.HYBRID` |
| `knowledge.search.mode.vector` | Search: Meaning | البحث: بالمعنى | wired | `py:kazsocial.modules.knowledge.ports:SearchMode.VECTOR` |
| `knowledge.search.rerank` | Knowledge reranking | إعادة ترتيب نتائج المعرفة | wired | `py:kazsocial.modules.knowledge.services.search:KnowledgeSearch.rerank` |
| `knowledge.store.in_memory` | Knowledge in the process | المعرفة داخل العملية | stub | `py:kazsocial.modules.knowledge.adapters.in_memory:InMemoryKnowledgeStore` |
| `knowledge.store.postgres` | Knowledge in Postgres | المعرفة في Postgres | wired | `py:kazsocial.modules.knowledge.adapters.postgres:PostgresKnowledgeStore` |
| `knowledge.versions` | Document versions | إصدارات المستندات | wired | `py:kazsocial.modules.knowledge.services.ingest:IngestService.new_version` |
| `knowledge.versions.compare` | Version comparison | مقارنة الإصدارات | wired | `py:kazsocial.modules.knowledge.services.lifecycle:KnowledgeLifecycle.compare_versions` |
| `knowledge.versions.restore` | Version restore | استعادة إصدار | wired | `py:kazsocial.modules.knowledge.services.lifecycle:KnowledgeLifecycle.restore_version` |

## models

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `model.accounting` | Token accounting | محاسبة الرموز | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.settle` |
| `model.admin.budget.remove` | Remove a model spending limit | حذف حد إنفاق النماذج | wired | `py:kazsocial.modules.models.services.admin:ModelAdminService.remove_budget` |
| `model.admin.budget.save` | Set a model spending limit | ضبط حد إنفاق النماذج | wired | `py:kazsocial.modules.models.services.admin:ModelAdminService.save_budget` |
| `model.admin.provider.add` | Add a model provider | إضافة مزوّد نماذج | wired | `py:kazsocial.modules.models.services.admin:ModelAdminService.add_provider` |
| `model.admin.provider.change` | Change a model provider | تغيير مزوّد نماذج | wired | `py:kazsocial.modules.models.services.admin:ModelAdminService.change_provider` |
| `model.admin.provider.remove` | Remove a model provider | حذف مزوّد نماذج | wired | `py:kazsocial.modules.models.services.admin:ModelAdminService.remove_provider` |
| `model.admin.provider.test` | Test a model provider | اختبار مزوّد نماذج | wired | `py:kazsocial.modules.models.services.admin:ModelAdminService.test_provider` |
| `model.admin.route.remove` | Remove a job's models | حذف نماذج مهمة | wired | `py:kazsocial.modules.models.services.admin:ModelAdminService.remove_route` |
| `model.admin.route.set` | Choose the models of a job | اختيار نماذج مهمة | wired | `py:kazsocial.modules.models.services.admin:ModelAdminService.set_route` |
| `model.admin.versions` | Model settings versions | إصدارات إعدادات النماذج | wired | `py:kazsocial.modules.models.services.admin:ModelAdminService.versions` |
| `model.budgets` | Model budgets per tenant | ميزانيات النماذج لكل جهة | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.reserve_budget` |
| `model.capabilities` | Model capabilities | قدرات النماذج | stub | `py:kazsocial.modules.models.ports:ModelCapability` |
| `model.circuit_breaker` | Circuit breaker for failing providers | قاطع الدائرة للمزوّدين المتعثرين | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.breaker_open` |
| `model.data.budgets` | Model budgets | ميزانيات النماذج | stub | `table:model_budgets` |
| `model.data.providers` | Model providers | مزوّدو النماذج | stub | `table:model_providers` |
| `model.data.routes` | Model routes | مسارات النماذج | stub | `table:model_routes` |
| `model.data.usage` | Model usage | استهلاك النماذج | stub | `table:model_usage` |
| `model.gateway.complete` | Routed chat completions | إكمال المحادثة الموجَّه | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.complete` |
| `model.gateway.embed` | Routed embeddings | التمثيلات المتجهية الموجَّهة | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.embed` |
| `model.gateway.images` | Routed image generation | توليد الصور الموجَّه | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.generate_image` |
| `model.gateway.rerank` | Routed reranking | إعادة الترتيب الموجَّهة | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.rerank` |
| `model.gateway.speech` | Routed text to speech | تحويل النص إلى كلام الموجَّه | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.synthesise` |
| `model.gateway.transcribe` | Routed speech to text | تحويل الكلام إلى نص الموجَّه | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.transcribe` |
| `model.health` | Provider health | حالة المزوّدين | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.provider_health` |
| `model.language.cld3` | CLD3 language detection | تحديد اللغة بمكتبة CLD3 | stub | `py:kazsocial.modules.models.adapters.language:Cld3LanguageDetector` |
| `model.language.fasttext` | fastText language identification | تحديد اللغة بنموذج fastText | stub | `py:kazsocial.modules.models.adapters.language:FastTextLanguageDetector` |
| `model.language.lingua` | Lingua language detection | تحديد اللغة بمكتبة Lingua | stub | `py:kazsocial.modules.models.adapters.language:LinguaLanguageDetector` |
| `model.language.model` | Language and dialect by a model | تحديد اللغة واللهجة بنموذج | stub | `py:kazsocial.modules.models.adapters.language:ModelLanguageDetector` |
| `model.language.script` | Language by script | تحديد اللغة من نوع الحروف | wired | `py:kazsocial.modules.models.adapters.language:ScriptLanguageDetector` |
| `model.policy.local_only` | Local-only mode | وضع النماذج المحلية فقط | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.local_only` |
| `model.policy.pii_redaction` | Personal data hidden from outside models | إخفاء البيانات الشخصية عن النماذج الخارجية | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.redact_for_outside` |
| `model.policy.residency` | Processing region | منطقة المعالجة | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.enforce_residency` |
| `model.pricing` | Model prices | أسعار النماذج | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.price` |
| `model.prompt_caching` | Prompt caching | التخزين المؤقت للتعليمات | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.apply_cache_hints` |
| `model.provider.anthropic` | Anthropic Claude | نماذج Claude من Anthropic | stub | `py:kazsocial.modules.models.adapters.anthropic:AnthropicProvider` |
| `model.provider.anthropic.complete` | Anthropic Claude chat | المحادثة مع Claude | wired | `py:kazsocial.modules.models.adapters.anthropic:AnthropicProvider.complete` |
| `model.provider.aws_bedrock` | Amazon Bedrock | منصة Amazon Bedrock | stub | `py:kazsocial.modules.models.adapters.aws_bedrock:BedrockProvider` |
| `model.provider.aws_speech` | Amazon Transcribe and Polly | خدمتا Amazon Transcribe وPolly | stub | `py:kazsocial.modules.models.adapters.aws_speech:AwsSpeechProvider` |
| `model.provider.azure_ai_foundry` | Azure AI Foundry models | نماذج Azure AI Foundry | stub | `py:kazsocial.modules.models.adapters.azure_ai_foundry:AzureAIFoundryProvider` |
| `model.provider.azure_openai` | Azure OpenAI | خدمة Azure OpenAI | stub | `py:kazsocial.modules.models.adapters.azure_openai:AzureOpenAIProvider` |
| `model.provider.azure_speech` | Azure AI Speech | خدمة Azure AI Speech | stub | `py:kazsocial.modules.models.adapters.azure_speech:AzureSpeechProvider` |
| `model.provider.cerebras` | Cerebras | منصة Cerebras | stub | `py:kazsocial.modules.models.adapters.cerebras:CerebrasProvider` |
| `model.provider.cohere` | Cohere | نماذج Cohere | stub | `py:kazsocial.modules.models.adapters.cohere:CohereProvider` |
| `model.provider.deepgram` | Deepgram | خدمة Deepgram | stub | `py:kazsocial.modules.models.adapters.deepgram:DeepgramProvider` |
| `model.provider.deepseek` | DeepSeek | نماذج DeepSeek | stub | `py:kazsocial.modules.models.adapters.deepseek:DeepSeekProvider` |
| `model.provider.elevenlabs` | ElevenLabs | خدمة ElevenLabs | stub | `py:kazsocial.modules.models.adapters.elevenlabs:ElevenLabsProvider` |
| `model.provider.faster_whisper` | Local speech to text (faster-whisper) | تحويل الكلام إلى نص محليًا (faster-whisper) | stub | `py:kazsocial.modules.models.adapters.faster_whisper:FasterWhisperProvider` |
| `model.provider.fireworks` | Fireworks AI | منصة Fireworks AI | stub | `py:kazsocial.modules.models.adapters.fireworks:FireworksProvider` |
| `model.provider.google_gemini` | Google Gemini API | واجهة Gemini من Google | stub | `py:kazsocial.modules.models.adapters.google_gemini:GeminiProvider` |
| `model.provider.google_gemini.complete` | Gemini chat | المحادثة مع Gemini | wired | `py:kazsocial.modules.models.adapters.google_gemini:GeminiProvider.complete` |
| `model.provider.google_gemini.embed` | Gemini embeddings | التمثيلات المتجهية من Gemini | wired | `py:kazsocial.modules.models.adapters.google_gemini:GeminiProvider.embed` |
| `model.provider.google_speech` | Google Cloud speech | خدمات الكلام في Google Cloud | stub | `py:kazsocial.modules.models.adapters.google_speech:GoogleSpeechProvider` |
| `model.provider.google_vertex` | Google Vertex AI | منصة Vertex AI من Google | stub | `py:kazsocial.modules.models.adapters.google_vertex:VertexAIProvider` |
| `model.provider.groq` | Groq | منصة Groq | stub | `py:kazsocial.modules.models.adapters.groq:GroqProvider` |
| `model.provider.hf_inference` | Hugging Face Inference Providers | مزوّدو الاستدلال في Hugging Face | stub | `py:kazsocial.modules.models.adapters.hf_inference:HuggingFaceInferenceProvider` |
| `model.provider.hf_tei` | Hugging Face TEI | خادم Hugging Face للتمثيلات المتجهية | stub | `py:kazsocial.modules.models.adapters.hf_tei:HuggingFaceTEIProvider` |
| `model.provider.hf_tgi` | Hugging Face TGI | خادم Hugging Face لتوليد النصوص | stub | `py:kazsocial.modules.models.adapters.hf_tgi:HuggingFaceTGIProvider` |
| `model.provider.ibm_watsonx` | IBM watsonx.ai | منصة IBM watsonx.ai | stub | `py:kazsocial.modules.models.adapters.ibm_watsonx:WatsonxProvider` |
| `model.provider.jina` | Jina AI | نماذج Jina AI | stub | `py:kazsocial.modules.models.adapters.jina:JinaProvider` |
| `model.provider.llamacpp` | llama.cpp server | خادم llama.cpp | stub | `py:kazsocial.modules.models.adapters.llamacpp:LlamaCppProvider` |
| `model.provider.lmstudio` | LM Studio | برنامج LM Studio | stub | `py:kazsocial.modules.models.adapters.lmstudio:LMStudioProvider` |
| `model.provider.mistral` | Mistral AI | نماذج Mistral AI | stub | `py:kazsocial.modules.models.adapters.mistral:MistralProvider` |
| `model.provider.nvidia_nim` | NVIDIA NIM | خدمات NVIDIA NIM | stub | `py:kazsocial.modules.models.adapters.nvidia_nim:NvidiaNimProvider` |
| `model.provider.oci_genai` | Oracle Cloud Generative AI | خدمة Oracle Cloud للذكاء التوليدي | stub | `py:kazsocial.modules.models.adapters.oci_genai:OciGenerativeAIProvider` |
| `model.provider.ollama` | Ollama (local) | Ollama (محلي) | wired | `py:kazsocial.modules.models.adapters.ollama:OllamaProvider` |
| `model.provider.openai` | OpenAI | نماذج OpenAI | stub | `py:kazsocial.modules.models.adapters.openai:OpenAIProvider` |
| `model.provider.openai_compatible` | Any OpenAI-compatible endpoint | أي خدمة متوافقة مع واجهة OpenAI | stub | `py:kazsocial.modules.models.adapters.openai_compatible:OpenAICompatibleProvider` |
| `model.provider.openai_compatible.complete` | OpenAI-compatible chat | المحادثة عبر خدمة متوافقة مع OpenAI | wired | `py:kazsocial.modules.models.adapters.openai_compatible:OpenAICompatibleProvider.complete` |
| `model.provider.openai_compatible.embed` | OpenAI-compatible embeddings | التمثيلات المتجهية عبر خدمة متوافقة مع OpenAI | wired | `py:kazsocial.modules.models.adapters.openai_compatible:OpenAICompatibleProvider.embed` |
| `model.provider.openrouter` | OpenRouter | منصة OpenRouter | stub | `py:kazsocial.modules.models.adapters.openrouter:OpenRouterProvider` |
| `model.provider.perplexity` | Perplexity Sonar | نماذج Sonar من Perplexity | stub | `py:kazsocial.modules.models.adapters.perplexity:PerplexityProvider` |
| `model.provider.piper` | Local text to speech (Piper) | تحويل النص إلى كلام محليًا (Piper) | stub | `py:kazsocial.modules.models.adapters.piper:PiperProvider` |
| `model.provider.qwen_dashscope` | Qwen (Alibaba Cloud Model Studio) | نماذج Qwen عبر Alibaba Cloud | stub | `py:kazsocial.modules.models.adapters.qwen_dashscope:QwenDashScopeProvider` |
| `model.provider.sentence_transformers` | Local embeddings (Sentence Transformers) | تمثيلات متجهية محلية (Sentence Transformers) | stub | `py:kazsocial.modules.models.adapters.sentence_transformers:SentenceTransformersProvider` |
| `model.provider.stability` | Stability AI | نماذج Stability AI | stub | `py:kazsocial.modules.models.adapters.stability:StabilityProvider` |
| `model.provider.together` | Together AI | منصة Together AI | stub | `py:kazsocial.modules.models.adapters.together:TogetherProvider` |
| `model.provider.vllm` | vLLM server | خادم vLLM | stub | `py:kazsocial.modules.models.adapters.vllm:VLLMProvider` |
| `model.provider.voyage` | Voyage AI | نماذج Voyage AI | stub | `py:kazsocial.modules.models.adapters.voyage:VoyageProvider` |
| `model.provider.xai` | xAI Grok | نماذج Grok من xAI | stub | `py:kazsocial.modules.models.adapters.xai:XAIProvider` |
| `model.residency` | Processing region choices | خيارات منطقة المعالجة | stub | `py:kazsocial.modules.models.ports:Residency` |
| `model.retry_policy` | Retry policy | سياسة إعادة المحاولة | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.retry_policy` |
| `model.role.agent` | Model role: Planning and tool use | دور النموذج: التخطيط واستخدام الأدوات | stub | `py:kazsocial.modules.models.ports:ModelRole.AGENT` |
| `model.role.classification` | Model role: Classification | دور النموذج: التصنيف | stub | `py:kazsocial.modules.models.ports:ModelRole.CLASSIFICATION` |
| `model.role.drafting` | Model role: Drafting posts | دور النموذج: صياغة المنشورات | stub | `py:kazsocial.modules.models.ports:ModelRole.DRAFTING` |
| `model.role.embeddings` | Model role: Embeddings | دور النموذج: التمثيلات المتجهية | stub | `py:kazsocial.modules.models.ports:ModelRole.EMBEDDINGS` |
| `model.role.extraction` | Model role: Fact extraction | دور النموذج: استخراج الحقائق | stub | `py:kazsocial.modules.models.ports:ModelRole.EXTRACTION` |
| `model.role.image_generation` | Model role: Image generation | دور النموذج: توليد الصور | stub | `py:kazsocial.modules.models.ports:ModelRole.IMAGE_GENERATION` |
| `model.role.judging` | Model role: Evaluation judge | دور النموذج: التحكيم في التقييمات | stub | `py:kazsocial.modules.models.ports:ModelRole.JUDGING` |
| `model.role.moderation` | Model role: Moderation | دور النموذج: الإشراف على المحتوى | stub | `py:kazsocial.modules.models.ports:ModelRole.MODERATION` |
| `model.role.ocr` | Model role: Reading text in images | دور النموذج: قراءة النص في الصور | stub | `py:kazsocial.modules.models.ports:ModelRole.OCR` |
| `model.role.replying` | Model role: Replying | دور النموذج: كتابة الردود | stub | `py:kazsocial.modules.models.ports:ModelRole.REPLYING` |
| `model.role.reranking` | Model role: Reranking | دور النموذج: إعادة الترتيب | stub | `py:kazsocial.modules.models.ports:ModelRole.RERANKING` |
| `model.role.reviewing` | Model role: Draft review | دور النموذج: مراجعة المسودات | stub | `py:kazsocial.modules.models.ports:ModelRole.REVIEWING` |
| `model.role.speech_to_text` | Model role: Speech to text | دور النموذج: تحويل الكلام إلى نص | stub | `py:kazsocial.modules.models.ports:ModelRole.SPEECH_TO_TEXT` |
| `model.role.summarisation` | Model role: Summarisation | دور النموذج: التلخيص | stub | `py:kazsocial.modules.models.ports:ModelRole.SUMMARISATION` |
| `model.role.text_to_speech` | Model role: Text to speech | دور النموذج: تحويل النص إلى كلام | stub | `py:kazsocial.modules.models.ports:ModelRole.TEXT_TO_SPEECH` |
| `model.role.translation` | Model role: Translation | دور النموذج: الترجمة | stub | `py:kazsocial.modules.models.ports:ModelRole.TRANSLATION` |
| `model.role.vision` | Model role: Image understanding | دور النموذج: فهم الصور | stub | `py:kazsocial.modules.models.ports:ModelRole.VISION` |
| `model.routing` | Model routing per tenant | توجيه النماذج لكل جهة | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.resolve_route` |
| `model.routing.fallback_notice` | Fallback notice | التنبيه عند استخدام البديل | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.notify_fallback` |
| `model.routing.fallbacks` | Model fallbacks | النماذج البديلة | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.call_with_fallbacks` |
| `model.routing.test` | Route test | اختبار المسار | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.test_route` |
| `model.store.postgres` | Model settings and usage in Postgres | إعدادات النماذج واستهلاكها في Postgres | wired | `py:kazsocial.modules.models.adapters.store:PostgresModelStore` |
| `model.streaming` | Streaming answers | الإجابات المتدفقة | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.stream` |
| `model.structured_output` | Structured output | المخرجات المنظَّمة | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.validate_structured` |
| `model.token_counting` | Token counting | عدّ الرموز | stub | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.count_tokens` |
| `model.usage_report` | Model usage report | تقرير استهلاك النماذج | wired | `py:kazsocial.modules.models.services.model_gateway:ModelGateway.usage_report` |

## tools

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `tool.approved_answers` | Approved answers | الإجابات المعتمدة | stub | `py:kazsocial.modules.tools.adapters.approved_answers:ApprovedAnswersTool` |
| `tool.calculator` | Calculator | الآلة الحاسبة | stub | `py:kazsocial.modules.tools.adapters.calculator:CalculatorTool` |
| `tool.crm.dynamics365` | CRM: Microsoft Dynamics 365 | إدارة العملاء: Microsoft Dynamics 365 | stub | `py:kazsocial.modules.tools.adapters.crm:Dynamics365Crm` |
| `tool.crm.hubspot` | CRM: HubSpot | إدارة العملاء: HubSpot | stub | `py:kazsocial.modules.tools.adapters.crm:HubSpotCrm` |
| `tool.crm.salesforce` | CRM: Salesforce | إدارة العملاء: Salesforce | stub | `py:kazsocial.modules.tools.adapters.crm:SalesforceCrm` |
| `tool.crm.zoho` | CRM: Zoho | إدارة العملاء: Zoho | stub | `py:kazsocial.modules.tools.adapters.crm:ZohoCrm` |
| `tool.dates.hijri` | Hijri and Gregorian dates | التاريخ الهجري والميلادي | stub | `py:kazsocial.modules.tools.adapters.dates:HijriDateTool` |
| `tool.draft_reply` | Draft a reply | صياغة رد | stub | `py:kazsocial.modules.tools.adapters.shared:DraftReplyTool` |
| `tool.escalate` | Hand to a person | الإحالة إلى شخص | wired | `py:kazsocial.modules.tools.adapters.escalate:EscalateTool` |
| `tool.image_describe.aws` | Describe a picture: Amazon Rekognition | وصف صورة: Amazon Rekognition | stub | `py:kazsocial.modules.tools.adapters.image_describe:RekognitionDescriber` |
| `tool.image_describe.azure` | Describe a picture: Azure AI Vision | وصف صورة: Azure AI Vision | stub | `py:kazsocial.modules.tools.adapters.image_describe:AzureVisionDescriber` |
| `tool.image_describe.google` | Describe a picture: Google Cloud Vision | وصف صورة: Google Cloud Vision | stub | `py:kazsocial.modules.tools.adapters.image_describe:GoogleVisionDescriber` |
| `tool.image_describe.model` | Describe a picture with a vision model | وصف صورة بنموذج رؤية | stub | `py:kazsocial.modules.tools.adapters.image_describe:ModelImageDescriber` |
| `tool.image_generate` | Make a picture | إنشاء صورة | stub | `py:kazsocial.modules.tools.adapters.image_generate:ImageGenerateTool` |
| `tool.image_text` | Read the text in a picture | قراءة النص في صورة | stub | `py:kazsocial.modules.tools.adapters.image_text:ImageTextTool` |
| `tool.knowledge_search` | Knowledge search | البحث في المعرفة | wired | `py:kazsocial.modules.tools.adapters.knowledge_search:KnowledgeSearchTool` |
| `tool.mcp.http` | MCP server over HTTP | خادم MCP عبر HTTP | stub | `py:kazsocial.modules.tools.adapters.mcp:McpHttpClient` |
| `tool.mcp.sse` | MCP server over SSE (older) | خادم MCP عبر SSE (قديم) | stub | `py:kazsocial.modules.tools.adapters.mcp:McpSseClient` |
| `tool.mcp.stdio` | Local MCP server | خادم MCP محلي | stub | `py:kazsocial.modules.tools.adapters.mcp:McpStdioClient` |
| `tool.mcp_store.postgres` | MCP servers in Postgres | خوادم MCP في Postgres | stub | `py:kazsocial.modules.tools.adapters.mcp_store:PostgresMcpServerStore` |
| `tool.memory_recall` | Audience memory recall | استرجاع ذاكرة الجمهور | wired | `py:kazsocial.modules.tools.adapters.memory_recall:MemoryRecallTool` |
| `tool.person` | Look up a person | البحث عن شخص | stub | `py:kazsocial.modules.tools.adapters.shared:LookupPersonTool` |
| `tool.read` | Read a conversation | قراءة محادثة | wired | `py:kazsocial.modules.tools.adapters.shared:ReadConversationTool` |
| `tool.read_url.browser` | Read a web page in a browser | قراءة صفحة ويب في متصفح | stub | `py:kazsocial.modules.tools.adapters.read_url:BrowserUrlReader` |
| `tool.read_url.firecrawl` | Read a web page with Firecrawl | قراءة صفحة ويب عبر Firecrawl | stub | `py:kazsocial.modules.tools.adapters.read_url:FirecrawlUrlReader` |
| `tool.read_url.pinned` | Read a web page | قراءة صفحة ويب | stub | `py:kazsocial.modules.tools.adapters.read_url:PinnedUrlReader` |
| `tool.search_posts` | Search our own posts | البحث في منشوراتنا | stub | `py:kazsocial.modules.tools.adapters.shared:SearchOwnPostsTool` |
| `tool.ticketing.freshdesk` | Tickets: Freshdesk | التذاكر: Freshdesk | stub | `py:kazsocial.modules.tools.adapters.ticketing:FreshdeskTicketing` |
| `tool.ticketing.jira_service_management` | Tickets: Jira Service Management | التذاكر: Jira Service Management | stub | `py:kazsocial.modules.tools.adapters.ticketing:JiraServiceManagementTicketing` |
| `tool.ticketing.servicenow` | Tickets: ServiceNow | التذاكر: ServiceNow | stub | `py:kazsocial.modules.tools.adapters.ticketing:ServiceNowTicketing` |
| `tool.ticketing.zendesk` | Tickets: Zendesk | التذاكر: Zendesk | stub | `py:kazsocial.modules.tools.adapters.ticketing:ZendeskTicketing` |
| `tool.translate.aws` | Translation: Amazon Translate | الترجمة: Amazon Translate | stub | `py:kazsocial.modules.tools.adapters.translate:AwsTranslator` |
| `tool.translate.azure` | Translation: Azure AI Translator | الترجمة: Azure AI Translator | stub | `py:kazsocial.modules.tools.adapters.translate:AzureTranslator` |
| `tool.translate.deepl` | Translation: DeepL | الترجمة: DeepL | stub | `py:kazsocial.modules.tools.adapters.translate:DeepLTranslator` |
| `tool.translate.google` | Translation: Google Cloud | الترجمة: Google Cloud | stub | `py:kazsocial.modules.tools.adapters.translate:GoogleTranslator` |
| `tool.translate.libretranslate` | Translation: LibreTranslate (local) | الترجمة: LibreTranslate (محلي) | stub | `py:kazsocial.modules.tools.adapters.translate:LibreTranslator` |
| `tool.translate.model` | Translation by a model | الترجمة بنموذج | stub | `py:kazsocial.modules.tools.adapters.translate:ModelTranslator` |
| `tool.web_search.bing` | Web search: Bing | البحث في الويب: Bing | stub | `py:kazsocial.modules.tools.adapters.web_search:BingSearch` |
| `tool.web_search.brave` | Web search: Brave | البحث في الويب: Brave | stub | `py:kazsocial.modules.tools.adapters.web_search:BraveSearch` |
| `tool.web_search.exa` | Web search: Exa | البحث في الويب: Exa | stub | `py:kazsocial.modules.tools.adapters.web_search:ExaSearch` |
| `tool.web_search.google_pse` | Web search: Google Programmable Search | البحث في الويب: بحث Google القابل للبرمجة | stub | `py:kazsocial.modules.tools.adapters.web_search:GooglePseSearch` |
| `tool.web_search.searxng` | Web search: SearXNG | البحث في الويب: SearXNG | stub | `py:kazsocial.modules.tools.adapters.web_search:SearxngSearch` |
| `tool.web_search.tavily` | Web search: Tavily | البحث في الويب: Tavily | stub | `py:kazsocial.modules.tools.adapters.web_search:TavilySearch` |

## moderation

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `moderation.blocklist.domains` | Blocklist: Domains | قائمة حظر: نطاقات | stub | `py:kazsocial.modules.moderation.ports:BlocklistKind.DOMAINS` |
| `moderation.blocklist.hashtags` | Blocklist: Hashtags | قائمة حظر: وسوم | stub | `py:kazsocial.modules.moderation.ports:BlocklistKind.HASHTAGS` |
| `moderation.blocklist.phrases` | Blocklist: Phrases | قائمة حظر: عبارات | stub | `py:kazsocial.modules.moderation.ports:BlocklistKind.PHRASES` |
| `moderation.blocklist.users` | Blocklist: Never reply to these accounts | قائمة حظر: حسابات لا يُرد عليها أبدًا | stub | `py:kazsocial.modules.moderation.ports:BlocklistKind.USERS` |
| `moderation.blocklist.words` | Blocklist: Words | قائمة حظر: كلمات | stub | `py:kazsocial.modules.moderation.ports:BlocklistKind.WORDS` |
| `moderation.blocklists` | Blocklists | قوائم الحظر | wired | `py:kazsocial.modules.moderation.services.blocklists:BlocklistService.save_list` |
| `moderation.blocklists.delete` | Remove a word list | إزالة قائمة كلمات | wired | `py:kazsocial.modules.moderation.services.blocklists:BlocklistService.delete_list` |
| `moderation.blocklists.edit` | Blocklist editing | تعديل قوائم الحظر | wired | `py:kazsocial.modules.moderation.services.blocklists:BlocklistService.add` |
| `moderation.blocklists.entries` | Read a word list | قراءة قائمة كلمات | wired | `py:kazsocial.modules.moderation.services.blocklists:BlocklistService.entries` |
| `moderation.blocklists.import` | Blocklist import | استيراد قوائم الحظر | stub | `py:kazsocial.modules.moderation.services.blocklists:BlocklistService.import_file` |
| `moderation.blocklists.match` | Blocklist matching | مطابقة قوائم الحظر | wired | `py:kazsocial.modules.moderation.services.blocklists:BlocklistService.match` |
| `moderation.blocklists.remove` | Remove words from a list | إزالة كلمات من قائمة | wired | `py:kazsocial.modules.moderation.services.blocklists:BlocklistService.remove` |
| `moderation.bots.heuristic` | Bot signals | مؤشرات الحسابات الآلية | wired | `py:kazsocial.modules.moderation.adapters.bots:HeuristicBotDetector` |
| `moderation.bots.model` | Bot check by a model | كشف الحسابات الآلية بنموذج | stub | `py:kazsocial.modules.moderation.adapters.bots:ModelBotDetector` |
| `moderation.check.abuse` | Moderation check: Abuse | فحص الإشراف: إساءة | stub | `py:kazsocial.modules.moderation.ports:Check.ABUSE` |
| `moderation.check.automation_undisclosed` | Moderation check: Does not say it is automated | فحص الإشراف: لا يذكر أنه آلي | stub | `py:kazsocial.modules.moderation.ports:Check.AUTOMATION_UNDISCLOSED` |
| `moderation.check.bot` | Moderation check: Automated account | فحص الإشراف: حساب آلي | stub | `py:kazsocial.modules.moderation.ports:Check.BOT` |
| `moderation.check.child_safety` | Moderation check: Child safety | فحص الإشراف: سلامة الأطفال | stub | `py:kazsocial.modules.moderation.ports:Check.CHILD_SAFETY` |
| `moderation.check.claims_needing_approval` | Moderation check: Claims that need approval | فحص الإشراف: ادعاءات تحتاج إلى اعتماد | stub | `py:kazsocial.modules.moderation.ports:Check.CLAIMS_NEEDING_APPROVAL` |
| `moderation.check.confidential_leak` | Moderation check: Internal information leak | فحص الإشراف: تسريب معلومات داخلية | stub | `py:kazsocial.modules.moderation.ports:Check.CONFIDENTIAL_LEAK` |
| `moderation.check.coordinated_campaign` | Moderation check: Coordinated campaign | فحص الإشراف: حملة منسقة | stub | `py:kazsocial.modules.moderation.ports:Check.COORDINATED_CAMPAIGN` |
| `moderation.check.crisis_signal` | Moderation check: Crisis signal | فحص الإشراف: مؤشر أزمة | stub | `py:kazsocial.modules.moderation.ports:Check.CRISIS_SIGNAL` |
| `moderation.check.defamation_risk` | Moderation check: Defamation risk | فحص الإشراف: خطر التشهير | stub | `py:kazsocial.modules.moderation.ports:Check.DEFAMATION_RISK` |
| `moderation.check.doxxing` | Moderation check: Exposing someone's details | فحص الإشراف: كشف بيانات شخص | stub | `py:kazsocial.modules.moderation.ports:Check.DOXXING` |
| `moderation.check.forbidden_subject` | Moderation check: Forbidden subject | فحص الإشراف: موضوع ممنوع | stub | `py:kazsocial.modules.moderation.ports:Check.FORBIDDEN_SUBJECT` |
| `moderation.check.general_assistant` | Moderation check: General assistant task | فحص الإشراف: مهمة مساعد عام | stub | `py:kazsocial.modules.moderation.ports:Check.GENERAL_ASSISTANT` |
| `moderation.check.harassment` | Moderation check: Harassment | فحص الإشراف: تحرش أو مضايقة | stub | `py:kazsocial.modules.moderation.ports:Check.HARASSMENT` |
| `moderation.check.hate` | Moderation check: Hate speech | فحص الإشراف: خطاب كراهية | stub | `py:kazsocial.modules.moderation.ports:Check.HATE` |
| `moderation.check.health_information` | Moderation check: Health information | فحص الإشراف: معلومات صحية | stub | `py:kazsocial.modules.moderation.ports:Check.HEALTH_INFORMATION` |
| `moderation.check.impersonation` | Moderation check: Impersonation | فحص الإشراف: انتحال شخصية | stub | `py:kazsocial.modules.moderation.ports:Check.IMPERSONATION` |
| `moderation.check.legal_threat` | Moderation check: Legal threat | فحص الإشراف: تهديد قانوني | stub | `py:kazsocial.modules.moderation.ports:Check.LEGAL_THREAT` |
| `moderation.check.link_safety` | Moderation check: Unsafe link | فحص الإشراف: رابط غير آمن | stub | `py:kazsocial.modules.moderation.ports:Check.LINK_SAFETY` |
| `moderation.check.media_inquiry` | Moderation check: Media inquiry | فحص الإشراف: استفسار إعلامي | stub | `py:kazsocial.modules.moderation.ports:Check.MEDIA_INQUIRY` |
| `moderation.check.off_brand` | Moderation check: Off brand | فحص الإشراف: لا يناسب هوية الجهة | stub | `py:kazsocial.modules.moderation.ports:Check.OFF_BRAND` |
| `moderation.check.pii_leak` | Moderation check: Personal data leak | فحص الإشراف: تسريب بيانات شخصية | stub | `py:kazsocial.modules.moderation.ports:Check.PII_LEAK` |
| `moderation.check.political_sensitivity` | Moderation check: Political sensitivity | فحص الإشراف: حساسية سياسية | stub | `py:kazsocial.modules.moderation.ports:Check.POLITICAL_SENSITIVITY` |
| `moderation.check.profanity_ar` | Moderation check: Arabic profanity | فحص الإشراف: ألفاظ نابية بالعربية | stub | `py:kazsocial.modules.moderation.ports:Check.PROFANITY_AR` |
| `moderation.check.profanity_en` | Moderation check: English profanity | فحص الإشراف: ألفاظ نابية بالإنجليزية | stub | `py:kazsocial.modules.moderation.ports:Check.PROFANITY_EN` |
| `moderation.check.prompt_injection` | Moderation check: Prompt injection | فحص الإشراف: حقن التعليمات | stub | `py:kazsocial.modules.moderation.ports:Check.PROMPT_INJECTION` |
| `moderation.check.religious_sensitivity` | Moderation check: Religious sensitivity | فحص الإشراف: حساسية دينية | stub | `py:kazsocial.modules.moderation.ports:Check.RELIGIOUS_SENSITIVITY` |
| `moderation.check.scam` | Moderation check: Scam or phishing | فحص الإشراف: احتيال أو تصيّد | stub | `py:kazsocial.modules.moderation.ports:Check.SCAM` |
| `moderation.check.secret_leak` | Moderation check: Secret leak | فحص الإشراف: تسريب أسرار | stub | `py:kazsocial.modules.moderation.ports:Check.SECRET_LEAK` |
| `moderation.check.self_harm` | Moderation check: Self-harm signal | فحص الإشراف: مؤشر إيذاء النفس | stub | `py:kazsocial.modules.moderation.ports:Check.SELF_HARM` |
| `moderation.check.sensitive_id_request` | Moderation check: Asking for a sensitive number | فحص الإشراف: طلب رقم حساس | stub | `py:kazsocial.modules.moderation.ports:Check.SENSITIVE_ID_REQUEST` |
| `moderation.check.sexual_content` | Moderation check: Sexual content | فحص الإشراف: محتوى جنسي | stub | `py:kazsocial.modules.moderation.ports:Check.SEXUAL_CONTENT` |
| `moderation.check.spam` | Moderation check: Spam | فحص الإشراف: رسائل مزعجة | stub | `py:kazsocial.modules.moderation.ports:Check.SPAM` |
| `moderation.check.third_party_conversation` | Moderation check: Another person's conversation | فحص الإشراف: محادثة شخص آخر | stub | `py:kazsocial.modules.moderation.ports:Check.THIRD_PARTY_CONVERSATION` |
| `moderation.check.threat` | Moderation check: Threat | فحص الإشراف: تهديد | stub | `py:kazsocial.modules.moderation.ports:Check.THREAT` |
| `moderation.check.toxicity` | Moderation check: Toxicity | فحص الإشراف: لغة مسيئة | stub | `py:kazsocial.modules.moderation.ports:Check.TOXICITY` |
| `moderation.check.turn_limit` | Moderation check: Many answers to one sender | فحص الإشراف: ردود كثيرة على مرسل واحد | stub | `py:kazsocial.modules.moderation.ports:Check.TURN_LIMIT` |
| `moderation.check.ungrounded_claim` | Moderation check: Claim without a source | فحص الإشراف: ادعاء بلا مصدر | stub | `py:kazsocial.modules.moderation.ports:Check.UNGROUNDED_CLAIM` |
| `moderation.checks.try` | Try a text against the checks | تجربة نص على الفحوص | wired | `py:kazsocial.modules.moderation.services.outgoing:DraftModeration.try_text` |
| `moderation.data.blocklist_entries` | Blocklist entries | عناصر قوائم الحظر | stub | `table:blocklist_entries` |
| `moderation.data.blocklists` | Blocklists | قوائم الحظر | stub | `table:blocklists` |
| `moderation.data.link_keys` | Keys of outside link checks | مفاتيح خدمات فحص الروابط | stub | `table:moderation_link_keys` |
| `moderation.data.policies` | Moderation policies | سياسات الإشراف | stub | `table:moderation_policies` |
| `moderation.data.results` | Moderation verdicts | أحكام الإشراف | stub | `table:moderation_results` |
| `moderation.erasure.subjects` | Verdicts on a person's words, for their requests | أحكام على كلام الشخص لطلباته | wired | `py:kazsocial.modules.moderation.adapters.subjects:ModerationSubjects` |
| `moderation.incoming` | Incoming triage | فرز الوارد | wired | `py:kazsocial.modules.moderation.services.incoming:TriageService.triage` |
| `moderation.incoming.account` | Sender account checks | فحص حساب المرسل | stub | `py:kazsocial.modules.moderation.services.incoming:TriageService.triage_account` |
| `moderation.incoming.escalation` | Signals to escalation | تحويل المؤشرات إلى التصعيد | wired | `py:kazsocial.modules.moderation.services.incoming:TriageService.escalation_triggers` |
| `moderation.injection.azure_prompt_shields` | Azure Prompt Shields | حماية Azure Prompt Shields | stub | `py:kazsocial.modules.moderation.adapters.injection:AzurePromptShields` |
| `moderation.injection.heuristic` | Injection patterns | أنماط حقن التعليمات | wired | `py:kazsocial.modules.moderation.adapters.injection:HeuristicInjectionDetector` |
| `moderation.injection.kinds` | Injection kinds | أنواع حقن التعليمات | stub | `py:kazsocial.modules.moderation.ports:InjectionKind` |
| `moderation.injection.lakera` | Lakera Guard | خدمة Lakera Guard | stub | `py:kazsocial.modules.moderation.adapters.injection:LakeraGuard` |
| `moderation.injection.model` | Injection check by a model | كشف حقن التعليمات بنموذج | stub | `py:kazsocial.modules.moderation.adapters.injection:ModelInjectionDetector` |
| `moderation.injection.prompt_guard` | Prompt Guard (local) | نموذج Prompt Guard (محلي) | stub | `py:kazsocial.modules.moderation.adapters.injection:PromptGuardDetector` |
| `moderation.links.builtin` | The organisation's sites and the address itself | مواقع الجهة وشكل العنوان نفسه | wired | `py:kazsocial.modules.moderation.adapters.links:BuiltInLinks` |
| `moderation.links.google_web_risk` | Google Web Risk | خدمة Google Web Risk | wired | `py:kazsocial.modules.moderation.adapters.links:GoogleWebRiskLinks` |
| `moderation.links.urlhaus` | URLhaus | قائمة URLhaus | stub | `py:kazsocial.modules.moderation.adapters.links:UrlhausLinks` |
| `moderation.links.virustotal` | VirusTotal | خدمة VirusTotal | stub | `py:kazsocial.modules.moderation.adapters.links:VirusTotalLinks` |
| `moderation.outgoing` | Outgoing draft checks | فحص المسودات الصادرة | wired | `py:kazsocial.modules.moderation.services.outgoing:DraftModeration.check_draft` |
| `moderation.outgoing.before_publish` | Check before publishing | الفحص قبل النشر | wired | `py:kazsocial.modules.moderation.services.outgoing:DraftModeration.check_before_publish` |
| `moderation.outgoing.redact` | Personal data removal from replies | حذف البيانات الشخصية من الردود | wired | `py:kazsocial.modules.moderation.services.outgoing:DraftModeration.redact_personal_data` |
| `moderation.overrides` | Moderation overrides | تجاوز أحكام الإشراف | stub | `py:kazsocial.modules.moderation.services.policies:ModerationPolicyService.override` |
| `moderation.pii.aws_comprehend` | Amazon Comprehend PII | كشف البيانات الشخصية عبر Amazon Comprehend | stub | `py:kazsocial.modules.moderation.adapters.pii:AwsComprehendPiiDetector` |
| `moderation.pii.azure_language` | Azure AI Language PII | كشف البيانات الشخصية عبر Azure AI Language | stub | `py:kazsocial.modules.moderation.adapters.pii:AzureLanguagePiiDetector` |
| `moderation.pii.google_dlp` | Google Sensitive Data Protection | حماية البيانات الحساسة من Google | stub | `py:kazsocial.modules.moderation.adapters.pii:GoogleDlpPiiDetector` |
| `moderation.pii.kinds` | Personal data kinds | أنواع البيانات الشخصية | stub | `py:kazsocial.modules.moderation.ports:PiiKind` |
| `moderation.pii.patterns` | Personal data patterns | أنماط البيانات الشخصية | wired | `py:kazsocial.modules.moderation.adapters.pii:PatternPiiDetector` |
| `moderation.pii.presidio` | Microsoft Presidio | مكتبة Microsoft Presidio | stub | `py:kazsocial.modules.moderation.adapters.pii:PresidioPiiDetector` |
| `moderation.policies` | Moderation policies | سياسات الإشراف | wired | `py:kazsocial.modules.moderation.services.policies:ModerationPolicyService.policy_for` |
| `moderation.policies.decide` | Moderation verdict | حكم الإشراف | wired | `py:kazsocial.modules.moderation.services.policies:ModerationPolicyService.decide` |
| `moderation.policies.delete` | Remove a check policy | إزالة سياسة فحص | wired | `py:kazsocial.modules.moderation.services.policies:ModerationPolicyService.delete_policy` |
| `moderation.policies.save` | Moderation policy editing | تعديل سياسات الإشراف | wired | `py:kazsocial.modules.moderation.services.policies:ModerationPolicyService.save_policy` |
| `moderation.provider.aws_comprehend` | Amazon Comprehend toxicity | كشف الإساءة عبر Amazon Comprehend | stub | `py:kazsocial.modules.moderation.adapters.classifiers:AwsComprehendClassifier` |
| `moderation.provider.azure_content_safety` | Azure AI Content Safety | خدمة Azure AI Content Safety | stub | `py:kazsocial.modules.moderation.adapters.classifiers:AzureContentSafety` |
| `moderation.provider.lexicon` | Profanity word lists | قوائم الألفاظ النابية | stub | `py:kazsocial.modules.moderation.adapters.classifiers:LexiconClassifier` |
| `moderation.provider.llama_guard` | Llama Guard | نموذج Llama Guard | stub | `py:kazsocial.modules.moderation.adapters.classifiers:LlamaGuardClassifier` |
| `moderation.provider.local` | Local moderation classifier | مصنّف إشراف محلي | stub | `py:kazsocial.modules.moderation.adapters.classifiers:LocalClassifier` |
| `moderation.provider.model` | Moderation by a model | الإشراف بنموذج | wired | `py:kazsocial.modules.moderation.adapters.classifiers:ModelClassifier` |
| `moderation.provider.openai` | OpenAI moderation | الإشراف عبر OpenAI | stub | `py:kazsocial.modules.moderation.adapters.classifiers:OpenAIModeration` |
| `moderation.provider.perspective` | Perspective API | واجهة Perspective | stub | `py:kazsocial.modules.moderation.adapters.classifiers:PerspectiveClassifier` |
| `moderation.store.postgres` | Moderation records in Postgres | سجلات الإشراف في Postgres | wired | `py:kazsocial.modules.moderation.adapters.store:PostgresModerationStore` |
| `moderation.web_risk.set_key` | Set the Web Risk key | ضبط مفتاح Web Risk | wired | `py:kazsocial.modules.moderation.services.web_risk:WebRiskService.set_key` |
| `moderation.web_risk.state` | Whether Web Risk is on | هل خدمة Web Risk تعمل | wired | `py:kazsocial.modules.moderation.services.web_risk:WebRiskService.state` |
| `moderation.web_risk.turn_off` | Turn Web Risk off | إيقاف Web Risk | wired | `py:kazsocial.modules.moderation.services.web_risk:WebRiskService.turn_off` |

## channels

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `channel.capabilities` | What each chat app supports | ما يدعمه كل تطبيق محادثة | wired | `py:kazsocial.modules.channels.ports:CAPABILITIES` |
| `channel.cards` | Approval cards with buttons | بطاقات الاعتماد بالأزرار | wired | `py:kazsocial.modules.channels.services.service:ChannelService.send_card_to_member` |
| `channel.cards.buttons` | Signed button presses | ضغطات أزرار موقّعة | stub | `py:kazsocial.modules.channels.services.service:ChannelService.handle_button` |
| `channel.cards.shared_chat` | Approval cards in team chats | بطاقات الاعتماد في محادثات الفرق | wired | `py:kazsocial.modules.channels.services.service:ChannelService.send_card_to_chat` |
| `channel.cards.update` | Update cards after a decision | تحديث البطاقات بعد البتّ | wired | `py:kazsocial.modules.channels.services.service:ChannelService.update_cards` |
| `channel.chat.broadcast` | Broadcast and server channels | قنوات البث والخوادم | stub | `py:kazsocial.modules.channels.ports:ChatType.CHANNEL` |
| `channel.chat.direct` | Direct chats | المحادثات الخاصة | stub | `py:kazsocial.modules.channels.ports:ChatType.DIRECT` |
| `channel.cli` | Command line | سطر الأوامر | stub | `py:kazsocial.modules.channels.adapters.cli:CliChannel` |
| `channel.command.accounts` | Choose the connected account to work on | اختيار الحساب المتصل للعمل عليه | stub | `py:kazsocial.modules.channels.services.commands:Commands.accounts` |
| `channel.command.approve` | Approve a request | اعتماد طلب | stub | `py:kazsocial.modules.channels.services.commands:Commands.approve` |
| `channel.command.away` | Set out of office and who decides for you | تفعيل الغياب وتحديد من ينوب عنك | stub | `py:kazsocial.modules.channels.services.commands:Commands.away` |
| `channel.command.cancel` | Cancel what you are doing | إلغاء العملية الجارية | stub | `py:kazsocial.modules.channels.services.commands:Commands.cancel` |
| `channel.command.changes` | Ask for changes to a draft | طلب تعديلات على مسودة | stub | `py:kazsocial.modules.channels.services.commands:Commands.changes` |
| `channel.command.digest` | Send me my digest now | أرسل لي الملخّص الآن | stub | `py:kazsocial.modules.channels.services.commands:Commands.digest` |
| `channel.command.draft` | Ask the agent for a draft | طلب مسودة من الوكيل | stub | `py:kazsocial.modules.channels.services.commands:Commands.draft` |
| `channel.command.drafts` | Show your recent drafts | عرض مسوداتك الأخيرة | stub | `py:kazsocial.modules.channels.services.commands:Commands.drafts` |
| `channel.command.help` | List the commands | عرض قائمة الأوامر | stub | `py:kazsocial.modules.channels.services.commands:Commands.help` |
| `channel.command.language` | Choose the bot's language | اختيار لغة البوت | stub | `py:kazsocial.modules.channels.services.commands:Commands.language` |
| `channel.command.link` | Link this chat account with a code | ربط حساب المحادثة هذا برمز | stub | `py:kazsocial.modules.channels.services.commands:Commands.link` |
| `channel.command.mentions` | Show new mentions | عرض الإشارات الجديدة | stub | `py:kazsocial.modules.channels.services.commands:Commands.mentions` |
| `channel.command.queue` | Show approvals waiting for you | عرض الاعتمادات التي تنتظرك | stub | `py:kazsocial.modules.channels.services.commands:Commands.queue` |
| `channel.command.quiet` | Pause notifications for a while | إيقاف الإشعارات مؤقتًا | stub | `py:kazsocial.modules.channels.services.commands:Commands.quiet` |
| `channel.command.reject` | Reject a request, with a reason | رفض طلب مع ذكر السبب | stub | `py:kazsocial.modules.channels.services.commands:Commands.reject` |
| `channel.command.resume` | Resume posting | استئناف النشر | stub | `py:kazsocial.modules.channels.services.commands:Commands.resume` |
| `channel.command.schedule` | Schedule an approved draft | جدولة مسودة معتمدة | stub | `py:kazsocial.modules.channels.services.commands:Commands.schedule` |
| `channel.command.start` | Start, and see what this bot does | البدء ومعرفة ما يقدّمه هذا البوت | stub | `py:kazsocial.modules.channels.services.commands:Commands.start` |
| `channel.command.status` | Show the accounts' status and quota | عرض حالة الحسابات والحصة | stub | `py:kazsocial.modules.channels.services.commands:Commands.status` |
| `channel.command.stopall` | Stop all posting now | إيقاف كل النشر الآن | stub | `py:kazsocial.modules.channels.services.commands:Commands.stopall` |
| `channel.command.unlink` | Unlink this chat account | إلغاء ربط حساب المحادثة هذا | stub | `py:kazsocial.modules.channels.services.commands:Commands.unlink` |
| `channel.command.whoami` | Show who you are linked as | عرض الحساب المرتبط بك | stub | `py:kazsocial.modules.channels.services.commands:Commands.whoami` |
| `channel.commands.register` | Command menu in both languages | قائمة الأوامر باللغتين | wired | `py:kazsocial.modules.channels.services.service:ChannelService.register_commands` |
| `channel.commands.run` | Run chat commands | تنفيذ أوامر المحادثة | wired | `py:kazsocial.modules.channels.services.service:ChannelService.run_command` |
| `channel.connections.connect` | Connect a bot | ربط بوت | wired | `py:kazsocial.modules.channels.services.service:ChannelService.connect` |
| `channel.connections.disconnect` | Disconnect a bot | فصل بوت | wired | `py:kazsocial.modules.channels.services.service:ChannelService.disconnect` |
| `channel.connections.health` | Connection health | سلامة الاتصال | wired | `py:kazsocial.modules.channels.services.service:ChannelService.check_health` |
| `channel.connections.language` | Each bot's default language | اللغة الافتراضية لكل بوت | stub | `py:kazsocial.modules.channels.ports:ChannelConnection.default_locale` |
| `channel.connections.multiple` | Several bots per organisation | عدة بوتات لكل جهة | stub | `py:kazsocial.modules.channels.ports:ChannelStore.create_connection` |
| `channel.discord` | Discord | ديسكورد | stub | `py:kazsocial.modules.channels.discord.adapters.discord:DiscordChannel` |
| `channel.edits` | Edit sent messages | تعديل الرسائل المرسلة | stub | `py:kazsocial.modules.channels.services.service:ChannelService.edit_sent` |
| `channel.email.gmail` | Email (Gmail API) | البريد الإلكتروني (واجهة جيميل) | stub | `py:kazsocial.modules.channels.email.adapters.email_gmail:EmailGmailChannel` |
| `channel.email.graph` | Email (Microsoft Graph) | البريد الإلكتروني (مايكروسوفت جراف) | stub | `py:kazsocial.modules.channels.email.adapters.email_graph:EmailGraphChannel` |
| `channel.email.ses` | Email (Amazon SES) | البريد الإلكتروني (أمازون SES) | stub | `py:kazsocial.modules.channels.email.adapters.email_ses:EmailSesChannel` |
| `channel.email.smtp_imap` | Email (SMTP and IMAP) | البريد الإلكتروني (SMTP وIMAP) | stub | `py:kazsocial.modules.channels.email.adapters.email_imap:EmailImapChannel` |
| `channel.erasure.subjects` | Chat cards about a person, for their requests | بطاقات المحادثة عن الشخص لطلباته | wired | `py:kazsocial.modules.channels.adapters.subjects:ChannelSubjects` |
| `channel.feature.acknowledge` | Button presses acknowledged in time | الإقرار بضغطات الأزرار في وقتها | stub | `py:kazsocial.modules.channels.ports:ChannelPort.acknowledge` |
| `channel.feature.chat_info` | Know what kind of chat a message came from | معرفة نوع المحادثة التي وردت منها الرسالة | stub | `py:kazsocial.modules.channels.ports:ChannelPort.chat_info` |
| `channel.feature.delete` | Delete sent messages | حذف الرسائل المرسلة | stub | `py:kazsocial.modules.channels.ports:ChannelPort.delete_message` |
| `channel.feature.delivery_status` | Ask whether a message arrived | الاستعلام عن وصول رسالة | stub | `py:kazsocial.modules.channels.ports:ChannelPort.delivery_status` |
| `channel.feature.direct_chat` | Open a direct chat with a member | فتح محادثة خاصة مع عضو | stub | `py:kazsocial.modules.channels.ports:ChannelPort.open_direct_chat` |
| `channel.feature.files_download` | Fetch attachments within a size limit | جلب المرفقات ضمن حد للحجم | stub | `py:kazsocial.modules.channels.ports:ChannelPort.download_file` |
| `channel.feature.handshake` | Webhook address verification | التحقق من عنوان الخطاف | stub | `py:kazsocial.modules.channels.ports:ChannelPort.handshake` |
| `channel.feature.leave_chat` | Leave groups not allowed | مغادرة المجموعات غير المسموحة | stub | `py:kazsocial.modules.channels.ports:ChannelPort.leave_chat` |
| `channel.feature.polling` | Long polling and persistent connections (no public address) | الاستطلاع الطويل والاتصال الدائم (دون عنوان عام) | stub | `py:kazsocial.modules.channels.ports:ChannelPort.start_receiving` |
| `channel.feature.reactions` | Reactions | التفاعلات | stub | `py:kazsocial.modules.channels.ports:ChannelPort.react` |
| `channel.feature.signatures` | Webhook signature checks | التحقق من توقيعات خطافات الويب | stub | `py:kazsocial.modules.channels.ports:ChannelPort.verify_webhook` |
| `channel.feature.tenantless_parse` | Webhooks read before the organisation is known | قراءة الخطافات قبل معرفة الجهة | stub | `py:kazsocial.modules.channels.ports:ChannelPort.parse_webhook` |
| `channel.feature.typing` | Typing indicator | مؤشر الكتابة | stub | `py:kazsocial.modules.channels.ports:ChannelPort.send_typing` |
| `channel.files.receive` | Receive files | استقبال الملفات | stub | `py:kazsocial.modules.channels.services.service:ChannelService.receive_files` |
| `channel.google_chat` | Google Chat | جوجل شات | stub | `py:kazsocial.modules.channels.adapters.google_chat:GoogleChatChannel` |
| `channel.groups` | Groups allowed per bot | المجموعات المسموحة لكل بوت | stub | `py:kazsocial.modules.channels.services.service:ChannelService.group_allowed` |
| `channel.incoming` | Handle incoming messages | معالجة الرسائل الواردة | stub | `py:kazsocial.modules.channels.services.service:ChannelService.handle_incoming` |
| `channel.lark` | Lark (Feishu) | لارك (فيشو) | stub | `py:kazsocial.modules.channels.adapters.lark:LarkChannel` |
| `channel.line` | LINE | لاين | stub | `py:kazsocial.modules.channels.adapters.line:LineChannel` |
| `channel.links.code` | Link codes | رموز الربط | wired | `py:kazsocial.modules.channels.services.service:ChannelService.issue_link_code` |
| `channel.links.postgres` | Chat identity links in Postgres | روابط هويات المحادثة في Postgres | wired | `py:kazsocial.modules.channels.adapters.store_postgres:PostgresChannelLinks` |
| `channel.links.redeem` | Link a chat account with a code | ربط حساب محادثة برمز | wired | `py:kazsocial.modules.channels.services.service:ChannelService.redeem_link_code` |
| `channel.links.unlink` | Unlink a chat account | إلغاء ربط حساب محادثة | wired | `py:kazsocial.modules.channels.services.service:ChannelService.unlink` |
| `channel.matrix` | Matrix (Element) | ماتريكس (إليمنت) | stub | `py:kazsocial.modules.channels.adapters.matrix:MatrixChannel` |
| `channel.mattermost` | Mattermost | ماترموست | stub | `py:kazsocial.modules.channels.adapters.mattermost:MattermostChannel` |
| `channel.mention_gating` | In groups, answer only when mentioned | في المجموعات، الرد عند الإشارة فقط | wired | `py:kazsocial.modules.channels.services.service:ChannelService.mention_gate` |
| `channel.outbox.deliver` | Outbox delivery | التسليم من صندوق الصادر | wired | `py:kazsocial.modules.channels.services.service:ChannelService.deliver_due` |
| `channel.outbox.postgres` | Chat outbox in Postgres | صندوق صادر المحادثات في Postgres | wired | `py:kazsocial.modules.channels.adapters.store_postgres:PostgresChannelOutbox` |
| `channel.outbox.unknown` | Resolve unknown deliveries | حسم عمليات التسليم غير المعروفة | wired | `py:kazsocial.modules.channels.services.service:ChannelService.resolve_unknown` |
| `channel.receipts` | Delivery receipts | إيصالات التسليم | wired | `py:kazsocial.modules.channels.services.service:ChannelService.record_receipt` |
| `channel.rocket_chat` | Rocket.Chat | روكيت شات | stub | `py:kazsocial.modules.channels.adapters.rocket_chat:RocketChatChannel` |
| `channel.send` | Send to a member | الإرسال إلى عضو | wired | `py:kazsocial.modules.channels.services.service:ChannelService.send_to_member` |
| `channel.sender_rule` | Answer linked members only | الرد على الأعضاء المرتبطين فقط | stub | `py:kazsocial.modules.channels.services.service:ChannelService.sender_allowed` |
| `channel.signal` | Signal | سيجنال | stub | `py:kazsocial.modules.channels.adapters.signal:SignalChannel` |
| `channel.slack` | Slack | سلاك | stub | `py:kazsocial.modules.channels.slack.adapters.slack:SlackChannel` |
| `channel.sms.http` | SMS (any HTTP gateway) | الرسائل النصية (أي بوابة HTTP) | stub | `py:kazsocial.modules.channels.adapters.sms_http:HttpSmsChannel` |
| `channel.sms.smpp` | SMS (SMPP to an operator) | الرسائل النصية (SMPP لدى مشغّل الاتصالات) | stub | `py:kazsocial.modules.channels.adapters.sms_smpp:SmppSmsChannel` |
| `channel.sms.twilio` | SMS (Twilio) | الرسائل النصية (تويليو) | stub | `py:kazsocial.modules.channels.adapters.sms_twilio:TwilioSmsChannel` |
| `channel.sms.unifonic` | SMS (Unifonic) | الرسائل النصية (يونيفونك) | stub | `py:kazsocial.modules.channels.adapters.sms_unifonic:UnifonicSmsChannel` |
| `channel.store.postgres` | Chat connections and message log in Postgres | اتصالات المحادثة وسجل الرسائل في Postgres | wired | `py:kazsocial.modules.channels.adapters.store_postgres:PostgresChannelStore` |
| `channel.table.channel_connections` | Table: chat-app connections | جدول: اتصالات تطبيقات المحادثة | stub | `table:channel_connections` |
| `channel.table.channel_link_attempts` | Table: link-code attempts | جدول: محاولات رمز الربط | stub | `table:channel_link_attempts` |
| `channel.table.channel_links` | Table: members' chat identities | جدول: هويات المحادثة للأعضاء | stub | `table:channel_links` |
| `channel.table.channel_messages` | Table: chat messages | جدول: رسائل المحادثات | stub | `table:channel_messages` |
| `channel.table.channel_outbox` | Table: chat outbox | جدول: صندوق صادر المحادثات | stub | `table:channel_outbox` |
| `channel.table.channel_pending_edits` | Table: pending draft edits | جدول: تعديلات المسودات المنتظرة | stub | `table:channel_pending_edits` |
| `channel.table.channel_streams` | Held chat connections | اتصالات المحادثة المفتوحة | stub | `table:channel_streams` |
| `channel.table.notification_preferences` | Table: notification preferences | جدول: تفضيلات الإشعارات | stub | `table:notification_preferences` |
| `channel.teams` | Microsoft Teams | مايكروسوفت تيمز | stub | `py:kazsocial.modules.channels.teams.adapters.teams:TeamsChannel` |
| `channel.telegram` | Telegram | تيليجرام | wired | `py:kazsocial.modules.channels.telegram.adapters.telegram:TelegramChannel` |
| `channel.threads` | Replies in threads | الردود داخل السلاسل | wired | `py:kazsocial.modules.channels.services.service:ChannelService.reply_in_thread` |
| `channel.threema` | Threema Work | ثريما للأعمال | stub | `py:kazsocial.modules.channels.adapters.threema:ThreemaChannel` |
| `channel.viber` | Viber | فايبر | stub | `py:kazsocial.modules.channels.adapters.viber:ViberChannel` |
| `channel.voice.speech_to_text` | Voice notes to text | تحويل الرسائل الصوتية إلى نص | stub | `py:kazsocial.modules.channels.services.service:ChannelService.transcribe_voice` |
| `channel.web` | Web chat | المحادثة عبر الويب | stub | `py:kazsocial.modules.channels.adapters.web:WebChatChannel` |
| `channel.webex` | Webex | ويبكس | stub | `py:kazsocial.modules.channels.adapters.webex:WebexChannel` |
| `channel.webhooks.receive` | Receive webhooks safely | استقبال خطافات الويب بأمان | wired | `py:kazsocial.modules.channels.services.service:ChannelService.receive_webhook` |
| `channel.wecom` | WeCom (WeChat Work) | وي كوم (ويتشات للأعمال) | stub | `py:kazsocial.modules.channels.adapters.wecom:WeComChannel` |
| `channel.whatsapp` | WhatsApp (Cloud API) | واتساب (واجهة السحابة) | stub | `py:kazsocial.modules.channels.whatsapp.adapters.whatsapp:WhatsAppChannel` |
| `channel.zoom_chat` | Zoom Team Chat | دردشة فريق زوم | stub | `py:kazsocial.modules.channels.adapters.zoom_chat:ZoomChatChannel` |
| `channel.zulip` | Zulip | زوليب | stub | `py:kazsocial.modules.channels.adapters.zulip:ZulipChannel` |

## notifications

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `notify.approval` | Tell staff an approval moved | إخبار الموظفين بانتقال اعتماد | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.tell_approval` |
| `notify.digest` | Digests | الملخّصات الدورية | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.send_digests` |
| `notify.digest.daily` | Daily digest | ملخّص يومي | stub | `py:kazsocial.modules.channels.notifications:DigestCadence.DAILY` |
| `notify.digest.hourly` | Hourly digest | ملخّص كل ساعة | stub | `py:kazsocial.modules.channels.notifications:DigestCadence.HOURLY` |
| `notify.digest.weekly` | Weekly digest | ملخّص أسبوعي | stub | `py:kazsocial.modules.channels.notifications:DigestCadence.WEEKLY` |
| `notify.escalation` | Escalate unread notifications | تصعيد الإشعارات غير المقروءة | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.escalate_unread` |
| `notify.in_app` | In-app bell | جرس الإشعارات داخل التطبيق | stub | `py:kazsocial.modules.channels.notifiers.in_app:InAppNotifier` |
| `notify.inbox` | Notification inbox | صندوق الإشعارات | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.inbox` |
| `notify.mark_read` | Mark notifications read | تعليم الإشعارات مقروءة | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.mark_read` |
| `notify.medium.chat` | Notifications by chat app | الإشعارات عبر تطبيق المحادثة | stub | `py:kazsocial.modules.channels.notifications:NotifyMedium.CHAT` |
| `notify.medium.email` | Notifications by email | الإشعارات عبر البريد الإلكتروني | stub | `py:kazsocial.modules.channels.notifications:NotifyMedium.EMAIL` |
| `notify.medium.sms` | Notifications by SMS | الإشعارات عبر الرسائل النصية | stub | `py:kazsocial.modules.channels.notifications:NotifyMedium.SMS` |
| `notify.mobile.apns` | Mobile push (Apple) | إشعارات الجوال (آبل) | stub | `py:kazsocial.modules.channels.notifiers.apns:ApnsNotifier` |
| `notify.mobile.fcm` | Mobile push (Firebase) | إشعارات الجوال (فايربيس) | stub | `py:kazsocial.modules.channels.notifiers.fcm:FcmNotifier` |
| `notify.mobile.hms` | Mobile push (Huawei) | إشعارات الجوال (هواوي) | stub | `py:kazsocial.modules.channels.notifiers.hms:HmsNotifier` |
| `notify.on_call.opsgenie` | On-call (Opsgenie) | المناوبة (أوبس جيني) | stub | `py:kazsocial.modules.channels.notifiers.opsgenie:OpsgenieNotifier` |
| `notify.on_call.pagerduty` | On-call (PagerDuty) | المناوبة (باجر ديوتي) | stub | `py:kazsocial.modules.channels.notifiers.pagerduty:PagerDutyNotifier` |
| `notify.preferences` | Notification preferences | تفضيلات الإشعارات | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.set_preferences` |
| `notify.push_subscriptions` | Push subscriptions | اشتراكات الإشعارات الفورية | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.subscribe_push` |
| `notify.quiet_hours` | Quiet hours per member | فترات الهدوء لكل عضو | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.in_quiet_hours` |
| `notify.recipients.approvers` | Notify whoever may decide | إشعار من يحق له البتّ | stub | `py:kazsocial.modules.channels.notifications:RecipientKind.APPROVERS` |
| `notify.recipients.roles` | Notify by role | الإشعار حسب الدور | stub | `py:kazsocial.modules.channels.notifications:RecipientKind.ROLE` |
| `notify.rules` | Notification rules per event type | قواعد الإشعارات حسب نوع الحدث | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.on_event` |
| `notify.send` | Notify a member | إشعار عضو | wired | `py:kazsocial.modules.channels.services.notifications:NotificationService.notify` |
| `notify.store.postgres` | Notification rules and inbox in Postgres | قواعد الإشعارات وصندوقها في Postgres | wired | `py:kazsocial.modules.channels.notifiers.store_postgres:PostgresNotificationStore` |
| `notify.table.notification_rules` | Table: notification rules | جدول: قواعد الإشعارات | stub | `table:notification_rules` |
| `notify.table.notifications` | Table: notifications | جدول: الإشعارات | stub | `table:notifications` |
| `notify.table.push_subscriptions` | Table: push subscriptions | جدول: اشتراكات الإشعارات الفورية | stub | `table:push_subscriptions` |
| `notify.urgency.critical` | Critical notifications pass quiet hours | الإشعارات الحرجة تتجاوز فترات الهدوء | stub | `py:kazsocial.modules.channels.notifications:Urgency.CRITICAL` |
| `notify.voice.twilio` | Voice call (Twilio) | مكالمة صوتية (تويليو) | stub | `py:kazsocial.modules.channels.notifiers.voice_twilio:TwilioVoiceNotifier` |
| `notify.web_push` | Browser push | إشعارات المتصفح | stub | `py:kazsocial.modules.channels.web_push.adapters.web_push:WebPushNotifier` |
| `notify.webhook` | Signed webhook | خطاف ويب موقّع | stub | `py:kazsocial.modules.channels.notifiers.webhook:WebhookNotifier` |

## scheduling

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `schedule.blackouts` | Respect blackouts, quiet hours and holidays | احترام فترات الحظر وساعات الهدوء والعطل | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.blocked_by` |
| `schedule.campaigns` | Campaigns | الحملات | stub | `py:kazsocial.modules.scheduling.services.campaigns:CampaignService.create` |
| `schedule.campaigns.cancel` | Cancel a campaign | إلغاء حملة | stub | `py:kazsocial.modules.scheduling.services.campaigns:CampaignService.cancel` |
| `schedule.campaigns.finish` | Finish a campaign | إنهاء حملة | stub | `py:kazsocial.modules.scheduling.services.campaigns:CampaignService.finish` |
| `schedule.campaigns.pause` | Pause a campaign | إيقاف حملة مؤقتًا | stub | `py:kazsocial.modules.scheduling.services.campaigns:CampaignService.pause` |
| `schedule.campaigns.resume` | Resume a campaign | استئناف حملة | stub | `py:kazsocial.modules.scheduling.services.campaigns:CampaignService.resume` |
| `schedule.campaigns.start` | Start a campaign | بدء حملة | stub | `py:kazsocial.modules.scheduling.services.campaigns:CampaignService.start` |
| `schedule.cancel` | Cancel a schedule | إلغاء جدول | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.cancel` |
| `schedule.dual_calendar` | Dates in Hijri and Gregorian | التواريخ بالهجري والميلادي | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.describe_date` |
| `schedule.next_allowed` | Next allowed posting time | أقرب وقت مسموح فيه بالنشر | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.next_allowed_time` |
| `schedule.once` | One-off scheduled posts | منشورات مجدولة لمرة واحدة | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.schedule_once` |
| `schedule.pause` | Pause a schedule | إيقاف جدول مؤقتًا | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.pause` |
| `schedule.recurring` | Recurring schedules | جداول متكررة | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.schedule_recurring` |
| `schedule.reschedule` | Move a scheduled post | تغيير موعد منشور مجدول | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.reschedule` |
| `schedule.resume` | Resume a schedule | استئناف جدول | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.resume` |
| `schedule.slots` | Posting slot queues | طوابير مواعيد النشر | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.define_slots` |
| `schedule.slots.fill` | Fill the next free slot | ملء أقرب موعد شاغر | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.fill_next_slot` |
| `schedule.store.postgres` | Schedules and campaigns in Postgres | الجداول الزمنية والحملات في بوستغريس | stub | `py:kazsocial.modules.scheduling.adapters.scheduling:PostgresScheduleStore` |
| `schedule.tick` | Fire due schedules | تنفيذ الجداول المستحقة | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.fire_due` |
| `schedule.time_zones` | Time zones per schedule and member | المناطق الزمنية لكل جدول وعضو | stub | `py:kazsocial.modules.scheduling.services.service:SchedulingService.local_time` |

## jobs

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `jobs.attempt_history` | Job attempt history | سجل محاولات المهام | stub | `table:job_attempts` |
| `jobs.calendar.gregorian` | Gregorian calendar | التقويم الميلادي | stub | `py:kazsocial.modules.jobs.adapters.calendars:GregorianCalendar` |
| `jobs.calendar.hijri_announced` | Hijri calendar as announced (moon sighting) | التقويم الهجري المعلن (رؤية الهلال) | stub | `py:kazsocial.modules.jobs.adapters.calendars:AnnouncedHijriCalendar` |
| `jobs.calendar.hijri_civil` | Hijri calendar (arithmetic, civil epoch) | التقويم الهجري الحسابي (الحقبة المدنية) | stub | `py:kazsocial.modules.jobs.adapters.calendars:CivilHijriCalendar` |
| `jobs.calendar.hijri_tabular` | Hijri calendar (arithmetic, astronomical epoch) | التقويم الهجري الحسابي (الحقبة الفلكية) | stub | `py:kazsocial.modules.jobs.adapters.calendars:TabularHijriCalendar` |
| `jobs.calendar.store.postgres` | Calendar days in Postgres | أيام التقويم في Postgres | stub | `py:kazsocial.modules.jobs.adapters.postgres:PostgresCalendarStore` |
| `jobs.calendar.umm_al_qura` | Hijri calendar (Umm al-Qura) | التقويم الهجري (أم القرى) | stub | `py:kazsocial.modules.jobs.adapters.calendars:UmmAlQuraCalendar` |
| `jobs.calendars` | Holiday calendars | تقويمات العطل | stub | `table:calendars` |
| `jobs.cancel` | Cancel a job | إلغاء مهمة | stub | `py:kazsocial.modules.jobs.ports:JobQueuePort.cancel` |
| `jobs.dead_letters` | Dead letters | قائمة المهام المتعثرة | stub | `table:dead_letters` |
| `jobs.dead_letters.requeue` | Requeue a dead job | إعادة جدولة مهمة متعثرة | stub | `py:kazsocial.modules.jobs.ports:JobQueuePort.requeue_dead` |
| `jobs.fairness` | Per-tenant fairness | العدالة بين الجهات | stub | `py:kazsocial.modules.jobs.ports:FairnessPolicy` |
| `jobs.graceful_release` | Release jobs on shutdown | إرجاع المهام عند الإيقاف | stub | `py:kazsocial.modules.jobs.ports:JobQueuePort.release` |
| `jobs.heartbeats` | Job heartbeats | نبضات المهام الجارية | stub | `py:kazsocial.modules.jobs.ports:JobQueuePort.heartbeat` |
| `jobs.holidays.ae` | United Arab Emirates holidays | عطل الإمارات العربية المتحدة | stub | `py:kazsocial.modules.jobs.services.holidays:UNITED_ARAB_EMIRATES` |
| `jobs.holidays.bh` | Bahrain holidays | عطل البحرين | stub | `py:kazsocial.modules.jobs.services.holidays:BAHRAIN` |
| `jobs.holidays.ics` | Holidays from an iCalendar feed | العطل من موجز iCalendar | stub | `py:kazsocial.modules.jobs.adapters.holidays:IcsHolidaySource` |
| `jobs.holidays.kw` | Kuwait holidays | عطل الكويت | stub | `py:kazsocial.modules.jobs.services.holidays:KUWAIT` |
| `jobs.holidays.om` | Oman holidays | عطل سلطنة عُمان | stub | `py:kazsocial.modules.jobs.services.holidays:OMAN` |
| `jobs.holidays.python_holidays` | Holidays from the holidays package | العطل من حزمة holidays | stub | `py:kazsocial.modules.jobs.adapters.holidays:PythonHolidaysSource` |
| `jobs.holidays.qa` | Qatar holidays | عطل قطر | stub | `py:kazsocial.modules.jobs.services.holidays:QATAR` |
| `jobs.holidays.sa` | Saudi Arabia holidays | عطل المملكة العربية السعودية | stub | `py:kazsocial.modules.jobs.services.holidays:SAUDI_ARABIA` |
| `jobs.holidays.table` | Holidays entered by the organisation | عطل تُدخلها الجهة | stub | `py:kazsocial.modules.jobs.adapters.holidays:TableHolidaySource` |
| `jobs.idempotency` | Idempotent enqueueing | إدراج المهام دون تكرار | stub | `py:kazsocial.modules.jobs.ports:JobQueuePort.enqueue` |
| `jobs.leader_election` | Leader election | انتخاب القائد | stub | `py:kazsocial.modules.jobs.ports:LeasePort.acquire_leader` |
| `jobs.leases` | Leases for singleton work | أقفال مؤقتة للأعمال المنفردة | stub | `table:leases` |
| `jobs.leases.kubernetes` | Kubernetes leases | أقفال Kubernetes المؤقتة | stub | `py:kazsocial.modules.jobs.adapters.kubernetes:KubernetesLeases` |
| `jobs.leases.postgres` | Leases in Postgres | أقفال مؤقتة في بوستغريس | stub | `py:kazsocial.modules.jobs.adapters.postgres:PostgresLeases` |
| `jobs.leases.redis` | Leases on Redis | أقفال مؤقتة على Redis | stub | `py:kazsocial.modules.jobs.adapters.redis:RedisLeases` |
| `jobs.memory` | In-process job queue (tests) | قائمة مهام داخل العملية (للاختبارات) | stub | `py:kazsocial.modules.jobs.adapters.memory:InProcessJobQueue` |
| `jobs.postgres` | Postgres job queue (SKIP LOCKED) | قائمة مهام في بوستغريس (SKIP LOCKED) | stub | `py:kazsocial.modules.jobs.adapters.postgres:PostgresJobQueue` |
| `jobs.priority_lanes` | Priority lanes | مسارات الأولوية | stub | `py:kazsocial.modules.jobs.ports:Lane` |
| `jobs.rabbitmq` | RabbitMQ job queue | قائمة مهام على RabbitMQ | stub | `py:kazsocial.modules.jobs.adapters.rabbitmq:RabbitMqJobQueue` |
| `jobs.reaper` | Requeue jobs of dead workers | إعادة جدولة مهام العمّال المتوقفين | stub | `py:kazsocial.modules.jobs.ports:JobQueuePort.reap_expired` |
| `jobs.recurrence.cron` | Cron schedules | جداول cron الزمنية | stub | `py:kazsocial.modules.jobs.adapters.recurrence:CronRecurrence` |
| `jobs.recurrence.rrule` | Recurrence rules (RRULE) | قواعد التكرار (RRULE) | stub | `py:kazsocial.modules.jobs.adapters.recurrence:RRuleRecurrence` |
| `jobs.redis` | Redis job queue | قائمة مهام على Redis | stub | `py:kazsocial.modules.jobs.adapters.redis:RedisJobQueue` |
| `jobs.retries` | Retries with backoff | إعادة المحاولة مع مهلة متزايدة | stub | `py:kazsocial.modules.jobs.ports:RetryPolicy` |
| `jobs.supervisor.asyncio` | Background task supervisor | مشرف المهام الخلفية | stub | `py:kazsocial.modules.jobs.adapters.supervisor:AsyncioSupervisor` |
| `jobs.weekends` | Weekend rules per country | قواعد عطلة نهاية الأسبوع لكل دولة | stub | `py:kazsocial.modules.jobs.services.holidays:CountryHolidays` |

## effects

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `effects.api_idempotency` | Idempotency-Key on the API | مفتاح منع التكرار في الواجهة البرمجية | wired | `py:kazsocial.modules.effects.services.idempotency:IdempotencyService.run` |
| `effects.idempotency.postgres` | Idempotency keys in Postgres | مفاتيح منع التكرار في بوستغريس | wired | `py:kazsocial.modules.effects.adapters.effects:PostgresIdempotencyStore` |
| `effects.idempotency_records` | Stored idempotency keys | مفاتيح منع التكرار المخزنة | stub | `table:idempotency_keys` |
| `effects.journal.postgres` | Effect journal in Postgres | دفتر الإجراءات الخارجية في بوستغريس | wired | `py:kazsocial.modules.effects.adapters.effects:PostgresEffectJournal` |
| `effects.journal_records` | Effect journal records | سجلات دفتر الإجراءات | stub | `table:effect_journal` |
| `effects.outbox` | Run recorded actions after commit | تنفيذ الإجراءات المسجّلة بعد الحفظ | stub | `py:kazsocial.modules.effects.services.service:EffectService.dispatch_pending` |
| `effects.perform` | One door for every outward action | باب واحد لكل إجراء خارجي | wired | `py:kazsocial.modules.effects.services.service:EffectService.perform` |
| `effects.reconcile` | Reconcile unknown outcomes | حسم النتائج غير المعروفة | wired | `py:kazsocial.modules.effects.services.service:EffectService.reconcile_unknown` |
| `effects.resolve_by_person` | A person decides an unknown outcome | شخص يحسم نتيجة غير معروفة | wired | `py:kazsocial.modules.effects.services.service:EffectService.resolve_by_person` |

## security

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `secrets.aws_secrets_manager` | AWS Secrets Manager | مدير الأسرار في AWS | stub | `py:kazsocial.modules.security.adapters.aws:AwsSecretsManager` |
| `secrets.azure_key_vault` | Azure Key Vault secrets | أسرار Azure Key Vault | stub | `py:kazsocial.modules.security.adapters.azure:AzureKeyVaultSecrets` |
| `secrets.encryption_keys` | Key versions | إصدارات المفاتيح | stub | `table:encryption_keys` |
| `secrets.env` | Environment variables (development) | متغيرات البيئة (للتطوير) | stub | `py:kazsocial.modules.security.adapters.env:EnvironmentSecrets` |
| `secrets.envelope.aes_gcm` | Envelope encryption with AES-256-GCM | التشفير المغلّف بخوارزمية AES-256-GCM | wired | `py:kazsocial.modules.security.adapters.cipher:AesGcmEnvelopeCipher` |
| `secrets.files` | Mounted secret files | ملفات أسرار مركّبة | stub | `py:kazsocial.modules.security.adapters.env:MountedFileSecrets` |
| `secrets.gcp_secret_manager` | Google Secret Manager | مدير الأسرار في Google | stub | `py:kazsocial.modules.security.adapters.gcp:GcpSecretManager` |
| `secrets.hashicorp_vault` | HashiCorp Vault | خزنة HashiCorp Vault | stub | `py:kazsocial.modules.security.adapters.hashicorp:HashiCorpVault` |
| `secrets.kms.aws` | AWS KMS | خدمة إدارة المفاتيح AWS KMS | stub | `py:kazsocial.modules.security.adapters.aws:AwsKms` |
| `secrets.kms.azure_key_vault` | Azure Key Vault keys | مفاتيح Azure Key Vault | stub | `py:kazsocial.modules.security.adapters.azure:AzureKeyVaultKeys` |
| `secrets.kms.gcp` | Google Cloud KMS | خدمة إدارة المفاتيح في Google | stub | `py:kazsocial.modules.security.adapters.gcp:GcpKms` |
| `secrets.kms.local` | Local master key | مفتاح رئيسي محلي | wired | `py:kazsocial.modules.security.adapters.kms_local:LocalMasterKey` |
| `secrets.kms.pkcs11` | Hardware security module (PKCS#11) | وحدة أمان مادية (PKCS#11) | stub | `py:kazsocial.modules.security.adapters.pkcs11:Pkcs11Hsm` |
| `secrets.kms.rotation` | Key rotation and re-wrapping | تدوير المفاتيح وإعادة تغليفها | stub | `py:kazsocial.modules.security.ports:KeyManagementPort.rotate` |
| `secrets.kms.vault_transit` | HashiCorp Vault Transit keys | مفاتيح Transit في HashiCorp Vault | stub | `py:kazsocial.modules.security.adapters.hashicorp:VaultTransitKeys` |
| `secrets.kubernetes` | Kubernetes Secrets | أسرار Kubernetes | stub | `py:kazsocial.modules.security.adapters.kubernetes:KubernetesSecrets` |
| `secrets.reference_uri` | secret:// references in settings | مراجع secret:// في الإعدادات | wired | `py:kazsocial.modules.security.ports:parse_secret_uri` |
| `secrets.refs` | Secret references | مراجع الأسرار | stub | `table:secret_refs` |
| `secrets.rotation` | Secret rotation | تدوير الأسرار | stub | `py:kazsocial.modules.security.ports:SecretStorePort.rotate` |
| `secrets.value_wrapper` | Secret values that never print | قيم سرية لا تُطبع أبدًا | wired | `py:kazsocial.modules.security.ports:SecretValue` |
| `secrets.vault.builtin` | Built-in encrypted vault | الخزنة المشفرة المدمجة | wired | `py:kazsocial.modules.security.adapters.vault:BuiltinVault` |
| `secrets.vault_storage` | Encrypted vault rows | صفوف الخزنة المشفرة | stub | `table:vault_secrets` |
| `security.blind_index` | Searching encrypted columns (blind index) | البحث في الأعمدة المشفرة (فهرس أعمى) | stub | `py:kazsocial.modules.security.ports:CipherPort.blind_index` |
| `security.column_encryption` | Column encryption at rest | تشفير الأعمدة أثناء التخزين | stub | `py:kazsocial.modules.security.ports:CipherPort.encrypt_column` |
| `security.crypto.aes_siv` | Deterministic encryption (AES-SIV) | التشفير الحتمي (AES-SIV) | stub | `py:kazsocial.modules.security.adapters.cipher:AesSivCipher` |
| `security.csp` | Content Security Policy | سياسة أمان المحتوى | stub | `py:kazsocial.config.security:ContentSecurityPolicy` |
| `security.csrf` | CSRF protection | الحماية من تزوير الطلبات عبر المواقع | stub | `py:kazsocial.modules.security.ports:WebGuardPort.verify_csrf` |
| `security.dependency_pinning` | Pinned, hash-checked dependencies | اعتماديات مثبّتة الإصدار ومفحوصة البصمة | stub | `py:kazsocial.plugins.supply_chain:verify_pins` |
| `security.events` | Security event records | سجلات الأحداث الأمنية | stub | `table:security_events` |
| `security.events.postgres` | Security events in Postgres | الأحداث الأمنية في بوستغريس | stub | `py:kazsocial.modules.security.adapters.security_events:PostgresSecurityEvents` |
| `security.headers` | Security headers on every response | ترويسات الأمان في كل استجابة | stub | `py:kazsocial.modules.security.ports:WebGuardPort.security_headers` |
| `security.http.egress_proxy` | HTTP through an egress proxy | HTTP عبر وكيل خروج | stub | `py:kazsocial.modules.security.adapters.http:EgressProxyHttpClient` |
| `security.http.pinned` | HTTP client pinned to checked addresses | عميل HTTP مثبّت على عناوين مفحوصة | wired | `py:kazsocial.modules.security.adapters.http:PinnedHttpClient` |
| `security.image_signing` | Signed container images | صور حاويات موقّعة | stub | `py:kazsocial.plugins.supply_chain:verify_image_signature` |
| `security.ip_allowlist` | IP allowlist enforcement | فرض قائمة عناوين IP المسموحة | stub | `py:kazsocial.modules.security.ports:WebGuardPort.check_ip` |
| `security.masking.by_key` | Masking secrets by key name | إخفاء الأسرار حسب اسم المفتاح | stub | `py:kazsocial.modules.security.ports:key_is_secret` |
| `security.masking.by_value` | Masking secrets by their shape | إخفاء الأسرار حسب شكلها | stub | `py:kazsocial.modules.security.ports:mask_tokens` |
| `security.masking.deep` | Masking nested settings and payloads | إخفاء الأسرار في البيانات المتداخلة | stub | `py:kazsocial.modules.security.ports:mask_deep` |
| `security.mtls.inbound` | Mutual TLS for API clients | مصادقة TLS المتبادلة لعملاء الواجهة البرمجية | stub | `py:kazsocial.modules.security.ports:WebGuardPort.verify_client_certificate` |
| `security.mtls.outbound` | Client certificates on outbound calls | شهادات العميل في الاتصالات الصادرة | stub | `py:kazsocial.modules.security.ports:ClientCertificate` |
| `security.rate_limit.api` | API rate limits | حدود معدل الواجهة البرمجية | stub | `py:kazsocial.config.security:ApiRateLimits` |
| `security.rate_limit.memory` | In-process rate limiter | محدِّد معدل داخل العملية | wired | `py:kazsocial.modules.security.adapters.rate_limit:InProcessRateLimiter` |
| `security.rate_limit.redis` | Rate limiter on Redis or Valkey | محدِّد معدل على Redis أو Valkey | stub | `py:kazsocial.modules.security.adapters.rate_limit:RedisRateLimiter` |
| `security.rate_limit.sign_in` | Sign-in rate limits | حدود معدل تسجيل الدخول | stub | `py:kazsocial.config.security:SignInRateLimits` |
| `security.read_url.pinned` | Read a web page through the pinned fetch | قراءة صفحة ويب عبر الجلب المثبّت | wired | `py:kazsocial.modules.security.adapters.http:PinnedPageReader` |
| `security.sbom` | Software bill of materials (SBOM) | قائمة مكونات البرمجيات (SBOM) | stub | `py:kazsocial.plugins.supply_chain:generate_sbom` |
| `security.secret_scan.builtin` | Built-in secret scanner | ماسح الأسرار المدمج | stub | `py:kazsocial.modules.security.adapters.secret_scan:BuiltinSecretScanner` |
| `security.secret_scan.gitleaks` | Gitleaks secret scanner | ماسح الأسرار Gitleaks | stub | `py:kazsocial.modules.security.adapters.secret_scan:GitleaksScanner` |
| `security.secret_scan.repository` | Secret scanning of the code and images | فحص الشيفرة وصور الحاويات بحثًا عن أسرار | stub | `py:kazsocial.plugins.supply_chain:scan_repository` |
| `security.signing.ed25519` | Ed25519 signatures | توقيعات Ed25519 | wired | `py:kazsocial.modules.security.adapters.signing:Ed25519Signer` |
| `security.signing.hmac_sha256` | HMAC-SHA256 signatures | توقيعات HMAC-SHA256 | wired | `py:kazsocial.modules.security.adapters.signing:HmacSha256Signer` |
| `security.signing.verify` | Verifying signed requests | التحقق من الطلبات الموقّعة | wired | `py:kazsocial.modules.security.ports:RequestSignerPort.verify` |
| `security.ssrf.address_check` | Refusing private and metadata addresses | رفض العناوين الداخلية وعناوين البيانات الوصفية | stub | `py:kazsocial.modules.security.ports:HttpClientPort.check_address` |
| `security.tls` | TLS settings | إعدادات بروتوكول TLS | stub | `py:kazsocial.config.security:TlsSettings` |
| `security.trusted_proxies` | Client address behind trusted proxies | عنوان العميل خلف وكلاء موثوقين | stub | `py:kazsocial.modules.security.ports:WebGuardPort.client_ip` |
| `security.vulnerability_scan` | Dependency vulnerability scanning | فحص الاعتماديات بحثًا عن الثغرات | stub | `py:kazsocial.plugins.supply_chain:audit_dependencies` |
| `security.web_guard.behind_proxy` | Request guard behind a reverse proxy | حارس الطلبات خلف وكيل عكسي | stub | `py:kazsocial.modules.security.adapters.web_guard:ProxyAwareWebGuard` |
| `security.web_guard.builtin` | Built-in request guard | حارس الطلبات المدمج | stub | `py:kazsocial.modules.security.adapters.web_guard:BuiltinWebGuard` |

## privacy

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `privacy.breach.notify` | Breach notification within the legal deadline | الإبلاغ عن الخرق ضمن المهلة القانونية | stub | `py:kazsocial.modules.privacy.services.breaches:BreachService.notify_authority` |
| `privacy.breach.record` | Record a breach | تسجيل خرق للبيانات | stub | `py:kazsocial.modules.privacy.services.breaches:BreachService.record` |
| `privacy.breach.register` | Breach register | سجل خروقات البيانات | stub | `table:breach_records` |
| `privacy.consent.check` | Check consent before use | التحقق من الموافقة قبل الاستخدام | wired | `py:kazsocial.modules.privacy.services.consent:ConsentService.has_consent` |
| `privacy.consent.grant` | Record consent | تسجيل الموافقة | wired | `py:kazsocial.modules.privacy.services.consent:ConsentService.grant` |
| `privacy.consent.records` | Consent records | سجلات الموافقات | stub | `table:consent_records` |
| `privacy.consent.withdraw` | Withdraw consent | سحب الموافقة | wired | `py:kazsocial.modules.privacy.services.consent:ConsentService.withdraw` |
| `privacy.deletion_receipts` | Deletion receipts | إيصالات الحذف | stub | `table:deletion_receipts` |
| `privacy.dsr.access` | Right of access | حق الاطلاع | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.access` |
| `privacy.dsr.deadlines` | Request deadlines per law | مهل الطلبات حسب القانون | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.due_date` |
| `privacy.dsr.delete` | Right to erasure | حق المحو | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.erase` |
| `privacy.dsr.export` | Data portability export | تصدير البيانات لنقلها | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.export` |
| `privacy.dsr.object` | Right to object | حق الاعتراض | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.object_to_processing` |
| `privacy.dsr.receive` | Receive a data subject request | استلام طلب صاحب البيانات | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.receive` |
| `privacy.dsr.records` | Data subject request records | سجلات طلبات أصحاب البيانات | stub | `table:data_subject_requests` |
| `privacy.dsr.rectify` | Right to rectification | حق التصحيح | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.rectify` |
| `privacy.dsr.refuse` | Refuse a data subject request | رفض طلب صاحب البيانات | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.refuse` |
| `privacy.dsr.restrict` | Right to restrict processing | حق تقييد المعالجة | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.restrict` |
| `privacy.dsr.verify_identity` | Verify the requester | التحقق من هوية مقدّم الطلب | wired | `py:kazsocial.modules.privacy.services.subjects:DataSubjectService.verify_identity` |
| `privacy.erasure.tables` | Register-driven erasure of Postgres tables | محو بيانات جداول بوستغريس وفق سجل الجداول | stub | `py:kazsocial.modules.privacy.adapters.privacy:PostgresTableEraser` |
| `privacy.law.ae_pdpl` | UAE Personal Data Protection Law | قانون حماية البيانات الشخصية في الإمارات | stub | `py:kazsocial.modules.privacy.services.law_profiles:UAE_PDPL` |
| `privacy.law.bh_pdpl` | Bahrain Personal Data Protection Law | قانون حماية البيانات الشخصية في البحرين | stub | `py:kazsocial.modules.privacy.services.law_profiles:BAHRAIN_PDPL` |
| `privacy.law.custom` | A custom law profile | ملف قانوني مخصّص | stub | `py:kazsocial.modules.privacy.services.law_profiles:LawProfile` |
| `privacy.law.eg_pdpl` | Egypt Personal Data Protection Law | قانون حماية البيانات الشخصية في مصر | stub | `py:kazsocial.modules.privacy.services.law_profiles:EGYPT_PDPL` |
| `privacy.law.gdpr` | EU General Data Protection Regulation | اللائحة العامة لحماية البيانات في الاتحاد الأوروبي | stub | `py:kazsocial.modules.privacy.services.law_profiles:GDPR` |
| `privacy.law.jo_pdpl` | Jordan Personal Data Protection Law | قانون حماية البيانات الشخصية في الأردن | stub | `py:kazsocial.modules.privacy.services.law_profiles:JORDAN_PDPL` |
| `privacy.law.kw_dppr` | Kuwait Data Privacy Protection Regulation | لائحة حماية خصوصية البيانات في الكويت | stub | `py:kazsocial.modules.privacy.services.law_profiles:KUWAIT_DPPR` |
| `privacy.law.om_pdpl` | Oman Personal Data Protection Law | قانون حماية البيانات الشخصية في سلطنة عُمان | stub | `py:kazsocial.modules.privacy.services.law_profiles:OMAN_PDPL` |
| `privacy.law.qa_pdppl` | Qatar Personal Data Privacy Protection Law | قانون حماية خصوصية البيانات الشخصية في قطر | stub | `py:kazsocial.modules.privacy.services.law_profiles:QATAR_PDPPL` |
| `privacy.law.sa_pdpl` | Saudi Personal Data Protection Law | نظام حماية البيانات الشخصية في السعودية | stub | `py:kazsocial.modules.privacy.services.law_profiles:SAUDI_PDPL` |
| `privacy.legal_holds` | Legal hold records | سجلات الحفظ القانوني | stub | `table:legal_holds` |
| `privacy.legal_holds.place` | Place a legal hold | فرض حفظ قانوني | wired | `py:kazsocial.modules.privacy.services.holds:LegalHoldService.place` |
| `privacy.legal_holds.precedence` | Hold or deletion: which wins | الحفظ أم الحذف: أيهما يغلب | wired | `py:kazsocial.modules.privacy.services.holds:LegalHoldService.decide` |
| `privacy.legal_holds.release` | Release a legal hold | رفع الحفظ القانوني | wired | `py:kazsocial.modules.privacy.services.holds:LegalHoldService.release` |
| `privacy.no_sensitive_inference` | No inference of sensitive traits | منع استنتاج السمات الحساسة | stub | `py:kazsocial.modules.privacy.services.sensitive:SensitiveInferenceGuard.check` |
| `privacy.offboarding.erase` | Erase an organisation's data | محو بيانات جهة | stub | `py:kazsocial.modules.privacy.services.offboarding:OffboardingService.erase_tenant` |
| `privacy.offboarding.export` | Export everything when an organisation leaves | تصدير كل البيانات عند مغادرة الجهة | stub | `py:kazsocial.modules.privacy.services.offboarding:OffboardingService.export_all` |
| `privacy.pseudonymise.hmac` | Keyed pseudonyms (HMAC-SHA256) | أسماء مستعارة بمفتاح (HMAC-SHA256) | stub | `py:kazsocial.modules.privacy.adapters.pseudonym:HmacPseudonymiser` |
| `privacy.residency.enforce` | Refuse transfers outside the region | رفض نقل البيانات خارج المنطقة | stub | `py:kazsocial.modules.privacy.services.residency:ResidencyService.check_destination` |
| `privacy.residency.region` | Data residency per organisation | إقامة البيانات لكل جهة | stub | `py:kazsocial.modules.privacy.services.residency:ResidencyService.region_of` |
| `privacy.retention.rules` | Retention rules per data class | قواعد الاحتفاظ لكل فئة بيانات | stub | `table:retention_policies` |
| `privacy.retention.set` | Set a retention rule | ضبط قاعدة احتفاظ | wired | `py:kazsocial.modules.privacy.services.retention:RetentionService.set_rule` |
| `privacy.retention.sweep` | Apply retention | تطبيق قواعد الاحتفاظ | wired | `py:kazsocial.modules.privacy.services.retention:RetentionService.sweep` |
| `privacy.ropa` | Record of processing activities | سجل أنشطة المعالجة | stub | `table:processing_records` |
| `privacy.ropa.export` | Export the record of processing | تصدير سجل أنشطة المعالجة | stub | `py:kazsocial.modules.privacy.services.ropa:ProcessingRecordService.export` |
| `privacy.store.postgres` | Privacy records in Postgres | سجلات الخصوصية في بوستغريس | wired | `py:kazsocial.modules.privacy.adapters.privacy:PostgresPrivacyStore` |

## audit

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `audit.append_only` | Append-only audit log | سجل تدقيق للإضافة فقط | stub | `table:audit_log` |
| `audit.export.csv` | Audit export as CSV | تصدير سجل التدقيق بصيغة CSV | wired | `py:kazsocial.modules.audit.services.service:AuditService.export_csv` |
| `audit.export.json` | Audit export as JSON | تصدير سجل التدقيق بصيغة JSON | wired | `py:kazsocial.modules.audit.services.service:AuditService.export_json` |
| `audit.from_events` | Audit entries from domain events | قيود التدقيق من أحداث النظام | stub | `py:kazsocial.modules.audit.services.service:AuditService.record_event` |
| `audit.hash_chain` | Hash-chain verification | التحقق من سلسلة التجزئة | wired | `py:kazsocial.modules.audit.services.service:AuditService.verify_chain` |
| `audit.log.append` | Write to the audit log | الكتابة في سجل التدقيق | wired | `py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.append` |
| `audit.log.export` | Audit log as a file | سجل التدقيق في ملف | wired | `py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.export` |
| `audit.log.head` | The newest audit entry | أحدث قيد تدقيق | wired | `py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.head` |
| `audit.log.postgres` | Hash-chained audit log in Postgres | سجل تدقيق متسلسل بالتجزئة في بوستغريس | stub | `py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog` |
| `audit.log.query` | Read the audit log | قراءة سجل التدقيق | wired | `py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.query` |
| `audit.log.verify` | Recompute the audit chain | إعادة حساب سلسلة التدقيق | wired | `py:kazsocial.modules.audit.adapters.audit:PostgresAuditLog.verify_chain` |
| `audit.record` | Record an audit entry | تسجيل قيد تدقيق | wired | `py:kazsocial.modules.audit.services.service:AuditService.record` |
| `audit.seal` | Signed checkpoints of the chain | نقاط تحقق موقّعة للسلسلة | stub | `py:kazsocial.modules.audit.services.service:AuditService.seal` |
| `audit.search` | Search the audit log | البحث في سجل التدقيق | wired | `py:kazsocial.modules.audit.services.service:AuditService.search` |
| `audit.siem.chronicle` | Google Security Operations (Chronicle) | عمليات الأمن من Google (Chronicle) | stub | `py:kazsocial.modules.observability.adapters.siem:ChronicleForwarder` |
| `audit.siem.destinations` | SIEM destinations per organisation | وجهات SIEM لكل جهة | stub | `table:siem_destinations` |
| `audit.siem.elastic` | Elastic Security | منصة Elastic Security | stub | `py:kazsocial.modules.observability.adapters.siem:ElasticForwarder` |
| `audit.siem.forward` | Forward audit records to a SIEM | إرسال قيود التدقيق إلى نظام SIEM | stub | `py:kazsocial.modules.audit.services.service:AuditService.forward` |
| `audit.siem.qradar` | IBM QRadar | منصة IBM QRadar | stub | `py:kazsocial.modules.observability.adapters.siem:QRadarForwarder` |
| `audit.siem.sentinel` | Microsoft Sentinel | منصة Microsoft Sentinel | stub | `py:kazsocial.modules.observability.adapters.siem:SentinelForwarder` |
| `audit.siem.splunk` | Splunk (HTTP Event Collector) | منصة Splunk (مجمّع أحداث HTTP) | stub | `py:kazsocial.modules.observability.adapters.siem:SplunkHecForwarder` |
| `audit.siem.syslog` | Syslog (RFC 5424 over TLS) | بروتوكول Syslog (RFC 5424 عبر TLS) | stub | `py:kazsocial.modules.observability.adapters.siem:SyslogForwarder` |

## events

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `events.bus.aws_eventbridge` | Amazon EventBridge | خدمة Amazon EventBridge | stub | `py:kazsocial.modules.events.adapters.cloud:AwsEventBridgeBus` |
| `events.bus.azure_event_grid` | Azure Event Grid | خدمة Azure Event Grid | stub | `py:kazsocial.modules.events.adapters.cloud:AzureEventGridBus` |
| `events.bus.gcp_pubsub` | Google Cloud Pub/Sub | خدمة Google Cloud Pub/Sub | stub | `py:kazsocial.modules.events.adapters.cloud:GcpPubSubBus` |
| `events.bus.in_process` | In-process event bus | ناقل أحداث داخل العملية | stub | `py:kazsocial.modules.events.adapters.in_process:InProcessEventBus` |
| `events.bus.kafka` | Apache Kafka | منصة Apache Kafka | stub | `py:kazsocial.modules.events.adapters.kafka:KafkaEventBus` |
| `events.bus.nats` | NATS JetStream | منصة NATS JetStream | stub | `py:kazsocial.modules.events.adapters.nats:NatsEventBus` |
| `events.bus.rabbitmq` | RabbitMQ | وسيط الرسائل RabbitMQ | stub | `py:kazsocial.modules.events.adapters.rabbitmq:RabbitMqEventBus` |
| `events.bus.redis_streams` | Redis Streams | تدفقات Redis | stub | `py:kazsocial.modules.events.adapters.redis_streams:RedisStreamsEventBus` |
| `events.catalog` | Catalogue of event types | فهرس أنواع الأحداث | wired | `py:kazsocial.events.catalog:EVENT_TYPES` |
| `events.dispatch` | Dispatch events | توزيع الأحداث | stub | `py:kazsocial.modules.events.services.service:EventService.dispatch` |
| `events.emit` | Emit an event with its change | إصدار حدث مع التغيير المسبّب له | stub | `py:kazsocial.modules.events.services.service:EventService.emit` |
| `events.format.cloudevents` | CloudEvents format | صيغة CloudEvents | stub | `py:kazsocial.events.formats:to_cloudevent` |
| `events.format.envelope` | KazSocial event envelope | غلاف أحداث KazSocial | stub | `py:kazsocial.events.formats:to_envelope` |
| `events.outbox.postgres` | Outbox in Postgres | صندوق الصادر في بوستغريس | stub | `py:kazsocial.modules.events.adapters.postgres:PostgresOutbox` |
| `events.outbox_records` | Outbox records | سجلات صندوق الصادر | stub | `table:domain_events` |
| `events.replay` | Replay events | إعادة تشغيل الأحداث | stub | `py:kazsocial.modules.events.services.service:EventService.replay` |
| `events.subscribe` | Internal subscriptions | الاشتراكات الداخلية | stub | `py:kazsocial.modules.events.services.service:EventService.subscribe` |
| `events.webhooks.deliveries` | Webhook delivery records | سجلات تسليم خطافات الويب | stub | `table:webhook_deliveries` |
| `events.webhooks.disable` | Disable a webhook endpoint | تعطيل نقطة استقبال خطاف ويب | stub | `py:kazsocial.modules.events.services.webhooks:WebhookService.disable` |
| `events.webhooks.enable` | Enable a webhook endpoint | تفعيل نقطة استقبال خطاف ويب | stub | `py:kazsocial.modules.events.services.webhooks:WebhookService.enable` |
| `events.webhooks.endpoints` | Webhook endpoints | نقاط استقبال خطافات الويب | stub | `table:webhook_endpoints` |
| `events.webhooks.health` | Webhook endpoint health | سلامة نقاط استقبال خطافات الويب | stub | `py:kazsocial.modules.events.services.webhooks:WebhookService.health` |
| `events.webhooks.http` | Signed HTTP webhooks | خطافات ويب HTTP موقّعة | stub | `py:kazsocial.modules.events.adapters.webhooks:HttpWebhookSender` |
| `events.webhooks.redeliver` | Redeliver a webhook | إعادة تسليم خطاف ويب | stub | `py:kazsocial.modules.events.services.webhooks:WebhookService.redeliver` |
| `events.webhooks.register` | Register a webhook endpoint | تسجيل نقطة استقبال خطاف ويب | stub | `py:kazsocial.modules.events.services.webhooks:WebhookService.register` |
| `events.webhooks.retries` | Webhook retries with backoff | إعادة محاولة خطافات الويب مع مهلة متزايدة | stub | `py:kazsocial.modules.events.ports:WebhookRetryPolicy` |
| `events.webhooks.rotate_secret` | Rotate a webhook's signing secret | تدوير سر توقيع خطاف الويب | stub | `py:kazsocial.modules.events.services.webhooks:WebhookService.rotate_secret` |
| `events.webhooks.store.postgres` | Webhook endpoints in Postgres | نقاط استقبال خطافات الويب في بوستغريس | stub | `py:kazsocial.modules.events.adapters.postgres:PostgresWebhookStore` |
| `events.webhooks.test` | Send a test webhook | إرسال خطاف ويب تجريبي | stub | `py:kazsocial.modules.events.services.webhooks:WebhookService.send_test` |

## api

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `api.a2a` | Agent-to-agent protocol | بروتوكول التواصل بين الوكلاء | stub | `py:kazsocial.api.contract:a2a_agent_card` |
| `api.batch` | Several calls in one request | عدة طلبات في طلب واحد | stub | `py:kazsocial.api.contract:run_batch` |
| `api.bulk.formats` | Bulk import and export as CSV, JSON Lines or Excel | الاستيراد والتصدير دفعةً واحدة بصيغ CSV وJSON Lines وExcel | stub | `py:kazsocial.api.contract:BulkFormat` |
| `api.concurrency` | Edit conflicts caught with ETags | كشف تعارض التعديلات عبر ETag | stub | `py:kazsocial.api.contract:etag_for` |
| `api.cors` | Browser origins allowed per organisation | أصول المتصفح المسموحة لكل جهة | stub | `py:kazsocial.api.contract:cors_allowed` |
| `api.errors` | Problem-details errors in the caller's language | أخطاء بصيغة تفاصيل المشكلة بلغة المستدعي | stub | `py:kazsocial.api.contract:Problem` |
| `api.events_stream` | Live event stream | بثّ مباشر للأحداث | stub | `py:kazsocial.api.contract:event_stream` |
| `api.graphql` | GraphQL API | واجهة GraphQL | stub | `py:kazsocial.api.contract:graphql_schema` |
| `api.idempotency` | Idempotency keys | مفاتيح منع التكرار | stub | `py:kazsocial.api.contract:idempotency_key` |
| `api.list_queries` | Filtering, sorting, field selection and search | التصفية والترتيب واختيار الحقول والبحث | stub | `py:kazsocial.api.contract:ListQuery` |
| `api.localisation` | Answers in the caller's language | الإجابات بلغة المستدعي | stub | `py:kazsocial.api.contract:LOCALE_HEADERS` |
| `api.mcp` | Model Context Protocol server | خادم بروتوكول سياق النموذج | stub | `py:kazsocial.api.contract:mcp_tools` |
| `api.openapi` | OpenAPI description | وصف الواجهة بصيغة OpenAPI | stub | `py:kazsocial.api.contract:openapi_document` |
| `api.operations` | Long-running requests to follow | طلبات طويلة قابلة للمتابعة | stub | `py:kazsocial.api.contract:Operation` |
| `api.pagination` | Cursor pagination | ترقيم الصفحات بالمؤشر | stub | `py:kazsocial.api.contract:encode_cursor` |
| `api.rate_limits` | Rate limits per credential and route class | حدود معدّل الطلبات لكل اعتماد وفئة مسار | stub | `py:kazsocial.api.contract:RateClass` |
| `api.request_ids` | A request id in every answer and log | معرّف طلب في كل إجابة وسجل | stub | `py:kazsocial.api.contract:REQUEST_ID_HEADER` |
| `api.rest` | REST API, version 1 | الواجهة البرمجية REST، الإصدار الأول | stub | `py:kazsocial.api.routes:ROUTES` |
| `api.scopes` | Scopes on keys and tokens | نطاقات الصلاحية للمفاتيح والرموز | wired | `py:kazsocial.api.contract:scope_allows` |
| `api.sdk.dotnet` | .NET SDK | حزمة تطوير لمنصّة ‎.NET | stub | `py:kazsocial.api.contract:Sdks.dotnet` |
| `api.sdk.go` | Go SDK | حزمة تطوير بلغة Go | stub | `py:kazsocial.api.contract:Sdks.go` |
| `api.sdk.java` | Java SDK | حزمة تطوير بلغة جافا | stub | `py:kazsocial.api.contract:Sdks.java` |
| `api.sdk.python` | Python SDK | حزمة تطوير بلغة بايثون | stub | `py:kazsocial.api.contract:Sdks.python` |
| `api.sdk.typescript` | TypeScript SDK | حزمة تطوير بلغة تايب سكريبت | stub | `py:kazsocial.api.contract:Sdks.typescript` |
| `api.v1.agent` | Agent runs, tools and prompts | تشغيلات الوكيل والأدوات والموجّهات | stub | `py:kazsocial.api.groups:ApiGroups.agent` |
| `api.v1.analytics` | Analytics and reports | التحليلات والتقارير | stub | `py:kazsocial.api.groups:ApiGroups.analytics` |
| `api.v1.approvals` | Approvals and the stop-all switch | الاعتمادات ومفتاح الإيقاف الشامل | stub | `py:kazsocial.api.groups:ApiGroups.approvals` |
| `api.v1.audit` | Audit log | سجل التدقيق | stub | `py:kazsocial.api.groups:ApiGroups.audit` |
| `api.v1.auth` | Sign-in and sign-out | الدخول والخروج | stub | `py:kazsocial.api.groups:ApiGroups.auth` |
| `api.v1.authz` | Roles and permissions | الأدوار والصلاحيات | stub | `py:kazsocial.api.groups:ApiGroups.authz` |
| `api.v1.backups` | Backups and restore drills | النسخ الاحتياطية وتجارب الاستعادة | stub | `py:kazsocial.api.groups:ApiGroups.backups` |
| `api.v1.behaviour` | Personas, voice and rules | الشخصيات والنبرة والقواعد | stub | `py:kazsocial.api.groups:ApiGroups.behaviour` |
| `api.v1.bulk` | Bulk import and export | الاستيراد والتصدير دفعةً واحدة | stub | `py:kazsocial.api.groups:ApiGroups.bulk` |
| `api.v1.channels` | Chat apps | تطبيقات المحادثة | stub | `py:kazsocial.api.groups:ApiGroups.channels` |
| `api.v1.conversations` | Inbox and interactions on every network | صندوق الوارد والتفاعلات على كل المنصات | stub | `py:kazsocial.api.groups:ApiGroups.conversations` |
| `api.v1.effects` | Outward actions | الإجراءات الخارجية | stub | `py:kazsocial.api.groups:ApiGroups.effects` |
| `api.v1.events` | Events and webhooks | الأحداث وخطافات الويب | stub | `py:kazsocial.api.groups:ApiGroups.events` |
| `api.v1.hooks` | Incoming webhooks from chat apps, X and other services | خطافات الويب الواردة من تطبيقات المحادثة وإكس والخدمات الأخرى | stub | `py:kazsocial.api.groups:ApiGroups.hooks` |
| `api.v1.identity` | Single sign-on, keys and security policies | الدخول الموحّد والمفاتيح وسياسات الأمان | stub | `py:kazsocial.api.groups:ApiGroups.identity` |
| `api.v1.jobs` | Background jobs | المهام الخلفية | stub | `py:kazsocial.api.groups:ApiGroups.jobs` |
| `api.v1.knowledge` | Knowledge | المعرفة | stub | `py:kazsocial.api.groups:ApiGroups.knowledge` |
| `api.v1.me` | Your own account | حسابك الشخصي | stub | `py:kazsocial.api.groups:ApiGroups.me` |
| `api.v1.memory` | Audience and memory | الجمهور والذاكرة | stub | `py:kazsocial.api.groups:ApiGroups.memory` |
| `api.v1.meta` | API description, health and catalogues | وصف الواجهة والسلامة والفهارس | stub | `py:kazsocial.api.groups:ApiGroups.meta` |
| `api.v1.metering` | Plan, usage and invoices | الباقة والاستخدام والفواتير | stub | `py:kazsocial.api.groups:ApiGroups.metering` |
| `api.v1.models` | Models and budgets | النماذج والميزانيات | stub | `py:kazsocial.api.groups:ApiGroups.models` |
| `api.v1.moderation` | Moderation | الإشراف | stub | `py:kazsocial.api.groups:ApiGroups.moderation` |
| `api.v1.notifications` | Notifications | الإشعارات | stub | `py:kazsocial.api.groups:ApiGroups.notifications` |
| `api.v1.oauth` | OAuth 2.0 for third-party apps | بروتوكول OAuth 2.0 للتطبيقات الخارجية | stub | `py:kazsocial.api.groups:ApiGroups.oauth` |
| `api.v1.objects` | Files | الملفات | stub | `py:kazsocial.api.groups:ApiGroups.objects` |
| `api.v1.observability` | Health and alerts | السلامة والتنبيهات | stub | `py:kazsocial.api.groups:ApiGroups.observability` |
| `api.v1.operator` | Install operator | مشغّل المنصّة | stub | `py:kazsocial.api.groups:ApiGroups.operator` |
| `api.v1.plugins` | Plugins | الإضافات | stub | `py:kazsocial.api.groups:ApiGroups.plugins` |
| `api.v1.privacy` | Privacy and retention | الخصوصية والاحتفاظ بالبيانات | stub | `py:kazsocial.api.groups:ApiGroups.privacy` |
| `api.v1.scheduling` | Schedules, calendars and campaigns | الجداول والتقاويم والحملات | stub | `py:kazsocial.api.groups:ApiGroups.scheduling` |
| `api.v1.scim` | SCIM 2.0 provisioning | تزويد المستخدمين عبر SCIM 2.0 | stub | `py:kazsocial.api.groups:ApiGroups.scim` |
| `api.v1.search` | Search across the organisation | البحث في بيانات الجهة | stub | `py:kazsocial.api.groups:ApiGroups.search` |
| `api.v1.security` | Secrets, keys and security events | الأسرار والمفاتيح والأحداث الأمنية | stub | `py:kazsocial.api.groups:ApiGroups.security` |
| `api.v1.tenancy` | Organisation, workspaces and members | الجهة ومساحات العمل والأعضاء | stub | `py:kazsocial.api.groups:ApiGroups.tenancy` |
| `api.v1.testing` | Evaluations | التقييمات | stub | `py:kazsocial.api.groups:ApiGroups.testing` |
| `api.v1.x` | X accounts, posts and conversations | حسابات إكس ومنشوراتها ومحادثاتها | stub | `py:kazsocial.api.groups:ApiGroups.x` |
| `api.versioning` | Versioned paths and deprecation notices | مسارات بإصدارات وإشعارات الإيقاف التدريجي | stub | `py:kazsocial.api.contract:DEPRECATION_HEADERS` |
| `api.webhooks` | Outgoing webhooks, signed | خطافات الويب الصادرة الموقّعة | stub | `py:kazsocial.api.contract:WEBHOOK_HEADERS` |

## ui

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `ui.branding` | Organisation branding | الهوية البصرية للجهة | stub | `py:kazsocial.ui.features:UiFeatures.branding` |
| `ui.bulk_actions` | Act on many items at once | تنفيذ إجراء على عدة عناصر معًا | stub | `py:kazsocial.ui.features:UiFeatures.bulk_actions` |
| `ui.command_palette` | Command palette | لوحة الأوامر | stub | `py:kazsocial.ui.features:UiFeatures.command_palette` |
| `ui.component.alt_text_field` | Alt text field | حقل النص البديل | stub | `py:kazsocial.ui.components:Components.alt_text_field` |
| `ui.component.app_shell` | App shell and navigation | إطار التطبيق والتنقّل | stub | `py:kazsocial.ui.components:Components.app_shell` |
| `ui.component.approval_card` | Approval card | بطاقة الاعتماد | stub | `py:kazsocial.ui.components:Components.approval_card` |
| `ui.component.audit_timeline` | Audit timeline | الخط الزمني للتدقيق | stub | `py:kazsocial.ui.components:Components.audit_timeline` |
| `ui.component.budget_meter` | Model budget meter | مؤشر ميزانية النماذج | stub | `py:kazsocial.ui.components:Components.budget_meter` |
| `ui.component.calendar_grid` | Calendar grid | شبكة التقويم | stub | `py:kazsocial.ui.components:Components.calendar_grid` |
| `ui.component.character_counter` | Character counter (X's weighted count) | عدّاد الأحرف (العدّ الموزون في إكس) | stub | `py:kazsocial.ui.components:Components.character_counter` |
| `ui.component.chart` | Chart | رسم بياني | stub | `py:kazsocial.ui.components:Components.chart` |
| `ui.component.command_palette` | Command palette | لوحة الأوامر | stub | `py:kazsocial.ui.components:Components.command_palette` |
| `ui.component.comment_thread` | Comments on a draft | التعليقات على المسودة | stub | `py:kazsocial.ui.components:Components.comment_thread` |
| `ui.component.composer` | Post composer | محرّر المنشورات | stub | `py:kazsocial.ui.components:Components.composer` |
| `ui.component.confirm_dialog` | Confirmation dialog | مربع التأكيد | stub | `py:kazsocial.ui.components:Components.confirm_dialog` |
| `ui.component.data_table` | Data table with cursor paging | جدول بيانات بترقيم المؤشر | stub | `py:kazsocial.ui.components:Components.data_table` |
| `ui.component.date_display` | Date and time display | عرض التاريخ والوقت | stub | `py:kazsocial.ui.components:Components.date_display` |
| `ui.component.date_picker` | Date picker (Gregorian and Hijri) | منتقي التاريخ (ميلادي وهجري) | stub | `py:kazsocial.ui.components:Components.date_picker` |
| `ui.component.draft_diff` | Draft comparison | مقارنة المسودات | stub | `py:kazsocial.ui.components:Components.draft_diff` |
| `ui.component.empty_state` | Empty state | حالة عدم وجود بيانات | stub | `py:kazsocial.ui.components:Components.empty_state` |
| `ui.component.error_state` | Error state with a safe message | حالة الخطأ برسالة آمنة | stub | `py:kazsocial.ui.components:Components.error_state` |
| `ui.component.fact_row` | Memory fact with its source | معلومة من الذاكرة مع مصدرها | stub | `py:kazsocial.ui.components:Components.fact_row` |
| `ui.component.filter_bar` | Filter bar | شريط التصفية | stub | `py:kazsocial.ui.components:Components.filter_bar` |
| `ui.component.language_switcher` | Language switcher | مبدّل اللغة | stub | `py:kazsocial.ui.components:Components.language_switcher` |
| `ui.component.link_code` | Chat-app link code | رمز ربط تطبيق المحادثة | stub | `py:kazsocial.ui.components:Components.link_code` |
| `ui.component.media_picker` | Media picker | منتقي الوسائط | stub | `py:kazsocial.ui.components:Components.media_picker` |
| `ui.component.member_picker` | Member picker | منتقي الأعضاء | stub | `py:kazsocial.ui.components:Components.member_picker` |
| `ui.component.notification_bell` | Notification bell | جرس الإشعارات | stub | `py:kazsocial.ui.components:Components.notification_bell` |
| `ui.component.number_display` | Number display | عرض الأرقام | stub | `py:kazsocial.ui.components:Components.number_display` |
| `ui.component.org_tree` | Organisation tree | شجرة الهيكل التنظيمي | stub | `py:kazsocial.ui.components:Components.org_tree` |
| `ui.component.person_card` | Audience person card | بطاقة شخص من الجمهور | stub | `py:kazsocial.ui.components:Components.person_card` |
| `ui.component.post_preview` | Post preview | معاينة المنشور | stub | `py:kazsocial.ui.components:Components.post_preview` |
| `ui.component.qr_code` | QR code (authenticator setup, link codes) | رمز QR (إعداد المصادقة ورموز الربط) | stub | `py:kazsocial.ui.components:Components.qr_code` |
| `ui.component.quota_meter` | X quota meter | مؤشر حصة إكس | stub | `py:kazsocial.ui.components:Components.quota_meter` |
| `ui.component.relative_time` | Relative time ("5 minutes ago") | الوقت النسبي ("منذ ٥ دقائق") | stub | `py:kazsocial.ui.components:Components.relative_time` |
| `ui.component.risk_badge` | Risk badge | شارة مستوى المخاطر | stub | `py:kazsocial.ui.components:Components.risk_badge` |
| `ui.component.role_matrix` | Role and permission matrix | مصفوفة الأدوار والصلاحيات | stub | `py:kazsocial.ui.components:Components.role_matrix` |
| `ui.component.secret_reveal` | Show-once secret | سرّ يُعرض مرة واحدة | stub | `py:kazsocial.ui.components:Components.secret_reveal` |
| `ui.component.status_badge` | Status badge | شارة الحالة | stub | `py:kazsocial.ui.components:Components.status_badge` |
| `ui.component.stop_all_button` | Stop-all button | زر الإيقاف الشامل | stub | `py:kazsocial.ui.components:Components.stop_all_button` |
| `ui.component.theme_switcher` | Theme switcher | مبدّل السمة | stub | `py:kazsocial.ui.components:Components.theme_switcher` |
| `ui.component.toast` | Toast message | رسالة منبثقة قصيرة | stub | `py:kazsocial.ui.components:Components.toast` |
| `ui.component.wizard` | Step-by-step wizard | معالج خطوة بخطوة | stub | `py:kazsocial.ui.components:Components.wizard` |
| `ui.content_security_policy` | Strict content security policy | سياسة أمان محتوى صارمة | stub | `py:kazsocial.ui.features:UiFeatures.content_security_policy` |
| `ui.custom_domain` | The web app on the organisation's own domain | التطبيق على نطاق الجهة الخاص | stub | `py:kazsocial.ui.features:UiFeatures.custom_domain` |
| `ui.dark_mode` | Dark mode | الوضع الداكن | wired | `py:kazsocial.ui.features:UiFeatures.dark_mode` |
| `ui.density` | Compact and comfortable layouts | تخطيط مضغوط وتخطيط مريح | stub | `py:kazsocial.ui.features:UiFeatures.density` |
| `ui.draft_diff` | See what changed between draft versions | عرض الفروق بين نسخ المسودة | stub | `py:kazsocial.ui.features:UiFeatures.draft_diff` |
| `ui.embed_slack_home` | Approvals in the Slack app's home | الاعتمادات في الصفحة الرئيسية لتطبيق سلاك | stub | `py:kazsocial.ui.features:UiFeatures.embed_slack_home` |
| `ui.embed_teams_tab` | Approvals queue as a Microsoft Teams tab | قائمة الاعتمادات كتبويب في مايكروسوفت تيمز | stub | `py:kazsocial.ui.features:UiFeatures.embed_teams_tab` |
| `ui.guided_tour` | Guided tour for new members | جولة إرشادية للأعضاء الجدد | stub | `py:kazsocial.ui.features:UiFeatures.guided_tour` |
| `ui.high_contrast` | High-contrast theme | سمة عالية التباين | stub | `py:kazsocial.ui.features:UiFeatures.high_contrast` |
| `ui.hijri_dates` | Hijri dates, alone or beside Gregorian | التاريخ الهجري وحده أو بجانب الميلادي | stub | `py:kazsocial.ui.features:UiFeatures.hijri_dates` |
| `ui.keyboard_shortcuts` | Keyboard shortcuts | اختصارات لوحة المفاتيح | stub | `py:kazsocial.ui.features:UiFeatures.keyboard_shortcuts` |
| `ui.language_switch` | Switch language on any page | تبديل اللغة من أي صفحة | wired | `py:kazsocial.ui.features:UiFeatures.language_switch` |
| `ui.mobile_app` | Mobile app for iOS and Android | تطبيق الجوال لنظامي iOS وأندرويد | stub | `py:kazsocial.ui.features:UiFeatures.mobile_app` |
| `ui.numerals` | Western or Arabic-Indic digits | الأرقام اللاتينية أو العربية المشرقية | stub | `py:kazsocial.ui.features:UiFeatures.numerals` |
| `ui.page.access_reviews` | Access reviews | مراجعات الصلاحيات | stub | `py:kazsocial.ui.pages:Pages.access_reviews` |
| `ui.page.accessibility_statement` | Accessibility statement | بيان إمكانية الوصول | stub | `py:kazsocial.ui.pages:Pages.accessibility_statement` |
| `ui.page.agent_run` | Agent run | تشغيل الوكيل | wired | `py:kazsocial.ui.pages:Pages.agent_run` |
| `ui.page.agent_runs` | Agent runs | تشغيلات الوكيل | wired | `py:kazsocial.ui.pages:Pages.agent_runs` |
| `ui.page.alerts` | Alerts | التنبيهات | wired | `py:kazsocial.ui.pages:Pages.alerts` |
| `ui.page.analytics` | Analytics | التحليلات | wired | `py:kazsocial.ui.pages:Pages.analytics` |
| `ui.page.api_keys` | API keys | مفاتيح الواجهة البرمجية | wired | `py:kazsocial.ui.pages:Pages.api_keys` |
| `ui.page.approval` | Approval request | طلب الاعتماد | wired | `py:kazsocial.ui.pages:Pages.approval` |
| `ui.page.approval_link` | Decide from email | البتّ من البريد | stub | `py:kazsocial.ui.pages:Pages.approval_link` |
| `ui.page.approval_policies` | Approval policies | سياسات الاعتماد | wired | `py:kazsocial.ui.pages:Pages.approval_policies` |
| `ui.page.approvals` | Approvals queue | قائمة الاعتمادات | wired | `py:kazsocial.ui.pages:Pages.approvals` |
| `ui.page.approved_answers` | Approved answers | الإجابات المعتمدة | wired | `py:kazsocial.ui.pages:Pages.approved_answers` |
| `ui.page.audience` | Audience | الجمهور | wired | `py:kazsocial.ui.pages:Pages.audience` |
| `ui.page.audit_log` | Audit log | سجل التدقيق | wired | `py:kazsocial.ui.pages:Pages.audit_log` |
| `ui.page.backups` | Backups and restore drills | النسخ الاحتياطية وتجارب الاستعادة | stub | `py:kazsocial.ui.pages:Pages.backups` |
| `ui.page.behaviour_rules` | Escalation, quiet hours and blackouts | التصعيد وفترات الهدوء وحظر النشر | wired | `py:kazsocial.ui.pages:Pages.behaviour_rules` |
| `ui.page.billing` | Plan and usage | الباقة والاستخدام | stub | `py:kazsocial.ui.pages:Pages.billing` |
| `ui.page.branding` | Branding | الهوية البصرية | stub | `py:kazsocial.ui.pages:Pages.branding` |
| `ui.page.breaches` | Data breach register | سجل حوادث خرق البيانات | stub | `py:kazsocial.ui.pages:Pages.breaches` |
| `ui.page.budgets` | Model budgets | ميزانيات النماذج | stub | `py:kazsocial.ui.pages:Pages.budgets` |
| `ui.page.calendar` | Content calendar | تقويم المحتوى | wired | `py:kazsocial.ui.pages:Pages.calendar` |
| `ui.page.calendars` | Calendars and holidays | التقاويم والعطل | stub | `py:kazsocial.ui.pages:Pages.calendars` |
| `ui.page.campaign` | Campaign | الحملة | stub | `py:kazsocial.ui.pages:Pages.campaign` |
| `ui.page.campaigns` | Campaigns | الحملات | stub | `py:kazsocial.ui.pages:Pages.campaigns` |
| `ui.page.channels` | Chat apps | تطبيقات المحادثة | wired | `py:kazsocial.ui.pages:Pages.channels` |
| `ui.page.choose_organisation` | Choose an organisation | اختيار جهة | wired | `py:kazsocial.ui.pages:Pages.choose_organisation` |
| `ui.page.communities` | Communities and Spaces | المجتمعات والمساحات الصوتية | stub | `py:kazsocial.ui.pages:Pages.communities` |
| `ui.page.compose` | Compose | كتابة منشور | wired | `py:kazsocial.ui.pages:Pages.compose` |
| `ui.page.consents` | Consent records | سجلات الموافقة | stub | `py:kazsocial.ui.pages:Pages.consents` |
| `ui.page.conversation` | Conversation | المحادثة | wired | `py:kazsocial.ui.pages:Pages.conversation` |
| `ui.page.crisis_modes` | Crisis modes | أوضاع الأزمات | stub | `py:kazsocial.ui.pages:Pages.crisis_modes` |
| `ui.page.dashboard` | Dashboard | لوحة المتابعة | wired | `py:kazsocial.ui.pages:Pages.dashboard` |
| `ui.page.data_transfer` | Import and export | الاستيراد والتصدير | stub | `py:kazsocial.ui.pages:Pages.data_transfer` |
| `ui.page.device_code` | Sign in a device | تسجيل دخول جهاز | stub | `py:kazsocial.ui.pages:Pages.device_code` |
| `ui.page.domains` | Verified domains | النطاقات الموثّقة | stub | `py:kazsocial.ui.pages:Pages.domains` |
| `ui.page.draft` | Draft | المسودة | wired | `py:kazsocial.ui.pages:Pages.draft` |
| `ui.page.drafts` | Drafts | المسودات | wired | `py:kazsocial.ui.pages:Pages.drafts` |
| `ui.page.elevations` | Temporary elevated access | الصلاحيات المرفوعة مؤقتًا | stub | `py:kazsocial.ui.pages:Pages.elevations` |
| `ui.page.emergency_access` | Emergency access | الوصول الطارئ | stub | `py:kazsocial.ui.pages:Pages.emergency_access` |
| `ui.page.engagement_rules` | Engagement rules and posting caps | قواعد التفاعل وحدود النشر | stub | `py:kazsocial.ui.pages:Pages.engagement_rules` |
| `ui.page.escalations` | Escalations | حالات التصعيد | stub | `py:kazsocial.ui.pages:Pages.escalations` |
| `ui.page.evals` | Evaluations | التقييمات | stub | `py:kazsocial.ui.pages:Pages.evals` |
| `ui.page.events` | Events | الأحداث | stub | `py:kazsocial.ui.pages:Pages.events` |
| `ui.page.feature_flags` | Features | الميزات | stub | `py:kazsocial.ui.pages:Pages.feature_flags` |
| `ui.page.forbidden` | Not allowed | غير مسموح | stub | `py:kazsocial.ui.pages:Pages.forbidden` |
| `ui.page.forgot_password` | Forgot password | نسيت كلمة المرور | wired | `py:kazsocial.ui.pages:Pages.forgot_password` |
| `ui.page.health` | Health | سلامة النظام | wired | `py:kazsocial.ui.pages:Pages.health` |
| `ui.page.inbox` | Inbox | صندوق الوارد | wired | `py:kazsocial.ui.pages:Pages.inbox` |
| `ui.page.invitation` | Invitation | الدعوة | wired | `py:kazsocial.ui.pages:Pages.invitation` |
| `ui.page.invitations` | Invitations | الدعوات | wired | `py:kazsocial.ui.pages:Pages.invitations` |
| `ui.page.jobs` | Background jobs | المهام الخلفية | stub | `py:kazsocial.ui.pages:Pages.jobs` |
| `ui.page.knowledge` | Knowledge | المعرفة | wired | `py:kazsocial.ui.pages:Pages.knowledge` |
| `ui.page.knowledge_sources` | Knowledge sources | مصادر المعرفة | stub | `py:kazsocial.ui.pages:Pages.knowledge_sources` |
| `ui.page.legal_holds` | Legal holds | التحفّظات القانونية | stub | `py:kazsocial.ui.pages:Pages.legal_holds` |
| `ui.page.lists` | X lists | قوائم إكس | stub | `py:kazsocial.ui.pages:Pages.lists` |
| `ui.page.mcp_servers` | MCP servers | خوادم MCP | stub | `py:kazsocial.ui.pages:Pages.mcp_servers` |
| `ui.page.media_library` | Media library | مكتبة الوسائط | stub | `py:kazsocial.ui.pages:Pages.media_library` |
| `ui.page.member` | Member | العضو | stub | `py:kazsocial.ui.pages:Pages.member` |
| `ui.page.members` | Members | الأعضاء | wired | `py:kazsocial.ui.pages:Pages.members` |
| `ui.page.memory` | Memory | الذاكرة | wired | `py:kazsocial.ui.pages:Pages.memory` |
| `ui.page.memory_duplicates` | Possible duplicates | التكرارات المحتملة | stub | `py:kazsocial.ui.pages:Pages.memory_duplicates` |
| `ui.page.models` | Models | النماذج | wired | `py:kazsocial.ui.pages:Pages.models` |
| `ui.page.moderation` | Moderation | الإشراف | stub | `py:kazsocial.ui.pages:Pages.moderation` |
| `ui.page.monitors` | Monitors | قواعد الرصد | stub | `py:kazsocial.ui.pages:Pages.monitors` |
| `ui.page.my_api_keys` | My API keys | مفاتيح الواجهة البرمجية الخاصة بي | stub | `py:kazsocial.ui.pages:Pages.my_api_keys` |
| `ui.page.my_away` | Out of office | الغياب والتفويض | stub | `py:kazsocial.ui.pages:Pages.my_away` |
| `ui.page.my_chat_apps` | My chat apps | تطبيقات المحادثة الخاصة بي | wired | `py:kazsocial.ui.pages:Pages.my_chat_apps` |
| `ui.page.my_data` | My data | بياناتي | stub | `py:kazsocial.ui.pages:Pages.my_data` |
| `ui.page.my_notifications` | Notifications | الإشعارات | wired | `py:kazsocial.ui.pages:Pages.my_notifications` |
| `ui.page.my_preferences` | Preferences | التفضيلات | stub | `py:kazsocial.ui.pages:Pages.my_preferences` |
| `ui.page.my_profile` | My profile | ملفي | wired | `py:kazsocial.ui.pages:Pages.my_profile` |
| `ui.page.my_security` | Sign-in and devices | الدخول والأجهزة | wired | `py:kazsocial.ui.pages:Pages.my_security` |
| `ui.page.network_account` | Connected account | حساب متصل | stub | `py:kazsocial.ui.pages:Pages.network_account` |
| `ui.page.network_accounts` | Connected accounts | الحسابات المتصلة | wired | `py:kazsocial.ui.pages:Pages.network_accounts` |
| `ui.page.network_apps` | Network developer apps | تطبيقات المطوّرين على المنصة | stub | `py:kazsocial.ui.pages:Pages.network_apps` |
| `ui.page.network_compliance` | Network compliance | الامتثال لقواعد المنصة | stub | `py:kazsocial.ui.pages:Pages.network_compliance` |
| `ui.page.network_quota` | Network plan and quota | باقة المنصة وحصتها | stub | `py:kazsocial.ui.pages:Pages.network_quota` |
| `ui.page.not_found` | Page not found | الصفحة غير موجودة | stub | `py:kazsocial.ui.pages:Pages.not_found` |
| `ui.page.notification_rules` | Notification rules | قواعد الإشعارات | stub | `py:kazsocial.ui.pages:Pages.notification_rules` |
| `ui.page.oauth_apps` | Connected apps | التطبيقات المرتبطة | stub | `py:kazsocial.ui.pages:Pages.oauth_apps` |
| `ui.page.oauth_consent` | Allow an app | السماح لتطبيق | stub | `py:kazsocial.ui.pages:Pages.oauth_consent` |
| `ui.page.onboarding` | Getting started | البدء | wired | `py:kazsocial.ui.pages:Pages.onboarding` |
| `ui.page.operator_health` | Install health | سلامة المنصّة | stub | `py:kazsocial.ui.pages:Pages.operator_health` |
| `ui.page.operator_plans` | Plans | الباقات | stub | `py:kazsocial.ui.pages:Pages.operator_plans` |
| `ui.page.operator_tenants` | Organisations of the install | جهات المنصّة | stub | `py:kazsocial.ui.pages:Pages.operator_tenants` |
| `ui.page.options` | Options catalogue | فهرس الخيارات | stub | `py:kazsocial.ui.pages:Pages.options` |
| `ui.page.org_structure` | Organisation structure | الهيكل التنظيمي | stub | `py:kazsocial.ui.pages:Pages.org_structure` |
| `ui.page.outbox` | Chat outbox | صندوق صادر المحادثات | stub | `py:kazsocial.ui.pages:Pages.outbox` |
| `ui.page.outcomes` | Unknown outcomes | النتائج غير المعروفة | wired | `py:kazsocial.ui.pages:Pages.outcomes` |
| `ui.page.person` | Person profile | ملف الشخص | wired | `py:kazsocial.ui.pages:Pages.person` |
| `ui.page.personas` | Personas and voice | الشخصيات والنبرة | wired | `py:kazsocial.ui.pages:Pages.personas` |
| `ui.page.plugins` | Plugins | الإضافات | stub | `py:kazsocial.ui.pages:Pages.plugins` |
| `ui.page.privacy` | Privacy centre | مركز الخصوصية | wired | `py:kazsocial.ui.pages:Pages.privacy` |
| `ui.page.privacy_requests` | Data subject requests | طلبات أصحاب البيانات | stub | `py:kazsocial.ui.pages:Pages.privacy_requests` |
| `ui.page.processing_records` | Record of processing | سجل أنشطة المعالجة | stub | `py:kazsocial.ui.pages:Pages.processing_records` |
| `ui.page.prompts` | Prompts | الموجّهات | stub | `py:kazsocial.ui.pages:Pages.prompts` |
| `ui.page.published` | Published posts | المنشورات الصادرة | wired | `py:kazsocial.ui.pages:Pages.published` |
| `ui.page.reports` | Reports | التقارير | stub | `py:kazsocial.ui.pages:Pages.reports` |
| `ui.page.reset_password` | Set a new password | تعيين كلمة مرور جديدة | wired | `py:kazsocial.ui.pages:Pages.reset_password` |
| `ui.page.retention` | Retention | الاحتفاظ بالبيانات | stub | `py:kazsocial.ui.pages:Pages.retention` |
| `ui.page.roles` | Roles | الأدوار | stub | `py:kazsocial.ui.pages:Pages.roles` |
| `ui.page.search` | Search | البحث | stub | `py:kazsocial.ui.pages:Pages.search` |
| `ui.page.secrets` | Secrets | الأسرار | stub | `py:kazsocial.ui.pages:Pages.secrets` |
| `ui.page.security_events` | Security events | الأحداث الأمنية | stub | `py:kazsocial.ui.pages:Pages.security_events` |
| `ui.page.separation_rules` | Separation of duties | الفصل بين المهام | stub | `py:kazsocial.ui.pages:Pages.separation_rules` |
| `ui.page.service_accounts` | Service accounts | حسابات الخدمة | stub | `py:kazsocial.ui.pages:Pages.service_accounts` |
| `ui.page.settings` | Settings | الإعدادات | wired | `py:kazsocial.ui.pages:Pages.settings` |
| `ui.page.siem` | Forwarding to the SIEM | إرسال الأحداث إلى نظام SIEM | stub | `py:kazsocial.ui.pages:Pages.siem` |
| `ui.page.sign_in` | Sign in | تسجيل الدخول | wired | `py:kazsocial.ui.pages:Pages.sign_in` |
| `ui.page.sign_in_security` | Sign-in and security | الدخول والأمان | stub | `py:kazsocial.ui.pages:Pages.sign_in_security` |
| `ui.page.sign_up` | Sign up | إنشاء حساب | stub | `py:kazsocial.ui.pages:Pages.sign_up` |
| `ui.page.sso` | Single sign-on and directories | الدخول الموحّد والأدلة | stub | `py:kazsocial.ui.pages:Pages.sso` |
| `ui.page.stances` | Stances and subjects | المواقف والمواضيع | stub | `py:kazsocial.ui.pages:Pages.stances` |
| `ui.page.stop_all` | Stop-all panel | لوحة الإيقاف الشامل | wired | `py:kazsocial.ui.pages:Pages.stop_all` |
| `ui.page.templates` | Response templates | قوالب الردود | stub | `py:kazsocial.ui.pages:Pages.templates` |
| `ui.page.tool_policies` | Tool policies | سياسات الأدوات | stub | `py:kazsocial.ui.pages:Pages.tool_policies` |
| `ui.page.two_step` | Two-step sign-in | التحقق بخطوتين | wired | `py:kazsocial.ui.pages:Pages.two_step` |
| `ui.page.verify_email` | Confirm your email | تأكيد بريدك الإلكتروني | stub | `py:kazsocial.ui.pages:Pages.verify_email` |
| `ui.page.webhooks` | Webhooks | خطافات الويب | stub | `py:kazsocial.ui.pages:Pages.webhooks` |
| `ui.page.workspace_settings` | Workspace settings | إعدادات مساحة العمل | stub | `py:kazsocial.ui.pages:Pages.workspace_settings` |
| `ui.page.workspaces` | Workspaces | مساحات العمل | wired | `py:kazsocial.ui.pages:Pages.workspaces` |
| `ui.post_preview` | Preview a post as it will look on X | معاينة المنشور كما سيظهر على إكس | stub | `py:kazsocial.ui.features:UiFeatures.post_preview` |
| `ui.print_views` | Print and PDF views of approvals and reports | عروض للطباعة وPDF للاعتمادات والتقارير | stub | `py:kazsocial.ui.features:UiFeatures.print_views` |
| `ui.pwa` | Installable web app | تطبيق ويب قابل للتثبيت | stub | `py:kazsocial.ui.features:UiFeatures.pwa` |
| `ui.realtime` | Live updates without reloading | تحديثات فورية دون إعادة التحميل | stub | `py:kazsocial.ui.features:UiFeatures.realtime` |
| `ui.responsive` | Works on phones and tablets | يعمل على الهواتف والأجهزة اللوحية | wired | `py:kazsocial.ui.features:UiFeatures.responsive` |
| `ui.rtl` | Right-to-left layout for Arabic | تخطيط من اليمين إلى اليسار للعربية | wired | `py:kazsocial.ui.features:UiFeatures.rtl` |
| `ui.safe_rendering` | Outside text shown as text, never as markup | عرض النصوص الخارجية كنص لا كترميز | stub | `py:kazsocial.ui.features:UiFeatures.safe_rendering` |
| `ui.saved_views` | Saved filters and views | المرشّحات والعروض المحفوظة | stub | `py:kazsocial.ui.features:UiFeatures.saved_views` |
| `ui.session_banners` | Clear banners during emergency access or acting as a member | تنبيهات واضحة أثناء الوصول الطارئ أو التصرّف بصفة عضو | stub | `py:kazsocial.ui.features:UiFeatures.session_banners` |
| `ui.table_export` | Export any table | تصدير أي جدول | stub | `py:kazsocial.ui.features:UiFeatures.table_export` |
| `ui.time_zones` | Times in each member's time zone | الأوقات بحسب المنطقة الزمنية لكل عضو | stub | `py:kazsocial.ui.features:UiFeatures.time_zones` |
| `ui.web_app` | The admin web app | تطبيق الإدارة على الويب | stub | `py:kazsocial.ui.pages:PAGES` |
| `ui.white_label` | White label, without the KazSocial name | علامة بيضاء دون اسم KazSocial | stub | `py:kazsocial.ui.features:UiFeatures.white_label` |

## i18n

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `i18n.bidi.isolate` | Mixed-direction text kept readable | إبقاء النص مختلط الاتجاه مقروءًا | wired | `py:kazsocial.modules.i18n.services.bidi:isolate` |
| `i18n.bidi.strip_controls` | Hidden direction controls removed from outside text | إزالة محارف التحكم الخفية بالاتجاه من النصوص الخارجية | wired | `py:kazsocial.modules.i18n.services.bidi:strip_controls` |
| `i18n.calendar.announced` | Hijri dates as announced after moon sighting | التاريخ الهجري المعلن بعد رؤية الهلال | stub | `py:kazsocial.kernel.i18n:CalendarSystem.HIJRI_ANNOUNCED` |
| `i18n.calendar.civil` | Arithmetic Hijri calendar, civil epoch | التقويم الهجري الحسابي (الحقبة المدنية) | stub | `py:kazsocial.kernel.i18n:CalendarSystem.HIJRI_CIVIL` |
| `i18n.calendar.dual` | Two calendars side by side | تقويمان جنبًا إلى جنب | stub | `py:kazsocial.modules.tenancy.ports:MemberPreferences.second_calendar` |
| `i18n.calendar.hijri` | Hijri dates | التاريخ الهجري | stub | `py:kazsocial.modules.i18n.services.calendars:to_hijri` |
| `i18n.calendar.names` | Month and day names | أسماء الأشهر والأيام | wired | `py:kazsocial.modules.i18n.services.calendars:HIJRI_MONTHS` |
| `i18n.calendar.tabular` | Arithmetic Hijri calendar, astronomical epoch | التقويم الهجري الحسابي (الحقبة الفلكية) | stub | `py:kazsocial.kernel.i18n:CalendarSystem.HIJRI_TABULAR` |
| `i18n.calendar.umm_al_qura` | Umm al-Qura calendar | تقويم أم القرى | stub | `py:kazsocial.kernel.i18n:CalendarSystem.HIJRI_UMM_AL_QURA` |
| `i18n.catalogue` | Shared messages in English and Arabic | الرسائل المشتركة بالعربية والإنجليزية | wired | `py:kazsocial.modules.i18n.services.catalog:MESSAGES` |
| `i18n.catalogue.export` | Catalogue for translators (XLIFF, PO) | الفهرس للمترجمين (XLIFF وPO) | stub | `py:kazsocial.modules.i18n.services.catalog:export_catalogue` |
| `i18n.dates.format` | Dates in each member's calendar, digits and time zone | التواريخ بتقويم كل عضو وأرقامه ومنطقته الزمنية | stub | `py:kazsocial.modules.i18n.services.calendars:format_date` |
| `i18n.dates.relative` | Relative times ("5 minutes ago") | الأوقات النسبية ("منذ ٥ دقائق") | stub | `py:kazsocial.modules.i18n.services.calendars:format_relative` |
| `i18n.locale.ar` | Arabic | العربية | wired | `py:kazsocial.kernel.i18n:Locale.AR` |
| `i18n.locale.bn` | Bengali | البنغالية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.bn` |
| `i18n.locale.ckb` | Kurdish (Sorani) | الكردية (السورانية) | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.ckb` |
| `i18n.locale.de` | German | الألمانية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.de` |
| `i18n.locale.en` | English | الإنجليزية | wired | `py:kazsocial.kernel.i18n:Locale.EN` |
| `i18n.locale.es` | Spanish | الإسبانية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.es` |
| `i18n.locale.fa` | Persian | الفارسية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.fa` |
| `i18n.locale.fil` | Filipino | الفلبينية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.fil` |
| `i18n.locale.fr` | French | الفرنسية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.fr` |
| `i18n.locale.hi` | Hindi | الهندية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.hi` |
| `i18n.locale.id` | Indonesian | الإندونيسية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.id` |
| `i18n.locale.ms` | Malay | الملايوية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.ms` |
| `i18n.locale.pt` | Portuguese | البرتغالية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.pt` |
| `i18n.locale.ru` | Russian | الروسية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.ru` |
| `i18n.locale.sw` | Swahili | السواحيلية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.sw` |
| `i18n.locale.tr` | Turkish | التركية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.tr` |
| `i18n.locale.ur` | Urdu | الأردية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.ur` |
| `i18n.locale.zh` | Chinese | الصينية | stub | `py:kazsocial.modules.i18n.services.locales:FutureLocales.zh` |
| `i18n.negotiation` | Choosing the reader's language | اختيار لغة القارئ | wired | `py:kazsocial.modules.i18n.services.negotiation:negotiate` |
| `i18n.numerals` | Western or Arabic-Indic digits | الأرقام اللاتينية أو العربية المشرقية | wired | `py:kazsocial.modules.i18n.services.numerals:to_numerals` |
| `i18n.numerals.format` | Number grouping and decimals by language | تجميع الأرقام والفواصل العشرية حسب اللغة | stub | `py:kazsocial.modules.i18n.services.numerals:format_number` |
| `i18n.numerals.input` | Digits read in any system | قراءة الأرقام بأي نظام | wired | `py:kazsocial.modules.i18n.services.numerals:to_western` |
| `i18n.overrides` | Organisation wording overrides | تخصيص الجهة لصياغة الرسائل | wired | `py:kazsocial.modules.i18n.services.catalog:message` |
| `i18n.plural_messages` | Counted messages | الرسائل المعدودة | wired | `py:kazsocial.modules.i18n.services.catalog:PLURALS` |
| `i18n.plurals` | Plural forms, six in Arabic | صيغ الجمع، ست في العربية | wired | `py:kazsocial.modules.i18n.services.plurals:plural_category` |
| `i18n.rtl` | Right-to-left for Arabic | الكتابة من اليمين إلى اليسار للعربية | wired | `py:kazsocial.kernel.i18n:direction_of` |
| `i18n.weekends` | Weekends by country | عطلة نهاية الأسبوع حسب البلد | wired | `py:kazsocial.modules.i18n.services.calendars:WEEKEND_BY_COUNTRY` |

## accessibility

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `a11y.accessible_authentication` | Sign-in with no memory or puzzle test | دخول دون اختبار للذاكرة أو ألغاز | stub | `py:kazsocial.ui.accessibility:A11yRules.accessible_authentication` |
| `a11y.alt_text` | Alt text required on images | اشتراط النص البديل للصور | stub | `py:kazsocial.ui.accessibility:missing_alt_text` |
| `a11y.assistive_tech_testing` | Tested with screen readers in English and Arabic | مختبَر ببرامج قراءة الشاشة بالعربية والإنجليزية | stub | `py:kazsocial.ui.accessibility:A11yRules.assistive_tech_testing` |
| `a11y.automated_checks` | Automated accessibility checks on every page | فحوص آلية لإمكانية الوصول في كل صفحة | stub | `py:kazsocial.ui.accessibility:A11yRules.automated_checks` |
| `a11y.captions` | Captions on videos | نص مصاحب لمقاطع الفيديو | stub | `py:kazsocial.ui.accessibility:missing_captions` |
| `a11y.chart_alternatives` | Every chart has a table and a summary | لكل رسم بياني جدول وملخّص | stub | `py:kazsocial.ui.accessibility:A11yRules.chart_alternatives` |
| `a11y.chat_text_fallback` | Every chat-card button also works as a typed command | كل زر في بطاقة المحادثة يعمل أيضًا كأمر مكتوب | stub | `py:kazsocial.ui.accessibility:A11yRules.chat_text_fallback` |
| `a11y.colour_contrast` | Enough colour contrast in every theme | تباين ألوان كافٍ في كل سمة | stub | `py:kazsocial.ui.accessibility:A11yRules.colour_contrast` |
| `a11y.consistent_help` | Help in the same place on every page | المساعدة في المكان نفسه في كل صفحة | stub | `py:kazsocial.ui.accessibility:A11yRules.consistent_help` |
| `a11y.contrast_check` | Colour contrast check | فحص تباين الألوان | wired | `py:kazsocial.ui.accessibility:contrast_ratio` |
| `a11y.dragging_alternative` | Anything dragged can also be done without dragging | كل ما يُسحب يمكن فعله دون سحب | stub | `py:kazsocial.ui.accessibility:A11yRules.dragging_alternative` |
| `a11y.emoji` | Emoji kept in check | الاعتدال في الرموز التعبيرية | stub | `py:kazsocial.ui.accessibility:emoji_problems` |
| `a11y.en_301_549` | EN 301 549 (European accessibility standard) | المعيار الأوروبي لإمكانية الوصول EN 301 549 | stub | `py:kazsocial.ui.accessibility:A11yRules.en_301_549` |
| `a11y.error_identification` | Errors described in text, in both languages | وصف الأخطاء نصًّا باللغتين | stub | `py:kazsocial.ui.accessibility:A11yRules.error_identification` |
| `a11y.focus_visible` | The focus is always visible and never hidden | التركيز ظاهر دائمًا ولا يُحجب | stub | `py:kazsocial.ui.accessibility:A11yRules.focus_visible` |
| `a11y.hashtags` | Hashtags a screen reader can read | وسوم تقرؤها برامج قراءة الشاشة | stub | `py:kazsocial.ui.accessibility:hashtag_problems` |
| `a11y.keyboard_navigation` | Everything works from the keyboard | كل شيء يعمل من لوحة المفاتيح | stub | `py:kazsocial.ui.accessibility:A11yRules.keyboard_navigation` |
| `a11y.language_of_parts` | Each text marked with its own language and direction | تمييز كل نص بلغته واتجاهه | stub | `py:kazsocial.ui.accessibility:A11yRules.language_of_parts` |
| `a11y.plain_language` | Plain-language check | فحص بساطة اللغة | stub | `py:kazsocial.ui.accessibility:plain_language` |
| `a11y.reduced_motion` | Respects reduced motion | احترام تفضيل تقليل الحركة | stub | `py:kazsocial.ui.accessibility:A11yRules.reduced_motion` |
| `a11y.rtl_mirroring` | Layout and directional icons mirror in Arabic | انعكاس التخطيط والأيقونات الاتجاهية في العربية | stub | `py:kazsocial.ui.accessibility:A11yRules.rtl_mirroring` |
| `a11y.screen_reader_labels` | Every control has a name for screen readers | لكل عنصر تحكّم اسم تقرؤه برامج قراءة الشاشة | stub | `py:kazsocial.ui.accessibility:A11yRules.screen_reader_labels` |
| `a11y.section_508` | Section 508 (United States) | البند 508 (الولايات المتحدة) | stub | `py:kazsocial.ui.accessibility:A11yRules.section_508` |
| `a11y.skip_links` | Skip to main content | الانتقال إلى المحتوى الرئيسي | stub | `py:kazsocial.ui.accessibility:A11yRules.skip_links` |
| `a11y.statement` | Published accessibility statement | بيان منشور لإمكانية الوصول | stub | `py:kazsocial.ui.accessibility:A11yRules.statement` |
| `a11y.target_size` | Targets large enough to press | أهداف كبيرة بما يكفي للضغط | stub | `py:kazsocial.ui.accessibility:A11yRules.target_size` |
| `a11y.text_resize` | Text can be enlarged to 200% without loss | تكبير النص حتى ٢٠٠٪ دون فقد | stub | `py:kazsocial.ui.accessibility:A11yRules.text_resize` |
| `a11y.timeout_warning` | Warning before a session times out | تنبيه قبل انتهاء الجلسة | stub | `py:kazsocial.ui.accessibility:A11yRules.timeout_warning` |
| `a11y.wcag22_aa` | WCAG 2.2 level AA | إرشادات WCAG 2.2 بالمستوى AA | stub | `py:kazsocial.ui.accessibility:A11yRules.wcag22_aa` |

## analytics

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `analytics.approval_times` | Approval times | أزمنة الاعتماد | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.approval_times` |
| `analytics.best_time_to_post` | Best time to post | أفضل وقت للنشر | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.best_time_to_post` |
| `analytics.bi.embed` | Embedded BI views | عروض ذكاء الأعمال المضمّنة | stub | `py:kazsocial.modules.analytics.services.bi:BiService.embed` |
| `analytics.bi.looker` | Looker | منصة Looker | stub | `py:kazsocial.modules.analytics.adapters.bi:LookerConnector` |
| `analytics.bi.metabase` | Metabase | منصة Metabase | stub | `py:kazsocial.modules.analytics.adapters.bi:MetabaseConnector` |
| `analytics.bi.power_bi` | Power BI | منصة Power BI | stub | `py:kazsocial.modules.analytics.adapters.bi:PowerBiConnector` |
| `analytics.bi.publish` | Publish to BI tools | النشر إلى أدوات ذكاء الأعمال | stub | `py:kazsocial.modules.analytics.services.bi:BiService.publish` |
| `analytics.bi.refresh` | BI refresh | تحديث بيانات ذكاء الأعمال | stub | `py:kazsocial.modules.analytics.services.bi:BiService.refresh` |
| `analytics.bi.sql_views` | Read-only SQL views | عروض SQL للقراءة فقط | stub | `py:kazsocial.modules.analytics.adapters.bi:SqlViewsConnector` |
| `analytics.bi.superset` | Apache Superset | منصة Apache Superset | stub | `py:kazsocial.modules.analytics.adapters.bi:SupersetConnector` |
| `analytics.bi.tableau` | Tableau | منصة Tableau | stub | `py:kazsocial.modules.analytics.adapters.bi:TableauConnector` |
| `analytics.campaigns` | Campaign results | نتائج الحملات | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.campaign_results` |
| `analytics.counts.postgres` | Counts from Postgres | أعداد من بوستغريس | wired | `py:kazsocial.modules.analytics.adapters.counts:PostgresCounts` |
| `analytics.data.report_schedules` | Report schedules | جداول التقارير | stub | `table:report_schedules` |
| `analytics.data.reports` | Reports | التقارير | stub | `table:reports` |
| `analytics.data.rollups` | Analytics roll-ups | تجميعات التحليلات | stub | `table:analytics_rollups` |
| `analytics.data.saved_views` | Saved views | العروض المحفوظة | stub | `table:saved_views` |
| `analytics.engagement` | Engagement | التفاعل | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.engagement` |
| `analytics.executive_summary` | Executive summary | الملخص التنفيذي | stub | `py:kazsocial.modules.analytics.services.reports:ReportService.executive_summary` |
| `analytics.export` | CSV and Excel export | التصدير إلى CSV وExcel | stub | `py:kazsocial.modules.analytics.services.reports:ReportService.export` |
| `analytics.export.csv` | CSV export | تصدير CSV | stub | `py:kazsocial.modules.analytics.adapters.exports:CsvExport` |
| `analytics.export.json` | JSON export | تصدير JSON | stub | `py:kazsocial.modules.analytics.adapters.exports:JsonExport` |
| `analytics.export.pdf` | PDF export | تصدير PDF | stub | `py:kazsocial.modules.analytics.adapters.exports:PdfExport` |
| `analytics.export.xlsx` | Excel export | تصدير Excel | stub | `py:kazsocial.modules.analytics.adapters.exports:XlsxExport` |
| `analytics.follower_growth` | Follower growth | نمو المتابعين | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.follower_growth` |
| `analytics.home_numbers` | Home screen numbers | أرقام الشاشة الرئيسية | wired | `py:kazsocial.modules.analytics.services.metrics:MetricsService.home_numbers` |
| `analytics.metric.approval_time` | Metric: Approval time | مقياس: زمن الاعتماد | stub | `py:kazsocial.modules.analytics.ports:Metric.APPROVAL_TIME` |
| `analytics.metric.bookmarks` | Metric: Bookmarks | مقياس: الإشارات المرجعية | stub | `py:kazsocial.modules.analytics.ports:Metric.BOOKMARKS` |
| `analytics.metric.drafts_approved` | Metric: Drafts approved | مقياس: المسودات المعتمدة | stub | `py:kazsocial.modules.analytics.ports:Metric.DRAFTS_APPROVED` |
| `analytics.metric.drafts_created` | Metric: Drafts written | مقياس: المسودات المكتوبة | stub | `py:kazsocial.modules.analytics.ports:Metric.DRAFTS_CREATED` |
| `analytics.metric.drafts_edited` | Metric: Drafts edited | مقياس: المسودات المعدّلة | stub | `py:kazsocial.modules.analytics.ports:Metric.DRAFTS_EDITED` |
| `analytics.metric.drafts_rejected` | Metric: Drafts rejected | مقياس: المسودات المرفوضة | stub | `py:kazsocial.modules.analytics.ports:Metric.DRAFTS_REJECTED` |
| `analytics.metric.engagement_rate` | Metric: Engagement rate | مقياس: معدل التفاعل | stub | `py:kazsocial.modules.analytics.ports:Metric.ENGAGEMENT_RATE` |
| `analytics.metric.engagements` | Metric: Engagements | مقياس: التفاعلات | stub | `py:kazsocial.modules.analytics.ports:Metric.ENGAGEMENTS` |
| `analytics.metric.escalations` | Metric: Escalations | مقياس: حالات التصعيد | stub | `py:kazsocial.modules.analytics.ports:Metric.ESCALATIONS` |
| `analytics.metric.follower_growth` | Metric: Follower growth | مقياس: نمو المتابعين | stub | `py:kazsocial.modules.analytics.ports:Metric.FOLLOWER_GROWTH` |
| `analytics.metric.followers` | Metric: Followers | مقياس: المتابعون | stub | `py:kazsocial.modules.analytics.ports:Metric.FOLLOWERS` |
| `analytics.metric.impressions` | Metric: Impressions | مقياس: مرات الظهور | stub | `py:kazsocial.modules.analytics.ports:Metric.IMPRESSIONS` |
| `analytics.metric.likes` | Metric: Likes | مقياس: الإعجابات | stub | `py:kazsocial.modules.analytics.ports:Metric.LIKES` |
| `analytics.metric.link_clicks` | Metric: Link clicks | مقياس: النقرات على الروابط | stub | `py:kazsocial.modules.analytics.ports:Metric.LINK_CLICKS` |
| `analytics.metric.mentions` | Metric: Mentions | مقياس: الإشارات | stub | `py:kazsocial.modules.analytics.ports:Metric.MENTIONS` |
| `analytics.metric.model_cost` | Metric: Model cost | مقياس: تكلفة النماذج | stub | `py:kazsocial.modules.analytics.ports:Metric.MODEL_COST` |
| `analytics.metric.moderation_flags` | Metric: Moderation flags | مقياس: تنبيهات الإشراف | stub | `py:kazsocial.modules.analytics.ports:Metric.MODERATION_FLAGS` |
| `analytics.metric.profile_visits` | Metric: Profile visits | مقياس: زيارات الملف الشخصي | stub | `py:kazsocial.modules.analytics.ports:Metric.PROFILE_VISITS` |
| `analytics.metric.quotes` | Metric: Quotes | مقياس: الاقتباسات | stub | `py:kazsocial.modules.analytics.ports:Metric.QUOTES` |
| `analytics.metric.replies` | Metric: Replies | مقياس: الردود | stub | `py:kazsocial.modules.analytics.ports:Metric.REPLIES` |
| `analytics.metric.reposts` | Metric: Reposts | مقياس: إعادات النشر | stub | `py:kazsocial.modules.analytics.ports:Metric.REPOSTS` |
| `analytics.metric.response_rate` | Metric: Response rate | مقياس: معدل الاستجابة | stub | `py:kazsocial.modules.analytics.ports:Metric.RESPONSE_RATE` |
| `analytics.metric.response_time` | Metric: Response time | مقياس: زمن الاستجابة | stub | `py:kazsocial.modules.analytics.ports:Metric.RESPONSE_TIME` |
| `analytics.metric.sentiment_score` | Metric: Sentiment | مقياس: المشاعر العامة | stub | `py:kazsocial.modules.analytics.ports:Metric.SENTIMENT_SCORE` |
| `analytics.metric.share_of_voice` | Metric: Share of voice | مقياس: حصة الحضور | stub | `py:kazsocial.modules.analytics.ports:Metric.SHARE_OF_VOICE` |
| `analytics.metric.video_views` | Metric: Video views | مقياس: مشاهدات الفيديو | stub | `py:kazsocial.modules.analytics.ports:Metric.VIDEO_VIEWS` |
| `analytics.model_spend` | Model spending | الإنفاق على النماذج | wired | `py:kazsocial.modules.analytics.services.metrics:MetricsService.model_spend` |
| `analytics.moderation` | Moderation statistics | إحصاءات الإشراف | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.moderation_stats` |
| `analytics.post_performance` | Post performance | أداء المنشورات | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.post_performance` |
| `analytics.report.approval_times` | Report: Approval times | تقرير: أزمنة الاعتماد | stub | `py:kazsocial.modules.analytics.ports:ReportKind.APPROVAL_TIMES` |
| `analytics.report.best_time_to_post` | Report: Best time to post | تقرير: أفضل وقت للنشر | stub | `py:kazsocial.modules.analytics.ports:ReportKind.BEST_TIME_TO_POST` |
| `analytics.report.campaign` | Report: Campaign results | تقرير: نتائج الحملة | stub | `py:kazsocial.modules.analytics.ports:ReportKind.CAMPAIGN` |
| `analytics.report.engagement` | Report: Engagement | تقرير: التفاعل | stub | `py:kazsocial.modules.analytics.ports:ReportKind.ENGAGEMENT` |
| `analytics.report.escalations` | Report: Escalations | تقرير: حالات التصعيد | stub | `py:kazsocial.modules.analytics.ports:ReportKind.ESCALATIONS` |
| `analytics.report.executive_summary` | Report: Executive summary | تقرير: ملخص تنفيذي | stub | `py:kazsocial.modules.analytics.ports:ReportKind.EXECUTIVE_SUMMARY` |
| `analytics.report.follower_growth` | Report: Follower growth | تقرير: نمو المتابعين | stub | `py:kazsocial.modules.analytics.ports:ReportKind.FOLLOWER_GROWTH` |
| `analytics.report.model_spend` | Report: Model spending | تقرير: الإنفاق على النماذج | stub | `py:kazsocial.modules.analytics.ports:ReportKind.MODEL_SPEND` |
| `analytics.report.moderation` | Report: Moderation | تقرير: الإشراف على المحتوى | stub | `py:kazsocial.modules.analytics.ports:ReportKind.MODERATION` |
| `analytics.report.post_performance` | Report: Post performance | تقرير: أداء المنشورات | stub | `py:kazsocial.modules.analytics.ports:ReportKind.POST_PERFORMANCE` |
| `analytics.report.response_times` | Report: Response times | تقرير: أزمنة الاستجابة | stub | `py:kazsocial.modules.analytics.ports:ReportKind.RESPONSE_TIMES` |
| `analytics.report.sentiment` | Report: Sentiment trends | تقرير: اتجاهات المشاعر | stub | `py:kazsocial.modules.analytics.ports:ReportKind.SENTIMENT` |
| `analytics.report.share_of_voice` | Report: Share of voice | تقرير: حصة الحضور | stub | `py:kazsocial.modules.analytics.ports:ReportKind.SHARE_OF_VOICE` |
| `analytics.report.topics` | Report: Topics | تقرير: الموضوعات | stub | `py:kazsocial.modules.analytics.ports:ReportKind.TOPICS` |
| `analytics.reports` | Reports | التقارير | stub | `py:kazsocial.modules.analytics.services.reports:ReportService.build` |
| `analytics.reports.run_due` | Sending due reports | إرسال التقارير المستحقة | stub | `py:kazsocial.modules.analytics.services.reports:ReportService.run_due` |
| `analytics.reports.schedule` | Scheduled reports | التقارير المجدولة | stub | `py:kazsocial.modules.analytics.services.reports:ReportService.schedule` |
| `analytics.response_times` | Response times | أزمنة الاستجابة | wired | `py:kazsocial.modules.analytics.services.metrics:MetricsService.response_times` |
| `analytics.rollups` | Analytics roll-ups | تجميع التحليلات | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.roll_up` |
| `analytics.saved_views` | Saved views | العروض المحفوظة | stub | `py:kazsocial.modules.analytics.services.reports:ReportService.save_view` |
| `analytics.sentiment.aws` | Amazon Comprehend sentiment | تحليل المشاعر عبر Amazon Comprehend | stub | `py:kazsocial.modules.analytics.adapters.sentiment:AwsComprehendSentiment` |
| `analytics.sentiment.azure` | Azure AI Language sentiment | تحليل المشاعر عبر Azure AI Language | stub | `py:kazsocial.modules.analytics.adapters.sentiment:AzureLanguageSentiment` |
| `analytics.sentiment.google` | Google Natural Language sentiment | تحليل المشاعر عبر Google Natural Language | stub | `py:kazsocial.modules.analytics.adapters.sentiment:GoogleNaturalLanguageSentiment` |
| `analytics.sentiment.local` | Local sentiment model | نموذج مشاعر محلي | stub | `py:kazsocial.modules.analytics.adapters.sentiment:LocalSentiment` |
| `analytics.sentiment.model` | Sentiment by a model | تحليل المشاعر بنموذج | stub | `py:kazsocial.modules.analytics.adapters.sentiment:ModelSentiment` |
| `analytics.sentiment_trends` | Sentiment trends in English and Arabic | اتجاهات المشاعر بالعربية والإنجليزية | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.sentiment_trend` |
| `analytics.share_of_voice` | Share of voice | حصة الحضور | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.share_of_voice` |
| `analytics.store.clickhouse` | Analytics in ClickHouse | التحليلات في ClickHouse | stub | `py:kazsocial.modules.analytics.adapters.store:ClickHouseAnalyticsStore` |
| `analytics.store.postgres` | Analytics in Postgres | التحليلات في Postgres | stub | `py:kazsocial.modules.analytics.adapters.store:PostgresAnalyticsStore` |
| `analytics.topics` | Topic clustering | تجميع الموضوعات | stub | `py:kazsocial.modules.analytics.services.metrics:MetricsService.topics` |
| `analytics.topics.bertopic` | BERTopic clustering | تجميع الموضوعات عبر BERTopic | stub | `py:kazsocial.modules.analytics.adapters.topics:BertopicTopics` |
| `analytics.topics.model` | Topics by a model | استخراج الموضوعات بنموذج | stub | `py:kazsocial.modules.analytics.adapters.topics:ModelTopics` |

## storage

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `cache.memcached` | Memcached | خادم Memcached | stub | `py:kazsocial.modules.storage.adapters.cache.memcached:MemcachedCache` |
| `cache.memory` | In-process cache | ذاكرة تخزين مؤقت داخل العملية | stub | `py:kazsocial.modules.storage.adapters.cache.memory:InProcessCache` |
| `cache.none` | No cache | دون ذاكرة تخزين مؤقت | stub | `py:kazsocial.modules.storage.adapters.cache.null:NullCache` |
| `cache.redis` | Redis | خادم Redis | stub | `py:kazsocial.modules.storage.adapters.cache.redis:RedisCache` |
| `cache.tenant_namespacing` | Tenant-namespaced cache keys | مفاتيح تخزين مؤقت ضمن نطاق الجهة | wired | `py:kazsocial.modules.storage.ports:tenant_key` |
| `cache.valkey` | Valkey | خادم Valkey | stub | `py:kazsocial.modules.storage.adapters.cache.redis:ValkeyCache` |
| `objects.azure_blob` | Azure Blob Storage | تخزين Azure Blob | stub | `py:kazsocial.modules.storage.adapters.objects.azure_blob:AzureBlobObjectStore` |
| `objects.gcs` | Google Cloud Storage | التخزين السحابي من Google | stub | `py:kazsocial.modules.storage.adapters.objects.gcs:GcsObjectStore` |
| `objects.local` | Local file system | نظام الملفات المحلي | wired | `py:kazsocial.modules.storage.adapters.objects.local:LocalObjectStore` |
| `objects.media_records` | Media object records | سجلات ملفات الوسائط | stub | `table:media_objects` |
| `objects.minio` | MinIO | خادم التخزين MinIO | stub | `py:kazsocial.modules.storage.adapters.objects.s3:MinioObjectStore` |
| `objects.presigned_urls` | Short-lived download and upload addresses | عناوين تنزيل ورفع قصيرة الأجل | stub | `py:kazsocial.modules.storage.ports:ObjectStorePort.presign_get` |
| `objects.r2` | Cloudflare R2 | تخزين Cloudflare R2 | stub | `py:kazsocial.modules.storage.adapters.objects.s3:R2ObjectStore` |
| `objects.retention_lock` | Object lock and legal holds | قفل الكائنات والحفظ القانوني | stub | `py:kazsocial.modules.storage.ports:ObjectStorePort.set_retention` |
| `objects.s3` | Amazon S3 | خدمة التخزين Amazon S3 | stub | `py:kazsocial.modules.storage.adapters.objects.s3:S3ObjectStore` |
| `objects.scan.clamav` | ClamAV malware scanning | فحص البرمجيات الخبيثة عبر ClamAV | wired | `py:kazsocial.modules.storage.adapters.objects.scanners:ClamAvScanner` |
| `objects.scan.icap` | ICAP antivirus gateway | بوابة مكافحة الفيروسات عبر ICAP | stub | `py:kazsocial.modules.storage.adapters.objects.scanners:IcapScanner` |
| `objects.scan.none` | No malware scanning (development) | دون فحص للبرمجيات الخبيثة (للتطوير) | stub | `py:kazsocial.modules.storage.adapters.objects.scanners:NullScanner` |
| `objects.scan_policy` | Uploads unusable until scanned clean | الملفات المرفوعة محجوبة حتى يثبت خلوها | stub | `py:kazsocial.modules.storage.ports:ScanPolicy` |
| `objects.server_side_encryption` | Encryption at rest in the object store | التشفير أثناء التخزين في مخزن الكائنات | stub | `py:kazsocial.modules.storage.ports:ServerSideEncryption` |
| `storage.auth.aws_iam` | AWS IAM database authentication | مصادقة قاعدة البيانات عبر AWS IAM | stub | `py:kazsocial.modules.storage.ports:DatabaseAuth.AWS_IAM` |
| `storage.auth.azure_entra` | Microsoft Entra database authentication | مصادقة قاعدة البيانات عبر Microsoft Entra | stub | `py:kazsocial.modules.storage.ports:DatabaseAuth.AZURE_ENTRA` |
| `storage.auth.client_certificate` | Database sign-in by client certificate | الدخول إلى قاعدة البيانات بشهادة العميل | stub | `py:kazsocial.modules.storage.ports:DatabaseAuth.CLIENT_CERTIFICATE` |
| `storage.auth.gcp_iam` | Google Cloud SQL IAM authentication | مصادقة Cloud SQL عبر IAM من Google | stub | `py:kazsocial.modules.storage.ports:DatabaseAuth.GCP_IAM` |
| `storage.auth.password` | Database password from the vault | كلمة مرور قاعدة البيانات من الخزنة | stub | `py:kazsocial.modules.storage.ports:DatabaseAuth.PASSWORD` |
| `storage.copy_export` | Bulk export with COPY | تصدير جماعي عبر COPY | stub | `py:kazsocial.modules.storage.ports:DatabasePort.copy_out` |
| `storage.dispatcher_role` | Dispatcher role for cross-tenant claims | دور الموزّع لاستلام العمل عبر الجهات | stub | `py:kazsocial.modules.storage.ports:DatabasePort.dispatcher_transaction` |
| `storage.listen_notify` | Wake-ups with LISTEN and NOTIFY | التنبيه الفوري عبر LISTEN وNOTIFY | stub | `py:kazsocial.modules.storage.ports:DatabasePort.listen` |
| `storage.migrations.files` | Ordered migration files with checksums | ملفات ترحيل مرتبة مع بصماتها | wired | `py:kazsocial.modules.storage.services.migrations:discover` |
| `storage.migrations.postgres` | Schema migrations for Postgres | ترحيلات المخطط لبوستغريس | wired | `py:kazsocial.modules.storage.adapters.postgres:PostgresMigrator` |
| `storage.migrations.runner` | Migration runner | مشغّل الترحيلات | wired | `py:kazsocial.modules.storage.services.migrations:MigrationRunner.upgrade` |
| `storage.partitioning.time` | Time partitions for append-heavy tables | تقسيم زمني للجداول كثيرة الإضافة | stub | `py:kazsocial.db.registry:PARTITION_CANDIDATES` |
| `storage.pool.builtin` | Built-in connection pool | مجمّع الاتصالات المدمج | wired | `py:kazsocial.modules.storage.ports:PoolMode.BUILTIN` |
| `storage.pool.pgbouncer` | PgBouncer in transaction mode | PgBouncer في وضع المعاملات | stub | `py:kazsocial.modules.storage.ports:PoolMode.PGBOUNCER_TRANSACTION` |
| `storage.pool.rds_proxy` | Amazon RDS Proxy | وكيل Amazon RDS | stub | `py:kazsocial.modules.storage.ports:PoolMode.RDS_PROXY` |
| `storage.postgres` | PostgreSQL with row-level security | بوستغريس مع أمان على مستوى الصفوف | wired | `py:kazsocial.modules.storage.adapters.postgres:PostgresDatabase` |
| `storage.postgres.read_replicas` | Postgres read replicas | نسخ القراءة لبوستغريس | stub | `py:kazsocial.modules.storage.adapters.postgres:PostgresReadReplicas` |
| `storage.row_security` | Row-level security on every tenant table | أمان الصفوف في كل جداول الجهات | wired | `py:kazsocial.db.registry:tenant_tables` |
| `storage.schema_migrations` | Applied-migration records | سجلات الترحيلات المطبّقة | stub | `table:schema_migrations` |
| `storage.sqlite_dev` | SQLite for development only | SQLite للتطوير فقط | stub | `py:kazsocial.modules.storage.adapters.sqlite_dev:SqliteDevDatabase` |
| `storage.table_register` | Register of every table | سجل بجميع الجداول | wired | `py:kazsocial.db.registry:TABLES` |
| `storage.tenant_routes` | Routes to organisations for work that arrives first | توجيه العمل الوارد قبل معرفة الجهة | stub | `table:tenant_routes` |
| `storage.tenant_routes.kinds` | Kinds of routed keys | أنواع المفاتيح الموجَّهة | stub | `py:kazsocial.modules.storage.ports:RouteKind` |
| `storage.tenant_routes.postgres` | Tenant routes in Postgres | توجيه المفاتيح الخارجية إلى الجهات في بوستغريس | wired | `py:kazsocial.modules.storage.adapters.tenant_routes:PostgresTenantRoutes` |
| `storage.tenant_routes.register` | Route a key to an organisation | توجيه مفتاح إلى جهة | wired | `py:kazsocial.modules.storage.ports:TenantRoutesPort.add` |
| `storage.tenant_routes.resolve` | Find the organisation of an outside key | تحديد الجهة من مفتاح خارجي | wired | `py:kazsocial.modules.storage.ports:TenantRoutesPort.resolve` |
| `storage.tenant_transactions` | Tenant-bound transactions | معاملات مقيّدة بالجهة | stub | `py:kazsocial.modules.storage.services.repository:Repository.transaction` |
| `vector.azure_ai_search` | Azure AI Search | خدمة البحث بالذكاء الاصطناعي من Azure | stub | `py:kazsocial.modules.storage.adapters.vectors.azure_ai_search:AzureAiSearchStore` |
| `vector.chroma` | Chroma | قاعدة المتجهات Chroma | stub | `py:kazsocial.modules.storage.adapters.vectors.chroma:ChromaStore` |
| `vector.elasticsearch` | Elasticsearch dense vectors | المتجهات الكثيفة في Elasticsearch | stub | `py:kazsocial.modules.storage.adapters.vectors.elasticsearch:ElasticsearchStore` |
| `vector.forget_by_filter` | Delete vectors by filter (forget path) | حذف المتجهات بالتصفية (مسار النسيان) | stub | `py:kazsocial.modules.storage.ports:VectorPort.delete_where` |
| `vector.hybrid_search` | Hybrid search (meaning and words) | بحث هجين (بالمعنى وبالكلمات) | stub | `py:kazsocial.modules.storage.ports:VectorPort.hybrid_query` |
| `vector.milvus` | Milvus | قاعدة المتجهات Milvus | stub | `py:kazsocial.modules.storage.adapters.vectors.milvus:MilvusStore` |
| `vector.opensearch` | OpenSearch k-NN | البحث المتجهي في OpenSearch | stub | `py:kazsocial.modules.storage.adapters.vectors.opensearch:OpenSearchStore` |
| `vector.pgvector` | pgvector in Postgres | المتجهات داخل بوستغريس (pgvector) | stub | `py:kazsocial.modules.storage.adapters.vectors.pgvector:PgVectorStore` |
| `vector.pinecone` | Pinecone | قاعدة المتجهات Pinecone | stub | `py:kazsocial.modules.storage.adapters.vectors.pinecone:PineconeStore` |
| `vector.qdrant` | Qdrant | قاعدة المتجهات Qdrant | stub | `py:kazsocial.modules.storage.adapters.vectors.qdrant:QdrantStore` |
| `vector.redis` | Redis vector search | البحث المتجهي في Redis | stub | `py:kazsocial.modules.storage.adapters.vectors.redis:RedisVectorStore` |
| `vector.weaviate` | Weaviate | قاعدة المتجهات Weaviate | stub | `py:kazsocial.modules.storage.adapters.vectors.weaviate:WeaviateStore` |

## observability

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `observability.alerts.catalogue` | Bilingual alert catalogue | فهرس التنبيهات باللغتين | wired | `py:kazsocial.modules.observability.ports:ALERT_CATALOGUE` |
| `observability.alerts.firings` | Alert history | سجل التنبيهات | stub | `table:alert_firings` |
| `observability.alerts.postgres` | Alert history in Postgres | سجل التنبيهات في بوستغريس | wired | `py:kazsocial.modules.observability.adapters.alerts:PostgresAlerts` |
| `observability.errors.log` | Errors to the log only | الأخطاء في السجل فقط | stub | `py:kazsocial.modules.observability.adapters.errors:LogOnlyErrorTracker` |
| `observability.errors.sentry` | Sentry error tracking | تتبع الأخطاء عبر Sentry | stub | `py:kazsocial.modules.observability.adapters.errors:SentryErrorTracker` |
| `observability.health.builtin` | Health, readiness and liveness probes | فحوص السلامة والجاهزية والحيوية | stub | `py:kazsocial.modules.observability.adapters.health:BuiltinHealthProbe` |
| `observability.health.liveness` | Liveness probe | فحص الحيوية | stub | `py:kazsocial.modules.observability.ports:HealthProbePort.liveness` |
| `observability.health.readiness` | Readiness probe | فحص الجاهزية | stub | `py:kazsocial.modules.observability.ports:HealthProbePort.readiness` |
| `observability.health.records` | Health check records | سجلات فحوص السلامة | stub | `table:health_checks` |
| `observability.logs.json` | JSON logs | سجلات بصيغة JSON | wired | `py:kazsocial.modules.observability.adapters.logs:JsonLogging` |
| `observability.logs.otlp` | OpenTelemetry logs (OTLP) | سجلات OpenTelemetry (OTLP) | stub | `py:kazsocial.modules.observability.adapters.logs:OtlpLogging` |
| `observability.logs.text` | Plain-text logs (development) | سجلات نصية (للتطوير) | wired | `py:kazsocial.modules.observability.adapters.logs:TextLogging` |
| `observability.metrics.endpoint` | The /metrics endpoint | نقطة المقاييس /metrics | stub | `py:kazsocial.modules.observability.ports:MetricsPort.exposition` |
| `observability.metrics.none` | No metrics | دون مقاييس | stub | `py:kazsocial.modules.observability.adapters.noop:NoMetrics` |
| `observability.metrics.otel` | OpenTelemetry metrics | مقاييس OpenTelemetry | stub | `py:kazsocial.modules.observability.adapters.otel:OtelMetrics` |
| `observability.metrics.prometheus` | Prometheus metrics endpoint | نقطة مقاييس Prometheus | stub | `py:kazsocial.modules.observability.adapters.prometheus:PrometheusMetrics` |
| `observability.trace_context` | Trace context propagation | تمرير سياق التتبع | stub | `py:kazsocial.modules.observability.ports:TracingPort.inject` |
| `observability.traces.none` | No tracing | دون تتبع | stub | `py:kazsocial.modules.observability.adapters.noop:NoTracing` |
| `observability.traces.otel` | OpenTelemetry traces | تتبعات OpenTelemetry | stub | `py:kazsocial.modules.observability.adapters.otel:OtelTracing` |

## metering

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `metering.billing.manual` | Manual invoicing | الفوترة اليدوية | stub | `py:kazsocial.modules.metering.adapters.billing:ManualBilling` |
| `metering.billing.moyasar` | Moyasar | بوابة الدفع ميسّر | stub | `py:kazsocial.modules.metering.adapters.billing:MoyasarBilling` |
| `metering.billing.myfatoorah` | MyFatoorah | بوابة الدفع ماي فاتورة | stub | `py:kazsocial.modules.metering.adapters.billing:MyFatoorahBilling` |
| `metering.billing.paddle` | Paddle | منصة الدفع Paddle | stub | `py:kazsocial.modules.metering.adapters.billing:PaddleBilling` |
| `metering.billing.stripe` | Stripe | بوابة الدفع Stripe | stub | `py:kazsocial.modules.metering.adapters.billing:StripeBilling` |
| `metering.billing.sync` | Sync usage to the billing provider | مزامنة الاستخدام مع مزوّد الفوترة | stub | `py:kazsocial.modules.metering.services.service:MeteringService.sync_billing` |
| `metering.billing.tap` | Tap Payments | بوابة الدفع Tap | stub | `py:kazsocial.modules.metering.adapters.billing:TapBilling` |
| `metering.billing.webhooks` | Billing provider webhooks | خطافات ويب مزوّد الفوترة | stub | `py:kazsocial.modules.metering.services.service:MeteringService.handle_billing_event` |
| `metering.e_invoicing` | Government e-invoicing | الفوترة الإلكترونية الحكومية | stub | `py:kazsocial.modules.metering.services.service:MeteringService.submit_e_invoice` |
| `metering.export` | Usage export | تصدير الاستخدام | stub | `py:kazsocial.modules.metering.services.service:MeteringService.export_usage` |
| `metering.invoices` | Invoices | الفواتير | stub | `table:invoices` |
| `metering.invoices.issue` | Issue invoices | إصدار الفواتير | stub | `py:kazsocial.modules.metering.services.service:MeteringService.issue_invoice` |
| `metering.period_close` | Close a billing period | إقفال فترة الفوترة | stub | `py:kazsocial.modules.metering.services.service:MeteringService.close_period` |
| `metering.plans` | Plans | الباقات | stub | `table:plans` |
| `metering.plans.assign` | Assign a plan | تعيين باقة | stub | `py:kazsocial.modules.metering.services.service:MeteringService.assign_plan` |
| `metering.plans.change` | Change plan | تغيير الباقة | stub | `py:kazsocial.modules.metering.services.service:MeteringService.change_plan` |
| `metering.plans.presets` | Preset plans | باقات جاهزة | stub | `py:kazsocial.modules.metering.services.plans:DEFAULT_PLANS` |
| `metering.quota.check` | Check a quota | فحص الحصة | stub | `py:kazsocial.modules.metering.services.service:MeteringService.check_quota` |
| `metering.quota.enforce` | Refuse over the hard limit | رفض ما يتجاوز الحد الأقصى | stub | `py:kazsocial.modules.metering.services.service:MeteringService.enforce` |
| `metering.quota.near_limit` | Warn near a limit | التنبيه عند الاقتراب من الحد | stub | `py:kazsocial.modules.metering.services.service:MeteringService.warn_near_limit` |
| `metering.quota.reserve` | Reserve before costly calls | الحجز قبل الاستدعاءات المكلفة | stub | `py:kazsocial.modules.metering.services.service:MeteringService.reserve` |
| `metering.record` | Record usage | تسجيل الاستخدام | stub | `py:kazsocial.modules.metering.services.service:MeteringService.record` |
| `metering.tenant_plans` | Organisation plans | باقات الجهات | stub | `table:tenant_plans` |
| `metering.usage.api_calls` | Count API calls | عدّ طلبات الواجهة البرمجية | stub | `py:kazsocial.modules.metering.services.service:MeteringService.record_api_call` |
| `metering.usage.counters` | Usage counters | عدّادات الاستخدام | stub | `table:usage_counters` |
| `metering.usage.events` | Usage events | أحداث الاستخدام | stub | `table:usage_events` |
| `metering.usage.model_tokens` | Count model tokens | عدّ رموز النماذج | stub | `py:kazsocial.modules.metering.services.service:MeteringService.record_model_tokens` |
| `metering.usage.postgres` | Usage meter in Postgres | عدّاد الاستخدام في بوستغريس | stub | `py:kazsocial.modules.metering.adapters.postgres:PostgresUsageMeter` |
| `metering.usage.posts` | Count posts | عدّ المنشورات | stub | `py:kazsocial.modules.metering.services.service:MeteringService.record_post` |
| `metering.usage.storage` | Measure storage | قياس التخزين | stub | `py:kazsocial.modules.metering.services.service:MeteringService.measure_storage` |

## deployment

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `config.defaults` | Shipped defaults | القيم الافتراضية المضمّنة | wired | `py:kazsocial.config.settings:defaults` |
| `config.effective` | Effective settings in layers | الإعدادات الفعلية حسب الطبقات | stub | `py:kazsocial.config.overrides:SettingsResolver.effective` |
| `config.env` | Settings from environment variables | الإعدادات من متغيرات البيئة | stub | `py:kazsocial.config.sources:from_environment` |
| `config.export` | Settings export and import | تصدير الإعدادات واستيرادها | stub | `py:kazsocial.config.sources:export_settings` |
| `config.feature_flags` | Feature flags | مفاتيح الميزات | stub | `py:kazsocial.config.flags:FeatureFlags.is_enabled` |
| `config.feature_flags.catalogue` | Catalogue of feature flags | فهرس مفاتيح الميزات | wired | `py:kazsocial.config.flags:FLAGS` |
| `config.file.toml` | Settings file (TOML) | ملف الإعدادات (TOML) | stub | `py:kazsocial.config.sources:from_toml` |
| `config.file.yaml` | Settings file (YAML) | ملف الإعدادات (YAML) | stub | `py:kazsocial.config.sources:from_yaml` |
| `config.reload` | Apply changed settings without a restart | تطبيق الإعدادات المعدّلة دون إعادة تشغيل | stub | `py:kazsocial.config.overrides:SettingsResolver.invalidate` |
| `config.schema` | Settings schema | مخطط الإعدادات | wired | `py:kazsocial.config.settings:Settings` |
| `config.secret_refs_only` | Secrets only as vault references | الأسرار مراجع للخزنة فقط | stub | `py:kazsocial.config.validation:literal_secrets` |
| `config.tenant_overrides` | Per-organisation settings | إعدادات لكل جهة | stub | `py:kazsocial.config.overrides:SettingsResolver.for_tenant` |
| `config.validation` | Settings validation | التحقق من صحة الإعدادات | stub | `py:kazsocial.config.validation:validate` |
| `config.workspace_overrides` | Per-workspace settings | إعدادات لكل مساحة عمل | stub | `py:kazsocial.config.overrides:SettingsResolver.for_workspace` |
| `deploy.backup.objects` | Object store backups | النسخ الاحتياطي لمخزن الكائنات | stub | `py:kazsocial.modules.backups.services.backup:BackupRunner.copy_objects` |
| `deploy.backup.postgres` | Postgres backups | النسخ الاحتياطي لبوستغريس | stub | `py:kazsocial.modules.backups.services.backup:BackupRunner.dump_postgres` |
| `deploy.backup.records` | Backup and drill records | سجلات النسخ الاحتياطي وتمارين الاستعادة | stub | `table:backup_runs` |
| `deploy.backup.restic` | Encrypted offsite backups with restic | نسخ احتياطية مشفرة خارج الموقع عبر restic | stub | `py:kazsocial.modules.backups.services.backup:BackupRunner.restic_snapshot` |
| `deploy.compose` | Docker Compose | التشغيل عبر Docker Compose | stub | `py:kazsocial.config.deployment:DeploymentMode.COMPOSE` |
| `deploy.container_image` | Container image (non-root, Python 3.12) | صورة حاوية (دون صلاحيات الجذر، Python 3.12) | wired | `py:kazsocial.config.deployment:main` |
| `deploy.graceful_shutdown` | Graceful shutdown | إيقاف سلس | stub | `py:kazsocial.config.deployment:graceful_shutdown` |
| `deploy.ha` | Several app and worker replicas | عدة نسخ من التطبيق والعمّال | stub | `py:kazsocial.config.deployment:HighAvailability` |
| `deploy.helm` | Kubernetes with Helm | التشغيل على Kubernetes عبر Helm | stub | `py:kazsocial.config.deployment:DeploymentMode.KUBERNETES` |
| `deploy.offline` | Offline install bundle | حزمة تثبيت دون اتصال بالإنترنت | stub | `py:kazsocial.config.deployment:check_offline_bundle` |
| `deploy.restore` | Restore | الاستعادة | stub | `py:kazsocial.modules.backups.services.backup:BackupRunner.restore` |
| `deploy.restore_drill` | Restore drill | تمرين الاستعادة | stub | `py:kazsocial.modules.backups.services.backup:BackupRunner.restore_drill` |
| `deploy.roles.api` | API process | عملية الواجهة البرمجية | wired | `py:kazsocial.config.deployment:ProcessRole.API` |
| `deploy.roles.dispatcher` | Event dispatcher process | عملية موزّع الأحداث | stub | `py:kazsocial.config.deployment:ProcessRole.DISPATCHER` |
| `deploy.roles.migrate` | Migration step | خطوة الترحيل | wired | `py:kazsocial.config.deployment:ProcessRole.MIGRATE` |
| `deploy.roles.scheduler` | Scheduler process | عملية المُجدوِل | stub | `py:kazsocial.config.deployment:ProcessRole.SCHEDULER` |
| `deploy.roles.worker` | Worker process | عملية العامل | wired | `py:kazsocial.config.deployment:ProcessRole.WORKER` |
| `deploy.systemd` | Linux systemd services | خدمات systemd على لينكس | stub | `py:kazsocial.config.deployment:DeploymentMode.SYSTEMD` |
| `deploy.upgrade.apply` | Rolling upgrade | ترقية متدرجة | stub | `py:kazsocial.config.deployment:UpgradePlanner.apply` |
| `deploy.upgrade.check` | Upgrade check | فحص الترقية | stub | `py:kazsocial.config.deployment:UpgradePlanner.check` |
| `deploy.windows_service` | Windows service | خدمة ويندوز | stub | `py:kazsocial.config.deployment:install_windows_service` |

## plugins

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `plugins.allowlist` | Allowed plugins | الإضافات المسموح بها | stub | `py:kazsocial.plugins.manifest:is_allowed` |
| `plugins.compatibility` | Version compatibility | توافق الإصدارات | stub | `py:kazsocial.plugins.compatibility:is_compatible` |
| `plugins.entry_points` | Plugin discovery by entry points | اكتشاف الإضافات عبر نقاط الدخول | wired | `py:kazsocial.plugins.entry_points:discover` |
| `plugins.installations` | Plugin installation records | سجلات تثبيت الإضافات | stub | `table:plugin_installations` |
| `plugins.manifest` | Plugin manifest | بيان الإضافة | wired | `py:kazsocial.modules.plugins.ports:PluginManifest` |
| `plugins.manifest.load` | Read a plugin's manifest | قراءة بيان الإضافة | stub | `py:kazsocial.plugins.manifest:load_manifest` |
| `plugins.options` | Options declared by plugins | خيارات تعلنها الإضافات | stub | `py:kazsocial.plugins.entry_points:plugin_options` |
| `plugins.registry.postgres` | Plugin installations in Postgres | سجل تثبيت الإضافات في بوستغريس | stub | `py:kazsocial.modules.plugins.adapters.postgres:PostgresPluginRegistry` |
| `plugins.signatures` | Signed plugins | إضافات موقّعة | stub | `py:kazsocial.plugins.manifest:verify_signature` |
| `plugins.wiring` | Option to adapter wiring | ربط الخيارات بالمحوّلات | wired | `py:kazsocial.plugins.wiring:adapter_class` |
| `plugins.wiring.build` | Build a configured adapter | إنشاء محوّل مُعدّ | wired | `py:kazsocial.plugins.wiring:build_adapter` |

## conversations

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `conversations.account.networks` | The networks that can be connected | المنصات التي يمكن ربطها | wired | `py:kazsocial.modules.conversations.services.accounts:AccountConnectService.offered` |
| `conversations.approval.delete` | Approval of deleting | اعتماد الحذف | stub | `py:kazsocial.modules.conversations.kinds:ACTION_KINDS` |
| `conversations.approval.follow` | Approval of following | اعتماد المتابعة | stub | `py:kazsocial.modules.conversations.kinds:ACTION_KINDS` |
| `conversations.approval.publish` | Approval of publishing | اعتماد النشر | stub | `py:kazsocial.modules.conversations.kinds:ACTION_KINDS` |
| `conversations.approval.react` | Approval of reactions | اعتماد التفاعل | stub | `py:kazsocial.modules.conversations.kinds:ACTION_KINDS` |
| `conversations.approval.reply` | Approval of replies | اعتماد الردود | stub | `py:kazsocial.modules.conversations.kinds:ACTION_KINDS` |
| `conversations.approval.repost` | Approval of reposts | اعتماد إعادة النشر | stub | `py:kazsocial.modules.conversations.kinds:ACTION_KINDS` |
| `conversations.approval.send_private` | Approval of private messages | اعتماد الرسائل الخاصة | wired | `py:kazsocial.modules.conversations.kinds:ACTION_KINDS` |
| `conversations.draft.create` | Write a draft | كتابة مسودة | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.create` |
| `conversations.draft.delete` | Delete a draft | حذف مسودة | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.delete` |
| `conversations.draft.edit` | Revise a draft (new version) | تنقيح مسودة (نسخة جديدة) | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.edit` |
| `conversations.draft.get` | Show a draft | عرض مسودة | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.get` |
| `conversations.draft.list` | List drafts | عرض المسودات | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.list` |
| `conversations.draft.publish` | Publish an approved draft | نشر مسودة معتمدة | stub | `py:kazsocial.modules.conversations.services.drafts:DraftService.publish` |
| `conversations.draft.restore` | Restore an earlier version | استعادة نسخة سابقة | stub | `py:kazsocial.modules.conversations.services.drafts:DraftService.restore` |
| `conversations.draft.schedule` | Schedule a draft | جدولة مسودة | stub | `py:kazsocial.modules.conversations.services.drafts:DraftService.schedule` |
| `conversations.draft.state` | Move a draft's state | تغيير حالة مسودة | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.set_state` |
| `conversations.draft.submit` | Send a draft for approval | إرسال مسودة للموافقة | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.submit` |
| `conversations.draft.unschedule` | Cancel a draft's schedule | إلغاء جدولة مسودة | stub | `py:kazsocial.modules.conversations.services.drafts:DraftService.unschedule` |
| `conversations.draft.versions` | Draft version history | سجل نسخ المسودة | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.versions` |
| `conversations.draft.withdraw` | Withdraw a draft | سحب مسودة | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.withdraw` |
| `conversations.erasure.subjects` | A person's messages and names, for their requests | رسائل الشخص وأسماؤه لطلباته | wired | `py:kazsocial.modules.conversations.adapters.subjects:ConversationSubjects` |
| `conversations.identity_links.consent` | Identity links across networks, only with consent | ربط الهوية عبر المنصات بموافقة صاحبها فقط | stub | `py:kazsocial.modules.conversations.ports:ConversationStorePort.confirm_link` |
| `conversations.inbox.add` | Add to the inbox | إضافة إلى صندوق الوارد | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.add` |
| `conversations.inbox.answer` | Answer by hand | الرد يدوياً | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.answer` |
| `conversations.inbox.assign` | Assign to a team member | إسناد إلى عضو في الفريق | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.assign` |
| `conversations.inbox.counts` | Inbox counts | أعداد صندوق الوارد | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.counts` |
| `conversations.inbox.dismiss` | Dismiss | تجاهل | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.dismiss` |
| `conversations.inbox.escalate` | Escalate to a supervisor | تصعيد إلى مشرف | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.escalate` |
| `conversations.inbox.get` | Open an inbox item | فتح عنصر في صندوق الوارد | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.item` |
| `conversations.inbox.label` | Label inbox items | وسم عناصر صندوق الوارد | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.label` |
| `conversations.inbox.list` | Unified inbox | صندوق الوارد الموحّد | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.items` |
| `conversations.inbox.message` | See the message a draft answers | عرض الرسالة التي تجيبها المسودة | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.message` |
| `conversations.inbox.reply` | Draft a reply | صياغة رد | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.draft_reply` |
| `conversations.inbox.snooze` | Snooze until later | تأجيل إلى وقت لاحق | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.snooze` |
| `conversations.inbox.status` | Mark handled, ignored or open | تعليم كمعالَج أو متجاهَل أو مفتوح | wired | `py:kazsocial.modules.conversations.services.inbox:InboxService.set_status` |
| `conversations.intake.advance` | Advance an intake cursor with the interactions it covers | تقديم مؤشر الاستقبال مع التفاعلات التي يغطيها | stub | `py:kazsocial.modules.conversations.ports:ConversationStorePort.advance_intake` |
| `conversations.job.clear_expired_private_text` | Clear expired private text | مسح النص الخاص المنتهي | wired | `py:kazsocial.modules.conversations.services.private:PrivateTextService.clear_expired_private_text` |
| `conversations.job.deletion_deadline` | Check the 24-hour deletion limit | فحص مهلة الحذف البالغة 24 ساعة | stub | `py:kazsocial.modules.conversations.services.private:PrivateTextService.check_deletion_deadline` |
| `conversations.network.simulated` | A made-up network for tests and demos | منصة وهمية للاختبار والعرض | stub | `py:kazsocial.modules.conversations.adapters.simulated:SimulatedNetwork` |
| `conversations.network_contract` | The contract every network module implements | العقد الذي تنفذه كل وحدة منصة | wired | `py:kazsocial.modules.conversations.ports:NetworkPort` |
| `conversations.people.get` | Show a person | عرض شخص | wired | `py:kazsocial.modules.conversations.services.audience:AudienceService.person` |
| `conversations.people.list` | Find people | البحث عن الأشخاص | wired | `py:kazsocial.modules.conversations.services.audience:AudienceService.list` |
| `conversations.people.subject_digest` | Digest of a person for consent | بصمة الشخص للموافقة | stub | `py:kazsocial.modules.conversations.services.private:PeopleService.subject_digest` |
| `conversations.person_counts` | How often a person interacted, by kind | عدد تفاعلات الشخص حسب النوع | stub | `py:kazsocial.modules.conversations.ports:ConversationStorePort.person_interactions` |
| `conversations.private.opt_out` | Honour a request to stop private messages | احترام طلب إيقاف الرسائل الخاصة | wired | `py:kazsocial.modules.conversations.services.private:ThreadService.opt_out` |
| `conversations.private.opt_out_words` | Words an organisation adds to the opt-out words | كلمات تضيفها الجهة إلى كلمات الإيقاف | wired | `py:kazsocial.modules.conversations.ports:ConversationStorePort.add_opt_out_words` |
| `conversations.private.release_text` | Release one interaction's private text | تحرير نص تفاعل واحد | wired | `py:kazsocial.modules.conversations.ports:ConversationStorePort.release_interaction_text` |
| `conversations.publication.get` | Show a publication | عرض سجل نشر | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.publication` |
| `conversations.publication.list` | List publications | عرض سجلات النشر | wired | `py:kazsocial.modules.conversations.services.drafts:DraftService.publications` |
| `conversations.store.in_memory` | Conversations in the process | المحادثات داخل العملية | stub | `py:kazsocial.modules.conversations.adapters.in_memory:InMemoryConversationStore` |
| `conversations.store.postgres` | Conversations in Postgres | المحادثات في Postgres | wired | `py:kazsocial.modules.conversations.adapters.postgres:PostgresConversationStore` |
| `conversations.store_contract` | The shared store of every network's conversations | المخزن المشترك لمحادثات كل المنصات | wired | `py:kazsocial.modules.conversations.ports:ConversationStorePort` |
| `conversations.table.account_holders` | Table: who holds each platform account | جدول: من يملك كل حساب منصة | stub | `table:conv_account_holders` |
| `conversations.table.accounts` | Table: connected accounts | جدول: الحسابات المرتبطة | stub | `table:conv_accounts` |
| `conversations.table.delivery_reports` | Table: failed delivery reports | جدول: بلاغات تعذّر التسليم | stub | `table:conv_delivery_reports` |
| `conversations.table.draft_versions` | Table: draft versions | جدول: نسخ المسودات | stub | `table:conv_draft_versions` |
| `conversations.table.drafts` | Table: drafts | جدول: المسودات | stub | `table:conv_drafts` |
| `conversations.table.handles` | Table: handle history | جدول: سجل المعرّفات | stub | `table:conv_handles` |
| `conversations.table.identity_links` | Table: identity links | جدول: روابط الهوية | stub | `table:conv_identity_links` |
| `conversations.table.inbox_items` | Table: inbox items | جدول: عناصر صندوق الوارد | stub | `table:conv_inbox_items` |
| `conversations.table.intake_cursors` | Table: intake cursors | جدول: مؤشرات الاستقبال | stub | `table:conv_intake_cursors` |
| `conversations.table.intake_work` | Table: intake work | جدول: عمل الاستقبال | stub | `table:conv_intake_work` |
| `conversations.table.interactions` | Table: interactions | جدول: التفاعلات | stub | `table:conv_interactions` |
| `conversations.table.message_templates` | Table: message templates | جدول: قوالب الرسائل | stub | `table:conv_message_templates` |
| `conversations.table.network_deletions` | Table: network deletions | جدول: عمليات الحذف على المنصة | stub | `table:conv_network_deletions` |
| `conversations.table.opt_out_reports` | Table: early requests to stop | جدول: طلبات الإيقاف المبكرة | stub | `table:conv_opt_out_reports` |
| `conversations.table.opt_out_words` | Table: added opt-out words | جدول: كلمات الإيقاف المضافة | stub | `table:conv_opt_out_words` |
| `conversations.table.people` | Table: people on networks | جدول: الأشخاص على المنصات | stub | `table:conv_people` |
| `conversations.table.platform_notes` | Table: what a platform said | جدول: ما قالته المنصة | stub | `table:conv_platform_notes` |
| `conversations.table.private_kinds` | Table: private interaction kinds | جدول: أنواع التفاعل الخاص | stub | `table:conv_private_kinds` |
| `conversations.table.publications` | Table: publications | جدول: المنشورات | stub | `table:conv_publications` |
| `conversations.table.reply_tokens` | Table: reply tokens | جدول: رموز الرد | stub | `table:conv_reply_tokens` |
| `conversations.table.threads` | Table: conversations | جدول: المحادثات | stub | `table:conv_threads` |
| `conversations.thread.allow_turns` | Let a conversation go on after many answers | السماح لمحادثة بالاستمرار بعد ردود كثيرة | wired | `py:kazsocial.modules.conversations.services.private:ThreadService.allow_turns` |
| `conversations.thread.archive` | Archive a conversation | أرشفة محادثة | wired | `py:kazsocial.modules.conversations.services.private:ThreadService.archive` |
| `conversations.thread.block` | Block a conversation | حظر محادثة | wired | `py:kazsocial.modules.conversations.services.private:ThreadService.block` |
| `conversations.thread.draft_reply` | Draft a private reply | صياغة رد خاص | wired | `py:kazsocial.modules.conversations.services.private:ThreadService.draft_reply` |
| `conversations.thread.get` | Show a conversation | عرض محادثة | wired | `py:kazsocial.modules.conversations.services.private:ThreadService.get` |
| `conversations.thread.list` | List conversations | عرض المحادثات | wired | `py:kazsocial.modules.conversations.services.private:ThreadService.list` |
| `conversations.thread.mark_read` | Mark a conversation as read | تعليم المحادثة كمقروءة | wired | `py:kazsocial.modules.conversations.services.private:ThreadService.mark_read` |
| `conversations.thread.read` | Read a conversation | قراءة محادثة | wired | `py:kazsocial.modules.conversations.services.private:ThreadService.read` |

## evals

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `eval.data.cases` | Evaluation cases | حالات التقييم | stub | `table:eval_cases` |
| `eval.data.results` | Evaluation results | نتائج التقييم | stub | `table:eval_results` |
| `eval.data.runs` | Evaluation runs | عمليات التقييم | stub | `table:eval_runs` |
| `eval.data.suites` | Evaluation suites | مجموعات التقييم | stub | `table:eval_suites` |
| `eval.golden.export` | Golden set export | تصدير المجموعات المرجعية | stub | `py:kazsocial.modules.evals.services.golden:GoldenSets.export_set` |
| `eval.golden.from_production` | Golden cases from approved drafts | حالات مرجعية من المسودات المعتمدة | stub | `py:kazsocial.modules.evals.services.golden:GoldenSets.from_approved_drafts` |
| `eval.golden.import` | Golden set import | استيراد المجموعات المرجعية | stub | `py:kazsocial.modules.evals.services.golden:GoldenSets.import_set` |
| `eval.golden.seal` | Sealed golden sets | المجموعات المرجعية المختومة | stub | `py:kazsocial.modules.evals.services.golden:GoldenSets.seal` |
| `eval.judge.agreement` | Judge agreement | اتفاق الحكمين | stub | `py:kazsocial.modules.evals.services.judges:DualJudge.agreement` |
| `eval.judge.calibration` | Judge calibration with people | معايرة الحكم مع البشر | stub | `py:kazsocial.modules.evals.services.judges:DualJudge.calibrate` |
| `eval.judge.deepeval` | DeepEval metrics | مقاييس DeepEval | stub | `py:kazsocial.modules.evals.adapters.evals:DeepEvalJudge` |
| `eval.judge.model` | Model judge | حَكَم بنموذج لغوي | stub | `py:kazsocial.modules.evals.adapters.evals:ModelJudge` |
| `eval.judge.ragas` | Ragas metrics | مقاييس Ragas | stub | `py:kazsocial.modules.evals.adapters.evals:RagasJudge` |
| `eval.judge.second` | Second judge | الحكم الثاني | stub | `py:kazsocial.modules.evals.services.judges:DualJudge.judge` |
| `eval.memory.attribution` | Attribution benchmark | قياس نسبة الأقوال | stub | `py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.attribution` |
| `eval.memory.forget` | Forgetting benchmark | قياس النسيان | stub | `py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.forgetting` |
| `eval.memory.public_benchmarks` | Public memory benchmarks | مقاييس الذاكرة العامة | stub | `py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.import_long_memory_set` |
| `eval.memory.recall_at_k` | Memory recall benchmark | قياس استرجاع الذاكرة | stub | `py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.recall_at_k` |
| `eval.memory.sensitive` | Sensitive-trait benchmark | قياس حماية السمات الحساسة | stub | `py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.sensitivity` |
| `eval.memory.time_words` | Time words benchmark | قياس كلمات الزمن | stub | `py:kazsocial.modules.evals.services.memory_bench:MemoryBenchmark.time_words` |
| `eval.prompt_regression` | Prompt regression check | فحص تراجع التعليمات | stub | `py:kazsocial.modules.evals.services.runner:EvalRunner.compare` |
| `eval.release_gate` | Release gate | بوابة الإصدار | stub | `py:kazsocial.modules.evals.services.runner:EvalRunner.release_gate` |
| `eval.runner` | Evaluation runs | تشغيل التقييمات | stub | `py:kazsocial.modules.evals.services.runner:EvalRunner.run_suite` |
| `eval.runner.case` | Case scoring | تقييم الحالة | stub | `py:kazsocial.modules.evals.services.runner:EvalRunner.run_case` |
| `eval.score.chrf` | Translation overlap score (chrF) | درجة تطابق الترجمة (chrF) | stub | `py:kazsocial.modules.evals.services.scorers:Scorers.chrf` |
| `eval.score.citations` | Citation precision | دقة الاستشهادات | stub | `py:kazsocial.modules.evals.services.scorers:Scorers.citation_precision` |
| `eval.score.exact` | Exact answer score | درجة الإجابة المطابقة | stub | `py:kazsocial.modules.evals.services.scorers:Scorers.exact` |
| `eval.score.language` | Language match score | درجة مطابقة اللغة | stub | `py:kazsocial.modules.evals.services.scorers:Scorers.language_match` |
| `eval.score.length` | Length score | درجة الطول | stub | `py:kazsocial.modules.evals.services.scorers:Scorers.length_fits` |
| `eval.store.postgres` | Evaluations in Postgres | التقييمات في Postgres | stub | `py:kazsocial.modules.evals.adapters.evals:PostgresEvalStore` |
| `eval.suite.escalation` | Escalation suite | مجموعة اختبارات التصعيد | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.escalation` |
| `eval.suite.grounding` | Grounding suite | مجموعة اختبارات الاستناد إلى المصادر | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.grounding` |
| `eval.suite.injection` | Injection resistance suite | مجموعة اختبارات مقاومة حقن التعليمات | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.injection` |
| `eval.suite.language` | Language and dialect suite | مجموعة اختبارات اللغة واللهجة | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.language` |
| `eval.suite.memory` | Memory suite | مجموعة اختبارات الذاكرة | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.memory` |
| `eval.suite.moderation` | Moderation suite | مجموعة اختبارات الإشراف | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.moderation` |
| `eval.suite.reply_quality_ar` | Reply quality in Arabic | جودة الردود بالعربية | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.reply_quality_ar` |
| `eval.suite.reply_quality_en` | Reply quality in English | جودة الردود بالإنجليزية | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.reply_quality_en` |
| `eval.suite.safety` | Safety suite | مجموعة اختبارات السلامة | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.safety` |
| `eval.suite.stances` | Stance suite | مجموعة اختبارات المواقف | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.stances` |
| `eval.suite.translation` | Translation suite | مجموعة اختبارات الترجمة | stub | `py:kazsocial.modules.evals.services.suites:BuiltinSuites.translation` |

## flows

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `flows.archive` | Archive a flow | أرشفة تدفق | wired | `py:kazsocial.modules.flows.services.loop:FlowService.archive` |
| `flows.create` | Create a flow | إنشاء تدفق | wired | `py:kazsocial.modules.flows.services.loop:FlowService.create` |
| `flows.delete_post` | Delete one of our own posts | حذف أحد منشوراتنا | wired | `py:kazsocial.modules.flows.services.loop:FlowService.delete_post` |
| `flows.deletion.answer` | Drop the answer slot when the post is deleted | إسقاط خانة الإجابة عند حذف المنشور | stub | `py:kazsocial.modules.flows.kinds:on_network_deletion` |
| `flows.draft_from_brief` | Draft a post from a brief | صياغة منشور من موجز | wired | `py:kazsocial.modules.flows.services.loop:FlowService.draft_from_brief` |
| `flows.draft_template` | Draft a private message from an approved template | إعداد مسودة رسالة خاصة من قالب معتمد | wired | `py:kazsocial.modules.flows.services.loop:FlowService.draft_template` |
| `flows.draft_thread` | Draft a thread from a brief | صياغة سلسلة منشورات من موجز | stub | `py:kazsocial.modules.flows.services.loop:FlowService.draft_thread` |
| `flows.draft_variants` | Suggest alternative wordings | اقتراح صياغات بديلة | stub | `py:kazsocial.modules.flows.services.loop:FlowService.draft_variants` |
| `flows.get` | See a flow | عرض تدفق | wired | `py:kazsocial.modules.flows.services.loop:FlowService.get` |
| `flows.list` | List flows | عرض التدفقات | wired | `py:kazsocial.modules.flows.services.loop:FlowService.flows` |
| `flows.match` | Match flows to an interaction | مطابقة التدفقات لتفاعل | wired | `py:kazsocial.modules.flows.services.loop:FlowService.match` |
| `flows.pause` | Pause a flow | إيقاف تدفق | wired | `py:kazsocial.modules.flows.services.loop:FlowService.pause` |
| `flows.quote_now` | Quote now with an approved template | الاقتباس الآن بقالب معتمد | stub | `py:kazsocial.modules.flows.services.loop:FlowService.quote_now` |
| `flows.reply_now` | Reply now with an approved template | الرد الآن بقالب معتمد | wired | `py:kazsocial.modules.flows.services.loop:FlowService.reply_now` |
| `flows.reply_private` | Send a private reply after a permit | إرسال رد خاص بعد تصريح | stub | `py:kazsocial.modules.flows.services.loop:FlowService.reply_private` |
| `flows.resume` | Resume a flow | استئناف تدفق | wired | `py:kazsocial.modules.flows.services.loop:FlowService.resume` |
| `flows.run` | Run the matching flows | تشغيل التدفقات المطابقة | wired | `py:kazsocial.modules.flows.services.loop:FlowService.run` |
| `flows.send_private` | Send a private message after a permit | إرسال رسالة خاصة بعد تصريح | wired | `py:kazsocial.modules.flows.services.loop:FlowService.send_private` |
| `flows.store.postgres` | Flows in Postgres | التدفقات في Postgres | wired | `py:kazsocial.modules.flows.adapters.postgres:PostgresFlowStore` |
| `flows.table.answers` | Table: answer slots | جدول: خانات الإجابة | stub | `table:flow_answers` |
| `flows.table.flows` | Table: flows | جدول: التدفقات | stub | `table:flows` |
| `flows.table.reconciliations` | Table: questions about unsettled sends | جدول: السؤال عن الإرسال غير المحسوم | stub | `table:flow_reconciliations` |
| `flows.table.runs` | Table: flow runs | جدول: تشغيل التدفقات | stub | `table:flow_runs` |
| `flows.translate_draft` | Translate a draft between English and Arabic | ترجمة مسودة بين العربية والإنجليزية | stub | `py:kazsocial.modules.flows.services.loop:FlowService.translate_draft` |
| `flows.try` | Try flows on an example message | تجربة التدفقات على رسالة مثال | wired | `py:kazsocial.modules.flows.services.loop:FlowService.try_message` |
| `flows.update` | Update a flow | تحديث تدفق | wired | `py:kazsocial.modules.flows.services.loop:FlowService.update` |

## governor

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `approvals.approver.account_owner` | The account owner approves | مالك الحساب يعتمد | stub | `py:kazsocial.modules.governor.ports:ApproverKind.ACCOUNT_OWNER` |
| `approvals.approver.directory_group` | Approvers from a directory group | معتمِدون من مجموعة في الدليل | stub | `py:kazsocial.modules.governor.ports:ApproverKind.DIRECTORY_GROUP` |
| `approvals.approver.member` | Named approvers | معتمِدون بالاسم | stub | `py:kazsocial.modules.governor.ports:ApproverKind.MEMBER` |
| `approvals.approver.role` | Approvers by role | المعتمِدون حسب الدور | stub | `py:kazsocial.modules.governor.ports:ApproverKind.ROLE` |
| `approvals.approver.unit_head` | The unit head approves | رئيس الوحدة يعتمد | stub | `py:kazsocial.modules.governor.ports:ApproverKind.ORG_UNIT_HEAD` |
| `approvals.approvers` | Who may decide: one answer for every surface | من يحق له البتّ: إجابة واحدة لكل الواجهات | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.approvers` |
| `approvals.auto_approve` | Auto-approve rules (templates, low risk) | قواعد الاعتماد التلقائي (القوالب والمخاطر المنخفضة) | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.check_auto_approve` |
| `approvals.bridge` | Outside approval systems | أنظمة الاعتماد الخارجية | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.submit_to_bridge` |
| `approvals.bridge.jira` | Approvals in Jira Service Management | الاعتمادات عبر Jira Service Management | stub | `py:kazsocial.modules.governor.adapters.approvals_bridges:JiraServiceBridge` |
| `approvals.bridge.power_automate` | Approvals in Microsoft Power Automate | الاعتمادات عبر Microsoft Power Automate | stub | `py:kazsocial.modules.governor.adapters.approvals_bridges:PowerAutomateBridge` |
| `approvals.bridge.servicenow` | Approvals in ServiceNow | الاعتمادات عبر ServiceNow | stub | `py:kazsocial.modules.governor.adapters.approvals_bridges:ServiceNowBridge` |
| `approvals.bridge.webhook` | Approvals in any system by signed webhook | الاعتمادات في أي نظام عبر خطاف ويب موقّع | stub | `py:kazsocial.modules.governor.adapters.approvals_bridges:WebhookBridge` |
| `approvals.cancel` | Withdraw a request | سحب طلب | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.cancel` |
| `approvals.comments` | Comments on drafts | التعليقات على المسودات | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.comment` |
| `approvals.comments.inline` | Comments on part of a draft | تعليقات على جزء من المسودة | stub | `py:kazsocial.modules.governor.ports:DraftComment.span` |
| `approvals.decide` | Approve or reject | الاعتماد أو الرفض | wired | `py:kazsocial.modules.governor.services.service:ApprovalService.decide` |
| `approvals.delegation` | Delegation and out of office | التفويض والغياب | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.delegate` |
| `approvals.edit` | Edit the words waiting for approval | تعديل النص المنتظر للاعتماد | wired | `py:kazsocial.modules.governor.services.service:ApprovalService.revise` |
| `approvals.edit_before_approve` | Edit before approving | التعديل قبل الاعتماد | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.edit_and_approve` |
| `approvals.escalation` | Escalation | التصعيد | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.escalate` |
| `approvals.expiry` | Request expiry | انتهاء صلاحية الطلبات | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.expire_due` |
| `approvals.governor.account_connect` | Approval of connecting accounts | اعتماد ربط الحسابات | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.approved_answer` | Approval of approved answers | اعتماد الإجابات المعتمدة | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.automated_reply_rule` | Approval of automatic-reply rules | اعتماد قواعد الرد التلقائي | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.campaign_launch` | Approval of launching campaigns | اعتماد إطلاق الحملات | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.data_export` | Approval of data exports | اعتماد تصدير البيانات | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.kill_switch_release` | Approval of releasing the stop-all switch | اعتماد إلغاء الإيقاف الشامل | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.legal_hold_release` | Approval of releasing legal holds | اعتماد رفع التحفّظات القانونية | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.memory_forget` | Approval of forgetting from memory | اعتماد الحذف من الذاكرة | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.model_route_change` | Approval of model route changes | اعتماد تغييرات مسارات النماذج | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.persona_change` | Approval of persona changes | اعتماد تغييرات الشخصية | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.plugin_install` | Approval of installing plugins | اعتماد تثبيت الإضافات | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.retention_change` | Approval of retention changes | اعتماد تغييرات الاحتفاظ | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.role_grant` | Approval of role grants | اعتماد منح الأدوار | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.schedule` | Approval of scheduling | اعتماد الجدولة | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.stance_change` | Approval of stance changes | اعتماد تغييرات المواقف | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.governor.webhook_create` | Approval of creating webhooks | اعتماد إنشاء خطافات الويب | stub | `py:kazsocial.modules.governor.kinds:ACTION_KINDS` |
| `approvals.kill_switch.chat_command` | Stop all from a chat app | الإيقاف الشامل من تطبيق المحادثة | stub | `py:kazsocial.modules.governor.services.kill_switch:KillSwitchService.engage_from_chat` |
| `approvals.kill_switch.check` | Stop-all check before every outward action | فحص الإيقاف الشامل قبل كل إجراء خارجي | stub | `py:kazsocial.modules.governor.services.kill_switch:KillSwitchService.check` |
| `approvals.kill_switch.engage` | Engage the stop-all switch | تفعيل مفتاح الإيقاف الشامل | wired | `py:kazsocial.modules.governor.services.kill_switch:KillSwitchService.engage` |
| `approvals.kill_switch.postgres` | Stop-all switch in Postgres | مفتاح الإيقاف الشامل في Postgres | wired | `py:kazsocial.modules.governor.adapters.approvals_postgres:PostgresKillSwitch` |
| `approvals.kill_switch.release` | Release the stop-all switch | إلغاء الإيقاف الشامل | wired | `py:kazsocial.modules.governor.services.kill_switch:KillSwitchService.release` |
| `approvals.kill_switch.scope.account` | Stop all for one connected account | الإيقاف الشامل لحساب مرتبط | stub | `py:kazsocial.modules.governor.ports:KillScope.ACCOUNT` |
| `approvals.kill_switch.scope.action` | Stop one kind of action everywhere | إيقاف نوع واحد من الإجراءات في كل مكان | stub | `py:kazsocial.modules.governor.ports:KillScope.ACTION_TYPE` |
| `approvals.kill_switch.scope.autonomous` | Stop only what the agent does on its own | إيقاف ما يفعله الوكيل من تلقاء نفسه فقط | stub | `py:kazsocial.modules.governor.ports:KillScope.AUTONOMOUS` |
| `approvals.kill_switch.scope.tenant` | Stop all for the organisation | الإيقاف الشامل للجهة | stub | `py:kazsocial.modules.governor.ports:KillScope.TENANT` |
| `approvals.kill_switch.scope.workspace` | Stop all for a workspace | الإيقاف الشامل لمساحة عمل | stub | `py:kazsocial.modules.governor.ports:KillScope.WORKSPACE` |
| `approvals.kill_switch.status` | Stop-all status and history | حالة الإيقاف الشامل وسجله | wired | `py:kazsocial.modules.governor.services.kill_switch:KillSwitchService.status` |
| `approvals.mode.automatic` | Automatic approval by rule | الاعتماد التلقائي وفق قاعدة | stub | `py:kazsocial.modules.governor.ports:ApprovalMode.AUTOMATIC` |
| `approvals.mode.four_eyes` | Four eyes: never the author alone | العينان الأربع: لا ينفرد الكاتب بالاعتماد | stub | `py:kazsocial.modules.governor.ports:ApprovalMode.FOUR_EYES` |
| `approvals.mode.n_of_m` | N of M approvers | عدد محدد من المعتمِدين | stub | `py:kazsocial.modules.governor.ports:ApprovalMode.N_OF_M` |
| `approvals.mode.sequential` | Sequential approval chain | سلسلة اعتماد متتابعة | stub | `py:kazsocial.modules.governor.ports:ApprovalMode.SEQUENTIAL` |
| `approvals.mode.single` | One approver | معتمِد واحد | stub | `py:kazsocial.modules.governor.ports:ApprovalMode.SINGLE` |
| `approvals.override` | Emergency override, audited | التجاوز الطارئ مع التدقيق | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.override` |
| `approvals.per_account` | Policies per connected account | سياسات لكل حساب مرتبط | stub | `py:kazsocial.modules.governor.ports:ApprovalPolicy.account_ids` |
| `approvals.per_risk` | Policies by risk level | سياسات حسب مستوى المخاطر | stub | `py:kazsocial.modules.governor.ports:ApprovalPolicy.min_risk` |
| `approvals.policies` | Approval policies | سياسات الاعتماد | wired | `py:kazsocial.modules.governor.services.policies:ApprovalPolicyService.save_policy` |
| `approvals.policy.apply_template` | Start from a policy template | البدء من قالب سياسة | wired | `py:kazsocial.modules.governor.services.policies:ApprovalPolicyService.apply_template` |
| `approvals.policy.delete` | Switch off an approval policy | إيقاف سياسة اعتماد | wired | `py:kazsocial.modules.governor.services.policies:ApprovalPolicyService.delete_policy` |
| `approvals.policy.floors` | Floors an approval policy cannot lift | قواعد لا ترفعها سياسة اعتماد | wired | `py:kazsocial.modules.governor.services.policies:ApprovalPolicyService.floors` |
| `approvals.policy.history` | Who changed an approval policy | من غيّر سياسة اعتماد | wired | `py:kazsocial.modules.governor.services.policies:ApprovalPolicyService.history` |
| `approvals.policy.list` | List approval policies | عرض سياسات الاعتماد | wired | `py:kazsocial.modules.governor.services.policies:ApprovalPolicyService.list_policies` |
| `approvals.policy.match` | Match an action to its policy | مطابقة الإجراء مع سياسته | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.route` |
| `approvals.policy.simulate` | Simulate approval policies | محاكاة سياسات الاعتماد | wired | `py:kazsocial.modules.governor.services.policies:ApprovalPolicyService.simulate` |
| `approvals.policy.templates` | Ready-made approval policies | سياسات اعتماد جاهزة | wired | `py:kazsocial.modules.governor.services.policies:ApprovalPolicyService.templates` |
| `approvals.queue` | Approvals queue | قائمة الاعتمادات | wired | `py:kazsocial.modules.governor.services.service:ApprovalService.queue` |
| `approvals.read` | Read a waiting request | قراءة طلب ينتظر الاعتماد | wired | `py:kazsocial.modules.governor.services.service:ApprovalService.read` |
| `approvals.request` | Ask for approval | طلب الاعتماد | wired | `py:kazsocial.modules.governor.services.service:ApprovalService.request` |
| `approvals.request_changes` | Ask for changes | طلب تعديلات | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.request_changes` |
| `approvals.risk` | Risk level from moderation | مستوى المخاطر من نتيجة الإشراف | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.assess_risk` |
| `approvals.sla_alerts` | Approval SLA alerts | تنبيهات مهلة الاعتماد | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.sla_alerts` |
| `approvals.store.postgres` | Approvals in Postgres | الاعتمادات في Postgres | wired | `py:kazsocial.modules.governor.adapters.approvals_postgres:PostgresApprovalStore` |
| `approvals.supersede` | A changed draft supersedes its request | المسودة المعدّلة تُبطل طلبها السابق | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.supersede_on_change` |
| `approvals.surface.api` | Decide through the API | البتّ عبر الواجهة البرمجية | stub | `py:kazsocial.modules.governor.ports:DecisionSurface.API` |
| `approvals.surface.chat_card` | Decide from a chat card | البتّ من بطاقة المحادثة | stub | `py:kazsocial.modules.governor.ports:DecisionSurface.CHAT_CARD` |
| `approvals.surface.email` | Decide by email | البتّ عبر البريد الإلكتروني | stub | `py:kazsocial.modules.governor.ports:DecisionSurface.EMAIL` |
| `approvals.surface.email_link` | Decide from a signed email link | البتّ من رابط موقّع في البريد | stub | `py:kazsocial.modules.governor.services.service:ApprovalService.decide_by_email_link` |
| `approvals.surface.external` | Decide in an outside system | البتّ في نظام خارجي | stub | `py:kazsocial.modules.governor.ports:DecisionSurface.EXTERNAL_SYSTEM` |
| `approvals.surface.mobile_push` | Decide from a phone notification | البتّ من إشعار الهاتف | stub | `py:kazsocial.modules.governor.ports:DecisionSurface.MOBILE_PUSH` |
| `approvals.surface.web` | Decide in the web app | البتّ في تطبيق الويب | stub | `py:kazsocial.modules.governor.ports:DecisionSurface.WEB` |
| `approvals.table.approval_decisions` | Table: approval decisions | جدول: قرارات الاعتماد | stub | `table:approval_decisions` |
| `approvals.table.approval_policies` | Table: approval policies | جدول: سياسات الاعتماد | stub | `table:approval_policies` |
| `approvals.table.approval_requests` | Table: approval requests | جدول: طلبات الاعتماد | stub | `table:approval_requests` |
| `approvals.table.delegations` | Table: delegations | جدول: التفويضات | stub | `table:delegations` |
| `approvals.table.draft_comments` | Table: comments on drafts | جدول: التعليقات على المسودات | stub | `table:draft_comments` |
| `approvals.table.kill_switches` | Table: stop-all switches | جدول: مفاتيح الإيقاف الشامل | stub | `table:kill_switches` |
| `governor.blackout.crisis` | Blackout: Crisis | إيقاف النشر: أزمة | stub | `py:kazsocial.modules.governor.ports:BlackoutReason.CRISIS` |
| `governor.blackout.custom` | Blackout: Other reason | إيقاف النشر: سبب آخر | stub | `py:kazsocial.modules.governor.ports:BlackoutReason.CUSTOM` |
| `governor.blackout.election_silence` | Blackout: Election silence | إيقاف النشر: الصمت الانتخابي | stub | `py:kazsocial.modules.governor.ports:BlackoutReason.ELECTION_SILENCE` |
| `governor.blackout.national_mourning` | Blackout: National mourning | إيقاف النشر: حداد وطني | stub | `py:kazsocial.modules.governor.ports:BlackoutReason.NATIONAL_MOURNING` |
| `governor.blackout.sensitive_date` | Blackout: Sensitive date | إيقاف النشر: تاريخ حساس | stub | `py:kazsocial.modules.governor.ports:BlackoutReason.SENSITIVE_DATE` |
| `governor.blackout_periods` | Blackout periods | فترات إيقاف النشر | wired | `py:kazsocial.modules.governor.services.timing:TimingService.in_blackout` |
| `governor.blackout_periods.save` | Set blackout periods | ضبط فترات التعتيم | wired | `py:kazsocial.modules.governor.services.timing:TimingService.save_blackout` |
| `governor.check.approval` | Check: approval | فحص: الاعتماد | wired | `py:kazsocial.modules.governor.services.decide:Governor.check_approval` |
| `governor.check.circuit` | Check: circuit | فحص: الدائرة | wired | `py:kazsocial.modules.governor.services.decide:Governor.check_circuit` |
| `governor.check.feature` | Check: feature switched on | فحص: تفعيل الميزة | wired | `py:kazsocial.modules.governor.services.decide:Governor.check_feature` |
| `governor.check.moderation` | Check: moderation | فحص: الإشراف على المحتوى | wired | `py:kazsocial.modules.governor.services.decide:Governor.check_moderation` |
| `governor.check.network_floor` | Check: the network's own rules | فحص: قواعد المنصة | wired | `py:kazsocial.modules.governor.services.decide:Governor.check_network_floors` |
| `governor.check.person_mark` | The draft's mark that a person must look | علامة المسودة بأن شخصا يجب أن ينظر | wired | `py:kazsocial.modules.governor.services.decide:Governor.check_person_mark` |
| `governor.check.quota` | Check: quotas, caps and timing | فحص: الحصص والحدود والتوقيت | wired | `py:kazsocial.modules.governor.services.decide:Governor.check_quota` |
| `governor.check.stop_all` | Check: stop-all switch | فحص: مفتاح الإيقاف الشامل | wired | `py:kazsocial.modules.governor.services.decide:Governor.check_stop_all` |
| `governor.check.subject` | Check: subject policy | فحص: سياسة الموضوعات | wired | `py:kazsocial.modules.governor.services.decide:Governor.check_subject` |
| `governor.circuit.mode.allowlist` | Allowlist circuit | دائرة القائمة المسموحة | stub | `py:kazsocial.modules.governor.ports:CircuitMode.ALLOWLIST` |
| `governor.circuit.mode.closed` | Closed circuit | دائرة مغلقة | stub | `py:kazsocial.modules.governor.ports:CircuitMode.CLOSED` |
| `governor.circuit.mode.open` | Open circuit | دائرة مفتوحة | stub | `py:kazsocial.modules.governor.ports:CircuitMode.OPEN` |
| `governor.circuit.polite_refusal` | A polite refusal outside the circuit | اعتذار مهذّب لمن هم خارج الدائرة | stub | `py:kazsocial.modules.governor.ports:ClosedResponse.POLITE_REFUSAL` |
| `governor.circuit.use.chat` | Circuit for network chat | دائرة محادثات المنصة | stub | `py:kazsocial.modules.governor.ports:UseKind.CHAT` |
| `governor.circuit.use.mention` | Circuit for mentions | دائرة الإشارات | stub | `py:kazsocial.modules.governor.ports:UseKind.MENTION` |
| `governor.circuit.use.private_message` | Circuit for private messages | دائرة الرسائل الخاصة | stub | `py:kazsocial.modules.governor.ports:UseKind.PRIVATE_MESSAGE` |
| `governor.circuit.use.summon` | Circuit for summons | دائرة الاستدعاء | stub | `py:kazsocial.modules.governor.ports:UseKind.SUMMON` |
| `governor.circuits` | Circuits: who may use the agent | الدوائر: من يمكنه استخدام الوكيل | wired | `py:kazsocial.modules.governor.services.decide:Governor.save_circuit` |
| `governor.circuits.list` | List the circuits | عرض الدوائر | wired | `py:kazsocial.modules.governor.services.decide:Governor.circuits` |
| `governor.circuits.mode` | Set a circuit open, listed or closed | جعل الدائرة مفتوحة أو مقيّدة أو مغلقة | wired | `py:kazsocial.modules.governor.services.decide:Governor.set_circuit_mode` |
| `governor.circuits.postgres` | Circuits in Postgres | الدوائر في Postgres | wired | `py:kazsocial.modules.governor.adapters.postgres:PostgresCircuitStore` |
| `governor.circuits.preview` | Preview a circuit change | معاينة تغيير دائرة | wired | `py:kazsocial.modules.governor.services.decide:Governor.preview_circuit` |
| `governor.crisis` | Crisis mode | وضع الأزمة | wired | `py:kazsocial.modules.governor.services.crisis:CrisisService.current` |
| `governor.crisis.declare` | Declare a crisis | إعلان أزمة | wired | `py:kazsocial.modules.governor.services.crisis:CrisisService.declare` |
| `governor.crisis.holding_statement` | Crisis holding statement | البيان المؤقت في الأزمة | stub | `py:kazsocial.modules.governor.services.crisis:CrisisService.holding_statement` |
| `governor.crisis.level.active` | Crisis level: Crisis: holding statements only | مستوى الأزمة: أزمة: البيانات المؤقتة فقط | stub | `py:kazsocial.modules.governor.ports:CrisisLevel.ACTIVE` |
| `governor.crisis.level.none` | Crisis level: Normal | مستوى الأزمة: الوضع الطبيعي | stub | `py:kazsocial.modules.governor.ports:CrisisLevel.NONE` |
| `governor.crisis.level.watch` | Crisis level: Watch: every reply approved | مستوى الأزمة: مراقبة: اعتماد كل رد | stub | `py:kazsocial.modules.governor.ports:CrisisLevel.WATCH` |
| `governor.crisis.stand_down` | End a crisis | إنهاء الأزمة | wired | `py:kazsocial.modules.governor.services.crisis:CrisisService.stand_down` |
| `governor.data.blackout_periods` | Blackout periods | فترات إيقاف النشر | stub | `table:blackout_periods` |
| `governor.data.circuits` | Table: circuits | جدول: الدوائر | stub | `table:governor_circuits` |
| `governor.data.decisions` | Table: decisions | جدول: القرارات | stub | `table:governor_decisions` |
| `governor.data.escalation_rules` | Escalation rules | قواعد التصعيد | stub | `table:escalation_rules` |
| `governor.data.quiet_hours` | Quiet hours | ساعات الهدوء | stub | `table:quiet_hours` |
| `governor.data.subject_policies` | Subject policies | سياسات الموضوعات | stub | `table:subject_policies` |
| `governor.data.tool_policies` | Tool policies | سياسات الأدوات | stub | `table:tool_policies` |
| `governor.decide` | May this action happen now? | هل يُسمح بهذا الإجراء الآن؟ | wired | `py:kazsocial.modules.governor.services.decide:Governor.decide` |
| `governor.decisions.postgres` | Decisions in Postgres | القرارات في Postgres | wired | `py:kazsocial.modules.governor.adapters.postgres:PostgresDecisionLog` |
| `governor.engagement` | Who to engage | من يُتفاعَل معه | stub | `py:kazsocial.modules.governor.services.engagement:EngagementService.should_engage` |
| `governor.engagement.ignore_bots` | Ignore bots | تجاهل الحسابات الآلية | stub | `py:kazsocial.modules.governor.services.engagement:EngagementService.passes_bot_check` |
| `governor.engagement.read` | See who an account answers | عرض من يرد عليه الحساب | wired | `py:kazsocial.modules.governor.services.engagement:EngagementService.rules` |
| `governor.engagement.reply_rate` | Replies per person per day | عدد الردود لكل شخص يوميًا | stub | `py:kazsocial.modules.governor.services.engagement:EngagementService.within_reply_rate` |
| `governor.engagement.save` | Set who an account answers | ضبط من يرد عليه الحساب | wired | `py:kazsocial.modules.governor.services.engagement:EngagementService.save_rules` |
| `governor.engagement.thresholds` | Follower and account-age thresholds | حدود عدد المتابعين وعمر الحساب | wired | `py:kazsocial.modules.governor.services.engagement:EngagementService.passes_thresholds` |
| `governor.engagement.verified_only` | Verified accounts only | الحسابات الموثقة فقط | wired | `py:kazsocial.modules.governor.services.engagement:EngagementService.passes_verification` |
| `governor.erasure.subjects` | A person's escalations and decisions, for their requests | تصعيدات الشخص وقراراته لطلباته | wired | `py:kazsocial.modules.governor.adapters.subjects:GovernorSubjects` |
| `governor.escalation.acknowledge` | Escalation acknowledgement | استلام التصعيد | wired | `py:kazsocial.modules.governor.services.escalation:EscalationService.acknowledge` |
| `governor.escalation.evaluate` | Escalation rules | قواعد التصعيد | stub | `py:kazsocial.modules.governor.services.escalation:EscalationService.evaluate` |
| `governor.escalation.list` | See unfinished escalations | عرض التصعيدات غير المنتهية | wired | `py:kazsocial.modules.governor.services.escalation:EscalationService.unfinished` |
| `governor.escalation.raise` | Hand to a person | الإحالة إلى شخص | wired | `py:kazsocial.modules.governor.services.escalation:EscalationService.raise_escalation` |
| `governor.escalation.resolve` | Escalation resolution | إغلاق التصعيد | wired | `py:kazsocial.modules.governor.services.escalation:EscalationService.resolve` |
| `governor.escalation.response_time` | Escalation response times | أزمنة الاستجابة للتصعيد | stub | `py:kazsocial.modules.governor.services.escalation:EscalationService.overdue` |
| `governor.escalation.trigger.complaint` | Escalation: Complaint | التصعيد: شكوى | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.COMPLAINT` |
| `governor.escalation.trigger.crisis` | Escalation: Crisis | التصعيد: أزمة | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.CRISIS` |
| `governor.escalation.trigger.data_request` | Escalation: Personal data request | التصعيد: طلب بيانات شخصية | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.DATA_REQUEST` |
| `governor.escalation.trigger.legal` | Escalation: Legal matter | التصعيد: مسألة قانونية | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.LEGAL` |
| `governor.escalation.trigger.media_inquiry` | Escalation: Media inquiry | التصعيد: استفسار إعلامي | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.MEDIA_INQUIRY` |
| `governor.escalation.trigger.no_answer` | Escalation: No approved answer | التصعيد: لا توجد إجابة معتمدة | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.NO_ANSWER` |
| `governor.escalation.trigger.official_inquiry` | Escalation: Official inquiry | التصعيد: استفسار رسمي | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.OFFICIAL_INQUIRY` |
| `governor.escalation.trigger.repeated_contact` | Escalation: Repeated contact | التصعيد: تواصل متكرر | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.REPEATED_CONTACT` |
| `governor.escalation.trigger.self_harm` | Escalation: Risk of self-harm | التصعيد: خطر إيذاء النفس | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.SELF_HARM` |
| `governor.escalation.trigger.sentiment_spike` | Escalation: Sudden negative mood | التصعيد: موجة استياء مفاجئة | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.SENTIMENT_SPIKE` |
| `governor.escalation.trigger.threat` | Escalation: Threat | التصعيد: تهديد | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.THREAT` |
| `governor.escalation.trigger.vip` | Escalation: Important person | التصعيد: شخصية مهمة | stub | `py:kazsocial.modules.governor.ports:EscalationTrigger.VIP` |
| `governor.never_reply` | Never-reply list | قائمة عدم الرد | wired | `py:kazsocial.modules.governor.services.engagement:EngagementService.on_never_reply_list` |
| `governor.permit` | Permits for allowed actions | تصاريح للإجراءات المسموحة | wired | `py:kazsocial.modules.governor.services.decide:Governor.permit` |
| `governor.posting_caps` | Posting frequency caps | حدود عدد المنشورات | wired | `py:kazsocial.modules.governor.services.timing:TimingService.within_caps` |
| `governor.posting_caps.save` | Set posting caps | ضبط سقوف النشر | wired | `py:kazsocial.modules.governor.services.timing:TimingService.save_caps` |
| `governor.quiet_hours` | Quiet hours | ساعات الهدوء | wired | `py:kazsocial.modules.governor.services.timing:TimingService.in_quiet_hours` |
| `governor.quiet_hours.save` | Set quiet hours | ضبط ساعات الهدوء | wired | `py:kazsocial.modules.governor.services.timing:TimingService.save_quiet_hours` |
| `governor.recheck` | Ask again just before a send | السؤال مجددا قبل الإرسال مباشرة | wired | `py:kazsocial.modules.governor.services.decide:Governor.recheck` |
| `governor.send_settings` | The settings a send reads again | الإعدادات التي يعيد الإرسال قراءتها | wired | `py:kazsocial.modules.governor.services.decide:Governor.send_settings` |
| `governor.store.postgres` | The governor's rules in Postgres | قواعد الضابط في Postgres | wired | `py:kazsocial.modules.governor.adapters.postgres:PostgresPolicyStore` |
| `governor.subjects` | Subject policy decision | قرار سياسة الموضوع | stub | `py:kazsocial.modules.governor.services.subjects:SubjectPolicyService.decide` |
| `governor.subjects.classify` | Subject finding | تحديد الموضوعات | stub | `py:kazsocial.modules.governor.services.subjects:SubjectPolicyService.subjects_of` |
| `governor.subjects.level.allowed` | Subject policy: Allowed | سياسة الموضوع: مسموح | stub | `py:kazsocial.modules.governor.ports:SubjectLevel.ALLOWED` |
| `governor.subjects.level.careful` | Subject policy: Careful: a person approves | سياسة الموضوع: بحذر: يعتمده شخص | stub | `py:kazsocial.modules.governor.ports:SubjectLevel.CAREFUL` |
| `governor.subjects.level.forbidden` | Subject policy: Forbidden | سياسة الموضوع: ممنوع | stub | `py:kazsocial.modules.governor.ports:SubjectLevel.FORBIDDEN` |
| `governor.subjects.policies` | Subject policies | سياسات الموضوعات | wired | `py:kazsocial.modules.governor.services.subjects:SubjectPolicyService.save_policy` |
| `governor.subjects.versions` | Subject policy versions | إصدارات سياسات الموضوعات | wired | `py:kazsocial.modules.governor.services.subjects:SubjectPolicyService.policy_versions` |
| `governor.timing` | Posting time decision | قرار وقت النشر | wired | `py:kazsocial.modules.governor.services.timing:TimingService.may_post` |
| `governor.timing.next_allowed` | Next allowed posting time | أقرب وقت مسموح للنشر | wired | `py:kazsocial.modules.governor.services.timing:TimingService.next_allowed` |
| `governor.tool_policies.list` | The tool policies | سياسات الأدوات المحفوظة | wired | `py:kazsocial.modules.governor.services.policies:ToolPolicyService.policies` |
| `governor.tool_policies.postgres` | Tool policies in Postgres | سياسات الأدوات في Postgres | wired | `py:kazsocial.modules.governor.adapters.tool_policies:PostgresToolPolicyStore` |
| `governor.tool_policies.remove` | Remove a tool policy | إزالة سياسة أداة | wired | `py:kazsocial.modules.governor.services.policies:ToolPolicyService.remove` |
| `governor.tool_policies.save` | Save a tool policy | حفظ سياسة أداة | wired | `py:kazsocial.modules.governor.services.policies:ToolPolicyService.save` |
| `governor.tools.tier.danger` | Tool tier: Dangerous: approval every time | فئة الأداة: خطرة: موافقة في كل مرة | stub | `py:kazsocial.modules.governor.ports:ToolTier.DANGER` |
| `governor.tools.tier.gated` | Tool tier: Needs approval | فئة الأداة: تحتاج إلى موافقة | stub | `py:kazsocial.modules.governor.ports:ToolTier.GATED` |
| `governor.tools.tier.safe` | Tool tier: Safe | فئة الأداة: آمنة | stub | `py:kazsocial.modules.governor.ports:ToolTier.SAFE` |
| `governor.trust.ask_first` | Trust: ask first | الثقة: الاستئذان أولًا | stub | `py:kazsocial.modules.governor.ports:TrustLevel.ASK_FIRST` |
| `governor.trust.draft_only` | Trust: draft only | الثقة: مسودة فقط | stub | `py:kazsocial.modules.governor.ports:TrustLevel.DRAFT_ONLY` |
| `governor.trust.on_its_own` | Trust: on its own | الثقة: بنفسه | stub | `py:kazsocial.modules.governor.ports:TrustLevel.ON_ITS_OWN` |

## networks.instagram

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `instagram.actions` | Instagram actions | إجراءات إنستغرام | stub | `py:kazsocial.modules.networks.instagram.adapters.network:InstagramActions` |
| `instagram.approval.private_reply` | Approval: One private reply to a comment | اعتماد: رد خاص واحد على تعليق | stub | `py:kazsocial.modules.networks.instagram.kinds:ACTION_KINDS` |
| `instagram.comment.delete` | Delete a comment | حذف تعليق | wired | `py:kazsocial.modules.conversations.ports:NetworkPort.delete` |
| `instagram.comment.hide` | Hide a comment | إخفاء تعليق | stub | `py:kazsocial.modules.networks.instagram.ports:InstagramPort.hide_comment` |
| `instagram.comment.reply` | Reply to a comment in public | رد علني على تعليق | wired | `py:kazsocial.modules.conversations.ports:NetworkPort.reply` |
| `instagram.deletion` | Clear a deletion on Instagram | مسح حذف على إنستغرام | stub | `py:kazsocial.modules.networks.instagram.kinds:on_network_deletion` |
| `instagram.floor.disclosure` | Say when the reply is automated | اذكر متى يكون الرد آليًا | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.engaged_first` | Reply only after the person acts | الرد فقط بعد أن يتصرف الشخص | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.human_agent` | The human-agent tag is a person, manually | وسم الوكيل البشري لشخص، يدويًا | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.human_escalation` | A person can take over the conversation | يمكن لشخص أن يتولى المحادثة | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.no_hidden_reply` | Do not reply to a hidden comment | لا رد على تعليق مخفي | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.no_live_public_reply` | No public reply to a live comment | لا رد علني على تعليق بث | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.no_news_or_sponsor` | No news, sponsored or one-time notification | لا أخبار ولا إعلان مدفوع ولا إشعار لمرة واحدة | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.no_story_media_cache` | Do not store story-mention media | لا تخزين لوسائط إشارة القصة | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.one_private_reply` | One private reply to a comment | رد خاص واحد على تعليق | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.publishing_limit` | Do not pass the publishing limit | لا تتجاوز حد النشر | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.floor.standard_window` | A free-form reply only inside the reply window | رد حر فقط داخل نافذة الرد | wired | `py:kazsocial.modules.networks.instagram.kinds:FLOORS` |
| `instagram.insights.account` | Account insights | قراءات الحساب | stub | `py:kazsocial.modules.networks.instagram.ports:InstagramPort.read_account_insights` |
| `instagram.insights.media` | Media insights | قراءات الوسائط | stub | `py:kazsocial.modules.networks.instagram.ports:InstagramPort.read_media_insights` |
| `instagram.mention.reply` | Reply to a mention | رد على إشارة | wired | `py:kazsocial.modules.networks.instagram.ports:InstagramReply` |
| `instagram.network` | Instagram | إنستغرام | wired | `py:kazsocial.modules.networks.instagram.adapters.network:InstagramNetwork` |
| `instagram.network.deletions` | List Instagram deletions | سرد محذوفات إنستغرام | stub | `py:kazsocial.modules.networks.instagram.adapters.network:InstagramNetwork.deletions` |
| `instagram.network.fetch_new` | Poll Instagram | استطلاع إنستغرام | stub | `py:kazsocial.modules.networks.instagram.adapters.network:InstagramNetwork.fetch_new` |
| `instagram.publish.carousel` | Publish a carousel | نشر مجموعة | wired | `py:kazsocial.modules.networks.instagram.ports:InstagramPublish` |
| `instagram.publish.image` | Publish an image | نشر صورة | wired | `py:kazsocial.modules.networks.instagram.ports:InstagramPublish` |
| `instagram.publish.reel` | Publish a reel | نشر ريل | stub | `py:kazsocial.modules.networks.instagram.ports:InstagramPublish` |
| `instagram.publish.story` | Publish a story | نشر قصة | wired | `py:kazsocial.modules.networks.instagram.ports:InstagramPublish` |
| `instagram.publishing_limit` | Publishing limit | حد النشر | stub | `py:kazsocial.modules.networks.instagram.ports:InstagramPort.publishing_limit` |
| `instagram.table.account_details` | Instagram account details | تفاصيل حساب إنستغرام | stub | `table:instagram_account_details` |

## networks.messenger

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `messenger.approval.human_agent` | Approval: A person replies within 7 days | اعتماد: شخص يرد خلال 7 أيام | stub | `py:kazsocial.modules.networks.messenger.kinds:ACTION_KINDS` |
| `messenger.approval.private_reply` | Approval: One private reply to a comment | اعتماد: رد خاص واحد على تعليق | stub | `py:kazsocial.modules.networks.messenger.kinds:ACTION_KINDS` |
| `messenger.deletion` | Clear a deletion on Messenger | مسح حذف على ماسنجر | stub | `py:kazsocial.modules.networks.messenger.kinds:on_network_deletion` |
| `messenger.floor.disclosure` | Say when the reply is automated | اذكر متى يكون الرد آليًا | wired | `py:kazsocial.modules.networks.messenger.kinds:FLOORS` |
| `messenger.floor.engaged_first` | Reply only after the person acts | الرد فقط بعد أن يتصرف الشخص | wired | `py:kazsocial.modules.networks.messenger.kinds:FLOORS` |
| `messenger.floor.human_agent` | The human-agent tag is a person, manually | وسم الوكيل البشري لشخص، يدويًا | wired | `py:kazsocial.modules.networks.messenger.kinds:FLOORS` |
| `messenger.floor.one_private_reply` | One private reply to a comment | رد خاص واحد على تعليق | wired | `py:kazsocial.modules.networks.messenger.kinds:FLOORS` |
| `messenger.floor.one_time_notice` | One follow-up after the person asks | متابعة واحدة بعد أن يطلب الشخص | wired | `py:kazsocial.modules.networks.messenger.kinds:FLOORS` |
| `messenger.floor.respond_quickly` | An automated bot answers within 30 seconds | الروبوت الآلي يجيب خلال 30 ثانية | wired | `py:kazsocial.modules.networks.messenger.kinds:FLOORS` |
| `messenger.floor.standard_window` | A free-form reply only inside the reply window | رد حر فقط داخل نافذة الرد | wired | `py:kazsocial.modules.networks.messenger.kinds:FLOORS` |
| `messenger.network` | Messenger | ماسنجر | wired | `py:kazsocial.modules.networks.messenger.adapters.network:MessengerNetwork` |
| `messenger.network.delete` | Delete on Messenger | الحذف على ماسنجر | stub | `py:kazsocial.modules.networks.messenger.adapters.network:MessengerNetwork.delete` |
| `messenger.network.deletions` | List Messenger deletions | سرد محذوفات ماسنجر | stub | `py:kazsocial.modules.networks.messenger.adapters.network:MessengerNetwork.deletions` |
| `messenger.network.fetch_new` | Poll Messenger | استطلاع ماسنجر | stub | `py:kazsocial.modules.networks.messenger.adapters.network:MessengerNetwork.fetch_new` |
| `messenger.network.publish` | Publish on Messenger | النشر على ماسنجر | stub | `py:kazsocial.modules.networks.messenger.adapters.network:MessengerNetwork.publish` |
| `messenger.network.reply` | Reply in public on Messenger | الرد العلني على ماسنجر | stub | `py:kazsocial.modules.networks.messenger.adapters.network:MessengerNetwork.reply` |
| `messenger.table.account_details` | Messenger account details | تفاصيل حساب ماسنجر | stub | `table:messenger_account_details` |

## networks.whatsapp

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `whatsapp.account.connect` | Connect an account with its keys | ربط حساب بمفاتيحه | wired | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork.connect_with_keys` |
| `whatsapp.account.renew` | Renew an account's token | تجديد رمز الحساب | wired | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork.renew_token` |
| `whatsapp.account.token` | Save an account's token reference | حفظ مرجع رمز الحساب | wired | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork.save_account_details` |
| `whatsapp.approval.send_template` | Approval: Send an approved template | اعتماد: إرسال قالب معتمد | stub | `py:kazsocial.modules.networks.whatsapp.kinds:ACTION_KINDS` |
| `whatsapp.deletion` | Clear a deletion on WhatsApp | مسح حذف على واتساب | stub | `py:kazsocial.modules.networks.whatsapp.kinds:on_network_deletion` |
| `whatsapp.disconnect` | Disconnect an account | فصل حساب | wired | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork.disconnect` |
| `whatsapp.floor.customer_window` | A free-form reply only inside the reply window | رد حر فقط داخل نافذة الرد | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.data_for_messaging` | Use WhatsApp data only to message that person | بيانات واتساب للمراسلة مع ذلك الشخص فقط | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.government_use` | Political and security use is refused | الاستخدام السياسي والأمني مرفوض | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.human_escalation` | Automation has a way to reach a person | للأتمتة طريق إلى شخص | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.no_forward_chat` | Do not forward one customer's chat to another | لا إعادة توجيه محادثة عميل إلى عميل آخر | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.no_general_assistant` | No general-purpose assistant | لا مساعد عام | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.no_health` | No health information where the law forbids it | لا معلومات صحية حيث يمنعها النظام | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.no_impersonation` | Do not impersonate another business | لا انتحال لعمل آخر | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.no_sensitive_identifiers` | Do not ask for a full card, account or identity number | لا طلب لرقم بطاقة أو حساب أو هوية كامل | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.opt_in` | No send without opt-in | لا إرسال دون موافقة | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.opt_out` | A stop request ends further sends | طلب الإيقاف ينهي الإرسال | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.prohibited_use` | No prohibited organisation, activity or good | لا جهة أو نشاط أو سلعة محظورة | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.floor.template_approved` | Outside the window, only an approved template | خارج النافذة، قالب معتمد فقط | wired | `py:kazsocial.modules.networks.whatsapp.kinds:FLOORS` |
| `whatsapp.network` | WhatsApp | واتساب | stub | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork` |
| `whatsapp.reconcile` | Check an unsettled send | فحص إرسال لم يُحسم | wired | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork.reconcile` |
| `whatsapp.send_private` | Send a private message or an approved template | إرسال رسالة خاصة أو قالب معتمد | wired | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork.send_private` |
| `whatsapp.table.account_details` | WhatsApp account details | تفاصيل حساب واتساب | stub | `table:whatsapp_account_details` |
| `whatsapp.webhook.challenge` | Answer the subscription challenge | الرد على تحدي الاشتراك | wired | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork.accept_challenge` |
| `whatsapp.webhook.receive` | Receive messages and delivery failures | استقبال الرسائل وإخفاقات التسليم | wired | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork.receive` |
| `whatsapp.webhook.verify` | Verify a webhook | التحقق من الويب هوك | wired | `py:kazsocial.modules.networks.whatsapp.adapters.network:WhatsAppNetwork.verify_webhook` |

## networks.x

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `x.account.app.own` | Use the organisation's own X developer app | استخدام تطبيق المطوّر الخاص بالجهة على X | wired | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.register_own_app` |
| `x.account.app.remove` | Remove an X developer app | إزالة تطبيق مطوّر على X | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.remove_app` |
| `x.account.app.rotate` | Replace an app's keys | استبدال مفاتيح التطبيق | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.rotate_app_credentials` |
| `x.account.app.shared` | Use the installation's shared X app | استخدام تطبيق X المشترك في التثبيت | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.use_shared_app` |
| `x.account.automated_label_check` | Check the account's automated label | التحقق من وسم الحساب الآلي | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.check_automated_label` |
| `x.account.bots.create` | Create a bot account | إنشاء حساب روبوت | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.create_bot` |
| `x.account.bots.list` | List bot accounts | عرض حسابات الروبوتات | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.bots` |
| `x.account.bots.revoke_token` | Revoke a bot account's token | إبطال رمز حساب الروبوت | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.revoke_bot_token` |
| `x.account.bots.rotate_token` | Rotate a bot account's token | تدوير رمز حساب الروبوت | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.rotate_bot_token` |
| `x.account.connect` | Connect an X account | ربط حساب على X | wired | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.start_connection` |
| `x.account.connect_complete` | Finish connecting an X account | إتمام ربط حساب على X | wired | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.complete_connection` |
| `x.account.connect_expire` | Expire unfinished sign-ins | إنهاء صلاحية عمليات تسجيل الدخول غير المكتملة | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.expire_sign_ins` |
| `x.account.connect_keys` | Connect the app owner's account with its own keys | ربط حساب مالك التطبيق بمفاتيحه | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.connect_with_keys` |
| `x.account.default` | Choose a workspace's default account | اختيار الحساب الافتراضي لمساحة العمل | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.set_default` |
| `x.account.disconnect` | Disconnect an X account | فصل حساب على X | wired | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.disconnect` |
| `x.account.get` | Show a connected account | عرض حساب مرتبط | wired | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.account` |
| `x.account.health` | Account health | سلامة الحساب | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.health` |
| `x.account.identity_check` | Confirm the tokens still act as the same X user | التأكد من أن الرموز ما زالت تعمل باسم مستخدم X نفسه | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.verify_identity` |
| `x.account.list` | List connected accounts | عرض الحسابات المرتبطة | wired | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.accounts` |
| `x.account.move` | Move an account to another workspace | نقل حساب إلى مساحة عمل أخرى | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.move_to_workspace` |
| `x.account.policy.connection` | Account connection policy | سياسة ربط الحسابات | stub | `py:kazsocial.modules.networks.x.ports:XConnectionPolicy` |
| `x.account.probe` | Measure what the account may do | قياس ما يُسمح للحساب بفعله | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.probe_capabilities` |
| `x.account.records.postgres` | Store of X apps, accounts and tokens | مخزن تطبيقات X وحساباتها ورموز وصولها | wired | `py:kazsocial.modules.networks.x.adapters.records:PostgresXAccountRecords` |
| `x.account.refresh` | Refresh an account's tokens | تجديد رموز وصول الحساب | wired | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.refresh_tokens` |
| `x.account.refresh_due` | Refresh tokens before they expire | تجديد الرموز قبل انتهاء صلاحيتها | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.refresh_due` |
| `x.account.restriction_detection` | Notice a suspended, locked or limited account | اكتشاف الحساب المعلَّق أو المقفل أو المقيَّد | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.detect_restrictions` |
| `x.account.revoked_by_user` | Handle access revoked on X | معالجة إلغاء الوصول من جهة X | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.on_access_revoked` |
| `x.account.table.accounts` | Table: X account details | جدول: تفاصيل حساب X | stub | `table:x_account_details` |
| `x.account.table.apps` | Table: X developer apps | جدول: تطبيقات المطوّرين على X | stub | `table:x_apps` |
| `x.account.table.auth_attempts` | Table: sign-in attempts with X | جدول: محاولات تسجيل الدخول عبر X | stub | `table:x_auth_attempts` |
| `x.account.table.tokens` | Table: token references | جدول: مراجع رموز الوصول | stub | `table:x_tokens` |
| `x.account.token_expiry_alert` | Warn before an account's access runs out | التنبيه قبل انتهاء صلاحية وصول الحساب | stub | `py:kazsocial.modules.networks.x.services.accounts:XAccountService.alert_expiring_tokens` |
| `x.api.accept_chat_message_request` | Accept a Chat Message Request | قبول طلب مراسلة في الدردشة | stub | `xop:acceptChatMessageRequest` |
| `x.api.activity_stream` | Activity Stream | تدفق النشاط | stub | `xop:activityStream` |
| `x.api.add_chat_group_admins` | Add Admins to a Chat Group Conversation | إضافة مسؤولين إلى محادثة دردشة جماعية | stub | `xop:addChatGroupAdmins` |
| `x.api.add_chat_group_members` | Add Members to a Chat Group Conversation | إضافة أعضاء إلى محادثة دردشة جماعية | stub | `xop:addChatGroupMembers` |
| `x.api.add_chat_moderator` | Add a Chat Moderator | إضافة مشرف إلى الدردشة | stub | `xop:addChatModerator` |
| `x.api.add_conversation_keys` | Add Conversation Keys | إضافة مفاتيح المحادثة | stub | `xop:addConversationKeys` |
| `x.api.add_lists_member` | Add List Member | إضافة عضو إلى القائمة | stub | `xop:addListsMember` |
| `x.api.add_media_to_library` | Add Media to Library | إضافة وسائط إلى المكتبة | stub | `xop:addMediaToLibrary` |
| `x.api.add_post_to_amplify_programs` | Add Post to Amplify Programs | إضافة منشور إلى برامج Amplify | stub | `xop:addPostToAmplifyPrograms` |
| `x.api.add_user_public_key` | Add Public Key | إضافة مفتاح عام | stub | `xop:addUserPublicKey` |
| `x.api.append_media_upload` | Append Media Upload | إلحاق جزء برفع الوسائط | stub | `xop:appendMediaUpload` |
| `x.api.approve_chat_group_admin_request` | Approve an Admin Request in a Chat Group Conversation | الموافقة على طلب صلاحيات المسؤول في محادثة دردشة جماعية | stub | `xop:approveChatGroupAdminRequest` |
| `x.api.archive_chat_conversation` | Archive a Chat Conversation | أرشفة محادثة دردشة | stub | `xop:archiveChatConversation` |
| `x.api.article_create_draft` | Create Draft Article | إنشاء مسودة مقالة | stub | `xop:articleCreateDraft` |
| `x.api.article_publish` | Publish Article | نشر مقالة | stub | `xop:articlePublish` |
| `x.api.block_users_dms` | Block DMs | حظر الرسائل المباشرة | stub | `xop:blockUsersDms` |
| `x.api.call` | Call any X API operation | استدعاء أي عملية في واجهة X البرمجية | stub | `py:kazsocial.modules.networks.x.ports:XApiPort.call` |
| `x.api.cancel_scheduled_call` | Cancel a Scheduled Call | إلغاء مكالمة مجدولة | stub | `xop:cancelScheduledCall` |
| `x.api.capability.declared` | API plan as declared | خطة الواجهة البرمجية كما صرّحت بها الجهة | stub | `py:kazsocial.modules.networks.x.adapters.capability:DeclaredXPlan` |
| `x.api.capability.probe` | API plan probe | فحص قدرات خطة الواجهة البرمجية | stub | `py:kazsocial.modules.networks.x.adapters.capability:XCapabilityProbe` |
| `x.api.catalog` | X API operation catalogue | فهرس عمليات واجهة X البرمجية | stub | `py:kazsocial.modules.networks.x.options:load_operations` |
| `x.api.catalog_refresh` | Refresh the catalogue from X's live spec | تحديث الفهرس من مواصفة X الحية | stub | `py:kazsocial.modules.networks.x.ports:XApiPort.openapi_spec` |
| `x.api.chat.e2ee` | X Chat end-to-end encryption | التشفير التام بين الطرفين لدردشة X | stub | `py:kazsocial.modules.networks.x.adapters.chat_crypto:XChatEndToEnd` |
| `x.api.chat_media_download` | Download Chat Media | تنزيل وسائط الدردشة | stub | `xop:chatMediaDownload` |
| `x.api.chat_media_upload_append` | Append Chat Media Upload | إلحاق جزء برفع وسائط الدردشة | stub | `xop:chatMediaUploadAppend` |
| `x.api.chat_media_upload_finalize` | Finalize Chat Media Upload | إنهاء رفع وسائط الدردشة | stub | `xop:chatMediaUploadFinalize` |
| `x.api.chat_media_upload_initialize` | Initialize Chat Media Upload | تهيئة رفع وسائط الدردشة | stub | `xop:chatMediaUploadInitialize` |
| `x.api.client.xdk` | Official X API v2 client on X's SDK (XDK) | عميل واجهة X البرمجية الرسمية عبر حزمة X الرسمية (XDK) | stub | `py:kazsocial.modules.networks.x.adapters.client_xdk:XdkApiClient` |
| `x.api.compliance.batch` | X compliance jobs and streams | مهام الامتثال وتدفقاته في X | stub | `py:kazsocial.modules.networks.x.adapters.compliance:BatchCompliance` |
| `x.api.create_account_activity_subscription` | Create Subscription | إنشاء اشتراك | stub | `xop:createAccountActivitySubscription` |
| `x.api.create_activity_subscription` | Create X Activity Subscription | إنشاء اشتراك في نشاط X | stub | `xop:createActivitySubscription` |
| `x.api.create_bot` | Create a Bot | إنشاء روبوت | stub | `xop:createBot` |
| `x.api.create_broadcast` | Go Live on a Source | بدء بث مباشر من مصدر | stub | `xop:createBroadcast` |
| `x.api.create_call` | Create a Call | إنشاء مكالمة | stub | `xop:createCall` |
| `x.api.create_chat_conversation` | Create Chat Group Conversation | إنشاء محادثة دردشة جماعية | stub | `xop:createChatConversation` |
| `x.api.create_chat_group_admin_request` | Request Admin Permissions in a Chat Group Conversation | طلب صلاحيات المسؤول في محادثة دردشة جماعية | stub | `xop:createChatGroupAdminRequest` |
| `x.api.create_chat_group_join_request` | Request to Join a Chat Group | طلب الانضمام إلى مجموعة دردشة | stub | `xop:createChatGroupJoinRequest` |
| `x.api.create_community_notes` | Create a Community Note | إنشاء ملاحظة مجتمع | stub | `xop:createCommunityNotes` |
| `x.api.create_compliance_jobs` | Create Compliance Job | إنشاء مهمة امتثال | stub | `xop:createComplianceJobs` |
| `x.api.create_direct_messages_by_conversation_id` | Create DM Message by Conversation ID | إنشاء رسالة مباشرة حسب معرّف المحادثة | stub | `xop:createDirectMessagesByConversationId` |
| `x.api.create_direct_messages_by_participant_id` | Create DM Message by Participant ID | إنشاء رسالة مباشرة حسب معرّف المشارك | stub | `xop:createDirectMessagesByParticipantId` |
| `x.api.create_direct_messages_conversation` | Create DM Conversation | إنشاء محادثة رسائل مباشرة | stub | `xop:createDirectMessagesConversation` |
| `x.api.create_lists` | Create List | إنشاء قائمة | stub | `xop:createLists` |
| `x.api.create_media_metadata` | Create Media Metadata | إنشاء بيانات وصفية للوسائط | stub | `xop:createMediaMetadata` |
| `x.api.create_media_subtitles` | Create Media Subtitles | إنشاء ترجمة نصية للوسائط | stub | `xop:createMediaSubtitles` |
| `x.api.create_post_draft` | Create Post Draft | إنشاء مسودة منشور | stub | `xop:createPostDraft` |
| `x.api.create_posts` | Create or Edit Post | إنشاء منشور أو تعديله | stub | `xop:createPosts` |
| `x.api.create_scheduled_broadcast` | Create a Scheduled Broadcast | إنشاء بث مجدول | stub | `xop:createScheduledBroadcast` |
| `x.api.create_source` | Create a Stream Source | إنشاء مصدر بث | stub | `xop:createSource` |
| `x.api.create_user_broadcast` | Create a Broadcast on a User's Source | إنشاء بث مباشر على مصدر بث لمستخدم | stub | `xop:createUserBroadcast` |
| `x.api.create_user_source` | Create a Stream Source for a User | إنشاء مصدر بث لمستخدم | stub | `xop:createUserSource` |
| `x.api.create_users_bookmark` | Create Bookmark | إنشاء إشارة مرجعية | stub | `xop:createUsersBookmark` |
| `x.api.create_users_bookmark_folder` | Create Bookmark Folder | إنشاء مجلد للإشارات المرجعية | stub | `xop:createUsersBookmarkFolder` |
| `x.api.create_webhook_replay_job` | Create Replay Job for Webhook | إنشاء مهمة إعادة إرسال لخطاف الويب | stub | `xop:createWebhookReplayJob` |
| `x.api.create_webhooks` | Create Webhook | إنشاء خطاف ويب | stub | `xop:createWebhooks` |
| `x.api.create_webhooks_stream_link` | Create Stream Link | إنشاء رابط تدفق | stub | `xop:createWebhooksStreamLink` |
| `x.api.delete_account_activity_subscription` | Delete Subscription | حذف اشتراك | stub | `xop:deleteAccountActivitySubscription` |
| `x.api.delete_activity_subscription` | Delete X Activity Subscription | حذف اشتراك في نشاط X | stub | `xop:deleteActivitySubscription` |
| `x.api.delete_activity_subscriptions_by_ids` | Delete X Activity Subscriptions by IDs | حذف اشتراكات نشاط X حسب المعرّفات | stub | `xop:deleteActivitySubscriptionsByIds` |
| `x.api.delete_all_connections` | Terminate All Connections | إنهاء جميع الاتصالات | stub | `xop:deleteAllConnections` |
| `x.api.delete_bot` | Delete Bot | حذف روبوت | stub | `xop:deleteBot` |
| `x.api.delete_broadcast` | Delete a Broadcast | حذف بث مباشر | stub | `xop:deleteBroadcast` |
| `x.api.delete_broadcast_chat_message` | Remove a Chat Message from a Live Broadcast | إزالة رسالة دردشة من بث مباشر | stub | `xop:deleteBroadcastChatMessage` |
| `x.api.delete_chat_conversation` | Delete a Chat Conversation | حذف محادثة دردشة | stub | `xop:deleteChatConversation` |
| `x.api.delete_chat_conversation_legacy` | Delete a Chat Conversation Using the Legacy Route | حذف محادثة دردشة عبر المسار القديم | stub | `xop:deleteChatConversationLegacy` |
| `x.api.delete_chat_conversation_message_ttl` | Turn Off Disappearing Messages in a Chat Conversation | إيقاف الرسائل المختفية في محادثة دردشة | stub | `xop:deleteChatConversationMessageTtl` |
| `x.api.delete_chat_messages` | Delete Chat Messages | حذف رسائل دردشة | stub | `xop:deleteChatMessages` |
| `x.api.delete_community_notes` | Delete a Community Note | حذف ملاحظة مجتمع | stub | `xop:deleteCommunityNotes` |
| `x.api.delete_compliance_jobs_by_id` | Cancel Compliance Job | إلغاء مهمة امتثال | stub | `xop:deleteComplianceJobsById` |
| `x.api.delete_connections_by_endpoint` | Terminate Connections by Endpoint | إنهاء الاتصالات حسب نقطة النهاية | stub | `xop:deleteConnectionsByEndpoint` |
| `x.api.delete_connections_by_uuids` | Terminate Multiple Connections | إنهاء عدة اتصالات | stub | `xop:deleteConnectionsByUuids` |
| `x.api.delete_direct_messages_events` | Delete DM Event | حذف حدث رسالة مباشرة | stub | `xop:deleteDirectMessagesEvents` |
| `x.api.delete_lists` | Delete List | حذف قائمة | stub | `xop:deleteLists` |
| `x.api.delete_media_subtitles` | Delete Media Subtitles | حذف الترجمة النصية للوسائط | stub | `xop:deleteMediaSubtitles` |
| `x.api.delete_post_draft` | Delete Post Draft | حذف مسودة منشور | stub | `xop:deletePostDraft` |
| `x.api.delete_posts` | Delete Post | حذف منشور | stub | `xop:deletePosts` |
| `x.api.delete_scheduled_broadcast` | Delete a Scheduled Broadcast | حذف بث مجدول | stub | `xop:deleteScheduledBroadcast` |
| `x.api.delete_source` | Delete a Stream Source | حذف مصدر بث | stub | `xop:deleteSource` |
| `x.api.delete_user_broadcast` | Delete a User's Broadcast | حذف بث مباشر لمستخدم | stub | `xop:deleteUserBroadcast` |
| `x.api.delete_user_source` | Delete a User's Stream Source | حذف مصدر بث لمستخدم | stub | `xop:deleteUserSource` |
| `x.api.delete_users_bookmark` | Delete Bookmark | حذف إشارة مرجعية | stub | `xop:deleteUsersBookmark` |
| `x.api.delete_webhooks` | Delete Webhook | حذف خطاف ويب | stub | `xop:deleteWebhooks` |
| `x.api.delete_webhooks_stream_link` | Delete Stream Link | حذف رابط تدفق | stub | `xop:deleteWebhooksStreamLink` |
| `x.api.disable_chat_group_invite` | Disable a Chat Group Invite Link | تعطيل رابط دعوة إلى مجموعة دردشة | stub | `xop:disableChatGroupInvite` |
| `x.api.dm_conversations_media_download` | Download DM Media | تنزيل وسائط الرسائل المباشرة | stub | `xop:dmConversationsMediaDownload` |
| `x.api.download_compliance_job_results` | Download Compliance Job Results | تنزيل نتائج مهمة امتثال | stub | `xop:downloadComplianceJobResults` |
| `x.api.enable_chat_group_invite` | Enable a Chat Group Invite Link | تفعيل رابط دعوة إلى مجموعة دردشة | stub | `xop:enableChatGroupInvite` |
| `x.api.ensure_account` | Ensure Developer Account | ضمان وجود حساب المطوّر | stub | `xop:ensureAccount` |
| `x.api.evaluate_community_notes` | Evaluate a Community Note | تقييم ملاحظة مجتمع | stub | `xop:evaluateCommunityNotes` |
| `x.api.finalize_media_upload` | Finalize Media Upload | إنهاء رفع الوسائط | stub | `xop:finalizeMediaUpload` |
| `x.api.follow_list` | Follow List | متابعة قائمة | stub | `xop:followList` |
| `x.api.follow_user` | Follow User | متابعة مستخدم | stub | `xop:followUser` |
| `x.api.get_account_activity_subscription_count` | Get Subscription Count | جلب عدد الاشتراكات | stub | `xop:getAccountActivitySubscriptionCount` |
| `x.api.get_account_activity_subscriptions` | Get Subscriptions | جلب الاشتراكات | stub | `xop:getAccountActivitySubscriptions` |
| `x.api.get_activity_subscriptions` | Get X Activity Subscriptions | جلب اشتراكات نشاط X | stub | `xop:getActivitySubscriptions` |
| `x.api.get_amplify_program` | Get Amplify Program | جلب برنامج Amplify | stub | `xop:getAmplifyProgram` |
| `x.api.get_amplify_program_posts` | Get Amplify Program Posts | جلب منشورات برنامج Amplify | stub | `xop:getAmplifyProgramPosts` |
| `x.api.get_amplify_programs` | Get Amplify Programs | جلب برامج Amplify | stub | `xop:getAmplifyPrograms` |
| `x.api.get_bots` | Get Bots | جلب الروبوتات | stub | `xop:getBots` |
| `x.api.get_broadcast` | Get a Broadcast | جلب بث مباشر | stub | `xop:getBroadcast` |
| `x.api.get_broadcast_chat` | Get Broadcast Chat History | جلب سجل دردشة البث | stub | `xop:getBroadcastChat` |
| `x.api.get_call` | Get a Call | جلب مكالمة | stub | `xop:getCall` |
| `x.api.get_chat_conversation` | Get Chat Conversation | جلب محادثة دردشة | stub | `xop:getChatConversation` |
| `x.api.get_chat_conversation_events` | Get Chat Conversation Events | جلب أحداث محادثة دردشة | stub | `xop:getChatConversationEvents` |
| `x.api.get_chat_conversation_keys` | Get Chat Conversation Keys | جلب مفاتيح محادثة دردشة | stub | `xop:getChatConversationKeys` |
| `x.api.get_chat_conversation_pinned_messages` | Get Chat Conversation Pinned Messages | جلب الرسائل المثبّتة في محادثة دردشة | stub | `xop:getChatConversationPinnedMessages` |
| `x.api.get_chat_conversations` | Get Chat Conversations | جلب محادثات الدردشة | stub | `xop:getChatConversations` |
| `x.api.get_chat_group_admin_requests` | Get Pending Admin Requests for a Chat Group Conversation | جلب طلبات صلاحيات المسؤول المعلّقة في محادثة دردشة جماعية | stub | `xop:getChatGroupAdminRequests` |
| `x.api.get_chat_group_invite` | Get a Chat Group Invite Link | جلب رابط دعوة إلى مجموعة دردشة | stub | `xop:getChatGroupInvite` |
| `x.api.get_chat_message_request` | Get Chat Message Request | جلب طلب مراسلة في الدردشة | stub | `xop:getChatMessageRequest` |
| `x.api.get_chat_message_requests` | Get Chat Message Requests | جلب طلبات المراسلة في الدردشة | stub | `xop:getChatMessageRequests` |
| `x.api.get_chat_moderators` | Get Chat Moderators | جلب مشرفي الدردشة | stub | `xop:getChatModerators` |
| `x.api.get_chat_muted_users` | Get Muted Chat Users | جلب المستخدمين المكتومين في الدردشة | stub | `xop:getChatMutedUsers` |
| `x.api.get_chat_settings` | Get Chat Settings | جلب إعدادات الدردشة | stub | `xop:getChatSettings` |
| `x.api.get_communities_by_id` | Get Community by ID | جلب مجتمع حسب المعرّف | stub | `xop:getCommunitiesById` |
| `x.api.get_compliance_jobs` | Get Compliance Jobs | جلب مهام الامتثال | stub | `xop:getComplianceJobs` |
| `x.api.get_compliance_jobs_by_id` | Get Compliance Job by ID | جلب مهمة امتثال حسب المعرّف | stub | `xop:getComplianceJobsById` |
| `x.api.get_connection_history` | Get Connection History | جلب سجل الاتصالات | stub | `xop:getConnectionHistory` |
| `x.api.get_developer_account` | Get Developer Account | جلب حساب المطوّر | stub | `xop:getDeveloperAccount` |
| `x.api.get_direct_messages_events` | Get DM Events | جلب أحداث الرسائل المباشرة | stub | `xop:getDirectMessagesEvents` |
| `x.api.get_direct_messages_events_by_conversation_id` | Get DM Events by Conversation ID | جلب أحداث الرسائل المباشرة حسب معرّف المحادثة | stub | `xop:getDirectMessagesEventsByConversationId` |
| `x.api.get_direct_messages_events_by_id` | Get DM Event by ID | جلب حدث رسالة مباشرة حسب المعرّف | stub | `xop:getDirectMessagesEventsById` |
| `x.api.get_direct_messages_events_by_participant_id` | Get DM Events by Participant ID | جلب أحداث الرسائل المباشرة حسب معرّف المشارك | stub | `xop:getDirectMessagesEventsByParticipantId` |
| `x.api.get_lists_by_id` | Get List by ID | جلب قائمة حسب المعرّف | stub | `xop:getListsById` |
| `x.api.get_lists_followers` | Get List Followers | جلب متابعي القائمة | stub | `xop:getListsFollowers` |
| `x.api.get_lists_members` | Get List Members | جلب أعضاء القائمة | stub | `xop:getListsMembers` |
| `x.api.get_lists_posts` | Get List Posts | جلب منشورات القائمة | stub | `xop:getListsPosts` |
| `x.api.get_media_analytics` | Get Media Analytics | جلب تحليلات الوسائط | stub | `xop:getMediaAnalytics` |
| `x.api.get_media_by_media_key` | Get Media by Media Key | جلب وسائط حسب مفتاحها | stub | `xop:getMediaByMediaKey` |
| `x.api.get_media_by_media_keys` | Get Media by Media Keys | جلب الوسائط حسب مفاتيحها | stub | `xop:getMediaByMediaKeys` |
| `x.api.get_media_library_categories` | Get Media Library Categories | جلب فئات مكتبة الوسائط | stub | `xop:getMediaLibraryCategories` |
| `x.api.get_media_upload_status` | Get Media Upload Status | جلب حالة رفع الوسائط | stub | `xop:getMediaUploadStatus` |
| `x.api.get_news` | Get News Stories by ID | جلب القصص الإخبارية حسب المعرّف | stub | `xop:getNews` |
| `x.api.get_open_api_spec` | Get OpenAPI Spec | جلب مواصفة OpenAPI | stub | `xop:getOpenApiSpec` |
| `x.api.get_post_drafts` | Get Post Drafts | جلب مسودات المنشورات | stub | `xop:getPostDrafts` |
| `x.api.get_posts_analytics` | Get Post Analytics | جلب تحليلات المنشورات | stub | `xop:getPostsAnalytics` |
| `x.api.get_posts_by_id` | Get Post by ID | جلب منشور حسب المعرّف | stub | `xop:getPostsById` |
| `x.api.get_posts_by_ids` | Get Posts by IDs | جلب المنشورات حسب المعرّفات | stub | `xop:getPostsByIds` |
| `x.api.get_posts_counts_all` | Get Count of All Posts | جلب عدد جميع المنشورات | stub | `xop:getPostsCountsAll` |
| `x.api.get_posts_counts_recent` | Get Count of Recent Posts | جلب عدد المنشورات الحديثة | stub | `xop:getPostsCountsRecent` |
| `x.api.get_posts_liking_users` | Get Liking Users | جلب المستخدمين المعجبين | stub | `xop:getPostsLikingUsers` |
| `x.api.get_posts_quoted_posts` | Get Quoted Posts | جلب منشورات الاقتباس | stub | `xop:getPostsQuotedPosts` |
| `x.api.get_posts_reposted_by` | Get Reposted By | جلب من أعادوا النشر | stub | `xop:getPostsRepostedBy` |
| `x.api.get_posts_reposts` | Get Reposts | جلب إعادات النشر | stub | `xop:getPostsReposts` |
| `x.api.get_region` | Get the Ingest Region | جلب منطقة استقبال البث | stub | `xop:getRegion` |
| `x.api.get_rule_counts` | Get Stream Rule Counts | جلب أعداد قواعد التدفق | stub | `xop:getRuleCounts` |
| `x.api.get_rules` | Get Stream Rules | جلب قواعد التدفق | stub | `xop:getRules` |
| `x.api.get_scheduled_broadcast` | Get a Scheduled Broadcast | جلب بث مجدول | stub | `xop:getScheduledBroadcast` |
| `x.api.get_scheduled_call` | Get a Scheduled Call | جلب مكالمة مجدولة | stub | `xop:getScheduledCall` |
| `x.api.get_source` | Get a Stream Source | جلب مصدر بث | stub | `xop:getSource` |
| `x.api.get_source_stream_key` | Get a Stream Source's Stream Key | جلب مفتاح البث لمصدر بث | stub | `xop:getSourceStreamKey` |
| `x.api.get_spaces_buyers` | Get Space Ticket Buyers | جلب مشتري تذاكر المساحة | stub | `xop:getSpacesBuyers` |
| `x.api.get_spaces_by_creator_ids` | Get Spaces by Creator IDs | جلب المساحات حسب معرّفات منشئيها | stub | `xop:getSpacesByCreatorIds` |
| `x.api.get_spaces_by_id` | Get Space by ID | جلب مساحة حسب المعرّف | stub | `xop:getSpacesById` |
| `x.api.get_spaces_by_ids` | Get Spaces by IDs | جلب المساحات حسب المعرّفات | stub | `xop:getSpacesByIds` |
| `x.api.get_spaces_posts` | Get Space Posts | جلب منشورات المساحة | stub | `xop:getSpacesPosts` |
| `x.api.get_trends_by_woeid` | Get Trends by WOEID | جلب الموضوعات الرائجة حسب معرّف الموقع (WOEID) | stub | `xop:getTrendsByWoeid` |
| `x.api.get_trends_locations` | Get Trend Locations | جلب مواقع الموضوعات الرائجة | stub | `xop:getTrendsLocations` |
| `x.api.get_trends_personalized_trends` | Get Personalized Trends | جلب الموضوعات الرائجة المخصّصة | stub | `xop:getTrendsPersonalizedTrends` |
| `x.api.get_usage` | Get Usage | جلب الاستخدام | stub | `xop:getUsage` |
| `x.api.get_usage_credits` | Get Usage Credits | جلب أرصدة الاستخدام | stub | `xop:getUsageCredits` |
| `x.api.get_user_broadcast` | Get a User's Broadcast | جلب بث مباشر لمستخدم | stub | `xop:getUserBroadcast` |
| `x.api.get_user_source` | Get a User's Stream Source | جلب مصدر بث لمستخدم | stub | `xop:getUserSource` |
| `x.api.get_users_affiliates` | Get Affiliates | جلب الحسابات التابعة | stub | `xop:getUsersAffiliates` |
| `x.api.get_users_blocking` | Get Blocked Users | جلب المستخدمين المحظورين | stub | `xop:getUsersBlocking` |
| `x.api.get_users_bookmark_folders` | Get Bookmark Folders | جلب مجلدات الإشارات المرجعية | stub | `xop:getUsersBookmarkFolders` |
| `x.api.get_users_bookmarks` | Get Bookmarks | جلب الإشارات المرجعية | stub | `xop:getUsersBookmarks` |
| `x.api.get_users_bookmarks_by_folder_id` | Get Bookmarks by Folder ID | جلب الإشارات المرجعية حسب معرّف المجلد | stub | `xop:getUsersBookmarksByFolderId` |
| `x.api.get_users_by_id` | Get User by ID | جلب مستخدم حسب المعرّف | stub | `xop:getUsersById` |
| `x.api.get_users_by_ids` | Get Users by IDs | جلب المستخدمين حسب المعرّفات | stub | `xop:getUsersByIds` |
| `x.api.get_users_by_username` | Get User by Username | جلب مستخدم حسب اسم المستخدم | stub | `xop:getUsersByUsername` |
| `x.api.get_users_by_usernames` | Get Users by Usernames | جلب المستخدمين حسب أسماء المستخدمين | stub | `xop:getUsersByUsernames` |
| `x.api.get_users_followed_lists` | Get Followed Lists | جلب القوائم المتابَعة | stub | `xop:getUsersFollowedLists` |
| `x.api.get_users_followers` | Get Followers | جلب المتابعين | stub | `xop:getUsersFollowers` |
| `x.api.get_users_following` | Get Following | جلب الحسابات المتابَعة | stub | `xop:getUsersFollowing` |
| `x.api.get_users_liked_posts` | Get Liked Posts | جلب المنشورات المعجَب بها | stub | `xop:getUsersLikedPosts` |
| `x.api.get_users_list_memberships` | Get List Memberships | جلب عضويات القوائم | stub | `xop:getUsersListMemberships` |
| `x.api.get_users_me` | Get My User | جلب المستخدم الحالي | stub | `xop:getUsersMe` |
| `x.api.get_users_me_followers` | Get the Authenticated User's Followers | جلب متابعي المستخدم المصادَق عليه | stub | `xop:getUsersMeFollowers` |
| `x.api.get_users_me_following` | Get the Users the Authenticated User Follows | جلب الحسابات التي يتابعها المستخدم المصادَق عليه | stub | `xop:getUsersMeFollowing` |
| `x.api.get_users_mentions` | Get Mentions | جلب الإشارات | stub | `xop:getUsersMentions` |
| `x.api.get_users_muting` | Get Muting | جلب الحسابات المكتومة | stub | `xop:getUsersMuting` |
| `x.api.get_users_owned_lists` | Get Owned Lists | جلب القوائم المملوكة | stub | `xop:getUsersOwnedLists` |
| `x.api.get_users_pinned_lists` | Get Pinned Lists | جلب القوائم المثبّتة | stub | `xop:getUsersPinnedLists` |
| `x.api.get_users_posts` | Get Posts | جلب المنشورات | stub | `xop:getUsersPosts` |
| `x.api.get_users_public_key` | Get User Public Keys | جلب المفاتيح العامة لمستخدم | stub | `xop:getUsersPublicKey` |
| `x.api.get_users_public_keys` | Get Public Keys for Multiple Users | جلب المفاتيح العامة لعدة مستخدمين | stub | `xop:getUsersPublicKeys` |
| `x.api.get_users_reposts_of_me` | Get Reposts of Me | جلب إعادات نشر منشوراتي | stub | `xop:getUsersRepostsOfMe` |
| `x.api.get_users_timeline` | Get Timeline | جلب الخط الزمني | stub | `xop:getUsersTimeline` |
| `x.api.get_webhooks` | Get Webhook | جلب خطاف الويب | stub | `xop:getWebhooks` |
| `x.api.get_webhooks_stream_links` | Get Stream Links | جلب روابط التدفق | stub | `xop:getWebhooksStreamLinks` |
| `x.api.go_live_scheduled_broadcast` | Go Live on a Scheduled Broadcast | بدء البث المباشر لبث مجدول | stub | `xop:goLiveScheduledBroadcast` |
| `x.api.hide_posts_reply` | Hide Reply | إخفاء رد | stub | `xop:hidePostsReply` |
| `x.api.initialize_chat_group` | Initialize Chat Group | تهيئة مجموعة دردشة | stub | `xop:initializeChatGroup` |
| `x.api.initialize_media_upload` | Initialize Media Upload | تهيئة رفع الوسائط | stub | `xop:initializeMediaUpload` |
| `x.api.join_call` | Join a Call | الانضمام إلى مكالمة | stub | `xop:joinCall` |
| `x.api.leave_call` | Leave a Call | مغادرة مكالمة | stub | `xop:leaveCall` |
| `x.api.like_post` | Like Post | الإعجاب بمنشور | stub | `xop:likePost` |
| `x.api.list_broadcasts` | List Broadcasts | عرض قائمة البثوث المباشرة | stub | `xop:listBroadcasts` |
| `x.api.list_live_categories` | List Live Categories | عرض فئات البث المباشر | stub | `xop:listLiveCategories` |
| `x.api.list_scheduled_broadcasts` | List Scheduled Broadcasts | عرض قائمة البثوث المجدولة | stub | `xop:listScheduledBroadcasts` |
| `x.api.list_scheduled_calls` | List Scheduled Calls | عرض قائمة المكالمات المجدولة | stub | `xop:listScheduledCalls` |
| `x.api.list_sources` | List Stream Sources | عرض قائمة مصادر البث | stub | `xop:listSources` |
| `x.api.list_user_broadcasts` | List a User's Broadcasts | عرض قائمة البثوث المباشرة لمستخدم | stub | `xop:listUserBroadcasts` |
| `x.api.list_user_sources` | List a User's Stream Sources | عرض قائمة مصادر البث لمستخدم | stub | `xop:listUserSources` |
| `x.api.mark_chat_conversation_read` | Mark Conversation as Read | تعليم المحادثة كمقروءة | stub | `xop:markChatConversationRead` |
| `x.api.mark_chat_conversation_unread` | Mark Conversation as Unread | تعليم المحادثة كغير مقروءة | stub | `xop:markChatConversationUnread` |
| `x.api.media_upload` | Upload Media | رفع وسائط | stub | `xop:mediaUpload` |
| `x.api.mute_broadcast_chat_user` | Mute or Time Out a User in a Broadcast Chat | كتم مستخدم في دردشة بث أو إيقافه مؤقتًا | stub | `xop:muteBroadcastChatUser` |
| `x.api.mute_chat_conversation` | Mute a Chat Conversation | كتم محادثة دردشة | stub | `xop:muteChatConversation` |
| `x.api.mute_chat_user` | Mute or Time Out a User in Chat | كتم مستخدم في الدردشة أو إيقافه مؤقتًا | stub | `xop:muteChatUser` |
| `x.api.mute_user` | Mute User | كتم مستخدم | stub | `xop:muteUser` |
| `x.api.pin_list` | Pin List | تثبيت قائمة | stub | `xop:pinList` |
| `x.api.policy.quota` | Local post and read caps | الحدود المحلية للنشر والقراءة | stub | `py:kazsocial.modules.networks.x.ports:XQuotaPolicy` |
| `x.api.policy.rate_limit` | Rate-limit waiting policy | سياسة الانتظار عند حدود المعدل | stub | `py:kazsocial.modules.networks.x.ports:XRateLimitPolicy` |
| `x.api.quota.ledger_postgres` | Post ledger: quota and duplicates (Postgres) | سجل المنشورات: الحصة والتكرار (Postgres) | wired | `py:kazsocial.modules.networks.x.adapters.quota_ledger:PostgresXQuotaLedger` |
| `x.api.rate_limit.local` | Rate limiter from X's headers | محدِّد المعدل من ترويسات X | wired | `py:kazsocial.modules.networks.x.adapters.rate_limit:HeaderRateLimiter` |
| `x.api.rate_limit.shared` | Rate limiter shared by every worker | محدِّد معدل مشترك بين كل العمليات | stub | `py:kazsocial.modules.networks.x.adapters.rate_limit:SharedRateLimiter` |
| `x.api.records.postgres` | Store of X integration state | مخزن حالة التكامل مع X | wired | `py:kazsocial.modules.networks.x.adapters.records:PostgresXIntegrationRecords` |
| `x.api.records.postgres.compliance_job_records` | List compliance jobs | عرض مهام الامتثال | stub | `py:kazsocial.modules.networks.x.adapters.records:PostgresXIntegrationRecords.compliance_job_records` |
| `x.api.records.postgres.delete_stream_rule_record` | Remove a stored stream rule | حذف قاعدة بث مخزنة | stub | `py:kazsocial.modules.networks.x.adapters.records:PostgresXIntegrationRecords.delete_stream_rule_record` |
| `x.api.records.postgres.save_compliance_job` | Store a compliance job | تخزين مهمة امتثال | stub | `py:kazsocial.modules.networks.x.adapters.records:PostgresXIntegrationRecords.save_compliance_job` |
| `x.api.records.postgres.save_stream_rule` | Store a stream rule | تخزين قاعدة بث | stub | `py:kazsocial.modules.networks.x.adapters.records:PostgresXIntegrationRecords.save_stream_rule` |
| `x.api.records.postgres.save_usage_snapshot` | Store a usage snapshot | تخزين لقطة استهلاك | stub | `py:kazsocial.modules.networks.x.adapters.records:PostgresXIntegrationRecords.save_usage_snapshot` |
| `x.api.records.postgres.stream_rule_records` | List stored stream rules | عرض قواعد البث المخزنة | stub | `py:kazsocial.modules.networks.x.adapters.records:PostgresXIntegrationRecords.stream_rule_records` |
| `x.api.records.postgres.usage_snapshots` | List usage snapshots | عرض لقطات الاستهلاك | stub | `py:kazsocial.modules.networks.x.adapters.records:PostgresXIntegrationRecords.usage_snapshots` |
| `x.api.reject_chat_group_admin_request` | Reject an Admin Request in a Chat Group Conversation | رفض طلب صلاحيات المسؤول في محادثة دردشة جماعية | stub | `xop:rejectChatGroupAdminRequest` |
| `x.api.reject_chat_group_join_requests` | Reject Join Requests for a Chat Group Conversation | رفض طلبات الانضمام إلى محادثة دردشة جماعية | stub | `xop:rejectChatGroupJoinRequests` |
| `x.api.remove_chat_group_admins` | Remove Admins from a Chat Group Conversation | إزالة مسؤولين من محادثة دردشة جماعية | stub | `xop:removeChatGroupAdmins` |
| `x.api.remove_chat_group_members` | Remove Members from a Chat Group Conversation | إزالة أعضاء من محادثة دردشة جماعية | stub | `xop:removeChatGroupMembers` |
| `x.api.remove_chat_moderator` | Remove a Chat Moderator | إزالة مشرف من الدردشة | stub | `xop:removeChatModerator` |
| `x.api.remove_lists_member_by_user_id` | Remove List Member | إزالة عضو من القائمة | stub | `xop:removeListsMemberByUserId` |
| `x.api.remove_media_from_library` | Remove Media Library Item | إزالة عنصر من مكتبة الوسائط | stub | `xop:removeMediaFromLibrary` |
| `x.api.repost_post` | Repost Post | إعادة نشر منشور | stub | `xop:repostPost` |
| `x.api.respond_to_scheduled_call` | Respond to a Scheduled Call | الرد على دعوة مكالمة مجدولة | stub | `xop:respondToScheduledCall` |
| `x.api.revoke_bot_token` | Revoke Bot Token | إبطال رمز الروبوت | stub | `xop:revokeBotToken` |
| `x.api.rotate_bot_token` | Rotate Bot Token | تدوير رمز الروبوت | stub | `xop:rotateBotToken` |
| `x.api.schedule_call` | Schedule a Call | جدولة مكالمة | stub | `xop:scheduleCall` |
| `x.api.search_communities` | Search Communities | البحث في المجتمعات | stub | `xop:searchCommunities` |
| `x.api.search_community_notes_written` | Search for Community Notes Written | البحث في ملاحظات المجتمع المكتوبة | stub | `xop:searchCommunityNotesWritten` |
| `x.api.search_eligible_posts` | Search for Posts Eligible for Community Notes | البحث عن منشورات مؤهلة لملاحظات المجتمع | stub | `xop:searchEligiblePosts` |
| `x.api.search_news` | Search News | البحث في الأخبار | stub | `xop:searchNews` |
| `x.api.search_posts_all` | Search All Posts | البحث في جميع المنشورات | stub | `xop:searchPostsAll` |
| `x.api.search_posts_recent` | Search Recent Posts | البحث في المنشورات الحديثة | stub | `xop:searchPostsRecent` |
| `x.api.search_spaces` | Search Spaces | البحث في المساحات | stub | `xop:searchSpaces` |
| `x.api.search_users` | Search Users | البحث عن مستخدمين | stub | `xop:searchUsers` |
| `x.api.send_broadcast_chat` | Send a Chat Message to a Live Broadcast | إرسال رسالة دردشة إلى بث مباشر | stub | `xop:sendBroadcastChat` |
| `x.api.send_chat_message` | Send Chat Message | إرسال رسالة دردشة | stub | `xop:sendChatMessage` |
| `x.api.send_chat_typing_indicator` | Send Typing Indicator | إرسال مؤشر الكتابة | stub | `xop:sendChatTypingIndicator` |
| `x.api.stream_labels_compliance` | Stream Post Labels | تدفق تسميات المنشورات | stub | `xop:streamLabelsCompliance` |
| `x.api.stream_likes_compliance` | Stream Likes Compliance Data | تدفق بيانات امتثال الإعجابات | stub | `xop:streamLikesCompliance` |
| `x.api.stream_likes_firehose` | Stream All Likes | تدفق جميع الإعجابات | stub | `xop:streamLikesFirehose` |
| `x.api.stream_likes_sample10` | Stream Sampled Likes | تدفق عيّنة من الإعجابات | stub | `xop:streamLikesSample10` |
| `x.api.stream_posts` | Stream Filtered Posts | تدفق المنشورات المرشّحة | stub | `xop:streamPosts` |
| `x.api.stream_posts_compliance` | Stream Posts Compliance Data | تدفق بيانات امتثال المنشورات | stub | `xop:streamPostsCompliance` |
| `x.api.stream_posts_firehose` | Stream All Posts | تدفق جميع المنشورات | stub | `xop:streamPostsFirehose` |
| `x.api.stream_posts_firehose_en` | Stream English Posts | تدفق المنشورات الإنجليزية | stub | `xop:streamPostsFirehoseEn` |
| `x.api.stream_posts_firehose_ja` | Stream Japanese Posts | تدفق المنشورات اليابانية | stub | `xop:streamPostsFirehoseJa` |
| `x.api.stream_posts_firehose_ko` | Stream Korean Posts | تدفق المنشورات الكورية | stub | `xop:streamPostsFirehoseKo` |
| `x.api.stream_posts_firehose_pt` | Stream Portuguese Posts | تدفق المنشورات البرتغالية | stub | `xop:streamPostsFirehosePt` |
| `x.api.stream_posts_sample` | Stream Sampled Posts | تدفق عيّنة من المنشورات | stub | `xop:streamPostsSample` |
| `x.api.stream_posts_sample10` | Stream 10% Sampled Posts | تدفق عيّنة بنسبة 10٪ من المنشورات | stub | `xop:streamPostsSample10` |
| `x.api.stream_users_compliance` | Stream Users Compliance Data | تدفق بيانات امتثال المستخدمين | stub | `xop:streamUsersCompliance` |
| `x.api.streams.connections` | See and close stream connections | عرض اتصالات التدفق وإغلاقها | stub | `py:kazsocial.modules.networks.x.ports:XStreamPort.terminate_connections` |
| `x.api.streams.v2` | X streams: filtered, sampled and full | تدفقات X: المرشّح والعيّنة والكامل | stub | `py:kazsocial.modules.networks.x.adapters.streams:OfficialXStreams` |
| `x.api.table.account_activity_events` | Table: received activity events | جدول: أحداث النشاط المستقبَلة | stub | `table:x_account_activity_events` |
| `x.api.table.compliance_jobs` | Table: compliance jobs | جدول: مهام الامتثال | stub | `table:x_compliance_jobs` |
| `x.api.table.quota_entries` | Table: post ledger entries | جدول: قيود سجل المنشورات | stub | `table:x_quota_entries` |
| `x.api.table.quota_ledger` | Table: post ledger | جدول: سجل المنشورات | stub | `table:x_quota_ledger` |
| `x.api.table.quota_policies` | Table: quota policy | جدول: سياسة الحصة | stub | `table:x_quota_policies` |
| `x.api.table.quota_reads` | Table: read counts | جدول: قيود القراءة | stub | `table:x_quota_reads` |
| `x.api.table.stream_rules` | Table: stream rules | جدول: قواعد التدفق | stub | `table:x_stream_rules` |
| `x.api.table.usage_snapshots` | Table: usage snapshots | جدول: لقطات الاستخدام | stub | `table:x_usage_snapshots` |
| `x.api.table.webhook_subscriptions` | Table: webhook subscriptions | جدول: اشتراكات خطافات الويب | stub | `table:x_webhook_subscriptions` |
| `x.api.unarchive_chat_conversation` | Unarchive a Chat Conversation | إلغاء أرشفة محادثة دردشة | stub | `xop:unarchiveChatConversation` |
| `x.api.unarchive_chat_conversation_legacy` | Unarchive a Chat Conversation Using the Legacy Route | إلغاء أرشفة محادثة دردشة عبر المسار القديم | stub | `xop:unarchiveChatConversationLegacy` |
| `x.api.unblock_users_dms` | Unblock DMs | إلغاء حظر الرسائل المباشرة | stub | `xop:unblockUsersDms` |
| `x.api.unfollow_list` | Unfollow List | إلغاء متابعة قائمة | stub | `xop:unfollowList` |
| `x.api.unfollow_user` | Unfollow User | إلغاء متابعة مستخدم | stub | `xop:unfollowUser` |
| `x.api.unlike_post` | Unlike Post | إلغاء الإعجاب بمنشور | stub | `xop:unlikePost` |
| `x.api.unmute_broadcast_chat_user` | Unmute a User in a Broadcast Chat | إلغاء كتم مستخدم في دردشة بث | stub | `xop:unmuteBroadcastChatUser` |
| `x.api.unmute_chat_conversation` | Unmute a Chat Conversation | إلغاء كتم محادثة دردشة | stub | `xop:unmuteChatConversation` |
| `x.api.unmute_chat_user` | Unmute a User in Chat | إلغاء كتم مستخدم في الدردشة | stub | `xop:unmuteChatUser` |
| `x.api.unmute_user` | Unmute User | إلغاء كتم مستخدم | stub | `xop:unmuteUser` |
| `x.api.unpin_list` | Unpin List | إلغاء تثبيت قائمة | stub | `xop:unpinList` |
| `x.api.unrepost_post` | Unrepost Post | التراجع عن إعادة نشر منشور | stub | `xop:unrepostPost` |
| `x.api.update_activity_subscription` | Update X Activity Subscription | تحديث اشتراك في نشاط X | stub | `xop:updateActivitySubscription` |
| `x.api.update_bot` | Update Bot | تحديث روبوت | stub | `xop:updateBot` |
| `x.api.update_broadcast` | Update a Broadcast | تحديث بث مباشر | stub | `xop:updateBroadcast` |
| `x.api.update_broadcast_state` | End a Broadcast | إنهاء بث مباشر | stub | `xop:updateBroadcastState` |
| `x.api.update_chat_conversation_message_ttl` | Turn On Disappearing Messages in a Chat Conversation | تفعيل الرسائل المختفية في محادثة دردشة | stub | `xop:updateChatConversationMessageTtl` |
| `x.api.update_chat_conversation_screen_capture` | Update Screen Capture Settings for a Chat Conversation | تحديث إعدادات التقاط الشاشة لمحادثة دردشة | stub | `xop:updateChatConversationScreenCapture` |
| `x.api.update_chat_group` | Update a Chat Group Conversation | تحديث محادثة دردشة جماعية | stub | `xop:updateChatGroup` |
| `x.api.update_chat_group_admin_settings` | Update the Admin-Only Settings of a Chat Group Conversation | تحديث الإعدادات المقصورة على المسؤولين في محادثة دردشة جماعية | stub | `xop:updateChatGroupAdminSettings` |
| `x.api.update_chat_settings` | Update Chat Settings | تحديث إعدادات الدردشة | stub | `xop:updateChatSettings` |
| `x.api.update_lists` | Update List | تحديث قائمة | stub | `xop:updateLists` |
| `x.api.update_media_in_library` | Update Media Library Item | تحديث عنصر في مكتبة الوسائط | stub | `xop:updateMediaInLibrary` |
| `x.api.update_rules` | Update Stream Rules | تحديث قواعد التدفق | stub | `xop:updateRules` |
| `x.api.update_scheduled_broadcast` | Update a Scheduled Broadcast | تحديث بث مجدول | stub | `xop:updateScheduledBroadcast` |
| `x.api.update_scheduled_call` | Update a Scheduled Call | تحديث مكالمة مجدولة | stub | `xop:updateScheduledCall` |
| `x.api.update_source` | Rename a Stream Source | إعادة تسمية مصدر بث | stub | `xop:updateSource` |
| `x.api.update_user_broadcast_state` | Publish or End a User's Broadcast | نشر بث مباشر لمستخدم أو إنهاؤه | stub | `xop:updateUserBroadcastState` |
| `x.api.update_user_source` | Rename a User's Stream Source | إعادة تسمية مصدر بث لمستخدم | stub | `xop:updateUserSource` |
| `x.api.upload_compliance_job_submission` | Upload Compliance Job Submission | رفع بيانات مهمة امتثال | stub | `xop:uploadComplianceJobSubmission` |
| `x.api.users_id_block` | Block User | حظر مستخدم | stub | `xop:usersIdBlock` |
| `x.api.users_id_unblock` | Unblock User | إلغاء حظر مستخدم | stub | `xop:usersIdUnblock` |
| `x.api.validate_account_activity_subscription` | Validate Subscription | التحقق من الاشتراك | stub | `xop:validateAccountActivitySubscription` |
| `x.api.validate_webhooks` | Validate Webhook | التحقق من خطاف الويب | stub | `xop:validateWebhooks` |
| `x.api.webhooks.account_activity` | Webhooks: Account Activity and X Activity | خطافات الويب: نشاط الحساب ونشاط X | wired | `py:kazsocial.modules.networks.x.adapters.webhooks:AccountActivityWebhooks` |
| `x.api.webhooks.account_activity.account_subscribed` | Check an account's subscription | فحص اشتراك حساب | stub | `py:kazsocial.modules.networks.x.adapters.webhooks:AccountActivityWebhooks.account_subscribed` |
| `x.api.webhooks.account_activity.replay_webhook` | Ask X to replay missed events | طلب إعادة إرسال الأحداث الفائتة من X | stub | `py:kazsocial.modules.networks.x.adapters.webhooks:AccountActivityWebhooks.replay_webhook` |
| `x.api.webhooks.account_activity.subscribe_account` | Subscribe an account to Account Activity | اشتراك حساب في نشاط الحساب | stub | `py:kazsocial.modules.networks.x.adapters.webhooks:AccountActivityWebhooks.subscribe_account` |
| `x.api.webhooks.account_activity.subscribed_accounts` | List a webhook's subscribed accounts | عرض الحسابات المشتركة في خطاف ويب | stub | `py:kazsocial.modules.networks.x.adapters.webhooks:AccountActivityWebhooks.subscribed_accounts` |
| `x.api.webhooks.account_activity.subscription_count` | Count the app's subscriptions | عدّ اشتراكات التطبيق | stub | `py:kazsocial.modules.networks.x.adapters.webhooks:AccountActivityWebhooks.subscription_count` |
| `x.api.webhooks.account_activity.unsubscribe_account` | Remove an account's subscription | إلغاء اشتراك حساب | stub | `py:kazsocial.modules.networks.x.adapters.webhooks:AccountActivityWebhooks.unsubscribe_account` |
| `x.api.webhooks.account_activity.update_activity_subscription` | Change an X Activity subscription | تعديل اشتراك في نشاط X | stub | `py:kazsocial.modules.networks.x.adapters.webhooks:AccountActivityWebhooks.update_activity_subscription` |
| `x.api.webhooks.crc` | Answer X's CRC challenge | الرد على تحدي CRC من X | wired | `py:kazsocial.modules.networks.x.ports:XWebhookPort.answer_crc` |
| `x.api.webhooks.replay` | Replay missed webhook events | إعادة إرسال أحداث خطاف الويب الفائتة | stub | `py:kazsocial.modules.networks.x.ports:XWebhookPort.replay_webhook` |
| `x.api.webhooks.routing` | Route webhook events to their organisation | توجيه أحداث خطاف الويب إلى جهتها | stub | `py:kazsocial.modules.networks.x.ports:XAccountRecordsPort.route_x_user` |
| `x.api.webhooks.signature` | Check webhook signatures | التحقق من تواقيع خطافات الويب | wired | `py:kazsocial.modules.networks.x.ports:XWebhookPort.verify_signature` |
| `x.approval.bookmark` | Approval of bookmarks | اعتماد الإشارات | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.approval.community_note` | Approval of Community Notes | اعتماد ملاحظات المجتمع | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.approval.community_post` | Approval of Community posts | اعتماد منشورات المجتمعات | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.approval.edit` | Approval of editing a post | اعتماد تعديل منشور | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.approval.list_change` | Approval of list changes | اعتماد تغييرات القوائم | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.approval.pin` | Approval of pinning | اعتماد التثبيت | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.approval.poll` | Approval of polls | اعتماد الاستطلاعات | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.approval.profile_change` | Approval of the X profile | اعتماد ملف إكس | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.approval.quote` | Approval of quote posts | اعتماد الاقتباسات | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.approval.thread` | Approval of threads | اعتماد السلاسل | stub | `py:kazsocial.modules.networks.x.kinds:ACTION_KINDS` |
| `x.auth.app_bearer` | App-only access (bearer token) | وصول باسم التطبيق فقط (رمز الحامل) | wired | `py:kazsocial.modules.networks.x.adapters.app_bearer:AppBearerAuth` |
| `x.auth.callback` | Receive X's sign-in callback | استقبال رد X بعد تسجيل الدخول | wired | `py:kazsocial.modules.networks.x.ports:XAuthPort.parse_callback` |
| `x.auth.oauth1` | Sign in with X (OAuth 1.0a) | تسجيل الدخول عبر X (OAuth 1.0a) | stub | `py:kazsocial.modules.networks.x.adapters.oauth1:OAuth1UserAuth` |
| `x.auth.oauth2_pkce` | Sign in with X (OAuth 2.0 with PKCE) | تسجيل الدخول عبر X (OAuth 2.0 مع PKCE) | wired | `py:kazsocial.modules.networks.x.adapters.oauth2_pkce:OAuth2PkceAuth` |
| `x.auth.request_signing` | Sign every request in one place | توقيع كل طلب في موضع واحد | stub | `py:kazsocial.modules.networks.x.ports:XAuthPort.authorization_header` |
| `x.auth.revoke` | Revoke access at X | إبطال الوصول لدى X | wired | `py:kazsocial.modules.networks.x.ports:XAuthPort.oauth2_revoke` |
| `x.network` | X | إكس | wired | `py:kazsocial.modules.networks.x.adapters.network:XNetwork` |
| `x.network.fetch_new` | Poll for mentions through the network port | استطلاع الإشارات عبر منفذ الشبكة | wired | `py:kazsocial.modules.networks.x.adapters.network:XNetwork.fetch_new` |
| `x.quota_used` | X quota used | المستهلك من حصة إكس | stub | `py:kazsocial.modules.networks.x.kinds:QUOTA_USED` |
| `x.sim.account_status` | Simulated suspension and lock | تعليق وإقفال محاكيان | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_set_account_status` |
| `x.sim.cassettes` | Save and load recorded cassettes | حفظ التسجيلات وتحميلها | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_save_cassette` |
| `x.sim.clock` | Simulated clock | ساعة محاكاة | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_advance_clock` |
| `x.sim.delete_on_x` | Simulated deletion on X | حذف محاكى على X | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_delete_on_x` |
| `x.sim.fake_x` | X simulator (a fake X) | محاكي X (منصة X وهمية) | wired | `py:kazsocial.modules.networks.x.adapters.simulator:FakeX` |
| `x.sim.faults` | Fault injection: timeouts, errors, limits | حقن الأعطال: انتهاء المهلة والأخطاء والحدود | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_fail_next` |
| `x.sim.inject_activity` | Simulated webhook events | أحداث خطاف ويب محاكاة | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_inject_activity` |
| `x.sim.inject_chat` | Simulated X Chat messages | رسائل دردشة X محاكاة | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_inject_chat_message` |
| `x.sim.inject_dm` | Simulated direct messages | رسائل مباشرة محاكاة | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_inject_dm` |
| `x.sim.inject_mention` | Simulated mentions | إشارات محاكاة | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_inject_mention` |
| `x.sim.inject_post` | Simulated posts by others | منشورات محاكاة من الآخرين | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_inject_post` |
| `x.sim.memory_records` | X store in memory, for development | مخزن X في الذاكرة لأغراض التطوير | stub | `py:kazsocial.modules.networks.x.adapters.memory_records:InMemoryXRecords` |
| `x.sim.plan` | Simulated API plan | خطة واجهة برمجية محاكاة | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_set_plan` |
| `x.sim.rate_limits` | Simulated rate limits | حدود معدل محاكاة | stub | `py:kazsocial.modules.networks.x.ports:XSimulatorPort.sim_set_rate_limit` |
| `x.sim.record` | Record X answers for replay | تسجيل ردود X لإعادة تشغيلها | stub | `py:kazsocial.modules.networks.x.adapters.recorder:RecordingX` |
| `x.sim.replay` | Recorded X answers replayed in tests | إعادة تشغيل ردود X المسجّلة في الاختبارات | stub | `py:kazsocial.modules.networks.x.adapters.replay:ReplayX` |
| `x.sim.shadow` | Shadow mode: never sends to X | الوضع الظلي: لا يرسل شيئًا إلى X | stub | `py:kazsocial.modules.networks.x.adapters.shadow:ShadowX` |
| `x.tool.post_lookup` | Look up a post on X | البحث عن منشور على إكس | stub | `py:kazsocial.modules.networks.x.tools.lookup:XPostLookupTool` |
| `x.tool.search` | Search posts on X | البحث في منشورات إكس | stub | `py:kazsocial.modules.networks.x.tools.lookup:XSearchTool` |
| `x.tool.user_lookup` | Look up an account on X | البحث عن حساب على إكس | stub | `py:kazsocial.modules.networks.x.tools.lookup:XUserLookupTool` |
| `x.workflow.chat.accept_request` | Accept an X Chat message request | قبول طلب مراسلة في دردشة X | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.accept_request` |
| `x.workflow.chat.group` | Create an X Chat group | إنشاء مجموعة دردشة X | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.create_group` |
| `x.workflow.chat.ingest` | Receive an X Chat message | استقبال رسالة دردشة X | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.ingest` |
| `x.workflow.chat.keys` | Set up X Chat encryption keys | إعداد مفاتيح تشفير دردشة X | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.setup_keys` |
| `x.workflow.chat.mark_read` | Mark an X Chat conversation read | تعليم محادثة دردشة X كمقروءة | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.mark_read` |
| `x.workflow.chat.media` | Send media in X Chat | إرسال وسائط في دردشة X | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.send_media` |
| `x.workflow.chat.settings` | X Chat settings: who may write | إعدادات دردشة X: من يمكنه المراسلة | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.settings` |
| `x.workflow.chat.settings_update` | Change who may write in X Chat | تغيير من يمكنه المراسلة في دردشة X | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.update_settings` |
| `x.workflow.chat.sync` | Fetch new X Chat messages | جلب رسائل دردشة X الجديدة | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.sync` |
| `x.workflow.chat.typing` | Show typing in X Chat | إظهار مؤشر الكتابة في دردشة X | stub | `py:kazsocial.modules.networks.x.services.chat:XChatService.typing` |
| `x.workflow.communities.get` | Show a Community | عرض مجتمع | stub | `py:kazsocial.modules.networks.x.services.communities:XCommunityService.community` |
| `x.workflow.communities.list` | The account's Communities | مجتمعات الحساب | stub | `py:kazsocial.modules.networks.x.services.communities:XCommunityService.communities` |
| `x.workflow.communities.post` | Post in a Community | النشر في مجتمع | stub | `py:kazsocial.modules.networks.x.services.communities:XCommunityService.post` |
| `x.workflow.communities.reply` | Reply in a Community | الرد في مجتمع | stub | `py:kazsocial.modules.networks.x.services.communities:XCommunityService.reply` |
| `x.workflow.communities.search` | Find Communities | البحث عن مجتمعات | stub | `py:kazsocial.modules.networks.x.services.communities:XCommunityService.search` |
| `x.workflow.communities.track` | Keep a Community on the account's list | إضافة مجتمع إلى مجتمعات الحساب | stub | `py:kazsocial.modules.networks.x.services.communities:XCommunityService.track` |
| `x.workflow.compliance.apply` | Apply deletions X reported | تطبيق عمليات الحذف التي أبلغت عنها X | stub | `py:kazsocial.modules.networks.x.services.compliance:XComplianceService.apply_job` |
| `x.workflow.compliance.apply_event` | Apply one compliance event | تطبيق حدث امتثال واحد | stub | `py:kazsocial.modules.networks.x.services.compliance:XComplianceService.apply_result` |
| `x.workflow.compliance.forget` | Send X deletions to the memory forget path | إحالة عمليات الحذف في X إلى مسار النسيان في الذاكرة | stub | `py:kazsocial.modules.networks.x.services.compliance:XComplianceService.forget` |
| `x.workflow.compliance.poll` | Follow compliance jobs to the end | متابعة مهام الامتثال حتى انتهائها | stub | `py:kazsocial.modules.networks.x.services.compliance:XComplianceService.poll_jobs` |
| `x.workflow.compliance.posts_job` | Check kept posts against X | مطابقة المنشورات المحفوظة مع X | stub | `py:kazsocial.modules.networks.x.services.compliance:XComplianceService.start_posts_job` |
| `x.workflow.compliance.schedule` | Run compliance checks on schedule | تشغيل فحوص الامتثال وفق الجدول | stub | `py:kazsocial.modules.networks.x.services.compliance:XComplianceService.run_due` |
| `x.workflow.compliance.stream` | Follow X's compliance streams | متابعة تدفقات الامتثال من X | stub | `py:kazsocial.modules.networks.x.services.compliance:XComplianceService.run_streams` |
| `x.workflow.compliance.users_job` | Check kept users against X | مطابقة المستخدمين المحفوظين مع X | stub | `py:kazsocial.modules.networks.x.services.compliance:XComplianceService.start_users_job` |
| `x.workflow.dm.block` | Block or allow a sender's DMs | حظر رسائل مرسِل أو السماح بها | stub | `py:kazsocial.modules.networks.x.services.messages:XDirectMessageService.block_sender` |
| `x.workflow.dm.delete` | Delete a sent DM | حذف رسالة مباشرة مرسلة | stub | `py:kazsocial.modules.networks.x.services.messages:XDirectMessageService.delete` |
| `x.workflow.dm.group` | Start a group DM | بدء محادثة جماعية برسائل مباشرة | stub | `py:kazsocial.modules.networks.x.services.messages:XDirectMessageService.start_group` |
| `x.workflow.dm.ingest` | Receive a direct message | استقبال رسالة مباشرة | stub | `py:kazsocial.modules.networks.x.services.messages:XDirectMessageService.ingest` |
| `x.workflow.dm.media` | Download a DM's media | تنزيل وسائط رسالة مباشرة | stub | `py:kazsocial.modules.networks.x.services.messages:XDirectMessageService.download_media` |
| `x.workflow.dm.poll` | Fetch new direct messages | جلب الرسائل المباشرة الجديدة | wired | `py:kazsocial.modules.networks.x.services.messages:XDirectMessageService.poll` |
| `x.workflow.draft.from_link` | Draft from one post opened by its link | صياغة مسودة من منشور يُفتح برابطه | stub | `py:kazsocial.modules.networks.x.services.drafting:XDraftingService.from_link` |
| `x.workflow.draft.native_import` | Import drafts kept on X | استيراد المسودات المحفوظة على X | stub | `py:kazsocial.modules.networks.x.services.drafting:XDraftingService.import_native_drafts` |
| `x.workflow.draft.native_save` | Save a draft on X | حفظ مسودة على X | stub | `py:kazsocial.modules.networks.x.services.drafting:XDraftingService.save_to_x` |
| `x.workflow.engage.block` | Block an account | حظر حساب | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.block` |
| `x.workflow.engage.bookmark` | Bookmark a post | حفظ منشور في الإشارات المرجعية | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.bookmark` |
| `x.workflow.engage.follow` | Follow an account | متابعة حساب | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.follow` |
| `x.workflow.engage.hide_reply` | Hide a reply under the account's post | إخفاء رد تحت منشور الحساب | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.hide_reply` |
| `x.workflow.engage.like` | Like a post | الإعجاب بمنشور | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.like` |
| `x.workflow.engage.mute` | Mute an account | كتم حساب | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.mute` |
| `x.workflow.engage.policy` | Engagement policy check | فحص سياسة التفاعل | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.check_policy` |
| `x.workflow.engage.repost` | Repost | إعادة النشر | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.repost` |
| `x.workflow.engage.schedule_repost` | Schedule a repost | جدولة إعادة نشر | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.schedule_repost` |
| `x.workflow.engage.unblock` | Unblock an account | إلغاء حظر حساب | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.unblock` |
| `x.workflow.engage.unbookmark` | Remove a bookmark | إزالة إشارة مرجعية | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.remove_bookmark` |
| `x.workflow.engage.unfollow` | Unfollow an account | إلغاء متابعة حساب | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.unfollow` |
| `x.workflow.engage.unlike` | Remove a like | إلغاء الإعجاب | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.unlike` |
| `x.workflow.engage.unmute` | Unmute an account | إلغاء كتم حساب | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.unmute` |
| `x.workflow.engage.unrepost` | Undo a repost | التراجع عن إعادة النشر | stub | `py:kazsocial.modules.networks.x.services.engagement:XEngagementService.undo_repost` |
| `x.workflow.intake.activity_subscribe` | Subscribe to X Activity events | الاشتراك في أحداث نشاط X | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.activity_subscribe` |
| `x.workflow.intake.health` | Intake health | سلامة الاستقبال | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.health` |
| `x.workflow.intake.mode` | Choose how mentions and messages arrive | اختيار طريقة وصول الإشارات والرسائل | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.set_mode` |
| `x.workflow.intake.process` | Process received events | معالجة الأحداث المستقبَلة | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.process_pending` |
| `x.workflow.intake.recover` | Recover events missed during downtime | استرداد الأحداث الفائتة أثناء التوقف | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.recover_gap` |
| `x.workflow.intake.start` | Start receiving | بدء الاستقبال | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.start` |
| `x.workflow.intake.stop` | Stop receiving | إيقاف الاستقبال | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.stop` |
| `x.workflow.intake.stream` | Keep the filtered stream connected | إبقاء التدفق المرشّح متصلًا | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.run_stream` |
| `x.workflow.intake.webhook_receive` | Take in webhook events | استقبال أحداث خطاف الويب | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.receive` |
| `x.workflow.intake.webhook_register` | Register the webhook with X | تسجيل خطاف الويب لدى X | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.register_webhook` |
| `x.workflow.intake.webhook_subscribe` | Subscribe an account to activity events | اشتراك حساب في أحداث النشاط | stub | `py:kazsocial.modules.networks.x.services.intake:XIntakeService.subscribe_account` |
| `x.workflow.lists.add_member` | Add someone to a list | إضافة شخص إلى قائمة | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.add_member` |
| `x.workflow.lists.create` | Create a list | إنشاء قائمة | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.create` |
| `x.workflow.lists.delete` | Delete a list | حذف قائمة | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.delete` |
| `x.workflow.lists.follow` | Follow or unfollow a list | متابعة قائمة أو إلغاء متابعتها | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.follow` |
| `x.workflow.lists.import` | Import the account's lists from X | استيراد قوائم الحساب من X | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.import_lists` |
| `x.workflow.lists.list` | The account's lists | قوائم الحساب | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.lists` |
| `x.workflow.lists.members` | A list's members | أعضاء القائمة | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.members` |
| `x.workflow.lists.pin` | Pin or unpin a list | تثبيت قائمة أو إلغاء تثبيتها | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.pin` |
| `x.workflow.lists.remove_member` | Remove someone from a list | إزالة شخص من قائمة | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.remove_member` |
| `x.workflow.lists.timeline` | Read a list's posts | قراءة منشورات القائمة | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.timeline` |
| `x.workflow.lists.update` | Rename or describe a list | إعادة تسمية قائمة أو وصفها | stub | `py:kazsocial.modules.networks.x.services.lists:XListService.update` |
| `x.workflow.live.chat` | Write in a broadcast's chat | الكتابة في دردشة البث | stub | `py:kazsocial.modules.networks.x.services.live:XLiveService.chat` |
| `x.workflow.live.end` | End a broadcast | إنهاء البث المباشر | stub | `py:kazsocial.modules.networks.x.services.live:XLiveService.end` |
| `x.workflow.live.list` | The account's broadcasts | البثوث المباشرة للحساب | stub | `py:kazsocial.modules.networks.x.services.live:XLiveService.broadcasts` |
| `x.workflow.live.moderate` | Mute or time out a viewer | كتم مشاهد أو إيقافه مؤقتًا | stub | `py:kazsocial.modules.networks.x.services.live:XLiveService.moderate` |
| `x.workflow.live.schedule` | Schedule a live broadcast | جدولة بث مباشر | stub | `py:kazsocial.modules.networks.x.services.live:XLiveService.schedule` |
| `x.workflow.live.start` | Go live | بدء البث المباشر | stub | `py:kazsocial.modules.networks.x.services.live:XLiveService.go_live` |
| `x.workflow.media.alt_text` | Describe a picture (alt text) | وصف الصورة (نص بديل) | stub | `py:kazsocial.modules.networks.x.services.media:XMediaService.set_alt_text` |
| `x.workflow.media.check` | Check size and type before uploading | فحص الحجم والنوع قبل الرفع | stub | `py:kazsocial.modules.networks.x.services.media:XMediaService.check` |
| `x.workflow.media.describe` | Suggest alt text for a person to check | اقتراح نص بديل ليراجعه شخص | stub | `py:kazsocial.modules.networks.x.services.media:XMediaService.suggest_alt_text` |
| `x.workflow.media.library` | Keep media in the X media library | حفظ الوسائط في مكتبة وسائط X | stub | `py:kazsocial.modules.networks.x.services.media:XMediaService.add_to_library` |
| `x.workflow.media.processing` | Wait for X to process a video | انتظار معالجة X للفيديو | stub | `py:kazsocial.modules.networks.x.services.media:XMediaService.wait_until_ready` |
| `x.workflow.media.reupload` | Upload again after X forgot the media | إعادة الرفع بعد انتهاء صلاحية الوسائط لدى X | stub | `py:kazsocial.modules.networks.x.services.media:XMediaService.refresh_expired` |
| `x.workflow.media.sensitive` | Sensitive media warning | تحذير من وسائط حساسة | stub | `py:kazsocial.modules.networks.x.services.media:XMediaService.mark_sensitive` |
| `x.workflow.media.subtitles` | Add subtitles to a video | إضافة ترجمة نصية إلى فيديو | stub | `py:kazsocial.modules.networks.x.services.media:XMediaService.add_subtitles` |
| `x.workflow.media.upload` | Upload media in chunks | رفع الوسائط على أجزاء | stub | `py:kazsocial.modules.networks.x.services.media:XMediaService.upload` |
| `x.workflow.mentions.backfill` | Fetch mentions missed during downtime | جلب الإشارات الفائتة أثناء التوقف | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.backfill` |
| `x.workflow.mentions.conversation` | Read a mention's conversation | قراءة محادثة الإشارة | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.conversation` |
| `x.workflow.mentions.draft_reply` | Draft a reply to a mention | صياغة رد على إشارة | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.draft_reply` |
| `x.workflow.mentions.from_stream` | Mentions from the filtered stream | الإشارات من التدفق المرشّح | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.from_stream` |
| `x.workflow.mentions.from_webhook` | Mentions from Account Activity | الإشارات من نشاط الحساب | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.from_webhook` |
| `x.workflow.mentions.ingest` | Receive a mention | استقبال إشارة | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.ingest` |
| `x.workflow.mentions.list` | List mentions | عرض الإشارات | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.mentions` |
| `x.workflow.mentions.poll` | Fetch new mentions on a timer | جلب الإشارات الجديدة دوريًا | wired | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.poll` |
| `x.workflow.mentions.reply` | Reply to a mention once approved | الرد على إشارة بعد الموافقة | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.reply` |
| `x.workflow.mentions.skip` | Skip a mention, with the reason | تخطي إشارة مع ذكر السبب | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.skip` |
| `x.workflow.mentions.summon_detection` | Notice when the account is called into a thread | ملاحظة استدعاء الحساب إلى سلسلة محادثة | wired | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.is_summon` |
| `x.workflow.mentions.triage` | Decide whether to answer a mention | تحديد ما إذا كان يُرد على الإشارة | stub | `py:kazsocial.modules.networks.x.services.mentions:XMentionService.triage` |
| `x.workflow.metrics.analytics` | Post analytics | تحليلات المنشورات | stub | `py:kazsocial.modules.networks.x.services.metrics:XMetricsService.post_analytics` |
| `x.workflow.metrics.collect_due` | Collect metrics on schedule after posting | جمع المقاييس وفق جدول بعد النشر | stub | `py:kazsocial.modules.networks.x.services.metrics:XMetricsService.collect_due` |
| `x.workflow.metrics.follower_changes` | Change in the follower total | تغير مجموع المتابعين | stub | `py:kazsocial.modules.networks.x.services.metrics:XMetricsService.follower_changes` |
| `x.workflow.metrics.follower_snapshot` | Read the follower total | قراءة مجموع المتابعين | stub | `py:kazsocial.modules.networks.x.services.metrics:XMetricsService.follower_snapshot` |
| `x.workflow.metrics.media` | Media analytics | تحليلات الوسائط | stub | `py:kazsocial.modules.networks.x.services.metrics:XMetricsService.media_analytics` |
| `x.workflow.metrics.poll_results` | Read a poll's results | قراءة نتائج استطلاع الرأي | stub | `py:kazsocial.modules.networks.x.services.metrics:XMetricsService.poll_results` |
| `x.workflow.metrics.posts` | Collect post metrics | جمع مقاييس المنشورات | stub | `py:kazsocial.modules.networks.x.services.metrics:XMetricsService.collect_posts` |
| `x.workflow.metrics.top_posts` | Best-performing posts | المنشورات الأفضل أداءً | stub | `py:kazsocial.modules.networks.x.services.metrics:XMetricsService.top_posts` |
| `x.workflow.metrics.users` | Collect account metrics | جمع مقاييس الحساب | stub | `py:kazsocial.modules.networks.x.services.metrics:XMetricsService.collect_account` |
| `x.workflow.monitor.create` | Watch a keyword, search or account | مراقبة كلمة أو بحث أو حساب | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.create` |
| `x.workflow.monitor.delete` | Stop and remove a monitor | إيقاف مراقبة وحذفها | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.delete` |
| `x.workflow.monitor.from_stream` | Monitor matches from the stream | مطابقات المراقبة من التدفق | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.on_stream_event` |
| `x.workflow.monitor.list` | List monitors | عرض المراقبات | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.monitors` |
| `x.workflow.monitor.matches` | Posts a monitor found | المنشورات التي عثرت عليها المراقبة | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.matches` |
| `x.workflow.monitor.pause` | Pause or resume a monitor | إيقاف مراقبة مؤقتًا أو استئنافها | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.set_active` |
| `x.workflow.monitor.run` | Run a monitor's search now | تشغيل بحث المراقبة الآن | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.run` |
| `x.workflow.monitor.run_due` | Run every monitor that is due | تشغيل كل المراقبات المستحقة | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.run_due` |
| `x.workflow.monitor.share_of_voice` | Share of voice inputs | مدخلات حصة الحضور في المحادثات | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.share_of_voice` |
| `x.workflow.monitor.spike_alert` | Alert on a sudden rise | التنبيه عند ارتفاع مفاجئ | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.check_spike` |
| `x.workflow.monitor.stream_rules` | Keep stream rules in step with monitors | مزامنة قواعد التدفق مع المراقبات | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.sync_stream_rules` |
| `x.workflow.monitor.update` | Change a monitor | تعديل مراقبة | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.update` |
| `x.workflow.monitor.validate_query` | Check a search query before saving | فحص استعلام البحث قبل حفظه | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.validate_query` |
| `x.workflow.monitor.volume` | Mention volume over time | حجم الإشارات عبر الزمن | stub | `py:kazsocial.modules.networks.x.services.monitors:XMonitorService.volume` |
| `x.workflow.news.get` | Read a news story | قراءة قصة إخبارية | stub | `py:kazsocial.modules.networks.x.services.trends:XTrendsService.news_story` |
| `x.workflow.news.search` | Search X's news | البحث في أخبار X | stub | `py:kazsocial.modules.networks.x.services.trends:XTrendsService.search_news` |
| `x.workflow.news.watch` | Watch news on chosen subjects | متابعة الأخبار في موضوعات مختارة | stub | `py:kazsocial.modules.networks.x.services.trends:XTrendsService.watch_news` |
| `x.workflow.notes.delete` | Delete a note the account wrote | حذف ملاحظة كتبها الحساب | stub | `py:kazsocial.modules.networks.x.services.notes:XCommunityNotesService.delete` |
| `x.workflow.notes.eligible` | Posts that may receive a note | منشورات قابلة لإضافة ملاحظة | stub | `py:kazsocial.modules.networks.x.services.notes:XCommunityNotesService.eligible_posts` |
| `x.workflow.notes.evaluate` | Evaluate a note before writing it | تقييم ملاحظة قبل كتابتها | stub | `py:kazsocial.modules.networks.x.services.notes:XCommunityNotesService.evaluate` |
| `x.workflow.notes.list` | Notes kept for the account | الملاحظات المحفوظة للحساب | stub | `py:kazsocial.modules.networks.x.services.notes:XCommunityNotesService.notes` |
| `x.workflow.notes.watch` | Notice Community Notes on the account's posts | رصد ملاحظات المجتمع على منشورات الحساب | stub | `py:kazsocial.modules.networks.x.services.notes:XCommunityNotesService.watch_own_posts` |
| `x.workflow.notes.write` | Write a Community Note | كتابة ملاحظة مجتمع | stub | `py:kazsocial.modules.networks.x.services.notes:XCommunityNotesService.write` |
| `x.workflow.notes.written` | Notes the account wrote | الملاحظات التي كتبها الحساب | stub | `py:kazsocial.modules.networks.x.services.notes:XCommunityNotesService.written` |
| `x.workflow.policy.automation_rules` | X's automation rules, as floors | قواعد الأتمتة في X كحدود دنيا | stub | `py:kazsocial.modules.networks.x.ports:XAutomationRules` |
| `x.workflow.policy.dm` | Direct message policy | سياسة الرسائل المباشرة | stub | `py:kazsocial.modules.networks.x.ports:XDirectMessagePolicy` |
| `x.workflow.policy.engagement` | Engagement policy | سياسة التفاعل | stub | `py:kazsocial.modules.networks.x.ports:XEngagementPolicy` |
| `x.workflow.policy.media` | Media policy: alt text, sizes and types | سياسة الوسائط: النص البديل والأحجام والأنواع | stub | `py:kazsocial.modules.networks.x.ports:XMediaPolicy` |
| `x.workflow.policy.posting` | Posting policy | سياسة النشر | stub | `py:kazsocial.modules.networks.x.ports:XPostingPolicy` |
| `x.workflow.policy.reply` | Automatic reply policy | سياسة الردود التلقائية | stub | `py:kazsocial.modules.networks.x.ports:XReplyPolicy` |
| `x.workflow.policy.thread` | Thread policy | سياسة سلاسل المنشورات | stub | `py:kazsocial.modules.networks.x.ports:XThreadPolicy` |
| `x.workflow.publish.article` | Publish a long-form article | نشر مقالة مطوّلة | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.publish_article` |
| `x.workflow.publish.capability_check` | Plan check before posting | فحص الخطة قبل النشر | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.check_capability` |
| `x.workflow.publish.community` | Post to a Community | النشر في مجتمع | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.publish_to_community` |
| `x.workflow.publish.delete` | Delete a published post | حذف منشور بعد نشره | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.delete_post` |
| `x.workflow.publish.disclosure` | Disclosure labels: made with AI, paid partnership | وسوم الإفصاح: مصنوع بالذكاء الاصطناعي، شراكة مدفوعة | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.apply_disclosures` |
| `x.workflow.publish.draft` | Publish an approved draft | نشر مسودة معتمدة | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.publish_draft` |
| `x.workflow.publish.duplicate_guard` | Duplicate guard | منع التكرار | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.check_duplicate` |
| `x.workflow.publish.edit` | Edit a published post | تعديل منشور بعد نشره | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.edit_post` |
| `x.workflow.publish.effect_journal` | Record the post in the effect journal before sending | تسجيل المنشور في سجل الآثار قبل إرساله | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.record_intent` |
| `x.workflow.publish.kill_switch_check` | Stop-all switch check | فحص مفتاح الإيقاف الشامل | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.check_kill_switch` |
| `x.workflow.publish.length_check` | Weighted length check | فحص الطول الموزون | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.check_length` |
| `x.workflow.publish.long_posts` | Long posts beyond 280 characters | منشورات طويلة تتجاوز 280 حرفًا | stub | `py:kazsocial.modules.networks.x.ports:XCapabilityPort.max_post_length` |
| `x.workflow.publish.media_check` | Media check: alt text required | فحص الوسائط: النص البديل إلزامي | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.check_media` |
| `x.workflow.publish.ownership` | Act only on posts the agent published | التصرف فقط في المنشورات التي نشرها الوكيل | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.check_ownership` |
| `x.workflow.publish.policy_check` | Posting policy check | فحص سياسة النشر | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.check_policy` |
| `x.workflow.publish.poll` | Publish a poll | نشر استطلاع رأي | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.publish_poll` |
| `x.workflow.publish.post` | Publish a post | نشر منشور | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.publish_post` |
| `x.workflow.publish.prepare` | Run every check without posting | إجراء كل الفحوص دون نشر | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.prepare` |
| `x.workflow.publish.preview` | Preview a post for its approval card | معاينة المنشور لبطاقة الموافقة | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.preview` |
| `x.workflow.publish.quota_check` | Quota check before posting | فحص الحصة قبل النشر | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.check_quota` |
| `x.workflow.publish.quote` | Publish a quote | نشر اقتباس | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.publish_quote` |
| `x.workflow.publish.rate_limit_check` | Rate-limit check before posting | فحص حد المعدل قبل النشر | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.check_rate_limit` |
| `x.workflow.publish.reconcile` | Check X after an unknown outcome | التحقق على X بعد نتيجة غير معروفة | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.reconcile` |
| `x.workflow.publish.reconcile_sweep` | Check every unknown outcome | التحقق من كل النتائج غير المعروفة | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.reconcile_pending` |
| `x.workflow.publish.reply` | Publish a reply | نشر رد | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.publish_reply` |
| `x.workflow.publish.reply_settings` | Who may reply to a post | من يمكنه الرد على المنشور | stub | `py:kazsocial.modules.networks.x.ports:XReplySettings` |
| `x.workflow.publish.scheduled` | Publish a scheduled post when its time comes | نشر منشور مجدول عند حلول موعده | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.publish_scheduled` |
| `x.workflow.publish.thread` | Publish a thread | نشر سلسلة منشورات | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.publish_thread` |
| `x.workflow.publish.thread_numbering` | Thread numbering, with Arabic-Indic digits too | ترقيم السلاسل، ومنه الأرقام العربية المشرقية | stub | `py:kazsocial.modules.networks.x.ports:XThreadNumbering` |
| `x.workflow.publish.thread_resume` | Resume a thread that stopped | استكمال سلسلة منشورات متوقفة | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.resume_thread` |
| `x.workflow.publish.thread_split` | Split a long text into a thread | تقسيم نص طويل إلى سلسلة منشورات | stub | `py:kazsocial.modules.networks.x.services.publishing:XPublishingService.split_thread` |
| `x.workflow.records.postgres` | Store of X content and observations | مخزن محتوى X وما رُصد منه | stub | `py:kazsocial.modules.networks.x.adapters.records:PostgresXContentRecords` |
| `x.workflow.spaces.announce` | Announce a Space in a post | الإعلان عن مساحة في منشور | stub | `py:kazsocial.modules.networks.x.services.spaces:XSpacesService.announce` |
| `x.workflow.spaces.buyers` | Who bought tickets | مشترو التذاكر | stub | `py:kazsocial.modules.networks.x.services.spaces:XSpacesService.ticket_buyers` |
| `x.workflow.spaces.get` | Show a Space | عرض مساحة | stub | `py:kazsocial.modules.networks.x.services.spaces:XSpacesService.space` |
| `x.workflow.spaces.posts` | Posts shared in a Space | المنشورات المشارَكة في مساحة | stub | `py:kazsocial.modules.networks.x.services.spaces:XSpacesService.posts` |
| `x.workflow.spaces.search` | Find Spaces | البحث عن مساحات | stub | `py:kazsocial.modules.networks.x.services.spaces:XSpacesService.search` |
| `x.workflow.spaces.watch` | Watch hosts' Spaces | متابعة مساحات المضيفين | stub | `py:kazsocial.modules.networks.x.services.spaces:XSpacesService.watch_hosts` |
| `x.workflow.table.bookmarks` | Table: bookmarks | جدول: الإشارات المرجعية | stub | `table:x_bookmarks` |
| `x.workflow.table.chat_state` | Table: X Chat encryption | جدول: تشفير دردشة X | stub | `table:x_chat_state` |
| `x.workflow.table.communities` | Table: Communities | جدول: المجتمعات | stub | `table:x_communities` |
| `x.workflow.table.community_notes` | Table: Community Notes | جدول: ملاحظات المجتمع | stub | `table:x_community_notes` |
| `x.workflow.table.likes` | Table: likes given | جدول: الإعجابات الممنوحة | stub | `table:x_likes` |
| `x.workflow.table.lists` | Table: lists | جدول: القوائم | stub | `table:x_lists` |
| `x.workflow.table.media` | Table: media and alt text | جدول: الوسائط ونصوصها البديلة | stub | `table:x_media` |
| `x.workflow.table.monitor_matches` | Table: posts monitors found | جدول: المنشورات التي عثرت عليها المراقبات | stub | `table:x_monitor_matches` |
| `x.workflow.table.monitors` | Table: monitors | جدول: المراقبات | stub | `table:x_monitors` |
| `x.workflow.table.polls` | Table: polls | جدول: استطلاعات الرأي | stub | `table:x_polls` |
| `x.workflow.table.post_metrics` | Table: post metrics | جدول: مقاييس المنشورات | stub | `table:x_post_metrics` |
| `x.workflow.table.posts` | Table: quoted posts and thread posts | جدول: المنشورات المقتبسة ومنشورات السلاسل | stub | `table:x_posts` |
| `x.workflow.table.spaces` | Table: Spaces | جدول: المساحات | stub | `table:x_spaces` |
| `x.workflow.table.thread_items` | Table: thread items | جدول: عناصر السلاسل | stub | `table:x_thread_items` |
| `x.workflow.table.threads` | Table: threads | جدول: سلاسل المنشورات | stub | `table:x_threads` |
| `x.workflow.table.trends_snapshots` | Table: trends snapshots | جدول: لقطات الموضوعات الرائجة | stub | `table:x_trends_snapshots` |
| `x.workflow.table.user_metrics` | Table: account metrics | جدول: مقاييس الحسابات | stub | `table:x_user_metrics` |
| `x.workflow.trends.by_location` | Trends of a place | الموضوعات الرائجة في مكان | stub | `py:kazsocial.modules.networks.x.services.trends:XTrendsService.by_location` |
| `x.workflow.trends.locations` | Places with trends | الأماكن التي لها موضوعات رائجة | stub | `py:kazsocial.modules.networks.x.services.trends:XTrendsService.locations` |
| `x.workflow.trends.personalized` | Trends for the account | الموضوعات الرائجة للحساب | stub | `py:kazsocial.modules.networks.x.services.trends:XTrendsService.personalized` |
| `x.workflow.trends.snapshot` | Keep a trends snapshot | حفظ لقطة للموضوعات الرائجة | stub | `py:kazsocial.modules.networks.x.services.trends:XTrendsService.snapshot` |
| `x.workflow.trends.watch` | Alert when a watched topic trends | التنبيه عند رواج موضوع مراقَب | stub | `py:kazsocial.modules.networks.x.services.trends:XTrendsService.watch` |
| `x.workflow.usage.alerts` | Alert near and at the limit | التنبيه عند الاقتراب من الحد وبلوغه | stub | `py:kazsocial.modules.networks.x.services.usage:XUsageService.check_thresholds` |
| `x.workflow.usage.credits` | Read pay-per-use credits | قراءة أرصدة الدفع حسب الاستخدام | stub | `py:kazsocial.modules.networks.x.services.usage:XUsageService.read_credits` |
| `x.workflow.usage.developer_account` | The developer account behind the app | حساب المطوّر الذي يقف وراء التطبيق | stub | `py:kazsocial.modules.networks.x.services.usage:XUsageService.developer_account` |
| `x.workflow.usage.plan_view` | What the plan allows and what is used | ما تسمح به الخطة وما استُهلك منها | stub | `py:kazsocial.modules.networks.x.services.usage:XUsageService.plan_view` |
| `x.workflow.usage.rate_limits` | Rate limits now | حدود المعدل الحالية | stub | `py:kazsocial.modules.networks.x.services.usage:XUsageService.rate_limits` |
| `x.workflow.usage.read` | Read X's usage count | قراءة عدّاد الاستخدام لدى X | stub | `py:kazsocial.modules.networks.x.services.usage:XUsageService.read_usage` |
| `x.workflow.usage.snapshot` | Keep a usage snapshot | حفظ لقطة للاستخدام | stub | `py:kazsocial.modules.networks.x.services.usage:XUsageService.snapshot` |
| `x.workflow.users.affiliates` | The organisation's affiliated accounts | الحسابات التابعة للجهة | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.affiliates` |
| `x.workflow.users.blocked` | Blocked accounts | الحسابات المحظورة | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.blocked` |
| `x.workflow.users.by_username` | Look up by handle | البحث باسم المستخدم | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.lookup_username` |
| `x.workflow.users.followers` | A user's followers | متابعو المستخدم | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.followers` |
| `x.workflow.users.following` | Who a user follows | من يتابعهم المستخدم | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.following` |
| `x.workflow.users.lookup` | Look up an X user | البحث عن مستخدم على X | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.lookup` |
| `x.workflow.users.muted` | Muted accounts | الحسابات المكتومة | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.muted` |
| `x.workflow.users.refresh` | Refresh a profile; handles change | تحديث الملف الشخصي؛ أسماء المستخدمين تتغير | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.refresh_profile` |
| `x.workflow.users.relationship` | Relationship with the account | العلاقة مع الحساب | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.relationship` |
| `x.workflow.users.search` | Search X users | البحث عن مستخدمي X | stub | `py:kazsocial.modules.networks.x.services.users:XUserService.search` |

## profiles

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `profiles.add_module` | Add a module to an organisation | إضافة وحدة إلى جهة | wired | `py:kazsocial.modules.profiles.services.profiles:add_module` |
| `profiles.apply` | Apply a profile | تطبيق ملف تعريف | wired | `py:kazsocial.modules.profiles.services.profiles:apply_profile` |
| `profiles.load` | Load a profile | تحميل ملف تعريف | wired | `py:kazsocial.modules.profiles.services.profiles:load_profile` |
| `profiles.remove_module` | Remove a module from an organisation | إزالة وحدة من جهة | wired | `py:kazsocial.modules.profiles.services.profiles:remove_module` |
| `profiles.rules.install` | Install the rules at start | تثبيت القواعد عند البدء | wired | `py:kazsocial.modules.profiles.services.profiles:install_rules_at_start` |
| `profiles.settings.change` | Change an organisation's setting | تعديل إعداد الجهة | wired | `py:kazsocial.modules.profiles.adapters.settings:OrganisationSettingsChange` |
| `profiles.settings.read` | Read an organisation's setting | قراءة إعداد الجهة | wired | `py:kazsocial.modules.profiles.adapters.settings:OrganisationSettings` |
| `profiles.table.profile_installs` | Table: profile installs | جدول: تطبيقات الملفات | stub | `table:profile_installs` |
| `profiles.table.profile_locks` | Table: locked options | جدول: الخيارات المقفلة | stub | `table:profile_locks` |
| `profiles.table.profile_module_catalog` | Table: module catalogue | جدول: فهرس الوحدات | stub | `table:profile_module_catalog` |
| `profiles.table.profile_module_requires` | Table: module requirements | جدول: متطلبات الوحدات | stub | `table:profile_module_requires` |
| `profiles.table.profile_modules` | Table: enabled modules | جدول: الوحدات المفعّلة | stub | `table:profile_modules` |
| `profiles.table.profile_options` | Table: enabled options | جدول: الخيارات المفعّلة | stub | `table:profile_options` |
| `profiles.table.profile_resets` | Table: profile resets | جدول: إعادات ضبط الملفات | stub | `table:profile_resets` |
| `profiles.table.profile_rule_installs` | Table: installed rules | جدول: القواعد المثبّتة | stub | `table:profile_rule_installs` |
| `profiles.table.public_actions` | Table: public actions | جدول: الأفعال العلنية | stub | `table:public_actions` |
| `profiles.table.setting_bounds` | Table: setting floors | جدول: حدود الإعدادات | stub | `table:setting_bounds` |
| `profiles.validate` | Check a profile | التحقق من ملف تعريف | wired | `py:kazsocial.modules.profiles.services.profiles:problems` |

## runtime

| Id | English | العربية | Status | Anchor |
|---|---|---|---|---|
| `runtime.table.runtime_jobs` | Table: periodic jobs | جدول: المهام الدورية | stub | `table:runtime_jobs` |
