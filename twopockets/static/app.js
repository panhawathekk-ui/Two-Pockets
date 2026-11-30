// Two Pockets: small progressive enhancement.
// Without JavaScript the forms still work (they submit to the server).
// With it, results update as you type. All maths still happens in Python:
// the browser asks the server for an HTML fragment and swaps it in.

document.documentElement.classList.add("js");

function debounce(fn, wait) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

async function refresh(form, target, extra) {
  const params = new URLSearchParams(new FormData(form));
  for (const [key, value] of Object.entries(extra || {})) params.set(key, value);
  target.setAttribute("aria-busy", "true");
  try {
    const response = await fetch(`${form.dataset.fragment}?${params}`);
    if (!response.ok) {
      target.innerHTML = '<p class="error" role="alert">Something went wrong on the server. Please try again.</p>';
      return;
    }
    target.innerHTML = await response.text();
  } catch (error) {
    target.innerHTML = '<p class="error" role="alert">Could not reach the server. Check that it is still running.</p>';
  } finally {
    target.removeAttribute("aria-busy");
  }
}

// Converter ------------------------------------------------------------

const convertForm = document.getElementById("convert-form");
const conversion = document.getElementById("conversion");
const historyList = document.getElementById("history-list");

async function refreshHistory() {
  try {
    const response = await fetch(historyList.dataset.fragment);
    if (response.ok) historyList.innerHTML = await response.text();
  } catch (error) {
    /* history is optional */
  }
}

// Save to history only once the user has settled on a number.
const saveConversion = debounce(async () => {
  await refresh(convertForm, conversion, { log: "1" });
  refreshHistory();
}, 1200);

const liveConvert = debounce(() => refresh(convertForm, conversion), 200);

if (convertForm) {
  convertForm.addEventListener("input", () => { liveConvert(); saveConversion(); });
  convertForm.addEventListener("submit", (event) => {
    event.preventDefault();
    refresh(convertForm, conversion, { log: "1" }).then(refreshHistory);
  });
  document.getElementById("swap").addEventListener("click", () => {
    const from = document.getElementById("from");
    const to = document.getElementById("to");
    [from.value, to.value] = [to.value, from.value];
    liveConvert();
    saveConversion();
  });
}

// Change calculator ----------------------------------------------------

const changeForm = document.getElementById("change-form");
const changeResult = document.getElementById("change-result");

if (changeForm) {
  const liveChange = debounce(() => {
    if (document.getElementById("price").value.trim() !== "") {
      refresh(changeForm, changeResult);
    }
  }, 250);
  changeForm.addEventListener("input", liveChange);
  changeForm.addEventListener("submit", (event) => {
    event.preventDefault();
    refresh(changeForm, changeResult);
  });
}

// Gold -----------------------------------------------------------------

const goldForm = document.getElementById("gold-form");
const goldResult = document.getElementById("gold-result");

if (goldForm) {
  const liveGold = debounce(() => refresh(goldForm, goldResult), 200);
  goldForm.addEventListener("input", liveGold);
  goldForm.addEventListener("submit", (event) => {
    event.preventDefault();
    refresh(goldForm, goldResult);
  });
}
