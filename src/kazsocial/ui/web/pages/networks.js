// Accounts on every network but X, through the one set of routes under networks/{id}:
// what is typed, the webhook address and word shown once, then renew and disconnect.
// The server lists the accounts but not yet the networks: KINDS says what each asks.

import { request } from "../api.js";
import { h } from "../dom.js";
import { has, t } from "../i18n.js";
import { badge, card, date, form, name, notice, secret } from "../parts.js";
import { act, choice, facts, records, row, section } from "./more.js";

// A network with keys is connected by typing them; the others by their own sign-in page.
const KINDS = {
  whatsapp: {
    keys: [
      { name: "external_id" },
      { name: "messaging_account_id" },
      { name: "access_token", secret: true },
      { name: "app_secret", secret: true },
    ],
  },
  instagram: { keys: null },
  messenger: { keys: null },
};

// The platform sends the person back here with a code. It is read once, when the page
// loads, and taken out of the address bar.
const returned = new URLSearchParams(location.pathname === "/network-accounts"
  ? location.search : "");
if (returned.has("code")) history.replaceState(null, "", location.pathname);

const backHere = () => `${location.origin}/network-accounts`;

const called = (network) => (has(`net.${network}`) ? t(`net.${network}`) : network);

async function workspaces() {
  const { data } = await request("GET", "/v1/workspaces", { quiet: true });
  return data.items.map((space) => [space.id, space.name]);
}

export function networks() {
  const box = h("div", { class: "stack" });
  const draw = () => box.replaceChildren(
    section(t("net.yours"), "/v1/network-accounts", (data) => records(
      data.items.filter((a) => a.network !== "x"), (a) => one(a, draw), t("net.none"))),
    returned.has("code") ? finish(draw) : connect(draw));
  draw();
  return box;
}

function one(account, reload) {
  const on = account.status === "connected";
  return [
    row(h("h3", null, called(account.network), " ",
      name(account.handle || account.display_name || account.external_id)),
    badge(choice("acc.status", account.status), on ? "good" : "warning")),
    facts([[t("net.name"), account.display_name ? name(account.display_name) : ""],
      [t("net.since"), date(account.connected_at)]]),
    row(renew(account, reload), act(t("acc.disconnect"), {
      body: t("net.disconnect_body"), danger: true,
      run: () => request("POST", `/v1/network-accounts/${account.id}/disconnect`),
      done: reload,
    })),
  ];
}

function renew(account, reload) {
  const signIn = KINDS[account.network] && !KINDS[account.network].keys;
  return act(t("net.renew"), {
    body: t(signIn ? "net.renew_sign_in" : "net.renew_token"),
    fields: signIn ? [] : [{ name: "token", label: t("net.key.access_token"), type: "password",
      dir: "ltr", maxlength: 4096 }],
    quiet: true,
    run: async (values) => {
      const { data } = await request("POST", `/v1/network-accounts/${account.id}/renew`, {
        body: signIn ? { redirect_uri: backHere() } : { token: values.token },
      });
      if (data?.url) notice(t("net.open_below"), "warning");
      else notice(t("more.done"), "good");
      if (data?.url) signInAddress(data.url);
    },
    done: signIn ? null : reload,
  });
}

// The platform's sign-in address is shown as text, to copy: links lead to this site only.
function signInAddress(url) {
  document.getElementById("net-sign-in").replaceChildren(
    h("ol", null, ["acc.step.copy", "acc.step.open", "acc.step.approve", "net.step.back"]
      .map((key) => h("li", null, t(key)))),
    secret([url]));
}

// Shown once: what to give the platform so that messages arrive here.
function webhook(data) {
  if (!data.webhook_address) return h("p", { class: "notice good" }, t("net.connected"));
  return h("div", { class: "stack" }, h("p", null, t("net.connected")),
    h("ol", null, ["net.hook.open", "net.hook.address", "net.hook.word", "net.hook.subscribe"]
      .map((key) => h("li", null, t(key)))),
    secret([data.webhook_address, data.verify_word].filter(Boolean)));
}

function connect(reload) {
  const out = h("div", { class: "stack", id: "net-sign-in" });
  const fields = h("div", { class: "stack" });
  const choose = h("select", { id: "net-network" },
    Object.keys(KINDS).map((id) => h("option", { value: id }, called(id))));
  const show = async () => {
    const network = choose.value;
    const { keys } = KINDS[network];
    let spaces;
    try {
      spaces = await workspaces();
    } catch (failure) {
      fields.replaceChildren(h("p", { class: "muted" }, failure.words));
      return;
    }
    fields.replaceChildren(h("p", null, t(keys ? "net.with_keys" : "net.with_sign_in")),
      form({
        label: t(keys ? "net.connect" : "acc.start"),
        fields: [
          { name: "workspace_id", label: t("more.workspace"), type: "select", options: spaces },
          ...(keys || []).map((key) => ({
            name: key.name, label: t(`net.key.${key.name}`), dir: "ltr", maxlength: 4096,
            type: key.secret ? "password" : "text",
          })),
        ],
        submit: async ({ workspace_id: space, ...typed }) => {
          if (keys) {
            const { data } = await request("POST", `/v1/networks/${network}/accounts/keys`,
              { body: { workspace_id: space, keys: typed } });
            out.replaceChildren(webhook(data));
            return;
          }
          const { data } = await request("POST", `/v1/networks/${network}/accounts/start`,
            { body: { workspace_id: space, redirect_uri: backHere() } });
          signInAddress(data.url);
        },
      }));
  };
  choose.addEventListener("change", show);
  show();
  return card(h("h2", null, t("net.add")),
    h("div", { class: "field" }, h("label", { for: "net-network" }, t("net.which")), choose),
    fields, out, h("button", { type: "button", onclick: reload }, t("net.reload")));
}

// Back from a platform's sign-in: say which account it was for, and finish.
function finish(reload) {
  const out = h("div", { class: "stack" });
  const box = card(h("h2", null, t("net.finish")), h("p", null, t("net.finish_body")), out);
  const code = returned.get("code");
  const sent = returned.get("state");
  workspaces().then((spaces) => out.append(form({
    label: t("net.finish"),
    fields: [
      { name: "network", label: t("net.which"), type: "select",
        options: Object.keys(KINDS).filter((id) => !KINDS[id].keys).map((id) => [id, called(id)]) },
      { name: "workspace_id", label: t("more.workspace"), type: "select", options: spaces },
    ],
    submit: async ({ network, workspace_id: space }) => {
      const { data } = await request("POST", `/v1/networks/${network}/accounts/finish`,
        { body: { state: sent, code, workspace_id: space } });
      returned.delete("code");
      box.replaceChildren(webhook(data), h("button", { type: "button", onclick: reload },
        t("net.reload")));
    },
  })), (failure) => out.append(h("p", { class: "muted" }, failure.words)));
  return box;
}
