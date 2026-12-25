// The people of the organisation, their roles, invitations, workspaces, settings and API keys.

import { may } from "../rights.js";
import { download, request, save } from "../api.js";
import { h, link } from "../dom.js";
import { language, t } from "../i18n.js";
import { badge, card, date, dialog, form, heading, loaded, name, notice, secret } from "../parts.js";
import {
  act, both, choice, choices, edit, facts, offered, records, removeRead, row, section, shortId,
  words,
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
    listed("org.people", "/v1/members", member, "org.no_members"), ownRoles()];
}

// The rights a role can carry, named by the server in both languages.
async function rights() {
  return (await request("GET", "/v1/permissions")).data.items;
}

// One box for each right, ticked for those held. Returns [node, ticked()].
function ticks(all, held) {
  const boxes = all.map((right) => {
    const input = h("input", { type: "checkbox", id: `right-${right.id}` });
    input.checked = held.includes(right.id);
    return [right.id, input, h("div", { class: "check" }, input,
      h("label", { for: `right-${right.id}` }, both(right.name)))];
  });
  return [h("fieldset", { class: "stack" }, h("legend", null, t("org.rights")),
    boxes.map(([, , node]) => node)),
  () => boxes.filter(([, input]) => input.checked).map(([id]) => id)];
}

// The roles the organisation made itself. The built-in ones cannot be changed.
function ownRoles() {
  return section(t("org.own_roles"), "/v1/roles?limit=200", (data, reload) => {
    const out = h("div", { class: "stack" });
    const own = data.items.filter((role) => !role.builtin);
    return [records(own, (role) => [h("h3", null, name(titleOf(role))),
      row(h("button", { type: "button", onclick: () => roleForm(out, role, reload) },
        t("more.change")),
      act(t("org.delete_role"), {
        body: t("org.delete_role_body"), danger: true,
        run: () => removeRead(`/v1/roles/${role.id}`), done: reload,
      }))], t("org.no_own_roles")),
    h("button", { type: "button", onclick: () => roleForm(out, null, reload) },
      t("org.new_role")), out];
  });
}

// A new role, or one being changed, with the version that was read.
function roleForm(box, role, done) {
  box.replaceChildren(loaded(async () => {
    const found = role ? await request("GET", `/v1/roles/${role.id}`) : null;
    return { all: await rights(), current: found?.data, etag: found?.etag };
  }, ({ all, current, etag }) => {
    const [list, ticked] = ticks(all, current?.permissions || []);
    return h("div", { class: "stack" }, list, form({
      label: t("more.save"),
      fields: [
        ...(current ? [] : [{ name: "key", label: t("org.role_key"), dir: "ltr",
          maxlength: 60 }]),
        { name: "title_en", label: t("org.name_en"), dir: "ltr", maxlength: 100,
          value: current?.title?.en },
        { name: "title_ar", label: t("org.name_ar"), dir: "rtl", maxlength: 100,
          value: current?.title?.ar },
      ],
      submit: async (values) => {
        const body = { ...values, permissions: ticked() };
        if (current) await request("PATCH", `/v1/roles/${current.id}`, { body, ifMatch: etag });
        else await request("POST", "/v1/roles", { body });
        notice(t("more.saved"), "good");
        done();
      },
    }));
  }));
}

