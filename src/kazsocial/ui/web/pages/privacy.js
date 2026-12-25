// Privacy requests, legal holds, how long data is kept, and the audit record.

import { request } from "../api.js";
import { h } from "../dom.js";
import { t } from "../i18n.js";
import { badge, card, date, form, heading, name, notice, said, table } from "../parts.js";
import { act, choice, choices, edit, facts, offered, records, row, section } from "./more.js";

const KINDS = ["access", "export", "delete", "rectify", "restrict", "object"];
const SUBJECTS = ["audience_person", "member", "external_contact"];
const DATA = ["system", "organisation", "members", "credentials", "sessions",
  "connected_accounts", "network_content", "published", "private_messages", "network_metrics",
  "drafts", "behaviour", "approvals", "agent_traces", "prompts", "audience_memory",
  "forget_ledger", "flows", "knowledge", "model_usage", "moderation", "chat_messages",
  "notifications", "scheduling", "jobs", "effects", "audit", "privacy_records", "security",
  "events", "observability", "metering", "analytics", "media", "plugins", "evals", "backups"];
const ENDINGS = ["delete", "anonymise", "archive", "keep"];
// Export is a file and a correction needs its fields: neither is made from this screen yet.
const FROM_HERE = ["access", "delete", "restrict", "object"];
const OPEN = ["received", "verifying", "in_progress"];

function listed(title, path, draw, emptyText, add) {
  const box = h("div", { class: "stack" });
  const redraw = () => box.replaceChildren(section(t(title), path, (data) => [
    records(data.items, (item) => draw(item, redraw), t(emptyText)),
    add(redraw)]));
  redraw();
  return box;
}

function adding(title, fields, path, body, done) {
  return card(h("h3", null, t(title)), form({
    label: t(title), fields,
    submit: async (values) => {
      await request("POST", path, { body: body(values) });
      notice(t("more.saved"), "good");
      done();
    },
  }));
}

export function privacy() {
  return [heading(t("page.privacy")), h("p", null, t("priv.intro")),
    listed("priv.requests", "/v1/privacy/requests", dsr, "priv.no_requests", newRequest),
    listed("priv.holds", "/v1/privacy/legal-holds", hold, "priv.no_holds", newHold),
    listed("priv.retention", "/v1/privacy/retention-policies", retention, "priv.no_rules",
      newRule)];
}

function dsr(r, reload) {
  const found = h("div", { class: "stack" });
  const open = OPEN.includes(r.status);
  return [
    row(h("h3", null, choice("priv.kind", r.kind)),
      badge(choice("priv.status", r.status), open ? "warning" : "good")),
    facts([[t("priv.person"), name(`${choice("priv.subject", r.subject.kind)} ${r.subject.key}`)],
      [t("priv.received"), date(r.received_at)], [t("priv.due"), date(r.due_at)],
      [t("priv.done_on"), date(r.completed_at)]]),
    r.outcome ? said(r.outcome, t("priv.outcome")) : null,
    open && row(
      act(t("priv.verify"), {
        body: t("priv.verify_body"),
        fields: [{ name: "evidence", label: t("priv.evidence"), type: "textarea",
          maxlength: 2000 }],
        run: async (values) => {
          const { etag } = await request("GET", `/v1/privacy/requests/${r.id}`);
          await request("PATCH", `/v1/privacy/requests/${r.id}`, { body: values, ifMatch: etag });
        },
        done: reload,
      }),
      FROM_HERE.includes(r.kind) && act(t("priv.fulfil"), {
        body: t(`priv.fulfil_body.${r.kind}`), danger: r.kind === "delete", quiet: true,
        run: async () => {
          const { data } = await request("POST", `/v1/privacy/requests/${r.id}/fulfil`,
            { body: {} });
          found.replaceChildren(said(JSON.stringify(data, null, 2), t("priv.answer")));
          notice(t("more.done"), "good");
        },
      }),
      offered("POST /v1/privacy/requests/{id}/refuse") && act(t("priv.refuse"), {
        body: t("priv.refuse_body"), danger: true,
        fields: [{ name: "reason", label: t("org.reason"), maxlength: 1000 }],
        run: (v) => request("POST", `/v1/privacy/requests/${r.id}/refuse`, { body: v }),
        done: reload,
      })),
    found,
  ];
}

const newRequest = (done) => adding("priv.new_request", [
  { name: "kind", label: t("priv.asks"), type: "select", options: choices("priv.kind", KINDS) },
  { name: "who", label: t("priv.who"), type: "select",
    options: choices("priv.subject", SUBJECTS) },
  { name: "key", label: t("priv.key"), hint: t("priv.key_hint"), dir: "ltr", maxlength: 320 },
], "/v1/privacy/requests", ({ kind, who, key }) => ({ kind, subject: { kind: who, key } }), done);

