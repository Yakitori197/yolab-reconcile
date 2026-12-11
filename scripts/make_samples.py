import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reconcile.samples import ROOT, save

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=4218)
    parser.add_argument("--output", type=Path, default=ROOT/"samples")
    args = parser.parse_args()
    from reconcile.core import ConfigError
    try:
        save(args.output, args.seed)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1)
    print("已產生完整虛構期間、銀行 CSV 與獨立答案。")
