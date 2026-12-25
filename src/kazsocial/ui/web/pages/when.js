// Times in a workspace's own zone, not the browser's.

import { request } from "../api.js";
import { h } from "../dom.js";
import { language } from "../i18n.js";

const here = () => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

// The zone of the account's workspace. A member who may not see the schedule chooses
// in the browser's own zone, and the field says which.
export async function zoneOf(account) {
  try {
    const { data } = await request("GET",
      `/v1/schedules/calendar?account_id=${account}&limit=1`, { quiet: true });
    return data.timezone || here();
  } catch (failure) {
    if (failure.status !== 403) throw failure;
    return here();
  }
}

// What a clock in the zone shows at this instant, as if it were UTC.
function wall(instant, zone) {
  const part = {};
  for (const { type, value } of new Intl.DateTimeFormat("en-GB", {
    timeZone: zone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit",
  }).formatToParts(instant)) part[type] = value;
  return Date.UTC(part.year, part.month - 1, part.day, part.hour, part.minute);
}

// "2026-01-31T09:30" read on a clock in the zone, as an instant the server takes.
export function inZone(local, zone) {
  const asked = Date.parse(`${local.slice(0, 16)}:00Z`);
  let found = asked - (wall(asked, zone) - asked);
  found = asked - (wall(found, zone) - found);
  return new Date(found).toISOString();
}

// An instant as the value of a datetime-local field, on a clock in the zone.
export function localIn(value, zone) {
  return new Date(wall(new Date(value), zone)).toISOString().slice(0, 16);
}

export function dateIn(value, zone) {
  if (!value) return "";
  const style = language() === "ar" ? "ar-u-ca-gregory-nu-latn" : "en-GB";
  return h("time", { datetime: value }, new Intl.DateTimeFormat(style,
    { dateStyle: "medium", timeStyle: "short", timeZone: zone }).format(new Date(value)));
}
