// What happened, what it cost, and how much of it is waiting. Plain figures and
// bars made of elements.

import { request } from "../api.js";
import { h } from "../dom.js";
import { has, language, t } from "../i18n.js";
import { card, date, empty, heading, loaded } from "../parts.js";

let days = 30;

const figure = (value) => new Intl.NumberFormat(language() === "ar" ? "ar-u-nu-latn" : "en",
  { maximumFractionDigits: 2 }).format(value);

const money = (micros, currency) => `${figure(micros / 1e6)} ${currency}`;

function period() {
  const end = new Date();
  const start = new Date(end.getTime() - days * 86400 * 1000);
  return new URLSearchParams({
    start: start.toISOString(), end: end.toISOString(),
    time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
  });
}

// The counts of every workspace added up: totals, per day, per currency, per reason.
function added(items) {
  const total = {};
  const byDay = new Map();
  const costs = new Map();
  const refused = new Map();
  let unknownCalls = 0;
  for (const one of items) {
    total[one.metric] = (total[one.metric] || 0) + one.value;
    if (one.metric === "received" || one.metric === "answered") {
      const day = byDay.get(one.day) || { received: 0, answered: 0 };
      day[one.metric] += one.value;
      byDay.set(one.day, day);
    }
    if (one.metric === "cost_micros") {
      costs.set(one.currency, (costs.get(one.currency) || 0) + one.value);
    }
    if (one.metric === "cost_unknown_calls") unknownCalls += one.value;
    if (one.metric.startsWith("refused.")) {
      const reason = one.metric.slice("refused.".length);
      refused.set(reason, (refused.get(reason) || 0) + one.value);
    }
  }
  return { total, byDay: [...byDay].sort(), costs: [...costs], refused: [...refused], unknownCalls };
}

const stat = (label, value) => h("div", { class: "stat" },
  h("dt", { class: "muted" }, label), h("dd", null, value));

// Rows of a name, a figure and a bar as long as the figure.
function bars(caption, rows) {
  const most = Math.max(1, ...rows.map((row) => row[1]));
  return h("table", { class: "bars", "aria-label": caption }, h("tbody", null,
    rows.map(([label, value, text]) => h("tr", null,
      h("th", { scope: "row" }, label),
      h("td", null, text || figure(value)),
      h("td", { class: "bar" },
        h("progress", { max: most, value, "aria-hidden": "true" }))))));
}

function cost(sums) {
  const known = sums.costs.filter(([currency, micros]) => currency && micros > 0);
  const lines = known.map(([currency, micros]) => h("p", { class: "big" }, money(micros, currency)));
  // A price that is not known is never shown as nothing spent.
  if (sums.unknownCalls) {
    lines.push(h("p", { class: "notice warning" },
      t(known.length ? "numbers.cost_more" : "numbers.cost_unknown",
        { count: figure(sums.unknownCalls) })));
  }
  return card(h("h2", null, t("numbers.cost")),
    lines.length ? lines : h("p", { class: "muted" }, t("numbers.no_calls")));
}

function draw(items) {
  const sums = added(items);
  const { total } = sums;
  const minutes = total.answered ? total.answer_seconds / total.answered / 60 : null;
  return [
    card(h("h2", null, t("numbers.messages")), h("dl", { class: "stats" },
      stat(t("numbers.received"), figure(total.received || 0)),
      stat(t("numbers.answered"), figure(total.answered || 0)),
      stat(t("numbers.waiting"), figure(total.waiting || 0)),
      stat(t("numbers.answer_time"), minutes === null
        ? t("numbers.none") : t("numbers.minutes", { count: figure(minutes) })))),
    sums.byDay.length ? card(h("h2", null, t("numbers.per_day")),
      bars(t("numbers.per_day"), sums.byDay.map(([day, found]) => [
        String(day), found.received,
        t("numbers.day", { received: figure(found.received), answered: figure(found.answered) }),
      ]))) : null,
    sums.refused.length ? card(h("h2", null, t("numbers.refused")),
      bars(t("numbers.refused"), sums.refused.map(([reason, count]) => [
        has(`refused.${reason}`) ? t(`refused.${reason}`) : reason, count]))) : null,
    cost(sums)];
}

function spending(found) {
  if (!found.length) return null;
  return card(h("h2", null, t("numbers.by_model")), h("ul", { class: "stack" },
    found.map((one) => h("li", { class: "row wrap" }, h("bdi", null, one.key),
      h("span", { class: "muted" }, t("numbers.calls", { count: figure(one.calls) })),
      h("span", null, one.unknown_calls >= one.calls
        ? t("numbers.unknown") : money(one.cost_micros, one.currency)),
      one.unknown_calls && one.unknown_calls < one.calls
        ? h("span", { class: "muted" },
          t("numbers.cost_more", { count: figure(one.unknown_calls) })) : null))));
}

export function numbers() {
  const box = h("div", { class: "stack" });
  const show = () => {
    const asked = period();
    box.replaceChildren(
      loaded(async () => (await request("GET", `/v1/analytics?${asked}`)).data.items,
        (items) => (items.length ? draw(items) : card(empty(t("numbers.nothing"))))),
      // Left out for a member who may not see the models.
      loaded(async () => {
        try {
          return (await request("GET",
            `/v1/models/usage?${asked}&group_by=model`, { quiet: true })).data.items;
        } catch (failure) {
          if (failure.status === 403 || failure.status === 501) return [];
          throw failure;
        }
      }, spending));
  };
  const select = h("select", null, [7, 30, 90].map((n) => h("option", { value: n },
    t("numbers.days", { count: n }))));
  select.value = String(days);
  select.addEventListener("change", () => {
    days = Number(select.value);
    show();
  });
  show();
  return [heading(t("page.numbers")),
    h("label", { class: "field" }, h("span", null, t("numbers.period")), select), box];
}
