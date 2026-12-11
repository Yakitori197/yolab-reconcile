from copy import deepcopy
from pathlib import Path

import pytest

from reconcile.core import rules
from reconcile.inventory import reconcile
from reconcile.samples import generate


@pytest.mark.parametrize("seed", [2, 17, 4218, 9889])
@pytest.mark.parametrize("cause", list("abcde"))
def test_inventory_causes(seed, cause):
    data, answers = generate(seed)
    items = {r["id"]:r for r in reconcile(data)}
    truth = answers["inventory"]
    assert len(items) == 40
    assert any(cause in v["causes"] for v in truth.values())
    refs = {r["id"] for table in ("opening","counts","movements") for r in data[table]}
    for key, item in items.items():
        expected = truth.get(key, {"delta":0,"causes":[]})
        assert item["delta"] == expected["delta"]
        assert (item["status"] == "綠") == (expected["delta"] == 0)
        if cause in expected["causes"]:
            reasons = {r["code"]:r for r in item["reasons"]}
            assert cause in reasons
            assert reasons[cause]["evidence"] and set(reasons[cause]["evidence"]) <= refs
            if len(expected["causes"]) == 1:
                assert item["reasons"][0]["code"] == cause


def test_mutated_shipment_and_missing_count():
    data, _ = generate(181)
    movement = next(m for m in data["movements"] if m["doc"] == "OUT-07")
    key = movement["location"]+"/"+movement["product"]
    before = next(i for i in reconcile(data) if i["id"] == key)
    data["movements"].append(dict(deepcopy(movement), id="NEW"))
    after = next(i for i in reconcile(data) if i["id"] == key)
    assert after["delta"] == before["delta"] + movement["quantity"]
    assert any("NEW" in reason["evidence"] for reason in after["reasons"])
    count = data["counts"].pop()
    missing = next(i for i in reconcile(data) if i["id"] == count["location"]+"/"+count["product"])
    assert missing["status"] == "黃" and missing["delta"] is None


@pytest.mark.parametrize("content", ["!", "[inventory]", "[inventory]\nsmall_difference = -2"])
def test_invalid_config(tmp_path, content):
    path = tmp_path/"rules.toml"
    path.write_text(content)
    with pytest.raises(ValueError, match="核對設定檔錯誤"):
        rules(path)


def test_all_anomalies_and_reproducible():
    data, answers = generate(99)
    assert (data, answers) == generate(99)
    assert data != generate(107)[0]
    assert {r["type"] for r in answers["events"]} | {r["type"] for r in answers["financial"]} == set("abcdefghijklmnopqr")
    assert any(len(row["causes"]) > 1 for row in answers["inventory"].values())
    assert {r["doc"] for r in data["movements"] if r["kind"]=="進貨入庫"} == {r["id"] for r in data["receipts"]}
    assert {r["doc"] for r in data["movements"] if r["kind"]=="出貨"} == {r["id"] for r in data["shipments"] if not r.get("prior_period")}
