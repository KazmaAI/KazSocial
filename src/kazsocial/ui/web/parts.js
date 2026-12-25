// The parts every screen is built from: docs/12-staff-screens.md.

import { h } from "./dom.js";
import { language, t } from "./i18n.js";
import { state } from "./state.js";

let made = 0;
const newId = (prefix) => `${prefix}-${++made}`;

export function card(...children) {
  return h("section", { class: "card stack" }, ...children);
}

export function heading(text) {
  return h("h1", { tabindex: "-1" }, text);
}

export function button(label, onClick, attributes) {
  return h("button", { type: "button", onclick: onClick, ...attributes }, label);
}

export function loading() {
  return h("p", { class: "loading", role: "status" }, t("state.loading"));
}

export function empty(text) {
  return h("p", { class: "muted" }, text || t("state.empty"));
}

// A reading that failed. Trying to read again is safe, so it has a button.
export function failed(failure, retry) {
  return h("div", { class: "notice danger", role: "alert" },
    h("p", null, failure.words || t("error.generic")),
    retry && failure.status !== 501 && failure.status !== 403
      && button(t("action.try_again"), retry));
}

// Reads something, and shows the loading, error and ready states in one place.
export function loaded(read, draw) {
  const box = h("div", { class: "stack" });
  let drawn = false;
  const run = async () => {
    box.replaceChildren(loading());
    try {
      const found = await read();
      box.replaceChildren(...[await draw(found, run)].flat().filter(Boolean));
    } catch (failure) {
      box.replaceChildren(failed(failure, run));
    }
    // What was pressed is gone after drawing again: the keyboard stays with what was drawn.
    // A closed dialog can still hold it for a moment before it is taken away.
    const at = document.activeElement;
    const nowhere = !at || at === document.body || Boolean(at.closest("dialog:not([open])"));
    if (drawn && nowhere) {
      box.tabIndex = -1;
      box.focus();
    }
    drawn = true;
  };
  run();
  return box;
}

export function badge(text, kind) {
  return h("span", { class: kind ? `badge ${kind}` : "badge" }, text);
}

export function date(value) {
  if (!value) return "";
  const when = new Date(value);
  if (Number.isNaN(when.getTime())) return "";
  const style = language() === "ar" ? "ar-u-ca-gregory-nu-latn" : "en-GB";
  const shown = new Intl.DateTimeFormat(style, { dateStyle: "medium", timeStyle: "short" });
  return h("time", { datetime: value }, shown.format(when));
}

// Words that came from outside: a message, a name, a document, a model's text.
export function said(text, label) {
  return h("figure", { class: "said" },
    h("figcaption", null, label || t("said.label")),
    h("blockquote", { class: "words", dir: "auto" }, text || ""));
}

export function name(text) {
  return h("bdi", null, text || "");
}

export function notice(text, kind) {
  const region = document.getElementById("notices");
  const item = h("div", { class: kind ? `notice ${kind}` : "notice" }, h("p", null, text));
  item.append(button(t("action.dismiss"), () => item.remove(), { class: "plain" }));
  region.append(item);
  if (kind !== "danger" && kind !== "warning") setTimeout(() => item.remove(), 8000);
}

// Something shown once, such as recovery codes. It stays until the person says they kept it.
export function secret(lines, onDone) {
  state.holding = true;
  const box = card(
    h("p", { class: "notice warning" }, t("secret.once")),
    h("pre", { class: "secret", tabindex: "0" }, h("code", null, lines.join("\n"))));
  box.append(h("div", { class: "row" },
    button(t("action.copy"), async () => {
      try {
        await navigator.clipboard.writeText(lines.join("\n"));
        notice(t("secret.copied"), "good");
      } catch (refused) {
        notice(t("secret.copy_refused"), "warning");
      }
    }),
    button(t("secret.saved"), () => {
      state.holding = false;
      box.remove();
      if (onDone) onDone();
    }, { class: "primary" })));
  return box;
}

