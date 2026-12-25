// Drafts of one account, and one draft: read it, change it, send it or remove it.

import { may } from "../rights.js";
import { request } from "../api.js";
import { h, link } from "../dom.js";
import { has, t } from "../i18n.js";
import {
  badge, button, card, date, dialog, empty, heading, loaded, notice, table,
} from "../parts.js";
import { state } from "../state.js";
import { page } from "./approvals.js";
import { gone, languageOf, send } from "./desk.js";

const STATES = ["drafting", "submitted", "approved", "rejected", "scheduled", "published",
  "discarded"];
const chosen = { account: "", state: "" };

const draftState = (value) => {
  const key = `draft.state.${value}`;
  return badge(has(key) ? t(key) : value, value === "rejected" ? "danger" : "");
};

const action = (value) => (has(`action.${value}`) ? t(`action.${value}`) : value);

function choice(label, value, options, changed) {
  const select = h("select", null, options.map(([key, text]) => h("option", { value: key }, text)));
  select.value = value;
  select.addEventListener("change", () => changed(select.value));
  return h("label", { class: "field" }, h("span", null, label), select);
}

export function drafts() {
  return [heading(t("page.drafts")), loaded(
    async () => (await request("GET", "/v1/x-accounts")).data.items,
    (accounts) => {
      if (!accounts.length) return card(empty(t("thread.no_account")));
      const list = h("div", null);
      if (!accounts.some((a) => a.id === chosen.account)) chosen.account = accounts[0].id;
      const show = () => list.replaceChildren(table({
        caption: t("page.drafts"),
        emptyText: t("drafts.none"),
        load: async (cursor) => (await request("GET",
          `/v1/drafts?account_id=${chosen.account}&limit=25`
          + `${chosen.state ? `&state=${chosen.state}` : ""}${page(cursor)}`)).data,
        columns: [
          { label: t("drafts.what"), cell: (d) => link(`/drafts/${d.id}`, action(d.action)) },
          { label: t("drafts.made"), cell: (d) => date(d.created_at) },
          { label: t("inbox.state"), cell: (d) => draftState(d.state) },
        ],
      }));
      show();
      return [h("div", { class: "filters" },
        accounts.length > 1 ? choice(t("inbox.account"), chosen.account,
          accounts.map((a) => [a.id, a.handle]), (value) => {
            chosen.account = value;
            show();
          }) : null,
        choice(t("inbox.state"), chosen.state,
          [["", t("inbox.all")], ...STATES.map((key) => [key, t(`draft.state.${key}`)])],
          (value) => {
            chosen.state = value;
            show();
          })), card(list)];
    })];
}

export function draft({ id }) {
  return loaded(() => request("GET", `/v1/drafts/${id}`), ({ data, etag }, again) => {
    const found = data.draft;
    const last = data.versions[data.versions.length - 1];
    const editable = ["drafting", "submitted", "approved", "rejected"].includes(found.state)
      && last && !last.taken;
    const edit = () => dialog({
      title: t("approval.edit"),
      body: found.state === "submitted" ? t("approval.edit_body") : null,
      label: t("approval.save"),
      fields: [{ name: "text", label: t("approval.words"), type: "textarea", value: last.text,
        maxlength: 25000 }],
      submit: async ({ text }) => {
        const words = text.trim();
        try {
          await request("PATCH", `/v1/drafts/${id}`, {
            body: { text: words, language: languageOf(words) }, ifMatch: etag,
          });
        } catch (failure) {
          if (failure.status !== 409 && failure.status !== 412 && !failure.unknown) throw failure;
          notice(failure.unknown ? failure.words : t("approval.changed"), "warning");
        }
        again();
      },
    });
    const remove = () => dialog({
      title: t("drafts.remove_title"),
      label: t("drafts.remove"),
      danger: true,
      submit: async () => {
        await request("DELETE", `/v1/drafts/${id}`);
        state.go("/drafts");
      },
    });
    const sendable = found.state === "drafting" && found.in_reply_to && last && !last.taken
      && last.text.trim();
    const answer = () => dialog({
      title: t("drafts.send_title"),
      label: t("answer.send"),
      submit: async () => {
        await send(found.in_reply_to, id);
        again();
      },
    });
    const askable = ["drafting", "rejected"].includes(found.state) && last && !last.taken
      && last.text.trim();
    // Asking again for the same words gives the request that already waits.
    const ask = async () => {
      try {
        await request("POST", `/v1/drafts/${id}/submit`);
        notice(t("drafts.asked"), "good");
      } catch (failure) {
        notice(failure.unknown ? t("drafts.ask_unknown") : failure.words,
          failure.unknown ? "warning" : "danger");
      }
      again();
    };
    return [
      heading(t("page.draft")),
      card(h("div", { class: "row wrap" }, h("h2", null, action(found.action)),
        draftState(found.state)),
      !last ? h("p", { class: "muted" }, t("approval.no_words"))
        : last.taken ? h("p", { class: "muted" }, gone(last.taken))
          : h("p", { class: "words", dir: "auto", lang: last.language || null }, last.text),
      last ? h("p", { class: "muted" },
        last.by_agent ? t("approval.by_agent") : t("approval.by_member"), " · ",
        t("approval.version", { number: last.number })) : null,
      h("div", { class: "row wrap" },
        sendable && may("reply.publish") ? button(t("answer.send"), answer, { class: "primary" }) : null,
        askable && may("approval.request") ? button(t("drafts.ask"), ask) : null,
        editable && may("draft.edit") ? button(t("approval.edit"), edit) : null,
        found.state !== "published" && may("draft.delete") ? button(t("drafts.remove"), remove, { class: "danger" })
          : null)),
      h("p", null, link("/drafts", t("drafts.back")))];
  });
}
