// The words of one language at a time, from lang/en.json or lang/ar.json.

const LANG_KEY = "kazsocial.lang";
let words = {};
let current = "en";

export function language() {
  return current;
}

export function chosen() {
  return document.documentElement.getAttribute("lang") === "ar" ? "ar" : "en";
}

export async function setLanguage(next, remember) {
  const response = await fetch(`/app/lang/${next}.json`);
  if (!response.ok) throw new Error("words");
  words = await response.json();
  current = next;
  document.documentElement.setAttribute("lang", next);
  document.documentElement.setAttribute("dir", next === "ar" ? "rtl" : "ltr");
  if (!remember) return;
  try {
    localStorage.setItem(LANG_KEY, next);
  } catch (refused) {
    // The browser keeps nothing: the choice lasts until the page is closed.
  }
}

export function has(key) {
  return Object.hasOwn(words, key);
}

export function t(key, values) {
  const found = has(key) ? words[key] : key;
  return found.replace(/\{(\w+)\}/g, (whole, name) => (values && name in values ? values[name] : whole));
}
