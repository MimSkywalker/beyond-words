// Draw the diagrams of a text. The server leaves their source in <pre class="mermaid">.
import mermaid from "../vendor/mermaid/mermaid.esm.min.mjs";

const GRAY = "#bec5ca";
const PEACH = "#f6d9c8";
const ORANGE = "#f0803c";
const BACKGROUND = "#f8f7f4";
const TEXT = "#444441";
const CARD = "#ffffff";
const BORDER = "#e4e5e2";
// Mermaid makes its own colors, some of them green, for everything that is not set here.
const SERIES = [PEACH, GRAY, CARD, ORANGE, BORDER, BACKGROUND];

function series(name, count, colors = SERIES, first = 0) {
  return Object.fromEntries(
    Array.from({ length: count }, (_, index) => [`${name}${index + first}`, colors[index % colors.length]]),
  );
}

const themeVariables = {
  background: BACKGROUND,
  primaryColor: CARD,
  primaryTextColor: TEXT,
  primaryBorderColor: TEXT,
  secondaryColor: PEACH,
  secondaryTextColor: TEXT,
  secondaryBorderColor: ORANGE,
  tertiaryColor: BACKGROUND,
  tertiaryTextColor: TEXT,
  tertiaryBorderColor: GRAY,
  lineColor: TEXT,
  textColor: TEXT,
  mainBkg: CARD,
  nodeBorder: TEXT,
  clusterBkg: BACKGROUND,
  clusterBorder: GRAY,
  edgeLabelBackground: BACKGROUND,
  titleColor: TEXT,
  noteBkgColor: PEACH,
  noteTextColor: TEXT,
  noteBorderColor: ORANGE,
  errorBkgColor: PEACH,
  errorTextColor: TEXT,
  activationBkgColor: PEACH,
  activationBorderColor: TEXT,
  pieStrokeColor: TEXT,
  pieOuterStrokeColor: TEXT,
  pieOpacity: "1",
  ...series("pie", 12, SERIES, 1),
  // These also color the lines of a mind map, so no color here is as light as the page.
  ...series("cScale", 12, [PEACH, GRAY, ORANGE]),
  ...series("cScaleLabel", 12, [TEXT]),
  ...series("cScaleInv", 12, [TEXT]),
  ...series("cScalePeer", 12, [TEXT]),
  ...series("fillType", 8),
  ...series("git", 8, [ORANGE, GRAY, PEACH, TEXT]),
  ...series("gitInv", 8, [TEXT]),
  ...series("gitBranchLabel", 8, [TEXT, TEXT, TEXT, CARD]),
};

// Shabnam has almost no IPA signs, so EB Garamond comes right after it, as in the texts.
const fontFamily = getComputedStyle(document.body).fontFamily.replace(
  /"?Shabnam"?(?!, "EB Garamond")/,
  '$&, "EB Garamond"',
);

// This must run before anything waits: without it, Mermaid starts by itself when the page
// is loaded, with its own colors and font.
mermaid.initialize({
  startOnLoad: false,
  securityLevel: "strict",
  suppressErrorRendering: true,
  theme: "base",
  look: "classic",
  fontFamily,
  // Short labels get small boxes, so that a row of five fits in the width of a text.
  flowchart: { minNodeWidth: 56, wrappingWidth: 200, rankSpacing: 44, diagramPadding: 1 },
  themeVariables: { ...themeVariables, fontFamily },
});

async function draw() {
  const sources = [...document.querySelectorAll("pre.mermaid")];
  // Mermaid measures the labels to size the boxes, so the font must be there first.
  const text = sources.map((source) => source.textContent).join(" ");
  await Promise.all(
    ["400", "700"].map((weight) => document.fonts.load(`${weight} 16px ${fontFamily}`, text)),
  );

  // Labels are measured here and not in their own place, which can be a closed callout.
  const workbench = document.createElement("div");
  workbench.className = "mermaid-diagram mermaid-workbench";
  workbench.dir = "ltr";
  document.body.append(workbench);
  for (const [index, source] of sources.entries()) {
    try {
      const { svg } = await mermaid.render(`diagram-${index + 1}`, source.textContent, workbench);
      const diagram = document.createElement("div");
      diagram.className = "mermaid-diagram";
      diagram.dir = "ltr";
      diagram.innerHTML = svg;
      // Mermaid shrinks a wide diagram until nobody can read it. Here it may shrink only a
      // little, and then the box around it scrolls.
      const drawing = diagram.querySelector("svg");
      const { width } = drawing.viewBox.baseVal;
      drawing.style.width = `${width}px`;
      drawing.style.minWidth = `${width * 0.85}px`;
      drawing.style.maxWidth = "100%";
      source.replaceWith(diagram);
      // A diagram that goes from right to left also starts at its right side.
      if (/^\s*(?:flowchart|graph)\s+RL\b/m.test(source.textContent)) {
        diagram.scrollLeft = diagram.scrollWidth;
      }
    } catch (error) {
      // The source stays visible, so that Fateme can find the mistake.
      const code = document.createElement("code");
      code.textContent = source.textContent;
      source.replaceChildren(code);
      source.classList.add("mermaid-error");
      console.warn(error);
    }
  }
  workbench.remove();
  document.documentElement.dataset.diagrams = "ready";
  document.dispatchEvent(new Event("diagrams-ready"));
}

draw();
