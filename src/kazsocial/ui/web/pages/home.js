// What waits for me, what is stopped, what is not set up yet, each with a link.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { t } from "../i18n.js";
import { card, heading, loaded, name } from "../parts.js";
import { state } from "../state.js";
import { scopeName } from "./stop.js";

const read = async (path) => (await request("GET", path)).data;

// One part of the page. What this person may not see is left out; what is not
// built says so, without stopping the other parts.
function part(title, reading, draw) {
  const box = card(h("h2", null, title), loaded(async () => {
    try {
      return { data: await reading() };
    } catch (failure) {
      if (failure.status !== 403) throw failure;
      box.remove();
      return { data: null };
    }
  }, ({ data }) => (data === null ? [] : draw(data))));
  return box;
}

const line = (text, path, action) => h("li", null, text, " ", path && link(path, action));

function lines(found, nothing) {
  return found.length ? h("ul", { class: "stack" }, found) : h("p", { class: "muted" }, nothing);
}

export function home() {
  const waiting = part(t("home.waiting"), () => read("/v1/approval-requests?limit=25"), (page) => {
    const count = page.items.length;
    const key = page.next_cursor ? "home.approvals_more" : "home.approvals";
    return lines(count ? [line(t(key, { count }), "/approvals", t("home.open_approvals"))] : [],
      t("home.nothing_waits"));
  });

  const unread = part(t("home.notices"), () => read("/v1/me/notifications?limit=25"), (page) => {
    const count = page.items.filter((i) => !i.read_at).length;
    return lines(count
      ? [line(t("home.unread", { count }), "/me/notifications", t("home.open_notices"))] : [],
    t("home.no_unread"));
  });

  const stopped = part(t("home.stopped"), () => read("/v1/kill-switches"), (found) => lines(
    found.items.map((item) => line(scopeName(item), "/stop-all", t("home.open_stop"))),
    t("home.nothing_stopped")));

  // The person's own first: it needs no right beyond being a member.
  const links = part(t("home.setup_mine"), () => read("/v1/me/channel-links"), (found) => lines(
    found.items.some((i) => i.status === "active") ? [] : [line(t("home.no_chat_link"), "/me/chat-apps", t("home.link_chat"))],
    t("home.all_set")));

  const accounts = part(t("home.setup_accounts"), () => read("/v1/x-accounts"), (found) => lines(
    found.items.some((a) => !a.disconnected_at) ? [] : [line(t("home.no_account"))],
    t("home.all_set")));

  const chats = part(t("home.setup_chats"), () => read("/v1/channels"), (found) => lines(
    found.items.some((c) => c.enabled) ? [] : [line(t("home.no_chat_app"))],
    t("home.all_set")));

  return [heading(t("page.home")),
    h("p", { class: "muted" }, t("home.signed_in_as"), " ",
      name(state.member.display_name || state.member.email)),
    waiting, stopped, unread, links, accounts, chats];
}
