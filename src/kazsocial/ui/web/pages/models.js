// The model providers, which model does which job, and what they cost.

import { request } from "../api.js";
import { h } from "../dom.js";
import { t } from "../i18n.js";
import { badge, card, form, heading, name, notice } from "../parts.js";
import {
  act, choice, choices, edit, facts, offered, records, removeRead, row, section, shortId,
} from "./more.js";

const ROLES = ["drafting", "replying", "classification", "embeddings", "reranking", "moderation",
  "translation", "vision", "speech_to_text", "text_to_speech", "image_generation", "summarisation",
  "extraction", "reviewing", "judging", "agent", "ocr"];

// The services that can be added, by what they are declared as in the catalogue.
const SERVICES = [
  "model.provider.openai_compatible.complete", "model.provider.openai_compatible.embed",
  "model.provider.anthropic.complete", "model.provider.google_gemini.complete",
  "model.provider.google_gemini.embed", "model.provider.ollama",
];
const KINDS = ["hosted", "self_hosted", "in_process"];
const PERIODS = ["day", "week", "month"];
const AT_LIMIT = ["warn", "fallback_cheaper", "stop"];

const first = (all, current) => [current, ...all.filter((v) => v !== current)];

// The providers read last, so that a route can say which one it uses.
let known = [];

const providerName = (id) => (known.find((p) => p.id === id) || { name: shortId(id) }).name;

const money = (micros, currency) => `${(micros / 1e6).toFixed(2)} ${currency}`;

export function models() {
  const box = h("div", { class: "stack" });
  const draw = () => box.replaceChildren(
    section(t("models.providers"), "/v1/models/providers", (data) => {
      known = data.items;
      return [records(data.items, (p) => provider(p, draw), t("models.no_providers")),
        offered("POST /v1/models/providers") && addProvider(draw)];
    }),
    section(t("models.routes"), "/v1/models/routes", (data) => [
      h("p", { class: "muted" }, t("models.routes_body")),
      records(data.items, (r) => jobRoute(r, draw), t("models.no_routes")),
      offered("POST /v1/models/routes") && known.length && addRoute(draw)]),
    section(t("models.limits"), "/v1/models/budgets", (data) => [
      records(data.items, (b) => budget(b, draw), t("models.no_limits")),
      offered("POST /v1/models/budgets") && addBudget(draw)]),
    section(t("models.spent"), "/v1/models/usage", (data) => records(data.items, (line) => facts([
      [t("models.model"), name(line.key)],
      [t("models.calls"), line.calls],
      [t("models.cost"), money(line.cost_micros, line.currency)]]), t("models.no_spend"))));
  draw();
  return [heading(t("page.models")), h("p", null, t("models.intro")), box];
}

function provider(p, reload) {
  const result = h("p", { role: "status" });
  return [
    row(h("h3", null, name(p.name)),
      badge(p.enabled ? t("models.on") : t("models.off"), p.enabled ? "good" : "warning"),
      badge(p.has_key ? t("models.has_key") : t("models.no_key"), p.has_key ? "good" : "warning")),
    facts([[t("models.kind"), choice("models.kind_of", p.kind)], [t("models.address"), p.base_url ? name(p.base_url) : ""],
      [t("models.region"), p.region ? name(p.region) : ""]]),
    result,
    row(
      act(t("models.test"), {
        body: t("models.test_body"), quiet: true,
        fields: [{ name: "model", label: t("models.model"), dir: "ltr", maxlength: 200 }],
        run: async (values) => {
          const { data } = await request("POST", `/v1/models/providers/${p.id}/test`, { body: values });
          result.textContent = t("models.answered", { model: data.model });
        },
      }),
      offered("PATCH /v1/models/providers/{id}") && changeProvider(p, reload),
      offered("DELETE /v1/models/providers/{id}") && act(t("models.remove"), {
        danger: true, body: t("models.remove_body"),
        fields: [{ name: "confirm", label: t("models.also_stop"), type: "checkbox",
          required: false }],
        run: async ({ confirm }) => {
          if (!confirm) return removeRead(`/v1/models/providers/${p.id}`);
          const { etag } = await request("GET", `/v1/models/providers/${p.id}`);
          return request("DELETE", `/v1/models/providers/${p.id}?confirm=true`, { ifMatch: etag });
        },
        done: reload,
      })),
  ];
}

// A key typed here replaces the old one; left empty, the old one stays.
function changeProvider(p, reload) {
  return edit(t("more.change"), `/v1/models/providers/${p.id}`, {
    fields: (current) => [
      { name: "name", label: t("models.name"), value: current.name, maxlength: 200 },
      { name: "base_url", label: t("models.address"), dir: "ltr", required: false,
        value: current.base_url || "", maxlength: 500 },
      { name: "enabled", label: t("models.use_it"), type: "select",
        options: first([true, false], current.enabled).map((v) =>
          [String(v), t(v ? "more.yes" : "more.no")]) },
      { name: "api_key", label: t("models.key"), type: "password", required: false,
        hint: t("models.key_hint"), maxlength: 4096, dir: "ltr" },
    ],
    body: (values) => ({
      name: values.name, enabled: values.enabled === "true",
      ...(values.base_url ? { base_url: values.base_url } : {}),
      ...(values.api_key ? { key: values.api_key } : {}),
    }),
    done: reload,
  });
}

