"use strict";
const countKey = "yolab-count-v1";
let countState;
function persist() {
  localStorage.setItem(countKey, JSON.stringify(countState));
}
async function openCount() {
  countState = JSON.parse(localStorage.getItem(countKey) || "null");
  let route;
  try {
    route = await api("/api/route");
  } catch (e) {
    if (!countState) throw Error("首次盤點請先連線下載巡倉資料");
    notice("離線盤點，資料將暫存在本機");
  }
  if (route) {
    if (!countState || route.period !== countState.route.period) {
      if (
        countState &&
        (countState.pending.length || Object.keys(countState.edits).length)
      ) {
        app.innerHTML =
          title(
            "盤點期別已變更",
            "本機仍有上一期暫存。確認後才能開始新一期。",
          ) + '<button id="replace">捨棄舊暫存並重新載入</button>';
        $("#replace").onclick = () => {
          if (confirm("確定捨棄上一期的本機盤點資料？")) {
            localStorage.removeItem(countKey);
            openCount();
          }
        };
        return;
      }
      countState = { route, index: 0, pending: [], edits: {}, last: {} };
    } else {
      countState.route = route;
    }
    persist();
  }
  if (current === "count") drawCount();
}
function drawCount() {
  const c = countState,
    rows = c.route.rows;
  if (!rows.length) {
    app.innerHTML = title("庫存盤點", "目前沒有可盤點的倉位。");
    return;
  }
  const r = rows[c.index],
    edit = c.edits[r.key] || {},
    last = c.last[r.key],
    draft = c.pending.filter((v) => v.key === r.key).at(-1);
  app.innerHTML =
    '<div class="count">' +
    title("庫存盤點", "巡倉路線　" + (c.index + 1) + " / " + rows.length) +
    '<progress max="' +
    rows.length +
    '" value="' +
    (c.index + 1) +
    '"></progress><div class="slot"><small>目前倉位</small><h2>' +
    esc(r.location) +
    "</h2><p>" +
    esc(r.product) +
    "　" +
    esc(r.name) +
    '</p></div><div class="panel countbox"><label for="qty">實盤數量（' +
    esc(r.unit) +
    '）</label><div class="stepper"><button id="minus" aria-label="減一">−</button><input id="qty" inputmode="numeric" type="number" step="1" min="0" placeholder="輸入數量"><button id="plus" aria-label="加一">＋</button></div><label class="check"><input type="checkbox" id="recount">需要複數</label>' +
    (draft || last
      ? '<p class="muted">上次填寫 ' +
        esc((draft || last).quantity) +
        " " +
        esc(r.unit) +
        ((draft || last).recount ? "，待複數" : "") +
        "</p>"
      : "") +
    '<div class="actions"><button class="primary" id="savecount">暫存本倉位</button></div></div><div class="bar"><button id="prev">上一倉位</button><button id="next">下一倉位</button></div><div class="panel bottom"><div class="bar"><strong>待上傳 ' +
    c.pending.length +
    ' 筆</strong><button id="sync">上傳盤點</button></div><p class="muted">離線可繼續填寫，連線後按上傳。</p></div></div>';
  const qty = $("#qty"),
    mark = $("#recount");
  qty.value = edit.value ?? "";
  mark.checked = Boolean(edit.recount);
  const saveEdit = () => {
    c.edits[r.key] = { value: qty.value, recount: mark.checked };
    persist();
  };
  qty.oninput = saveEdit;
  mark.onchange = saveEdit;
  $("#minus").onclick = () => {
    qty.value = Math.max(0, Number(qty.value || 0) - 1);
    saveEdit();
  };
  $("#plus").onclick = () => {
    qty.value = Number(qty.value || 0) + 1;
    saveEdit();
  };
  for (const [id, step] of [
    ["prev", -1],
    ["next", 1],
  ]) {
    const b = $("#" + id);
    b.disabled = !rows[c.index + step];
    b.onclick = () => {
      c.index += step;
      persist();
      drawCount();
    };
  }
  $("#savecount").disabled = c.route.closed;
  $("#savecount").onclick = () => {
    if (
      qty.value === "" ||
      !Number.isSafeInteger(Number(qty.value)) ||
      Number(qty.value) < 0
    ) {
      notice("請輸入零或正整數");
      return;
    }
    const prior = c.pending.filter((e) => e.key === r.key).at(-1);
    const token = Array.from(crypto.getRandomValues(new Uint32Array(4)), (n) =>
      n.toString(16).padStart(8, "0"),
    ).join("");
    c.pending.push({
      key: r.key,
      token,
      version: prior ? prior.version + 1 : r.version,
      quantity: Number(qty.value),
      recount: mark.checked,
    });
    delete c.edits[r.key];
    persist();
    drawCount();
    notice("已暫存本倉位");
  };
  $("#sync").disabled = !c.pending.length;
  $("#sync").onclick = async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    try {
      const batch = c.pending.slice();
      await post("/api/counts", { period: c.route.period, entries: batch });
      for (const v of batch) {
        c.last[v.key] = v;
        rows.find((r) => r.key === v.key).version = v.version + 1;
      }
      c.pending.splice(0, batch.length);
      persist();
      if (current === "count") drawCount();
      notice("已上傳 " + batch.length + " 筆盤點紀錄");
    } catch (err) {
      b.disabled = false;
      notice(navigator.onLine ? err.message : "目前離線，盤點已保留在本機");
    }
  };
}
