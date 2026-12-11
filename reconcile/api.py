import json
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .core import Review
from .inventory import reconcile
from .samples import ROOT


class Decision(BaseModel):
    actor: str
    action: str
    note: str


def create_app(data):
    app = FastAPI(title="YoLab 帳實核對")
    review = Review(reconcile(data))
    documents = {r["id"]:r for table in ("opening", "movements", "counts") for r in data[table]}

    @app.get("/api/review")
    def overview():
        return review.snapshot()

    @app.get("/api/evidence/{ref}")
    def evidence(ref: str):
        if ref not in documents:
            raise HTTPException(404, "查無單據")
        return documents[ref]

    @app.post("/api/items/{key:path}/handle")
    def handle(key: str, decision: Decision):
        try:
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
            review.close()
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return {"result":"已結案"}

    return app


def demo_app():
    return create_app(json.loads((ROOT/"samples/period.json").read_text(encoding="utf-8")))
