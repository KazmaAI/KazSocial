// What waits for a person's yes or no, and one request with its words.

import { may } from "../rights.js";
import { request } from "../api.js";
import { h, link } from "../dom.js";
import { has, language, t } from "../i18n.js";
import {
  badge, button, card, date, dialog, heading, loaded, notice, said, table,
} from "../parts.js";
import { state } from "../state.js";
import { gone } from "./desk.js";

const STATUS_KIND = { pending: "warning", approved: "good", rejected: "danger" };
// The two sentences the server writes about a request, in the reader's language.
const SUMMARIES = {
  "A private reply is waiting.": "approval.private_reply",
  "A public reply is waiting.": "approval.public_reply",
};

export function page(cursor) {
  return cursor ? `&cursor=${encodeURIComponent(cursor)}` : "";
}

export function summary(item) {
  const known = SUMMARIES[item.summary];
  return known ? t(known) : h("bdi", null, item.summary || t("approval.no_summary"));
}

function status(value) {
  const key = `status.${value}`;
  return badge(has(key) ? t(key) : value, STATUS_KIND[value]);
}

export function approvals() {
  return card(heading(t("page.approvals")), table({
    caption: t("page.approvals"),
    emptyText: t("approvals.none"),
    load: async (cursor) => (await request(
      "GET", `/v1/approval-requests?limit=25${page(cursor)}`)).data,
    columns: [
      { label: t("approvals.what"), cell: (i) => link(`/approvals/${i.id}`, summary(i)) },
      { label: t("approvals.asked"), cell: (i) => date(i.created_at) },
      { label: t("approvals.until"), cell: (i) => date(i.expires_at) || t("approvals.no_end") },
    ],
  }));
}

// The request, and the draft when this person may also read it. The draft gives
// the tag an edit needs and the message that is being answered.
async function read(id) {
  const { data, etag } = await request("GET", `/v1/approval-requests/${id}`);
  const found = { view: data, etag, draft: null, draftTag: "", message: null };
  try {
    const draft = await request("GET", `/v1/drafts/${data.request.draft_id}`, { quiet: true });
    found.draft = draft.data.draft;
    found.draftTag = draft.etag;
  } catch (failure) {
    // No right to read drafts, or not built: the request alone is still shown.
  }
  if (found.draft && found.draft.in_reply_to) {
    try {
      const asked = await request("GET", `/v1/mentions/${found.draft.in_reply_to}`, { quiet: true });
      found.message = asked.data;
    } catch (failure) {
      // Said plainly below.
    }
  }
  return found;
}

export function approval({ id }) {
  return loaded(() => read(id), (found, again) => draw(found, again));
}

