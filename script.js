
// 🎀 Silver Expo 銀髮展覽通

const $ = id => document.getElementById(id);

let exhibitions = [];

const filters = [
  "search", "category", "region",
  "country", "year", "month", "status"
];

const statusNames = {
  upcoming: "即將開始",
  ongoing: "展覽中",
  ended: "已結束",
  unknown: "日期待公布"
};

const categoryStyles = {
  "輔具": "tag-assist",
  "長照": "tag-care",
  "遠距醫療": "tag-remote",
  "智慧醫療": "tag-smart"
};

// 🌷 安全處理文字

function escapeHTML(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    char => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;"
    })[char]
  );
}

function safeURL(value) {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol)
      ? url.href : "";
  } catch {
    return "";
  }
}

// 📅 日期與展覽狀態

function today() {
  return new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Taipei",
    year: "numeric",
    month: "2-digit",
    day: "2-digit"
  }).format(new Date());
}

function validDate(value) {
  return typeof value === "string" &&
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    !Number.isNaN(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 10) === value;
}

function getStatus(item) {
  const start = item.startDate;
  const end = item.endDate;

  if (!validDate(start) ||
      !validDate(end) ||
      end < start) {
    return "unknown";
  }

  const now = today();

  if (now < start) return "upcoming";
  if (now > end) return "ended";

  return "ongoing";
}

function getRegion(item) {
  return ["台灣", "臺灣", "Taiwan"]
    .includes(item.country)
    ? "國內" : "國外";
}

function getCategories(item) {
  return Array.isArray(item.categories)
    ? item.categories : [];
}

function formatDate(item) {
  if (!validDate(item.startDate)) {
    return "日期待官方公布";
  }

  const start = item.startDate.replaceAll("-", "/");

  if (!validDate(item.endDate)) {
    return start + " 起（結束日期待確認）";
  }

  const end = item.endDate.replaceAll("-", "/");

  return start === end
    ? start : `${start} ～ ${end}`;
}

// 💌 載入展覽資料

async function loadExhibitions() {
  try {
    $("error-message").hidden = true;

    const response = await fetch(
      "exhibitions.json",
      { cache: "no-store" }
    );

    if (!response.ok) {
      throw new Error("資料載入失敗");
    }

    const data = await response.json();

    const items = Array.isArray(data)
      ? data : data.exhibitions;

    if (!Array.isArray(items)) {
      throw new Error("資料格式錯誤");
    }

    exhibitions = items.filter(
      item => item && typeof item === "object"
    );

    setupOptions();
    updateStats();
    updateInformation(data);
    renderExhibitions();

  } catch (error) {
    console.error(error);

    $("result-count").textContent =
      "展覽資料載入失敗";

    $("exhibition-list").replaceChildren();
    $("empty-state").hidden = true;
    $("error-message").hidden = false;

    $("update-status").textContent =
      "目前無法確認資料更新狀態";
  }
}

// 🍬 自動建立篩選選項

function fillOptions(id, values) {
  const select = $(id);

  while (select.options.length > 1) {
    select.remove(1);
  }

  values.forEach(value => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    select.appendChild(option);
  });
}

function setupOptions() {
  const countries = [
    ...new Set(
      exhibitions.map(item => item.country)
        .filter(Boolean)
    )
  ].sort((a, b) =>
    a.localeCompare(b, "zh-Hant")
  );

  const years = new Set();

  exhibitions.forEach(item => {
    if (!validDate(item.startDate)) return;

    const start = Number(item.startDate.slice(0, 4));

    const end = validDate(item.endDate)
      ? Number(item.endDate.slice(0, 4))
      : start;

    for (let year = start;
         year <= Math.min(end, start + 10);
         year++) {
      years.add(String(year));
    }
  });

  fillOptions("country", countries);
  fillOptions("year", [...years].sort());
}

// 📊 首頁統計

function updateStats() {
  $("total-count").textContent =
    exhibitions.length;

  $("country-count").textContent =
    new Set(
      exhibitions.map(item => item.country)
        .filter(Boolean)
    ).size;

  $("upcoming-count").textContent =
    exhibitions.filter(item =>
      getStatus(item) === "upcoming"
    ).length;

  $("ongoing-count").textContent =
    exhibitions.filter(item =>
      getStatus(item) === "ongoing"
    ).length;
}

// 🔍 年份及月份篩選

function matchesPeriod(item, year, month) {
  if (!year && !month) return true;
  if (!validDate(item.startDate)) return false;

  const start = item.startDate.slice(0, 7);

  const end = validDate(item.endDate)
    ? item.endDate.slice(0, 7) : start;

  if (year && !month) {
    return start <= `${year}-12` &&
      end >= `${year}-01`;
  }

  const selectedMonth =
    String(month).padStart(2, "0");

  if (year && month) {
    const target = `${year}-${selectedMonth}`;
    return start <= target && end >= target;
  }

  const firstYear = Number(start.slice(0, 4));
  const lastYear = Number(end.slice(0, 4));

  for (let y = firstYear;
       y <= Math.min(lastYear, firstYear + 10);
       y++) {
    const target = `${y}-${selectedMonth}`;

    if (start <= target && end >= target) {
      return true;
    }
  }

  return false;
}

// 🎀 搜尋與篩選功能

