// Approved answers: what the agent may quote. A draft waits here until a person approves it.

import { may } from "../rights.js";
import { request } from "../api.js";
import { h } from "../dom.js";
import { language, t } from "../i18n.js";
import { card, heading, table } from "../parts.js";
import { act, choice } from "./more.js";
import { page } from "./approvals.js";

export function answers() {
  const box = h("div", { class: "stack" });
  const draw = () => box.replaceChildren(table({
    caption: t("answers.title"),
    emptyText: t("answers.none"),
    load: async (cursor) => (await request(
      "GET", `/v1/knowledge/approved-answers?limit=25${page(cursor)}`)).data,
    columns: [
      { label: t("answers.question"), cell: (a) => h("p", { dir: "auto" }, a.questions.join("\n")) },
      { label: t("answers.answer"), cell: (a) => [
        h("p", { dir: "auto" }, a.answer[language()] || a.answer.en),
        h("p", { dir: "auto", class: "muted" }, a.answer[language() === "ar" ? "en" : "ar"])] },
      { label: t("answers.state"), cell: (a) => choice("answers.state_of", a.state) },
      { label: t("answers.do"), cell: (a) => h("div", { class: "row" },
        a.state === "draft" && may("knowledge.approve") ? act(t("answers.approve"), {
          body: t("answers.approve_body"),
          run: () => request("POST", `/v1/knowledge/approved-answers/${a.id}/approve`),
          done: draw,
        }) : null,
        a.state === "retired" || !may("knowledge.manage") ? null : act(t("answers.withdraw"), {
          body: t("answers.withdraw_body"), danger: true,
          run: () => request("DELETE", `/v1/knowledge/approved-answers/${a.id}`),
          done: draw,
        })) },
    ],
  }));
  draw();
  return card(heading(t("answers.title")), h("p", null, t("answers.intro")), box);
}
