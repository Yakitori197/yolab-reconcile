"""以獨立答案建構測試清單。只在評測入口使用。"""
from collections import Counter, defaultdict

LABELS = dict(f="單價不符",g="短交",h="重複發票",i="有發票無進貨",j="缺採購單",k="稅額不符",
              l="部分收款",m="合併付款",n="匯費差額",o="無對應入帳",p="逾期未收",q="出貨交叉",r="進貨交叉")


class FinanceMetrics:
    def __init__(self):
        self.count = Counter()
        self.detected = Counter()
        self.classified = Counter()
        self.payments = Counter()
        self.correct = Counter()
        self.green = defaultdict(list)
        self.extra = defaultdict(list)
        self.missing = []
        self.amounts = []
        self.max_error = Counter()

    def score(self, seed, data, answers, report):
        by_id = {r["id"]:r for r in report["items"]}
        ap = {r["id"]:r for r in data["supplier_invoices"]}
        ar = {r["id"]:r for r in data["customer_invoices"]}
        target = defaultdict(list)
        for e in answers["financial"]:
            code, ids = e["type"],e["items"]
            if code in "fghijk":
                bill = next(k for k in reversed(ids) if k in ap)
                keys = ["AP/"+bill]
            elif code == "o":
                keys = ["BANK/"+ids[0]]
            elif code in "lmnp":
                keys = ["AR/"+k for k in ids]
            else:
                b = next((ar[k] for k in ids if k in ar),None) if code=="q" else ap[ids[0]]
                doc = (b.get("shipment") or b.get("receipt") or b["id"])
                kind = "出貨" if code=="q" else "進貨入庫"
                keys = [f"X/{kind}/{doc}/{b['product']}"]
            for key in keys:
                target[key].append(e)
                item = by_id.get(key,{})
                codes = {r["code"] for r in item.get("reasons",[])}
                self.count[code] += 1
                marked = code in codes if code=="m" else item.get("status") in ("黃","紅")
                self.detected[code] += marked
                self.classified[code] += code in codes
                if code!="m" and item.get("status")=="綠":
                    self.green[item["section"]].append(f"{seed} {key}")
        expected_keys = {"AP/"+k for k in ap} | {"AR/"+k for k in ar} | set(target)
        for m in data["movements"]:
            if m["kind"] in ("出貨","進貨入庫"):
                expected_keys.add(f"X/{m['kind']}/{m['doc']}/{m['product']}")
        for key in expected_keys-by_id.keys():
            self.missing.append(f"{seed} {key}")
        names = ("overpayment","underbilling","overdue")
        for key,item in by_id.items():
            if item["section"]=="庫存":
                continue
            events = target[key]
            if item["status"]!="綠" and not any(e["type"]!="m" for e in events):
                self.extra[item["section"]].append(f"{seed} {key}")
            kind = item["section"]
            if kind=="應付":
                name = names[0]
            elif kind=="交叉檢查":
                name = names[1] if item["impact"]["type"]=="可能少收" else names[0]
            elif key.startswith("AR/"):
                name = names[2]
                events = [e for e in events if e["type"]=="p"]
            else:
                continue
            expected = sum(e["amount"] for e in events)
            actual = item["impact"].get("overdue",0) if kind=="應收" else item["impact"]["amount"]
            self.max_error[name] = max(self.max_error[name],abs((actual or 0)-expected))
        # 摘要真值只依答案檔，不依預測項目是否存在。
        expected_totals = {name:sum(e["amount"] for e in answers["financial"] if e["type"] in codes)
                           for name,codes in zip(names,("fghijk","q","p"))}
        self.amounts.append((seed,[(expected_totals[n],report["summary"][n]) for n in names]))
        partial = {e["items"][0] for e in answers["financial"] if e["type"]=="l"}
        for a in answers["allocations"]:
            group = ("無對應" if not a["invoices"] else "一對多" if len(a["invoices"])>1
                     else "部分收款" if a["invoices"][0] in partial else "一對一")
            self.payments[group] += 1
            self.correct[group] += report["allocations"].get(f"BANK-{a['bank_row']}") == dict(zip(a["invoices"],a["amounts"]))

    def render(self):
        lines = ["","## 應付、應收及交叉檢查",""]
        for section in ("應付","應收","交叉檢查"):
            lines.append(f"- {section}有差異卻顯示相符：{len(self.green[section])}，逐筆：" +
                         ("、".join(self.green[section]) or "無") + f"。無差異卻標出：{len(self.extra[section])}。")
        lines += ["","漏列：" + ("、".join(self.missing) or "無"),"",
                  "| 類型 | 偵出率 | 分類正確率 |","| --- | ---: | ---: |"]
        for code,label in LABELS.items():
            lines.append(f"| {label} | {self.detected[code]}/{self.count[code]} | {self.classified[code]}/{self.count[code]} |")
        lines += ["","收款配對（發票集合與各筆分攤金額皆正確）："+"、".join(
            f"{g} {self.correct[g]}/{n}" for g,n in sorted(self.payments.items()))+"。",
            "", "逐筆最大絕對誤差（元）：可能多付 {}、可能少收 {}、逾期未收 {}。".format(
                *(self.max_error[n] for n in ("overpayment","underbilling","overdue"))),"",
            "| 種子 | 可能多付（答案／實算） | 可能少收（答案／實算） | 逾期未收（答案／實算） |",
            "| --- | ---: | ---: | ---: |"]
        for seed, pairs in self.amounts:
            lines.append("| "+str(seed)+" | "+" | ".join(f"{a}/{b}" for a,b in pairs)+" |")
        failed = (any(self.green.values()) or self.missing or any(self.max_error.values())
                  or any(a!=b for _,pairs in self.amounts for a,b in pairs) or self.correct!=self.payments
                  or self.detected!=self.count or self.classified!=self.count)
        return lines,bool(failed)
