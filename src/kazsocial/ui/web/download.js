// A file the server gives back to a POST: taken once and handed to the browser to save.
// request() reads JSON only, so this is the one other call. Nothing is sent again.

import { Failure } from "./api.js";
import { language, t } from "./i18n.js";

export async function download(path, body, filename) {
  let response;
  let file;
  try {
    response = await fetch(path, {
      method: "POST", credentials: "same-origin", redirect: "error",
      headers: {
        "content-type": "application/json", "accept-language": language(),
        "idempotency-key": crypto.randomUUID(),
      },
      body: JSON.stringify(body),
    });
    if (response.ok) file = await response.blob();
  } catch (broken) {
    throw new Failure({ code: "network", unknown: true });
  }
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new Failure({
      status: response.status, code: problem.code, title: problem.title || t("error.generic"),
      detail: problem.detail,
    });
  }
  const address = URL.createObjectURL(file);
  const anchor = document.createElement("a");
  anchor.setAttribute("href", address);
  anchor.setAttribute("download", filename);
  anchor.click();
  URL.revokeObjectURL(address);
}
