import pytest
from reconcile.inventory import reconcile


def test_same_product_wrong_destination_and_deleted_scrap():
    product = "RING-042"
    def row(ref, loc, qty, **extra):
        return dict(id=ref, product=product, location=loc, quantity=qty, **extra)
    outgoing = row("m1","A",7,doc="T",kind="調出",other="B")
    incoming = row("m2","B",7,doc="T",kind="調入",other="A")
    scrap = row("m3","A",4,doc="S",kind="報廢")
    data = dict(units={product:"件"}, movements=[outgoing,incoming,scrap],
                opening=[row("o1","A",20),row("o2","B",5),row("o3","C",0)],
                counts=[row("c1","A",9),row("c2","B",12),row("c3","C",0)])
    clean = reconcile(data)
    assert [i["expected"] for i in clean] == [9,12,0]
    assert all(i["status"] == "綠" for i in clean)
    data["movements"].pop()
    incoming["location"] = "C"
    a,b,c = reconcile(data)
    assert [i["delta"] for i in (a,b,c)] == [-4,7,-7]
    assert a["reasons"][0]["code"] == "a"
    for item in (b,c):
        assert item["reasons"][0]["code"] == "c"
        assert "m2" in item["reasons"][0]["evidence"]
