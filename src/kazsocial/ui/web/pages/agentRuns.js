// What the agent did and why: its steps, its tool calls, the model and the cost.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { t } from "../i18n.js";
import { badge, card, date, empty, heading, loaded, name, table } from "../parts.js";
import { both, choice, facts } from "./more.js";

const STATE = { succeeded: "good", failed: "danger", refused: "warning" };

// Cost is kept in millionths of a dollar.
const cost = (micros) => h("bdi", { dir: "ltr" }, `$${(micros / 1000000).toFixed(4)}`);
const state = (value) => badge(choice("runs.status", value), STATE[value]);

export function agentRuns() {
  return [heading(t("page.agent_runs")), h("p", null, t("runs.intro")), card(table({
    caption: t("page.agent_runs"), emptyText: t("runs.none"),
    load: async () => (await request("GET", "/v1/agent/runs?limit=50")).data,
    columns: [
      { label: t("runs.started"), cell: (r) => link(`/agent/runs/${r.id}`, date(r.started_at)) },
      { label: t("runs.status"), cell: (r) => state(r.status) },
      { label: t("runs.cost"), cell: (r) => cost(r.cost_micros) },
    ],
  }))];
}

export function agentRun({ id }) {
  return [heading(t("page.agent_run")), loaded(
    async () => {
      const at = `/v1/agent/runs/${encodeURIComponent(id)}`;
      const [run, steps, tools] = await Promise.all([request("GET", at),
        request("GET", `${at}/steps`), request("GET", `${at}/tool-calls`)]);
      return { run: run.data, steps: steps.data.items, asked: steps.data.asked, tools: tools.data };
    },
    ({ run, steps, asked, tools }) => {
      const models = [...new Set(steps.map((s) => s.model).filter(Boolean))];
      return [
        card(h("p", null, state(run.status)), facts([
          [t("runs.started"), date(run.started_at)],
          [t("runs.model"), models.length ? name(models.join(", ")) : ""],
          [t("runs.cost"), cost(run.cost_micros)],
          [t("runs.tokens"), `${run.usage.input_tokens} / ${run.usage.output_tokens}`],
          [t("runs.stopped_at"), run.limit_reached ? name(run.limit_reached) : ""],
        ])),
        card(h("h2", null, t("runs.asked")), asked.length
          ? h("ul", { class: "stack" }, asked.map((one) => h("li", null, both(one))))
          : empty(t("runs.not_asked"))),
        card(h("h2", null, t("runs.steps")), h("p", { class: "muted" }, t("runs.sources_hint")),
          steps.length ? h("ol", { class: "stack" }, steps.map((s) => h("li", { class: "row wrap" },
            badge(choice("runs.step", s.kind), s.error_code ? "danger" : ""),
            h("bdi", { dir: "auto" }, s.summary), s.model ? name(s.model) : null)))
            : empty()),
        card(h("h2", null, t("runs.tools")),
          tools.private_shown ? null : h("p", { class: "muted" }, t("runs.hidden")),
          tools.items.length ? h("ul", { class: "stack" }, tools.items.map((c) => h("li", null,
            facts([
              [t("runs.tool"), name(c.tool)],
              [t("runs.decision"), choice("runs.decided", c.decision)],
              [t("runs.result"), name(c.result_summary)],
              [t("runs.given"), c.arguments === null ? ""
                : h("bdi", { dir: "auto" }, typeof c.arguments === "string" ? c.arguments
                  : JSON.stringify(c.arguments))],
            ])))) : empty(t("runs.no_tools"))),
      ];
    })];
}
