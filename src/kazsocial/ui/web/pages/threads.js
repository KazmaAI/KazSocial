// Private conversations of one account: the list, and one exchange with its answer box.

import { request } from "../api.js";
import { h } from "../dom.js";
import { has, t } from "../i18n.js";
import {
  badge, button, card, date, empty, heading, loaded, name, notice,
} from "../parts.js";
import { page } from "./approvals.js";
import { age, answerForm, message, platform } from "./desk.js";

// The name a person's screen knows a conversation by, so it need not go into the address.
export const known = new Map();

const who = (thread) => name(thread.person_name || thread.person_handle || t("inbox.someone"));

const unread = (thread) => !thread.read_at
  || new Date(thread.read_at) < new Date(thread.last_activity_at);

const threadState = (value) => {
  const key = `thread.${value}`;
  return badge(has(key) ? t(key) : value, value === "blocked" ? "danger" : "");
};

function open(box, thread, back) {
  thread.read_at = thread.last_activity_at;
  const path = `/v1/dm-conversations/${thread.id}`;
  box.replaceChildren(loaded(async () => (await request("GET", `${path}/events?limit=50`)).data,
    (found, again) => {
      // The newest comes first; the screen reads oldest first.
      const messages = [...found.items].reverse();
      const newest = found.items.find((one) => one.inbound && !one.taken);
      return [
        h("p", null, button(t("thread.back"), back)),
        card(h("h2", { tabindex: "-1" }, who(thread)),
          h("p", { class: "muted" }, platform(thread.network), " · ",
            t("thread.started"), " ", date(thread.started_at)),
          found.next_cursor ? h("p", { class: "muted" }, t("thread.older")) : null,
          h("ol", { class: "chat", "aria-label": t("thread.title") }, messages.map(message))),
        thread.status === "blocked" || !newest ? null
          : card(h("h2", null, t("answer.title")), answerForm({
            interactionId: newest.id,
            draft: async (text, language) => (await request("POST", "/v1/drafts", {
              body: { conversation_id: thread.id, text, language },
            })).data.id,
            done: again,
          })),
        thread.status === "open" ? h("p", null, button(t("thread.archive"), async () => {
          try {
            await request("POST", `${path}/close`);
            back();
          } catch (failure) {
            notice(failure.words, "danger");
          }
        })) : null];
    }));
}

export function privateList(accounts) {
  if (!accounts.length) return card(heading(t("inbox.conversations")), empty(t("thread.no_account")));
  const box = h("div", { class: "stack" });
  let account = accounts[0].id;
  const cursors = [""];
  const show = () => {
    const select = h("select", null, accounts.map((a) => h("option", { value: a.id }, a.handle)));
    select.value = account;
    select.addEventListener("change", () => {
      account = select.value;
      cursors.length = 1;
      show();
    });
    box.replaceChildren(
      accounts.length > 1
        ? h("label", { class: "field" }, h("span", null, t("inbox.account")), select) : "",
      loaded(async () => (await request("GET",
        `/v1/dm-conversations?account_id=${account}&limit=25${page(cursors[cursors.length - 1])}`,
      )).data, (found) => [
        found.items.length ? h("ul", { class: "rows" }, found.items.map((thread) => h("li", null,
          h("button", { type: "button", class: "row-card",
            onclick: () => open(box, thread, show) },
          h("span", { class: "row" }, h("strong", null, who(thread)),
            h("span", { class: "muted" }, platform(thread.network), " · ",
              age(thread.last_activity_at))),
          h("span", { class: "row" }, threadState(thread.status),
            unread(thread) ? badge(t("thread.unread"), "warning") : null)))))
          : empty(t("thread.none")),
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
  // A link from a person's screen names one conversation.
  const asked = new URLSearchParams(location.search).get("thread") || "";
  if (/^[0-9a-fA-F-]{36}$/.test(asked)) {
    box.replaceChildren(loaded(
      async () => (await request("GET", `/v1/dm-conversations/${asked}`)).data,
      (thread) => {
        thread.person_name = known.get(thread.id);
        const inner = h("div", { class: "stack" });
        open(inner, thread, () => {
          history.replaceState(null, "", location.pathname);
          account = thread.account_id || account;
          show();
        });
        return inner;
      }));
    return box;
  }
  show();
  return box;
}
