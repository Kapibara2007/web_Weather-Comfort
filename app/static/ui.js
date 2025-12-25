"use strict";

function $(id) {
  return document.getElementById(id);
}

const UI = {
  toast: $("toast"),
  toastKind: $("toastKind"),
  toastBody: $("toastBody"),
  toastClose: $("toastClose"),

  apiDot: $("apiDot"),
  apiText: $("apiText"),

  email: $("email"),
  lat: $("lat"),
  lon: $("lon"),
  days: $("days"),

  btnRegister: $("btnRegister"),
  btnUseDemo: $("btnUseDemo"),

  userIdOut: $("userIdOut"),
  userIdRun: $("userIdRun"),
  userIdHistory: $("userIdHistory"),

  btnRun: $("btnRun"),
  btnRunFromSaved: $("btnRunFromSaved"),
  runSummary: $("runSummary"),
  runBars: $("runBars"),
  runTableWrap: $("runTableWrap"),

  btnHistory: $("btnHistory"),
  btnHistoryFromSaved: $("btnHistoryFromSaved"),
  historyTableWrap: $("historyTableWrap"),
};

const STORAGE_KEYS = {
  userId: "user_id",
};

function toNumber(value) {
  if (value === null || value === undefined) return null;

  const trimmed = String(value).trim().replace(",", ".");
  if (trimmed === "") return null;

  const num = Number(trimmed);
  return Number.isFinite(num) ? num : null;
}

function scoreClass(score) {
  if (score >= 70) return "good";
  if (score >= 40) return "mid";
  return "bad";
}

function hideToast() {
  UI.toast.classList.remove("show");
}

function toast(kind, body) {
  UI.toastKind.textContent = String(kind);
  UI.toastBody.textContent = String(body);

  UI.toast.classList.add("show");

  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(hideToast, 5200);
}

async function api(path, options) {
  const finalOptions = {
    headers: { "Content-Type": "application/json" },
  };

  if (options) {
    for (const key of Object.keys(options)) {
      finalOptions[key] = options[key];
    }
  }

  const res = await fetch(path, finalOptions);
  const text = await res.text();

  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }

  if (!res.ok) {
    const detail =
      data && (data.detail || data.message)
        ? data.detail || data.message
        : text || res.statusText;
    throw new Error(detail);
  }

  return data;
}

async function checkApi() {
  try {
    await api("/", { method: "GET", headers: {} });
    UI.apiDot.className = "dot ok";
    UI.apiText.textContent = "online";
  } catch {
    UI.apiDot.className = "dot bad";
    UI.apiText.textContent = "offline";
  }
}

function setSavedUserId(userId) {
  if (!userId) return;

  const str = String(userId);
  localStorage.setItem(STORAGE_KEYS.userId, str);

  UI.userIdOut.textContent = str;
  UI.userIdRun.value = str;
  UI.userIdHistory.value = str;
}

function getSavedUserId() {
  const raw = localStorage.getItem(STORAGE_KEYS.userId);
  const num = raw ? Number(raw) : null;

  if (!Number.isFinite(num)) return null;
  if (num <= 0) return null;
  return num;
}

function renderTable(items) {
  if (!items || items.length === 0) {
    return "<div class='small muted'>Пусто.</div>";
  }

  const head = `
    <table>
      <thead>
        <tr>
          <th>date</th>
          <th>t_min</th>
          <th>t_max</th>
          <th>rain_mm</th>
          <th>wind_mps</th>
          <th>score</th>
        </tr>
      </thead>
      <tbody>
  `;

  const rows = items
    .map((d) => {
      const score = Number(d.score);
      const cls = scoreClass(score);

      return `
        <tr>
          <td class="mono">${String(d.date)}</td>
          <td>${Number(d.t_min).toFixed(1)}</td>
          <td>${Number(d.t_max).toFixed(1)}</td>
          <td>${Number(d.rain_mm).toFixed(1)}</td>
          <td>${Number(d.wind_mps).toFixed(1)}</td>
          <td class="score ${cls}">${score}</td>
        </tr>
      `;
    })
    .join("");

  return head + rows + "</tbody></table>";
}

