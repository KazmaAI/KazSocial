// What people sent that waits for the team.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { has, t } from "../i18n.js";
import { badge, card, date, heading, loaded, table } from "../parts.js";
import { page } from "./approvals.js";

function status(value) {
  const key = `inbox.status.${value}`;
  return badge(has(key) ? t(key) : value, value === "escalated" ? "danger" : "");
}

export function inbox() {
  return card(heading(t("page.inbox")), table({
    caption: t("page.inbox"),
    emptyText: t("inbox.none"),
    load: async (cursor) => (await request("GET", `/v1/inbox?limit=25${page(cursor)}`)).data,
    columns: [
      { label: t("inbox.received"), cell: (i) => link(`/inbox/${i.id}`, date(i.received_at)) },
      { label: t("inbox.state"), cell: (i) => status(i.status) },
    ],
  }));
}

export function conversation({ id }) {
  return loaded(async () => (await request("GET", `/v1/inbox/${id}`)).data, (item) => [
    heading(t("page.conversation")),
    card(h("p", null, t("inbox.received"), " ", date(item.received_at)),
      h("div", null, status(item.status)),
      // No route gives the exchange itself yet.
      h("p", { class: "notice" }, t("inbox.exchange_unavailable"))),
    h("p", null, link("/inbox", t("inbox.back"))),
  ]);
}