function getFilteredExhibitions() {
  const keyword =
    $("search").value.trim().toLowerCase();

  const category = $("category").value;
  const region = $("region").value;
  const country = $("country").value;
  const year = $("year").value;
  const month = $("month").value;
  const status = $("status").value;

  return exhibitions.filter(item => {

    const searchable = [
      item.title,
      item.titleZh,
      item.titleEn,
      item.country,
      item.city,
      item.venue,
      item.description,
      ...getCategories(item)
    ].join(" ").toLowerCase();

    return (
      (!keyword || searchable.includes(keyword)) &&
      (!category ||
        getCategories(item).includes(category)) &&
      (!region || getRegion(item) === region) &&
      (!country || item.country === country) &&
      matchesPeriod(item, year, month) &&
      (!status || getStatus(item) === status)
    );
  });
}

// 🗓️ 展覽排序

function sortExhibitions(items) {
  const sort = $("sort").value;

  return [...items].sort((a, b) => {
    if (sort === "name") {
      return String(a.titleZh || a.title || "")
        .localeCompare(
          String(b.titleZh || b.title || ""),
          "zh-Hant"
        );
    }

    const dateA = validDate(a.startDate)
      ? a.startDate : "";

    const dateB = validDate(b.startDate)
      ? b.startDate : "";

    if (!dateA && !dateB) return 0;
    if (!dateA) return 1;
    if (!dateB) return -1;

    return sort === "date-desc"
      ? dateB.localeCompare(dateA)
      : dateA.localeCompare(dateB);
  });
}

// 🌸 建立粉嫩展覽卡片

function createCard(item) {
  const card = document.createElement("article");
  card.className = "exhibition-card";

  const status = getStatus(item);

  const title = item.titleZh ||
    item.title || item.titleEn ||
    "展覽名稱待確認";

  const officialURL =
    safeURL(item.url || item.officialUrl);

  const registrationURL =
    safeURL(item.registrationUrl);

  const location = [
    item.country,
    item.city,
    item.venue
  ].filter(Boolean).join("・");

  const tags = getCategories(item).map(category => `
    <span class="tag ${categoryStyles[category] || ""}">
      ${escapeHTML(category)}
    </span>
  `).join("");

  card.innerHTML = `
    <span class="status-badge status-${status}">
      ${statusNames[status]}
    </span>

    <h3>${escapeHTML(title)}</h3>

    ${item.titleEn ? `
      <p>${escapeHTML(item.titleEn)}</p>
    ` : ""}

    <div class="card-tags">
      ${tags}
    </div>

    <p>📅 ${escapeHTML(formatDate(item))}</p>

    <p>📍 ${escapeHTML(location || "地點待公布")}</p>

    <p>🌏 ${escapeHTML(getRegion(item))}</p>

    ${item.description ? `
      <p>${escapeHTML(item.description)}</p>
    ` : ""}

    <div class="card-actions">

      ${officialURL ? `
        <a href="${escapeHTML(officialURL)}"
          target="_blank"
          rel="noopener noreferrer">
          🎀 官方網站
        </a>
      ` : ""}

      ${registrationURL ? `
        <a href="${escapeHTML(registrationURL)}"
          target="_blank"
          rel="noopener noreferrer">
          🎟️ 報名資訊
        </a>
      ` : `
        <small>報名資訊請參考主辦單位公告</small>
      `}

    </div>
  `;

  return card;
}

// 💗 顯示展覽列表

function renderExhibitions() {
  const items = sortExhibitions(
    getFilteredExhibitions()
  );

  const list = $("exhibition-list");

  list.replaceChildren();

  $("result-count").textContent =
    `♡ 共找到 ${items.length} 筆展覽`;

  $("empty-state").hidden = items.length !== 0;

  items.forEach(item => {
    list.appendChild(createCard(item));
  });

  document.querySelectorAll(".category-card")
    .forEach(button => {
      const active = button.dataset.category ===
        $("category").value;

      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", active);
    });
}

// 💌 顯示資料更新時間

function updateInformation(data) {
  const updated = data.lastUpdated;

  if (updated && !Number.isNaN(Date.parse(updated))) {

    $("last-updated").textContent =
      new Date(updated).toLocaleString("zh-TW", {
        timeZone: "Asia/Taipei",
        hour12: false
      });

    $("last-updated").dateTime =
      new Date(updated).toISOString();

    $("update-status").textContent =
      data.updateStatus ||
      "已載入最近一次更新的展覽資料";

  } else {

    $("last-updated").textContent =
      "尚未取得更新時間";

    $("update-status").textContent =
      "自動更新狀態待確認";
  }
}

// 🌷 操作事件

filters.forEach(id => {
  $(id).addEventListener(
    id === "search" ? "input" : "change",
    renderExhibitions
  );
});

$("sort").addEventListener(
  "change", renderExhibitions
);

$("reset-filters").addEventListener("click", () => {
  filters.forEach(id => {
    $(id).value = "";
  });

  $("sort").value = "date-asc";

  renderExhibitions();
});

// 🍬 點擊分類卡片

document.querySelectorAll(".category-card")
  .forEach(button => {

    button.addEventListener("click", () => {

      const category = button.dataset.category;

      $("category").value =
        $("category").value === category
          ? "" : category;

      renderExhibitions();

      document.querySelector(".filter-panel")
        .scrollIntoView({ block: "start" });

    });
  });

// 🎀 返回網站頂端

$("back-to-top").addEventListener("click", () => {
  window.scrollTo({ top: 0 });
});

// ♡ 啟動網站

loadExhibitions();
