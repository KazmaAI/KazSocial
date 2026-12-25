// The first organisation and its owner. Shown once: when one exists, the page is closed.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { t } from "../i18n.js";
import { form, heading, notice } from "../parts.js";

const KINDS = ["company", "government", "non_profit", "individual"];
const PROFILES = ["personal", "company", "government", "corporate"];

export function signUp() {
  const box = h("div", { class: "stack" });
  request("GET", "/v1/first-organisation", { quiet: true }).then(
    ({ data }) => box.replaceChildren(...(data.open ? open(box) : closed())),
    (failure) => box.replaceChildren(h("p", { class: "muted" }, failure.words)));
  return [heading(t("page.sign_up")), box];
}

function closed() {
  return [h("p", null, t("sign_up.closed")), h("p", null, link("/sign-in", t("sign_up.sign_in")))];
}

function open(box) {
  return [h("p", null, t("sign_up.intro")), form({
    label: t("sign_up.submit"),
    fields: [
      { name: "code", label: t("sign_up.code"), required: true, dir: "ltr", maxlength: 200,
        autocomplete: "one-time-code" },
      { name: "name", label: t("sign_up.name"), required: true, maxlength: 200 },
      { name: "name_ar", label: t("sign_up.name_ar"), required: true, maxlength: 200, dir: "rtl",
        lang: "ar" },
      { name: "email", label: t("field.email"), type: "email", required: true, dir: "ltr",
        maxlength: 320, autocomplete: "username" },
      { name: "password", label: t("field.password"), type: "password", required: true,
        maxlength: 1024, autocomplete: "new-password" },
      { name: "again", label: t("field.again"), type: "password", required: true,
        maxlength: 1024, autocomplete: "new-password" },
      { name: "kind", label: t("sign_up.kind"), type: "select",
        options: KINDS.map((kind) => [kind, t(`sign_up.kind.${kind}`)]) },
      { name: "language", label: t("sign_up.language"), type: "select",
        options: [["en", "English"], ["ar", "العربية"]] },
      { name: "profile", label: t("sign_up.profile"), type: "select",
        options: PROFILES.map((name) => [`profiles.${name}`, t(`sign_up.profile.${name}`)]) },
    ],
    submit: async (values) => {
      if (values.password !== values.again) {
        const mismatch = new Error(t("password.differ"));
        mismatch.words = t("password.differ");
        throw mismatch;
      }
      await request("POST", "/v1/first-organisation", { body: values });
      notice(t("sign_up.done"), "good");
      box.replaceChildren(
        h("p", { class: "notice good" }, t("sign_up.done")),
        h("p", null, link("/sign-in", t("sign_up.sign_in"))));
    },
  })];
}
