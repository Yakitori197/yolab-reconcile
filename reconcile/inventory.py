"""從帳冊重建理論庫存，原因依可追溯單據排序。"""
from collections import defaultdict
from .core import finding, rules

SIGNS = {"進貨入庫": 1, "成品入庫": 1, "調入": 1, "生產領料": -1, "出貨": -1, "調出": -1, "報廢": -1}
LABELS = {"a":"可能報廢未登記", "b":"調撥只記一邊", "c":"可能放錯倉位或調撥記錯倉位",
          "d":"可能重複扣帳", "e":"建議複數"}


def key(row):
    return row["location"], row["product"]


def reconcile(data, config=None):
    settings = (config or rules())["inventory"]
    limit = settings["small_difference"]
    book = defaultdict(int)
    sources = defaultdict(list)
    counts = {key(row): row for row in data["counts"]}
    transfers = defaultdict(list)
    shipments = defaultdict(list)
    for row in data["opening"]:
        book[key(row)] += row["quantity"]
        sources[key(row)].append(row["id"])
    for row in data["movements"]:
        k = key(row)
        book[k] += SIGNS[row["kind"]] * row["quantity"]
        sources[k].append(row["id"])
        if row["kind"] in ("調出", "調入"):
            transfers[row["doc"], row["product"]].append(row)
        if row["kind"] == "出貨":
            shipments[k, ("date", row["date"]), row["quantity"]].append(row)
            if row.get("doc"):
                shipments[k, ("doc", row["doc"]), None].append(row)
    delta = {k: counts[k]["quantity"] - book[k] for k in counts}
    hints = defaultdict(list)

    def suggest(k, code, evidence):
        if code not in [r["code"] for r in hints[k]]:
            hints[k].append(dict(code=code, label=LABELS[code], evidence=list(dict.fromkeys(evidence))))

    for (_, product), rows in transfers.items():
        refs = [r["id"] for r in rows]
        if len(rows) == 1:
            row = rows[0]
            for loc in (row["location"], row.get("other")):
                suggest((loc, product), "b", refs)
        else:
            involved = {r["location"] for r in rows} | {r.get("other") for r in rows}
            for loc in involved:
                k = (loc, product)
                partners = [p for p, diff in delta.items() if p != k and p[1] == product
                            and diff and diff == -delta.get(k, 0) and p[0] in involved]
                destinations = {r["location"] for r in rows if r["kind"] == "調入"}
                planned = {r["other"] for r in rows if r["kind"] == "調出" and r.get("other")}
                wrong_bin = loc in destinations.symmetric_difference(planned) and planned and destinations
                qty_match = any(abs(abs(delta.get(k, 0)) - r["quantity"]) <= settings["transfer_quantity_tolerance"] for r in rows)
                if partners or wrong_bin or (delta.get(k) and qty_match):
                    suggest(k, "c", refs+[counts[p]["id"] for p in partners])
    for (k, _, qty), rows in shipments.items():
        if len(rows) > 1:
            suggest(k, "d", [r["id"] for r in rows])
            if 0 < delta.get(k, 0) < sum(r["quantity"] for r in rows[1:]):
                suggest(k, "a", [r["id"] for r in rows]+[counts[k]["id"]])
    results = []
    for k in sorted(book.keys() | counts.keys()):
        count = counts.get(k)
        expected = book[k]
        actual = count["quantity"] if count else None
        diff = delta.get(k)
        refs = sources[k] + ([count["id"]] if count else [])
        if not count:
            reasons = [dict(code="missing", label="缺少實盤紀錄", evidence=refs)]
        elif not diff:
            reasons = [r for r in hints[k] if r["code"]=="d"] or [dict(code="match", label="帳上數量與盤點相符", evidence=refs)]
        else:
            if abs(diff) <= limit:
                suggest(k, "e", refs)
            if diff < 0:
                suggest(k, "a", refs)
            suggest(k, "e", refs)
            reasons = hints[k]
        impact = "待盤點" if diff is None else "短少" if diff < 0 else "多出" if diff else "相符"
        results.append(finding("庫存", "/".join(k), expected, actual, reasons,
                               dict(type=impact, quantity=abs(diff or 0), unit=data["units"][k[1]]),
                               needs_review=diff is None or (diff != 0 and abs(diff) <= limit)
                               or (diff == 0 and reasons[0]["code"]=="d")))
    return results
