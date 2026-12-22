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
