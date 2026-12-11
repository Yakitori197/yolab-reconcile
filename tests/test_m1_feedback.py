import shutil
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from reconcile.api import create_app
from reconcile.inventory import reconcile
from reconcile.samples import ROOT, generate


def test_missing_action():
    data, _ = generate(1)
    response = TestClient(create_app(data)).post("/api/items/test/handle", json={"actor":"倉管","note":"複查"})
    assert response.status_code == 422
    assert "請選擇處理方式" in response.text


@pytest.mark.parametrize("args", [["scripts/demo.py", "--check"], ["-m", "reconcile.evaluate", "--periods","1"]])
def test_bad_config_cli(tmp_path, args):
    for name in ("scripts","reconcile","samples","config","templates"):
        if (ROOT/name).exists():
            shutil.copytree(ROOT/name, tmp_path/name)
    (tmp_path/"config/rules.toml").write_text("!", encoding="utf-8")
    result = subprocess.run([sys.executable,*args],cwd=tmp_path,capture_output=True)
    error = result.stderr.decode("utf-8")
    assert result.returncode == 1 and "設定檔" in error and "Traceback" not in error


def test_wrong_destination_with_other_discrepancies():
    data, _ = generate(42)
    move = next(m for m in data["movements"] if m["kind"]=="調入")
    original = move["location"]
    other = next(r for r in data["counts"] if r["product"]==move["product"]
                 and r["location"] not in (original,move["other"]))
    move["location"] = other["location"]
    other["quantity"] += 2
    selected = [i for i in reconcile(data) if i["id"] in {loc+"/"+move["product"] for loc in (original,other["location"])}]
    assert len(selected)==2
    for item in selected:
        assert any(r["code"]=="c" and move["id"] in r["evidence"] for r in item["reasons"])


def test_duplicate_shipment_next_day():
    data, _ = generate(42)
    move = next(m for m in data["movements"] if m["doc"]=="OUT-05")
    data["movements"].append(dict(move,id="EXTRA",date="2026-12-01"))
    item = next(i for i in reconcile(data) if i["id"]==move["location"]+"/"+move["product"])
    assert any(r["code"]=="d" and "EXTRA" in r["evidence"] for r in item["reasons"])
