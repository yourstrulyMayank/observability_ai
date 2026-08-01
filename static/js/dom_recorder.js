(function () {
    // const SERVER_URL = "http://localhost:5000"; // Replace with your AWS IP/Domain

    function getSelector(el) {
        if (el.id) return `#${el.id}`;
        if (el.getAttribute("data-field")) return `[data-field="${el.getAttribute("data-field")}"]`;
        if (el.name) return `[name="${el.name}"]`;
        return el.tagName.toLowerCase();
    }

    function sendEvent(data) {
        fetch(`http://localhost:5000/api/record/event`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(data)
        });
    }

    // Record Initial Navigation
    sendEvent({ type: "navigate", url: window.location.href });

    // Record Inputs / Form Fills
    document.addEventListener("change", function (e) {
        const selector = getSelector(e.target);
        sendEvent({
            type: "fill",
            selector: selector,
            value: e.target.value
        });
    }, true);

    // Record Clicks
    document.addEventListener("click", function (e) {
        if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return; // Ignored to avoid duplicate events on inputs
        const selector = getSelector(e.target);
        sendEvent({
            type: "click",
            selector: selector
        });
    }, true);

    console.log("O2A Web Recorder active on page.");
})();