// A labelled field. Returns [row, input].
function field(spec) {
  const id = newId("field");
  const common = {
    id, name: spec.name, required: spec.required !== false,
    autocomplete: spec.autocomplete || "off", maxlength: spec.maxlength, dir: spec.dir,
  };
  let input;
  if (spec.type === "textarea") {
    input = h("textarea", { dir: "auto", ...common }, spec.value || "");
  } else if (spec.type === "select") {
    input = h("select", common, spec.options.map(([value, label]) => h("option", { value }, label)));
    if (spec.value !== undefined) input.value = spec.value;
  } else if (spec.type === "checkbox") {
    input = h("input", { ...common, type: "checkbox" });
    return [h("div", { class: "check" }, input, h("label", { for: id }, spec.label)), input];
  } else {
    const latin = ["email", "password"].includes(spec.type) ? "ltr" : spec.dir || "auto";
    input = h("input", { ...common, type: spec.type || "text", value: spec.value, dir: latin });
  }
  const row = h("div", { class: "field" }, h("label", { for: id }, spec.label), input);
  if (spec.hint) {
    const hint = h("p", { class: "hint", id: `${id}-hint` }, spec.hint);
    input.setAttribute("aria-describedby", hint.id);
    row.append(hint);
  }
  return [row, input];
}

// A form. submit(values, pressed) may throw: what it throws is shown, and nothing is sent again
// until the person presses the button again.
export function form({ fields, submit, label, danger, extra }) {
  const error = h("p", { class: "form-error", role: "alert", tabindex: "-1" });
  const made = fields.map(field);
  const send = h("button", { type: "submit", class: danger ? "danger" : "primary" }, label);
  const node = h("form", { class: "stack", novalidate: false },
    made.map(([row]) => row), error, h("div", { class: "row" }, send, extra));
  node.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (send.disabled) return;
    send.disabled = true;
    error.textContent = "";
    const values = {};
    for (const [, input] of made) {
      values[input.name] = input.type === "checkbox" ? input.checked : input.value;
    }
    try {
      await submit(values, event.submitter);
    } catch (failure) {
      error.textContent = failure.words || failure.message || t("error.generic");
      error.focus();
    } finally {
      send.disabled = false;
    }
  });
  return node;
}

// A dialog that asks before something is done. submit(values) as for form().
export function dialog({ title, body, fields = [], label, danger, submit }) {
  const id = newId("dialog");
  const box = h("dialog", { "aria-labelledby": id });
  const close = () => box.close();
  box.append(h("div", { class: "stack" },
    h("h2", { id }, title),
    body && h("p", null, body),
    form({
      fields, label, danger,
      submit: async (values) => {
        await submit(values);
        close();
      },
      extra: button(t("action.cancel"), close),
    })));
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
  return box;
}

// A list read a page at a time. load(cursor) gives { items, next_cursor }.
export function table({ columns, load, emptyText, caption }) {
  const cursors = [""];
  const box = h("div", { class: "stack" });
  const show = () => loaded(() => load(cursors[cursors.length - 1]), (page) => {
    const rows = page.items.map((item) => h("tr", null,
      columns.map((c) => h("td", { "data-label": c.label }, c.cell(item)))));
    const turn = h("div", { class: "row" },
      cursors.length > 1 && button(t("action.previous"), () => {
        cursors.pop();
        box.replaceChildren(show());
      }),
      page.next_cursor && button(t("action.next"), () => {
        cursors.push(page.next_cursor);
        box.replaceChildren(show());
      }));
    if (!rows.length) return [empty(emptyText), turn];
    return [h("table", { "aria-label": caption },
      h("thead", null, h("tr", null, columns.map((c) => h("th", { scope: "col" }, c.label)))),
      h("tbody", null, rows)), turn];
  });
  box.append(show());
  return box;
}
