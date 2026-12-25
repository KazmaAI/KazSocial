// Who must approve what. A floor is shown as a floor: nothing here changes one.
// Before a policy is saved, the screen says what the change lets through.

import { request } from "../api.js";
import { h } from "../dom.js";
import { t } from "../i18n.js";
import { badge, button, card, date, dialog, empty, form, heading, loaded, name, notice }
  from "../parts.js";
import { both, choice, choices, facts, row } from "./more.js";

const ACTIONS = ["conversations.publish", "conversations.reply", "conversations.send_private"];
const MODES = ["single", "four_eyes", "n_of_m"];

// What a policy asks for, in numbers. No policy at all is one person.
export function asks(policy) {
  if (!policy) return { people: 1, others: false, roles: [] };
  const step = (policy.steps || [])[0];
  const people = policy.mode === "automatic" ? 0
    : policy.mode === "single" || !step ? 1 : step.required;
  return { people, others: policy.mode === "four_eyes",
    roles: step ? step.approvers.map((a) => a.ref) : [] };
}

// Each way the new rule lets more through than the one before it.
export function loosens(before, after) {
  const found = [];
  if (after.people < before.people) {
    found.push(t("policies.fewer", { before: before.people, after: after.people }));
  }
  if (before.others && !after.others) found.push(t("policies.own_work"));
  if (before.roles.length && !after.roles.length) {
    found.push(t("policies.any_role", { role: before.roles.join(", ") }));
  } else if (before.roles.join() !== after.roles.join() && after.roles.length
    && before.roles.length) {
    found.push(t("policies.other_role", { role: after.roles.join(", ") }));
  }
  return found;
}

const sentence = (policy) => {
  const a = asks(policy);
  return [t("policies.sentence", { people: a.people }),
    a.others ? t("policies.not_writer") : t("policies.writer_counts"),
    a.roles.length ? t("policies.of_role", { role: a.roles.join(", ") }) : t("policies.any")]
    .join(" ");
};

export function policies() {
  return [heading(t("page.approval_policies")), h("p", null, t("policies.intro")), loaded(
    async () => {
      const [list, extra] = await Promise.all([
        request("GET", "/v1/approval-policies?limit=200"),
        request("GET", "/v1/approval-policies/templates"),
      ]);
      const histories = await Promise.all(list.data.items.map((policy) =>
        request("GET", `/v1/approval-policies/${policy.id}/history`)));
      const past = Object.fromEntries(list.data.items.map((policy, index) =>
        [policy.id, histories[index].data.items]));
      return { items: list.data.items, floors: extra.data.floors, past };
    },
    (data, again) => [
      card(h("h2", null, t("policies.floors")), h("p", null, t("policies.floors_hint")),
        data.floors.length ? h("ul", { class: "stack" }, data.floors.map((floor) => h("li",
          { class: "row wrap" }, badge(t("policies.floor"), "danger"), both(floor.title))))
          : empty()),
      h("h2", null, t("policies.yours")),
      ...(data.items.length ? data.items.map((p) => shown(p, again, data.past[p.id] || []))
        : [card(empty(t("policies.none")))]),
      adding(data.items, again),
    ])];
}

function chainOf(policy) {
  const steps = (policy.steps || []).filter((step) => step.sla_minutes);
  if (!steps.length) return null;
  return h("div", null,
    ...steps.map((step) => h("p", null, t("policies.chain", {
      minutes: step.sla_minutes,
      who: step.approvers.map((item) => item.ref).join(", ") || t("policies.any"),
    }))),
    h("p", null, t("policies.ends", {
      ending: t(`policies.ending.${policy.on_expiry || "expire"}`),
    })));
}

function historyOf(items) {
  return h("div", null,
    h("h4", null, t("policies.history")),
    items.length ? items.map((change) => h("p", null,
      t("policies.changed", { who: change.who || change.changed_by || "" }),
      " · ", date(change.changed_at),
      " · ", change.action || "",
      change.on_expiry ? ` · ${t(`policies.ending.${change.on_expiry}`)}` : ""))
      : h("p", null, t("policies.history_none")));
}

