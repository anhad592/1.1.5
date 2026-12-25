// Print one element by copying it into a top-level container, so dialog
// transforms / scroll clipping can't blank the printed page.
// `pageSize` (e.g. "A5 portrait") sets the paper size for this print only.
export function printElement(id, padding = "12mm", pageSize = null) {
  const src = document.getElementById(id);
  if (!src) return;
  const portal = document.createElement("div");
  portal.id = "print-portal";
  portal.style.padding = padding;
  if (pageSize) portal.dataset.page = pageSize.split(" ")[0].toLowerCase();
  portal.appendChild(src.cloneNode(true));
  document.body.appendChild(portal);
  let pageStyle = null;
  if (pageSize) {
    pageStyle = document.createElement("style");
    pageStyle.textContent = `@media print { @page { size: ${pageSize}; margin: 0 !important; } }`;
    document.head.appendChild(pageStyle);
  }
  document.body.classList.add("printing-portal");
  // Browser print headers show the page title + URL; blank the title while printing.
  const oldTitle = document.title;
  document.title = "\u200B";
  const cleanup = () => {
    document.title = oldTitle;
    document.body.classList.remove("printing-portal");
    portal.remove();
    pageStyle && pageStyle.remove();
    window.removeEventListener("afterprint", cleanup);
  };
  window.addEventListener("afterprint", cleanup);
  setTimeout(() => window.print(), 100);
}
