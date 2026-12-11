"""虛構期間資料。先記錄實物流，再在帳上或第一次盤點注入錯誤。"""
import csv
import json
import random
import tomllib
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = date(2026, 11, 1)


def generate(seed):
    rng = random.Random(seed)
    from .core import ConfigError
    try:
        with (ROOT / "config/master.toml").open("rb") as stream:
            master = tomllib.load(stream)
        if (not {"RING-042","BUSH-018"} <= master["products"].keys() or
                len(master["customers"]) < 2 or not master["suppliers"]):
            raise ValueError
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        raise ConfigError("主檔設定檔錯誤（master.toml），請檢查 TOML、品項及交易對象") from exc
    products = {**master["products"], "STEEL-006": "星禾鋼材", "WIRE-012": "星禾線材"}
    units = dict(zip(products, ("件", "件", "公斤", "箱")))
    opening, moves, counts = [], [], []
    bins = []
    for i in range(40):
        warehouse = ["原料倉", "半成品倉", "成品倉"][i // 14]
        product = list(products)[2 + i % 2 if i < 14 else i % 2]
        loc = f"{warehouse}-{i % 14 + 1:02}"
        bins.append((loc, product))
        opening.append(dict(id=f"OPEN-{i+1:02}", location=loc, product=product,
                            quantity=rng.randint(300, 600)))
    physical = [row["quantity"] for row in opening]
    truth = {"inventory": {}, "events": [], "financial": []}

    def record(i, kind, qty, day, doc=None, physical_effect=True, **extra):
        loc, product = bins[i]
        n = len(moves) + 1
        row = dict(id=f"M-{n:03}", doc=doc or f"TX-{n:03}", kind=kind, location=loc,
                   product=product, quantity=qty, date=(START + timedelta(days=day)).isoformat(),
                   actor=f"倉-{rng.randrange(1,5):02}", **extra)
        moves.append(row)
        if physical_effect:
            physical[i] += qty if kind in ("進貨入庫", "成品入庫", "調入") else -qty
        return row

    def event(code, impacts):
        truth["events"].append(dict(type=code, impacts={"/".join(bins[i]): d for i, d in impacts}))
        for i, delta in impacts:
            key = "/".join(bins[i])
            val = truth["inventory"].setdefault(key, {"causes": [], "delta": 0})
            val["causes"].append(code)
            val["delta"] += delta

    for i in range(40):
        record(i, "生產領料" if i < 14 else "成品入庫", rng.randint(2, 18), rng.randrange(27))
        record(i, "報廢", rng.randint(1, 3), rng.randrange(27))

    def pair():
        i = available.pop()
        j = next(k for k in available if bins[k][1] == bins[i][1])
        available.remove(j)
        return i, j

    available = list(range(40))
    rng.shuffle(available)
    source, target = pair()
    q = rng.randint(5, 12)
    record(source, "調出", q, 8, other=bins[target][0])
    physical[target] += q
    event("b", [(target, q)])
    left, right = pair()
    planned = record(left, "調出", 15, 12, other=bins[right][0])
    record(right, "調入", 15, 12, planned["doc"], other=bins[left][0])
    physical[left] += q
    physical[right] -= q
    event("c", [(left, q), (right, -q)])
    for multi in (False, True):
        scrap, double, mistake = [available.pop() for _ in range(3)]
        lost = rng.randint(4, 9)
        physical[scrap] -= lost
        event("a", [(scrap, -lost)])
        shipped = record(double, "出貨", rng.randint(10, 20), 18)
        record(double, "出貨", shipped["quantity"], 18, shipped["doc"], False)
        event("d", [(double, shipped["quantity"])])
        if multi:
            physical[double] -= 3
            event("a", [(double, -3)])
        event("e", [(mistake, -1)])
    data = dict(master=master, products=products, units=units, as_of="2026-11-30",
                opening=opening, movements=moves, counts=counts, purchase_orders=[],
                receipts=[], supplier_invoices=[], shipments=[], customer_invoices=[], bank=[])
    from .trades import populate
    populate(data, truth, record, rng)
    for i, (loc, product) in enumerate(bins):
        key = "/".join(bins[i])
        first = physical[i] - int("e" in truth["inventory"].get(key, {}).get("causes", []))
        counts.append(dict(id=f"COUNT-{i+1:02}", location=loc, product=product, quantity=first))
        if key in truth["inventory"]:
            truth["inventory"][key]["recount"] = physical[i]
    return data, truth


def save(folder, seed):
    folder.mkdir(parents=True, exist_ok=True)
    data, truth = generate(seed)
    for name, value in [("period", data), ("answers", truth)]:
        (folder / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    with (folder / "bank.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=["日期", "摘要", "存入金額", "備註"])
        writer.writeheader()
        writer.writerows(data["bank"])
