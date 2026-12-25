// What the agent may do, said as sentences: approvals, who is answered, quiet hours,
// limits, blocked words, content checks and crisis mode.

import { may, mayChange } from "../rights.js";
import { request } from "../api.js";
import { h } from "../dom.js";
import { t } from "../i18n.js";
import { badge, card, dialog, form, heading, loaded, name, notice } from "../parts.js";
import {
  act, both, choice, choices, edit, facts, offered, records, removeRead, row, section, shortId,
  words,
} from "./more.js";
import { trial } from "./setup.js";

const MODES = ["open", "allowlist", "closed"];
const TRUST = ["draft_only", "ask_first", "on_its_own"];
const USES = ["summon", "mention", "private_message", "chat"];
const QUIET = ["hold", "draft_only", "skip"];
const APPROVAL = ["automatic", "single", "n_of_m", "sequential", "four_eyes"];
const LISTS = ["words", "phrases", "users", "domains", "hashtags"];
const ACTIONS = ["allow", "flag", "require_approval", "rewrite", "block", "escalate", "ignore"];
const DAYS = [0, 1, 2, 3, 4, 5, 6];
const CAPS_AT = { all: "/v1/posting-caps", one: (id) => `/v1/posting-caps/${id}` };
const ENGAGEMENT = { all: "/v1/engagement-rules", one: (id) => `/v1/engagement-rules/${id}` };
const CAPS = ["posts_per_hour", "posts_per_day", "replies_per_hour", "replies_per_day",
  "dms_per_day", "min_gap_minutes"];

export function rules() {
  return [heading(t("page.rules")), h("p", null, t("rules.intro")),
    crisisSection(),
    group("rules.approvals", "/v1/approval-policies", approval, approvalForm),
    group("rules.who", "/v1/circuits", circuit, circuitForm),
    perAccount("rules.answered", ENGAGEMENT, engagement),
    group("rules.quiet_title", "/v1/quiet-hours", quiet, quietForm),
    perAccount("rules.limits", CAPS_AT, cap),
    group("rules.blocked", "/v1/blocklists", blocklist, blocklistForm),
    group("rules.checks", "/v1/moderation/policies", policy),
    webRisk(),
    group("rules.subjects", "/v1/subject-policies", subject, subjectForm),
    trial()];
}

const LEVELS = ["allowed", "careful", "forbidden"];

// A subject the account must be careful with, or never write about.
function subject(s, reload) {
  return [h("h3", null, name(s.subject)),
    sentence(t("rules.subject_sentence", { level: choice("rules.level_of", s.level) })),
    facts([[t("rules.terms"), name((s.terms || []).join(", "))]]),
    row(edit(t("rules.change"), `/v1/subject-policies/${s.id}`, {
      fields: (current) => [{ name: "level", label: t("rules.then"), type: "select",
        options: choices("rules.level_of",
          [current.level, ...LEVELS.filter((l) => l !== current.level)]) }],
      body: (values) => values,
      done: reload,
    }), act(t("rules.remove"), {
      body: t("rules.remove_body"), danger: true, right: "stance.manage",
      run: () => removeRead(`/v1/subject-policies/${s.id}`), done: reload,
    }))];
}

const subjectForm = (done) => adding("rules.add_subject", [
  { name: "subject", label: t("rules.subject"), maxlength: 200 },
  { name: "terms", label: t("rules.terms"), hint: t("rules.terms_hint"), maxlength: 1000 },
  { name: "level", label: t("rules.then"), type: "select",
    options: choices("rules.level_of", ["careful", "forbidden", "allowed"]) },
], "/v1/subject-policies", (v) => ({ ...v, terms: words(v.terms) }), done);

function group(title, path, draw, add) {
  const box = h("div", { class: "stack" });
  const redraw = () => box.replaceChildren(section(t(title), path, (data) => [
    records(data.items.filter((item) => !item.archived), (item) => draw(item, redraw),
      t("rules.none")),
    add && mayChange(path) ? add(redraw) : null]));
  redraw();
  return box;
}

const sentence = (text) => h("p", null, text);

const removal = (path, reload) => mayChange(path) && act(t("rules.remove"), {
  body: t("rules.remove_body"), danger: true,
  run: () => request("DELETE", path), done: reload,
});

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

// Crisis mode is kept for each workspace.
function crisisSection() {
  return section(t("rules.crisis_title"), "/v1/workspaces", (data) => records(data.items,
    (space) => {
      const box = h("div", { class: "stack" });
      const draw = () => box.replaceChildren(loaded(
        async () => (await request("GET", `/v1/crisis-modes/${space.id}`)).data,
        (mode) => crisis(space, mode, draw)));
      draw();
      return [h("h3", null, both({ en: space.name, ar: space.name_ar })), box];
    }, t("rules.none")));
}

