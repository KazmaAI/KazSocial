// The person's own account: profile, sign-in security, chat app links, notices.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { has, t } from "../i18n.js";
import { qr } from "../qr.js";
import {
  badge, button, card, date, dialog, form, heading, loaded, name, notice, secret, table,
} from "../parts.js";
import { state } from "../state.js";
import { page } from "./approvals.js";
import { newPasswordFields, twice } from "./auth.js";

const CHAT_APPS = ["telegram", "discord", "slack", "whatsapp", "teams", "matrix"];

const chatName = (kind) => (has(`chat.${kind}`) ? t(`chat.${kind}`) : kind);

function sections(current) {
  const all = [["/me", "account.profile"], ["/me/security", "account.security"],
    ["/me/chat-apps", "account.chat_apps"], ["/me/notifications", "account.notices"]];
  return h("nav", { "aria-label": t("page.account"), class: "row" }, all.map(([path, key]) => link(
    path, t(key),
    { class: path === current ? "button primary" : "button",
      "aria-current": path === current ? "page" : null })));
}

export function profile() {
  return [heading(t("account.profile")), sections("/me"),
    card(loaded(async () => request("GET", "/v1/me"), ({ data: me, etag }, again) => [
      h("dl", { class: "stack" },
        h("div", null, h("dt", { class: "muted" }, t("field.email")), h("dd", null, name(me.email))),
        me.joined_at
          ? h("div", null, h("dt", { class: "muted" }, t("account.joined")),
            h("dd", null, date(me.joined_at))) : null),
      editProfile(me, etag, again)]))];
}

function editProfile(me, etag, again) {
  return form({
    label: t("account.save"),
    fields: [
      { name: "display_name", label: t("account.name"), value: me.display_name, maxlength: 200 },
      { name: "locale", label: t("account.locale"), type: "select", value: me.locale,
        options: [["en", "English"], ["ar", "العربية"]] },
    ],
    submit: async (values) => {
      try {
        await request("PATCH", "/v1/me", {
          body: { display_name: values.display_name.trim(), locale: values.locale }, ifMatch: etag,
        });
      } catch (failure) {
        if (failure.status !== 412) throw failure;
        notice(t("approval.changed"), "warning");
        again();
        return;
      }
      notice(t("account.saved"), "good");
      await state.signedIn();
      again();
    },
  });
}

function password() {
  return card(h("h2", null, t("account.password")),
    h("p", null, t("account.password_body")), form({
      label: t("account.change_password"),
      fields: [{ name: "current", label: t("account.current"), type: "password",
        autocomplete: "current-password", maxlength: 1024 }, ...newPasswordFields()],
      submit: async (values) => {
        const fresh = twice(values);
        await request("POST", "/v1/me/password", { body: { current: values.current, new: fresh } });
        notice(t("reset.done"), "good");
        // A new password ends every session, this one too.
        await state.signedIn();
        state.go("/sign-in");
      },
    }));
}

function recoveryCodes(box) {
  dialog({
    title: t("account.codes_title"),
    body: t("account.codes_body"),
    label: t("account.make_codes"),
    submit: async () => {
      const { data } = await request("POST", "/v1/me/recovery-codes");
      box.replaceChildren(secret(data.codes));
    },
  });
}

// The address an authenticator app reads; its secret is also given alone, to type by hand.
function setupKey(uri) {
  try {
    return new URL(uri).searchParams.get("secret") || "";
  } catch (broken) {
    return "";
  }
}

// Which of the two is offered follows whether the second step is on now.
function secondStep() {
  const on = Boolean(state.member && state.member.second_step);
  const shown = h("div", { class: "stack" });
  const confirm = () => form({
    label: t("account.confirm_code"),
    fields: [{ name: "code", label: t("field.code"), autocomplete: "one-time-code",
      maxlength: 10, dir: "ltr" }],
    submit: async ({ code }) => {
      await request("POST", "/v1/me/totp/confirm", { body: { code: code.trim() } });
      shown.replaceChildren(h("p", { class: "notice good", role: "status" }, t("account.step_on")),
        h("div", { class: "row" },
          button(t("account.make_codes"), () => recoveryCodes(shown), { class: "primary" })));
      await state.signedIn();
    },
  });
  const start = button(t("account.add_app"), async () => {
    start.disabled = true;
    try {
      const { data } = await request("POST", "/v1/me/totp");
      const uri = data.provisioning_uri;
      const key = setupKey(uri);
      shown.replaceChildren(h("p", null, t("account.add_body")),
        qr(uri, t("account.qr_label")),
        secret(key ? [key, uri] : [uri],
          () => shown.replaceChildren(confirm())));
    } catch (failure) {
      notice(failure.words, "danger");
      start.disabled = false;
    }
  });
  return card(h("h2", null, t("account.second_step")), h("p", null, t("account.second_body")),
    h("p", null, badge(on ? t("account.on") : t("account.off"), on ? "good" : "warning")),
    h("div", { class: "row wrap" }, on
      ? [button(t("account.make_codes"), () => recoveryCodes(shown)),
        button(t("account.remove_app"), removeStep, { class: "danger" })]
      : start),
    shown);
}

