from io import BytesIO
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from reconcile.api import create_app
from reconcile.importer import parse_table,settings
from reconcile.samples import generate


@pytest.fixture
def client():
    return TestClient(create_app(generate(671)[0]))


def upload(client,content,filename="bank.csv",table="bank"):
    return client.post("/api/import",params={"filename":filename,"table":table},content=content)


@pytest.mark.parametrize("encoding",["utf-8-sig","big5","xlsx"])
def test_upload_and_recalculate(client,encoding):
    header = ["日期","摘要","存入金額","備註"]
    row = ["2026-11-30","待確認",321,"測試"]
    if encoding=="xlsx":
        book = Workbook()
        book.active.append(header)
        book.active.append(row)
        buffer = BytesIO()
        book.save(buffer)
        result = upload(client,buffer.getvalue(),"bank.xlsx")
    else:
        text = ",".join(header)+"\n"+",".join(map(str,row))
        result = upload(client,text.encode(encoding))
    assert result.status_code==200
    assert client.get("/api/evidence/BANK-1").json()["摘要"]=="待確認"
    assert client.get("/api/review").json()["allocations"]=={"BANK-1":{}}


@pytest.mark.parametrize("content,filename,expected",[(b"hello\nfoo","data.csv","欄位"),
    (b"broken","data.xlsx","Excel"),(b"no","a.pdf","CSV"),(b"x"*(5242881),"big.csv","過大")])
def test_invalid_upload_is_atomic(client,content,filename,expected):
    before=client.get("/api/review").json()
    response=upload(client,content,filename)
    assert response.status_code in (413,422) and expected in response.json()["detail"]
    assert client.get("/api/review").json()==before


def test_doc_entry_multiline_totals():
    content = ("DocumentNo,DocumentDate,Partner,ItemCode,Quantity,UnitPrice,LineAmount,DocumentTax,DocumentTotal\n"
               "DE-X,2026/11/03,星禾試製,RING-042,1,100,100,15,315\n"
               "DE-X,2026/11/03,星禾試製,BUSH-018,2,100,200,15,315\n").encode()
    rows = parse_table("supplier_invoices","entry.csv",content,settings())
    assert len({r["id"] for r in rows})==2 and sum(r["tax"] for r in rows)==15
    assert sum(r["total"] for r in rows)==315 and rows[0]["date"]=="2026-11-03"


def test_import_preserves_decisions(client):
    item=client.get("/api/review").json()["items"][0]
    assert client.post("/api/items/"+item["id"]+"/handle",json={"actor":"主管","action":"其他","note":"已確認"}).status_code==200
    assert upload(client,"日期,摘要,存入金額,備註\n2026-11-01,待認,10,".encode()).status_code==409
    assert len(client.get("/api/audit").json())==1
