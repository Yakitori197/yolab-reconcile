from collections import defaultdict
from datetime import date
from itertools import combinations
import re

from .core import finding
from .payables import reason
from .samples import ROOT


def receivables(data, config):
    invoices = {r["id"]:r for r in data["customer_invoices"]}
    remaining = {key:r.get("total",r["amount"]) for key,r in invoices.items()}
    banks = [dict(row,id=f"BANK-{i}") for i,row in enumerate(data["bank"],1)]
    links = defaultdict(list)
    results, allocations = [], {}
    by_doc = defaultdict(list)
    for key,row in invoices.items():
        by_doc[row.get("document",key)].append(key)

    def references(bank):
        tokens = re.findall(r"[\w-]+", bank["備註"], flags=re.ASCII)
        return list(dict.fromkeys(key for t in tokens for key in by_doc.get(t,[])))

    for b in sorted(banks,key=lambda b:not bool(references(b))):
        amount = b["存入金額"]
        selected = references(b)
        explicit = bool(selected)
        if not explicit:
            clients = {r["partner"] for r in invoices.values() if r["partner"] in b["摘要"]+b["備註"]}
            candidates = [k for k,r in invoices.items() if remaining[k]>0 and
                          (not clients or r["partner"] in clients) and r["date"] <= b["日期"]]
            exact = [k for k in candidates if amount == remaining[k]]
            if len(exact)==1:
                selected = exact
            elif not exact and len(clients)==1 and len(candidates)<=12:
                groups = [combo for n in range(2,len(candidates)+1) for combo in combinations(candidates,n)
                          if sum(remaining[k] for k in combo)==amount]
                if len(groups)==1:
                    selected = list(groups[0])
                elif not groups and len(candidates)==1 and amount <= remaining[candidates[0]]:
                    selected = candidates
        due = sum(remaining[k] for k in selected)
        identified = {r["partner"] for r in invoices.values() if r["partner"] in b["摘要"]}
        conflict = identified and any(invoices[k]["partner"] not in identified for k in selected)
        if (conflict or not selected or amount<=0 or amount>due or len({invoices[k]["partner"] for k in selected})!=1
                or (len(selected)>1 and amount!=due) or any(remaining[k]<=0 for k in selected)):
            results.append(finding("應收","BANK/"+b["id"],None,amount,[reason("o","入帳無唯一對應發票",b)],
                                   dict(type="待辨識入帳",amount=amount),needs_review=True))
            allocations[b["id"]] = {}
            continue
        for k in selected:
            value = remaining[k] if len(selected)>1 else amount
            remaining[k] -= value
            links[k].append((b,len(selected)>1,explicit))
            allocations.setdefault(b["id"],{})[k] = value

    aging, overdue_rows = {}, defaultdict(list)
    as_of = date.fromisoformat(data["as_of"])
    bands = ["1–30","31–60","61–90","90 天以上"]
    for k,r in invoices.items():
        balance = remaining[k]
        days = (as_of-date.fromisoformat(r["due"])).days if r.get("due") else None
        age = max(0,days or 0)
        partner = r["partner"]
        bucket = bands[(age>30)+(age>60)+(age>90)] if r.get("due") else "缺到期日"
        if days is not None and days <= 0:
            bucket = "今日到期" if days==0 else "未到期"
        aging.setdefault(partner,dict.fromkeys(["未到期","今日到期",*bands,"缺到期日"],0))[bucket] += balance
        linked = [b for b,_,_ in links[k]]
        reasons = []
        if balance and linked:
            fee = balance <= config["matching"]["fee_tolerance"]
            reasons.append(reason("n" if fee else "l","可能扣匯費或折讓" if fee else "部分收款",r,*linked))
        if "doc_tax" in r and r.get("line")==1:
            expected_tax = (r["document_net"]*5+50)//100
            if expected_tax!=r["doc_tax"]:
                reasons.append(reason("tax","表頭稅額與明細合計不符",r))
        if balance and age:
            reasons.append(reason("p","逾期未收",r,*linked))
            overdue_rows[partner].append((k,balance,age))
        if balance and not linked and days is not None and days<=0:
            reasons.append(reason("unpaid",bucket+"，等待入帳",r))
        if any(multi for _,multi,_ in links[k]):
            reasons.append(reason("m","一筆入帳對多張發票",r,*linked))
        if balance and not r.get("due"):
            reasons.append(reason("due","缺少到期日，請確認帳齡",r))
        if r["quantity"]*r["price"]!=r["amount"] or r.get("document_mismatch") or (
                "total" in r and r["total"]!=r["amount"]+r.get("tax",0)):
            reasons.insert(0,reason("arithmetic","發票數量乘單價與金額不符",r))
        settlement = r.get("total",r["amount"])
        item = finding("應收","AR/"+k,settlement,settlement-balance,
                       reasons or [reason("match","入帳金額相符",r,*linked)],
                       dict(type="未收餘額",amount=balance,overdue=balance if age else 0),
                       needs_review=bool(balance and (balance<=config["matching"]["fee_tolerance"] or (not linked and not age)))
                       or any(not ex for _,_,ex in links[k]))
        if any(x["code"] in ("arithmetic","tax") for x in reasons):
            item["status"]="紅"
        if item["status"]=="黃" and balance and not linked and not age:
            item["status_label"] = "待補到期日" if days is None else bucket
        item.update(document=k, days_overdue=age, comparison=[r,*linked])
        results.append(item)
    drafts = {}
    for partner, rows in overdue_rows.items():
        age = max(days for _,_,days in rows)
        template = "escalation" if age>=90 else "followup" if age>=60 else "reminder"
        lines = "\n".join(f"{key}　NT${balance:,}　逾期 {days} 天" for key,balance,days in rows)
        drafts[partner] = (ROOT/"templates"/f"{template}.txt").read_text(encoding="utf-8").format(lines=lines,partner=partner,days=age,total=sum(v for _,v,_ in rows))
    return results,allocations,aging,drafts
