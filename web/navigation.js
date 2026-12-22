/* Run after the page controller has selected the current exercise. The
   ordinary links remain available if scripting is turned off. */
(function () {
    "use strict";
    const toggle = document.getElementById("picker");
    const nav = document.getElementById("switcher");
    const label = document.getElementById("selection");
    const open = () => toggle.getAttribute("aria-expanded") === "true";
    const expand = state => toggle.setAttribute("aria-expanded", String(state));
    function reflectRoute() {
        const link = nav.querySelector("a[aria-current]");
        toggle.hidden = nav.hidden || !link;
        label.textContent = toggle.hidden ? "" : link.textContent;
        expand(false);
    }
    reflectRoute();
    window.addEventListener("hashchange", reflectRoute);
    toggle.addEventListener("click", () => expand(!open()));
    function escape(event) {
        if (event.key === "Escape" && open()) {
            expand(false);
            toggle.focus();
        }
    }
    toggle.addEventListener("keydown", escape);
    nav.addEventListener("keydown", escape);
    nav.addEventListener("click", event => {
        if (!open() || event.defaultPrevented || event.ctrlKey || event.metaKey ||
            event.shiftKey || event.altKey || event.button !== 0 || !event.target.closest("a")) return;
        expand(false);
        // Keep keyboard focus on a visible control when its links collapse.
        toggle.focus({ preventScroll: true });
    });
}());
