from datetime import date, timedelta

from reconcile.period import analyze
from reconcile.samples import generate


def test_small_bank_deduction_candidates_and_overdue_tiers():
    data,_ = generate(613)
    inv = data["customer_invoices"][0]
    inv["id"] = "INV-X"
    data["customer_invoices"]=[inv]
    data["bank"]=[{"日期":data["as_of"],"摘要":inv["partner"],"備註":"INV-X","存入金額":inv["amount"]-30}]
    for days,phrase in [(30,"付款安排"),(60,"再次"),(90,"主管")]:
        inv["due"]=(date.fromisoformat(data["as_of"])-timedelta(days=days)).isoformat()
        result=analyze(data)
        item=next(i for i in result["items"] if i["id"]=="AR/INV-X")
        assert item["status"]=="黃" and item["delta"]==-30
        assert result["summary"]["overdue"]==30
        assert phrase in result["drafts"][inv["partner"]]


def test_ship_more_than_invoice_and_unknown_price():
    data,_ = generate(613)
    invoice = data["customer_invoices"][5]
    ref = invoice["shipment"]
    movement=next(m for m in data["movements"] if m["doc"]==ref)
    before=analyze(data)
    movement["quantity"]+=3
    after=analyze(data)
    assert after["summary"]["underbilling"]-before["summary"]["underbilling"]==3*invoice["price"]
    data["customer_invoices"].remove(invoice)
    result=analyze(data)
    assert result["summary"]["unpriced"]>=1
    item=next(i for i in result["items"] if i.get("document")==ref and i["section"]=="交叉檢查")
    assert item["status"]=="紅" and item["impact"]["amount"] is None


def test_wrong_amount_tax_undercharge_not_green():
    data,_=generate(91)
    bill=data["supplier_invoices"][0]
    bill["tax"]-=1
    bill["total"]-=1
    item=next(i for i in analyze(data)["items"] if i["id"]=="AP/"+bill["id"])
    assert item["status"]!="綠" and item["impact"]["amount"]==0
    assert item["differences"]["稅額"]["delta"]==-1
