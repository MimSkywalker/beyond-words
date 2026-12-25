// The script of Django writes "1 of 4 selected" with Latin digits after every click.
// Replace it with the text of our template, templates/admin/actions.html.
"use strict";

{
  const counter = document.querySelector(".action-counter[data-text]");

  const write = () => {
    const count = document.querySelectorAll("input.action-select:checked").length;
    const digits = count.toLocaleString(document.documentElement.lang, { useGrouping: false });
    const text = counter.dataset.text.replace("#", digits);
    // Writing the same text again would call this function forever.
    if (counter.textContent !== text) {
      counter.textContent = text;
    }
  };

  if (counter) {
    write();
    new MutationObserver(write).observe(counter, { childList: true });
  }
}
