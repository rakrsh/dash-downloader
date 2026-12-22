(() => {
  const scriptUrl = document.currentScript?.src;
  const sidebar = document.querySelector(".sidebar-sticky");
  if (!scriptUrl || !sidebar) {
    console.error("[dash-downloader] Could not initialize the documentation version menu.");
    return;
  }

  const siteRoot = new URL("../../", scriptUrl);
  const manifestUrl = new URL("versions.json", siteRoot);

  fetch(manifestUrl)
    .then((response) => {
      if (!response.ok) {
        throw new Error(`Could not load ${manifestUrl}: HTTP ${response.status}`);
      }
      return response.json();
    })
    .then((manifest) => {
      if (!Array.isArray(manifest)) {
        throw new TypeError("versions.json must contain a list.");
      }
      const versions = manifest.filter(
        (item) =>
          item &&
          typeof item.version === "string" &&
          /^(dev|v?\d+\.\d+\.\d+)$/.test(item.version) &&
          typeof item.title === "string",
      );
      if (versions.length === 0) {
        throw new Error("versions.json contains no supported documentation versions.");
      }

      const relativePath = window.location.pathname.slice(siteRoot.pathname.length);
      const pathVersion = relativePath.split("/").filter(Boolean)[0];
      const currentVersion = versions.some((item) => item.version === pathVersion)
        ? pathVersion
        : "dev";

      const menu = document.createElement("div");
      menu.className = "version-switcher";
      const label = document.createElement("label");
      label.htmlFor = "documentation-version";
      label.textContent = "Documentation version";

      const select = document.createElement("select");
      select.id = label.htmlFor;
      select.setAttribute("aria-label", label.textContent);
      for (const version of versions) {
        const option = document.createElement("option");
        option.value = version.version;
        option.textContent = version.title;
        option.selected = version.version === currentVersion;
        select.append(option);
      }
      select.addEventListener("change", () => {
        window.location.assign(new URL(`${select.value}/`, siteRoot).href);
      });

      menu.append(label, select);
      const brand = sidebar.querySelector(".sidebar-brand");
      if (brand) {
        brand.insertAdjacentElement("afterend", menu);
      } else {
        sidebar.prepend(menu);
      }
    })
    .catch((error) => {
      console.error("[dash-downloader] Could not load documentation versions.", error);
    });
})();
