from datetime import datetime, timezone
from io import BytesIO
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from reconcile.api import create_app
from reconcile.samples import generate


@pytest.fixture
def downloaded_report(monkeypatch):
    instant = datetime(2026, 12, 31, 17, 28, 53, 264359, tzinfo=timezone.utc)
    for module in ("reconcile.core", "reconcile.counts"):
        clock = Mock()
        clock.now.return_value = instant
        monkeypatch.setattr(module + ".datetime", clock)

    client = TestClient(create_app(generate(42)[0]))
    route = client.get("/api/route").json()
    key = route["rows"][0]["key"]

    def handle(item, action, note):
        response = client.post(f"/api/items/{item}/handle", json={
            "actor": "倉管", "action": action, "note": note,
        })
        assert response.is_success

    handle(key, "要求複數", "請再點一次")
    handle(key, "接受差異", "已核對報廢單")
    entry = dict(key=key, token="recount", version=0, quantity=19)
    response = client.post("/api/counts", json={"period": route["period"], "entries": [entry]})
    assert response.is_success
    for item in client.get("/api/review").json()["items"]:
        if item["status"] != "綠":
            handle(item["id"], "接受差異", "已查核")
    assert client.post("/api/close").is_success
    download = client.get("/api/export")
    assert download.is_success
    return load_workbook(BytesIO(download.content))


def test_decision_history_in_chinese(downloaded_report):
    sheet = downloaded_report["處理紀錄"]
    assert sheet["F2"].value == "（無）"
    assert sheet["G2"].value == sheet["F3"].value == "要求複數：請再點一次（待複數）"
    assert sheet["G3"].value == sheet["F4"].value == "接受差異：已核對報廢單（已處理）"
    assert sheet["D4"].value == "重新盤點"
    assert sheet["G4"].value == "重新盤點後原處理失效，需重新確認"


def test_taiwan_time_rolls_over_to_next_year(downloaded_report):
    for name in ("處理紀錄", "盤點紀錄"):
        times = downloaded_report[name]["A"][1:]
        assert times
        assert all(cell.value == "2027-01-01 01:28:53" for cell in times)
