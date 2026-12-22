// The menu of small screens. Without this script its button stays hidden,
// and visitors use the same links in the footer.
(() => {
  const header = document.querySelector("[data-site-header]");
  const button = header?.querySelector("[data-menu-button]");
  if (!button) return;

  // The same width as "lg" in Tailwind, where the menu is a part of the header.
  const wideScreen = matchMedia("(min-width: 64rem)");
  const behind = document.querySelectorAll("body > main, body > footer");
  const isOpen = () => button.getAttribute("aria-expanded") === "true";

  function setOpen(open) {
    button.setAttribute("aria-expanded", String(open));
    button.setAttribute("aria-label", open ? button.dataset.close : button.dataset.open);
    header.toggleAttribute("data-menu-open", open);
    // The menu covers the page, so the keyboard and screen readers must not reach it.
    for (const element of behind) element.inert = open;
  }

  button.addEventListener("click", () => setOpen(!isOpen()));
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !isOpen()) return;
    setOpen(false);
    button.focus();
  });
  wideScreen.addEventListener("change", () => setOpen(false));
  // The "back" button of the browser can bring a page back with its menu still open.
  addEventListener("pagehide", () => setOpen(false));

  button.hidden = false;
})();
