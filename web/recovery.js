/* A single recovery action lives only in this page, until the next edit or
   navigation. Capture the old controls, never a calculated balance or a URL. */
function paperRecovery(get, ids) {
    "use strict";
    let pending = null;
    function discard() {
        if (pending) pending.button.hidden = true;
        pending = null;
    }
    for (const id of ids) {
        const button = get(id);
        button.addEventListener("click", () => {
            if (pending?.button !== button) return;
            const restore = pending.restore;
            discard();
            restore();
        });
    }
    function offer(id, restore) {
        discard();
        const button = get(id);
        pending = {button, restore};
        button.hidden = false;
    }
    window.addEventListener("pagehide", discard);
    // Two resets or two unit switches without intervening edits must
    // preserve the original values, not the defaults or an empty row.
    function has(id) {
        return pending?.button === get(id);
    }
    return {discard, offer, has};
}
