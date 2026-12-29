// The column beside a text: marks the section that is being read, and keeps it in view in the list
// of contents, which scrolls in its own box when it is long.
(() => {
  const list = document.querySelector("[data-side-column] [data-toc]");
  if (!list) return;

  // A heading counts as being read a little before it reaches the top of the window.
  const READING_LINE = 140;
  const links = [...list.querySelectorAll("a")];
  const headings = links.map((link) => document.getElementById(link.hash && decodeURIComponent(link.hash.slice(1))));
  let current = null;

  // Only the list moves, never the page. The sections before and after stay in view too.
  function showCurrent() {
    const box = list.getBoundingClientRect();
    const place = current.getBoundingClientRect();
    const margin = Math.min(place.height, (box.height - place.height) / 2);
    if (place.top < box.top + margin) list.scrollTop -= box.top + margin - place.top;
    else if (place.bottom > box.bottom - margin) list.scrollTop += place.bottom - box.bottom + margin;
  }

  function markCurrent() {
    const passed = headings.filter((heading) => heading?.getBoundingClientRect().top <= READING_LINE);
    const link = links[Math.max(0, passed.length - 1)];
    if (link === current) return;
    current?.removeAttribute("aria-current");
    link.setAttribute("aria-current", "true");
    current = link;
    showCurrent();
  }

  function update() {
    markCurrent();
    showCurrent();
  }

  update();
  addEventListener("scroll", markCurrent, { passive: true });
  addEventListener("resize", update);
  // The fonts change the height of the list.
  document.fonts.ready.then(update);
})();
