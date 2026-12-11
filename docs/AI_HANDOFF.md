# 帳實核對 M1 交接

2026-12-11。交付標籤 m1-review-1，供 Claude Code 獨立驗收。測試平台為 Windows、Python 3.12.0。

## 本次交付

已讀取單據入帳的主檔、匯出設定、README 與交接紀錄。沿用星禾試製、RING-042、BUSH-018、兩個客戶、一個供應商及其虛構統編。新增兩種原料。三倉合計 40 個倉位。scripts/make_samples.py 使用指定種子產生期初、期間異動、實盤、採購進貨發票、出貨發票及銀行 CSV。期初未收的舊發票附歷史出貨。正確答案另存，核對端只讀 period.json。

庫存按倉位和料號重算。公開 API 可查排名原因、取回引用單據、提交處理決定及結案。要求複數仍列待處理。處理與結案共用鎖，歷程記錄判斷前後值，原始數量與單據保留。M1 的操作入口是 FastAPI /docs。

## 實測紀錄

- 新 venv 匯入 fastapi 0.166.0、openpyxl 3.1.5 成功。
- python -m pytest：29 passed in 1.27s。涵蓋 a–e 的替代種子、同項兩種原因、刪除報廢、改錯調入地點、重複出貨、手算兩倉、設定錯誤與 cp1252 子程序。
- API 實測未解紅／黃、要求複數、空白原因與無效處理方式均被拒。處理後能結案，事後修改、刪除歷程遭拒，原始資料維持執行前內容。
- 設 PYTHONIOENCODING=cp1252 執行 python -m reconcile.evaluate 與 python scripts/demo.py --check 均退出 0。固定 seed 4218 起 40 期，共 360 個庫存差異，錯綠、誤報、漏列與差異量錯誤各 0。第一順位 360/360，多重異常兩原因全中 40/40。每期中位數 0.626 ms，P95 0.810 ms。分母按異常倉位計，一項可含多個原因。
- python -m reconcile.evaluate --seed 8731 --periods 3 --output .tmp/alternate.md：退出 0。27 個差異，錯綠及數量錯誤各 0，第一順位 27/27，多重異常全中 3/3。
- 重現方式見 README。檢查固定報告時應忽略因硬體及執行環境而變動的毫秒數。

## 限制與延後

上述命中率是虛構情境與規則的對照結果。多個實際原因可能留下相同帳面痕跡，判定仍需現場查證。M1 資料已包含 a–r 全部案例，金融配對與金額尚未評測。M2 實作應付、應收、交叉、匯入及金融評測。M3 交付手機頁、總覽、報告、截圖、一鍵安裝啟動、乾淨 clone 與 CI。獨立驗收、Ubuntu 與 CI 未驗證（M1 提交時）。

## M2 交接 · 2026-12-11

M1 已通過 Claude Code 驗收。m2-review-1 包含四項回饋及應付、應收、交叉與檔案匯入。M1 標籤保留。

- 四項回饋先以五個測試重現，再逐項重跑。FastAPI 422 回中文；Demo 與評測在規則設定錯誤時印一則中文提示並退出 1。調撥比對雙向記錄的對方倉位並支援數量門檻，兩端原有其他差異仍可提示。出貨單號可跨日期比對。
- 核對走同一個 finding 與 Review 流程。應付、應收、交叉運算分別在 payables、receivables、cross，period 彙整金額，finance_metrics 只用於評測。核對端不讀答案。回傳配對建議與草稿，發送及實際沖帳皆無連線入口。
- Windows Python 3.12.0，python -m pytest 得 63 passed。固定 seed 4218 起 40 期、1080 個植入案例；四部分錯綠各 0，三類金額逐筆最大誤差各 0 元。40 期每期摘要均與答案一致，詳見 docs/metrics.md。
- PYTHONIOENCODING=cp1252 執行 python -m reconcile.evaluate、替代 seed 8731 三期與 scripts/demo.py --check 均退出 0。替代集一對一 24/24、一對多 3/3、部分收款 3/3、待辨識 3/3。
- 另以單據入帳自己的 venv 與 entry.export.export 呼叫實際 CSV 匯出器，輸入 doc-008 的虛構已確認欄位，將位元組送進本專案匯入 API。HTTP 200、11 列，核對應收含稅總額 89,543 元。UTF-8、Big5、XLSX 與失敗後資料完整性由 pytest 重跑。
- 另以本機回環位址啟動 Uvicorn，經實際 HTTP 驗證預設摘要、缺欄位中文 422，以及上述 11 列 CSV 匯入後的含稅總額，再停止服務。
- 匯入是單表替換。已有人工決定時拒絕匯入以保存稽核紀錄；可重新啟動開始另一期。帳齡依到期日；單價無法唯一認定的交叉差異保留數量，金額留空。原因及金融數字僅適用本批虛構規則與資料。
- M3 尚待手機與桌面頁面、Excel 報告、乾淨 clone 啟動、截圖與 CI。M2 提交時尚待獨立驗收。

