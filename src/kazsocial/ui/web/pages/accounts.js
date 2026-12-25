// The accounts the organisation connected: X here, the other networks in networks.js.

import { may } from "../rights.js";
import { request } from "../api.js";
import { h } from "../dom.js";
import { t } from "../i18n.js";
import { badge, date, form, heading, name, notice, said, secret } from "../parts.js";
import { networks } from "./networks.js";
import { act, choice, facts, offered, records, row, section, shortId } from "./more.js";

export function accounts() {
  return [heading(t("page.accounts")),
    h("p", null, t("acc.intro")),
    section(t("acc.yours"), "/v1/x-accounts", (data, reload) => records(
      data.items, (account) => one(account, reload), t("acc.none"))),
    may("network_account.connect") ? connect() : null,
    networks()];
}

function one(account, reload) {
  const off = Boolean(account.disconnected_at);
  return [
    row(h("h3", null, t("acc.x"), " ", name(account.handle || shortId(account.id))),
      badge(off ? t("acc.disconnected") : choice("acc.status", account.status || "connected"),
        off || account.restriction ? "warning" : "good")),
    facts([
      [t("acc.restriction"), account.restriction ? said(account.restriction, t("acc.x_says")) : ""],
      [t("acc.since"), off ? date(account.disconnected_at) : ""],
      [t("acc.may"), (account.scopes || []).join(" ")],
    ]),
    !off && row(
      offered("POST /v1/x-accounts/{id}/refresh-token") && may("network_account.connect") && act(t("acc.renew"), {
        body: t("acc.renew_body"),
        run: () => request("POST", `/v1/x-accounts/${account.id}/refresh-token`),
        done: reload,
      }),
      may("network_account.connect") && act(t("acc.disconnect"), {
        body: t("acc.disconnect_body"), danger: true,
        run: () => request("POST", `/v1/x-accounts/${account.id}/disconnect`),
        done: reload,
      })),
  ];
}

// The organisation's own developer app, registered before an account can sign in.
function addApp(done) {
  return h("div", { class: "stack" }, h("h3", null, t("acc.add_app")),
    h("p", null, t("acc.add_app_body"), " ",
    h("code", { dir: "ltr" }, `${location.origin}/v1/x-accounts/callback`)), form({
    label: t("acc.add_app"),
    fields: [
      { name: "name", label: t("acc.app_name"), required: true, maxlength: 100 },
      { name: "client_id", label: t("acc.client_id"), required: true, dir: "ltr", maxlength: 200 },
      { name: "client_secret", label: t("acc.client_secret"), type: "password", required: true,
        maxlength: 4096 },
      { name: "plan", label: t("acc.plan"), type: "select",
        options: ["free", "basic", "pro", "pay_per_use", "enterprise"].map((p) => [p, p]) },
    ],
    submit: async (values) => {
      await request("POST", "/v1/x-apps", { body: values });
      notice(t("acc.app_added"), "good");
      done();
    },
  }));
}

// Connecting needs a workspace and a registered X app: shown only when both can be read.
function connect() {
  return section(t("acc.connect"), "/v1/x-apps", async (apps, reload) => {
    const add = offered("POST /v1/x-apps") && addApp(reload);
    let spaces;
    try {
      spaces = (await request("GET", "/v1/workspaces", { quiet: true })).data.items;
    } catch (failure) {
      return h("p", { class: "muted" }, failure.words);
    }
    if (!apps.items.length) return [h("p", { class: "muted" }, t("acc.no_app")), add];
    const out = h("div", { class: "stack" });
    return [h("p", null, t("acc.connect_body")), form({
      label: t("acc.start"),
      fields: [
        { name: "workspace_id", label: t("more.workspace"), type: "select",
          options: spaces.map((space) => [space.id, space.name]) },
        { name: "app_id", label: t("acc.app"), type: "select",
          options: apps.items.map((app) => [app.id, app.name || shortId(app.id)]) },
      ],
      submit: async (values) => {
        const { data } = await request("POST", "/v1/x-accounts/connect", {
          body: { ...values, redirect_uri: `${location.origin}/v1/x-accounts/callback` },
        });
        out.replaceChildren(h("ol", null,
          ["acc.step.copy", "acc.step.open", "acc.step.approve", "acc.step.back"]
            .map((key) => h("li", null, t(key)))),
          secret([data.url]));
      },
    }), out, add];
  });
}
