// The boxes of a text that can be wider than the screen: tables, code, formulas and diagrams.
// A box that really scrolls gets a fade on every side with more content (the fade is in
// input.css), a place in the Tab order, and a name for screen readers.
{
  const { dataset } = document.currentScript;
  const NAMES = {
    ".table-box": dataset.table,
    "pre:not(.mermaid), .mermaid-error": dataset.code,
    ".math-block, .math-inline": dataset.formula,
    ".mermaid-diagram:not(.mermaid-workbench)": dataset.diagram,
  };
  const FADE = 40;
  const REM = parseFloat(getComputedStyle(document.documentElement).fontSize);
  // The width for the text of a cell, if it has that much text. Under the first width a column
  // breaks into one word per line. Then every column gets the second one, and the table scrolls.
  const NARROW = 5.75 * REM;
  const COMFORTABLE = 9 * REM;

  // The width of each table box when its columns were last measured.
  const measured = new WeakMap();

  const widths = (cells) => cells.map((cell) => cell.getBoundingClientRect().width);

  function widenColumns(box) {
    const table = box.querySelector("table");
    const cells = [...(table?.rows[0]?.cells ?? [])];
    if (!cells.length || measured.get(box) === box.clientWidth) return;
    measured.set(box, box.clientWidth);

    const { scrollLeft } = box;
    cells.forEach((cell) => (cell.style.minWidth = ""));
    const now = widths(cells);
    Object.assign(table.style, { minWidth: "0", width: "max-content" });
    const full = widths(cells);
    Object.assign(table.style, { minWidth: "", width: "" });

    const style = getComputedStyle(cells[0]);
    const padding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
    const isNarrow = (width, index) => width < Math.min(full[index], NARROW + padding) - 1;
    if (now.some(isNarrow)) {
      cells.forEach((cell, index) => {
        cell.style.minWidth = `${Math.min(full[index], COMFORTABLE + padding)}px`;
      });
    }
    box.scrollLeft = scrollLeft;
  }

  // Tell the styles which part of the content is in view, and how much is hidden on each side.
  function placeFade(box) {
    const content = box.firstElementChild;
    if (!content) return;
    const hidden = box.scrollWidth - box.clientWidth;
    // From right to left, the scroll position goes from zero down.
    const isRtl = getComputedStyle(box).direction === "rtl";
    const onLeft = isRtl ? hidden + box.scrollLeft : box.scrollLeft;
    const start = box.getBoundingClientRect().left + box.clientLeft - content.getBoundingClientRect().left;
    const fade = (distance) => `${Math.max(0, Math.min(FADE, Math.round(distance)))}px`;
    content.style.setProperty("--view-start", `${start}px`);
    content.style.setProperty("--view-end", `${start + box.clientWidth}px`);
    content.style.setProperty("--fade-start", fade(onLeft));
    content.style.setProperty("--fade-end", fade(hidden - onLeft));
  }

  function update(box, name) {
    // Some browsers measure nothing in a closed callout. Then this runs again when it opens.
    if (box.matches(".table-box") && box.clientWidth) widenColumns(box);
    const scrolls = box.clientWidth > 0 && box.scrollWidth > box.clientWidth + 1;
    if (scrolls !== box.hasAttribute("data-scrolls")) {
      box.toggleAttribute("data-scrolls", scrolls);
      const attributes = { tabindex: "0", role: "group", "aria-label": name };
      for (const [key, value] of Object.entries(attributes)) {
        if (scrolls) box.setAttribute(key, value);
        else box.removeAttribute(key);
      }
    }
    if (scrolls) placeFade(box);
  }

  const names = new Map();
  const updateAll = () => names.forEach((name, box) => update(box, name));
  // A new width of the screen, a font that has arrived, a callout that opens.
  const observer = new ResizeObserver((entries) => {
    for (const box of new Set(entries.map(({ target }) => (names.has(target) ? target : target.parentElement)))) {
      if (names.has(box)) update(box, names.get(box));
    }
  });

  function watchAll() {
    for (const [selector, name] of Object.entries(NAMES)) {
      for (const box of document.querySelectorAll(`.prose :is(${selector})`)) {
        if (names.has(box)) continue;
        names.set(box, name);
        box.addEventListener("scroll", () => box.hasAttribute("data-scrolls") && placeFade(box), {
          passive: true,
        });
        observer.observe(box);
        if (box.firstElementChild) observer.observe(box.firstElementChild);
        update(box, name);
      }
    }
  }

  watchAll();
  // The diagrams come later, in the place of their source.
  document.addEventListener("diagrams-ready", watchAll);
  document.fonts.ready.then(() => {
    names.forEach((_name, box) => measured.delete(box));
    updateAll();
  });
}
