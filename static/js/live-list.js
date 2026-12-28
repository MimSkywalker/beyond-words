// Another filter or page of a list without a new page. The server sends the same part of the
// page (data-live-list, from core.views.PartialListMixin), and this script puts it in place.
// Without this script, or when something goes wrong, the links open normally.
(() => {
  const SAVE_DELAY = 250;
  const find = (root = document) => root.querySelector("[data-live-list]");
  if (!find()) return;

  const status = document.querySelector("[data-live-status]");
  const withoutHash = (url) => String(url).split("#")[0];
  // The address of the list on the screen. After "back" the address of the window is ahead of it.
  const address = () => withoutHash(location.href);
  let shown = address();
  let request = null;
  let saveTimer = null;

  // "Back" puts the page where it was, and not only at the same list.
  function saveScroll() {
    clearTimeout(saveTimer);
    history.replaceState({ ...history.state, scroll: scrollY }, "");
  }

  // A link such as "?page=2" belongs to the list on the screen, also while a new one is loading.
  function fixLinks(list) {
    for (const link of list.querySelectorAll("[data-live-links] a")) link.href = link.href;
  }

  function show(list) {
    find().replaceWith(list);
    fixLinks(list);
    document.title = list.dataset.title;
    for (const link of document.querySelectorAll("[data-language-switch]")) link.href = list.dataset.languageUrl;
    document.dispatchEvent(new Event("live-list-changed"));
    // The same words again are read only if they were gone for a moment.
    status.textContent = "";
    setTimeout(() => {
      if (list.isConnected) status.textContent = list.dataset.announce;
    }, 100);
  }

  function cancel() {
    request?.abort();
    request = null;
    find().removeAttribute("aria-busy");
  }

  // Returns the new list, or nothing if a later click took its place.
  async function load(url) {
    request?.abort();
    const current = new AbortController();
    request = current;
    find().setAttribute("aria-busy", "true");
    try {
      const response = await fetch(url, { headers: { "X-Partial": "1" }, signal: current.signal });
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      if (current !== request) return null;
      const list = find(page);
      if (!response.ok || !list) throw new Error(`No list at ${url}`);
      request = null;
      return document.importNode(list, true);
    } catch (error) {
      if (current !== request) return null;
      cancel();
      throw error;
    }
  }

  async function follow(url, isPage) {
    let list;
    try {
      list = await load(url);
    } catch {
      location.assign(url);
      return;
    }
    if (!list) return;
    if (address() === shown) saveScroll();
    if (address() !== url) history.pushState({}, "", url);
    shown = url;
    show(list);
    if (isPage) list.scrollIntoView({ block: "start" });
    const target = isPage ? "[data-live-start]" : "[data-live-links] [aria-current]";
    (list.querySelector(target) ?? list.querySelector("[data-live-start]")).focus({ preventScroll: true });
  }

  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[href]");
    const isPlain = event.button === 0 && !(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey);
    if (!link || !isPlain || event.defaultPrevented) return;
    const links = link.closest("[data-live-list] [data-live-links]");
    if (links) {
      event.preventDefault();
      follow(link.href, links.dataset.liveLinks === "pages");
    } else if (!link.target) {
      // The visitor goes to another page, so a list that is still loading must not come back.
      cancel();
    }
  });

  addEventListener("popstate", async (event) => {
    clearTimeout(saveTimer);
    const url = address();
    // Back at the list on the screen, before the other one arrived.
    if (url === shown) return cancel();
    const hadFocus = find().contains(document.activeElement);
    let list;
    try {
      list = await load(url);
    } catch {
      location.reload();
      return;
    }
    if (!list) return;
    shown = url;
    show(list);
    if (hadFocus) list.querySelector("[data-live-start]").focus({ preventScroll: true });
    scrollTo(0, event.state?.scroll ?? 0);
  });

  addEventListener(
    "scroll",
    () => {
      clearTimeout(saveTimer);
      saveTimer = setTimeout(() => request || saveScroll(), SAVE_DELAY);
    },
    { passive: true },
  );

  fixLinks(find());
})();
