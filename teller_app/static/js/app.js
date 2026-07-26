/**
 * bindAccountLookup
 * ------------------
 * Wires an account-number field to GET /api/account/<no>, and shows/hides
 * the customer summary panel. This is the same endpoint an automation
 * agent should call (or read from) to resolve an account before filling
 * the rest of the form -- see README.md.
 */
function bindAccountLookup(opts) {
  var input = document.getElementById(opts.inputId);
  var panel = document.getElementById(opts.panelId);
  var notFound = document.getElementById(opts.notFoundId);

  function lookup() {
    var accNo = input.value.trim();
    panel.classList.remove("visible");
    notFound.classList.remove("visible");
    if (!accNo) return;

    fetch("/api/account/" + encodeURIComponent(accNo))
      .then(function (res) {
        if (!res.ok) throw new Error("not found");
        return res.json();
      })
      .then(function (account) {
        document.getElementById(opts.nameId).textContent = account.name;
        document.getElementById(opts.typeId).textContent = account.type + " account";
        document.getElementById(opts.balanceId).textContent =
          "$" + account.balance.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        panel.classList.add("visible");
        if (typeof opts.onLoaded === "function") opts.onLoaded(account);
      })
      .catch(function () {
        notFound.classList.add("visible");
      });
  }

  input.addEventListener("blur", lookup);
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { e.preventDefault(); lookup(); }
  });

  // If the field is pre-filled (e.g. after a validation error round-trip,
  // or when an automation agent sets .value directly and dispatches a
  // 'change' event) run the lookup immediately.
  input.addEventListener("change", lookup);
  if (input.value) lookup();
}
