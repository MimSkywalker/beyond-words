// On a phone the row of topics moves sideways: show all of the chosen one, also when it is at the
// end, and all of the one that the keyboard reaches.
(() => {
  const show = (link) => link?.scrollIntoView({ block: "nearest", inline: "center" });
  const showChosen = () => show(document.querySelector("[data-topics] [aria-current]"));

  showChosen();
  // live-list.js puts a new row in the place of the old one.
  document.addEventListener("live-list-changed", showChosen);
  document.addEventListener("focusin", ({ target }) => {
    // A click must not move the row under the finger.
    if (target.matches("[data-topics] a:focus-visible")) show(target);
  });
})();