function crisis(space, mode, reload) {
  const on = mode.level !== "none";
  return [
    row(badge(choice("rules.crisis", mode.level), on ? "danger" : "good")),
    sentence(t(`rules.crisis_means.${mode.level}`)),
    row(on
      ? act(t("rules.crisis_off"), {
        right: "behaviour.manage",
        body: t("rules.crisis_off_body"),
        run: () => request("POST", `/v1/crisis-modes/${space.id}/deactivate`), done: reload,
      })
      : act(t("rules.crisis_on"), {
        right: "behaviour.manage",
        body: t("rules.crisis_on_body"), danger: true,
        fields: [
          { name: "level", label: t("rules.level"), type: "select",
            options: choices("rules.crisis", ["watch", "active"]) },
          { name: "note", label: t("rules.why"), maxlength: 2000 }],
        run: (values) => request("POST", `/v1/crisis-modes/${space.id}/activate`,
          { body: values }),
        done: reload,
      })),
  ];
}

function approval(p, reload) {
  return [h("h3", null, name(p.name)),
    sentence(t("rules.approval_sentence", {
      what: (p.action_types || []).join(", "), how: choice("rules.approval", p.mode),
    })),
    p.enabled ? null : badge(t("rules.off"), "warning"),
    row(removal(`/v1/approval-policies/${p.id}`, reload))];
}

// Before a rule is saved, the person is told which rules apply today and what theirs says.
function approvalForm(done) {
  return card(h("h3", null, t("rules.add_approval")), form({
    label: t("rules.next"),
    fields: [
      { name: "name", label: t("rules.name"), maxlength: 200 },
      { name: "action_types", label: t("rules.actions"), hint: t("rules.actions_hint"),
        dir: "ltr", maxlength: 500 },
      { name: "mode", label: t("rules.how"), type: "select",
        options: choices("rules.approval", APPROVAL.slice(1)) },
    ],
    submit: async (values) => {
      const wanted = words(values.action_types);
      if (!wanted.length) throw new Error(t("rules.actions_hint"));
      const { data } = await request("POST", "/v1/approval-policies/simulate",
        { body: { action: wanted[0] } });
      const now = data.items.length
        ? t("rules.now", { name: data.items[0].name, how: choice("rules.approval",
          data.items[0].mode) })
        : t("rules.now_none");
      const after = t("rules.approval_sentence",
        { what: wanted.join(", "), how: choice("rules.approval", values.mode) });
      dialog({
        title: t("rules.confirm"), body: `${now} ${t("rules.after")} ${after}`,
        label: t("more.save"),
        submit: async () => {
          await request("POST", "/v1/approval-policies",
            { body: { ...values, action_types: wanted } });
          notice(t("more.saved"), "good");
          done();
        },
      });
    },
  }));
}

const who = (mode, trust, use) => t("rules.who_sentence", {
  use: choice("rules.use", use), who: choice("rules.circuit", mode),
  how: choice("rules.trust", trust),
});

// The new rule is read back as a sentence before it is saved.
function circuit(c, reload) {
  const change = async () => {
    try {
      const { data, etag } = await request("GET", `/v1/circuits/${c.id}`);
      const first = (all, current) => [current, ...all.filter((v) => v !== current)];
      dialog({
        title: t("rules.change"), label: t("rules.next"),
        fields: [
          { name: "mode", label: t("rules.who_label"), type: "select",
            options: choices("rules.circuit", first(MODES, data.mode)) },
          { name: "trust", label: t("rules.how"), type: "select",
            options: choices("rules.trust", first(TRUST, data.trust)) },
        ],
        submit: async (values) => {
          dialog({
            title: t("rules.confirm"), body: who(values.mode, values.trust, data.use),
            label: t("more.save"),
            submit: async () => {
              await request("PATCH", `/v1/circuits/${c.id}`, { body: values, ifMatch: etag });
              notice(t("more.saved"), "good");
              reload();
            },
          });
        },
      });
    } catch (failure) {
      notice(failure.words, "danger");
    }
  };
  return [h("h3", null, t("rules.account", { id: shortId(c.account_id) })),
    sentence(who(c.mode, c.trust, c.use)),
    row(h("button", { type: "button", onclick: change }, t("rules.change")))];
}

