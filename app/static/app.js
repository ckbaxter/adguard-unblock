// Behaviour of index.html. Lives in a file so the CSP can forbid inline scripts.
const forms = document.querySelectorAll("form[data-busy]");
const status = document.getElementById("status");
const submit = form => form.querySelector("button[type=submit]");

// Duration picker: the minutes only count while "Eigene" is selected.
forms.forEach(form => {
  const minutes = form.elements.minutes;
  if (!minutes) return;
  const button = submit(form);
  const sync = () => {
    const choice = form.elements.duration.value;
    minutes.disabled = choice !== "custom";
    minutes.required = choice === "custom";
    const span = {"1h": "1 Stunde", "24h": "24 Stunden",
                  custom: (minutes.value || "…") + " Min."}[choice];
    button.textContent = span ? button.dataset.base + " für " + span : button.dataset.base;
  };
  form.querySelectorAll("input[name=duration]").forEach(radio => radio.addEventListener("change", sync));
  minutes.addEventListener("input", sync);
  form.querySelectorAll("[data-step]").forEach(step => step.addEventListener("click", () => {
    const next = (parseInt(minutes.value, 10) || 0) + Number(step.dataset.step);
    minutes.value = Math.min(Number(minutes.max), Math.max(1, next));
    sync();
  }));
  window.addEventListener("pageshow", sync);
});

// Feedback while the server waits for AdGuard Home; also blocks double taps.
forms.forEach(form => form.addEventListener("submit", () => {
  const button = submit(form);
  button.dataset.label = button.textContent;
  const spinner = document.createElement("span");
  spinner.className = "spin";
  spinner.setAttribute("aria-hidden", "true");
  button.replaceChildren(spinner, form.dataset.busy);
  forms.forEach(f => submit(f).disabled = true);
  status.textContent = "Das kann ein paar Sekunden dauern.";
}));
// Restore the buttons when the page comes back from the back/forward cache.
window.addEventListener("pageshow", () => {
  forms.forEach(form => {
    const button = submit(form);
    button.disabled = false;
    if (button.dataset.label && !form.elements.minutes) button.textContent = button.dataset.label;
  });
  status.textContent = "";
});

// Expiry in the device's own time zone.
document.querySelectorAll("time[datetime]").forEach(el => {
  const date = new Date(el.dateTime);
  const today = date.toDateString() === new Date().toDateString();
  el.textContent = (today ? "" : date.toLocaleDateString("de-DE", {day: "2-digit", month: "2-digit"}) + " ")
    + "um " + date.toLocaleTimeString("de-DE", {hour: "2-digit", minute: "2-digit"}) + " Uhr";
});

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
