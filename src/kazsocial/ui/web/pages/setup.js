// The first use: what is still to set up, in order, each step read from the server with
// one link, then a try with a made-up message, and at the end "Start".
// Opening this page changes nothing and sends nothing.

import { request } from "../api.js";
import { h, link } from "../dom.js";
import { language, t } from "../i18n.js";
import { badge, card, form, heading, loaded, notice } from "../parts.js";
import { state } from "../state.js";
import { act, both, choice, row } from "./more.js";

// The steps the server answers for, and the screen each is done on.
const WHERE = {
  model: "/models", account: "/network-accounts", chat_app: "/channels",
  documents: "/knowledge", voice: "/behaviour/personas", approvers: "/members",
};

// A step the agent works without: the web queue is enough for approvals.
const OPTIONAL = ["chat_app"];
const todo = (step) => step.done === false && !OPTIONAL.includes(step.id);

const read = async () => ({
  steps: (await request("GET", "/v1/setup", { quiet: true })).data.items,
  stops: await stops(),
});

// Null when this person may not see what is stopped.
async function stops() {
  try {
    const { data } = await request("GET", "/v1/kill-switches", { quiet: true });
    return data.items.filter((item) => item.scope === "tenant");
  } catch (failure) {
    return null;
  }
}

// Set up and started: the menu entry goes away. The page stays at its address.
export async function setupDone() {
  try {
    const found = await read();
    return !found.steps.some(todo) && !found.stops?.length;
  } catch (failure) {
    return false;
  }
}

export function setup() {
  const box = h("div", { class: "stack" });
  const draw = () => box.replaceChildren(loaded(read, (found) => [
    h("ul", { class: "stack" }, found.steps.filter((s) => WHERE[s.id]).map(step)),
    trial(true),
    start(found, () => {
      state.menuChanged();
      draw();
    })]));
  draw();
  return [heading(t("page.setup")), h("p", null, t("setup.intro")), box];
}

function step({ id, done }) {
  const left = OPTIONAL.includes(id) ? "optional" : "todo";
  const known = done === true ? "done" : done === false ? left : "unknown";
  return h("li", { class: "card stack" },
    row(h("h2", null, t(`setup.step.${id}`)),
      badge(t(`setup.state.${known}`), done === true ? "good" : known === "optional" ? "" : "warning")),
    h("p", null, t(`setup.why.${id}`)),
    h("p", null, link(WHERE[id], t(`setup.open.${id}`))));
}

// The whole answer, when the server can write one. It sends nothing.
async function answerTo(text) {
  let data;
  try {
    ({ data } = await request("POST", "/v1/agent/try", { body: { text }, quiet: true }));
  } catch (failure) {
    if (failure.status === 501) return [];
    return [h("p", { class: "notice warning" }, failure.words)];
  }
  if (data.failed) return [h("p", { class: "notice warning" }, t("try.failed"))];
  const why = (data.needs_person || "").split(" | ");
  return [h("h3", null, t("try.answer")),
    h("p", { class: "words", dir: "auto" }, data.answer),
    data.sources.length
      ? h("p", { class: "muted", dir: "auto" }, t("try.sources"), " ", data.sources.join("، "))
      : null,
    data.needs_person ? h("p", { class: "notice" }, t("try.person"), " ",
      (language() === "ar" && why[1]) || why[0]) : null,
    h("p", { class: "muted" }, t("try.nothing_sent"))];
}

export function trial(whole = false) {
  const out = h("div", { class: "stack", role: "status" });
  return card(h("h2", null, t("setup.try")), h("p", null, t("setup.try_body")), form({
    label: t("setup.try_button"),
    fields: [{ name: "text", label: t("setup.try_text"), type: "textarea", maxlength: 4000 }],
    submit: async (values) => {
      const { data } = await request("POST", "/v1/moderation/try", { body: values });
      out.replaceChildren(h("p", null, choice("setup.verdict", data.action)),
        h("ul", null, (data.reasons || []).map((reason) => h("li", null, both(reason)))),
        ...(whole ? await answerTo(values.text) : []));
    },
  }), out);
}

function start({ steps, stops: held }, reload) {
  if (held === null) return card(h("h2", null, t("setup.start")), h("p", null, t("setup.no_start")));
  const missing = steps.filter(todo).length;
  if (held.length) {
    return card(h("h2", null, t("setup.start")), h("p", null, t("setup.held")),
      missing ? h("p", { class: "notice warning" }, t("setup.missing", { count: missing })) : "",
      row(act(t("setup.start_button"), {
        body: t("setup.start_body"), quiet: true,
        run: async () => {
          for (const item of held) {
            await request("POST", `/v1/kill-switches/${item.id}/release`,
              { body: { reason: t("setup.start_reason") } });
          }
          notice(t("setup.started"), "good");
        },
        done: reload,
      })));
  }
  return card(h("h2", null, t("setup.start")),
    h("p", null, t(missing ? "setup.not_held" : "setup.running")),
    row(act(t("setup.hold_button"), {
      body: t("setup.hold_body"), danger: true, quiet: true,
      run: async () => {
        await request("POST", "/v1/kill-switches/engage",
          { body: { reason: t("setup.hold_reason") } });
        notice(t("setup.holding"), "warning");
      },
      done: reload,
    })));
}
