// The "copy" buttons: they put exactly the text of data-copy on the clipboard. The answer replaces
// the text of the button, or goes to the element with the id of data-status.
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
    const button = event.target.closest("[data-copy]");
    if (!button) return;
    // Without this script, a link that copies is a plain link.
    event.preventDefault();
    const isCopied = await copy(button.dataset.copy);
    const status = document.getElementById(button.dataset.status) ?? button;
    button.dataset.label ??= status.textContent;
    status.textContent = isCopied ? button.dataset.copied : button.dataset.failed;
    button.focus();
    clearTimeout(button.copyTimer);
    button.copyTimer = setTimeout(() => {
      status.textContent = button.dataset.label;
    }, CONFIRMATION_TIME);
  });
})();
