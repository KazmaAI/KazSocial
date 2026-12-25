// Stopping everything: always one press and one confirmation away. And what is stopped now.

import { may } from "../rights.js";
import { request } from "../api.js";
import { h } from "../dom.js";
import { has, t } from "../i18n.js";
import { button, card, date, dialog, empty, heading, loaded, notice } from "../parts.js";
import { state } from "../state.js";

export function stopDialog() {
  dialog({
    title: t("stop.title"),
    body: t("stop.body"),
    danger: true,
    label: t("stop.confirm"),
    fields: [
      { name: "reason", label: t("stop.reason"), type: "textarea", maxlength: 500 },
      { name: "sure", label: t("stop.sure"), type: "checkbox" },
    ],
    submit: async ({ reason }) => {
      await request("POST", "/v1/kill-switches/engage", { body: { reason: reason.trim() } });
      notice(t("stop.done"), "warning");
      state.redraw();
    },
  });
}

export function scopeName(item) {
  const key = `stop.scope.${item.scope}`;
  return has(key) ? t(key) : item.scope;
}

function release(item) {
  dialog({
    title: t("stop.release_title"),
    body: t("stop.release_body"),
    label: t("stop.release"),
    fields: [{ name: "reason", label: t("stop.release_reason"), type: "textarea",
      maxlength: 500 }],
    submit: async ({ reason }) => {
      await request("POST", `/v1/kill-switches/${item.id}/release`, {
        body: { reason: reason.trim() },
      });
      notice(t("stop.released"), "good");
      state.redraw();
    },
  });
}

export function stopPage() {
  return card(heading(t("page.stop")), loaded(
    async () => (await request("GET", "/v1/kill-switches")).data.items,
    (items) => {
      if (!items.length) return empty(t("stop.nothing"));
      return h("ul", { class: "stack" }, items.map((item) => h("li", { class: "card stack" },
        h("h2", null, scopeName(item)),
        h("p", { class: "muted" }, t("stop.since"), " ", date(item.at)),
        h("p", { class: "words", dir: "auto" }, item.reason),
        may("kill_switch.release")
          ? h("div", { class: "row" }, button(t("stop.release"), () => release(item))) : null)));
    }),
  may("kill_switch.engage")
    ? h("div", { class: "row" }, button(t("stop.everything"), stopDialog, { class: "danger" })) : null);
}
