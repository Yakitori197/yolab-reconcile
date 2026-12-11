"use strict";
const $ = (s) => document.querySelector(s),
  app = $("#app");
const esc = (v) =>
  String(v ?? "—").replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );
const num = (v) => (v == null ? "待確認" : Number(v).toLocaleString("zh-TW"));
const tables = {
  bank: "銀行入帳",
  customer_invoices: "客戶發票",
  supplier_invoices: "供應商發票",
  purchase_orders: "採購單",
  receipts: "進貨單",
  shipments: "出貨單",
  counts: "盤點數量",
  movements: "庫存異動",
  opening: "期初庫存",
};
const labels = {
  id: "單據",
  doc: "異動單號",
  location: "倉位",
  product: "料號",
  kind: "異動類型",
  quantity: "數量",
  price: "單價",
  amount: "金額",
  tax: "稅額",
  total: "總計",
  partner: "交易對象",
  date: "日期",
  due: "到期日",
  po: "採購單",
  receipt: "進貨單",
  shipment: "出貨單",
  number: "發票號碼",
  actor: "登記人",
  other: "對方倉位",
  movement: "異動編號",
  document: "單號",
  line: "列次",
};
let state,
  section = "庫存",
  selected = "",
  filter = "全部",
  current = "",
  timer;
