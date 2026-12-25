// Collections of files and pages, their state, and a test of what the agent would find.

import { may } from "../rights.js";
import { request } from "../api.js";
import { h } from "../dom.js";
import { t } from "../i18n.js";
import { badge, card, empty, form, heading, name, notice, said, table } from "../parts.js";
import { act, choice, choices, facts, offered, records, removeRead, row, section } from "./more.js";

const AUDIENCES = ["public", "internal", "restricted"];
const EXTENSIONS = { md: "markdown", htm: "html" };
const FORMATS = ["pdf", "docx", "doc", "xlsx", "xls", "pptx", "html", "markdown", "txt", "csv",
  "json", "rtf", "odt", "ods", "odp", "eml", "epub"];
const LIMIT = 20 * 1024 * 1024;

export function knowledge() {
  const list = h("div", { class: "stack" });
  const draw = () => list.replaceChildren(section(
    t("know.collections"), "/v1/knowledge/collections", (data) => [
      records(data.items.filter((c) => !c.archived), (c) => collection(c, draw), t("know.none")),
      data.items.length && may("knowledge.manage") ? addPage(data.items) : null,
      data.items.length && may("knowledge.manage") ? addFile(data.items) : null,
    ]));
  draw();
  return [heading(t("page.knowledge")), h("p", null, t("know.intro")), list, ask(),
    may("knowledge.manage") ? newCollection(draw) : null];
}

function collection(c, reload) {
  const inside = h("div", { class: "stack" });
  return [
    row(h("h3", null, name(c.name)),
      badge(choice("know.audience", c.audience), c.audience === "public" ? "good" : "warning")),
    c.description ? said(c.description, t("know.description")) : null,
    row(
      h("button", { type: "button", onclick: () => inside.replaceChildren(documents(c)) },
        t("know.show")),
      may("knowledge.manage") && act(t("know.remove"), {
        body: t("know.remove_body"), danger: true,
        run: () => request("DELETE", `/v1/knowledge/collections/${c.id}`), done: reload,
      })),
    inside,
  ];
}

function documents(c) {
  const box = h("div", { class: "stack" });
  const draw = () => box.replaceChildren(table({
    caption: c.name, emptyText: t("know.no_documents"),
    load: async (cursor) => (await request("GET",
      `/v1/knowledge/documents?collection_id=${c.id}&cursor=${encodeURIComponent(cursor)}`)).data,
    columns: [
      { label: t("know.title"), cell: (d) => name(d.title) },
      { label: t("know.state"), cell: (d) => badge(choice("know.state", d.state),
        d.state === "indexed" ? "good" : d.state === "failed" || d.state === "quarantined"
          ? "danger" : "warning") },
      { label: t("know.actions"), cell: (d) => row(
        may("knowledge.manage") && act(t("know.again"), {
          body: t("know.again_body"),
          run: () => request("POST", `/v1/knowledge/documents/${d.id}/reindex`), done: draw,
        }),
        offered("DELETE /v1/knowledge/documents/{id}") && may("knowledge.manage") && act(t("know.delete"), {
          body: t("know.delete_body"), danger: true,
          run: () => removeRead(`/v1/knowledge/documents/${d.id}`), done: draw,
        })) },
    ],
  }));
  draw();
  return box;
}

const pick = (collections) => ({
  name: "collection_id", label: t("know.collection"), type: "select",
  options: collections.filter((c) => !c.archived).map((c) => [c.id, c.name]),
});

function addPage(collections) {
  return card(h("h3", null, t("know.add_page")), form({
    label: t("know.add_page"),
    fields: [pick(collections),
      { name: "url", label: t("know.address"), dir: "ltr", maxlength: 2000 }],
    submit: async (values) => {
      await request("POST", "/v1/knowledge/documents", { body: values });
      notice(t("know.added"), "good");
    },
  }));
}

function base64(file) {
  return new Promise((done, broken) => {
    const reader = new FileReader();
    reader.onload = () => done(String(reader.result).split(",")[1] || "");
    reader.onerror = broken;
    reader.readAsDataURL(file);
  });
}

function addFile(collections) {
  const chosen = h("input", { type: "file", id: "know-file", required: true });
  const node = form({
    label: t("know.add_file"),
    fields: [pick(collections), { name: "title", label: t("know.title"), maxlength: 300 }],
    submit: async (values) => {
      const file = chosen.files[0];
      if (!file) throw new Error(t("know.no_file"));
      const ending = file.name.split(".").pop().toLowerCase();
      const format = EXTENSIONS[ending] || ending;
      if (!FORMATS.includes(format)) throw new Error(t("know.bad_kind"));
      if (file.size > LIMIT) throw new Error(t("know.too_big"));
      await request("POST", "/v1/knowledge/documents",
        { body: { ...values, format, content_base64: await base64(file) } });
      notice(t("know.added"), "good");
    },
  });
  node.prepend(h("div", { class: "field" },
    h("label", { for: "know-file" }, t("know.file")), chosen));
  return card(h("h3", null, t("know.add_file")), node);
}

function ask() {
  const out = h("div", { class: "stack", role: "status" });
  return card(h("h2", null, t("know.ask")), h("p", null, t("know.ask_body")), form({
    label: t("know.ask_button"),
    fields: [{ name: "question", label: t("know.question"), type: "textarea", maxlength: 2000 }],
    submit: async (values) => {
      const found = (await request("GET",
        `/v1/knowledge/documents/search?question=${encodeURIComponent(values.question)}`)).data.items;
      out.replaceChildren(...found.length ? found.map((hit) => card(
        said(hit.text, t("know.from", { title: hit.citation.title || "" })),
        facts([[t("know.audience_label"), choice("know.audience", hit.audience)]])))
        : [empty(t("know.nothing"))]);
    },
  }), out);
}

function newCollection(done) {
  return card(h("h2", null, t("know.new")), form({
    label: t("know.new"),
    fields: [
      { name: "name", label: t("know.name"), maxlength: 200 },
      { name: "audience", label: t("know.audience_label"), type: "select",
        options: choices("know.audience", AUDIENCES), hint: t("know.audience_hint") },
      { name: "description", label: t("know.description"), type: "textarea", required: false,
        maxlength: 2000 },
    ],
    submit: async (values) => {
      await request("POST", "/v1/knowledge/collections", { body: values });
      notice(t("more.saved"), "good");
      done();
    },
  }));
}
