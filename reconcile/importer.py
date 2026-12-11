"""記憶體內讀取單表 CSV 或單一工作表。"""
import csv
import io
import tomllib
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook
from .core import ConfigError
from .inventory import SIGNS
from .samples import ROOT

REQUIRED = {
    "bank":"date description deposit memo", "opening":"id location product quantity",
    "counts":"id location product quantity", "movements":"id location product quantity kind doc date",
    "purchase_orders":"id partner product quantity price date", "receipts":"id partner product quantity date",
    "shipments":"id partner product quantity date",
    "supplier_invoices":"id partner product quantity price amount date",
    "customer_invoices":"id partner product quantity price amount date",
}
NUMERIC = set("deposit quantity price amount tax total doc_tax doc_total".split())


def settings():
    try:
        with (ROOT/"config/import.toml").open("rb") as stream:
            cfg = tomllib.load(stream)
        if type(cfg["max_bytes"])!=int or cfg["max_bytes"]<=0 or not isinstance(cfg["columns"],dict):
            raise ValueError
        return cfg
    except (OSError,KeyError,ValueError) as exc:
        raise ConfigError("匯入設定檔錯誤，請檢查 import.toml 的欄位及大小上限") from exc


def read_rows(content, suffix):
    if suffix==".csv":
        for encoding in ("utf-8-sig","big5"):
            try:
                return list(csv.reader(io.StringIO(content.decode(encoding)),strict=True))
            except UnicodeDecodeError:
                continue
            except csv.Error as exc:
                raise ValueError("CSV 引號或欄位格式錯誤") from exc
        raise ValueError("無法解碼 CSV，請使用 UTF-8 或 Big5")
    if suffix!=".xlsx":
        raise ValueError("請選擇 CSV 或 XLSX 檔案")
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            if sum(i.file_size for i in archive.infolist())>32*1024*1024:
                raise ValueError("Excel 展開後過大")
        wb = load_workbook(io.BytesIO(content),read_only=True,data_only=True)
        try:
            return list(wb.active.values)
        finally:
            wb.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("無法讀取 Excel，請確認檔案完整及格式正確") from exc


def parse_table(table,filename,content,cfg):
    if table not in REQUIRED:
        raise ValueError("請選擇可匯入的資料表")
    if len(content)>cfg["max_bytes"]:
        raise ValueError("檔案過大，請縮小檔案")
    raw = read_rows(content,Path(filename).suffix.lower())
    if len(raw)<2:
        raise ValueError("找不到表頭或資料列")
    headers = [cfg["columns"].get(str(k).strip(),str(k).strip()) for k in raw[0]]
    missing = set(REQUIRED[table].split())-set(headers)
    if table=="supplier_invoices" and not ({"tax","total"}<=set(headers) or {"doc_tax","doc_total"}<=set(headers)):
        missing.add("稅額與總計")
    chinese = {v:k for k,v in cfg["columns"].items() if not k.isascii()}
    if missing:
        raise ValueError("缺少欄位："+"、".join(chinese.get(k,k) for k in sorted(missing)))
    if len(headers)!=len(set(headers)):
        raise ValueError("表頭有重複欄位，請確認後匯入")
    parsed = []
    for n,values in enumerate(raw[1:],2):
        if not any(x is not None and str(x).strip() for x in values):
            continue
        if len(values)!=len(headers):
            raise ValueError(f"第 {n} 列欄位數量錯誤")
        row = dict(zip(headers,values))
        for k,v in list(row.items()):
            try:
                if k in NUMERIC:
                    dec = Decimal(str(v).replace(",",""))
                    if not dec.is_finite() or dec<0 or dec!=dec.to_integral_value():
                        raise ValueError
                    row[k] = int(dec)
                elif k in ("date","due") and v:
                    row[k] = v.date().isoformat() if isinstance(v,datetime) else date.fromisoformat(str(v).replace("/","-")).isoformat()
                else:
                    row[k] = "" if v is None else str(v).strip()
                if k in REQUIRED[table].split() and k not in ("memo","description") and row[k]=="":
                    raise ValueError
            except (ValueError,InvalidOperation) as exc:
                header = raw[0][headers.index(k)]
                label = chinese.get(k,k) if header==k else header
                hint = "請填非負整數" if k in NUMERIC else "請檢查日期或必填內容"
                raise ValueError(f"第 {n} 列「{label}」格式錯誤，{hint}") from exc
        if table=="movements" and row["kind"] not in SIGNS:
            raise ValueError(f"第 {n} 列異動類型無法辨識")
        parsed.append(row)
    if not parsed:
        raise ValueError("檔案沒有資料列")
    if table=="bank":
        return [{"日期":r["date"],"摘要":r["description"],"存入金額":r["deposit"],"備註":r["memo"]} for r in parsed]
    groups = defaultdict(list)
    for r in parsed:
        groups[r["id"]].append(r)
    for doc,group in groups.items():
        entry = "doc_total" in group[0]
        if len(group)>1 and not entry:
            raise ValueError(f"單據列識別碼重複：{doc}")
        if entry:
            net = sum(r["amount"] for r in group)
            tax = group[0]["doc_tax"]
            total = group[0]["doc_total"]
            if any((r["doc_tax"],r["doc_total"])!=(tax,total) for r in group):
                raise ValueError(f"單據 {doc} 的表頭總額不一致")
            allocated = 0
            cumulative = 0
            for i,r in enumerate(group,1):
                cumulative += r["amount"]
                portion = int((Decimal(tax*cumulative)/net).quantize(Decimal(1),rounding=ROUND_HALF_UP)) if net else 0
                if i==len(group):
                    portion = tax
                r.update(document=doc,line=i,id=f"{doc}~{i}" if len(group)>1 else doc,
                         tax=portion-allocated, total=r["amount"]+portion-allocated,
                         document_mismatch=net+tax!=total, document_net=net)
                allocated = portion
    return parsed
