// The people of the organisation, their roles, invitations, workspaces, settings and API keys.

import { request } from "../api.js";
import { h } from "../dom.js";
import { language, t } from "../i18n.js";
import { badge, card, date, form, heading, loaded, name, notice, secret } from "../parts.js";
import {
  act, both, choice, choices, edit, facts, offered, records, row, section, shortId, words,
} from "./more.js";

const ROLES = ["owner", "admin", "drafter", "reviewer", "publisher", "analyst", "auditor",
  "viewer", "privacy_officer", "security_officer", "crisis_manager"];

// One list that reads itself again after a change.
function listed(title, path, draw, emptyText, add) {
  const box = h("div", { class: "stack" });
  const redraw = () => box.replaceChildren(section(t(title), path, async (data) => [
    records(data.items, (item) => draw(item, redraw), t(emptyText)),
    add ? await add(redraw) : null]));
  redraw();
  return box;
}

async function allRoles() {
  try {
    return (await request("GET", "/v1/roles?limit=200", { quiet: true })).data.items;
  } catch (failure) {
    return [];
  }
}

const titleOf = (role) => role.title?.[language()] || role.title?.en || role.key;

export function members() {
  return [heading(t("page.members")), h("p", null, t("org.members_intro")),
    listed("org.people", "/v1/members", member, "org.no_members")];
}

function member(m, reload) {
  const roles = h("div", { class: "stack" });
  return [
    row(h("h3", null, name(m.display_name || m.email)),
      badge(choice("org.status", m.status), m.status === "active" ? "good" : "warning")),
    facts([[t("field.email"), name(m.email)], [t("org.joined"), date(m.joined_at)]]),
    row(
      h("button", { type: "button", onclick: () => showRoles(m, roles) }, t("org.roles")),
      m.status === "active" && act(t("org.suspend"), {
        body: t("org.suspend_body"), danger: true,
        fields: [{ name: "reason", label: t("org.reason"), maxlength: 1000 }],
        run: (v) => request("POST", `/v1/members/${m.id}/suspend`, { body: v }), done: reload,
      }),
      m.status === "suspended" && act(t("org.reactivate"), {
        body: t("org.reactivate_body"),
        run: () => request("POST", `/v1/members/${m.id}/reactivate`), done: reload,
      }),
      m.status !== "removed" && act(t("org.remove"), {
        body: t("org.remove_body"), danger: true,
        run: () => request("POST", `/v1/members/${m.id}/offboard`, { body: {} }), done: reload,
      })),
    roles,
  ];
}

function showRoles(m, box) {
  const draw = () => showRoles(m, box);
  box.replaceChildren(loaded(async () => ({
    grants: (await request("GET", `/v1/members/${m.id}/roles`)).data.items,
    roles: await allRoles(),
  }), ({ grants, roles }) => {
    const called = (id) => {
      const found = roles.find((r) => r.id === id);
      return found ? titleOf(found) : shortId(id);
    };
    return [
      grants.length ? h("ul", null, grants.map((grant) => h("li", { class: "row" },
        name(called(grant.role_id)),
        act(t("org.take_role"), {
          body: t("org.take_role_body"), danger: true,
          run: () => request("DELETE", `/v1/members/${m.id}/roles/${grant.id}`), done: draw,
        })))) : h("p", { class: "muted" }, t("org.no_roles")),
      roles.length ? row(act(t("org.give_role"), {
        fields: [{ name: "role_id", label: t("org.role_label"), type: "select",
          options: roles.filter((r) => r.key !== "operator").map((r) => [r.id, titleOf(r)]) }],
        run: (v) => request("POST", `/v1/members/${m.id}/roles`, { body: v }), done: draw,
      })) : null,
    ];
  }));
}

export function invitations() {
  return [heading(t("page.invitations")), h("p", null, t("org.invite_intro")),
    listed("org.sent", "/v1/invitations", invitation, "org.no_invitations", invite)];
}

function invitation(i, reload) {
  const open = i.status === "pending";
  return [
    row(h("h3", null, name(i.email || t("org.by_link"))),
      badge(choice("org.invite", i.status), open ? "good" : "warning")),
    facts([[t("org.roles"), (i.role_keys || []).map((key) => choice("org.role", key))
      .join(t("more.comma"))], [t("org.expires"), date(i.expires_at)]]),
    open && row(
      offered("POST /v1/invitations/{id}/resend") && act(t("org.resend"), {
        body: t("org.resend_body"),
        run: () => request("POST", `/v1/invitations/${i.id}/resend`), done: reload,
      }),
      act(t("org.revoke"), {
        body: t("org.revoke_body"), danger: true,
        run: () => request("DELETE", `/v1/invitations/${i.id}`), done: reload,
      })),
  ];
}

