// The chat apps the organisation connected, and connecting the Telegram bot.

import { may } from "../rights.js";
import { request } from "../api.js";
import { h, link } from "../dom.js";
import { t } from "../i18n.js";
import { badge, card, form, heading, name, notice } from "../parts.js";
import { act, choice, facts, records, row, section } from "./more.js";

export function chat() {
  const list = h("div", { class: "stack" });
  const draw = () => list.replaceChildren(section(t("bots.yours"), "/v1/channels", (data) => records(
    data.items, (bot) => one(bot, draw), t("bots.none"))));
  draw();
  return [heading(t("page.chat_apps")), h("p", null, t("bots.intro")), list,
    may("channel.manage") ? connect(draw) : null,
    card(h("h2", null, t("bots.members")), h("p", null, t("bots.members_body")),
      h("p", null, link("/me/chat-apps", t("bots.link_mine"))))];
}

function one(bot, reload) {
  const health = h("p", { role: "status" });
  return [
    row(h("h3", null, name(bot.name)), badge(bot.enabled ? t("bots.on") : t("bots.off"),
      bot.enabled ? "good" : "warning")),
    facts([
      [t("bots.app"), choice("chat", bot.kind)],
      [t("bots.bot"), bot.bot_identity ? name(bot.bot_identity) : ""],
    ]),
    health,
    row(
      may("channel.manage") && act(t("bots.test"), {
        body: t("bots.test_body"), quiet: true,
        run: async () => {
          const { data } = await request("POST", `/v1/channels/${bot.id}/test`);
          health.textContent = data.ok ? t("bots.works")
            : `${t("bots.broken")} ${(data.problems || []).join(" ")}`;
        },
      }),
      may("channel.manage") && act(t("bots.remove"), {
        body: t("bots.remove_body"), danger: true,
        run: () => request("DELETE", `/v1/channels/${bot.id}`),
        done: reload,
      })),
  ];
}

function connect(done) {
  return card(h("h2", null, t("bots.connect")),
    h("ol", null, ["bots.step.father", "bots.step.new", "bots.step.paste"]
      .map((key) => h("li", null, t(key)))),
    form({
      label: t("bots.connect_button"),
      fields: [
        { name: "name", label: t("bots.name"), maxlength: 100 },
        { name: "token", label: t("bots.token"), type: "password", hint: t("bots.token_hint"),
          maxlength: 4096, dir: "ltr" },
      ],
      submit: async (values) => {
        try {
          await request("POST", "/v1/channels", { body: {
            kind: "telegram", adapter: "channel.telegram", name: values.name,
            secrets: { bot_token: values.token },
          } });
        } catch (failure) {
          if (failure.status === 409) throw new Error(t("bots.refused"));
          throw failure;
        }
        notice(t("bots.connected"), "good");
        done();
      },
    }));
}
