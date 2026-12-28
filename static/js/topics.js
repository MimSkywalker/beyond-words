// On a phone the row of topics moves sideways: show the chosen one, also when it is at the end.
(() => {
  const chosen = document.querySelector("[data-topics] [aria-current]");
  chosen?.scrollIntoView({ block: "nearest", inline: "center" });
})();
