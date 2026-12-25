// What people sent that waits for the team, and one exchange with what to do about it.

import { may } from "../rights.js";
import { request } from "../api.js";
import { h, link } from "../dom.js";
import { has, t } from "../i18n.js";
import {
  badge, button, card, date, dialog, empty, heading, loaded, name, notice,
} from "../parts.js";
import { state } from "../state.js";
import { page } from "./approvals.js";
import { age, answerForm, gone, message, platform } from "./desk.js";
import { privateList } from "./threads.js";

const STATES = ["open", "assigned", "escalated", "snoozed", "handled", "ignored"];
const KIND = { open: "warning", escalated: "danger", handled: "good" };

// Kept while the tab is open, so that coming back shows the same list.
const chosen = { state: "open,assigned,escalated", mine: false, account: "", label: "", kind: "" };
let privateView = false;

const read = async (path) => (await request("GET", path, { quiet: true })).data;
// A reading some members may not have. Without it that choice is left out.
const maybe = (path) => read(path).then((found) => found.items, () => []);

function status(value) {
  const key = `inbox.status.${value}`;
  return badge(has(key) ? t(key) : value, KIND[value]);
}

function holder(item) {
  if (!item.assignee) return h("span", { class: "muted" }, t("inbox.nobody"));
  if (item.assignee === state.member.id) return h("span", null, t("inbox.you"));
  return h("span", null, item.assignee_name ? name(item.assignee_name) : t("inbox.colleague"));
}

const person = (item) => name(item.person_name || item.person_handle || t("inbox.someone"));

function words(item) {
  if (item.private) return h("p", { class: "muted" }, t("inbox.private_message"));
  if (item.taken) return h("p", { class: "muted" }, gone(item.taken));
  return h("p", { class: "words preview", dir: "auto" }, item.words);
}

function row(item) {
  return h("li", null, h("a", { href: `/inbox/${item.id}`, "data-link": true, class: "row-card" },
    h("span", { class: "row" }, h("strong", null, person(item)),
      h("span", { class: "muted" }, platform(item.network), " · ", age(item.received_at))),
    words(item),
    h("span", { class: "row" }, status(item.status),
      item.private ? badge(t("inbox.private")) : null,
      (item.labels || []).map((label) => badge(label)),
      holder(item))));
}

function query(workspace, cursor) {
  const asked = new URLSearchParams({ limit: "25" });
  if (workspace) asked.set("workspace_id", workspace);
  if (chosen.state) asked.set("state", chosen.state);
  if (chosen.mine) asked.set("mine", "true");
  if (chosen.account) asked.set("account_id", chosen.account);
  if (chosen.label) asked.set("label", chosen.label);
  if (chosen.kind) asked.set("private", chosen.kind);
  return `/v1/inbox?${asked}${page(cursor)}`;
}

function choice(label, value, options, changed) {
  const select = h("select", null,
    options.map(([key, text]) => h("option", { value: key }, text)));
  select.value = value;
  select.addEventListener("change", () => changed(select.value));
  return h("label", { class: "field" }, h("span", null, label), select);
}