function member(m, reload) {
  const roles = h("div", { class: "stack" });
  return [
    row(h("h3", null, name(m.display_name || m.email)),
      badge(choice("org.status", m.status), m.status === "active" ? "good" : "warning")),
    facts([[t("field.email"), name(m.email)], [t("org.joined"), date(m.joined_at)]]),
    row(
      h("button", { type: "button", onclick: () => showRoles(m, roles) }, t("org.roles")),
      m.status === "active" && may("member.manage") && act(t("org.suspend"), {
        body: t("org.suspend_body"), danger: true,
        fields: [{ name: "reason", label: t("org.reason"), maxlength: 1000 }],
        run: (v) => request("POST", `/v1/members/${m.id}/suspend`, { body: v }), done: reload,
      }),
      m.status === "suspended" && may("member.manage") && act(t("org.reactivate"), {
        body: t("org.reactivate_body"),
        run: () => request("POST", `/v1/members/${m.id}/reactivate`), done: reload,
      }),
      m.status !== "removed" && may("member.remove") && act(t("org.remove"), {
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
        may("role.assign") && act(t("org.take_role"), {
          body: t("org.take_role_body"), danger: true,
          run: () => request("DELETE", `/v1/members/${m.id}/roles/${grant.id}`), done: draw,
        })))) : h("p", { class: "muted" }, t("org.no_roles")),
      roles.length ? row(may("role.assign") && act(t("org.give_role"), {
        fields: [{ name: "role_id", label: t("org.role_label"), type: "select",
          options: roles.filter((r) => r.key !== "operator").map((r) => [r.id, titleOf(r)]) }],
        run: (v) => request("POST", `/v1/members/${m.id}/roles`, { body: v }), done: draw,
      })) : null,
    ];
  }));
}

export function invitations() {
  return [heading(t("page.invitations")), h("p", null, t("org.invite_intro")),
    listed("org.sent", "/v1/invitations", invitation, "org.no_invitations",
      may("member.invite") ? invite : null)];
}

