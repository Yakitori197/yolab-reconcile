from collections import defaultdict

from .core import finding
from .payables import reason


def cross_checks(data, ap):
    matched_receipts = {i.get("document"):i.get("receipt") for i in ap}
    results = []
    for outbound, kind, table, ref, code, impact in [
        (True,"出貨","customer_invoices","shipment","q","可能少收"),
        (False,"進貨入庫","supplier_invoices","receipt","r","可能多付")]:
        movements, bills = defaultdict(list), defaultdict(list)
        seen = set()
        for row in data["movements"]:
            if row["kind"] == kind:
                movements[row["doc"],row["product"]].append(row)
        historical = {s["id"] for s in data["shipments"] if s.get("prior_period")}
        for b in data[table]:
            doc = (b.get(ref) if outbound else matched_receipts.get(b["id"])) or b.get(ref) or b["id"]
            if outbound and doc in historical:
                continue
            # 同一張供應商發票重複登錄的風險在應付列一次。
            identity = (b["partner"], b.get("number") or b["id"], b["product"], b.get("line",1))
            if identity in seen:
                continue
            seen.add(identity)
            bills[doc,b["product"]].append(b)
        for (doc, product) in sorted(movements.keys() | bills.keys()):
            m, invoices = movements[doc,product], bills[doc,product]
            stock = sum(r["quantity"] for r in m)
            qty = sum(r["quantity"] for r in invoices)
            delta = stock-qty if outbound else qty-stock
            prices = {r["price"] for r in invoices}
            price = next(iter(prices)) if len(prices)==1 else None
            exposure = (max(0,delta)*price if price is not None else None) if delta>0 else 0
            expected, actual = (qty,stock) if outbound else (stock,qty)
            label = "出貨與客戶發票數量不符" if outbound else "入庫與供應商發票數量不符"
            item = finding("交叉檢查",f"X/{kind}/{doc}/{product}",expected,actual,
                           [reason(code if delta else "match",label if delta else "單據與異動相符",*invoices,*m)],
                           dict(type=impact,amount=exposure,quantity=delta,unit_price=price))
            item.update(document=doc, bills=[b["id"] for b in invoices], comparison=m+invoices)
            results.append(item)
    return results
