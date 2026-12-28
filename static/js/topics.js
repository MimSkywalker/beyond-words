// On a phone the row of topics moves sideways: show all of the chosen one, also when it is at the
// end, and all of the one that the keyboard reaches.
(() => {
  const row = document.querySelector("[data-topics]");
  if (!row) return;
  const show = (link, inline) => link?.scrollIntoView({ block: "nearest", inline });

  show(row.querySelector("[aria-current]"), "center");
  row.addEventListener("focusin", (event) => {
    // A click must not move the row under the finger.
    if (event.target.matches(":focus-visible")) show(event.target, "center");
  });
})();
