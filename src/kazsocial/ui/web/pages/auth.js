// Signing in, a forgotten password, an invitation, and choosing the organisation.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { language, t } from "../i18n.js";
import { button, card, form, heading, loaded, notice } from "../parts.js";
import { keepOrganisations, organisations, state } from "../state.js";

const INVITATION = "/accept-invitation";
const RESET = "/reset-password";

async function entered(data) {
  keepOrganisations(data.organisations);
  state.challenge = null;
  await state.signedIn();
  const after = state.after;
  state.after = "";
  if (state.tokens[INVITATION]) state.go(INVITATION);
  else if (state.session === "in") state.go(after && !after.startsWith("/sign-in") ? after : "/");
  else state.go("/organisations");
}

export function signIn() {
  return card(heading(t("page.sign_in")), form({
    label: t("action.sign_in"),
    fields: [
      { name: "email", label: t("field.email"), type: "email", autocomplete: "username",
        maxlength: 320 },
      { name: "password", label: t("field.password"), type: "password",
        autocomplete: "current-password", maxlength: 1024 },
    ],
    submit: async (body) => {
      const { data } = await request("POST", "/v1/auth/password", { body, quiet: true });
      if (data.outcome === "needs_second_factor") {
        state.challenge = { id: data.challenge_id, factors: data.factors };
        state.go("/sign-in/two-step");
        return;
      }
      await entered(data);
    },
  }), h("p", null, link("/sign-in/forgot", t("sign_in.forgot"))),
    h("p", null, link("/sign-up", t("sign_in.first"))));
}

export function twoStep() {
  if (!state.challenge) {
    return card(heading(t("page.two_step")), h("p", null, t("two_step.start_again")),
      h("p", null, link("/sign-in", t("action.sign_in"))));
  }
  const box = card();
  const show = (factor) => {
    const recovery = factor === "recovery_code";
    box.replaceChildren(heading(t("page.two_step")),
      h("p", null, recovery ? t("two_step.recovery_body") : t("two_step.body")),
      form({
        label: t("action.sign_in"),
        fields: [{
          name: "response", maxlength: 100, dir: "ltr",
          label: recovery ? t("field.recovery_code") : t("field.code"),
          autocomplete: recovery ? "off" : "one-time-code",
        }],
        submit: async ({ response }) => {
          try {
            const { data } = await request("POST", "/v1/auth/second-factor", {
              quiet: true,
              body: { challenge_id: state.challenge.id, factor, response: response.trim() },
            });
            await entered(data);
          } catch (failure) {
            // A step takes one answer: the person starts again with the password.
            state.challenge = null;
            notice(failure.status === 401 ? t("two_step.wrong") : failure.words, "danger");
            state.go("/sign-in");
          }
        },
      }),
      button(recovery ? t("two_step.use_app") : t("two_step.use_recovery"),
        () => show(recovery ? "totp" : "recovery_code"), { class: "plain" }));
  };
  show("totp");
  return box;
}

export function forgot() {
  const box = card();
  box.append(heading(t("page.forgot")), h("p", null, t("forgot.body")), form({
    label: t("forgot.send"),
    fields: [{ name: "email", label: t("field.email"), type: "email", autocomplete: "username",
      maxlength: 320 }],
    submit: async (body) => {
      await request("POST", "/v1/auth/password/forgot", { body, quiet: true });
      box.replaceChildren(heading(t("page.forgot")),
        h("p", { role: "status" }, t("forgot.sent")),
        h("p", null, link("/sign-in", t("action.sign_in"))));
    },
  }), h("p", null, link("/sign-in", t("action.back"))));
  return box;
}

// A new password typed twice.
export function twice(values) {
  if (values.password !== values.again) throw new Error(t("password.differ"));
  return values.password;
}

export function newPasswordFields() {
  return [
    { name: "password", label: t("field.new_password"), type: "password",
      autocomplete: "new-password", maxlength: 1024 },
    { name: "again", label: t("field.again"), type: "password", autocomplete: "new-password",
      maxlength: 1024 },
  ];
}

export function resetPassword() {
  if (!state.tokens[RESET]) {
    return card(heading(t("page.reset")), h("p", null, t("link.open_from_mail")),
      h("p", null, link("/sign-in/forgot", t("link.new_one"))));
  }
  return card(heading(t("page.reset")), form({
    label: t("reset.save"),
    fields: newPasswordFields(),
    submit: async (values) => {
      const password = twice(values);
      await request("POST", "/v1/auth/password/reset", {
        body: { token: state.tokens[RESET], password }, quiet: true,
      });
      delete state.tokens[RESET];
      notice(t("reset.done"), "good");
      // Every session of this person ended with the new password.
      await state.signedIn();
      state.go("/sign-in");
    },
  }), h("p", null, link("/sign-in/forgot", t("link.new_one"))));
}

export function acceptInvitation() {
  const box = card(heading(t("page.invitation")));
  if (!state.tokens[INVITATION]) {
    box.append(h("p", null, t("link.open_from_mail")),
      h("p", null, link("/", t("not_found.home"))));
  } else if (state.session === "out") {
    box.append(h("p", null, t("invitation.sign_in_first")),
      h("div", { class: "row" },
        link("/sign-in", t("action.sign_in"), { class: "button primary" }),
        link("/sign-in/forgot", t("invitation.set_password"))));
  } else {
    box.append(h("p", null, t("invitation.body")), form({
      label: t("invitation.accept"),
      fields: [],
      submit: async () => {
        await request("POST", "/v1/invitations/accept", {
          body: { token: state.tokens[INVITATION] },
        });
        delete state.tokens[INVITATION];
        box.replaceChildren(heading(t("page.invitation")),
          h("p", { role: "status" }, t("invitation.done")),
          h("div", { class: "row" },
            button(t("invitation.sign_in_again"), () => state.signOut(), { class: "primary" })));
      },
    }));
  }
  return box;
}

// The organisations by name; before one is chosen the server may give only their ids.
async function named() {
  try {
    const { data } = await request("GET", "/v1/me/organisations", { quiet: true });
    return data.items.map((one) => [one.id,
      (language() === "ar" ? one.name_ar || one.name : one.name || one.name_ar) || ""]);
  } catch (failure) {
    return organisations().map((id) => [id, ""]);
  }
}

export function chooseOrganisation() {
  return card(heading(t("page.organisations")), loaded(named, (found) => {
    if (!found.length) return h("p", null, t("organisations.none"));
    return [h("p", null, t("organisations.body")), h("ul", { class: "stack" },
      found.map(([id, called], index) => h("li", null, form({
        label: called || t("organisations.open", { number: index + 1, end: id.slice(-6) }),
        fields: [],
        submit: async () => {
          await request("POST", "/v1/auth/switch-organisation", {
            body: { organisation_id: id },
          });
          await state.signedIn();
          state.go("/");
        },
      }))))];
  }));
}
