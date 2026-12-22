/* Download the five thesis notebooks without navigating to JSON.
 * raw.githack redirects .ipynb to raw.githubusercontent.com; an ordinary
 * download attribute alone is ignored after a cross-origin redirect.
 */
(() => {
  "use strict";
  const selector = 'a[download^="UG2027-0"][download$="_Kaggle_Starter.ipynb"]';
  const filePattern = /^UG2027-0[1-5]_Kaggle_Starter\.ipynb$/;
  document.addEventListener("click", async (event) => {
    const link = event.target instanceof Element ? event.target.closest(selector) : null;
    if (!link || link.hasAttribute("data-notebook-blob") || !filePattern.test(link.download)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (link.getAttribute("aria-busy") === "true") return;
    const filename = link.download;
    const original = link.textContent;
    link.setAttribute("aria-busy", "true");
    link.textContent = "正在下载…";
    let objectUrl;
    try {
      const url = new URL(link.href, location.href);
      // Use the exact same published commit/path; the raw GitHub host allows CORS.
      if (url.hostname === "raw.githack.com") url.hostname = "raw.githubusercontent.com";
      const response = await fetch(url, { credentials: "omit" });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const bytes = await response.arrayBuffer();
      const notebook = JSON.parse(new TextDecoder().decode(bytes));
      if (notebook.nbformat !== 4 || !Array.isArray(notebook.cells)) {
        throw new Error("Not a valid Notebook");
      }
      objectUrl = URL.createObjectURL(new Blob([bytes], {type: "application/octet-stream"}));
      const save = document.createElement("a");
      save.href = objectUrl;
      save.download = filename;
      // Do not intercept the temporary blob link.
      save.setAttribute("data-notebook-blob", "true");
      document.body.appendChild(save);
      save.click();
      save.remove();
    } catch (error) {
      console.error("Notebook download failed", error);
      window.alert("Notebook 下载失败，请检查网络后重试。也可右键下载链接，选择“链接另存为”。");
    } finally {
      if (objectUrl) setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
      link.textContent = original;
      link.removeAttribute("aria-busy");
    }
  }, true);
})();