function removeStep() {
  dialog({
    title: t("account.remove_app"),
    body: t("account.remove_body"),
    label: t("account.remove_app"),
    danger: true,
    fields: [
      { name: "password", label: t("account.current"), type: "password",
        autocomplete: "current-password", maxlength: 1024 },
      { name: "code", label: t("field.code"), autocomplete: "one-time-code", maxlength: 10,
        dir: "ltr" },
    ],
    submit: async ({ password, code }) => {
      await request("DELETE", "/v1/me/totp", { body: { password, code: code.trim() } });
      notice(t("account.removed"), "good");
      await state.signedIn();
      state.redraw();
    },
  });
}

function sessions() {
  const box = card(h("h2", null, t("account.sessions")));
  const list = () => loaded(async () => (await request("GET", "/v1/me/sessions")).data.items,
    (items) => [h("ul", { class: "stack" }, items.map((item) => h("li", { class: "card stack" },
      h("p", null, name(item.user_agent || t("account.unknown_device")), " ",
        item.current ? badge(t("account.this_device"), "good") : null),
      h("p", { class: "muted" }, t("account.last_seen"), " ", date(item.last_seen_at), " · ",
        name(item.ip)),
      item.current ? null : h("div", { class: "row" }, button(t("account.end"), () => dialog({
        title: t("account.end_title"),
        label: t("account.end"),
        danger: true,
        submit: async () => {
          await request("DELETE", `/v1/me/sessions/${item.id}`);
          state.redraw();
        },
      })))))),
    items.length > 1 ? h("div", { class: "row" }, button(t("account.end_others"), () => dialog({
      title: t("account.end_others"),
      body: t("account.end_others_body"),
      label: t("account.end_others"),
      danger: true,
      submit: async () => {
        await request("POST", "/v1/me/sessions/revoke-all");
        state.redraw();
      },
    }))) : null]);
  box.append(list());
  return box;
}

export function security() {
  return [heading(t("account.security")), sections("/me/security"), password(), secondStep(),
    sessions()];
}

export function chatApps() {
  const code = h("div", { class: "stack" });
  return [heading(t("account.chat_apps")), sections("/me/chat-apps"),
    card(h("h2", null, t("account.linked")), loaded(
      async () => (await request("GET", "/v1/me/channel-links")).data.items,
      (items) => {
        const active = items.filter((i) => i.status === "active");
        if (!active.length) return h("p", { class: "muted" }, t("account.no_links"));
        return h("ul", { class: "stack" }, active.map((item) => h("li", { class: "row" },
          h("span", null, chatName(item.kind), " · ", name(item.chat_user_id), " ",
            date(item.linked_at)),
          button(t("account.unlink"), () => dialog({
            title: t("account.unlink_title"),
            label: t("account.unlink"),
            danger: true,
            submit: async () => {
              await request("DELETE", `/v1/me/channel-links/${item.id}`);
              state.redraw();
            },
          })))));
      })),
    card(h("h2", null, t("account.link_new")), h("p", null, t("account.link_body")), form({
      label: t("account.get_code"),
      fields: [{ name: "kind", label: t("account.which_app"), type: "select",
        options: CHAT_APPS.map((kind) => [kind, chatName(kind)]) }],
      submit: async ({ kind }) => {
        const { data } = await request("POST", "/v1/me/channel-links/code", { body: { kind } });
        code.replaceChildren(h("p", null, t("account.send_code", { app: chatName(kind) })),
          secret([data.code], () => state.redraw()),
          h("p", { class: "muted" }, t("account.code_until"), " ", date(data.expires_at)));
      },
    }), code)];
}

async function markRead(send) {
  try {
    await send();
    state.redraw();
  } catch (failure) {
    notice(failure.words, "danger");
  }
}

export function notifications() {
  return [heading(t("account.notices")), sections("/me/notifications"), card(
    h("div", { class: "row" }, button(t("account.read_all"),
      () => markRead(() => request("POST", "/v1/me/notifications/read-all")))),
    table({
      caption: t("account.notices"),
      emptyText: t("account.no_notices"),
      load: async (cursor) => (await request(
        "GET", `/v1/me/notifications?limit=25${page(cursor)}`)).data,
      columns: [
        { label: t("account.notice"), cell: (i) => h("div", { class: "stack" },
          h("strong", { dir: "auto" }, i.message.title),
          h("span", { class: "words", dir: "auto" }, i.message.body),
          // An address is shown to be read, never pressed.
          i.message.link ? h("code", { dir: "ltr" }, i.message.link) : null) },
        { label: t("account.when"), cell: (i) => date(i.created_at) },
        { label: t("account.state"), cell: (i) => (i.read_at
          ? badge(t("account.was_read"))
          : button(t("account.mark_read"), () => markRead(
            () => request("POST", `/v1/me/notifications/${i.id}/read`)))) },
      ],
    }))];
}