function draw(found, again) {
  const { view } = found;
  const asked = view.request;
  const shown = view.versions.find((v) => v.number === view.current_version);
  const pending = asked.status === "pending";
  const moved = view.asked_version !== view.current_version;
  // Only what was read with the words on the screen is sent with a decision.
  const tag = found.etag || `"${view.current_version}"`;

  // After a refusal or an unknown outcome: read again, say what changed, and
  // leave the decision to the person.
  async function send(work, done, stay = false) {
    try {
      await work();
    } catch (failure) {
      if (failure.status === 409 || failure.status === 412 || failure.unknown) {
        notice(failure.unknown || failure.status === 409 ? failure.words : t("approval.changed"),
          "warning");
        again();
        return;
      }
      throw failure;
    }
    notice(done, "good");
    if (stay) again();
    else state.go("/approvals");
  }

  // Offered after a yes, when a person changed the words that were approved.
  const keepable = ["approved", "executed"].includes(asked.status) && shown && !shown.by_agent
    && found.message?.text && found.draft?.in_reply_to;
  const keep = () => dialog({
    title: t("approval.keep"),
    body: t("approval.keep_body"),
    label: t("approval.keep"),
    fields: [
      { name: "question", label: t("answers.question"), type: "textarea",
        value: found.message.text, maxlength: 8000 },
      { name: "answer_en", label: t("answers.answer_en"), type: "textarea", dir: "ltr",
        value: shown.language === "ar" ? "" : shown.text, maxlength: 8000 },
      { name: "answer_ar", label: t("answers.answer_ar"), type: "textarea", dir: "rtl",
        value: shown.language === "ar" ? shown.text : "", maxlength: 8000 },
    ],
    submit: async (values) => {
      await request("POST", "/v1/knowledge/approved-answers/from-correction",
        { body: { ...values, interaction_id: found.draft.in_reply_to } });
      notice(t("approval.kept"), "good");
      state.go("/knowledge/approved-answers");
    },
  });

  const yes = (body) => send(() => request("POST", `/v1/approval-requests/${asked.id}/approve`, {
    body, ifMatch: tag,
  }), t("approval.approved"), !shown.by_agent);

  // Their own words, and nobody else may decide: a second yes, over the exact words.
  const confirmOwn = () => dialog({
    title: t("approval.own_title"),
    body: h("div", { class: "stack" }, h("p", null, t("approval.own_body")),
      h("div", { class: "words", dir: "auto", lang: shown.language || null }, shown.text)),
    label: t("approval.own_confirm"),
    submit: () => yes({ own_words: shown.text }),
  });

  const approve = () => dialog({
    title: t("approval.approve_title"),
    body: t("approval.approve_body"),
    label: t("approval.approve"),
    // The second dialog opens once this one has closed.
    submit: () => (view.own_words ? void setTimeout(confirmOwn) : yes({})),
  });

  const reject = () => dialog({
    title: t("approval.reject_title"),
    label: t("approval.reject"),
    danger: true,
    fields: [{ name: "reason", label: t("approval.reject_reason"), type: "textarea",
      maxlength: 1000 }],
    submit: ({ reason }) => send(() => request("POST", `/v1/approval-requests/${asked.id}/reject`, {
      body: { comment: reason.trim() }, ifMatch: tag,
    }), t("approval.rejected")),
  });

  const edit = () => dialog({
    title: t("approval.edit_title"),
    body: t("approval.edit_body"),
    label: t("approval.save"),
    fields: [{ name: "text", label: t("approval.words"), type: "textarea", value: shown.text,
      maxlength: 25000 }],
    submit: ({ text }) => send(() => request("PATCH", `/v1/drafts/${asked.draft_id}`, {
      body: { text }, ifMatch: found.draftTag,
    }), t("approval.edited")),
  });

  // An edit is offered only when the draft read is at the version on the screen.
  const editable = view.can_edit && shown && found.draft
    && found.draft.current_version === view.current_version;

  const context = card(h("h2", null, t("approval.based_on")),
    found.message && found.message.text
      ? said(found.message.text, t("approval.answering"))
      : h("p", { class: "muted" }, found.message
        ? gone(found.message.taken) : t("approval.message_unavailable")),
    shown && shown.note
      ? said(shown.note, shown.by_agent ? t("approval.agent_note") : t("approval.member_note"))
      : null);

  const why = card(h("h2", null, t("approval.why")),
    h("p", null, summary(asked)),
    view.why
      ? h("p", { dir: "auto" }, view.why[language()] || view.why.en)
      : h("p", null, t("approval.why_rule")),
    h("p", { class: "muted" }, t("approval.asked_at"), " ", date(asked.created_at)),
    asked.expires_at
      ? h("p", { class: "muted" }, t("approval.until"), " ", date(asked.expires_at)) : null);

  const words = card(
    h("div", { class: "row" }, h("h2", null, t("approval.draft")), status(asked.status)),
    shown
      ? h("div", { class: "words", dir: "auto", lang: shown.language || null }, shown.text)
      : h("p", { class: "muted" }, t("approval.no_words")),
    shown && shown.needs_person
      ? h("p", { class: "notice warning" }, t("approval.marked"), " ",
        shown.person_reason.split(" | ")[language() === "ar" ? 1 : 0] || "")
      : null,
    shown ? h("p", { class: "muted" },
      shown.by_agent ? t("approval.by_agent") : t("approval.by_member"), " · ",
      t("approval.version", { number: shown.number })) : null,
    pending && moved ? h("p", { class: "notice warning" }, t("approval.moved")) : null,
    pending && !view.can_decide && !moved
      ? h("p", { class: "notice" }, t("approval.cannot_decide")) : null,
    h("div", { class: "row" },
      pending && view.can_decide && shown && !moved
        ? button(t("approval.approve"), approve, { class: "primary" }) : null,
      pending && editable ? button(t("approval.edit"), edit) : null,
      keepable && may("knowledge.manage") ? button(t("approval.keep"), keep) : null,
      pending && view.can_decide && !view.own_words && shown && !moved
        ? button(t("approval.reject"), reject, { class: "danger" }) : null));

  return [heading(t("page.approval")), words, context, why,
    h("p", null, link("/approvals", t("approval.back")))];
}
