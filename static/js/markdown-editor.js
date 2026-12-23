// The Markdown editor of the admin. It turns every <textarea data-markdown-editor="fa">
// into an editor, with a preview beside it that the server makes with the engine of the site.
(() => {
  const PREVIEW_DELAY = 400;
  const DIAGRAM_TIMEOUT = 10000;

  // Put text around the selection, and leave the cursor between the two parts.
  function insert(before, after = "", { newLine = false } = {}) {
    return ({ codemirror: editor }) => {
      const start = editor.getCursor("start");
      const lead = newLine && start.ch > 0 ? "\n\n" : "";
      editor.replaceSelection(lead + before + editor.getSelection() + after);
      editor.setCursor(editor.posFromIndex(editor.indexFromPos(editor.getCursor()) - after.length));
      editor.focus();
    };
  }

  const BUTTONS = [
    ["bold", "format_bold", EasyMDE.toggleBold],
    ["italic", "format_italic", EasyMDE.toggleItalic],
    ["highlight", "ink_highlighter", insert("==", "==")],
    "|",
    ["heading2", "format_h2", EasyMDE.toggleHeading2],
    ["heading3", "format_h3", EasyMDE.toggleHeading3],
    ["quote", "format_quote", EasyMDE.toggleBlockquote],
    ["callout", "info", insert("> [!note] ", "\n> ", { newLine: true })],
    ["list", "format_list_bulleted", EasyMDE.toggleUnorderedList],
    ["numbers", "format_list_numbered", EasyMDE.toggleOrderedList],
    ["table", "table", insert("| ", " |  |\n| --- | --- |\n|  |  |\n", { newLine: true })],
    "|",
    ["wikilink", "article", insert("[[", "]]")],
    ["link", "link", insert("[", "](https://)")],
    ["image", "image", insert("![[", "]]")],
    ["footnote", "superscript", insert("^[", "]")],
    "|",
    ["formula", "function", insert("$", "$")],
    ["diagram", "account_tree", insert("```mermaid\nflowchart TD\n    A --> B", "\n```\n", { newLine: true })],
    "|",
    ["undo", "undo", EasyMDE.undo],
    ["redo", "redo", EasyMDE.redo],
  ];

  // The site never reads an indented line as code, so the editor must not color it as code.
  // CodeMirror has no option for this. Its mode is changed once, for all editors of the page.
  function ignoreIndentedCode(editor) {
    const CodeMirror = editor.constructor;
    const original = CodeMirror.modes.markdown;
    if (!original.ignoresIndentedCode) {
      const changed = (...options) => {
        const mode = original(...options);
        const readToken = mode.token;
        mode.token = (stream, state) => {
          const start = stream.pos;
          const style = readToken(stream, state);
          if (!state.indentedCode) return style;
          // Read the line again, as if its text began at the edge. CodeMirror allows headings,
          // quotes and lists up to 3 spaces after the last number in listStack.
          const { listStack } = state;
          stream.pos = start;
          state.indentedCode = false;
          state.indentationDiff = 0;
          // The mode counts a tab as 4 columns, and the editor as "tabSize".
          state.indentation = stream.column();
          state.listStack = [...listStack, state.indentation];
          const newStyle = readToken(stream, state);
          state.listStack = [...listStack, ...state.listStack.slice(listStack.length + 1)];
          return newStyle;
        };
        return mode;
      };
      changed.ignoresIndentedCode = true;
      CodeMirror.defineMode("markdown", changed);
    }
    editor.setOption("mode", editor.getOption("mode"));
  }

  function createElement(tag, className, parent) {
    const element = document.createElement(tag);
    element.className = className;
    parent?.append(element);
    return element;
  }

  function setUp(textarea) {
    const language = textarea.dataset.markdownEditor;
    const labels = JSON.parse(textarea.dataset.labels);

    const root = createElement("div", "markdown-editor");
    textarea.before(root);
    createElement("div", "markdown-editor-text", root).append(textarea);
    const pane = createElement("div", "markdown-editor-preview", root);
    pane.setAttribute("role", "region");
    pane.setAttribute("aria-label", labels.preview);
    const status = createElement("p", "markdown-editor-status", root);
    status.setAttribute("role", "status");
    const warnings = createElement("ul", "markdown-editor-warnings", root);

    const { codemirror: editor } = new EasyMDE({
      element: textarea,
      direction: language === "fa" ? "rtl" : "ltr",
      // Both of these would download files from other sites.
      autoDownloadFontAwesome: false,
      spellChecker: false,
      // Keep the form field up to date, for saving and for other scripts.
      forceSync: true,
      status: false,
      maxHeight: "32rem",
      unorderedListStyle: "-",
      // The preview of EasyMDE is not the engine of the site, so it cannot be opened.
      shortcuts: { togglePreview: null, toggleSideBySide: null, toggleFullScreen: null, drawImage: null },
      toolbar: BUTTONS.map((button) => {
        if (button === "|") return button;
        const [name, icon, action] = button;
        return {
          name,
          action,
          title: labels[name],
          icon: `<span class="material-symbols-outlined" aria-hidden="true">${icon}</span>`,
        };
      }),
    });
    ignoreIndentedCode(editor);
    const label = textarea.id && document.querySelector(`label[for="${textarea.id}"]`);
    if (label) {
      editor.getInputField().setAttribute("aria-label", label.textContent.trim());
      label.addEventListener("click", () => editor.focus());
    }

    let timer, request;
    let isVisible = false;
    let isOld = true;

    async function updatePreview() {
      // In a closed tab nothing can be measured or drawn. It waits until the tab opens.
      if (!isVisible || !isOld) return;
      isOld = false;
      request?.abort();
      request = new AbortController();
      const { signal } = request;
      let message = labels.failed;
      try {
        const data = new FormData();
        data.set("text", editor.getValue());
        data.set("language", language);
        data.set("item", textarea.dataset.item);
        const response = await fetch(textarea.dataset.previewUrl, {
          method: "POST",
          body: data,
          headers: { "X-CSRFToken": document.querySelector("[name=csrfmiddlewaretoken]").value },
          signal,
        });
        if (response.status === 403) message = labels.login;
        if (!response.ok) throw new Error(`The preview answered ${response.status}.`);
        const result = await response.json();
        await showPage(result.page, signal);
        if (signal.aborted) return;
        message = "";
        warnings.replaceChildren(
          ...result.warnings.map((warning) => {
            const item = document.createElement("li");
            item.textContent = warning;
            return item;
          }),
        );
      } catch (error) {
        if (signal.aborted) return;
        isOld = true;
        console.warn(error);
      }
      status.textContent = message;
    }

    // The old page stays until the new one is completely drawn, so that nothing flashes.
    async function showPage(page, signal) {
      const old = pane.querySelector("iframe");
      const frame = createElement("iframe", "markdown-editor-loading");
      frame.title = labels.preview;
      frame.srcdoc = page;
      const loaded = new Promise((resolve) => frame.addEventListener("load", resolve, { once: true }));
      pane.append(frame);
      await loaded;
      const content = frame.contentDocument;
      const hasDiagrams = content.querySelector("pre.mermaid") !== null;
      const deadline = Date.now() + DIAGRAM_TIMEOUT;
      while (
        hasDiagrams && !signal.aborted && Date.now() < deadline
        && content.documentElement.dataset.diagrams !== "ready"
      ) {
        await new Promise((resolve) => setTimeout(resolve, 50));
      }
      if (signal.aborted) {
        frame.remove();
        return;
      }
      frame.contentWindow.scrollTo(0, old?.contentWindow.scrollY ?? 0);
      content.addEventListener("click", openLink);
      frame.className = "";
      old?.remove();
    }

    function changed() {
      isOld = true;
      clearTimeout(timer);
      timer = setTimeout(updatePreview, PREVIEW_DELAY);
    }

    editor.on("change", changed);
    warnAboutUnsavedText(textarea, editor);
    // An image that was just added in another tab.
    window.addEventListener("focus", changed);
    new ResizeObserver(() => {
      const wasVisible = isVisible;
      isVisible = root.offsetWidth > 0;
      if (isVisible && !wasVisible) {
        editor.refresh();
        updatePreview();
      }
    }).observe(root);
  }

  // Ask before leaving the page while the text is not saved.
  function warnAboutUnsavedText(textarea, editor) {
    const { form } = textarea;
    // The styleguide has no form, so there is nothing to lose.
    if (!form) return;
    const saved = editor.getValue();
    // After an error the page shows the text that was sent, but it is not saved.
    const wasRefused = document.querySelector(".errornote") !== null;
    let isSaving = false;
    form.addEventListener("submit", () => {
      isSaving = true;
    });
    // Still here, for example because the connection failed.
    editor.on("change", () => {
      isSaving = false;
    });
    window.addEventListener("beforeunload", (event) => {
      if (isSaving || (!wasRefused && editor.getValue() === saved)) return;
      event.preventDefault();
      // Older browsers look at this one.
      event.returnValue = true;
    });
  }

  // A link must not replace the preview with another page.
  function openLink(event) {
    const link = event.target.closest("a");
    if (!link) return;
    event.preventDefault();
    const address = link.getAttribute("href") ?? "";
    if (address.startsWith("#")) {
      link.ownerDocument.getElementById(decodeURIComponent(address.slice(1)))?.scrollIntoView();
    } else if (address) {
      window.open(link.href, "_blank", "noopener");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("textarea[data-markdown-editor]").forEach(setUp);
  });
})();