function items(accounts, workspaces) {
  let workspace = workspaces.length > 1 ? workspaces[0].id : "";
  const cursors = [""];
  const list = h("div", { class: "stack" });
  const show = () => list.replaceChildren(loaded(
    async () => (await request("GET", query(workspace, cursors[cursors.length - 1]))).data,
    (found) => [
      found.items.length
        ? h("ul", { class: "rows", "aria-label": t("page.inbox") }, found.items.map(row))
        : empty(t("inbox.none")),
      h("div", { class: "row" },
        cursors.length > 1 && button(t("action.previous"), () => {
          cursors.pop();
          show();
        }),
        found.next_cursor && button(t("action.next"), () => {
          cursors.push(found.next_cursor);
          show();
        }))]));
  const again = (key) => (value) => {
    chosen[key] = key === "mine" ? value === "yes" : value;
    cursors.length = 1;
    show();
  };
  const label = h("input", { type: "search", dir: "auto", maxlength: 40, value: chosen.label });
  label.addEventListener("change", () => again("label")(label.value.trim()));
  const filters = h("div", { class: "filters" },
    workspaces.length > 1 ? choice(t("inbox.workspace"), workspace,
      workspaces.map((w) => [w.id, w.name]), (value) => {
        workspace = value;
        cursors.length = 1;
        show();
      }) : null,
    choice(t("inbox.state"), chosen.state, [["open,assigned,escalated", t("inbox.waiting")],
      ...STATES.map((key) => [key, t(`inbox.status.${key}`)]), ["", t("inbox.all")]],
    again("state")),
    choice(t("inbox.whose"), chosen.mine ? "yes" : "",
      [["", t("inbox.everyone")], ["yes", t("inbox.mine")]], again("mine")),
    accounts.length > 1 ? choice(t("inbox.account"), chosen.account,
      [["", t("inbox.all")], ...accounts.map((a) => [a.id, a.handle])], again("account")) : null,
    choice(t("inbox.kind"), chosen.kind, [["", t("inbox.all")], ["false", t("inbox.public")],
      ["true", t("inbox.private")]], again("kind")),
    h("label", { class: "field" }, h("span", null, t("inbox.label")), label));
  show();
  return [filters, list];
}

export function inbox() {
  if (new URLSearchParams(location.search).has("thread")) privateView = true;
  const body = h("div", { class: "stack" });
  const tab = (isPrivate, key) => button(t(key), () => {
    privateView = isPrivate;
    state.redraw();
  }, {
    class: privateView === isPrivate ? "primary" : null,
    "aria-pressed": String(privateView === isPrivate),
  });
  body.append(loaded(async () => ({
    accounts: await maybe("/v1/x-accounts"),
    workspaces: privateView ? [] : await maybe("/v1/workspaces"),
  }), ({ accounts, workspaces }) => (privateView
    ? privateList(accounts) : items(accounts, workspaces))));
  return [heading(t("page.inbox")),
    h("div", { class: "row" }, tab(false, "inbox.everything"), tab(true, "inbox.conversations")),
    body];
}

// Choosing when a put off item comes back.
function later(hours) {
  const when = new Date();
  when.setTime(when.getTime() + hours * 3600 * 1000);
  return when.toISOString();
}

// After many answers to one sender a person is asked. This lets the conversation go on.
function goOn(conversation, again) {
  return card(h("p", { class: "muted" }, t("item.go_on_help")), button(t("item.go_on"), async () => {
    try {
      await request("POST", `/v1/dm-conversations/${conversation}/go-on`);
      notice(t("item.went_on"));
    } catch (failure) {
      notice(failure.words, "danger");
      return;
    }
    again();
  }));
}

function actions(item, etag, again) {
  const change = async (method, path, body) => {
    try {
      await request(method, `/v1/inbox/${item.id}${path}`, { body, ifMatch: etag });
    } catch (failure) {
      if (failure.status !== 409 && failure.status !== 412 && !failure.unknown) throw failure;
      notice(failure.unknown ? failure.words : t("approval.changed"), "warning");
    }
    again();
  };
  const press = (key, method, path, body, attributes) => button(t(key), async () => {
    try {
      await change(method, path, body);
    } catch (failure) {
      notice(failure.words, "danger");
    }
  }, attributes);
  const ask = (key, fields, submit, more) => button(t(key), () => dialog({
    title: t(key), label: t(key), fields, submit, ...more,
  }));

  const give = button(t("item.give"), async () => {
    const members = (await maybe("/v1/members?limit=100"))
      .filter((m) => m.status === "active" && m.id !== state.member.id);
    if (!members.length) {
      notice(t("item.no_colleagues"), "warning");
      return;
    }
    dialog({
      title: t("item.give"),
      label: t("item.give"),
      fields: [{ name: "member", label: t("item.colleague"), type: "select",
        options: members.map((m) => [m.id, m.display_name || m.email]) }],
      submit: ({ member }) => change("POST", "/assign", { member_id: member }),
    });
  });

  const closed = item.status === "handled" || item.status === "ignored";
  if (!may("mention.manage")) return null;

  return card(h("h2", null, t("item.actions")), h("div", { class: "row wrap" },
    item.assignee === state.member.id
      ? press("item.release", "POST", "/assign", { member_id: null })
      : press("item.take", "POST", "/assign", { member_id: state.member.id },
        { class: "primary" }),
    give,
    ask("item.snooze", [{ name: "hours", label: t("item.until"), type: "select",
      options: [["1", t("item.hour")], ["4", t("item.hours")], ["24", t("item.tomorrow")],
        ["168", t("item.week")]] }],
    ({ hours }) => change("POST", "/snooze", { until: later(Number(hours)) })),
    ask("item.label", [{ name: "labels", label: t("item.labels"), required: false,
      value: (item.labels || []).join(", "), maxlength: 500 }],
    ({ labels }) => change("PUT", "/labels", {
      labels: labels.split(/[,،]/).map((one) => one.trim()).filter(Boolean),
    })),
    ask("item.escalate", [{ name: "reason", label: t("item.why"), type: "textarea",
      maxlength: 500 }],
    ({ reason }) => change("PATCH", "", { status: "escalated", reason: reason.trim() })),
    closed ? press("item.reopen", "PATCH", "", { status: "open" })
      : [press("item.done", "PATCH", "", { status: "handled" }),
        press("item.aside", "PATCH", "", { status: "ignored" })]));
}

