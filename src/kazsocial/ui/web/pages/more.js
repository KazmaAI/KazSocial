// Parts the second half of the screens needs, on top of parts.js.

import { request } from "../api.js";
import { h } from "../dom.js";
import { has, language, t } from "../i18n.js";
import { button, card, dialog, empty, failed, loading, name, notice } from "../parts.js";

// Changes the server has no handler for yet: their buttons and forms are not shown.
// tests/test_staff_screens_2.py fails when a handler arrives, so the line is taken out.
const LATER = new Set([
  "POST /v1/tenant/export",
  "DELETE /v1/moderation/policies/{id}",
  "DELETE /v1/blocklists/{id}",
  "PATCH /v1/members/{id}",
  "POST /v1/invitations/{id}/resend",
  "POST /v1/privacy/requests/{id}/refuse",
]);

export const offered = (key) => !LATER.has(key);

// A removal names the version it removes, so the version is read first.
export async function removeRead(path) {
  const { etag } = await request("GET", path);
  return request("DELETE", path, { ifMatch: etag });
}

// A card that reads one list. It takes itself away when the person may not see it
// or the server cannot answer it yet.
export function section(title, path, draw) {
  const head = () => h("h2", null, title);
  const box = card(head(), loading());
  const run = async () => {
    let data;
    try {
      data = (await request("GET", path, { quiet: true })).data;
    } catch (failure) {
      if ([403, 404, 501].includes(failure.status)) box.remove();
      else box.replaceChildren(head(), failed(failure, run));
      return;
    }
    const found = [await draw(data, run)].flat().filter(Boolean);
    box.replaceChildren(head(), ...found);
  };
  run();
  return box;
}

// One card for each record.
export function records(items, draw, emptyText) {
  if (!items.length) return empty(emptyText);
  return h("div", { class: "stack" }, items.map((item) => card(draw(item))));
}

// Names and values, one under the other. A pair with no value is left out.
export function facts(pairs) {
  return h("dl", { class: "stack" }, pairs
    .filter(([, value]) => value !== null && value !== undefined && value !== "")
    .map(([label, value]) => h("div", null,
      h("dt", { class: "muted" }, label), h("dd", null, value))));
}

export function row(...children) {
  return h("div", { class: "row" }, ...children);
}

// The words for a value of a fixed list, or the value itself when there are none.
export function choice(prefix, value) {
  return has(`${prefix}.${value}`) ? t(`${prefix}.${value}`) : String(value ?? "");
}

export function choices(prefix, values) {
  return values.map((value) => [value, choice(prefix, value)]);
}

// Words written in both languages, in the reader's one.
export function both(value) {
  if (!value) return "";
  return name(value[language()] || value.en || value.ar || "");
}

export const shortId = (id) => String(id || "").slice(-6);

export function words(text) {
  return String(text || "").split(/[\n,،]+/).map((part) => part.trim()).filter(Boolean);
}

// A button that asks first, in a dialog, and then does one thing.
export function act(label, { body, fields, danger, run, done, quiet }) {
  return button(label, () => dialog({
    title: label, body, fields: fields || [], label, danger,
    submit: async (values) => {
      await run(values);
      if (!quiet) notice(t("more.done"), "good");
      if (done) done();
    },
  }), danger ? { class: "danger" } : null);
}

// Reads a record, lets the person change it, and sends it back with the version read.
export function edit(label, path, { fields, body, done }) {
  return button(label, async () => {
    try {
      const { data, etag } = await request("GET", path);
      dialog({
        title: label, fields: fields(data), label: t("more.save"),
        submit: async (values) => {
          try {
            await request("PATCH", path, { body: body(values, data), ifMatch: etag });
          } catch (failure) {
            // Changed elsewhere: nothing was saved. Show it as it is now.
            if (failure.status !== 412 && failure.code !== "version") throw failure;
            notice(t("approval.changed"), "warning");
            done();
            return;
          }
          notice(t("more.saved"), "good");
          done();
        },
      });
    } catch (failure) {
      notice(failure.words, "danger");
    }
  });
}
