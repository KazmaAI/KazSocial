// How the account speaks: its persona, its views on subjects, words and special days.

import { mayChange } from "../rights.js";
import { request } from "../api.js";
import { h } from "../dom.js";
import { language, t } from "../i18n.js";
import { card, date, form, heading, name, notice, said } from "../parts.js";
import {
  act, both, choice, choices, edit, facts, records, removeRead, row, section, words,
} from "./more.js";

const LANGUAGES = [["ar", "العربية"], ["en", "English"]];
const FORMALITY = ["formal", "neutral", "friendly"];
const REPLY = ["match_asker", "account_default", "english", "arabic", "both"];
const DIALECT = ["always_msa", "light_gulf", "mirror_asker"];
const DISCLOSURE = ["state", "guide_only", "decline"];
const REASONS = ["national_mourning", "sensitive_date", "election_silence", "crisis", "custom"];

export function voice() {
  return [heading(t("page.voice")), h("p", null, t("voice.intro")),
    group("voice.personas", "/v1/personas", persona, personaForm),
    group("voice.stances", "/v1/stances", stance, stanceForm),
    group("voice.words", "/v1/brand-voices", brandVoice, brandForm),
    group("voice.days", "/v1/blackout-periods", day, dayForm),
    group("days.title", "/v1/occasions", occasion, occasionForm)];
}

function group(title, path, draw, add) {
  const box = h("div", { class: "stack" });
  const redraw = () => box.replaceChildren(section(t(title), path, (data) => [
    records(data.items.filter((item) => !item.archived), (item) => draw(item, redraw),
      t("voice.none")),
    add && mayChange(path) ? add(redraw) : null]));
  redraw();
  return box;
}

const removal = (path, reload) => mayChange(path) && act(t("voice.remove"), {
  body: t("voice.remove_body"), danger: true,
  run: () => request("DELETE", path), done: reload,
});

function adding(title, fields, path, body, done) {
  return card(h("h3", null, t(title)), form({
    label: t(title), fields,
    submit: async (values) => {
      await request("POST", path, { body: body(values) });
      notice(t("more.saved"), "good");
      done();
    },
  }));
}

function personaFields(p = {}) {
  const list = (field, label, prefix, values) => ({
    name: field, label: t(label), type: "select",
    options: ordered(choices(prefix, values), p[field]),
  });
  return [
    { name: "name", label: t("voice.name"), value: p.name, maxlength: 200 },
    { name: "about_en", label: t("voice.about_en"), type: "textarea", dir: "ltr",
      value: p.description?.en, required: false, maxlength: 2000 },
    { name: "about_ar", label: t("voice.about_ar"), type: "textarea", dir: "rtl",
      value: p.description?.ar, required: false, maxlength: 2000 },
    { name: "default_language", label: t("voice.language"), type: "select",
      options: ordered(LANGUAGES, p.default_language) },
    list("reply_language", "voice.reply_in", "voice.reply", REPLY),
    list("dialect_reply", "voice.arabic", "voice.dialect", DIALECT),
    list("formality", "voice.tone", "voice.formality", FORMALITY),
  ];
}

// The current value first, so that the list opens on it.
function ordered(options, current) {
  return [...options].sort((a, b) => Number(b[0] === current) - Number(a[0] === current));
}

const personaBody = ({ about_en: en, about_ar: ar, ...rest }) =>
  ({ ...rest, description: { en, ar } });

function persona(p, reload) {
  return [h("h3", null, name(p.name)),
    facts([[t("voice.about"), both(p.description)],
      [t("voice.reply_in"), choice("voice.reply", p.reply_language)],
      [t("voice.arabic"), choice("voice.dialect", p.dialect_reply)],
      [t("voice.tone"), choice("voice.formality", p.formality)]]),
    row(edit(t("voice.change"), `/v1/personas/${p.id}`,
      { fields: personaFields, body: personaBody, done: reload }),
    removal(`/v1/personas/${p.id}`, reload))];
}

const personaForm = (done) =>
  adding("voice.add_persona", personaFields(), "/v1/personas", personaBody, done);

function stanceFields(s = {}) {
  return [
    { name: "subject", label: t("voice.subject"), value: s.subject, maxlength: 200 },
    { name: "terms", label: t("voice.terms"), value: (s.terms || []).join(", "),
      hint: t("voice.terms_hint"), maxlength: 1000 },
    { name: "view_en", label: t("voice.view_en"), type: "textarea", dir: "ltr",
      value: s.view?.en, required: false, maxlength: 2000 },
    { name: "view_ar", label: t("voice.view_ar"), type: "textarea", dir: "rtl",
      value: s.view?.ar, required: false, maxlength: 2000 },
    { name: "disclosure", label: t("voice.may_say"), type: "select",
      options: ordered(choices("voice.disclosure", DISCLOSURE), s.disclosure) },
  ];
}

const stanceBody = ({ view_en: en, view_ar: ar, terms, ...rest }) =>
  ({ ...rest, terms: words(terms), view: { en, ar } });