// What is on its way, or may be: read before anything more is sent.
function pending(entry) {
  const unknown = entry.publications.some(
    (p) => p.state === "pending" || p.state === "outcome_unknown");
  const waiting = entry.drafts.some(
    (d) => ["submitted", "approved", "scheduled"].includes(d.draft.state));
  return { unknown, waiting };
}

function draftLines(entry) {
  const open = entry.drafts.filter(
    (d) => !["published", "discarded"].includes(d.draft.state));
  if (!open.length) return null;
  return card(h("h2", null, t("item.drafts")), h("ul", { class: "stack" }, open.map((one) => {
    const last = one.versions[one.versions.length - 1];
    return h("li", { class: "stack" },
      h("div", { class: "row" }, badge(t(`draft.state.${one.draft.state}`)),
        link(`/drafts/${one.draft.id}`, t("item.open_draft"))),
      last && !last.taken ? h("p", { class: "words preview", dir: "auto" }, last.text) : null);
  })));
}

export function conversation({ id }) {
  return loaded(() => request("GET", `/v1/inbox/${id}`), ({ data: entry, etag }, again) => {
    const item = entry.item;
    const { unknown, waiting } = pending(entry);
    const blocked = unknown || waiting;
    return [
      heading(t("page.conversation")),
      card(h("div", { class: "row wrap" }, h("strong", null, person(item)),
        h("span", { class: "muted" }, platform(item.network), " · ", age(item.received_at))),
        h("div", { class: "row wrap" }, status(item.status),
          item.private ? badge(t("inbox.private")) : null,
          (item.labels || []).map((label) => badge(label)), holder(item)),
        item.escalation_reason
          ? h("p", null, t("item.escalated_because"), " ", name(item.escalation_reason)) : null,
        item.snoozed_until
          ? h("p", { class: "muted" }, t("item.back_at"), " ", date(item.snoozed_until)) : null),
      h("ol", { class: "chat", "aria-label": t("page.conversation") },
        entry.messages.map(message)),
      unknown ? h("p", { class: "notice warning", role: "status" }, t("answer.unknown")) : null,
      waiting ? h("p", { class: "notice", role: "status" }, t("item.waiting")) : null,
      draftLines(entry),
      !may("draft.create") ? null : blocked ? null : card(h("h2", null, t("answer.title")), answerForm({
        interactionId: item.interaction_id,
        draft: async (text, language) => (await request(
          "POST", `/v1/mentions/${item.interaction_id}/reply`, { body: { text, language } }))
          .data.draft_id,
        done: again,
      })),
      actions(item, etag, again),
      entry.conversation_id ? goOn(entry.conversation_id, again) : null,
      h("p", null, link("/inbox", t("inbox.back")))];
  });
}
