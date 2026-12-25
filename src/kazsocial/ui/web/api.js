// Every call to /v1 goes through request(). Nothing is ever sent again by itself.

import { has, language, t } from "./i18n.js";

export class Failure extends Error {
  constructor({ status = 0, code = "", title = "", detail = "", optionId = "", unknown = false }) {
    super(code || title);
    Object.assign(this, { status, code, title, detail, optionId, unknown });
  }

  // What the reader is told.
  get words() {
    if (this.unknown) return t("error.unknown_outcome");
    if (has(`error.code.${this.code}`)) return t(`error.code.${this.code}`);
    if (this.status === 501) return t("error.not_built");
    if (this.status === 0) return t("error.network");
    return [this.title, this.detail].filter(Boolean).join(" ") || t("error.generic");
  }
}

// The key of a POST whose outcome is not known, so that the person's own second
// try is recognised by the server as the same one.
const unanswered = new Map();
let lost = () => {};

export function onLostSession(handler) {
  lost = handler;
}

export async function request(method, path, { body, ifMatch, quiet = false } = {}) {
  const change = method !== "GET";
  const headers = { accept: "application/json", "accept-language": language() };
  const sent = body === undefined ? undefined : JSON.stringify(body);
  if (sent !== undefined) headers["content-type"] = "application/json";
  if (ifMatch) headers["if-match"] = ifMatch;
  const attempt = method === "POST" ? `${path}\n${sent || ""}` : "";
  if (attempt) headers["idempotency-key"] = unanswered.get(attempt) || crypto.randomUUID();
  const unknown = (status) => {
    if (attempt) unanswered.set(attempt, headers["idempotency-key"]);
    return new Failure({ status, code: status ? "" : "network", unknown: change });
  };

  let response;
  let data = null;
  try {
    response = await fetch(path, {
      method, headers, body: sent, credentials: "same-origin", redirect: "error",
    });
    if (response.status !== 204 && response.status !== 304) data = await response.json();
  } catch (broken) {
    // No answer, or half of one: a change may or may not have happened.
    if (!response || response.ok || response.status >= 500) throw unknown(0);
  }
  if (response.ok) {
    unanswered.delete(attempt);
    return { data, etag: response.headers.get("etag"), status: response.status };
  }
  const problem = data || {};
  if (change && response.status >= 500 && response.status !== 501) throw unknown(response.status);
  unanswered.delete(attempt);
  const failure = new Failure({
    status: response.status, code: problem.code, title: problem.title,
    detail: problem.detail, optionId: problem.option_id,
  });
  if (!quiet && (failure.code === "no_session" || failure.code === "no_organisation"
      || failure.code === "not_a_member")) lost(failure);
  throw failure;
}