function stance(s, reload) {
  return [h("h3", null, name(s.subject)),
    s.view && (s.view.en || s.view.ar)
      ? said(s.view[language()] || s.view.en || s.view.ar, t("voice.view")) : null,
    facts([[t("voice.may_say"), choice("voice.disclosure", s.disclosure)],
      [t("voice.terms"), name((s.terms || []).join(", "))]]),
    row(edit(t("voice.change"), `/v1/stances/${s.id}`,
      { fields: stanceFields, body: stanceBody, done: reload }),
    removal(`/v1/stances/${s.id}`, reload))];
}

const stanceForm = (done) =>
  adding("voice.add_stance", stanceFields(), "/v1/stances", stanceBody, done);

function brandVoice(v, reload) {
  return [h("h3", null, name(v.name)),
    facts([[t("voice.never"), name((v.avoided_words || []).join(", "))],
      [t("voice.prefers"), name((v.preferred_words || []).join(", "))]]),
    row(edit(t("voice.change_words"), `/v1/brand-voices/${v.id}`, {
      fields: (current) => [
        { name: "avoided_words", label: t("voice.never"), type: "textarea", required: false,
          value: (current.avoided_words || []).join("\n"), maxlength: 4000 },
        { name: "preferred_words", label: t("voice.prefers"), type: "textarea", required: false,
          value: (current.preferred_words || []).join("\n"), maxlength: 4000 }],
      body: (values) => ({
        avoided_words: words(values.avoided_words),
        preferred_words: words(values.preferred_words),
      }),
      done: reload,
    }), removal(`/v1/brand-voices/${v.id}`, reload))];
}

const brandForm = (done) => adding("voice.add_words", [
  { name: "name", label: t("voice.name"), maxlength: 200 },
  { name: "guide_en", label: t("voice.guide_en"), type: "textarea", dir: "ltr", maxlength: 4000 },
  { name: "guide_ar", label: t("voice.guide_ar"), type: "textarea", dir: "rtl", maxlength: 4000 },
  { name: "avoided_words", label: t("voice.never"), type: "textarea", required: false,
    maxlength: 4000 },
  { name: "preferred_words", label: t("voice.prefers"), type: "textarea", required: false,
    maxlength: 4000 },
], "/v1/brand-voices", (v) => ({
  name: v.name, guidelines: { en: v.guide_en, ar: v.guide_ar },
  avoided_words: words(v.avoided_words), preferred_words: words(v.preferred_words),
}), done);

function day(d, reload) {
  return [h("h3", null, choice("voice.why", d.reason)),
    d.note ? said(d.note[language()] || d.note.en || d.note.ar, t("voice.note")) : null,
    facts([[t("voice.from"), date(d.start)], [t("voice.until"), date(d.end)]]),
    row(removal(`/v1/blackout-periods/${d.id}`, reload))];
}

const dayForm = (done) => adding("voice.add_day", [
  { name: "reason", label: t("voice.why_label"), type: "select",
    options: choices("voice.why", REASONS) },
  { name: "start", label: t("voice.from"), type: "datetime-local" },
  { name: "end", label: t("voice.until"), type: "datetime-local" },
], "/v1/blackout-periods", (values) => ({
  reason: values.reason,
  start: new Date(values.start).toISOString(),
  end: new Date(values.end).toISOString(),
}), done);

const KINDS = ["national_day", "public_holiday", "custom", "mourning", "election", "ramadan",
  "eid_al_fitr", "eid_al_adha", "day_of_arafah", "hijri_new_year"];

function occasionFields(o = {}) {
  return [
    { name: "kind", label: t("days.kind"), type: "select",
      options: ordered(choices("days.kind_of", KINDS), o.kind) },
    { name: "name_en", label: t("days.name_en"), dir: "ltr", value: o.name?.en, maxlength: 200 },
    { name: "name_ar", label: t("days.name_ar"), dir: "rtl", value: o.name?.ar, maxlength: 200 },
    { name: "start", label: t("voice.from"), type: "date", value: o.start },
    { name: "end", label: t("voice.until"), type: "date", value: o.end },
    { name: "country", label: t("days.country"), dir: "ltr", value: o.country || "",
      required: false, maxlength: 2 },
  ];
}

const occasionBody = ({ name_en: en, name_ar: ar, country, ...rest }) =>
  ({ ...rest, name: { en, ar }, country: country.trim().toUpperCase() || null });

function occasion(o, reload) {
  return [h("h3", null, name(o.name[language()] || o.name.en || o.name.ar)),
    facts([[t("days.kind"), choice("days.kind_of", o.kind)],
      [t("voice.from"), name(o.start)], [t("voice.until"), name(o.end)],
      [t("days.country"), o.country]]),
    row(edit(t("voice.change"), `/v1/occasions/${o.id}`,
      { fields: occasionFields, body: occasionBody, done: reload }),
    act(t("voice.remove"), {
      body: t("voice.remove_body"), danger: true, right: "behaviour.manage",
      run: () => removeRead(`/v1/occasions/${o.id}`), done: reload,
    }))];
}

const occasionForm = (done) =>
  adding("days.add", occasionFields(), "/v1/occasions", occasionBody, done);
