"""End-to-end and unit tests for the night dual-route trial subsystem."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from domain import civic_address
from runtime import dispatch, storage
from runtime.errors import BusinessError
from trial import cases, runner, store
from trial.checks import run_checks
from trial.decision import decide

REPO_ROOT = Path(__file__).resolve().parents[1]
FAST_TMP = "/dev/shm" if os.path.isdir("/dev/shm") else None


def make_tmpdir():
    return tempfile.mkdtemp(prefix="trial-test-", dir=FAST_TMP)


class NumeralTests(unittest.TestCase):
    def test_wan_group_is_one_number_not_truncated(self):
        self.assertEqual(civic_address.chinese_number("一万零三十二"), 10032)
        self.assertEqual(civic_address.chinese_number("一千零八十八"), 1088)
        # The old truncated token still parses to 32.
        self.assertEqual(civic_address.chinese_number("零三十二"), 32)
        self.assertEqual(civic_address.chinese_number("10032"), 10032)

    def test_extract_missing_number(self):
        number, token = civic_address.extract_door_number("桐花巷，号数没听真")
        self.assertIsNone(number)
        self.assertIsNone(token)


class DecisionPolicyTests(unittest.TestCase):
    def summary(self, code, wrong, callbacks):
        return {"code": code, "label": code, "total": 20,
                "matched_count": 20 - wrong - callbacks,
                "wrong_count": wrong, "callback_count": callbacks,
                "match_refs": [], "wrong": [], "callbacks": []}

    def test_both_over_limits_goes_manual(self):
        result = decide({"A": self.summary("A", 2, 0),
                         "B": self.summary("B", 0, 3)})
        self.assertEqual(result["mode"], "manual")
        self.assertIsNone(result["route"])

    def test_boundary_caps_still_eligible_and_b_zero_wrong_wins(self):
        result = decide({"A": self.summary("A", 1, 2),
                         "B": self.summary("B", 0, 2)})
        self.assertEqual(result["mode"], "route")
        self.assertEqual(result["route"], "B")

    def test_only_one_eligible_is_chosen(self):
        result = decide({"A": self.summary("A", 1, 0),
                         "B": self.summary("B", 2, 0)})
        self.assertEqual(result["route"], "A")


class SeriesIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = make_tmpdir()
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.db = str(Path(self.directory) / "trial.sqlite3")
        self.report = str(Path(self.directory) / "report.json")

    def test_full_series_contract_and_slo(self):
        report = runner.run_series(self.db, self.report, auto_recover=True)
        self.assertTrue(report["ok"], msg=json.dumps(
            [c for c in report["checks"] if not c["passed"]], ensure_ascii=False, indent=2))
        self.assertEqual(report["session_count"], 20)
        self.assertGreaterEqual(report["slo"]["within_threshold"], 19)
        self.assertLessEqual(report["slo"]["max_ms"], 90 * 5)  # 留宽宿主机抖动

        first = store.get_report(self.db, changhao=1)
        self.assertEqual(first["audit"]["assignment"], "B")
        self.assertEqual(first["audit"]["A"]["wrong"], ["slip-t07"])
        self.assertEqual(first["audit"]["A"]["wrong_targets"],
                         {"slip-t07": "slip-t08"})
        self.assertEqual(first["audit"]["A"]["callbacks"], [])
        self.assertEqual(first["audit"]["B"]["callbacks"], ["slip-t11", "slip-t14"])
        self.assertEqual(first["audit"]["B"]["wrong"], [])

        special_a = next(i for i in first["items"]
                        if i["order_ref"] == "slip-t03" and i["route"] == "A")
        special_b = next(i for i in first["items"]
                        if i["order_ref"] == "slip-t03" and i["route"] == "B")
        self.assertEqual(special_a["number_value"], 10032)
        self.assertEqual(special_b["number_value"], 10032)
        self.assertEqual(special_a["resolved_address"], "北埠 鲤鱼巷10032号")
        self.assertEqual(special_b["resolved_address"], "北埠 鲤鱼巷10032号")

        # Correction snapshot isolation and propagation.
        self.assertEqual(store.get_report(self.db, 11)["book_version"], 1)
        self.assertEqual(
            next(i for i in store.get_report(self.db, 11)["items"]
                 if i["order_ref"] == "slip-t17" and i["route"] == "A")["resolved_address"],
            cases.ADDRESS_CORRECTION["old"]["address"])
        ch12 = store.get_report(self.db, 12)
        self.assertEqual(ch12["book_version"], 2)
        for route in ("A", "B"):
            item = next(i for i in ch12["items"]
                        if i["order_ref"] == "slip-t17" and i["route"] == route)
            self.assertEqual(item["resolved_address"],
                             cases.ADDRESS_CORRECTION["new"]["address"])
            self.assertEqual(item["verdict"], "match")

        # Receipts all delivered after the in-run recovery.
        receipts = store.list_receipts(self.db)
        self.assertEqual(len(receipts), 20)
        self.assertTrue(all(r["status"] == "delivered" for r in receipts))

        # The persisted store re-checks cleanly through a fresh connection.
        verification = run_checks(self.db)
        self.assertTrue(verification["ok"],
                        msg=[c["name"] for c in verification["checks"] if not c["passed"]])

    def test_receipt_outage_then_recover_across_connections(self):
        runner.run_series(self.db, self.report, auto_recover=False)
        failed = [r["changhao"] for r in store.list_receipts(self.db, status="failed")]
        self.assertEqual(failed, list(range(11, 21)))
        # Reports remain fully queryable while the receipt channel is down.
        self.assertEqual(store.get_report(self.db, 13)["audit"]["assignment"], "B")

        flushed = store.flush_receipts(self.db)
        self.assertEqual(flushed, 10)
        self.assertTrue(all(r["status"] == "delivered"
                            for r in store.list_receipts(self.db)))

    def test_domain_interpreter_fixed_for_wan_number(self):
        runner.run_series(self.db, self.report, auto_recover=True)
        conn = storage.connect(self.db)
        try:
            wrong_form = civic_address.interpret(
                conn, {"utterance": "鱼仔巷一万零三十二号", "as_of": "2026-12-11"}, "viewer")
            digit_form = civic_address.interpret(
                conn, {"utterance": "鱼仔巷10032号", "as_of": "2026-12-11"}, "viewer")
            normal_32 = civic_address.interpret(
                conn, {"utterance": "鱼仔巷三十二号", "as_of": "2026-12-11"}, "viewer")
        finally:
            conn.close()
        self.assertEqual(wrong_form["status"], "resolved", wrong_form)
        self.assertEqual(wrong_form["address"], "北埠 鲤鱼巷10032号")
        self.assertEqual(digit_form["address"], "北埠 鲤鱼巷10032号")
        self.assertEqual(normal_32["address"], "北埠 鲤鱼巷32号")


class CliRecoveryTests(unittest.TestCase):
    def test_cli_run_query_recover_subprocess(self):
        directory = make_tmpdir()
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        db = str(Path(directory) / "cli.sqlite3")
        report = str(Path(directory) / "cli.json")
        env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}

        run = subprocess.run(
            [sys.executable, "-m", "trial", "run", "--database", db,
             "--report", report, "--no-recover"],
            cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(run.returncode, 0, msg=run.stderr + run.stdout)
        summary = json.loads(run.stdout)
        self.assertTrue(summary["ok"], summary["checks_failed"])

        query_11 = subprocess.run(
            [sys.executable, "-m", "trial", "query", "--database", db, "--changhao", "11"],
            cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(query_11.returncode, 0, msg=query_11.stderr)
        r11 = json.loads(query_11.stdout)
        self.assertEqual(r11["audit"]["assignment"], "B")
        self.assertEqual(
            next(i for i in r11["items"] if i["order_ref"] == "slip-t17" and i["route"] == "A")
            ["resolved_address"], cases.ADDRESS_CORRECTION["old"]["address"])

        recover = subprocess.run(
            [sys.executable, "-m", "trial", "recover", "--database", db],
            cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(recover.returncode, 0, msg=recover.stderr)
        self.assertEqual(json.loads(recover.stdout)["recovered"], 10)

        receipts = subprocess.run(
            [sys.executable, "-m", "trial", "receipts", "--database", db,
             "--status", "failed"],
            cwd=REPO_ROOT, env=env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(json.loads(receipts.stdout), [])


class CommandTableTests(unittest.TestCase):
    def test_trial_commands_via_dispatch_and_role(self):
        directory = make_tmpdir()
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        db = str(Path(directory) / "service.sqlite3")

        opened = dispatch.invoke("trial-open", {}, "operator", path=db)
        self.assertEqual(opened["changhao"], 1)
        self.assertEqual(opened["audit"]["assignment"], "B")

        fetched = dispatch.invoke("trial-query", {"changhao": 1}, "operator", path=db)
        self.assertEqual(fetched["session_ref"], opened["session_ref"])
        self.assertEqual(fetched["routes"]["A"]["wrong_count"], 1)

        with self.assertRaises(BusinessError) as failure:
            dispatch.invoke("trial-open", {}, "viewer", path=db)
        self.assertEqual(failure.exception.status, 403)

        with self.assertRaises(BusinessError) as missing:
            dispatch.invoke("trial-query", {"changhao": 99}, "operator", path=db)
        self.assertEqual(missing.exception.status, 404)


if __name__ == "__main__":
    unittest.main()
