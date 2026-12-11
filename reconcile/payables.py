from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .core import finding


def reason(code, label, *rows):
    return dict(code=code, label=label, evidence=list(dict.fromkeys(r["id"] for r in rows if r)))


def matched(rows, reference, bill, days, reserved):
    def compatible(row):
        return row["product"] == bill["product"] and row["partner"] == bill["partner"]
    direct = [r for r in rows if r.get("document", r["id"]) == reference and compatible(r)]
    if direct:
        return direct, "參照號碼"
    candidates = [r for r in rows if compatible(r) and r["id"] not in reserved
                  and r["quantity"] == bill["quantity"] and
                  abs((date.fromisoformat(r["date"])-date.fromisoformat(bill["date"])).days) <= days]
    return (candidates, "規則配對") if len(candidates)==1 else ([], "未配對")


def payable(data, config):
    results, seen = [], {}
    claimed_po, claimed_gr = set(), set()
    bills, orders, receipts = (data[k] for k in ("supplier_invoices","purchase_orders","receipts"))
    reserved_po = {r["id"] for r in orders if any(b.get("po")==r.get("document",r["id"]) for b in bills)}
    reserved_gr = {r["id"] for r in receipts if any(b.get("receipt")==r.get("document",r["id"]) for b in bills)}
    days = config["matching"]["date_window_days"]
    for b in bills:
        gr, gm = matched(receipts,b.get("receipt"),b,days,reserved_gr|claimed_gr)
        po_ref = b.get("po") or (gr[0].get("po") if gr else "")
        po, pm = matched(orders,po_ref,b,days,reserved_po|claimed_po)
        claimed_po.update(r["id"] for r in po)
        claimed_gr.update(r["id"] for r in gr)
        findings, exposure = [], 0
        qty, price = b["quantity"], b["price"]
        net = qty * price
        tax = int((Decimal(str(b["amount"]))*Decimal("0.05")).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        signature = (b["partner"], b.get("number") or b["id"], b["product"], b.get("line",1))
        duplicate = seen.get(signature)
        seen.setdefault(signature,b)
        if duplicate:
            findings.append(reason("h","發票重複",duplicate,b))
        if not gr:
            exposure = b["total"]
            findings.append(reason("i","有發票無進貨",b))
        if not po:
            findings.append(reason("j","缺少採購單",b,*gr))
        received = sum(r["quantity"] for r in gr)
        if gr and qty != received:
            exposure += max(0,qty-received)*price
            findings.append(reason("g","發票與進貨數量不符",b,*gr))
        if po:
            prices = {r["price"] for r in po}
            if prices != {price}:
                findings.append(reason("f","發票與採購單價不符",b,*po))
                exposure += min(qty,received)*max(0,price-min(prices))
            if qty != sum(r["quantity"] for r in po):
                findings.append(reason("order-qty","發票與採購數量不符",b,*po))
        if "doc_tax" in b:
            document_tax = int((Decimal(b["document_net"])*Decimal("0.05")).quantize(Decimal(1),rounding=ROUND_HALF_UP))
            tax = b["tax"] + (document_tax-b["doc_tax"] if b["line"]==1 else 0)
        differences = {}
        if gr and received != qty:
            differences["進貨數量"] = {"expected":received,"actual":qty,"delta":qty-received}
        if po:
            ordered = sum(r["quantity"] for r in po)
            if ordered != qty:
                differences["採購數量"] = {"expected":ordered,"actual":qty,"delta":qty-ordered}
            if len(prices)==1 and price not in prices:
                agreed = next(iter(prices))
                differences["單價"] = {"expected":agreed,"actual":price,"delta":price-agreed}
            if b.get("po") and any(r.get("po") and r["po"]!=b["po"] for r in gr):
                findings.append(reason("reference","進貨與發票的採購單號不符",b,*gr,*po))
        for field,wanted,billed in [("稅額",tax,b["tax"]),("金額",net,b["amount"]),
                                    ("總計",b["amount"]+b["tax"],b["total"])]:
            if wanted!=billed:
                differences[field] = {"expected":wanted,"actual":billed,"delta":billed-wanted}
        if tax != b["tax"]:
            exposure += max(0,b["tax"]-tax) if gr else 0
            findings.append(reason("k","發票稅額不符",b))
        if b.get("document_mismatch") or net != b["amount"] or b["amount"]+b["tax"] != b["total"]:
            findings.append(reason("arithmetic","發票金額或總計不符",b))
            if gr:
                exposure += max(0,b["total"]-(net+b["tax"]))
        if duplicate:
            exposure = b["total"]
        method = "規則配對" if "規則配對" in (gm,pm) else "未配對" if "未配對" in (gm,pm) else "參照號碼"
        discrepancy = bool(findings)
        if method=="規則配對":
            findings.append(reason("rule","依對象、料號、數量與日期推估",b,*po,*gr))
        item = finding("應付","AP/"+b["id"],b["total"]-exposure,b["total"],
                       findings or [reason("match","三方相符",b,*gr,*po)],
                       dict(type="可能多付",amount=exposure), needs_review=bool(findings))
        if discrepancy:
            small_amount_only = all(r["code"] in ("k","arithmetic") for r in findings) and 0 < exposure <= config["matching"]["amount_tolerance"]
            item["status"] = "黃" if small_amount_only else "紅"
        item.update(differences=differences, method=method, receipt=(gr[0].get("document",gr[0]["id"]) if gr else b.get("receipt","")),
                    document=b["id"], comparison=[*po,*gr,b])
        results.append(item)
    for r in receipts:
        if r["id"] not in claimed_gr:
            po = [p for p in orders if p.get("document",p["id"])==r.get("po") and p["product"]==r["product"]]
            code, label = ("no-bill","有進貨無發票") if po else ("j","有進貨無採購單")
            results.append(finding("應付","GR/"+r["id"],None,r["quantity"],[reason(code,label,r,*po)],
                                   dict(type="待確認",amount=0),needs_review=True))
    return results
