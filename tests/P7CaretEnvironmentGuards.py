#!/usr/bin/env python3
"""Synthetic failure-path checks for the actual P7 caret owner and verifier.

Only the owner's Win32 constructor is replaced with an in-memory backend.
The real Win32.snapshot, admission, owner lifecycle and portable verifier run.
No Windows registry, GUI, process, compiler or product is accessed. Synthetic
DRAINED data exercises structural guards; it is not actual process evidence.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import traceback
from unittest.mock import patch

import P7CaretEnvironment as subject

OWNER_SHA256 = "49a6dc9567da06d00ebe9b14a8a2699bcb601d4776d8e6da66f28179bd09dc9f"
RUNTIME = 530
REAL_SNAPSHOT = subject.Win32.snapshot
CONTEXT = {"scope": "SYNTHETIC_PORTABLE_CARET_OWNER_GUARDS"}
BASELINE = {"present": True, "type": 1,
            "data_hex": ("000530" + "\0").encode("utf-16le").hex()}
CANONICAL = {"present": True, "type": 1,
             "data_hex": ("530" + "\0").encode("utf-16le").hex()}


def identity(path):
    raw = Path(path).read_bytes()
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def rejected(function, message):
    try:
        function()
    except AssertionError as error:
        assert message in str(error), (message, str(error))
        return
    raise AssertionError(("required rejection missing", message))


class FakeWin32:
    """Explicit synthetic state, including a possible setter side effect."""
    def __init__(self, value):
        self.value = copy.deepcopy(value)
        self.interval = RUNTIME
        self.calls = []
        self.cleanup = False
        self.runtime_failure = None
        self.raw_failure = False
        self.missing_key = False

    def read_value(self):
        self.calls.append({"operation": "read_value"})
        if self.missing_key:
            raise AssertionError("synthetic existing caret key open failed")
        return copy.deepcopy(self.value)

    def runtime(self):
        self.calls.append({"operation": "runtime"})
        return self.interval

    def snapshot(self):
        # Execute the real snapshot's validation, not a copied implementation.
        return REAL_SNAPSHOT(self)

    def write_value(self, value):
        subject.validate_value(value)
        self.calls.append({"operation": "write_value", "value": copy.deepcopy(value)})
        if self.cleanup and self.raw_failure:
            raise OSError("synthetic raw_restore failure")
        self.value = copy.deepcopy(value)

    def set_runtime(self, value):
        self.calls.append({"operation": "set_runtime", "value": value})
        if self.cleanup:
            # Deliberately overwrite the noncanonical baseline representation:
            # exact raw restoration is independently necessary after this call.
            self.value = copy.deepcopy(CANONICAL)
            if self.runtime_failure == "exception":
                raise OSError("synthetic runtime_restore exception")
            if self.runtime_failure == "false":
                return {"requested": value, "set_succeeded": False,
                        "last_error_on_failure": 5, "readback": self.interval}
        self.interval = value
        return {"requested": value, "set_succeeded": True,
                "last_error_on_failure": None, "readback": value}


class FakeGate:
    def __init__(self):
        self.safe = True
        self.sid = "S-1-5-21-100-200-300-400"
        self.current = {"state": "NO_LAUNCH_ATTEMPTED"}
        self.throw = False
        self.calls = 0

    def proof(self):
        self.calls += 1
        if self.throw:
            raise RuntimeError("synthetic proof callback failure")
        return copy.deepcopy(self.current)

    def complete(self):
        identity = {"pid": 12345, "creation_filetime": 987654321}
        desktop_name = "JPEGsnoopNativeUi_12345_123456"
        raw = b"SYNTHETIC cleanup proof; no runner was launched\n"
        self.current = {
            "state": "DRAINED", "launch_attempted": True, "joined": True,
            "runner_identity": identity,
            "runner_dead": {"identity": identity, "wait": "WAIT_OBJECT_0", "exit_code": 0},
            "runner_return_code": 0,
            "desktop": {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
            "desktop_cleanup": {
                "created": desktop_name, "input_active": desktop_name,
                "owned_cleanup_processes_remaining": "0", "owned_cleanup_error": "0",
                "owned_cleanup_terminated": "0", "input_before": "Default",
                "input_restored": "Default", "cleanup_error": "0"},
            "outer_forced_runner_exit": False}
        self.safe = True


def verify(folder, policy, proof):
    # A verifier regression must fail here, not touch the host platform.
    with patch.object(subject, "Win32", side_effect=AssertionError("verifier accessed Win32")):
        return subject.verify_receipt(folder, policy, CONTEXT, proof)


def drive(folder, policy="persisted-and-runtime", value=BASELINE, failure=None):
    api, gate = FakeWin32(value), FakeGate()
    caught, cutoff, proof = None, None, None
    with patch.object(subject, "Win32", return_value=api) as constructor:
        try:
            with subject.CaretEnvironmentOwner(folder, policy, gate, CONTEXT) as owned:
                owned.apply()
                owned.boundary("before-phase")
                gate.complete()
                owned.boundary("after-phase")
                proof = gate.proof()
                cutoff = len(api.calls)
                api.cleanup = True
                if failure == "runtime-false":
                    api.runtime_failure = "false"
                elif failure == "runtime-exception":
                    api.runtime_failure = "exception"
                elif failure == "runtime-and-raw":
                    api.runtime_failure, api.raw_failure = "false", True
                elif failure == "raw":
                    api.raw_failure = True
                elif failure == "unsafe":
                    gate.safe = False
                elif failure == "proof-throw":
                    gate.throw = True
                elif failure == "proof-invalid":
                    gate.current["runner_dead"]["wait"] = "WAIT_TIMEOUT"
                elif failure == "operation":
                    raise RuntimeError("synthetic phase operation failure")
                else:
                    assert failure is None
        except Exception as error:
            caught = error
        assert constructor.call_count == 1
    assert cutoff is not None and proof is not None
    return {"folder": folder, "api": api, "gate": gate, "caught": caught,
            "tail": api.calls[cutoff:], "proof": proof, "report": read(folder / "owner.json"),
            "before": read(folder / "before.json"), "policy": policy}


def writes(calls, operation):
    return [row for row in calls if row["operation"] == operation]


def successful(folder, policy, value=BASELINE):
    result = drive(folder, policy, value)
    assert result["caught"] is None
    report, api = result["report"], result["api"]
    assert report["status"] == "RESTORED" and report["cleanup"]["errors"] == []
    assert report["baseline_admitted"] is True
    assert api.value == value and api.interval == RUNTIME
    assert report["cleanup"]["after"] == result["before"]
    assert writes(result["tail"], "set_runtime") == [{"operation": "set_runtime", "value": RUNTIME}]
    assert writes(result["tail"], "write_value") == [{"operation": "write_value", "value": value}]
    assert verify(folder, policy, result["proof"]) == report
    return result


def cleanup_failure(folder, failure):
    result = drive(folder, failure=failure)
    assert isinstance(result["caught"], AssertionError)
    assert "caret cleanup has recorded failures" in str(result["caught"])
    report, cleanup = result["report"], result["report"]["cleanup"]
    assert report["status"] == "CLEANUP_FAILED" and cleanup["restored"] is False
    assert cleanup["proof_verified"] is True and cleanup["quiescent"] is True
    assert writes(result["tail"], "set_runtime") == [{"operation": "set_runtime", "value": RUNTIME}]
    assert writes(result["tail"], "write_value") == [{"operation": "write_value", "value": BASELINE}]
    steps = [row["step"] for row in cleanup["errors"]]
    assert len(steps) == len(set(steps))
    if failure in ("runtime-false", "runtime-exception", "runtime-and-raw"):
        assert "runtime_restore" in steps
    if failure in ("raw", "runtime-and-raw"):
        assert "raw_restore" in steps
        assert any("synthetic raw_restore failure" in row["error"] for row in cleanup["errors"])
    else:
        assert result["api"].value == BASELINE
    if failure == "runtime-and-raw":
        assert {"runtime_restore", "raw_restore"} <= set(steps)
    assert "error" in cleanup and all(row["error"] for row in cleanup["errors"])
    rejected(lambda: verify(folder, result["policy"], result["proof"]), "proven quiescent caret cleanup")


def unsafe_cleanup(folder, failure):
    result = drive(folder, failure=failure)
    assert result["caught"] is not None
    assert result["tail"] == [], "unproved drain must not call any cleanup getter or setter"
    cleanup = result["report"]["cleanup"]
    assert result["report"]["status"] == "CLEANUP_FAILED"
    assert cleanup["quiescent"] is False and cleanup["proof_verified"] is False
    assert cleanup["runtime_set"] is None and cleanup["raw_restore_written"] is False
    assert cleanup["restored"] is False and cleanup["before"] is None and cleanup["after"] is None
    assert "error" in cleanup
    marker = {"unsafe": "actual owned runner drain is unproved",
              "proof-throw": "synthetic proof callback failure",
              "proof-invalid": "actual held-handle normal/exited wait result"}[failure]
    assert marker in cleanup["error"]


def operation_failure(folder):
    result = drive(folder, failure="operation")
    assert isinstance(result["caught"], RuntimeError)
    assert str(result["caught"]) == "synthetic phase operation failure"
    report = result["report"]
    assert report["status"] == "FAILED_OPERATION_RESTORED"
    assert report["cleanup"]["restored"] is True and report["cleanup"]["errors"] == []
    assert "synthetic phase operation failure" in report["operation_error"]
    assert result["api"].value == BASELINE and result["api"].interval == RUNTIME
    rejected(lambda: verify(folder, result["policy"], result["proof"]),
             "persistent phase cannot qualify an operation failure")


def changed_before_apply(folder):
    api, gate = FakeWin32(BASELINE), FakeGate()
    with patch.object(subject, "Win32", return_value=api):
        owned = subject.CaretEnvironmentOwner(folder, "persisted-and-runtime", gate, CONTEXT)
        api.interval = RUNTIME + 1
        rejected(owned.apply, "host caret environment changed before application")
    assert not writes(api.calls, "set_runtime") and not writes(api.calls, "write_value")
    report = read(folder / "owner.json")
    assert report["apply"]["before"]["runtime"] == RUNTIME + 1
    assert report["baseline"]["runtime"] == RUNTIME
    # There was no real resource or state mutation; TemporaryDirectory removes
    # this deliberately incomplete synthetic entry receipt after the checks.


def admission_failure(folder, value, marker, retained):
    api, gate = FakeWin32(value), FakeGate()
    with patch.object(subject, "Win32", return_value=api):
        rejected(lambda: subject.CaretEnvironmentOwner(folder, "persisted-and-runtime", gate, CONTEXT), marker)
    assert not writes(api.calls, "set_runtime") and not writes(api.calls, "write_value")
    if retained:
        report = read(folder / "owner.json")
        assert report["status"] == "UNSUPPORTED_BASELINE" and report["baseline_admitted"] is False
        assert report["baseline"] == read(folder / "before.json") == {"value": value, "runtime": RUNTIME}
        assert report["apply"] is None and marker in report["admission_error"]


def missing_key(folder):
    api, gate = FakeWin32(BASELINE), FakeGate()
    api.missing_key = True
    with patch.object(subject, "Win32", return_value=api):
        rejected(lambda: subject.CaretEnvironmentOwner(folder, "persisted-and-runtime", gate, CONTEXT),
                 "synthetic existing caret key open failed")
    assert not writes(api.calls, "set_runtime") and not writes(api.calls, "write_value")


def forged_receipt(folder, original, proof, mutate, message):
    folder.mkdir()
    write(folder / "before.json", original["before"])
    report = copy.deepcopy(original["report"])
    mutate(report)
    write(folder / "owner.json", report)
    rejected(lambda: verify(folder, "persisted-and-runtime", proof), message)


def run(report_path):
    source_paths = {"owner": Path(subject.__file__).resolve(), "guards": Path(__file__).resolve()}
    before = {name: identity(path) for name, path in source_paths.items()}
    assert before["owner"]["sha256"] == OWNER_SHA256, "unreviewed owner bytes"
    assert subject.KEY == r"Control Panel\Desktop" and subject.VALUE == "CursorBlinkRate", \
        "reviewed single persistent caret target"
    checks = []

    def check(name, function):
        try:
            value = function()
            checks.append({"case": name, "status": "PASS"})
            return value
        except Exception:
            checks.append({"case": name, "status": "FAIL", "traceback": traceback.format_exc()})

    with tempfile.TemporaryDirectory(prefix="synthetic-caret-owner-") as temporary:
        root = Path(temporary)
        check("runtime-only-exact-roundtrip", lambda: successful(root / "r", "runtime-only"))
        good = check("persisted-exact-roundtrip", lambda: successful(root / "p", "persisted-and-runtime"))
        check("absent-value-exact-delete-restoration",
              lambda: successful(root / "absent", "persisted-and-runtime", {"present": False}))
        check("opaque-binary-exact-restoration", lambda: successful(root / "binary", "persisted-and-runtime",
              {"present": True, "type": 3, "data_hex": "00ff007f"}))
        for failure in ("runtime-false", "runtime-exception", "runtime-and-raw", "raw"):
            check("cleanup-" + failure, lambda failure=failure: cleanup_failure(root / failure, failure))
        for failure in ("unsafe", "proof-throw", "proof-invalid"):
            check("no-cleanup-api-" + failure, lambda failure=failure: unsafe_cleanup(root / failure, failure))
        check("persistent-operation-failure-not-accepted", lambda: operation_failure(root / "operation"))
        check("actual-before-state-mismatch", lambda: changed_before_apply(root / "changed-before"))
        for name, mutate, message in (
            ("before", lambda row: row["apply"]["before"].update(runtime=RUNTIME + 1),
             "declared prelaunch treatment"),
            ("persistent-value", lambda row: row["apply"]["after"].update(value=copy.deepcopy(BASELINE)),
             "initial persistent treatment readback"),
            ("runtime-setter", lambda row: row["apply"]["runtime_set"].update(readback=RUNTIME),
             "actual initial runtime setter"),
            ("runtime-after", lambda row: row["apply"]["after"].update(runtime=RUNTIME),
             "initial runtime readback"),
            ("restore-flag-type", lambda row: row["cleanup"].update(raw_restore_written=1),
             "cleanup outcome"),
        ):
            check("reject-forged-" + name, lambda name=name, mutate=mutate, message=message:
                  forged_receipt(root / ("forged-" + name), good, good["proof"], mutate, message))
        cases = (
            ("unknown-type", {"present": True, "type": 12, "data_hex": "00"},
             "unsupported registry type before mutation", True),
            ("unterminated-reg-sz", {"present": True, "type": 1, "data_hex": "3500"},
             "unterminated registry string", True),
            ("unterminated-expand-sz", {"present": True, "type": 2, "data_hex": "2500"},
             "unterminated registry string", True),
            ("unterminated-multi-sz", {"present": True, "type": 7, "data_hex": "35000000"},
             "unterminated registry string", True),
            ("odd-string-bytes", {"present": True, "type": 1, "data_hex": "000000"},
             "unterminated registry string", True),
            ("too-large-raw", {"present": True, "type": 3, "data_hex": "00" * 257},
             "raw value byte bound/canonical hex", False),
            ("noncanonical-hex", {"present": True, "type": 3, "data_hex": "AA"},
             "raw value byte bound/canonical hex", False),
            ("invented-absent-data", {"present": False, "type": 1, "data_hex": ""},
             "absent value has no invented type/data", False),
        )
        for name, value, marker, retained in cases:
            check("baseline-" + name, lambda name=name, value=value, marker=marker, retained=retained:
                  admission_failure(root / name, value, marker, retained))
        check("missing-existing-key-no-mutation", lambda: missing_key(root / "missing-key"))
    after = {name: identity(path) for name, path in source_paths.items()}
    assert after == before, "guard execution changed source bytes"
    assert len(checks) == 27 and len({row["case"] for row in checks}) == 27
    result = {"schema": 1,
              "status": "PASS_SYNTHETIC_CARET_OWNER_GUARDS" if all(row["status"] == "PASS" for row in checks) else "FAIL",
              "scope": "Actual owner/portable verifier with an explicitly synthetic in-memory Win32 backend",
              "release_qualification": False, "source_before": before, "source_after": after,
              "count": len(checks), "checks": checks, "windows_api_calls": 0,
              "registry_accesses": 0, "gui_executions": 0, "product_executions": 0,
              "compiler_executions": 0, "runner_launches": 0,
              "proof_scope": "Synthetic schema guards only; no actual process drain or Windows qualification"}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps(result))
    assert result["status"] == "PASS_SYNTHETIC_CARET_OWNER_GUARDS"
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    run(parser.parse_args().report.resolve())
