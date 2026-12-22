// The "copy" buttons of the admin: they put exactly the text of data-copy on the clipboard.
(() => {
  const CONFIRMATION_TIME = 2000;

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // The clipboard is closed to pages without HTTPS, except on localhost.
      return copyFromField(text);
    }
  }

  function copyFromField(text) {
    const field = document.createElement("textarea");
    field.value = text;
    field.style.cssText = "position: fixed; inset-block-start: 0; opacity: 0";
    document.body.append(field);
    field.select();
    const isCopied = document.execCommand("copy");
    field.remove();
    return isCopied;
  }

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-copy]");
    if (!button) return;
    const isCopied = await copy(button.dataset.copy);
    button.dataset.label ??= button.textContent;
    button.textContent = isCopied ? button.dataset.copied : button.dataset.failed;
    button.focus();
    clearTimeout(button.copyTimer);
    button.copyTimer = setTimeout(() => {
      button.textContent = button.dataset.label;
    }, CONFIRMATION_TIME);
  });
})();
