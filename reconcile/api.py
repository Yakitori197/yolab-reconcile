import json
from threading import RLock
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .core import Review
from .period import analyze
from .importer import parse_table, settings
from .core import OPTIONS
from .samples import ROOT


class Decision(BaseModel):
    actor: str
    action: str
    note: str


def create_app(data):
    app = FastAPI(title="YoLab 帳實核對")
    lock = RLock()
    cfg = settings()

    def build(source):
        result = analyze(source)
        review = Review(result.pop("items"))
        documents = {}
        for table in ("opening","movements","counts","purchase_orders","receipts","shipments","supplier_invoices","customer_invoices"):
            for r in source[table]:
                if r["id"] in documents:
                    raise ValueError("單據識別碼跨表重複，請使用不同前綴")
                documents[r["id"]] = r
        for i,b in enumerate(source["bank"],1):
            key = f"BANK-{i}"
            documents[key] = dict(b,id=key)
        return review, documents, result

    review, documents, report = build(data)

    @app.post("/api/import",openapi_extra={"requestBody":{"required":True,"content":{
        mime:{"schema":{"type":"string","format":"binary"}} for mime in
        ("text/csv","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}}})
    async def upload(request: Request, table: str, filename: str):
        nonlocal data, review, documents, report
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>cfg["max_bytes"]:
                raise HTTPException(413,"檔案過大，請縮小檔案")
            raw.extend(chunk)
        try:
            rows = parse_table(table,filename,bytes(raw),cfg)
            with lock:
                if review.closed or review.snapshot()["audit"]:
                    raise HTTPException(409,"已有人工處理紀錄，請另開本次服務後匯入新一期")
                if table in ("opening","movements","counts") and any(r["product"] not in data["units"] for r in rows):
                    raise ValueError("庫存料號缺少單位主檔")
                candidate = dict(data, **{table:rows})
                state = build(candidate)
                data = candidate
                review, documents, report = state
        except (ValueError,KeyError) as exc:
            raise HTTPException(422,f"匯入失敗：{exc}") from exc
        return {"result":"已匯入並重算","rows":len(rows)}

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        labels = {"actor":"請選擇角色", "action":"請選擇處理方式", "note":"請填寫原因註記"}
        messages = [labels.get(err["loc"][-1], "請檢查請求欄位及資料格式") for err in exc.errors()]
        return JSONResponse({"detail":"；".join(dict.fromkeys(messages))}, status_code=422)

    @app.get("/api/review")
    def overview():
        with lock:
            return dict(review.snapshot(), **report, options=OPTIONS)

    @app.get("/api/evidence/{ref}")
    def evidence(ref: str):
        if ref not in documents:
            raise HTTPException(404, "查無單據")
        return documents[ref]

    @app.post("/api/items/{key:path}/handle")
    def handle(key: str, decision: Decision):
        try:
            with lock:
                review.handle(key, decision.actor, decision.action, decision.note)
        except KeyError:
            raise HTTPException(404, "查無項目")
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return {"result":"已記錄"}

    @app.get("/api/audit")
    def audit():
        return review.snapshot()["audit"]

    @app.post("/api/close")
    def close():
        try:
            with lock:
                review.close()
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return {"result":"已結案"}

    return app


def demo_app():
    return create_app(json.loads((ROOT/"samples/period.json").read_text(encoding="utf-8")))
