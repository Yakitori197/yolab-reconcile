from io import BytesIO
from copy import deepcopy
from datetime import date,timedelta
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from reconcile.api import create_app
from reconcile.period import analyze
from reconcile.samples import generate
from reconcile.importer import parse_table,settings


def test_aging_boundaries_and_labels():
    data,_=generate(51)
    base=data["customer_invoices"][0]
    day=date.fromisoformat(data["as_of"])
    offsets=[-1,0,1,30,31,60,61,90,91,None]
    data["bank"]=[]
    data["customer_invoices"]=[dict(base,id=f"I{i}",due=(day-timedelta(days=d)).isoformat() if d is not None else "") for i,d in enumerate(offsets)]
    report=analyze(data)
    total=base["amount"]
    assert list(report["aging"][base["partner"]].values())==[total,total,2*total,2*total,2*total,total,total]
    assert report["summary"]["overdue"]==7*total
    states={i["document"]:i for i in report["items"] if i["section"]=="應收"}
    for k,label in [("I0","未到期"),("I1","今日到期"),("I9","待補到期日")]:
        assert states[k]["status_label"]==label and states[k]["status"]=="黃"
    data["customer_invoices"][0]["amount"]+=1
    assert next(i for i in analyze(data)["items"] if i["id"]=="AR/I0")["status"]=="紅"
    draft=report["drafts"][base["partner"]]
    assert base["partner"] in draft and "最久已逾期 91 天" in draft and f"{7*total:,}" in draft


def test_import_friendly_errors():
    cfg=settings()
    with pytest.raises(ValueError,match="缺少欄位：金額"):
        parse_table("customer_invoices","a.csv","單號,對象,日期,料號,數量,單價\nA,B,2026-11-01,C,1,2".encode(),cfg)
    with pytest.raises(ValueError,match="第 2 列「Quantity」"):
        parse_table("counts","a.csv","單號,倉位,料號,Quantity\nA,B,C,X".encode(),cfg)
    data,_=generate(51)
    data["supplier_invoices"][0]["id"]=data["customer_invoices"][0]["id"]
    with pytest.raises(ValueError,match="AR-01.*供應商發票.*客戶發票"):
        create_app(data)


def test_counts_retry_and_closed_workbook():
    c=TestClient(create_app(generate(42)[0]))
    route=c.get("/api/route").json()
    r=route["rows"][0]
    assert not {"actual","quantity","expected"} & r.keys()
    def send(entries):
        return c.post("/api/counts",json={"period":route["period"],"entries":entries})
    entry=dict(key=r["key"],quantity=21,recount=True,version=0,token="first")
    assert send([entry,dict(entry,quantity=-1)]).status_code==422
    assert send([entry]).json()["records"]==1
    assert send([entry]).json()["records"]==0
    assert send([dict(entry,token="conflict")]).status_code==409
    assert send([dict(entry,token="second",version=1,recount=False,quantity=22)]).status_code==200
    state=c.get("/api/review").json()
    assert len(state["count_history"])==2
    assert c.get("/api/export").status_code==409
    for i in state["items"]:
        if i["status"]!="綠":
            assert c.post("/api/items/"+i["id"]+"/handle",json=dict(actor="主管",action="接受差異",note="已查核")).is_success
    assert c.post("/api/close").is_success
    book=load_workbook(BytesIO(c.get("/api/export").content))
    assert book.sheetnames==["摘要","庫存","應付","應收","交叉檢查","帳齡","處理紀錄","盤點紀錄"]
    assert book["盤點紀錄"].max_row==3 and book["摘要"]["B2"].value==state["as_of"]