function circuitForm(done) {
  const box = h("div", { class: "stack" });
  box.append(section(t("rules.add_who"), "/v1/x-accounts", (data) => form({
    label: t("rules.add_who"),
    fields: [
      { name: "account_id", label: t("rules.which_account"), type: "select",
        options: connected(data).map((a) => [a.id, t("rules.account", { id: shortId(a.id) })]) },
      { name: "use", label: t("rules.when"), type: "select",
        options: choices("rules.use", USES) },
      { name: "mode", label: t("rules.who_label"), type: "select",
        options: choices("rules.circuit", [...MODES].reverse()) },
      { name: "trust", label: t("rules.how"), type: "select",
        options: choices("rules.trust", TRUST) },
    ],
    submit: async (values) => {
      dialog({
        title: t("rules.confirm"), body: who(values.mode, values.trust, values.use),
        label: t("more.save"),
        submit: async () => {
          await request("POST", "/v1/circuits", { body: values });
          notice(t("more.saved"), "good");
          done();
        },
      });
    },
  })));
  return box;
}

const dayName = (day) => t(`rules.day.${day}`);

function quiet(q, reload) {
  return [sentence(t("rules.quiet_sentence", {
    days: (q.weekdays || []).map(dayName).join(t("more.comma")),
    from: String(q.start).slice(0, 5), to: String(q.end).slice(0, 5), zone: q.time_zone,
    what: choice("rules.quiet", q.action),
  })),
  row(removal(`/v1/quiet-hours/${q.id}`, reload))];
}

const quietForm = (done) => adding("rules.add_quiet", [
  { name: "start", label: t("rules.from"), type: "time" },
  { name: "end", label: t("rules.to"), type: "time" },
  { name: "time_zone", label: t("rules.zone"), dir: "ltr", maxlength: 64,
    value: Intl.DateTimeFormat().resolvedOptions().timeZone },
  { name: "action", label: t("rules.then"), type: "select", options: choices("rules.quiet", QUIET) },
], "/v1/quiet-hours", (v) => ({ ...v, weekdays: DAYS }), done);

const connected = (data) => data.items.filter((a) => !a.disconnected_at);

// One record for each X account: read it, and change it or make it.
function perAccount(title, address, draw) {
  return section(t(title), "/v1/x-accounts", (data) => records(connected(data), (account) => {
    const box = h("div", { class: "stack" });
    const show = () => box.replaceChildren(loaded(async () => {
      try {
        return (await request("GET", address.one(account.id))).data;
      } catch (failure) {
        if (failure.status === 404) return null;
        throw failure;
      }
    }, (found) => draw(account, found, show)));
    show();
    return [h("h3", null, t("rules.account", { id: shortId(account.id) })), box];
  }, t("rules.none")));
}

// A new record is sent whole; an old one is changed with the version that was read.
function changeOrMake(account, address, held, fields, body, reload) {
  if (held) {
    return edit(t("rules.change"), address.one(account.id),
      { fields, body, done: reload });
  }
  return act(t("rules.set"), {
    fields: fields({}),
    run: (values) => request("POST", address.all,
      { body: { account_id: account.id, ...body(values) } }),
    done: reload,
  });
}

const capFields = (current) => CAPS.map((key) => ({
  name: key, label: t(`rules.cap.${key}`), type: "number", required: false,
  value: current[key] ? String(current[key]) : "",
}));

const capBody = (values) => Object.fromEntries(CAPS.map((key) => [key, values[key] === ""
  ? (key === "min_gap_minutes" ? 0 : null) : Number(values[key])]));

function cap(account, held, reload) {
  const set = held ? CAPS.filter((key) => held[key]) : [];
  return [
    set.length
      ? facts(set.map((key) => [t(`rules.cap.${key}`), String(held[key])]))
      : sentence(t("rules.no_cap")),
    row(changeOrMake(account, CAPS_AT, held, capFields, capBody, reload))];
}

// Yes or no, opening on what is set now.
const yesNo = (name, label, value) => ({
  name, label, type: "select",
  options: [value, !value].map((v) => [String(v), t(v ? "more.yes" : "more.no")]),
});

const engagementFields = (current) => [
  yesNo("verified_only", t("rules.verified_only"), Boolean(current.verified_only)),
  yesNo("ignore_suspected_bots", t("rules.no_bots"), current.ignore_suspected_bots !== false),
  { name: "min_followers", label: t("rules.min_followers"), type: "number",
    value: String(current.min_followers || 0) },
  { name: "max_replies_per_person_per_day", label: t("rules.per_person"), type: "number",
    required: false, value: current.max_replies_per_person_per_day
      ? String(current.max_replies_per_person_per_day) : "" },
];

