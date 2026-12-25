// Every element is made here. A string is always put in as text.

// A link leads to a screen of this site, never anywhere else.
const SAFE_LINK = /^(\/(?![/\\])|#)/;

export function h(tag, attributes, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "text") node.textContent = value;
    else if (name === "href" && !SAFE_LINK.test(value)) throw new Error("only this site is linked");
    else node.setAttribute(name, value === true ? "" : String(value));
  }
  node.append(...children.flat().filter((c) => c !== undefined && c !== null && c !== false));
  return node;
}

export function link(path, text, attributes) {
  return h("a", { href: path, "data-link": true, ...attributes }, text);
}