function hold(held, reload) {
  return [
    row(h("h3", null, t("priv.hold")), badge(held.released_at ? t("priv.released")
      : t("priv.holding"), held.released_at ? "good" : "warning")),
    said(held.reason, t("org.reason")),
    facts([[t("priv.data"), (held.data_classes || []).map((d) => choice("priv.data", d))
      .join(t("more.comma"))], [t("priv.case"), held.case_ref ? name(held.case_ref) : ""],
    [t("priv.placed"), date(held.placed_at)]]),
    !held.released_at && row(act(t("priv.release"), {
      body: t("priv.release_body"), danger: true,
      fields: [{ name: "reason", label: t("org.reason"), maxlength: 1000 }],
      run: (v) => request("POST", `/v1/privacy/legal-holds/${held.id}/release`, { body: v }),
      done: reload,
    })),
  ];
}

const newHold = (done) => adding("priv.new_hold", [
  { name: "reason", label: t("org.reason"), maxlength: 1000 },
  { name: "data_class", label: t("priv.data"), type: "select",
    options: choices("priv.data", DATA) },
  { name: "case_ref", label: t("priv.case"), required: false, maxlength: 200 },
], "/v1/privacy/legal-holds", ({ reason, data_class: held, case_ref: ref }) =>
  ({ reason, data_classes: [held], ...(ref ? { case_ref: ref } : {}) }), done);

function retention(rule, reload) {
  return [
    h("h3", null, choice("priv.data", rule.data_class)),
    h("p", null, rule.keep_days === null ? t("priv.keep_always")
      : t("priv.keep_sentence",
        { days: rule.keep_days, then: choice("priv.action", rule.action) })),
    facts([[t("priv.basis"), rule.legal_basis ? name(rule.legal_basis) : ""]]),
    row(edit(t("priv.change"), `/v1/privacy/retention-policies/${rule.data_class}`, {
      fields: (current) => [
        { name: "keep_days", label: t("priv.days"), type: "number", required: false,
          value: current.keep_days === null ? "" : String(current.keep_days) },
        { name: "action", label: t("priv.then"), type: "select",
          options: choices("priv.action",
            [current.action, ...ENDINGS.filter((a) => a !== current.action)]) }],
      body: ({ keep_days: days, action }) =>
        ({ keep_days: days === "" ? null : Number(days), action }),
      done: reload,
    })),
  ];
}

const newRule = (done) => adding("priv.new_rule", [
  { name: "data_class", label: t("priv.data"), type: "select",
    options: choices("priv.data", DATA) },
  { name: "keep_days", label: t("priv.days"), type: "number" },
  { name: "action", label: t("priv.then"), type: "select",
    options: choices("priv.action", ENDINGS) },
], "/v1/privacy/retention-policies", (v) => ({ ...v, keep_days: Number(v.keep_days) }), done);

export function audit() {
  const result = h("p", { role: "status" });
  const list = h("div", { class: "stack" });
  const draw = (action) => list.replaceChildren(table({
    caption: t("page.audit"), emptyText: t("priv.no_entries"),
    load: async (cursor) => (await request("GET", `/v1/audit-log?limit=50&cursor=${
      encodeURIComponent(cursor)}&action=${encodeURIComponent(action)}`)).data,
    columns: [
      { label: t("priv.when"), cell: (e) => date(e.occurred_at) },
      { label: t("priv.action_label"), cell: (e) => name(e.action) },
      { label: t("priv.who_did"), cell: (e) =>
        name(`${e.actor?.kind || ""} ${String(e.actor?.id || "").slice(-6)}`) },
      { label: t("priv.on_what"), cell: (e) => name(`${e.target_type} ${e.target_id || ""}`) },
    ],
  }));
  draw("");
  const check = async () => {
    result.textContent = t("state.loading");
    try {
      const { data } = await request("GET", "/v1/audit-log/verify");
      result.textContent = data.broken_at === null
        ? t("priv.chain_good", { count: data.checked })
        : t("priv.chain_broken", { at: data.broken_at });
    } catch (failure) {
      result.textContent = failure.words;
    }
  };
  return [heading(t("page.audit")), h("p", null, t("priv.audit_intro")),
    card(h("div", { class: "row" },
      h("button", { type: "button", onclick: check }, t("priv.verify_chain"))), result),
    card(form({
      label: t("priv.filter"),
      fields: [{ name: "action", label: t("priv.action_label"), dir: "ltr", required: false,
        maxlength: 100 }],
      submit: async (values) => draw(values.action),
    }), list)];
}
