from .core import rules
from .cross import cross_checks
from .inventory import reconcile
from .payables import payable
from .receivables import receivables


def analyze(data):
    config = rules()
    stock = reconcile(data,config)
    ap = payable(data,config)
    ar,allocations,aging,drafts = receivables(data,config)
    cross = cross_checks(data,ap)
    # 同一供應商發票與入庫間的短交已計入應付，交叉只補額外的倉儲差額。
    excess = 0
    for item in cross:
        if item["impact"]["type"]!="可能多付":
            continue
        overlap = 0
        for bill in ap:
            if bill.get("document") not in item["bills"]:
                continue
            rows = bill["comparison"]
            invoice = rows[-1]
            receipts = [r for r in rows[:-1] if "price" not in r]
            overlap += max(0,invoice["quantity"]-sum(r["quantity"] for r in receipts))*invoice["price"]
        excess += max(0,(item["impact"]["amount"] or 0)-overlap)
    summary = dict(inventory=sum(i["status"]!="綠" for i in stock),
                   overpayment=excess+sum(i["impact"]["amount"] for i in ap),
                   underbilling=sum((i["impact"]["amount"] or 0) for i in cross if i["impact"]["type"]=="可能少收"),
                   overdue=sum(i["impact"].get("overdue",0) for i in ar),
                   unpriced=sum(i["impact"]["amount"] is None for i in cross))
    items = sorted(stock+ap+ar+cross,key=lambda i: {"紅":0,"黃":1,"綠":2}[i["status"]])
    return dict(items=items, summary=summary, allocations=allocations, aging=aging, drafts=drafts)
