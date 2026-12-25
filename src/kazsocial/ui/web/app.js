// The frame around every screen: menu, top bar, moving between screens, the session.

import { may } from "./rights.js";
import { onLostSession, request } from "./api.js";
import { h, link } from "./dom.js";
import { chosen, language, setLanguage, t } from "./i18n.js";
import { stopDialog } from "./pages/stop.js";
import { button, card, failed, heading, notice } from "./parts.js";
import { ROUTES } from "./routes.js";
import { keepOrganisations, state, takeToken } from "./state.js";

const THEME_KEY = "kazsocial.theme";
const root = document.getElementById("app");
// Whether each menu entry answered for this person: asked once a session.
const allowed = new Map();
// Whether this person was taken to the first-use page: once a session, while it is shown.
let welcomed = false;

function match(path) {
  for (const route of ROUTES) {
    if (route.path === path) return { route, params: {} };
    if (!route.path.includes("{id}")) continue;
    const found = new RegExp(`^${route.path.replace("{id}", "([0-9a-fA-F-]{36})")}$`).exec(path);
    if (found) return { route, params: { id: found[1] } };
  }
  return { route: { title: "page.not_found", access: "public", render: notFound }, params: {} };
}

function notFound() {
  return card(heading(t("page.not_found")), h("p", null, t("not_found.body")),
    h("p", null, link("/", t("not_found.home"))));
}

// An entry is shown when its screen is built and this person may open it: its
// first reading answers. A refusal and "not built yet" both leave it out.
function mayOpen(route) {
  if (!route.probe) return Promise.resolve(true);
  if (!allowed.has(route.path)) {
    allowed.set(route.path, request("GET", route.probe, { quiet: true }).then(
      async () => !(route.gone && await route.gone()), () => false));
  }
  return allowed.get(route.path);
}

function menu(current) {
  const list = h("ul", null);
  const node = h("nav", { class: "menu", id: "menu", "aria-label": t("menu.label") }, list);
  const entries = ROUTES.filter((route) => route.menu);
  Promise.all(entries.map(mayOpen)).then((shown) => {
    entries.forEach((route, index) => {
      if (!shown[index]) return;
      // A screen under an entry marks it, unless that screen has an entry of its own.
      const here = route.path === current || (route.path !== "/"
        && current.startsWith(`${route.path}/`) && !entries.some((e) => e.path === current));
      list.append(h("li", null,
        link(route.path, t(route.title), { "aria-current": here ? "page" : null })));
    });
  });
  return node;
}

function topBar(nav) {
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  const other = language() === "ar" ? "en" : "ar";
  const bar = h("header", { class: "top" });
  if (nav) {
    const toggle = button(t("menu.open"), () => {
      toggle.setAttribute("aria-expanded", String(nav.classList.toggle("open")));
    }, { class: "menu-button", "aria-expanded": "false", "aria-controls": "menu" });
    bar.append(toggle);
  }
  bar.append(h("span", { class: "brand" }, t("app.name")));
  if (state.session === "in") {
    if (may("kill_switch.engage")) {
      bar.append(button(t("stop.button"), () => stopDialog(), { class: "danger" }));
    }
  }
  bar.append(
    button(t("language.other"), () => switchLanguage(other),
      { id: "language-button", lang: other }),
    button(dark ? t("theme.light") : t("theme.dark"), () => switchTheme(dark ? "light" : "dark"),
      { id: "theme-button" }));
  if (state.session !== "out") bar.append(button(t("action.sign_out"), signOut));
  return bar;
}

function draw(moved) {
  const path = location.pathname;
  const { route, params } = match(path);
  if (route.access !== "public" && state.session === "out") {
    state.after = path;
    return replace("/sign-in");
  }
  if (route.access === "member" && state.session !== "in") return replace("/organisations");
  state.holding = false;
  const inside = state.session === "in" && route.access === "member";
  const nav = inside ? menu(path) : null;
  const main = h("main", { id: "main", tabindex: "-1" },
    h("div", { class: "stack" }, route.render(params)));
  const skip = h("a", {
    class: "skip", href: "#main",
    onclick: (event) => {
      event.preventDefault();
      main.focus();
    },
  }, t("action.skip"));
  if (state.cameBack) waiting(main, inside, path);
  root.replaceChildren(skip, topBar(nav),
    inside ? h("div", { class: "shell" }, nav, main) : h("div", { class: "signed-out" }, main));
  document.title = `${t(route.title)} · ${t("app.name")}`;
  if (moved) (main.querySelector("h1") || main).focus();
  if (inside && path === "/" && !welcomed) welcome();
  return undefined;
}

