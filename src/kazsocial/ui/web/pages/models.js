// The model providers, which model does which job, and what they cost.

import { request } from "../api.js";
import { h } from "../dom.js";
import { t } from "../i18n.js";
import { badge, card, form, heading, name, notice } from "../parts.js";
import {
  act, choice, choices, facts, offered, records, row, section, shortId,
} from "./more.js";

const ROLES = ["drafting", "replying", "classification", "embeddings", "reranking", "moderation",
  "translation", "vision", "speech_to_text", "text_to_speech", "image_generation", "summarisation",
  "extraction", "reviewing", "judging", "agent", "ocr"];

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
    facts([[t("models.kind"), name(p.kind)], [t("models.address"), p.base_url ? name(p.base_url) : ""],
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
      offered("DELETE /v1/models/providers/{id}") && act(t("models.remove"), {
        danger: true, body: t("models.remove_body"),
        run: () => request("DELETE", `/v1/models/providers/${p.id}`), done: reload,
      })),
  ];
}

function addProvider(done) {
  return card(h("h3", null, t("models.add")), form({
    label: t("models.add"),
    fields: [
      { name: "name", label: t("models.name"), maxlength: 100 },
      { name: "kind", label: t("models.kind"), dir: "ltr", maxlength: 60 },
      { name: "base_url", label: t("models.address"), dir: "ltr", required: false, maxlength: 500 },
      { name: "api_key", label: t("models.key"), type: "password", hint: t("models.key_hint"),
        maxlength: 4096, dir: "ltr" },
    ],
    submit: async (values) => {
      await request("POST", "/v1/models/providers", { body: values });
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
    offered("DELETE /v1/models/routes/{id}") && row(act(t("models.remove"), {
      danger: true, body: t("models.remove_route"),
      run: () => request("DELETE", `/v1/models/routes/${r.id}`), done: reload,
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
    offered("DELETE /v1/models/budgets/{id}") && row(act(t("models.remove"), {
      danger: true, body: t("models.remove_limit"),
      run: () => request("DELETE", `/v1/models/budgets/${b.id}`), done: reload,
    })),
  ];
}

function addBudget(done) {
  return card(h("h3", null, t("models.add_limit")), form({
    label: t("models.add_limit"),
    fields: [
      { name: "amount", label: t("models.amount"), dir: "ltr", maxlength: 12 },
      { name: "currency", label: t("models.currency"), dir: "ltr", value: "USD", maxlength: 3 },
      { name: "period", label: t("models.every"), type: "select",
        options: choices("models.period", ["daily", "monthly"]) },
      { name: "action", label: t("models.at_limit"), type: "select",
        options: choices("models.budget", ["warn", "stop"]) },
    ],
    submit: async (values) => {
      const amount = Number(values.amount);
      if (!(amount > 0)) throw new Error(t("models.bad_amount"));
      await request("POST", "/v1/models/budgets", { body: {
        limit_micros: Math.round(amount * 1e6), currency: values.currency,
        period: values.period, action: values.action,
      } });
      notice(t("more.saved"), "good");
      done();
    },
  }));
}