const role = $("#role");
role.value = localStorage.getItem("yolab-role") || "主管";
function notice(msg) {
  $("#notice").textContent = msg;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#notice").textContent = ""), 6500);
}
async function api(url, options) {
  const r = await fetch(url, options).catch(() => {
    throw Error("目前無法連線，請檢查網路後重試");
  });
  if (!r.ok) {
    let message = "請稍後再試";
    try {
      message = (await r.json()).detail || message;
    } catch {}
    throw Error(message);
  }
  return r.json();
}
function post(url, data) {
  return api(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}
function title(name, sub, actions = "") {
  return (
    '<div class="title"><div><h1>' +
    esc(name) +
    "</h1><p>" +
    esc(sub) +
    '</p></div><div class="actions">' +
    actions +
    "</div></div>"
  );
}
function status(i) {
  return i.status_label || { 綠: "相符", 黃: "需確認", 紅: "不符" }[i.status];
}
function badge(i) {
  const neutral = ["未到期", "今日到期"].includes(i.status_label);
  return (
    '<span class="badge ' +
    (neutral ? "" : { 綠: "green", 黃: "yellow", 紅: "red" }[i.status]) +
    '">' +
    esc(status(i)) +
    "</span>"
  );
}
function unresolved(i) {
  return i.status !== "綠" && !state.decisions[i.id]?.resolved;
}
function metrics() {
  return (
    '<div class="metrics">' +
    [
      ["庫存差異", state.summary.inventory, "項"],
      ["可能多付", state.summary.overpayment],
      ["可能少收", state.summary.underbilling],
      ["逾期未收", state.summary.overdue],
    ]
      .map(
        ([label, v, unit]) =>
          '<div class="metric"><span>' +
          label +
          "</span>" +
          (unit ? "" : "<em>NT$</em>") +
          "<b>" +
          num(v) +
          "</b> " +
          (unit || "") +
          "</div>",
      )
      .join("") +
    "</div>"
  );
}
function home() {
  app.innerHTML =
    '<section class="hero"><h1>帳實核對</h1><p>從倉位到收款，逐筆確認數量與金額差異。</p><button id="sample">載入範例資料</button></section><div class="home-links"><a href="#count">庫存盤點（手機）</a><a href="#review">核對總覽</a><a href="#import">匯入資料</a></div>';
  $("#sample").onclick = async () => {
    await post("/api/sample");
    location.hash = "review";
    notice("已載入星禾試製展示期");
  };
}
function fields(row, keys, highlight = []) {
  return (
    "<dl>" +
    keys
      .filter((k) => row[k] != null && row[k] !== "")
      .map(
        (k) =>
          "<dt>" +
          esc(labels[k] || k) +
          '</dt><dd class="' +
          (highlight.includes(k) ? "diff" : "") +
          '">' +
          esc(row[k]) +
          "</dd>",
      )
      .join("") +
    "</dl>"
  );
}
function fact(label, value, diff) {
  return (
    '<div class="fact ' +
    (diff ? "diff" : "") +
    '"><small>' +
    esc(label) +
    "</small><b>" +
    esc(value) +
    "</b></div>"
  );
}
function detail(i) {
  const decision = state.decisions[i.id],
    stock = i.section === "庫存",
    compare = i.comparison || [],
    options = state.options[i.section],
    imp = i.impact;
  const caption = stock
    ? ["帳上應有", "實盤數量", "數量差異"]
    : i.section === "應收"
      ? ["應收金額", "配對入帳", "未收餘額"]
      : i.section === "應付"
        ? ["核對基準", "發票金額", "可能多付"]
        : ["比對基準", "對照數量", "數量差異"];
  let out =
    '<div class="bar"><h2 class="detail-id">' +
    esc(i.document || i.id) +
    "</h2>" +
    badge(i) +
    '</div><div class="facts">' +
    fact(caption[0], num(i.expected)) +
    fact(caption[1], num(i.actual)) +
    fact(
      caption[2],
      num(i.section === "應收" ? imp.amount : i.delta),
      Boolean(i.delta) && !i.status_label,
    ) +
    "</div>";
  if (i.method) out += '<p class="muted">配對方式　' + esc(i.method) + "</p>";
  if (i.section === "交叉檢查")
    out +=
      "<p>" +
      esc(imp.type) +
      "　" +
      (imp.amount == null ? "待定價" : "NT$" + num(imp.amount)) +
      "</p>";
  out +=
    "<h3>原因與證據</h3>" +
    i.reasons
      .map(
        (r) =>
          '<div class="reason"><b>' +
          esc(r.label) +
          "</b><div>" +
          r.evidence
            .map(
              (ref) =>
                '<button class="ref" data-ref="' +
                esc(ref) +
                '">' +
                esc(ref) +
                "</button>",
            )
            .join("") +
          "</div></div>",
      )
      .join("");
  if (compare.length) {
    out +=
      '<h3>單據對照</h3><div class="docs">' +
      compare
        .map((r) => {
          const highlight = [
            "quantity",
            "price",
            "tax",
            "amount",
            "total",
          ].filter(
            (k) =>
              r[k] != null &&
              compare.some((other) => other[k] != null && other[k] !== r[k]),
          );
          return (
            '<div class="doc"><b>' +
            esc(r.id) +
            "</b>" +
            fields(
              r,
              [
                "quantity",
                "price",
                "amount",
                "tax",
                "total",
                "due",
                "存入金額",
              ],
              highlight,
            ) +
            "</div>"
          );
        })
        .join("") +
      "</div>";
  }
  if (decision)
    out +=
      "<p>上次處理　" +
      esc(decision.action) +
      " · " +
      esc(decision.note) +
      "</p>";
  if (!state.closed && i.status !== "綠")
    out +=
      '<form id="decision" class="form"><label>處理方式<select name="action" required><option value="">請選擇</option>' +
      options.map((v) => "<option>" + esc(v) + "</option>").join("") +
      '</select></label><label>原因與註記<textarea name="note" required placeholder="記下判斷依據"></textarea></label><button class="primary">儲存處理紀錄</button></form>';
  return out;
}
function aging() {
  const rows = Object.entries(state.aging),
    bands = Object.keys(rows[0]?.[1] || {});
  return (
    '<section class="panel"><h2>客戶帳齡</h2><p class="muted">依 ' +
    esc(state.as_of) +
    ' 的未收餘額，單位為新臺幣。</p><div class="scroll"><table><tr><th>客戶</th>' +
    bands
      .map(
        (b) =>
          "<th>" +
          esc(
            /^[0-9]/.test(b)
              ? "逾期 " + (b === "90 天以上" ? "91 天以上" : b + " 天")
              : b,
          ) +
          "</th>",
      )
      .join("") +
    "</tr>" +
    rows
      .map(
        ([name, v]) =>
          "<tr><td>" +
          esc(name) +
          "</td>" +
          bands.map((k) => "<td>" + num(v[k]) + "</td>").join("") +
          "</tr>",
      )
      .join("") +
    "</table></div></section>"
  );
}
function drafts() {
  return (
    '<section class="panel"><h2>催收草稿</h2>' +
    Object.entries(state.drafts)
      .map(
        ([name, msg]) =>
          "<details><summary>" +
          esc(name) +
          "</summary><pre>" +
          esc(msg) +
          '</pre><button data-copy="' +
          esc(name) +
          '">複製草稿</button></details>',
      )
      .join("") +
    (Object.keys(state.drafts).length ? "" : "目前沒有逾期款項") +
    "</section>"
  );
}
function review() {
  const pending = state.items.filter(unresolved).length,
    manager = role.value === "主管";
  const actions = state.closed
    ? '<a class="button primary" href="/api/export" download>匯出 Excel 報告</a>'
    : manager
      ? '<button id="close" ' + (pending ? "disabled" : "") + ">結案</button>"
      : "";
  const list = state.items.filter(
    (i) => i.section === section && (filter !== "待處理" || unresolved(i)),
  );
  const i = list.find((x) => x.id === selected) || list[0];
  selected = i?.id || "";
  app.innerHTML =
    title(
      "核對總覽",
      "核對日 " +
        state.as_of +
        "　／　" +
        (state.closed ? "已結案" : pending + " 項待處理"),
      actions,
    ) +
    metrics() +
    '<div class="tabs" role="tablist">' +
    ["庫存", "應付", "應收", "交叉檢查"]
      .map(
        (s) =>
          '<button role="tab" aria-selected="' +
          (s === section) +
          '" data-section="' +
          s +
          '">' +
          s +
          "</button>",
      )
      .join("") +
    "</div>" +
    (section === "應收" ? aging() : "") +
    '<div class="split"><section class="panel"><div class="bar"><h2>' +
    section +
    '清單</h2><select aria-label="篩選項目" id="filter"><option>全部</option><option>待處理</option></select></div><div class="items">' +
    list
      .map(
        (r) =>
          '<button class="item ' +
          (r.id === selected ? "selected" : "") +
          '" data-item="' +
          esc(r.id) +
          '"><span class="bar"><strong>' +
          esc(r.document || r.id) +
          "</strong>" +
          badge(r) +
          "</span><small>" +
          esc(r.reasons[0].label) +
          (state.decisions[r.id]?.resolved ? " · 已處理" : "") +
          "</small></button>",
      )
      .join("") +
    (list.length ? "" : '<p class="empty">目前沒有符合條件的項目</p>') +
    '</div></section><section class="panel" id="detail">' +
    (i ? detail(i) : "請切換分頁或篩選條件") +
    "</section></div>" +
    (section === "應收" ? drafts() : "") +
    '<details class="panel"><summary>處理紀錄（' +
    state.audit.length +
    "）與盤點紀錄（" +
    state.count_history.length +
    "）</summary>" +
    state.audit
      .map(
        (e) =>
          "<p>" +
          esc(e.item + " · " + e.actor + " · " + e.action + " · " + e.note) +
          "</p>",
      )
      .join("") +
    state.count_history
      .map(
        (e) =>
          "<p>" +
          esc(
            e.key +
              " · " +
              e.before +
              " → " +
              e.quantity +
              (e.recount ? " · 需複數" : ""),
          ) +
          "</p>",
      )
      .join("") +
    "</details>";
  $("#filter").value = filter;
  $("#filter").onchange = (e) => {
    filter = e.target.value;
    review();
  };
  if ($("#close"))
    $("#close").onclick = async () => {
      await post("/api/close");
      await refresh();
      notice("已結案，可以匯出 Excel 報告");
    };
  if ($("#decision"))
    $("#decision").onsubmit = async (e) => {
      e.preventDefault();
      const data = Object.fromEntries(new FormData(e.target));
      await post("/api/items/" + encodeURIComponent(selected) + "/handle", {
        ...data,
        actor: role.value,
      });
      await refresh();
      notice("已儲存處理紀錄");
    };
}
async function refresh() {
  state = await api("/api/review");
  if (current === "review") review();
}
function imports() {
  app.innerHTML =
    title("匯入資料", "每次替換一張資料表並重新核對。") +
    '<form class="panel form" id="upload"><label>資料表<select name="table">' +
    Object.entries(tables)
      .map(([k, v]) => '<option value="' + k + '">' + v + "</option>")
      .join("") +
    '</select></label><label>選擇檔案<input type="file" accept=".csv,.xlsx" required></label><p class="muted">支援 UTF-8、Big5 CSV 或 Excel，最多 5 MiB。單據入帳匯出的 CSV 可直接匯入。</p><button class="primary">匯入並核對</button><p id="result" role="status"></p></form>';
  $("#upload").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target.querySelector("input").files[0];
    try {
      const r = await api(
        "/api/import?" +
          new URLSearchParams({
            table: e.target.table.value,
            filename: f.name,
          }),
        { method: "POST", body: f },
      );
      $("#result").textContent = "已匯入 " + r.rows + " 列資料。";
      $("#result").insertAdjacentHTML(
        "beforeend",
        ' <a href="#review">查看核對總覽</a>',
      );
    } catch (err) {
      $("#result").textContent = err.message;
    }
  };
}
app.addEventListener("click", async (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.section) {
    section = b.dataset.section;
    selected = "";
    review();
  }
  if (b.dataset.item) {
    selected = b.dataset.item;
    review();
    if (innerWidth < 720) $("#detail").scrollIntoView();
  }
  if (b.dataset.ref) {
    const row = await api("/api/evidence/" + encodeURIComponent(b.dataset.ref));
    $("#evidence section").innerHTML =
      "<h2>" + esc(b.dataset.ref) + "</h2>" + fields(row, Object.keys(row));
    $("#evidence").showModal();
  }
  if (b.dataset.copy) {
    const msg = state.drafts[b.dataset.copy];
    if (navigator.clipboard) await navigator.clipboard.writeText(msg);
    else {
      const t = document.createElement("textarea");
      t.value = msg;
      document.body.append(t);
      t.select();
      document.execCommand("copy");
      t.remove();
    }
    notice("已複製草稿");
  }
});
$("#dismiss").onclick = () => $("#evidence").close();
role.onchange = () => {
  localStorage.setItem("yolab-role", role.value);
  if (current === "review") review();
};
async function render() {
  clearTimeout(timer);
  $("#notice").textContent = "";
  current = location.hash.slice(1) || "home";
  document
    .querySelectorAll("nav a")
    .forEach((a) => a.classList.toggle("active", a.hash === "#" + current));
  try {
    if (current === "review") await refresh();
    else if (current === "count") await openCount();
    else if (current === "import") imports();
    else home();
  } catch (e) {
    app.innerHTML =
      '<div class="panel"><h2>無法載入</h2><p>' +
      esc(e.message) +
      '</p><button id="retry">重試</button></div>';
    $("#retry").onclick = render;
  }
}
addEventListener("hashchange", render);
addEventListener("DOMContentLoaded", render);
addEventListener("unhandledrejection", (e) => {
  notice(e.reason?.message || "操作失敗，請重試");
});
if ("serviceWorker" in navigator)
  navigator.serviceWorker.register("/sw.js").catch(() => {});
