// Write a new post of one account, or ask the agent to write it. Nothing is sent from here:
// the draft goes on to approval.

import { request } from "../api.js";
import { h } from "../dom.js";
import { language, t } from "../i18n.js";
import { button, card, empty, form, heading, loaded, notice } from "../parts.js";
import { state } from "../state.js";
import { languageOf } from "./desk.js";
import { inZone, zoneOf } from "./when.js";

const chosen = { account: "" };

export function accountChoice(accounts, picked, changed) {
  if (accounts.length < 2) return null;
  const select = h("select", null,
    accounts.map((a) => h("option", { value: a.id }, a.handle || a.id)));
  select.value = picked;
  select.addEventListener("change", () => changed(select.value));
  return h("label", { class: "field" }, h("span", null, t("inbox.account")), select);
}

// Choose a time for a draft and submit it, or move the time of one that waits.
export async function timeDraft(id, at) {
  const { etag } = await request("GET", `/v1/drafts/${id}`);
  await request("POST", `/v1/drafts/${id}/schedule`, { body: { at }, ifMatch: etag });
}

function write(account, zone) {
  const send = async ({ text, at }, pressed) => {
    const words = text.trim();
    // Read before anything is stored, so a wrong time leaves nothing behind.
    const when = at ? inZone(at, zone) : "";
    const { data } = await request("POST", "/v1/drafts", { body: {
      account_id: account, action: "conversations.publish", text: words,
      language: languageOf(words),
    } });
    if (pressed?.name !== "keep") {
      try {
        if (when) await timeDraft(data.id, when);
        else await request("POST", `/v1/drafts/${data.id}/submit`);
        notice(t("drafts.asked"), "good");
      } catch (failure) {
        notice(failure.unknown ? t("drafts.ask_unknown") : failure.words,
          failure.unknown ? "warning" : "danger");
      }
    }
    state.go(`/drafts/${data.id}`);
  };
  return card(h("h2", null, t("compose.write")), form({
    fields: [
      { name: "text", label: t("approval.words"), type: "textarea", maxlength: 25000 },
      { name: "at", label: t("compose.time", { zone }), type: "datetime-local", required: false,
        dir: "ltr", hint: t("compose.time_hint") },
    ],
    label: t("drafts.ask"),
    extra: h("button", { type: "submit", name: "keep" }, t("compose.keep")),
    submit: send,
  }));
}

function ask(account) {
  return card(h("h2", null, t("compose.agent")), h("p", { class: "muted" }, t("compose.agent_body")),
    form({
      fields: [
        { name: "topic", label: t("compose.topic"), type: "textarea", maxlength: 2000 },
        { name: "points", label: t("compose.points"), type: "textarea", required: false,
          maxlength: 2000 },
      ],
      label: t("compose.agent_ask"),
      submit: async ({ topic, points }) => {
        const { data } = await request("POST", "/v1/drafts/from-brief", { body: {
          account_id: account, topic: topic.trim(), language: language(),
          points: points.split("\n").map((line) => line.trim()).filter(Boolean),
        } });
        state.go(`/drafts/${data.id}`);
      },
    }));
}

export function compose() {
  return [heading(t("page.compose")), loaded(
    async () => (await request("GET", "/v1/x-accounts")).data.items,
    (accounts) => {
      if (!accounts.length) return card(empty(t("thread.no_account")));
      const body = h("div", { class: "stack" });
      if (!accounts.some((a) => a.id === chosen.account)) chosen.account = accounts[0].id;
      const show = () => {
        const account = chosen.account;
        body.replaceChildren(loaded(() => zoneOf(account),
          (zone) => [write(account, zone), ask(account)]));
      };
      show();
      return [accountChoice(accounts, chosen.account, (value) => {
        chosen.account = value;
        show();
      }), body];
    })];
}
