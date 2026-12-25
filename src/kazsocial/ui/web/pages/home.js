// What waits comes first, one press away. A card with nothing to say is not shown.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { t } from "../i18n.js";
import { card, heading, loaded, name } from "../parts.js";
import { ROUTES } from "../routes.js";
import { state } from "../state.js";
import { scopeName } from "./stop.js";

// Nothing for a part this person may not see or that is not built; any other
// failure is said once at the foot.
async function read(path, failures) {
  try {
    return (await request("GET", path, { quiet: true })).data;
  } catch (failure) {
    if (failure.status !== 403 && failure.status !== 501) failures.push(failure);
    return null;
  }
}

const counted = (key, found) => t(found.next_cursor ? `${key}_more` : key,
  { count: found.items.length });

const built = (path) => ROUTES.some((route) => route.path === path);

const line = (text, path, action) => h("li", { class: "row wrap" }, h("span", null, text),
  path && built(path) ? link(path, action, { class: "button" }) : null);

const section = (title, lines, kind) => (lines.length
  ? card(h("h2", null, title), h("ul", { class: kind ? `stack ${kind}` : "stack" }, lines)) : null);

// Unread notices may sit behind read ones, so later pages are read too, to a bound.
const NOTICE_PAGES = 10;

async function allNotices(get) {
  let found = await get("/v1/me/notifications?limit=200");
  for (let page = 1; found && found.next_cursor && page < NOTICE_PAGES; page += 1) {
    const next = await get(
      `/v1/me/notifications?limit=200&cursor=${encodeURIComponent(found.next_cursor)}`);
    if (!next) break;
    found = { items: found.items.concat(next.items), next_cursor: next.next_cursor };
  }
  return found;
}

async function parts() {
  const failures = [];
  const get = (path) => read(path, failures);
  const [approvals, waiting, stopped, alerts, notices, chats, accounts, apps, unknown] = await Promise.all([
    get("/v1/approval-requests?limit=25"),
    get("/v1/inbox?limit=25&state=open,assigned,escalated"),
    get("/v1/kill-switches"),
    get("/v1/alerts"),
    allNotices(get),
    get("/v1/me/channel-links"),
    get("/v1/x-accounts"),
    get("/v1/channels"),
    get("/v1/effects?state=unknown"),
  ]);

  const mine = [];
  if (approvals && approvals.items.length) {
    mine.push(line(counted("home.approvals", approvals), "/approvals", t("home.open_approvals")));
  }
  if (waiting && waiting.items.length) {
    mine.push(line(counted("home.messages", waiting), "/inbox", t("home.open_inbox")));
  }

  if (unknown && unknown.items.length) {
    mine.push(line(t("home.outcomes", { count: unknown.items.length }), "/operations/outcomes",
      t("home.open_outcomes")));
  }

  const wrong = (alerts ? alerts.items : []).length
    ? [line(t("home.alerts", { count: alerts.items.length }), "/operations/alerts",
      t("home.open_alerts"))] : [];

  const halted = (stopped ? stopped.items : []).map(
    (item) => line(scopeName(item), "/stop-all", t("home.open_stop")));

  const unread = notices ? notices.items.filter((i) => !i.read_at).length : 0;

  const missing = [];
  if (state.member.second_step === false) {
    missing.push(line(t("home.no_second"), "/me/security", t("home.set_second")));
  }
  if (chats && !chats.items.length) {
    missing.push(line(t("home.no_chat_link"), "/me/chat-apps", t("home.link_chat")));
  }
  if (accounts && !accounts.items.some((a) => !a.disconnected_at)) {
    missing.push(line(t("home.no_account"), "/network-accounts", t("home.connect")));
  }
  if (apps && !apps.items.some((c) => c.enabled)) {
    missing.push(line(t("home.no_chat_app"), "/channels", t("home.connect")));
  }

  return [
    section(t("home.waiting"), mine),
    mine.length || failures.length ? null : h("p", { class: "muted" }, t("home.nothing_waits")),
    section(t("home.stopped"), halted),
    section(t("home.wrong"), wrong),
    unread ? section(t("home.notices"), [line(
      t(notices.next_cursor ? "home.unread_more" : "home.unread", { count: unread }),
      "/me/notifications", t("home.open_notices"))]) : null,
    section(t("home.setup"), missing),
    failures.length ? h("p", { class: "notice danger", role: "alert" }, failures[0].words) : null,
  ];
}

export function home() {
  return [heading(t("page.home")),
    h("p", { class: "muted" }, t("home.signed_in_as"), " ",
      name(state.member.display_name || state.member.email)),
    loaded(parts, (found) => found)];
}
