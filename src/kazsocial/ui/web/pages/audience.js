// The people an account knows: found by name or handle, and one person.
// Nothing here scores or guesses about anybody.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { has, t } from "../i18n.js";
import { badge, button, card, date, empty, heading, loaded, name } from "../parts.js";
import { message, platform } from "./desk.js";
import { known } from "./threads.js";

const read = async (path) => (await request("GET", path)).data;
const UUID = /^[0-9a-fA-F-]{36}$/;

// Kept while the tab is open, so that coming back shows the same list.
const chosen = { account: "", query: "" };

const called = (person) => name(person.display_name || person.handle);

function row(person, target) {
  return h("li", null, h("a", { href: target(person.id), "data-link": true, class: "row-card" },
    h("span", { class: "row" }, h("strong", null, called(person)),
      h("span", { class: "muted" }, platform(person.network), " · ",
        h("bdi", { dir: "ltr" }, `@${person.handle}`))),
    h("span", { class: "row" }, h("span", { class: "muted" }, t("audience.last_seen"), " ",
      date(person.last_seen)),
    person.blocked_us ? badge(t("audience.blocked_us"), "warning") : null,
    person.restricted ? badge(t("audience.restricted"), "warning") : null)));
}

// The search every screen about people starts from. target(id) is where a row leads.
export function finder(target) {
  return loaded(() => read("/v1/x-accounts"), ({ items: accounts }) => {
    if (!accounts.length) return empty(t("audience.no_account"));
    if (!accounts.some((a) => a.id === chosen.account)) chosen.account = accounts[0].id;
    const cursors = [""];
    const list = h("div", { class: "stack" });
    const show = () => {
      const asked = new URLSearchParams({ account_id: chosen.account, limit: "25" });
      if (chosen.query) asked.set("q", chosen.query);
      if (cursors[cursors.length - 1]) asked.set("cursor", cursors[cursors.length - 1]);
      list.replaceChildren(loaded(() => read(`/v1/audience?${asked}`), (found) => [
        found.items.length
          ? h("ul", { class: "rows", "aria-label": t("page.audience") },
            found.items.map((person) => row(person, target)))
          : empty(t("audience.none")),
        h("div", { class: "row" },
          cursors.length > 1 && button(t("action.previous"), () => {
            cursors.pop();
            show();
          }),
          found.next_cursor && button(t("action.next"), () => {
            cursors.push(found.next_cursor);
            show();
          }))]));
    };
    const again = () => {
      cursors.length = 1;
      show();
    };
    const account = h("select", null,
      accounts.map((a) => h("option", { value: a.id }, a.handle)));
    account.value = chosen.account;
    account.addEventListener("change", () => {
      chosen.account = account.value;
      again();
    });
    const query = h("input", { type: "search", dir: "auto", maxlength: 100, value: chosen.query });
    query.addEventListener("change", () => {
      chosen.query = query.value.trim();
      again();
    });
    show();
    return [h("div", { class: "filters" },
      h("label", { class: "field" }, h("span", null, t("inbox.account")), account),
      h("label", { class: "field" }, h("span", null, t("audience.search")), query)), list];
  });
}

export function audience() {
  return [heading(t("page.audience")), h("p", { class: "muted" }, t("audience.about")),
    finder((id) => `/audience/${id}`)];
}

function consent(found) {
  if (!found) return null;
  return card(h("h2", null, t("audience.consent")), h("ul", { class: "stack" },
    Object.entries(found).map(([purpose, given]) => h("li", { class: "row wrap" },
      h("span", null, has(`consent.${purpose}`) ? t(`consent.${purpose}`) : purpose),
      badge(t(given ? "consent.given" : "consent.not_given"), given ? "good" : null)))));
}

function privately(conversations, who) {
  if (conversations === null) return null;
  return card(h("h2", null, t("inbox.conversations")), conversations.length
    ? [h("p", { class: "muted" }, t("audience.private_note")),
      h("ul", { class: "stack" }, conversations.map((one) => h("li", { class: "row wrap" },
        date(one.last_activity_at),
        link(`/inbox?thread=${one.id}`, t("audience.open_thread"),
          { onclick: () => known.set(one.id, who) }))))]
    : empty(t("audience.no_private")));
}

export function person({ id }) {
  return loaded(() => read(`/v1/audience/${id}`), (found) => {
    const who = found.person;
    return [
      heading(t("page.person")),
      card(h("div", { class: "row wrap" }, h("strong", null, called(who)),
        h("span", { class: "muted" }, platform(who.network), " · ",
          h("bdi", { dir: "ltr" }, `@${who.handle}`))),
      h("p", { class: "muted" }, t("audience.first_seen"), " ", date(found.first_seen), " · ",
        t("audience.last_seen"), " ", date(who.last_seen)),
      h("div", { class: "row wrap" },
        found.opted_out ? badge(t("audience.opted_out"), "warning") : null,
        who.blocked_us ? badge(t("audience.blocked_us"), "warning") : null,
        who.restricted ? badge(t("audience.restricted"), "warning") : null),
      h("p", null, link(`/memory?person=${who.id}`, t("audience.remembered"),
        { class: "button" }))),
      consent(found.consent),
      found.messages === null ? null : card(h("h2", null, t("audience.messages")),
        found.messages.length
          ? h("ol", { class: "chat", "aria-label": t("audience.messages") },
            found.messages.map(message))
          : empty(t("audience.no_messages"))),
      privately(found.conversations, who.display_name || who.handle),
      h("p", null, link("/audience", t("audience.back")))];
  });
}

export const personAsked = () => {
  const id = new URLSearchParams(location.search).get("person") || "";
  return UUID.test(id) ? id : "";
};
