// What the inbox, the private conversations and the drafts share: how a message
// looks, and how an answer is saved and sent.

import { may } from "../rights.js";
import { request } from "../api.js";
import { h } from "../dom.js";
import { has, language, t } from "../i18n.js";
import { form, notice } from "../parts.js";

export const platform = (id) => (has(`network.${id}`) ? t(`network.${id}`) : id || "");

export const languageOf = (text) => (/[\u0600-\u06FF]/.test(text) ? "ar" : "en");

// How long ago, in words: "5 minutes ago".
export function age(value) {
  const when = new Date(value);
  if (!value || Number.isNaN(when.getTime())) return "";
  const seconds = Math.round((when.getTime() - Date.now()) / 1000);
  const style = new Intl.RelativeTimeFormat(language() === "ar" ? "ar-u-nu-latn" : "en", {
    numeric: "auto",
  });
  let [amount, unit] = [seconds, "second"];
  for (const [size, next] of [[60, "minute"], [60, "hour"], [24, "day"]]) {
    if (Math.abs(amount) < size) break;
    [amount, unit] = [Math.round(amount / size), next];
  }
  return h("time", { datetime: value }, style.format(amount, unit));
}

const whyGone = (taken) => t(`taken.${has(`taken.${taken}`) ? taken : "removed"}`);

// One message. Their side and ours differ by the side, the edge and a word.
export function message(one) {
  return h("li", { class: one.inbound ? "bubble theirs" : "bubble ours" },
    h("p", { class: "who" }, one.inbound ? t("chat.them") : t("chat.us"), " · ", age(one.at)),
    one.taken
      ? h("p", { class: "muted" }, whyGone(one.taken))
      : h("p", { class: "words", dir: "auto" }, one.text));
}

export const gone = whyGone;

// Sends a saved draft as the answer and says what happened. It is called once
// for one press: an outcome that is not known is never tried again here.
export async function send(interactionId, draftId) {
  try {
    const { data } = await request("POST", `/v1/mentions/${interactionId}/reply-now`, {
      body: { draft_id: draftId },
    });
    if (data.outcome === "done") notice(t("answer.sent"), "good");
    else if (data.outcome === "refused") notice(data.detail || t("answer.refused"), "warning");
    else if (data.outcome === "unknown") notice(t("answer.unknown"), "warning");
    else notice(t("answer.waits"), "good");
  } catch (failure) {
    if (failure.unknown) notice(t("answer.unknown"), "warning");
    else notice(`${t("answer.kept")} ${failure.words}`, "danger");
  }
}

// The box an answer is written in. draft(text, language) saves it and gives the
// draft's id; with an interaction to answer, it can be sent at once.
export function answerForm({ draft, interactionId: asked, done }) {
  // Without the right to send, the words are only saved.
  const interactionId = may("reply.publish") ? asked : null;
  const save = interactionId ? h("button", { type: "submit" }, t("answer.save")) : null;
  return form({
    label: interactionId ? t("answer.send") : t("answer.save"),
    fields: [{ name: "text", label: t("answer.words"), type: "textarea", maxlength: 25000 }],
    extra: save,
    submit: async ({ text }, pressed) => {
      const words = text.trim();
      if (!words) return;
      const id = await draft(words, languageOf(words));
      if (interactionId && pressed !== save) await send(interactionId, id);
      else notice(t("answer.saved"), "good");
      done();
    },
  });
}
