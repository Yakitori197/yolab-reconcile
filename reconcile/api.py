import json
from copy import deepcopy
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response
from .counts import CountStore, CountBatch
from .report import workbook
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


TABLES = dict(opening="期初庫存",movements="庫存異動",counts="盤點數量",purchase_orders="採購單",receipts="進貨單",shipments="出貨單",supplier_invoices="供應商發票",customer_invoices="客戶發票",bank="銀行入帳")


def create_app(data):
    app = FastAPI(title="YoLab 帳實核對")
    lock = RLock()
    cfg = settings()

    def build(source):
        result = analyze(source)
        review = Review(result.pop("items"))
        documents = {}
        owners = {}
        for table in ("opening","movements","counts","purchase_orders","receipts","shipments","supplier_invoices","customer_invoices"):
            for r in source[table]:
                if r["id"] in documents:
                    raise ValueError(f"單號 {r.get('document',r['id'])} 同時出現在{TABLES[owners[r['id']]]}與{TABLES[table]}，請確認匯入的資料表")
                documents[r["id"]] = r
                owners[r["id"]]=table
        for i,b in enumerate(source["bank"],1):
            key = f"BANK-{i}"
            documents[key] = dict(b,id=key)
        return review, documents, result

    review, documents, report = build(data)
    store=CountStore()

    @app.post("/api/sample")
    def sample():
        nonlocal data,review,documents,report,store
        with lock:
            if review.closed or review.snapshot()["audit"] or store.history:
                raise HTTPException(409,"本期已有處理紀錄，請重啟服務後載入範例")
            data=json.loads((ROOT/"samples/period.json").read_text(encoding="utf-8"))
            review,documents,report=build(data)
            store=CountStore()
        return {"result":"已載入範例資料"}

    @app.get("/api/route")
    def route():
        with lock:
            return store.route(data,review.closed)

    @app.post("/api/counts")
    def counts(batch:CountBatch):
        nonlocal data,report,documents,store
        with lock:
            trial=deepcopy(store)
            candidate=trial.apply(batch,data,review.closed)
            changes=trial.history[len(store.history):]
            if changes:
                fresh,docs,details=build(candidate)
                for key in trial.flagged:
                    item=fresh.items[key]
                    if item["status"]=="綠":
                        item["status"]="黃"
                    item["status_label"]="待複數"
                for key,item in fresh.items.items():
                    if key in review.decisions and (review.items[key]!=item or any(e["key"]==key for e in changes)):
                        review.invalidate(key)
                review.items=fresh.items
                data,documents,report,store=candidate,docs,details,trial
            return {"result":"已同步","records":len(changes)}

    @app.get("/api/export")
    def export():
        with lock:
            if not review.closed:
                raise HTTPException(409,"請先完成核對並結案")
            return Response(workbook(overview()),media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            headers={"Content-Disposition":"attachment; filename=reconciliation.xlsx"})

    @app.post("/api/import",openapi_extra={"requestBody":{"required":True,"content":{
        mime:{"schema":{"type":"string","format":"binary"}} for mime in
        ("text/csv","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}}})
    async def upload(request: Request, table: str, filename: str):
        nonlocal data, review, documents, report, store
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>cfg["max_bytes"]:
                raise HTTPException(413,"檔案過大，請縮小檔案")
            raw.extend(chunk)
        try:
            rows = parse_table(table,filename,bytes(raw),cfg)
            with lock:
                if review.closed or review.snapshot()["audit"] or store.history:
                    raise HTTPException(409,"已有人工處理紀錄，請另開本次服務後匯入新一期")
                if table in ("opening","movements","counts") and any(r["product"] not in data["units"] for r in rows):
                    raise ValueError("庫存料號缺少單位主檔")
                candidate = dict(data, **{table:rows})
                state = build(candidate)
                data = candidate
                review, documents, report = state
                store=CountStore()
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
            return dict(review.snapshot(), **report, options=OPTIONS, as_of=data['as_of'], count_history=deepcopy(store.history))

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
                if store.flagged:
                    raise ValueError('仍有倉位需要複數，請先上傳複數紀錄')
                review.close()
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return {"result":"已結案"}

    @app.get("/")
    def homepage():
        return FileResponse(ROOT/"static/index.html",headers={"Cache-Control":"no-cache"})

    @app.get("/sw.js")
    def worker():
        return FileResponse(ROOT/"static/sw.js",media_type="text/javascript")

    app.mount("/static",StaticFiles(directory=ROOT/"static",check_dir=False),name="static")
    return app


def demo_app():
    return create_app(json.loads((ROOT/"samples/period.json").read_text(encoding="utf-8")))
