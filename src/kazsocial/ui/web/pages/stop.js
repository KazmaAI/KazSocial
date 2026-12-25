// Stopping everything: always one press and one confirmation away.

import { request } from "../api.js";
import { t } from "../i18n.js";
import { dialog, notice } from "../parts.js";
import { state } from "../state.js";

export function stopDialog() {
  dialog({
    title: t("stop.title"),
    body: t("stop.body"),
    danger: true,
    label: t("stop.confirm"),
    fields: [
      { name: "reason", label: t("stop.reason"), type: "textarea", maxlength: 500 },
      { name: "sure", label: t("stop.sure"), type: "checkbox" },
    ],
    submit: async ({ reason }) => {
      await request("POST", "/v1/kill-switches/engage", { body: { reason: reason.trim() } });
      notice(t("stop.done"), "warning");
      state.redraw();
    },
  });
}
