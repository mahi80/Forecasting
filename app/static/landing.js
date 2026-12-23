(() => {
  const tabs = [...document.querySelectorAll(".lp-tab")];
  const panels = [...document.querySelectorAll(".lp-panel")];
  if (!tabs.length) return;

  function activate(name, updateHash = true) {
    panels.forEach((panel) => {
      const on = panel.id === "panel-" + name;
      panel.classList.toggle("active", on);
      panel.hidden = !on;
      if (on) {
        const frame = panel.querySelector("iframe");
        if (frame && !frame.getAttribute("src")) frame.setAttribute("src", panel.dataset.src);
      }
    });
    tabs.forEach((tab) => {
      const on = tab.dataset.tab === name;
      tab.classList.toggle("active", on);
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.tabIndex = on ? 0 : -1;
    });
    if (updateHash) history.replaceState(null, "", location.pathname + "#" + name);
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => activate(tab.dataset.tab));
    tab.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
      event.preventDefault();
      const next = tabs[(index + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
      next.focus();
      activate(next.dataset.tab);
    });
  });

  const hash = location.hash.slice(1);
  activate(["forecast", "healthcare"].includes(hash) ? hash : "forecast", false);
})();