function renderBars(items, el) {
  if (!items || items.length === 0) {
    el.style.display = "none";
    el.innerHTML = "";
    return;
  }

  const barsHtml = items
    .map((d) => {
      const score = Math.max(0, Math.min(100, Number(d.score)));
      const cls = score >= 70 ? "good" : score >= 40 ? "mid" : "low";

      const dateText = String(d.date || "");
      const shortDate = dateText.length >= 10 ? dateText.slice(5, 10) : dateText;

      const title = [
        `${dateText}`,
        `score=${score}`,
        `t=${Number(d.t_min).toFixed(1)}..${Number(d.t_max).toFixed(1)}°C`,
        `rain=${Number(d.rain_mm).toFixed(1)}mm`,
        `wind=${Number(d.wind_mps).toFixed(1)}m/s`,
      ].join(" • ");

      return `
        <div class="barwrap" title="${title}">
          <div class="bararea">
            <div class="bar ${cls}" style="--p:${score}">
              <div class="barvalue">${score}</div>
            </div>
          </div>
          <div class="barlabel mono">${shortDate}</div>
        </div>
      `;
    })
    .join("");

  el.innerHTML = barsHtml;
  el.style.display = "flex";
}

function useDemoValues() {
  UI.email.value = "demo@example.com";
  UI.lat.value = "55.7558";
  UI.lon.value = "37.6176";
  UI.days.value = "3";

  toast("Подсказка", "Заполнен пример. Нажмите <Сохранить>.");
}

async function registerUser() {
  const email = UI.email.value.trim();
  const lat = toNumber(UI.lat.value);
  const lon = toNumber(UI.lon.value);
  const days = toNumber(UI.days.value) ?? 3;

  if (!email) return toast("Ошибка", "Укажите email.");
  if (lat === null) return toast("Ошибка", "Укажите широту (lat).");
  if (lon === null) return toast("Ошибка", "Укажите долготу (lon).");

  try {
    const out = await api("/register", {
      method: "POST",
      body: JSON.stringify({ email, lat, lon, days }),
    });

    setSavedUserId(out.user_id);
    toast("OK", `user_id = ${out.user_id}`);
  } catch (e) {
    toast("Ошибка", e.message || String(e));
  }
}

function putSavedUserIdToRunForm() {
  const userId = getSavedUserId();
  if (!userId) {
    return toast(
      "Подсказка",
      "Сохранённый user_id не найден. Сначала зарегистрируйтесь.",
    );
  }

  UI.userIdRun.value = String(userId);
  toast("OK", `user_id = ${userId}`);
}

async function runComfort() {
  const userId = toNumber(UI.userIdRun.value);
  if (!userId || userId < 1) return toast("Ошибка", "Укажите корректный user_id.");

  UI.runSummary.textContent = "Выполняю запрос:";
  UI.runTableWrap.innerHTML = "";
  renderBars([], UI.runBars);

  try {
    const out = await api("/comfort/run", {
      method: "POST",
      body: JSON.stringify({ user_id: userId }),
    });

    setSavedUserId(userId);
    UI.runSummary.textContent = `OK: days_processed=${out.days_processed}`;
    renderBars(out.result || [], UI.runBars);
    UI.runTableWrap.innerHTML = renderTable(out.result || []);
    toast("OK", "Расчёт выполнен.");
  } catch (e) {
    UI.runSummary.textContent = "Ошибка запроса.";
    toast("Ошибка", e.message || String(e));
  }
}

function putSavedUserIdToHistoryForm() {
  const userId = getSavedUserId();
  if (!userId) {
    return toast(
      "Подсказка",
      "Сохранённый user_id не найден. Сначала зарегистрируйтесь.",
    );
  }

  UI.userIdHistory.value = String(userId);
  toast("OK", `user_id = ${userId}`);
}

async function loadHistory() {
  const userId = toNumber(UI.userIdHistory.value);
  if (!userId || userId < 1) return toast("Ошибка", "Укажите корректный user_id.");

  UI.historyTableWrap.innerHTML = "<div class='small muted'>Загружаю:</div>";

  try {
    const out = await api(
      `/comfort/history?user_id=${encodeURIComponent(String(userId))}`,
      { method: "GET", headers: {} },
    );

    setSavedUserId(userId);
    UI.historyTableWrap.innerHTML = renderTable(out.items || []);
    toast("OK", "История загружена.");
  } catch (e) {
    UI.historyTableWrap.innerHTML = "<div class='small muted'>Ошибка.</div>";
    toast("Ошибка", e.message || String(e));
  }
}

function wireEvents() {
  UI.toastClose.addEventListener("click", hideToast);

  UI.btnUseDemo.addEventListener("click", useDemoValues);
  UI.btnRegister.addEventListener("click", registerUser);

  UI.btnRunFromSaved.addEventListener("click", putSavedUserIdToRunForm);
  UI.btnRun.addEventListener("click", runComfort);

  UI.btnHistoryFromSaved.addEventListener("click", putSavedUserIdToHistoryForm);
  UI.btnHistory.addEventListener("click", loadHistory);
}

(async function boot() {
  wireEvents();

  await checkApi();

  const saved = getSavedUserId();
  if (saved) setSavedUserId(saved);
})();
