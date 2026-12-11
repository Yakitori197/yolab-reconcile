from copy import deepcopy
from fastapi.testclient import TestClient
from reconcile.api import create_app
from reconcile.samples import generate


def test_decisions_and_close():
    data, _ = generate(99)
    original = deepcopy(data)
    client = TestClient(create_app(data))
    items = client.get("/api/review").json()["items"]
    flagged = sorted((i for i in items if i["status"] != "綠"), key=lambda i: (i["section"]=="庫存",i["status"]=="黃"))
    assert {i["status"] for i in flagged} == {"黃","紅"}
    for i, item in enumerate(flagged):
        assert client.post("/api/close").status_code == 409
        url = "/api/items/"+item["id"]+"/handle"
        ref = item["reasons"][0]["evidence"][0]
        assert client.get("/api/evidence/"+ref).json()["id"] == ref
        decision = dict(actor="倉管", action="接受差異", note="現場核實，已向主管回報")
        if i == len(flagged)-1:
            for action, note in [("", "原因"), ("接受差異"," ")]:
                assert client.post(url,json=dict(decision,action=action,note=note)).status_code == 409
            assert client.post(url,json=dict(decision,action="要求複數")).status_code == 200
            assert client.post("/api/close").status_code == 409
        assert client.post(url,json=decision).status_code == 200
    assert client.post("/api/close").status_code == 200
    assert client.post(url,json=decision).status_code == 409
    log = client.get("/api/audit").json()
    assert log[-1]["before"] == log[-2]["after"]
    assert log[-1]["after"]["resolved"] and log[-1]["note"] and log[-1]["time"]
    for path in ("/api/audit", "/api/audit/1"):
        for method in ("DELETE", "PATCH", "PUT"):
            assert client.request(method,path).status_code in (404,405)
    assert client.get("/api/audit").json() == log
    assert original == data
