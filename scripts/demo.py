import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="驗證資料與服務後離開")
    args = parser.parse_args()
    from reconcile.api import demo_app
    from reconcile.core import ConfigError
    try:
        app = demo_app()
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1)
    if args.check:
        assert "/api/close" in app.openapi()["paths"]
        print("帳實核對 API 與庫存展示期已就緒。")
    else:
        import uvicorn
        print("開啟 http://127.0.0.1:8768/docs 操作核對 API，按 Ctrl+C 結束。")
        uvicorn.run(app, host="127.0.0.1", port=8768)
