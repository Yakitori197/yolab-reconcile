"""逐倉位比對獨立答案，並印出可以重現的評測報告。"""
import argparse
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from .inventory import LABELS, reconcile
from .samples import ROOT, save


def evaluate(seed, periods):
    totals, hits, classified = Counter(), Counter(), Counter()
    bad, false_alarms, wrong_delta, missing = [], [], [], []
    top = included = multi = multi_all = seconds_count = generated = 0
    elapsed = []
    (ROOT / ".tmp").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT / ".tmp") as folder:
        path = Path(folder)
        for offset in range(periods):
            current = seed + offset
            save(path, current)
            data, answers = [json.loads((path/name).read_text(encoding="utf-8"))
                             for name in ("period.json", "answers.json")]
            generated += len(answers["events"]) + len(answers["financial"])
            truth = answers["inventory"]
            start = perf_counter()
            items = {i["id"]:i for i in reconcile(data)}
            elapsed.append(1000*(perf_counter()-start))
            for row in data["opening"]:
                key = row["location"] + "/" + row["product"]
                ref = f"{current} {key}"
                target = truth.get(key, {"delta":0, "causes":[]})
                item = items.get(key)
                if item is None:
                    missing.append(ref)
                flagged = item is not None and item["status"] != "綠"
                if target["delta"] and item and not flagged:
                    bad.append(ref)
                if not target["delta"] and flagged:
                    false_alarms.append(ref)
                if item is None or item["delta"] != target["delta"]:
                    wrong_delta.append(ref)
                if not target["causes"]:
                    continue
                codes = [r["code"] for r in item["reasons"]] if flagged else []
                causes = target["causes"]
                for cause in causes:
                    totals[cause] += 1
                    hits[cause] += flagged
                    classified[cause] += cause in codes
                seconds_count += 1
                top += bool(codes and codes[0] in causes)
                included += bool(set(codes[:3]) & set(causes))
                if len(causes) > 1:
                    multi += 1
                    multi_all += set(causes).issubset(codes)
    lines = ["# 庫存盤點評測", "", f"虛構資料、固定測試集。起始 seed {seed}，連續 {periods} 期。",
             f"全資料產生器植入 {generated} 個異常或特定配對案例。本階段評分 {seconds_count} 個庫存差異項目。",
             "", f"- 庫存有差異卻顯示相符：{len(bad)}", f"- 相符卻標出：{len(false_alarms)}",
             f"- 漏列倉位：{len(missing)}", f"- 數量影響錯誤：{len(wrong_delta)}",
             f"- 第一順位原因正確：{top}/{seconds_count}",
             f"- 前三順位含正確原因：{included}/{seconds_count}",
             f"- 多重異常全部原因命中：{multi_all}/{multi}", "",
             "| 庫存原因 | 偵出率 | 分類正確率（前三順位） |", "| --- | ---: | ---: |"]
    for code, label in LABELS.items():
        lines.append(f"| {label} | {hits[code]}/{totals[code]} | {classified[code]}/{totals[code]} |")
    for title, entries in (("錯綠",bad), ("誤報",false_alarms), ("漏列",missing), ("數量錯誤",wrong_delta)):
        lines.extend(["", f"逐筆{title}：" + ("、".join(entries) or "無")])
    lines.extend(["", f"每期庫存核對時間中位數 {statistics.median(elapsed):.3f} ms，"
                  f"P95 {sorted(elapsed)[math.ceil(.95*periods)-1]:.3f} ms。",
                  "", "應付、應收、交叉與金融指標於 M2 評測。"])
    return "\n".join(lines)+"\n", bool(bad or wrong_delta or missing)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=4218)
    parser.add_argument("--periods", type=int, default=40)
    parser.add_argument("--output", type=Path, default=ROOT/"docs/metrics.md")
    args = parser.parse_args()
    if args.periods < 1:
        parser.error("期數至少為一")
    report, failed = evaluate(args.seed, args.periods)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(report)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