function shown(p, again, past) {
  return card(h("h3", null, name(p.name)),
    h("p", null, badge(t(p.enabled ? "policies.on" : "policies.off"),
      p.enabled ? "good" : "warning")),
    h("p", null, sentence(p)),
    chainOf(p),
    facts([
      [t("policies.action"), p.action_types.map((a) => choice("policies.kind", a)).join(", ")],
      [t("policies.accounts"), p.account_ids.length ? t("policies.one_account")
        : t("policies.all_accounts")],
    ]),
    historyOf(past || []),
    row(button(t("policies.change"), () => change(p, again)),
      p.enabled ? button(t("policies.switch_off"), () => off(p, again)) : null));
}

// The person reads what the change does, then presses save. A version that moved is refused.
function confirm(before, after, save, again, extra) {
  const lets = loosens(before, after);
  dialog({
    title: t("policies.confirm"),
    body: [lets.length ? `${t("policies.lets")} ${lets.join(" ")}` : t("policies.lets_nothing"),
      extra].filter(Boolean).join(" "),
    label: t("more.save"), danger: lets.length > 0,
    submit: async () => {
      await save();
      notice(t("more.saved"), "good");
      again();
    },
  });
}

const fields = (p) => {
  const a = asks(p);
  const first = (all, current) => [current, ...all.filter((v) => v !== current)];
  return [
    { name: "mode", label: t("policies.mode"), type: "select",
      options: choices("policies.mode_of", first(MODES, p ? p.mode : "single")) },
    { name: "required", label: t("policies.people"), type: "number", value: String(a.people || 1) },
    { name: "role", label: t("policies.role"), hint: t("policies.role_hint"), dir: "ltr",
      required: false, value: a.roles[0] || "", maxlength: 100 },
  ];
};

function rule(values) {
  const required = values.mode === "single" ? 1 : Math.max(1, Number(values.required) || 1);
  const role = values.role.trim();
  return { mode: values.mode,
    steps: [{ approvers: role ? [{ kind: "role", ref: role }] : [], required }] };
}

async function change(p, again) {
  const { data, etag } = await request("GET", `/v1/approval-policies/${p.id}`);
  dialog({
    title: t("policies.change"), label: t("rules.next"), fields: fields(data),
    submit: async (values) => {
      const body = rule(values);
      if ((data.steps || []).some((step) => step.sla_minutes)) {
        body.steps = data.steps;
        body.on_expiry = data.on_expiry;
        body.mode = data.mode;
      }
      confirm(asks(data), asks(body),
        () => request("PATCH", `/v1/approval-policies/${p.id}`, { body, ifMatch: etag }),
        again, t("policies.asked_again"));
    },
  });
}

// Switched off, what it covered falls to the next policy, or to one person.
async function off(p, again) {
  const { data } = await request("POST", "/v1/approval-policies/simulate", { body: {
    action: p.action_types[0], account_id: p.account_ids[0] } });
  const next = data.items.find((other) => other.id !== p.id);
  confirm(asks(p), asks(next),
    () => request("DELETE", `/v1/approval-policies/${p.id}`), again, t("policies.asked_again"));
}

function adding(items, again) {
  return card(h("h2", null, t("policies.add")), form({
    label: t("rules.next"),
    fields: [
      { name: "name", label: t("rules.name"), maxlength: 200 },
      { name: "action", label: t("policies.action"), type: "select",
        options: choices("policies.kind", ACTIONS) },
      ...fields(null),
    ],
    submit: async (values) => {
      const body = { name: values.name, action_types: [values.action], ...rule(values) };
      // An older policy of the same action for every account stays the chosen one.
      if (items.some((p) => p.enabled && p.action_types[0] === values.action
          && !p.account_ids.length && !p.workspace_id && !p.priority)) {
        throw new Error(t("policies.taken"));
      }
      const { data } = await request("POST", "/v1/approval-policies/simulate",
        { body: { action: values.action } });
      confirm(asks(data.items[0]), asks(body),
        () => request("POST", "/v1/approval-policies", { body }), again);
    },
  }));
}