function addProvider(done) {
  return card(h("h3", null, t("models.add")), form({
    label: t("models.add"),
    fields: [
      { name: "option_id", label: t("models.service"), type: "select",
        options: choices("models.service_of", SERVICES) },
      { name: "name", label: t("models.name"), maxlength: 200 },
      { name: "kind", label: t("models.kind"), type: "select",
        options: choices("models.kind_of", KINDS) },
      { name: "base_url", label: t("models.address"), dir: "ltr", required: false, maxlength: 500 },
      { name: "api_key", label: t("models.key"), type: "password", hint: t("models.key_hint"),
        required: false, maxlength: 4096, dir: "ltr" },
    ],
    submit: async ({ api_key: key, base_url: address, ...values }) => {
      await request("POST", "/v1/models/providers", { body: {
        ...values, ...(address ? { base_url: address } : {}), ...(key ? { key } : {}),
      } });
      notice(t("more.saved"), "good");
      done();
    },
  }));
}

function jobRoute(r, reload) {
  return [
    h("h3", null, choice("models.role", r.role)),
    facts([[t("models.first"), name(`${providerName(r.primary.provider_id)} · ${r.primary.model}`)],
      [t("models.then"), (r.fallbacks || []).length
        ? name(r.fallbacks.map((f) => `${providerName(f.provider_id)} · ${f.model}`).join(", ")) : ""]]),
    row(offered("PATCH /v1/models/routes/{id}") && known.length
      ? edit(t("more.change"), `/v1/models/routes/${r.id}`, {
        fields: (current) => [
          { name: "provider_id", label: t("models.provider"), type: "select",
            options: first(known.map((p) => p.id), current.primary.provider_id)
              .map((id) => [id, providerName(id)]) },
          { name: "model", label: t("models.model"), value: current.primary.model, dir: "ltr",
            maxlength: 200 },
        ],
        body: (values) => ({ primary: values }),
        done: reload,
      }) : null,
    offered("DELETE /v1/models/routes/{id}") && act(t("models.remove"), {
      danger: true, body: t("models.remove_route"),
      run: () => removeRead(`/v1/models/routes/${r.id}`), done: reload,
    })),
  ];
}

function addRoute(done) {
  return card(h("h3", null, t("models.choose")), form({
    label: t("models.choose"),
    fields: [
      { name: "role", label: t("models.job"), type: "select", options: choices("models.role", ROLES) },
      { name: "provider_id", label: t("models.provider"), type: "select",
        options: known.map((p) => [p.id, p.name]) },
      { name: "model", label: t("models.model"), dir: "ltr", maxlength: 200 },
    ],
    submit: async (values) => {
      await request("POST", "/v1/models/routes", { body: {
        role: values.role, primary: { provider_id: values.provider_id, model: values.model },
      } });
      notice(t("more.saved"), "good");
      done();
    },
  }));
}

function budget(b, reload) {
  return [
    h("h3", null, t("models.limit_of", { money: money(b.limit_micros, b.currency),
      period: choice("models.period", b.period) })),
    facts([[t("models.job"), b.role ? choice("models.role", b.role) : t("models.all_jobs")],
      [t("models.at_limit"), choice("models.budget", b.action)],
      [t("models.warn_at"), `${b.warn_at_percent}%`]]),
    row(offered("PATCH /v1/models/budgets/{id}") && edit(t("more.change"),
      `/v1/models/budgets/${b.id}`, {
        fields: (current) => limitFields(current),
        body: limitBody,
        done: reload,
      }),
    offered("DELETE /v1/models/budgets/{id}") && act(t("models.remove"), {
      danger: true, body: t("models.remove_limit"),
      run: () => removeRead(`/v1/models/budgets/${b.id}`), done: reload,
    })),
  ];
}

function limitFields(b = {}) {
  return [
    { name: "amount", label: t("models.amount"), dir: "ltr", maxlength: 12,
      value: b.limit_micros ? String(b.limit_micros / 1e6) : "" },
    { name: "currency", label: t("models.currency"), dir: "ltr", value: b.currency || "USD",
      maxlength: 3 },
    { name: "period", label: t("models.every"), type: "select",
      options: choices("models.period", first(PERIODS, b.period || "month")) },
    { name: "action", label: t("models.at_limit"), type: "select",
      options: choices("models.budget", first(AT_LIMIT, b.action || "warn")) },
  ];
}

function limitBody({ amount, ...rest }) {
  const money = Number(amount);
  if (!(money > 0)) throw new Error(t("models.bad_amount"));
  return { ...rest, limit_micros: Math.round(money * 1e6) };
}

function addBudget(done) {
  return card(h("h3", null, t("models.add_limit")), form({
    label: t("models.add_limit"),
    fields: limitFields(),
    submit: async (values) => {
      await request("POST", "/v1/models/budgets", { body: limitBody(values) });
      notice(t("more.saved"), "good");
      done();
    },
  }));
}
