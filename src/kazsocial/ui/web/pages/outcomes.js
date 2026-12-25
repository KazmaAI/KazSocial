// Sends whose outcome nobody knows. A person looks on the platform and says which it was.
// Nothing is offered that would send again, and nothing is sent from here.

import { request } from "../api.js";
import { h } from "../dom.js";
import { t } from "../i18n.js";
import { badge, button, card, date, dialog, empty, heading, loaded, name, notice, said }
  from "../parts.js";
import { choice, facts, row } from "./more.js";

export function outcomes() {
  return [heading(t("page.outcomes")), h("p", null, t("outcomes.intro")), loaded(
    async () => (await request("GET", "/v1/effects?state=unknown")).data,
    (data, again) => (data.items.length
      ? [...data.items.map((item) => one(item, again)),
        data.more ? h("p", { class: "muted" }, t("outcomes.more")) : null]
      : card(empty(t("outcomes.none")))))];
}

// The answer is asked twice: it closes the question for good.
function answer(item, happened, again) {
  dialog({
    title: t(happened ? "outcomes.there" : "outcomes.not_there"),
    body: t(happened ? "outcomes.there_means" : "outcomes.not_there_means"),
    fields: [{ name: "note", label: t("outcomes.note"), type: "textarea", maxlength: 500 }],
    label: t("outcomes.record"),
    submit: async ({ note }) => {
      try {
        await request("POST", `/v1/effects/${item.id}/resolve`, { body: { happened, note } });
      } catch (failure) {
        if (failure.status !== 409 && !failure.unknown) throw failure;
        notice(failure.words, "warning");
        again();
        return;
      }
      notice(t("outcomes.recorded"), "good");
      again();
    },
  });
}

function one(item, again) {
  return card(
    h("h2", null, item.account ? name(item.account) : t("outcomes.no_account")),
    h("p", null, badge(t("outcomes.unknown"), "warning")),
    facts([
      [t("outcomes.where"), item.network ? name(item.network) : ""],
      [t("outcomes.what"), choice("outcomes.kind", item.kind)],
      [t("outcomes.when"), date(item.sent_at)],
      [t("outcomes.checked"), t("outcomes.checks", { count: item.checks })],
      [t("outcomes.ended"), item.checking_ended ? date(item.checking_ended) : ""],
      [t("outcomes.detail"), item.detail ? name(item.detail) : ""],
    ]),
    item.text === null ? h("p", { class: "muted" }, t("outcomes.no_words"))
      : said(item.text, t("outcomes.sent_words")),
    item.can_settle
      ? [h("p", null, t("outcomes.look")),
        row(button(t("outcomes.there"), () => answer(item, true, again)),
          button(t("outcomes.not_there"), () => answer(item, false, again)))]
      : h("p", { class: "notice warning" }, t("outcomes.still_asking")));
}
