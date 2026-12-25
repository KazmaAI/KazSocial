// What is remembered about one person: each fact with where it came from, to
// correct, to end or to forget.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { has, t } from "../i18n.js";
import { badge, button, card, date, dialog, empty, heading, loaded, name, notice } from "../parts.js";
import { finder, personAsked } from "./audience.js";

const read = async (path) => (await request("GET", path)).data;
const word = (group, key) => (has(`memory.${group}.${key}`) ? t(`memory.${group}.${key}`) : key);

function source(fact) {
  return h("p", { class: "muted" }, t("memory.from"), " ", word("source", fact.provenance), " · ",
    word("speaker", fact.speaker), " · ", date(fact.recorded_at));
}

function actions(fact, again, hidden) {
  const correct = button(t("memory.correct"), async () => {
    let etag;
    try {
      ({ etag } = await request("GET", `/v1/memory/facts/${fact.id}`));
    } catch (failure) {
      notice(failure.words, "danger");
      return;
    }
    dialog({
      title: t("memory.correct"),
      label: t("memory.correct"),
      fields: [{ name: "value", label: t("memory.value"), value: fact.value, maxlength: 2000 }],
      submit: async ({ value }) => {
        await request("PATCH", `/v1/memory/facts/${fact.id}`, {
          body: { value: value.trim() }, ifMatch: etag,
        });
        again();
      },
    });
  });
  const ask = (key, method, path, danger) => button(t(key), () => dialog({
    title: t(key),
    body: t(`${key}_help`),
    label: t(key),
    danger,
    submit: async () => {
      await request(method, path);
      again();
    },
  }));
  return h("div", { class: "row wrap" }, hidden ? null : correct,
    ask("memory.end", "POST", `/v1/memory/facts/${fact.id}/end`),
    ask("memory.forget", "DELETE", `/v1/memory/facts/${fact.id}`, true));
}

function factCard(fact, again) {
  const current = fact.status === "current";
  // Words from a private message that this member may not read arrive empty.
  const hidden = fact.provenance === "private_message" && !fact.value;
  return card(h("div", { class: "row wrap" }, badge(word("topic", fact.topic)),
    current ? null : badge(word("status", fact.status), "warning")),
  hidden ? h("p", { class: "muted" }, t("memory.from_private"))
    : h("p", { class: "words", dir: "auto" }, fact.value),
  fact.quote ? h("p", { class: "muted", dir: "auto" }, "“", fact.quote, "”") : null,
  source(fact),
  current ? actions(fact, again, hidden) : null);
}

let ended = false;

function facts(person) {
  return loaded(async () => ({
    found: await read(`/v1/audience/${person}`),
    facts: (await read(`/v1/memory/facts?person_id=${person}&include_ended=${ended}`)).items,
  }), ({ found, facts: rows }, again) => {
    const who = found.person;
    const show = h("input", { type: "checkbox" });
    show.checked = ended;
    show.addEventListener("change", () => {
      ended = show.checked;
      again();
    });
    return [
      h("p", null, h("strong", null, name(who.display_name || who.handle)), " · ",
        link(`/audience/${who.id}`, t("memory.profile"))),
      h("label", { class: "check" }, show, h("span", null, t("memory.show_ended"))),
      ...(rows.length ? rows.map((fact) => factCard(fact, again)) : [empty(t("memory.none"))]),
      rows.length ? card(h("p", { class: "muted" }, t("memory.forget_all_help")),
        button(t("memory.forget_all"), () => dialog({
          title: t("memory.forget_all"),
          body: t("memory.forget_all_help"),
          label: t("memory.forget_all"),
          danger: true,
          submit: async () => {
            await request("POST", "/v1/memory/forget-ledger/forget", {
              body: { person_id: person },
            });
            again();
          },
        }), { class: "danger" })) : null];
  });
}

export function memory() {
  const person = personAsked();
  const body = person ? [facts(person), h("p", null, link("/memory", t("memory.another")))]
    : [finder((id) => `/memory?person=${id}`)];
  return [heading(t("page.memory")), h("p", { class: "muted" }, t("memory.about")), ...body];
}
