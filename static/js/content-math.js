// Draw the formulas of a text. The server leaves their LaTeX source inside these elements.
for (const element of document.querySelectorAll(".math-inline, .math-block")) {
  try {
    katex.render(element.textContent, element, {
      displayMode: element.classList.contains("math-block"),
      trust: false,
      strict: false,
      // A wrong formula shows its source in the accent color of the site.
      throwOnError: false,
      errorColor: "#f0803c",
    });
  } catch (error) {
    // The source stays visible.
    console.error(error);
  }
}

// A formula inside a line can be wider than a small screen. Then it scrolls in its own box.
// This is not the rule for all of them, because such a box moves the formula off its line.
function fitFormulas() {
  for (const element of document.querySelectorAll(".math-inline")) {
    element.classList.remove("math-wide");
    const room = element.parentElement.closest("p, li, td, th, div, figcaption, h2, h3, h4")?.clientWidth;
    element.classList.toggle("math-wide", element.getBoundingClientRect().width > room);
  }
}

fitFormulas();
document.fonts.ready.then(fitFormulas);
addEventListener("resize", fitFormulas);
