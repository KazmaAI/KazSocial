// What one account published: what was sent, what is not known, and deleting a post.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { has, t } from "../i18n.js";
import { badge, button, card, dialog, empty, heading, loaded, notice, table } from "../parts.js";
import { page } from "./approvals.js";
import { accountChoice } from "./compose.js";
import { dateIn, zoneOf } from "./when.js";

const chosen = { account: "" };
const KINDS = { pending: "", published: "good", failed: "danger", outcome_unknown: "warning",
  deleted: "" };

const stateBadge = (value) => badge(
  has(`publication.state.${value}`) ? t(`publication.state.${value}`) : value, KINDS[value]);

// Deleting cannot be undone, so it is asked first. It is sent once.
export function remove(id, again) {
  dialog({
    title: t("published.delete_title"),
    body: t("published.delete_body"),
    label: t("published.delete"),
    danger: true,
    submit: async () => {
      try {
        const { etag } = await request("GET", `/v1/publications/${id}`);
        const { data } = await request("POST", `/v1/publications/${id}/delete-on-x`,
          { ifMatch: etag });
        if (data.outcome === "done") notice(t("published.deleted"), "good");
        else if (data.outcome === "waits") notice(t("published.waits"), "warning");
        else if (data.outcome === "refused") notice(data.detail || t("published.refused"), "danger");
        else notice(t("published.unknown"), "warning");
      } catch (failure) {
        if (!failure.unknown) throw failure;
        notice(t("published.unknown"), "warning");
      }
      again();
    },
  });
}

// A page of publications of one account, in the states asked for.
export function sentTable(account, states, zone, caption, none, again) {
  return table({
    caption,
    emptyText: none,
    load: async (cursor) => (await request("GET",
      `/v1/publications?account_id=${account}&limit=25`
      + `${states ? `&state=${states}` : ""}${page(cursor)}`)).data,
    columns: [
      { label: t("approval.words"), cell: (p) => (p.text
        ? h("p", { class: "words preview", dir: "auto", lang: p.language || null }, p.text)
        : h("span", { class: "muted" }, t("published.no_words"))) },
      { label: t("drafts.made"), cell: (p) => dateIn(p.created_at, zone) },
      { label: t("inbox.state"), cell: (p) => stateBadge(p.state) },
      { label: t("published.do"), cell: (p) => [
        p.draft_id ? link(`/drafts/${p.draft_id}`, t("published.open")) : null,
        p.state === "published"
          ? button(t("published.delete"), () => remove(p.id, again), { class: "danger" })
          : null] },
    ],
  });
}

export function published() {
  return [heading(t("page.published")), loaded(
    async () => (await request("GET", "/v1/x-accounts")).data.items,
    (accounts) => {
      if (!accounts.length) return card(empty(t("thread.no_account")));
      const body = h("div", { class: "stack" });
      if (!accounts.some((a) => a.id === chosen.account)) chosen.account = accounts[0].id;
      const show = () => {
        const account = chosen.account;
        body.replaceChildren(loaded(() => zoneOf(account), (zone) => card(
          sentTable(account, "", zone, t("page.published"), t("published.none"), show))));
      };
      show();
      return [accountChoice(accounts, chosen.account, (value) => {
        chosen.account = value;
        show();
      }), body];
    })];
}
