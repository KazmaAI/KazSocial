// One account's calendar: what waits to go out and when, what is not known, and what was sent.
// Times are in the workspace's zone.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { has, t } from "../i18n.js";
import {
  badge, button, card, dialog, empty, heading, loaded, notice,
} from "../parts.js";
import { page } from "./approvals.js";
import { accountChoice, timeDraft } from "./compose.js";
import { sentTable } from "./published.js";
import { dateIn, inZone, localIn } from "./when.js";

const chosen = { account: "" };

function choose(item, zone, again) {
  dialog({
    title: t("calendar.time_title"),
    label: t("calendar.time_save"),
    fields: [{ name: "at", label: t("compose.time", { zone }), type: "datetime-local", dir: "ltr",
      value: item.send_at ? localIn(item.send_at, zone) : "" }],
    submit: async ({ at }) => {
      await timeDraft(item.draft_id, inZone(at, zone));
      again();
    },
  });
}

async function takeBack(id, again) {
  try {
    const { etag } = await request("GET", `/v1/drafts/${id}`);
    await request("POST", `/v1/drafts/${id}/unschedule`, { ifMatch: etag });
    notice(t("calendar.taken_back"), "good");
  } catch (failure) {
    notice(failure.unknown ? t("error.unknown_outcome") : failure.words,
      failure.unknown ? "warning" : "danger");
  }
  again();
}

function row(item, zone, again) {
  const waits = item.state === "submitted";
  return h("li", { class: "row-card" },
    h("div", { class: "row wrap" },
      item.send_at ? h("strong", null, dateIn(item.send_at, zone))
        : h("span", { class: "muted" }, t("calendar.no_time")),
      badge(has(`draft.state.${item.state}`) ? t(`draft.state.${item.state}`) : item.state,
        waits ? "warning" : "good")),
    h("p", { class: "words preview", dir: "auto", lang: item.language || null }, item.text),
    h("div", { class: "row wrap" },
      link(`/drafts/${item.draft_id}`, t("published.open")),
      waits ? button(item.send_at ? t("calendar.move") : t("calendar.choose"),
        () => choose(item, zone, again)) : null,
      waits && item.send_at
        ? button(t("calendar.take_back"), () => takeBack(item.draft_id, again)) : null));
}

// Those with a time first, the soonest at the top.
const soonest = (a, b) => (a.send_at ? Date.parse(a.send_at) : Infinity)
  - (b.send_at ? Date.parse(b.send_at) : Infinity) || 0;

function month(account, again) {
  const cursors = [""];
  const box = h("div", { class: "stack" });
  const show = () => box.replaceChildren(loaded(async () => (await request("GET",
    `/v1/schedules/calendar?account_id=${account}&limit=25${page(cursors.at(-1))}`)).data,
  (data) => {
    const zone = data.timezone;
    return [
      h("p", { class: "muted" }, t("calendar.zone", { zone })),
      card(h("h2", null, t("calendar.waiting")),
        data.items.length
          ? h("ul", { class: "rows" },
            [...data.items].sort(soonest).map((item) => row(item, zone, again)))
          : empty(t("calendar.none")),
        h("div", { class: "row" },
          cursors.length > 1 && button(t("action.previous"), () => {
            cursors.pop();
            show();
          }),
          data.next_cursor && button(t("action.next"), () => {
            cursors.push(data.next_cursor);
            show();
          }))),
      card(h("h2", null, t("calendar.unknown")),
        h("p", { class: "muted" }, t("calendar.unknown_body")),
        sentTable(account, "outcome_unknown", zone, t("calendar.unknown"),
          t("calendar.unknown_none"), again)),
      card(h("h2", null, t("calendar.sent")),
        sentTable(account, "published", zone, t("calendar.sent"), t("published.none"), again)),
    ];
  }));
  show();
  return box;
}

export function calendar() {
  return [heading(t("page.calendar")), loaded(
    async () => (await request("GET", "/v1/x-accounts")).data.items,
    (accounts) => {
      if (!accounts.length) return card(empty(t("thread.no_account")));
      const body = h("div", { class: "stack" });
      if (!accounts.some((a) => a.id === chosen.account)) chosen.account = accounts[0].id;
      const show = () => body.replaceChildren(month(chosen.account, show));
      show();
      return [accountChoice(accounts, chosen.account, (value) => {
        chosen.account = value;
        show();
      }), body];
    })];
}
