// Sets the theme and the direction before anything is painted.
(function () {
  var theme = null;
  var lang = null;
  try {
    theme = localStorage.getItem("kazsocial.theme");
    lang = localStorage.getItem("kazsocial.lang");
  } catch (refused) {
    // The browser keeps nothing: the computer's own settings are used.
  }
  var dark = theme ? theme === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  var arabic = lang ? lang === "ar" : (navigator.language || "").toLowerCase().indexOf("ar") === 0;
  var root = document.documentElement;
  root.setAttribute("data-theme", dark ? "dark" : "light");
  root.setAttribute("lang", arabic ? "ar" : "en");
  root.setAttribute("dir", arabic ? "rtl" : "ltr");
})();
