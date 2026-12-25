// What the screens share. All of it is in memory and gone when the tab closes,
// except the ids of the organisations to choose from, which are no secret.

const ORGANISATIONS_KEY = "kazsocial.organisations";

export const state = {
  // "out", "in" (a member of an organisation), "choose" (signed in, none chosen).
  session: "out",
  member: null,
  // What the member may press, or null when that is not known.
  rights: null,
  // Where to go after signing in.
  after: "",
  // The second step of a sign-in that is under way.
  challenge: null,
  // A token from a mailed link, by the screen it was for.
  tokens: {},
  // True while something shown once is on the screen.
  holding: false,
  // Set by app.js.
  go: () => {},
  redraw: () => {},
  menuChanged: () => {},
  // Back from a platform's sign-in page with its code. Read here, before the accounts
  // screen takes the code out of the address bar and keeps it in memory.
  cameBack: location.pathname === "/network-accounts"
    && new URLSearchParams(location.search).has("code"),
  signOut: async () => {},
  signedIn: async () => {},
};

// A mailed link ends in #token=...: it is read once and taken out of the address bar.
export function takeToken() {
  if (!location.hash.startsWith("#token=")) return;
  try {
    state.tokens[location.pathname] = decodeURIComponent(location.hash.slice("#token=".length));
  } catch (broken) {
    delete state.tokens[location.pathname];
  }
  history.replaceState(null, "", location.pathname);
}

export function organisations() {
  try {
    const found = JSON.parse(sessionStorage.getItem(ORGANISATIONS_KEY) || "[]");
    return Array.isArray(found) ? found.filter((id) => typeof id === "string") : [];
  } catch (broken) {
    return [];
  }
}

export function keepOrganisations(ids) {
  try {
    sessionStorage.setItem(ORGANISATIONS_KEY, JSON.stringify(ids || []));
  } catch (refused) {
    // The browser keeps nothing: the person signs in again to choose.
  }
}
