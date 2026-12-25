// Is the installation well, and what asks for attention.

import { request } from "../api.js";
import { h } from "../dom.js";
import { has, language, t } from "../i18n.js";
import { badge, button, card, date, empty, heading, loaded, notice } from "../parts.js";

const HEALTH = { ok: "good", degraded: "warning", failing: "danger" };

export function health() {
  return [heading(t("page.health")), loaded(
    async () => (await request("GET", "/v1/health/checks")).data.items,
    (checks, again) => [card(h("ul", { class: "stack" }, checks.map((one) => h("li",
      { class: "row wrap" },
      badge(t(`health.${has(`health.${one.status}`) ? one.status : "failing"}`),
        HEALTH[one.status]),
      h("strong", null, has(`check.${one.id}`) ? t(`check.${one.id}`) : one.id),
      h("span", { dir: "auto" }, one.message[language()] || one.message.en))))),
    h("p", null, button(t("health.again"), again))])];
}

function firing(one, again) {
  const known = has(`alert.${one.alert_id}.title`);
  const act = (send, done) => async () => {
    try {
      await send(encodeURIComponent(one.alert_id), { body: { fingerprint: one.fingerprint } });
      notice(done, "good");
    } catch (failure) {
      notice(failure.words, "danger");
    }
    again();
  };
  const see = (id, sent) => request("POST", `/v1/alerts/${id}/acknowledge`, sent);
  const close = (id, sent) => request("POST", `/v1/alerts/${id}/resolve`, sent);
  return h("li", { class: "card stack" },
    h("h2", { dir: "auto" }, known ? t(`alert.${one.alert_id}.title`)
      : (one.title && (one.title[language()] || one.title.en)) || one.alert_id),
    known ? h("p", null, t(`alert.${one.alert_id}.advice`)) : null,
    h("p", { class: "muted" }, t("alerts.since"), " ", date(one.fired_at)),
    one.acknowledged_by ? h("p", null, badge(t("alerts.seen"))) : null,
    h("div", { class: "row wrap" },
      one.acknowledged_by ? null
        : button(t("alerts.see"), act(see, t("alerts.seen"))),
      button(t("alerts.close"), act(close, t("alerts.closed")))));
}

export function alerts() {
  return [heading(t("page.alerts")), loaded(
    async () => (await request("GET", "/v1/alerts")).data.items,
    (items, again) => (items.length
      ? h("ul", { class: "stack" }, items.map((one) => firing(one, again)))
      : card(empty(t("alerts.none")))))];
}
