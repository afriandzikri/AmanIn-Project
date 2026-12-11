"use strict";

const categories = JSON.parse(document.querySelector("#transaction-categories").textContent);
const transaction = document.querySelector("#transaction-dialog");
const transactionForm = transaction.querySelector("form");
const transactionType = document.querySelector("#transaction-kind");
const transactionCategory = document.querySelector("#transaction-category");
const transactionAmount = document.querySelector("#transaction-amount");
const confirmation = document.querySelector("#confirm-dialog");
const plotOptions = {displayModeBar: false, responsive: true, displaylogo: false, scrollZoom: false};

function categoryOptions(select, kind, includeAll = false) {
  const selected = select.value;
  const names = categories[kind] || [...new Set(Object.values(categories).flat())];
  const options = names.map((name) => new Option(name, name));
  if (includeAll) options.unshift(new Option("Semua kategori", ""));
  select.replaceChildren(...options);
  select.value = names.includes(selected) ? selected : options[0].value;
}

function configureNewTransaction() {
  transactionForm.action = transaction.dataset.createUrl;
  document.querySelector("#transaction-heading").textContent = "Tambah transaksi";
  transaction.querySelector("[data-transaction-submit]").textContent = "Simpan transaksi";
  document.querySelector("#transaction-date").value = transaction.dataset.today;
  transactionType.value = "Pengeluaran";
  transactionCategory.value = "";
  categoryOptions(transactionCategory, transactionType.value);
  transactionAmount.value = "";
  transactionAmount.setCustomValidity("");
  document.querySelector("#transaction-note").value = "";
}

document.querySelectorAll("[data-add]").forEach((link) => {
  link.addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    configureNewTransaction();
    transaction.showModal();
  });
});

transactionType.addEventListener("change", () => {
  categoryOptions(transactionCategory, transactionType.value);
});

if (transaction.dataset.start === "1") transaction.showModal();

document.querySelectorAll("[data-dialog-close]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});
document.querySelectorAll("dialog").forEach((dialog) => {
  dialog.addEventListener("click", (event) => {
    if (event.target !== dialog) return;
    const bounds = dialog.getBoundingClientRect();
    if (event.clientX < bounds.left || event.clientX > bounds.right ||
        event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
  });
});

let pendingForm = null;
document.querySelectorAll("[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    pendingForm = form;
    document.querySelector("#confirm-heading").textContent = form.dataset.title;
    document.querySelector("#confirm-description").textContent = form.dataset.description;
    confirmation.querySelector("[data-confirm-submit]").textContent = form.dataset.action;
    confirmation.showModal();
  });
});
confirmation.querySelector("[data-confirm-submit]").addEventListener("click", () => {
  if (pendingForm) HTMLFormElement.prototype.submit.call(pendingForm);
  confirmation.close();
});
confirmation.addEventListener("close", () => { pendingForm = null; });

document.querySelectorAll("details.period-control, details.export-control").forEach((control) => {
  document.addEventListener("click", (event) => {
    if (!control.contains(event.target)) control.open = false;
  });
  control.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && control.open) {
      control.open = false;
      control.querySelector("summary").focus();
    }
  });
});

document.querySelectorAll("[data-period-form]").forEach((form) => {
  form.addEventListener("submit", () => {
    form.elements.month.value = form.elements["period-year"].value + "-" + form.elements["period-month"].value;
    form.elements["period-year"].disabled = true;
    form.elements["period-month"].disabled = true;
  });
});

document.querySelectorAll("[data-filter-form]").forEach((form) => {
  const kind = form.querySelector("#filter-type");
  kind.addEventListener("change", () => {
    categoryOptions(form.querySelector("#filter-category"), kind.value, true);
  });
});

function moneyError(field) {
  const value = field.value;
  if (value === "" && !field.required) return "";
  if (!/^(?:[0-9]{1,12}|[0-9]{1,3}(?:\.[0-9]{3}){1,3})$/.test(value)) {
    return "Masukkan nominal rupiah bulat, misalnya 150.000.";
  }
  if (Number(value.replaceAll(".", "")) === 0 && !field.hasAttribute("data-zero")) {
    return "Nominal harus lebih besar dari nol.";
  }
  return "";
}