## M3 Demo 交付 · 2026-12-11

M2 已通過 Claude Code 驗收。交付標籤 m3-demo，乾淨副本檢查的實作版本為 89da293。

### 帳齡與匯入決定

- 未到期、今日到期、逾期 1–30、31–60、61–90、91 天以上及缺到期日各自獨立。到期當天不計逾期。應收清單對尚未入帳且未逾期的發票使用中性標籤，無到期日則使用黃色「待補到期日」。底層保留黃燈與人工確認要求，貨款部分入帳或算術錯誤仍依差異處理。沒有到期日的餘額不計入逾期或催收。
- 用單據入帳的虛構 CSV 驗證 11 列明細。合計 89,543 元全部列入缺到期日，11 列均待補日期、紅色 0 列。資料為同一張多列發票。截圖見 docs/screenshots/imported-aging.png。
- 匯入錯誤採用原表頭或缺漏欄位的中文標籤。跨表重複列出單號與兩張表名。三級草稿含客戶、最長逾期天數、逐筆日數及合計。tests/test_delivery.py 覆蓋三項回饋、分齡邊界、重送與 Excel。

### 交付及實測

- 首頁、巡倉盲盤、四分頁總覽、單據對照與證據、匯入、角色與結案 Excel 已在本機實作。商標、favicon 與四張實際截圖已放入專案。README 有本機與區網啟動方式。
- Windows Python 3.12，開發目錄執行 python -m pytest 得 66 passed in 3.24s。固定 40 期與替代 seed 8731 三期評測退出 0。四部分錯綠各 0，三類逐筆金額最大誤差各 0 元。固定報告中位數 2.135 ms，P95 2.544 ms。
- git clone --no-local 建立乾淨副本，執行 python scripts/demo.py，自動建立 venv、安裝依賴並在 127.0.0.1:8768 啟動。隔離 Chrome 實測 375 與 1024 像素的總覽，檢查四分頁及證據、複製草稿、上傳單據入帳 CSV、375 像素負數提示、離線重新整理、巡倉位置、複數、上傳、逐筆處理後結案與下載。無頁面 JavaScript 例外，按 Enter 退出 0。openpyxl 開啟下載檔，8 張工作表，27 筆處理、兩筆盤點紀錄，複數為 18 → 19。
- 副本 python -m pytest 得 66 passed in 3.44s。PYTHONIOENCODING=cp1252 下執行 python scripts/demo.py --check 與 python -m reconcile.evaluate --output .tmp/clone.md 均退出 0，逐行比對固定報告僅執行時間允許變動，其他列全數一致。

### 使用限制與驗收

- 未上傳盤點保存在瀏覽器 localStorage。localhost 或 HTTPS 首次連線後，可用離線快取重開。一般區網 HTTP 請保留已開啟的分頁，離線時關閉後重開未驗證。實體手機未驗證，本機使用隔離 Chrome 模擬手機寬度。
- 服務重啟或重新匯入會產生新期別。舊暫存不跨期自動套用。不同裝置同時改同一倉位時，較舊的上傳會被拒絕。正式帳務、銀行及訊息服務均未串接。
- CI 設定 Windows／Ubuntu 的 pytest 與評測，checkout 及 setup-python 使用 v6。尚未推送，僅 CI，未驗證。下一步由 Claude Code 依 m3-demo 獨立驗收。

## M3 複驗 · 2026-12-11 · m3-review-2

依 m3-demo 驗收報告修正 Excel 匯出。處理前與處理後以中文顯示註記、已處理或待複數，首筆處理前顯示「（無）」，重新盤點造成的失效另列原因。兩張紀錄表將 UTC 轉為台灣時間並顯示至秒。畫面紀錄目前沒有時間欄。

tests/test_report.py 透過 API 結案、下載報表並用 openpyxl 檢查處理前後及跨年換日。兩個新增測試在修正前均失敗，修正後 python -m pytest 得 68 passed in 6.58s。python -m reconcile.evaluate 退出 0，逐字比對 m3-demo 的 docs/metrics.md，僅中位數及 P95 更新為 1.882 ms 與 2.562 ms。