// After signing in, an organisation that is not set up yet starts at the first-use page.
async function welcome() {
  welcomed = true;
  const first = ROUTES.find((route) => route.path === "/onboarding");
  if (await mayOpen(first) && location.pathname === "/") replace("/onboarding");
}

// The code of a sign-in that came back is only in this tab's memory: say so until the
// person reaches the accounts screen signed in, where it is used.
function waiting(main, inside, path) {
  if (inside && path === "/network-accounts") {
    state.cameBack = false;
    return;
  }
  main.firstChild.prepend(h("p", { class: "notice warning" },
    t(inside ? "net.waiting" : "net.waiting_sign_in"), " ",
    inside ? link("/network-accounts", t("net.finish")) : ""));
}

function go(path) {
  if (state.holding) {
    notice(t("secret.keep_first"), "warning");
    return;
  }
  history.pushState(null, "", path);
  draw(true);
}

function replace(path) {
  history.replaceState(null, "", path);
  return draw(true);
}

async function switchLanguage(next) {
  if (state.holding) {
    notice(t("secret.keep_first"), "warning");
    return;
  }
  try {
    await setLanguage(next, true);
  } catch (broken) {
    notice(t("error.network"), "danger");
    return;
  }
  draw(false);
  document.getElementById("language-button").focus();
}

function switchTheme(next) {
  document.documentElement.setAttribute("data-theme", next);
  try {
    localStorage.setItem(THEME_KEY, next);
  } catch (refused) {
    // The choice lasts until the page is closed.
  }
  const pressed = document.getElementById("theme-button");
  pressed.textContent = next === "dark" ? t("theme.light") : t("theme.dark");
  pressed.replaceWith(button(pressed.textContent,
    () => switchTheme(next === "dark" ? "light" : "dark"), { id: "theme-button" }));
  document.getElementById("theme-button").focus();
}

async function refreshSession() {
  allowed.clear();
  state.member = null;
  try {
    const { data } = await request("GET", "/v1/me", { quiet: true });
    state.session = "in";
    state.member = data;
    try {
      const rights = await request("GET", "/v1/me/rights", { quiet: true });
      state.rights = new Set(rights.data.items);
    } catch (unread) {
      state.rights = null;
    }
  } catch (failure) {
    state.session = failure.status === 403 ? "choose" : "out";
    if (failure.status !== 401 && failure.status !== 403) throw failure;
  }
}

function forget() {
  state.session = "out";
  state.member = null;
  state.rights = null;
  state.after = "";
  state.challenge = null;
  state.tokens = {};
  state.holding = false;
  welcomed = false;
  allowed.clear();
  keepOrganisations([]);
}

async function signOut() {
  try {
    await request("POST", "/v1/auth/sign-out", { quiet: true });
  } catch (failure) {
    if (failure.status !== 401) {
      notice(failure.words, "danger");
      return;
    }
  }
  forget();
  go("/sign-in");
}

function lost(failure) {
  document.querySelectorAll("dialog").forEach((open) => open.close());
  if (failure.code === "no_session") {
    const after = location.pathname;
    forget();
    state.after = after;
    notice(t("session.ended"), "warning");
    replace("/sign-in");
  } else {
    state.session = "choose";
    replace("/organisations");
  }
}

async function start() {
  try {
    await setLanguage(chosen(), false);
  } catch (broken) {
    // Without the words nothing can be said; the two lines are all there is.
    root.textContent = "KazSocial could not be loaded. Reload the page. / تعذّر التحميل.";
    return;
  }
  Object.assign(state, {
    go, redraw: () => draw(false), signedIn: refreshSession, signOut,
    menuChanged: () => allowed.clear(),
  });
  onLostSession(lost);
  document.body.append(h("div", {
    class: "notices", id: "notices", role: "status", "aria-live": "polite",
  }));
  try {
    await refreshSession();
  } catch (failure) {
    root.replaceChildren(h("main", null, failed(failure, () => location.reload())));
    return;
  }
  draw(false);
}

document.addEventListener("click", (event) => {
  const found = event.target.closest("a[data-link]");
  if (!found || event.button || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  go(found.getAttribute("href"));
});

window.addEventListener("popstate", () => {
  takeToken();
  document.querySelectorAll("dialog").forEach((open) => open.close());
  draw(true);
});

window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (event) => {
  try {
    if (localStorage.getItem(THEME_KEY)) return;
  } catch (refused) {
    // Nothing is kept, so the computer's setting is followed.
  }
  document.documentElement.setAttribute("data-theme", event.matches ? "dark" : "light");
});

takeToken();
start();
