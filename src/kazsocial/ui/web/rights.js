// Which buttons to show. It only saves a person a refusal: the server asks again at
// every change. When the rights could not be read, everything is shown.

import { state } from "./state.js";

export const may = (right) => !state.rights || state.rights.has(right);

const CHANGES = [
  [/^\/v1\/(personas|stances|brand-voices|blackout-periods|quiet-hours|occasions)/,
    "behaviour.manage"],
  [/^\/v1\/(posting-caps|engagement-rules)/, "behaviour.manage"],
  [/^\/v1\/subject-policies/, "stance.manage"],
  [/^\/v1\/(blocklists|moderation)/, "moderation.manage"],
  [/^\/v1\/(approval-policies|circuits)/, "approval_policy.manage"],
];

export function mayChange(path) {
  const found = CHANGES.find(([pattern]) => pattern.test(path));
  return !found || may(found[1]);
}