function invitation(i, reload) {
  const open = i.status === "pending";
  return [
    row(h("h3", null, name(i.email || t("org.by_link"))),
      badge(choice("org.invite", i.status), open ? "good" : "warning")),
    facts([[t("org.roles"), (i.role_keys || []).map((key) => choice("org.role", key))
      .join(t("more.comma"))], [t("org.expires"), date(i.expires_at)]]),
    open && row(
      offered("POST /v1/invitations/{id}/resend") && may("member.invite") && act(t("org.resend"), {
        body: t("org.resend_body"),
        run: () => request("POST", `/v1/invitations/${i.id}/resend`), done: reload,
      }),
      may("member.invite") && act(t("org.revoke"), {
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
      may("workspace.create") ? addWorkspace : null)];
}

function workspace(w, reload) {
  const active = w.status === "active";
  return [
    row(h("h3", null, both({ en: w.name, ar: w.name_ar })),
      badge(choice("org.space", w.status), active ? "good" : "warning")),
    row(changeWorkspace(w, reload), active
      ? may("workspace.manage") && act(t("org.archive"), {
        body: t("org.archive_body"), danger: true,
        run: () => request("POST", `/v1/workspaces/${w.id}/archive`), done: reload,
      })
      : may("workspace.manage") && act(t("org.restore"), {
        body: t("org.restore_body"),
        run: () => request("POST", `/v1/workspaces/${w.id}/restore`), done: reload,
      })),
  ];
}

function changeWorkspace(w, reload) {
  return may("workspace.manage") && edit(t("more.change"), `/v1/workspaces/${w.id}`, {
    fields: (current) => [
      { name: "name", label: t("org.name_en"), value: current.name, dir: "ltr", maxlength: 200 },
      { name: "name_ar", label: t("org.name_ar"), value: current.name_ar, dir: "rtl",
        required: false, maxlength: 200 },
      { name: "default_locale", label: t("org.language"), type: "select",
        options: current.default_locale === "ar" ? [["ar", "العربية"], ["en", "English"]]
          : [["en", "English"], ["ar", "العربية"]] },
      { name: "timezone", label: t("org.timezone"), value: current.timezone, dir: "ltr",
        maxlength: 64 },
    ],
    body: (values) => values,
    done: reload,
  });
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

// The installation's own settings are listed only when the organisation holds a value.
const INSTALL = /^(runtime|storage)\./;

function fieldOf(setting, value) {
  const label = setting.name[language()] || setting.name.en;
  if (setting.choices?.length) {
    const ordered = [...setting.choices].sort((a, b) => Number(b === value) - Number(a === value));
    return { name: "value", label, type: "select", options: choices("org.choice", ordered) };
  }
  return { name: "value", label, value: value === undefined ? "" : shown(value), maxlength: 2000,
    type: setting.type === "integer" ? "number" : setting.type === "email" ? "email" : "text",
    dir: "ltr" };
}

function settingCard(setting, data, reload) {
  const value = data[setting.id];
  return card(h("h3", null, both(setting.name)), h("p", { class: "muted" }, both(setting.about)),
    h("p", null, value === undefined ? t("org.not_set")
      : name(setting.choices?.length ? choice("org.choice", value) : shown(value))),
    row(edit(t("org.change"), "/v1/settings", {
      fields: (current) => [fieldOf(setting, current[setting.id])],
      body: (values) => ({ [setting.id]: setting.type === "integer"
        ? Number(values.value) : typed(values.value) }),
      done: reload,
    })));
}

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
    section(t("org.second_step"), "/v1/security/mfa-policy", ({ required }) => [
      h("p", null, t(required ? "org.second_step_on" : "org.second_step_off")),
      row(act(t(required ? "org.second_step_stop" : "org.second_step_start"), {
        body: t(required ? "org.second_step_stop_body" : "org.second_step_body"), quiet: true,
        run: async () => {
          const { etag } = await request("GET", "/v1/security/mfa-policy");
          await request("PATCH", "/v1/security/mfa-policy",
            { body: { required: !required }, ifMatch: etag });
        },
        done: draw,
      }))]),
    section(t("org.values"), "/v1/settings/definitions", async ({ items }) => {
      const data = (await request("GET", "/v1/settings")).data;
      return items.filter((s) => !INSTALL.test(s.id) || data[s.id] !== undefined)
        .map((setting) => settingCard(setting, data, draw));
    }));
  draw();
  return [heading(t("page.settings")), h("p", null, t("org.settings_intro")),
    h("p", null, link("/onboarding", t("setup.again"))), box, settingsFile(draw),
    offered("POST /v1/tenant/export") ? everything() : null];
}

// The settings, with no secret among them, out to a file and back.
function settingsFile(done) {
  const chosen = h("input", { type: "file", id: "settings-file", accept: ".json" });
  const out = h("p", { role: "status" });
  const read = async () => {
    const file = chosen.files[0];
    if (!file) throw new Error(t("org.file.none"));
    let found;
    try {
      found = JSON.parse(await file.text());
    } catch (broken) {
      found = null;
    }
    if (!found?.organisation) throw new Error(t("org.file.bad"));
    return found.organisation;
  };
  const take = async () => {
    out.textContent = "";
    try {
      const given = await read();
      // The version of what is being replaced is read now, and sent back with the file.
      const held = (await request("GET", "/v1/settings/export")).data;
      const changed = Object.keys(given).filter(
        (key) => JSON.stringify(given[key]) !== JSON.stringify(held.organisation[key]));
      if (!changed.length) {
        out.textContent = t("org.file.same");
        return;
      }
      dialog({
        title: t("org.file.take"), label: t("org.file.take"),
        body: t("org.file.changes", { names: changed.join(t("more.comma")) }),
        submit: async () => {
          await request("POST", "/v1/settings/import",
            { body: { organisation: given, version: held.version } });
          notice(t("more.saved"), "good");
          done();
        },
      });
    } catch (failure) {
      out.textContent = failure.words || failure.message;
    }
  };
  const give = async () => {
    try {
      const { data } = await request("GET", "/v1/settings/export");
      save(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
        "settings.json");
    } catch (failure) {
      out.textContent = failure.words;
    }
  };
  return card(h("h2", null, t("org.file.title")), h("p", null, t("org.file.body")),
    row(h("button", { type: "button", onclick: give }, t("org.file.give"))),
    h("div", { class: "field" }, h("label", { for: "settings-file" }, t("org.file.choose")),
      chosen),
    row(h("button", { type: "button", onclick: take }, t("org.file.take"))), out);
}

// Everything the organisation holds, as one file.
function everything() {
  const out = h("p", { role: "status" });
  return card(h("h2", null, t("org.all.title")), h("p", null, t("org.all.body")),
    row(h("button", {
      type: "button",
      onclick: () => download("/v1/tenant/export", {}, "organisation.zip").catch((failure) => {
        out.textContent = failure.words;
      }),
    }, t("org.all.give"))), out);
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
