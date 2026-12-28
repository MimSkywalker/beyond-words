// The column beside a text: marks the section that is being read, and keeps the whole column in
// view if it fits in the window. Without this script the author goes behind the other boxes.
(() => {
  const column = document.querySelector("[data-side-column]");
  if (!column) return;

  const MARGIN = 24;
  // A heading counts as being read a little before it reaches the top of the window.
  const READING_LINE = 140;
  const links = [...column.querySelectorAll("[data-toc] a")];
  const headings = links.map((link) => document.getElementById(link.hash && decodeURIComponent(link.hash.slice(1))));
  let current = null;

  function checkFit() {
    column.toggleAttribute("data-fits", true);
    column.toggleAttribute("data-fits", column.offsetHeight + 2 * MARGIN <= innerHeight);
  }

  function markCurrent() {
    const passed = headings.filter((heading) => heading?.getBoundingClientRect().top <= READING_LINE);
    const link = links[Math.max(0, passed.length - 1)];
    if (!link || link === current) return;
    current?.removeAttribute("aria-current");
    link.setAttribute("aria-current", "true");
    current = link;

    // A long list of contents scrolls in its own box, and must not move the page.
    const list = link.closest("[data-toc]");
    const box = list.getBoundingClientRect();
    const place = link.getBoundingClientRect();
    if (place.top < box.top) list.scrollTop -= box.top - place.top;
    if (place.bottom > box.bottom) list.scrollTop += place.bottom - box.bottom;
  }

  checkFit();
  markCurrent();
  addEventListener("scroll", markCurrent, { passive: true });
  addEventListener("resize", () => {
    checkFit();
    markCurrent();
  });
  // The fonts change the height of the boxes.
  document.fonts.ready.then(checkFit);
})();
