<img src="static/yolab-logo.png" alt="YoLab" width="64">

# 帳實核對

倉管用手機盤點，採購、進貨、發票與收款自動配對；只看待處理差異與影響金額，由人確認後結案。

[![應付核對總覽、單價差異與單據證據](docs/screenshots/overview.png)](docs/screenshots/overview.png)

| 客戶帳齡與應收核對 | 手機巡倉盲盤 |
| --- | --- |
| [![客戶帳齡按到期狀態分列](docs/screenshots/aging.png)](docs/screenshots/aging.png) | [<img src="docs/screenshots/count-mobile.png" alt="手機盤點與複數" width="190">](docs/screenshots/count-mobile.png) |

**虛構資料、固定測試集**共 40 期、360 個庫存差異項目。有差異卻顯示相符的項目數為 **0**。多重異常的 40 個項目中，40 個都在前三項建議內列出兩種原因。應付、應收與交叉檢查的錯綠也各為 0。可能多付、可能少收與逾期未收的逐筆最大誤差各為 0 元。[完整評測與計分口徑](docs/metrics.md)

**可依需求客製**養殖、零售或醫材的盤點對象、QR 碼或條碼掃描、ERP 與會計匯出欄位、銀行對帳檔、容許差及配對規則、催收範本與 LINE／Email 發送方式、單據入帳串接、每月排程。

所有名稱、單據、統編、盤點與銀行入帳都是虛構資料。數字只描述固定測試集，真實導入成效與節省工時尚未驗證。原因由規則根據紀錄推測，最終由人確認。本機展示不串接銀行或會計系統，催收僅產生草稿。

## 試用帳實核對

在專案根目錄使用 Python 3.12。Windows PowerShell 可執行以下指令。

```powershell
python scripts/demo.py
```

首次執行需要網路安裝鎖定依賴。開啟 [帳實核對首頁](http://127.0.0.1:8768/)，按「載入範例資料」。按 Enter 或 Ctrl+C 結束。真手機測試時，讓兩台裝置加入同一個信任的網路，將電腦的區網 IPv4 傳給 `python scripts/demo.py --host 區網IPv4`，再用手機開啟終端顯示的網址。

- 倉管在「庫存盤點」逐倉位填量，按「暫存本倉位」，連線後按「上傳盤點」。需複數時勾選後保存第一次數量，複點後再存第二次並上傳。兩次紀錄可在總覽與結案 Excel 查閱。
- 已開啟的盤點頁在斷線時可繼續填寫。草稿與路線保存在該瀏覽器。斷線後從已關閉的頁面重新進入需要先連線載入過，並使用 localhost 或 HTTPS 以啟用離線頁面快取；手機以一般區網 HTTP 操作時請保留分頁，恢復連線後可重開接續。
- 核對總覽可篩選「待處理」、點選單據證據與填寫處理原因。主管於所有黃、紅項目處理與必要複數都完成後結案並匯出 Excel。角色下拉控制介面，沒有登入驗證。
- 帳齡依核對日分為「未到期」「今日到期」「逾期 1–30／31–60／61–90／91 天以上」及「缺到期日」。正常等候入帳以中性色呈現，缺到期日顯示「待補到期日」。金額、稅額不符仍會標紅。

亦可開啟 [本機 API 操作頁](http://127.0.0.1:8768/docs)。於 GET /api/review 取得項目，依原因的 evidence 編號查詢 GET /api/evidence/{ref}。選用 POST /api/items/{key}/handle，填入角色「倉管」、處理方式「接受差異」與判斷依據。要求複數會保留未處理狀態。所有黃、紅項目處理完成後，POST /api/close 才能結案。GET /api/audit 可查詢調整前後的處理決定。服務重新啟動會清除本次決定。

## 應付、應收與交叉檢查

GET /api/review 的 summary 是本期摘要。固定展示期有 9 個庫存差異，可能多付 NT$17,262、可能少收 NT$5,200、逾期未收 NT$6,600。items 可依 section 與 status 查詢，紅黃項目列在前面。comparison 列出對照單據，原因附 evidence 編號；GET /api/evidence/{ref} 可查看原始內容。allocations 是銀行入帳的建議分攤，aging 是依到期日計算的客戶帳齡，drafts 提供可複製的催收草稿。

可能多付採正數。單價差以已入庫件數計，短交以發票單價計，整張重複或無進貨的發票按含稅總計。交叉出入庫按單據與料號彙總，扣除應付已計入的短交。缺發票單價或同組單價無法唯一認定時，金額留空且計入 unpriced，摘要只加總可定價的差異。

### 匯入自己的資料

由首頁進入「匯入資料」，選擇資料表及檔案，按「匯入並核對」。API 使用者可於 /docs 開啟 POST /api/import，指定 table 與含副檔名的 filename，送出原始檔案內容。每次替換指定資料表並立即重算，其餘資料表保留。產生人工處理紀錄後，請重開服務開始新一期。原始上傳檔、匯入資料與配對都只留在記憶體。用 curl 試傳隨附網銀檔：

```powershell
curl.exe -X POST "http://127.0.0.1:8768/api/import?table=bank&filename=bank.csv" -H "Content-Type: text/csv" --data-binary "@samples/bank.csv"
```

table 支援 opening、counts、movements、purchase_orders、receipts、shipments、supplier_invoices、customer_invoices、bank。支援不超過 5 MiB 的 UTF-8／Big5 CSV 與 XLSX 第一張作用中工作表。範例欄名在 config/import.toml，亦接受 period.json 使用的英文欄名（網銀欄位依 bank.csv）。本版匯入數量與金額使用非負整數。

單據入帳輸出的 CSV 直接選擇對應的採購、進貨或發票資料表。其表頭稅額依各列金額比例分攤，避免每列重算整張稅額。匯出檔缺少到期日時，未收款列在「缺到期日」，需補資料才能計算逾期。應付規則配對列黃；同額入帳有多個可能對象時保留待辨識。客戶名稱配合金額搜尋合併付款時，每個候選集合至多 12 張，超出可在備註列明發票號碼。

## 重現資料與評測

在已啟用的 venv 執行以下指令；也可以將 python 換成上述 venv 內的直譯器。

```powershell
python -m pytest
python -m reconcile.evaluate
python -m reconcile.evaluate --seed 8731 --periods 3 --output .tmp/alternate.md
python scripts/make_samples.py --seed 8731 --output .tmp/sample
python scripts/demo.py --check
```

samples/period.json 是 API 讀取的展示期，修改異動或盤點量後重啟服務可重算。samples/answers.json 是獨立真值，samples/bank.csv 是虛構網銀格式。歷史出貨另標 prior_period，用於期初應收，這些出貨不列入本月庫存。金額為新臺幣，庫存量沿用各料號單位。

**English.** Reconcile inventory, purchasing documents, customer invoices and bank deposits. Inspect the supporting records, document a decision and resolve all exceptions before closing the period. The sample factory and its transactions are fictional.

技術採 FastAPI、原生 HTML／CSS／JavaScript 與 openpyxl。程式採 [MIT 授權](LICENSE)。GitHub Actions 已設定 Windows 與 Ubuntu 驗證，目前僅在本機 Windows 執行。

[里程碑與交付範圍](docs/PLAN.md) · [驗證與交接](docs/AI_HANDOFF.md)
