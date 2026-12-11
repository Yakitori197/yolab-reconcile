from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import HTTPException
from pydantic import BaseModel, Field


class CountEntry(BaseModel):
    token: str
    key: str
    quantity: int = Field(ge=0,strict=True)
    version: int = Field(ge=0,strict=True)
    recount: bool = False


class CountBatch(BaseModel):
    period: str
    entries: list[CountEntry] = Field(min_length=1,max_length=500)


class CountStore:
    def __init__(self):
        self.period=uuid4().hex
        self.history=[]
        self.tokens={}
        self.versions={}
        self.flagged=set()

    def route(self,data,closed):
        rows=sorted({(r["location"],r["product"]) for table in ("opening","counts","movements") for r in data[table]})
        return dict(period=self.period,closed=closed,rows=[dict(key=loc+"/"+p,location=loc,product=p,
                    name=data["products"].get(p,p),unit=data["units"][p],version=self.versions.get(loc+"/"+p,0)) for loc,p in rows])

    def apply(self,batch,data,closed):
        if batch.period!=self.period:
            raise HTTPException(409,"資料期別已變更，請確認巡倉資料")
        rows={r["location"]+"/"+r["product"]:dict(r) for r in data["counts"]}
        valid={r["key"] for r in self.route(data,closed)["rows"]}
        for e in batch.entries:
            if e.token in self.tokens:
                if self.tokens[e.token]!=e:
                    raise HTTPException(409,"盤點識別碼內容不一致")
                continue
            if closed or e.key not in valid or e.version!=self.versions.get(e.key,0):
                raise HTTPException(409,"本期已結案或倉位已由其他人更新，請重新確認")
            previous=rows.get(e.key)
            loc,product=e.key.split("/",1)
            rows[e.key]=dict(previous or dict(id="COUNT-"+uuid4().hex,location=loc,product=product),quantity=e.quantity)
            self.history.append(dict(key=e.key,before=previous["quantity"] if previous else None,quantity=e.quantity,
                                     recount=e.recount,time=datetime.now(timezone.utc).isoformat()))
            (self.flagged.add if e.recount else self.flagged.discard)(e.key)
            self.versions[e.key]=e.version+1
            self.tokens[e.token]=e
        return dict(data,counts=list(rows.values()))
