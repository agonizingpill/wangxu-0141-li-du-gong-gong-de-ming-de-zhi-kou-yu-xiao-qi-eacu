"""Command line for the night dual-route trial.

Examples
--------
python3 -m trial run                       # 二十场连试 + 更正/回执脚本 + 核验
python3 -m trial query --changhao 1         # 凭场号查回两路判词与当班安排
python3 -m trial receipts                  # 查看定班回执 outbox
python3 -m trial recover                    # 回执通道恢复后补投
python3 -m trial verify                     # 对持久化库重跑全部条款核验
"""
import argparse
import json
import sys

from runtime.errors import BusinessError
from trial import runner, store
from trial.checks import run_checks


def parser():
    root = argparse.ArgumentParser(prog="python3 -m trial", description=__doc__)
    sub = root.add_subparsers(dest="action", required=True)

    run = sub.add_parser("run", help="拿二十张单子连试二十场，产出 JSON/Markdown 看板")
    run.add_argument("--database", default=str(runner.DEFAULT_DB))
    run.add_argument("--report", default=str(runner.DEFAULT_REPORT))
    run.add_argument("--no-recover", action="store_true",
                      help="演练回执中断：保留 failed 回执，不自动补投")

    query = sub.add_parser("query", help="凭场号查回该场两路错单、回拨与当班安排")
    query.add_argument("--changhao", type=int)
    query.add_argument("--session-ref")
    query.add_argument("--database", default=str(runner.DEFAULT_DB))

    receipts = sub.add_parser("receipts", help="列待定班回执")
    receipts.add_argument("--status", choices=["queued", "failed", "delivered"])
    receipts.add_argument("--database", default=str(runner.DEFAULT_DB))

    recover = sub.add_parser("recover", help="回执通道恢复，补投所有未送达回执")
    recover.add_argument("--database", default=str(runner.DEFAULT_DB))

    verify = sub.add_parser("verify", help="对已落库的二十场重跑条款核验")
    verify.add_argument("--database", default=str(runner.DEFAULT_DB))
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.action == "run":
            report = runner.run_series(
                args.database, args.report, auto_recover=not args.no_recover
            )
            summary = {
                "ok": report["ok"],
                "night": report["night"],
                "session_count": report["session_count"],
                "slo": report["slo"],
                "receipt_simulation": report["receipt_simulation"],
                "report_path": report["report_path"],
                "markdown_path": report["markdown_path"],
                "checks_failed": [c["name"] for c in report["checks"] if not c["passed"]],
            }
            print(store.dumps(summary))
            return 0 if report["ok"] else 1

        if args.action == "query":
            if args.changhao is None and not args.session_ref:
                raise BusinessError("query 需要 --changhao 或 --session-ref", 400,
                                    code="invalid_field")
            report = store.get_report(
                args.database, changhao=args.changhao, session_ref=args.session_ref
            )
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0

        if args.action == "receipts":
            print(store.dumps(store.list_receipts(args.database, args.status)))
            return 0

        if args.action == "recover":
            flushed = store.flush_receipts(args.database)
            print(store.dumps({"recovered": flushed,
                               "receipts": store.list_receipts(args.database)}))
            return 0

        if args.action == "verify":
            result = run_checks(args.database)
            print(store.dumps(result))
            return 0 if result["ok"] else 1

    except BusinessError as error:
        print(store.dumps(error.payload()), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