const engagementBody = (values) => ({
  verified_only: values.verified_only === "true",
  ignore_suspected_bots: values.ignore_suspected_bots === "true",
  min_followers: Number(values.min_followers),
  max_replies_per_person_per_day: values.max_replies_per_person_per_day === ""
    ? null : Number(values.max_replies_per_person_per_day),
});

function answersKey(held) {
  if (held.verified_only) return "rules.answers_verified";
  return held.min_followers ? "rules.answers_anyone" : "rules.answers_all";
}

function engagement(account, held, reload) {
  return [
    held ? sentence(t(answersKey(held), { followers: held.min_followers })) : sentence(t("rules.no_answer_rule")),
    held && held.max_replies_per_person_per_day
      ? sentence(t("rules.at_most", { count: held.max_replies_per_person_per_day })) : null,
    row(changeOrMake(account, ENGAGEMENT, held, engagementFields, engagementBody,
      reload))];
}

// The words of one list, each with its removal.
function entries(list, box) {
  const draw = () => entries(list, box);
  box.replaceChildren(loaded(
    async () => (await request("GET", `/v1/blocklists/${list.id}/entries`)).data.items,
    (found) => (found.length ? h("ul", null, found.map((entry) => h("li", { class: "row" },
      name(entry.value), act(t("rules.remove"), {
        body: t("rules.remove_word"), danger: true,
        run: () => request("DELETE", `/v1/blocklists/${list.id}/entries/${entry.id}`),
        done: draw,
      })))) : sentence(t("rules.no_words")))));
}

function blocklist(list, reload) {
  const inside = h("div", { class: "stack" });
  return [h("h3", null, name(list.name)),
    sentence(t("rules.list_sentence", {
      kind: choice("rules.list", list.kind), what: choice("rules.action", list.action),
    })),
    row(
      act(t("rules.add_words"), {
        right: "moderation.manage",
        body: t("rules.add_words_body"),
        fields: [{ name: "values", label: t("rules.words"), type: "textarea", maxlength: 8000 }],
        run: (v) => request("POST", `/v1/blocklists/${list.id}/entries`,
          { body: { values: words(v.values) } }),
      }),
      edit(t("rules.change"), `/v1/blocklists/${list.id}`, {
        fields: (current) => [{ name: "action", label: t("rules.then"), type: "select",
          options: choices("rules.action",
            [current.action, ...ACTIONS.filter((a) => a !== current.action)]) }],
        body: (values) => values,
        done: reload,
      }),
      h("button", { type: "button", onclick: () => entries(list, inside) }, t("rules.show_words")),
      offered("DELETE /v1/blocklists/{id}") && removal(`/v1/blocklists/${list.id}`, reload)),
    inside];
}

const blocklistForm = (done) => adding("rules.add_list", [
  { name: "name", label: t("rules.name"), maxlength: 200 },
  { name: "kind", label: t("rules.kind"), type: "select", options: choices("rules.list", LISTS) },
  { name: "action", label: t("rules.then"), type: "select",
    options: choices("rules.action", ["block", "require_approval", "flag", "escalate"]) },
], "/v1/blocklists", (v) => v, done);

function policy(p, reload) {
  return [h("h3", null, choice("rules.stage", p.stage)),
    ...(p.rules || []).map((rule) => sentence(t("rules.check_sentence", {
      check: choice("rules.check", rule.check), what: choice("rules.action", rule.action),
    }))),
    offered("DELETE /v1/moderation/policies/{id}") && row(
      removal(`/v1/moderation/policies/${p.id}`, reload))];
}

// Checking links with Google. The key is typed once and is never shown again.
function webRisk() {
  const path = "/v1/moderation/web-risk";
  const box = h("div", { class: "stack" });
  const redraw = () => box.replaceChildren(section(t("risk.title"), path, async () => {
    const { data, etag } = await request("GET", path);
    const state_of = data.key_set ? (data.in_use ? "risk.on" : "risk.idle") : "risk.off";
    return [sentence(t("risk.intro")), sentence(t(state_of)),
      may("moderation.manage") ? form({
        label: t(data.key_set ? "risk.replace" : "risk.turn_on"),
        fields: [{ name: "key", label: t("risk.key"), type: "password", maxlength: 200 }],
        submit: async (values) => {
          await request("POST", path, { body: values, ifMatch: data.key_set ? etag : undefined });
          notice(t("more.saved"), "good");
          redraw();
        },
      }) : null,
      data.key_set ? act(t("risk.turn_off"), {
        body: t("risk.turn_off_body"), danger: true, right: "moderation.manage",
        run: () => request("DELETE", path, { ifMatch: etag }), done: redraw,
      }) : null];
  }));
  redraw();
  return box;
}