document.querySelectorAll("[data-money]").forEach((field) => {
  field.addEventListener("input", (event) => {
    const isDigitEdit = /^[0-9.]+$/.test(field.value) &&
      ((event.inputType === "insertText" && /^[0-9]$/.test(event.data)) ||
        event.inputType?.startsWith("delete"));
    if (/^[0-9]{1,12}$/.test(field.value) || isDigitEdit) {
      const original = field.value;
      const suffixDigits = original.slice(field.selectionEnd).replaceAll(".", "").length;
      const digits = original.replaceAll(".", "");
      if (digits.length <= 12) {
        field.value = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
        let cursor = field.value.length;
        let count = suffixDigits;
        while (count > 0 && cursor > 0) {
          cursor -= 1;
          if (field.value[cursor] !== ".") count -= 1;
        }
        field.setSelectionRange(cursor, cursor);
      }
    }
    field.setCustomValidity(moneyError(field));
  });
  field.form.addEventListener("submit", (event) => {
    const error = moneyError(field);
    if (error) {
      event.preventDefault();
      field.setCustomValidity(error);
      field.reportValidity();
    }
  });
  field.form.addEventListener("reset", () => field.setCustomValidity(""));
});

document.querySelectorAll("[data-dismiss]").forEach((button) => {
  button.addEventListener("click", () => button.closest(".notice").remove());
});

const navButton = document.querySelector("[data-nav-open]");
function showNavigation(open) {
  document.body.classList.toggle("nav-open", open);
  navButton.setAttribute("aria-expanded", String(open));
  if (!open && document.activeElement.closest(".sidebar")) navButton.focus();
}
navButton.addEventListener("click", () => {
  const open = !document.body.classList.contains("nav-open");
  showNavigation(open);
  if (open) document.querySelector(".sidebar .nav-item").focus();
});
document.querySelector("[data-nav-close]").addEventListener("click", () => showNavigation(false));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.body.classList.contains("nav-open")) showNavigation(false);
});

const plotReady = new Map();
if (window.Plotly) {
  document.querySelectorAll("[data-plot]").forEach((container) => {
    const figure = JSON.parse(document.getElementById(container.dataset.plot).textContent);
    plotReady.set(container.id, Plotly.newPlot(container, figure.data, figure.layout, plotOptions));
  });
}

const forecastForm = document.querySelector("[data-forecast]");
if (forecastForm) {
  const range = forecastForm.elements.change;
  const extra = forecastForm.elements.extra;
  const message = document.querySelector("#scenario-error");
  let debounce;
  let generation = 0;
  let activeRequest;

  async function refreshForecast(requestId) {
    const error = moneyError(extra);
    if (error) {
      message.textContent = error;
      message.hidden = false;
      return;
    }
    message.hidden = true;
    activeRequest = new AbortController();
    const query = new URLSearchParams({change: range.value, extra: extra.value || "0"});
    try {
      const response = await fetch(forecastForm.action + "?" + query, { signal: activeRequest.signal });
      if (!response.ok) throw new Error("Simulasi tidak dapat dimuat.");
      const data = await response.json();
      await plotReady.get("forecast-chart");
      if (requestId !== generation) return;
      if (window.Plotly) {
        await Plotly.react("forecast-chart", data.figure.data, data.figure.layout, plotOptions);
      }
      if (requestId !== generation) return;
      document.querySelector("#scenario-end").textContent = data.end;
      document.querySelector("#scenario-delta").textContent = data.delta;
      document.querySelector("#scenario-surplus").textContent = data.surplus;
    } catch (error) {
      if (error.name === "AbortError" || requestId !== generation) return;
      message.textContent = "Simulasi tidak dapat dimuat. Coba ubah nilainya kembali.";
      message.hidden = false;
    }
  }

  function scheduleForecast() {
    const change = Number(range.value);
    document.querySelector("#change-output").value = (change > 0 ? "+" : "") + change + "%";
    window.clearTimeout(debounce);
    activeRequest?.abort();
    const requestId = ++generation;
    debounce = window.setTimeout(() => refreshForecast(requestId), 150);
  }
  forecastForm.addEventListener("input", scheduleForecast);
  forecastForm.addEventListener("reset", () => window.setTimeout(scheduleForecast, 0));
  forecastForm.addEventListener("submit", (event) => { event.preventDefault(); scheduleForecast(); });
}
