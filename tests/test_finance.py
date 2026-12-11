from copy import deepcopy
from datetime import date, timedelta
import ast

import pytest
from reconcile.period import analyze
from reconcile.samples import generate, ROOT


@pytest.mark.parametrize("code",list("fghijklmnopqr"))
def test_each_financial_event(code):
    data,truth = generate(701)
    result = analyze(data)
    events = [e for e in truth["financial"] if e["type"]==code]
    assert events
    for event in events:
        def matches(item):
            return any(r["code"]==code and set(event["items"]) & set(r["evidence"]) for r in item["reasons"])
        items = [i for i in result["items"] if matches(i)]
        assert items
        if code!="m":
            assert all(i["status"]!="綠" for i in items)
            assert any(i["impact"]["amount"]==event["amount"] for i in items)
    for name,codes in [("overpayment","fghijk"),("underbilling","q"),("overdue","p")]:
        assert result["summary"][name]==sum(e["amount"] for e in truth["financial"] if e["type"] in codes)
    for alloc in truth["allocations"]:
        assert result["allocations"][f"BANK-{alloc['bank_row']}"]==dict(zip(alloc["invoices"],alloc["amounts"]))


def test_mutate_receipt_price_tax_and_stock():
    data,_ = generate(701)
    original = analyze(data)
    invoice, receipt = data["supplier_invoices"][0],data["receipts"][0]
    receipt["quantity"] -= 3
    movement = next(m for m in data["movements"] if m["id"]==receipt["movement"])
    movement["quantity"] -= 5
    invoice["price"] += 20
    invoice["amount"] = invoice["price"]*invoice["quantity"]
    invoice["tax"] = invoice["amount"]//20
    invoice["total"] = invoice["amount"]+invoice["tax"]
    new = analyze(data)
    item = next(i for i in new["items"] if i["id"]=="AP/"+invoice["id"])
    assert {r["code"] for r in item["reasons"]}=={"g","f"}
    assert new["summary"]["overpayment"]-original["summary"]["overpayment"]==5*invoice["price"]+receipt["quantity"]*20
    assert receipt in item["comparison"]


def test_fallback_and_ambiguous_rules():
    data,_ = generate(11)
    b = data["supplier_invoices"][0]
    b["receipt"] = ""
    item = next(i for i in analyze(data)["items"] if i["id"]=="AP/"+b["id"])
    assert item["method"]=="規則配對" and item["status"]=="黃"
    data["receipts"].append(dict(data["receipts"][0],id="GR-X"))
    item = next(i for i in analyze(data)["items"] if i["id"]=="AP/"+b["id"])
    assert item["status"]=="紅" and item["method"]=="未配對"


def test_aging_drafts_and_no_delivery():
    data,_ = generate(55)
    original = deepcopy(data)
    r = analyze(data)
    for invoice in data["customer_invoices"]:
        days = (date.fromisoformat(data["as_of"])-date.fromisoformat(invoice["due"])).days
        if days<=0:
            continue
        draft = r["drafts"][invoice["partner"]]
        assert all(v in draft for v in (invoice["id"],f'{invoice["amount"]:,}',str(days)))
        bucket = "90 天以上" if days>90 else "61–90" if days>60 else "31–60"
        assert r["aging"][invoice["partner"]][bucket]>=invoice["amount"]
    assert original==data
    tree = ast.parse((ROOT/"reconcile/receivables.py").read_text(encoding="utf-8"))
    modules = {n.module for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)}
    modules.update(a.name for n in ast.walk(tree) if isinstance(n,ast.Import) for a in n.names)
    assert modules <= {"collections","datetime","itertools","re","core","payables","samples"}


def test_bank_amount_match_and_ambiguous():
    data,_=generate(12)
    invoice = data["customer_invoices"][0]
    data["customer_invoices"]=[invoice]
    data["bank"]=[{"日期":data["as_of"],"摘要":invoice["partner"],"備註":"","存入金額":invoice["amount"]}]
    assert analyze(data)["allocations"]["BANK-1"]=={invoice["id"]:invoice["amount"]}
    data["customer_invoices"].append(dict(invoice,id="OTHER"))
    assert analyze(data)["allocations"]["BANK-1"]=={}
