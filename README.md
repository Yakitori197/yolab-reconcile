<img src="static/yolab-logo.png" alt="YoLab" width="64">

# 帳實核對

星禾試製的倉管可以逐倉位核對實盤與帳上數量，查看差異引用的異動與單據，再由人填寫處理原因、留下紀錄並結案。M1 提供庫存核對 API 與固定展示期。手機盤點、採購與收款核對的操作畫面依里程碑交付。

**虛構資料、固定測試集**共 40 期、360 個庫存差異項目。有差異卻顯示相符的項目數為 **0**。多重異常的 40 個項目中，40 個都在前三項建議內列出兩種原因。[完整評測與計分口徑](docs/metrics.md)

所有名稱、單據、統編、盤點與銀行入帳都是虛構資料。數字只描述固定測試集，真實導入成效與節省工時尚未驗證。原因由規則根據紀錄推測，最終由人確認。本機展示不串接銀行或會計系統，後續催收功能僅產生草稿。

## 試用庫存核對

在專案根目錄使用 Python 3.12。Windows PowerShell 可執行以下指令。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe scripts/demo.py
```

開啟 [本機 API 操作頁](http://127.0.0.1:8768/docs)。於 GET /api/review 取得項目，依原因的 evidence 編號查詢 GET /api/evidence/{ref}。選用 POST /api/items/{key}/handle，填入角色「倉管」、處理方式「接受差異」與判斷依據。要求複數會保留未處理狀態。所有黃、紅項目處理完成後，POST /api/close 才能結案。GET /api/audit 可查詢調整前後的處理決定。服務重新啟動會清除本次決定。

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

**English.** Reconcile physical counts with opening balances and stock movements. Inspect the supporting records, document a decision and resolve all exceptions before closing the period. The sample factory and its transactions are fictional.

[里程碑與交付範圍](docs/PLAN.md) · [驗證與交接](docs/AI_HANDOFF.md)
