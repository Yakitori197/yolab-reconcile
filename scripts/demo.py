import argparse
import os
from pathlib import Path
import subprocess
import sys
import threading
import venv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=8768)
    args=parser.parse_args()
    if not args.check and not os.environ.get("YOLAB_DEMO_READY"):
        target=ROOT/".venv"
        exe=target/("Scripts/python.exe" if os.name=="nt" else "bin/python")
        if not exe.exists():
            venv.EnvBuilder(with_pip=True).create(target)
        subprocess.run([str(exe),"-m","pip","install","--disable-pip-version-check","-r",str(ROOT/"requirements.txt")],check=True)
        return subprocess.call([str(exe),str(Path(__file__).resolve()),*sys.argv[1:]],env=dict(os.environ,YOLAB_DEMO_READY="1"))
    from reconcile.api import demo_app
    from reconcile.core import ConfigError
    from reconcile.samples import save
    try:
        if not (ROOT/"samples/period.json").exists():
            save(ROOT/"samples",4218)
        app=demo_app()
    except ConfigError as exc:
        print(exc,file=sys.stderr)
        return 1
    if args.check:
        assert "/api/close" in app.openapi()["paths"]
        print("帳實核對已就緒。")
        return 0
    import uvicorn
    server=uvicorn.Server(uvicorn.Config(app,host=args.host,port=args.port))
    def stop_on_enter():
        try:
            input()
        except (EOFError,OSError):
            return
        server.should_exit=True
    threading.Thread(target=stop_on_enter,daemon=True).start()
    print(f"開啟 http://{args.host}:{args.port}/ 使用帳實核對。按 Enter 或 Ctrl+C 結束。",flush=True)
    server.run()
    return 0


if __name__=="__main__":
    raise SystemExit(main())
