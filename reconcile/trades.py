"""產生採購至入庫、出貨至入帳的關聯單據及金融真值。"""
from datetime import date, timedelta


def populate(data, truth, record, rng):
    master = data["master"]
    vendor = master["suppliers"][0]
    clients = master["customers"]
    end = date.fromisoformat(data["as_of"])

    def answer(code, ids, quantity=0, amount=0):
        truth["financial"].append(dict(type=code, items=ids, quantity=quantity, amount=amount))

    for i, case in enumerate(("normal", "f", "g", "h", "i", "j", "k")):
        qty, price = rng.randint(30, 45) * 2, rng.randint(3, 8) * 20
        po, receipt, bill = (f"{prefix}-{i+1:02}" for prefix in ("PO", "GR", "AP"))
        received = qty - 4 if case == "g" else qty
        when = (end - timedelta(days=27-i)).isoformat()
        base = dict(partner=vendor, product=data["opening"][i]["product"], date=when)
        if case != "j":
            data["purchase_orders"].append(dict(base, id=po, quantity=qty, price=price))
        if case != "i":
            movement = record(i, "進貨入庫", received, 2+i, receipt)
            data["receipts"].append(dict(base, id=receipt, po=po if case != "j" else "",
                                         movement=movement["id"], quantity=received))
        charged = price + 20 if case == "f" else price
        net = charged * qty
        tax = net // 20 + int(case == "k") * 10
        invoice = dict(base, id=bill, po=po if case != "j" else "",
                       receipt=receipt if case != "i" else "", quantity=qty, price=charged,
                       amount=net, tax=tax, total=net+tax, number=f"VP-{i+1:02}")
        data["supplier_invoices"].append(invoice)
        if case == "h":
            data["supplier_invoices"].append(dict(invoice, id=bill+"-2"))
            answer("h", [bill, bill+"-2"], qty, invoice["total"])
        elif case == "g":
            for code in ("g", "r"):
                answer(code, [bill, receipt], 4, 4*price)
        elif case == "f":
            answer(case, [bill, po], amount=20*qty)
        elif case == "i":
            answer(case, [bill], qty, invoice["total"])
            answer("r", [bill], qty, net)
        elif case == "j":
            answer(case, [receipt, bill])
        elif case == "k":
            answer(case, [bill], amount=10)

    # 對同一張實體出貨單只開一次；帳上重複扣料的列仍可供追查。
    for i in range(9):
        record(26+i, "出貨", rng.randint(15, 40), i+1, f"OUT-{i:02}")
    seen = set()
    invoices = []
    for move in data["movements"]:
        if move["kind"] != "出貨" or move["doc"] in seen:
            continue
        seen.add(move["doc"])
        i = len(invoices)
        doc, ref = move["doc"], f"AR-{i+1:02}"
        qty, price = move["quantity"], rng.randint(3, 12)*20
        partner = clients[i % 2]
        shipped = dict(id=doc, partner=partner, date=move["date"], product=move["product"],
                       quantity=qty, movement=move["id"])
        data["shipments"].append(shipped)
        billed = qty - 2 if i == 8 else qty
        duplicate_qty = sum(m["quantity"] for m in data["movements"]
                            if m["kind"] == "出貨" and m["doc"] == doc) - qty
        if duplicate_qty or billed != qty:
            answer("q", [doc, ref], duplicate_qty+qty-billed, (duplicate_qty+qty-billed)*price)
        due = end + timedelta(days=15)
        row = dict(id=ref, shipment=doc, date=move["date"], due=due.isoformat(), partner=partner,
                   product=move["product"], quantity=billed, price=price, amount=billed*price)
        data["customer_invoices"].append(row)
        invoices.append(row)
    for age in (35, 65, 95):
        due = end - timedelta(days=age)
        ref = f"AR-OLD-{age}"
        price = rng.randint(5, 20)*20
        shipment = f"OLD-OUT-{age}"
        when = (due-timedelta(days=30)).isoformat()
        row = dict(id=ref, shipment=shipment, date=when, due=due.isoformat(), partner=clients[len(data["customer_invoices"]) % len(clients)],
                   product="RING-042", quantity=10, price=price, amount=price*10)
        data["shipments"].append(dict(id=shipment, partner=row["partner"], date=when,
                                      product=row["product"], quantity=10, prior_period=True))
        data["customer_invoices"].append(row)
        answer("p", [ref], amount=row["amount"])
        truth["financial"][-1]["days_overdue"] = age

    def bank(rows, total):
        note = " ".join(x["id"] for x in rows)
        data["bank"].append({"日期":end.isoformat(), "摘要":rows[0]["partner"] if rows else "待辨識匯款",
                            "存入金額":total, "備註":note})
        truth.setdefault("allocations", []).append(dict(bank_row=len(data["bank"]), invoices=note.split(),
                                                       received=total, amounts=[x["amount"] if len(rows) > 1 else total for x in rows]))
    for i, row in enumerate(invoices):
        if i == 2:
            continue
        if i == 0:
            together = [row, invoices[2]]
            bank(together, sum(x["amount"] for x in together))
            answer("m", [x["id"] for x in together], amount=data["bank"][-1]["存入金額"])
        elif i in (1, 3):
            short = 20 if i == 3 else row["amount"]//2
            bank([row], row["amount"]-short)
            answer("n" if i == 3 else "l", [row["id"]], amount=short)
        else:
            bank([row], row["amount"])
    bank([], 777)
    answer("o", [f"BANK-{len(data['bank'])}"], amount=777)
