// Accounts on the networks that are connected through networks/{id}: what is typed,
// the webhook address and word shown once, then renew and disconnect. The server says
// which networks there are and what each asks, so this page names none.

import { request } from "../api.js";
import { h } from "../dom.js";
import { language, t } from "../i18n.js";
import { badge, card, date, form, name, notice, secret } from "../parts.js";
import { act, choice, facts, records, row, section } from "./more.js";

// Only those this page can connect; a network with a page of its own declares no way here.
const usable = (networks) => networks.filter((n) => n.sign_in || n.keys.length);

const titled = (entry) => entry.title[language()] || entry.title.en;

// The platform sends the person back here with a code. It is read once, when the page
// loads, and taken out of the address bar.
const returned = new URLSearchParams(location.pathname === "/network-accounts"
  ? location.search : "");
if (returned.has("code")) history.replaceState(null, "", location.pathname);

const backHere = () => `${location.origin}/network-accounts`;

async function workspaces() {
  const { data } = await request("GET", "/v1/workspaces", { quiet: true });
  return data.items.map((space) => [space.id, space.name]);
}

export function networks() {
  const box = h("div", { class: "stack" });
  const draw = () => box.replaceChildren(
    section(t("net.yours"), "/v1/networks", async (data) => {
      const known = new Map(usable(data.items).map((n) => [n.id, n]));
      const { data: accounts } = await request("GET", "/v1/network-accounts", { quiet: true });
      return [
        records(accounts.items.filter((a) => known.has(a.network)),
          (a) => one(a, known.get(a.network), draw), t("net.none")),
        returned.has("code") ? finish([...known.values()], draw)
          : connect([...known.values()], draw),
      ];
    }));
  draw();
  return box;
}

function one(account, network, reload) {
  const on = account.status === "connected";
  return [
    row(h("h3", null, titled(network), " ",
      name(account.handle || account.display_name || account.external_id)),
    badge(choice("acc.status", account.status), on ? "good" : "warning")),
    facts([[t("net.name"), account.display_name ? name(account.display_name) : ""],
      [t("net.since"), date(account.connected_at)]]),
    row(renew(account, network, reload), act(t("acc.disconnect"), {
      body: t("net.disconnect_body"), danger: true,
      run: () => request("POST", `/v1/network-accounts/${account.id}/disconnect`),
      done: reload,
    })),
  ];
}

function renew(account, network, reload) {
  const signIn = network.sign_in;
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

function connect(known, reload) {
  if (!known.length) return h("p", { class: "muted" }, t("net.nothing"));
  const out = h("div", { class: "stack", id: "net-sign-in" });
  const fields = h("div", { class: "stack" });
  const choose = h("select", { id: "net-network" },
    known.map((n) => h("option", { value: n.id }, titled(n))));
  const show = async () => {
    const network = known.find((n) => n.id === choose.value);
    const typed = network.keys.length > 0;
    let spaces;
    try {
      spaces = await workspaces();
    } catch (failure) {
      fields.replaceChildren(h("p", { class: "muted" }, failure.words));
      return;
    }
    const where = { name: "workspace_id", label: t("more.workspace"), type: "select",
      options: spaces };
    const signIn = async (space) => {
      const { data } = await request("POST", `/v1/networks/${network.id}/accounts/start`,
        { body: { workspace_id: space, redirect_uri: backHere() } });
      signInAddress(data.url);
    };
    fields.replaceChildren(...[
      network.sign_in && h("p", null, t("net.with_sign_in")),
      network.sign_in && form({
        label: t("acc.start"),
        fields: [where],
        submit: ({ workspace_id: space }) => signIn(space),
      }),
      typed && h("p", null, t("net.with_keys")),
      typed && form({
        label: t("net.connect"),
        fields: [where, ...network.keys.map((key) => ({
          name: key.name, label: titled(key), dir: "ltr", maxlength: 4096,
          type: key.secret ? "password" : "text", required: key.required,
        }))],
        submit: async ({ workspace_id: space, ...values }) => {
          const keys = Object.fromEntries(Object.entries(values).filter(([, v]) => v));
          const { data } = await request("POST", `/v1/networks/${network.id}/accounts/keys`,
            { body: { workspace_id: space, keys } });
          out.replaceChildren(webhook(data));
        },
      }),
    ].filter(Boolean));
  };
  choose.addEventListener("change", show);
  show();
  return card(h("h2", null, t("net.add")),
    h("div", { class: "field" }, h("label", { for: "net-network" }, t("net.which")), choose),
    fields, out, h("button", { type: "button", onclick: reload }, t("net.reload")));
}

// Back from a platform's sign-in: say which account it was for, and finish.
function finish(known, reload) {
  const out = h("div", { class: "stack" });
  const box = card(h("h2", null, t("net.finish")), h("p", null, t("net.finish_body")), out);
  const code = returned.get("code");
  const sent = returned.get("state");
  workspaces().then((spaces) => out.append(form({
    label: t("net.finish"),
    fields: [
      { name: "network", label: t("net.which"), type: "select",
        options: known.filter((n) => n.sign_in).map((n) => [n.id, titled(n)]) },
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
