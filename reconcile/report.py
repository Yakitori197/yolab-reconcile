from datetime import datetime, timedelta, timezone
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

TAIWAN_TIME = timezone(timedelta(hours=8))


def local_time(timestamp):
    return datetime.fromisoformat(timestamp).astimezone(TAIWAN_TIME).strftime("%Y-%m-%d %H:%M:%S")


def decision_text(decision):
    if decision is None:
        return "（無）"
    status = "已處理" if decision["resolved"] else "待複數"
    return f"{decision['action']}：{decision['note']}（{status}）"


def workbook(state):
    book = Workbook()
    book.remove(book.active)
    def sheet(title, rows):
        ws = book.create_sheet(title)
        for row in rows:
            ws.append(list(row))
            for cell in ws[ws.max_row]:
                if cell.data_type=="f":
                    cell.data_type="s"
        for cell in ws[1]:
            cell.font=Font(color="FFFFFF",bold=True)
            cell.fill=PatternFill("solid",fgColor="174659")
        ws.freeze_panes="A2"
        ws.auto_filter.ref=ws.dimensions
        for col in ws.columns:
            ws.column_dimensions[get_column_letter(col[0].column)].width=min(65,max(14,2+max(len(str(c.value or ""))*1.4 for c in col)))
    s = state["summary"]
    sheet("摘要",[["項目","數值"],["核對日",state["as_of"]],["庫存差異項數",s["inventory"]],["可能多付",s["overpayment"]],["可能少收",s["underbilling"]],["逾期未收",s["overdue"]],["待定價",s["unpriced"]]])
    for section in ("庫存","應付","應收","交叉檢查"):
        rows=[["項目","狀態","比對基準","實際","差異","影響","數量","單位","金額","可能原因","單據證據","處理方式","註記"]]
        for i in state["items"]:
            if i["section"]!=section:
                continue
            d=state["decisions"].get(i["id"],{})
            imp=i["impact"]
            rows.append([i["id"],i.get("status_label",i["status"]),i["expected"],i["actual"],i["delta"],imp["type"],imp.get("quantity"),imp.get("unit"),imp.get("amount"),"、".join(r["label"] for r in i["reasons"]),"、".join(dict.fromkeys(ref for r in i["reasons"] for ref in r["evidence"])),d.get("action"),d.get("note")])
        sheet(section,rows)
    aging=state["aging"]
    bands=next(iter(aging.values()),{})
    band_names = [("逾期 91 天以上" if b=="90 天以上" else "逾期 "+b+" 天") if b[0].isdigit() else b for b in bands]
    sheet("帳齡",[["客戶",*band_names],*[[k,*[v[b] for b in bands]] for k,v in aging.items()]])
    audit_rows = [["時間", "角色", "項目", "方式", "註記", "處理前", "處理後"]]
    for entry in state["audit"]:
        after = decision_text(entry["after"])
        if entry["action"] == "重新盤點" and entry["after"] is None:
            after = "重新盤點後原處理失效，需重新確認"
        audit_rows.append([
            local_time(entry["time"]), entry["actor"], entry["item"], entry["action"],
            entry["note"], decision_text(entry["before"]), after,
        ])
    sheet("處理紀錄", audit_rows)
    count_rows = [["時間", "倉位／料號", "上次數量", "本次數量", "需複數"]]
    for entry in state["count_history"]:
        count_rows.append([
            local_time(entry["time"]), entry["key"], entry["before"], entry["quantity"],
            "是" if entry["recount"] else "否",
        ])
    sheet("盤點紀錄", count_rows)
    stream=BytesIO()
    book.save(stream)
    return stream.getvalue()
