"""核對結果、人工處理及結案的共用規則。"""
from copy import deepcopy
from datetime import datetime, timezone
from threading import RLock
import tomllib

from .samples import ROOT


class ConfigError(ValueError):
    pass


def rules(path=ROOT / "config/rules.toml"):
    try:
        with path.open("rb") as stream:
            config = tomllib.load(stream)
        for group, keys in {"inventory": ["small_difference", "transfer_quantity_tolerance"],
                            "matching": ["date_window_days", "fee_tolerance", "amount_tolerance"]}.items():
            for key in keys:
                value = config[group][key]
                if type(value) is not int or value < 0:
                    raise ValueError(f"{group}.{key} 須為非負整數")
        return config
    except (OSError, KeyError, TypeError, ValueError) as exc:
        detail = "請檢查 TOML 語法" if isinstance(exc, tomllib.TOMLDecodeError) else f"請檢查欄位或檔案：{exc}"
        raise ConfigError(f"核對設定檔錯誤（{path.name}）：{detail}") from exc


def finding(section, key, expected, actual, reasons, impact, *, needs_review=False):
    delta = None if actual is None or expected is None else actual - expected
    status = "黃" if delta is None or needs_review else "綠"
    if delta:
        status = "黃" if needs_review else "紅"
    return dict(section=section, id=key, expected=expected, actual=actual, delta=delta,
                status=status, reasons=reasons[:3], impact=impact)


OPTIONS = {"庫存": ("要求複數", "接受差異", "其他"),
           "應付": ("向供應商請求更正", "扣款", "接受差異", "其他"),
           "應收": ("已人工核銷", "接受差異", "其他"),
           "交叉檢查": ("補開發票", "向供應商請求更正", "接受差異", "其他")}


class Review:
    def __init__(self, items):
        self.items = {i["id"]: deepcopy(i) for i in items}
        self.decisions = {}
        self._log = []
        self.closed = False
        self._lock = RLock()

    def snapshot(self):
        with self._lock:
            return deepcopy(dict(items=list(self.items.values()), decisions=self.decisions,
                                 audit=self._log, closed=self.closed))

    def handle(self, key, actor, action, note):
        with self._lock:
            if self.closed:
                raise ValueError("本期已結案")
            item = self.items[key]
            if actor not in ("倉管", "會計", "主管") or action not in OPTIONS[item["section"]] or not note.strip():
                raise ValueError("請選擇角色及處理方式，並填寫原因註記")
            after = {"action": action, "note": note.strip(), "resolved": action != "要求複數"}
            self._log.append(dict(sequence=len(self._log)+1, time=datetime.now(timezone.utc).isoformat(),
                                  actor=actor, item=key, action=action, note=note.strip(),
                                  before=self.decisions.get(key), after=after, delta=item["delta"]))
            self.decisions[key] = after

    def invalidate(self,key):
        previous=self.decisions.pop(key)
        self._log.append(dict(sequence=len(self._log)+1,time=datetime.now(timezone.utc).isoformat(),
                              actor="倉管",item=key,action="重新盤點",note="盤點更新，需重新確認",
                              before=previous,after=None,delta=self.items[key]["delta"]))

    def close(self):
        with self._lock:
            if any(i["status"] != "綠" and not self.decisions.get(k, {}).get("resolved")
                   for k, i in self.items.items()):
                raise ValueError("還有未處理或待複數的差異，無法結案")
            self.closed = True
