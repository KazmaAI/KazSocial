import { h } from "../dom.js";
import { t } from "../i18n.js";
import { card, heading, name } from "../parts.js";
import { state } from "../state.js";

export function home() {
  return card(heading(t("page.home")),
    h("p", null, t("home.signed_in_as"), " ", name(state.member.display_name || state.member.email)));
}