async function invite(done) {
  const own = (await allRoles()).filter((r) => r.key !== "operator")
    .map((r) => [r.key, titleOf(r)]);
  const options = own.length ? own : choices("org.role", ROLES);
  // The smallest role is offered first.
  options.sort((a, b) => Number(b[0] === "viewer") - Number(a[0] === "viewer"));
  return card(h("h3", null, t("org.invite_one")), form({
    label: t("org.send"),
    fields: [
      { name: "email", label: t("field.email"), type: "email", maxlength: 320 },
      { name: "role", label: t("org.role_label"), type: "select", options },
      { name: "locale", label: t("org.in_language"), type: "select",
        options: language() === "ar" ? [["ar", "العربية"], ["en", "English"]]
          : [["en", "English"], ["ar", "العربية"]] },
      { name: "message", label: t("org.message"), type: "textarea", required: false,
        maxlength: 1000 },
    ],
    submit: async ({ role, ...values }) => {
      await request("POST", "/v1/invitations", { body: { ...values, role_keys: [role] } });
      notice(t("org.sent_done"), "good");
      done();
    },
  }));
}

export function workspaces() {
  return [heading(t("page.workspaces")), h("p", null, t("org.workspaces_intro")),
    listed("org.workspaces", "/v1/workspaces?archived=true", workspace, "org.no_workspaces",
      addWorkspace)];
}

function workspace(w, reload) {
  const active = w.status === "active";
  return [
    row(h("h3", null, both({ en: w.name, ar: w.name_ar })),
      badge(choice("org.space", w.status), active ? "good" : "warning")),
    row(active
      ? act(t("org.archive"), {
        body: t("org.archive_body"), danger: true,
        run: () => request("POST", `/v1/workspaces/${w.id}/archive`), done: reload,
      })
      : act(t("org.restore"), {
        body: t("org.restore_body"),
        run: () => request("POST", `/v1/workspaces/${w.id}/restore`), done: reload,
      })),
  ];
}

function addWorkspace(done) {
  return card(h("h3", null, t("org.new_workspace")), form({
    label: t("org.new_workspace"),
    fields: [{ name: "name", label: t("org.name_en"), dir: "ltr", maxlength: 200 },
      { name: "name_ar", label: t("org.name_ar"), dir: "rtl", required: false, maxlength: 200 }],
    submit: async (values) => {
      await request("POST", "/v1/workspaces", { body: values });
      notice(t("more.saved"), "good");
      done();
    },
  }));
}

// A setting's value as typed: a number, yes or no, or a list stays what it was.
function typed(text) {
  try {
    return JSON.parse(text);
  } catch (plain) {
    return text;
  }
}

const shown = (value) => (typeof value === "string" ? value : JSON.stringify(value));

export function settings() {
  const box = h("div", { class: "stack" });
  const draw = () => box.replaceChildren(
    section(t("org.profile"), "/v1/tenant", (tenant) => [
      facts([[t("org.name_en"), name(tenant.name)],
        [t("org.name_ar"), tenant.name_ar ? name(tenant.name_ar) : ""]]),
      row(edit(t("org.change"), "/v1/tenant", {
        fields: (current) => [
          { name: "name", label: t("org.name_en"), value: current.name, dir: "ltr",
            maxlength: 200 },
          { name: "name_ar", label: t("org.name_ar"), value: current.name_ar, dir: "rtl",
            maxlength: 200 }],
        body: (values) => values,
        done: draw,
      }))]),
    section(t("org.values"), "/v1/settings", (data) => {
      const keys = Object.keys(data).sort();
      if (!keys.length) return h("p", { class: "muted" }, t("org.no_settings"));
      return keys.map((key) => card(
        facts([[key, name(shown(data[key]))]]),
        row(edit(t("org.change"), "/v1/settings", {
          fields: (current) => [{ name: "value", label: key, value: shown(current[key]),
            maxlength: 2000 }],
          body: (values) => ({ [key]: typed(values.value) }),
          done: draw,
        }))));
    }));
  draw();
  return [heading(t("page.settings")), h("p", null, t("org.settings_intro")), box];
}

export function apiKeys() {
  const out = h("div", { class: "stack" });
  // A new key is shown once; only its first characters are kept.
  const shownOnce = (data) => out.replaceChildren(secret([data.secret]));
  return [heading(t("page.api_keys")), h("p", null, t("org.keys_intro")), out,
    listed("org.keys", "/v1/api-keys", (k, reload) => [
      h("h3", null, name(k.name)),
      facts([[t("org.begins"), name(k.prefix)], [t("org.may"), name((k.scopes || []).join(" "))],
        [t("org.used"), date(k.last_used_at)], [t("org.expires"), date(k.expires_at)]]),
      row(act(t("org.rotate"), {
        body: t("org.rotate_body"), quiet: true,
        run: async () => shownOnce((await request("POST", `/v1/api-keys/${k.id}/rotate`,
          { body: {} })).data),
        done: reload,
      }),
      act(t("org.delete_key"), {
        body: t("org.delete_key_body"), danger: true,
        run: () => request("DELETE", `/v1/api-keys/${k.id}`), done: reload,
      })),
    ], "org.no_keys", (done) => card(h("h3", null, t("org.new_key")), form({
      label: t("org.new_key"),
      fields: [{ name: "name", label: t("org.key_name"), maxlength: 100 },
        { name: "scopes", label: t("org.may"), hint: t("org.may_hint"), dir: "ltr",
          maxlength: 1000 }],
      submit: async (values) => {
        const { data } = await request("POST", "/v1/api-keys",
          { body: { name: values.name, scopes: words(values.scopes) } });
        done();
        shownOnce(data);
      },
    })))];
}
