"""Explicit one-value caret fixture; portable receipt verification is read-only.

REG_SZ "-1" is a prospective empirical fixture, not a documented storage
contract or an assertion about the writer of the historical 530-ms value.
Only the existing HKCU key is opened. No key creation/deletion or broadcast.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import time
import traceback

KEY = r"Control Panel\Desktop"
VALUE = "CursorBlinkRate"
INFINITE = 0xffffffff
MAX_BYTES = 256
TARGET = {"present": True, "type": 1, "data_hex": "2d0031000000"}
POLICIES = ("runtime-only", "persisted-and-runtime")
SCHEMA = "p7-caret-environment-owner-v1"


def require(value, message):
    if not value:
        raise AssertionError(message)


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def validate_value(value):
    require(isinstance(value, dict) and type(value.get("present")) is bool, "raw value presence")
    if value["present"]:
        require(set(value) == {"present", "type", "data_hex"}, "raw value shape")
        require(type(value["type"]) is int and 0 <= value["type"] <= 0xffffffff
                and value["type"] != 6, "raw registry type; no symbolic link")
        raw = bytes.fromhex(value["data_hex"])
        require(raw.hex() == value["data_hex"] and len(raw) <= MAX_BYTES, "raw value byte bound/canonical hex")
    else:
        require(value == {"present": False}, "absent value has no invented type/data")
    return value



def validate_restorable_value(value):
    """Admission only; never rewrite, append or normalize stored bytes."""
    validate_value(value)
    if not value["present"]:
        return value
    require(value["type"] <= 11, "unsupported registry type before mutation")
    raw = bytes.fromhex(value["data_hex"])
    if value["type"] in (1, 2, 7):
        terminator = b"\0\0\0\0" if value["type"] == 7 else b"\0\0"
        require(len(raw) % 2 == 0 and raw.endswith(terminator),
                "unterminated registry string is not admitted for exact API restoration")
    return value


def validate_runner_proof(proof, allow_initial=False):
    """Structural proof; the controller also replays the retained desktop log."""
    if allow_initial and proof == {"state": "NO_LAUNCH_ATTEMPTED"}:
        return proof
    require(set(proof) == {"state", "launch_attempted", "joined", "runner_identity",
            "runner_dead", "runner_return_code", "desktop", "desktop_cleanup",
            "outer_forced_runner_exit"} and proof["state"] == "DRAINED",
            "actual launched runner proof shape")
    require(proof["launch_attempted"] is True and proof["joined"] is True
            and type(proof["outer_forced_runner_exit"]) is bool, "actual joined runner")
    identity = proof["runner_identity"]
    require(set(identity) == {"pid", "creation_filetime"}
            and all(type(value) is int and value > 0 for value in identity.values()),
            "actual held-handle PID/creation identity")
    code = proof["runner_return_code"]
    require(type(code) is int and 0 <= code <= 0xffffffff
            and proof["runner_dead"] == {"identity": identity, "wait": "WAIT_OBJECT_0", "exit_code": code},
            "actual held-handle normal/exited wait result")
    desktop = proof["desktop"]
    require(set(desktop) == {"bytes", "sha256"} and type(desktop["bytes"]) is int
            and 0 < desktop["bytes"] <= 1024 * 1024
            and type(desktop["sha256"]) is str and len(desktop["sha256"]) == 64
            and all(c in "0123456789abcdef" for c in desktop["sha256"]), "retained cleanup log identity")
    rows = proof["desktop_cleanup"]
    prefix = "JPEGsnoopNativeUi_" + str(identity["pid"]) + "_"
    require(type(rows) is dict and type(rows.get("created")) is str
            and rows["created"].startswith(prefix), "owned desktop name")
    tick = rows["created"][len(prefix):]
    require(tick.isascii() and tick.isdecimal() and tick == str(int(tick)) and int(tick) < 2 ** 64,
            "owned desktop creation tick")
    require(rows["input_active"] == rows["created"]
            and rows["owned_cleanup_processes_remaining"] == rows["owned_cleanup_error"] == "0"
            and rows["owned_cleanup_terminated"] in ("0", "1")
            and rows["input_restored"] == rows["input_before"] and rows["cleanup_error"] == "0",
            "actual zero-descendant desktop restoration")
    return proof


def validate_snapshot(value):
    require(set(value) == {"value", "runtime"}, "caret snapshot shape")
    validate_value(value["value"])
    require(type(value["runtime"]) is int and 0 < value["runtime"] <= INFINITE, "actual nonzero runtime interval")
    return value


class Win32:
    def __init__(self):
        require(os.name == "nt" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
                "caret changes require the declared disposable Windows runner")
        import ctypes as C
        from ctypes import wintypes as W
        self.C, self.W = C, W
        require(C.sizeof(C.c_void_p) == 8, "native 64-bit controller")
        self.advapi = C.WinDLL("advapi32", use_last_error=True)
        self.user = C.WinDLL("user32", use_last_error=True)
        def api(library, name, result, *arguments):
            function = getattr(library, name)
            function.restype, function.argtypes = result, arguments
            return function
        self.open_key = api(self.advapi, "RegOpenKeyExW", W.LONG,
                            W.HKEY, W.LPCWSTR, W.DWORD, W.DWORD, C.POINTER(W.HKEY))
        self.close_key = api(self.advapi, "RegCloseKey", W.LONG, W.HKEY)
        self.query = api(self.advapi, "RegQueryValueExW", W.LONG,
                         W.HKEY, W.LPCWSTR, W.LPVOID, C.POINTER(W.DWORD), W.LPVOID, C.POINTER(W.DWORD))
        self.set_value = api(self.advapi, "RegSetValueExW", W.LONG,
                             W.HKEY, W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID, W.DWORD)
        self.delete_value = api(self.advapi, "RegDeleteValueW", W.LONG, W.HKEY, W.LPCWSTR)
        self.get_blink = api(self.user, "GetCaretBlinkTime", W.UINT)
        self.set_blink = api(self.user, "SetCaretBlinkTime", W.BOOL, W.UINT)
        self.hive = W.HKEY(C.c_void_p(-2147483647).value)

    def handle(self, write=False):
        C, W = self.C, self.W
        handle = W.HKEY()
        # Open an existing native-view key; OPEN_LINK does not follow a final
        # registry symbolic link. A link value is rejected before any mutation.
        code = self.open_key(self.hive, KEY, 8, 0x100 | 1 | (2 if write else 0), C.byref(handle))
        require(code == 0 and handle.value, ("existing caret key open", code))
        try:
            kind, size = W.DWORD(), W.DWORD()
            code = self.query(handle, "SymbolicLinkValue", None, C.byref(kind), None, C.byref(size))
            require(code == 2, "caret key is a registry link or has an unexpected link value")
        except BaseException:
            self.close_key(handle)
            raise
        return handle

    def read_value(self):
        C, W = self.C, self.W
        handle = self.handle()
        try:
            kind, size = W.DWORD(), W.DWORD()
            code = self.query(handle, VALUE, None, C.byref(kind), None, C.byref(size))
            if code == 2:
                return {"present": False}
            require(code == 0 and size.value <= MAX_BYTES and kind.value != 6, ("raw caret query", code))
            first = kind.value, size.value
            buffer = C.create_string_buffer(max(1, size.value))
            code = self.query(handle, VALUE, None, C.byref(kind), buffer, C.byref(size))
            require(code == 0 and first == (kind.value, size.value), "caret value changed during exact raw read")
            return validate_value({"present": True, "type": kind.value,
                                   "data_hex": buffer.raw[:size.value].hex()})
        finally:
            require(self.close_key(handle) == 0, "caret key close")

    def write_value(self, value):
        validate_value(value)
        C = self.C
        handle = self.handle(write=True)
        try:
            if value["present"]:
                raw = bytes.fromhex(value["data_hex"])
                buffer = C.create_string_buffer(raw, max(1, len(raw)))
                code = self.set_value(handle, VALUE, 0, value["type"], buffer, len(raw))
                require(code == 0, ("exact caret value write", code))
            else:
                code = self.delete_value(handle, VALUE)
                require(code in (0, 2), ("restore original value absence", code))
        finally:
            require(self.close_key(handle) == 0, "caret key close")
        require(self.read_value() == value, "exact raw caret value readback")

    def runtime(self):
        value = int(self.get_blink())
        require(value != 0, ("GetCaretBlinkTime failed", self.C.get_last_error()))
        return value

    def set_runtime(self, value):
        require(type(value) is int and 0 < value <= INFINITE, "runtime interval bound")
        succeeded = bool(self.set_blink(value))
        return {"requested": value, "set_succeeded": succeeded,
                "last_error_on_failure": None if succeeded else self.C.get_last_error(),
                "readback": int(self.get_blink())}

    def snapshot(self):
        return validate_snapshot({"value": self.read_value(), "runtime": self.runtime()})


class CaretEnvironmentOwner:
    """Restore one exact value and runtime only after the supplied drain proof.

    The owner object must expose safe, sid and proof() from its actual held
    runner handle and desktop cleanup record. It is never inferred from exit
    text or from the inner observer's own caret restoration.
    """
    def __init__(self, directory, policy, gate, context):
        require(policy in POLICIES and gate.safe, "caret owner starts quiescent")
        self.directory, self.policy, self.gate = Path(directory), policy, gate
        self.directory.mkdir(exist_ok=False)
        self.api = Win32()
        self.before = self.api.snapshot()
        self.report = {"schema": SCHEMA, "status": "RUNNING", "policy": policy,
            "context": context, "owner_pid": os.getpid(), "sid": gate.sid,
            "key": KEY, "value_name": VALUE, "max_bytes": MAX_BYTES,
            "scope": "one existing HKCU value and runtime interval only",
            "baseline": self.before, "apply": None, "boundaries": [], "cleanup": None,
            "registry_storage_contract": "EMPIRICAL_PROPOSAL_NOT_DOCUMENTED"}
        with (self.directory / "before.json").open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(self.before, stream, ensure_ascii=True, indent=2)
            stream.write("\n")
        self.flush()
        try:
            validate_restorable_value(self.before["value"])
            self.report["baseline_admitted"] = True
        except BaseException:
            self.report["baseline_admitted"] = False
            self.report["status"] = "UNSUPPORTED_BASELINE"
            self.report["admission_error"] = traceback.format_exc()
            raise
        finally:
            self.flush()

    def flush(self):
        save(self.directory / "owner.json", self.report)

    def __enter__(self):
        return self

    def apply(self):
        require(self.gate.safe and self.report["apply"] is None, "one prelaunch caret application")
        entry = self.report["apply"] = {"before": self.api.snapshot(), "persistent_write": False,
                                       "runtime_set": None, "after": None}
        self.flush()
        require(entry["before"] == self.before, "host caret environment changed before application")
        try:
            if self.policy == "persisted-and-runtime":
                entry["persistent_write"] = True
                self.flush()
                self.api.write_value(TARGET)
            entry["runtime_set"] = self.api.set_runtime(INFINITE)
            entry["after"] = self.api.snapshot()
            self.flush()
            require(entry["runtime_set"]["set_succeeded"]
                    and entry["runtime_set"]["readback"] == INFINITE
                    and entry["after"]["runtime"] == INFINITE, "prelaunch actual runtime INFINITE")
            if self.policy == "persisted-and-runtime":
                require(entry["after"]["value"] == TARGET, "prelaunch exact persistent target")
            return entry
        finally:
            self.flush()

    def boundary(self, name):
        require(name in ("before-phase", "after-phase") and self.gate.safe, "caret boundary requires quiescence")
        require(name not in [row["name"] for row in self.report["boundaries"]], "one receipt per boundary")
        row = {"name": name, "snapshot": self.api.snapshot(), "proof": self.gate.proof()}
        self.report["boundaries"].append(row)
        self.flush()
        return row

    def __exit__(self, kind, value, tb):
        if kind is not None:
            self.report["operation_error"] = "".join(traceback.format_exception(kind, value, tb))
        # Persist a blocked receipt before even asking the supplied proof
        # callback. A failed proof can never escape without a cleanup record.
        cleanup = self.report["cleanup"] = {"quiescent": False, "proof": None,
            "proof_verified": False, "runtime_set": None, "raw_restore_written": False,
            "raw_before_restore": None, "before": None, "after": None,
            "restored": False, "errors": []}
        self.flush()
        try:
            require(self.gate.safe, "caret restore blocked: actual owned runner drain is unproved")
            cleanup["proof"] = self.gate.proof()
            validate_runner_proof(cleanup["proof"], allow_initial=True)
            cleanup["proof_verified"] = cleanup["quiescent"] = True
            self.flush()
            try:
                cleanup["before"] = self.api.snapshot()
            except BaseException:
                cleanup["errors"].append({"step": "before_snapshot", "error": traceback.format_exc()})
            # Both independent restorations are attempted once after proof.
            # Runtime failure does not prevent restoration of our raw value.
            try:
                cleanup["runtime_set"] = self.api.set_runtime(self.before["runtime"])
                require(cleanup["runtime_set"]["set_succeeded"]
                        and cleanup["runtime_set"]["readback"] == self.before["runtime"], "host runtime restore")
            except BaseException:
                cleanup["errors"].append({"step": "runtime_restore", "error": traceback.format_exc()})
            self.flush()
            need_raw_restore = True
            try:
                cleanup["raw_before_restore"] = self.api.read_value()
                need_raw_restore = cleanup["raw_before_restore"] != self.before["value"]
            except BaseException:
                cleanup["errors"].append({"step": "raw_before_restore", "error": traceback.format_exc()})
            if need_raw_restore:
                cleanup["raw_restore_written"] = True
                self.flush()
                try:
                    self.api.write_value(self.before["value"])
                except BaseException:
                    cleanup["errors"].append({"step": "raw_restore", "error": traceback.format_exc()})
            try:
                cleanup["after"] = self.api.snapshot()
                require(cleanup["after"] == self.before, "literal host caret snapshot was not restored")
            except BaseException:
                cleanup["errors"].append({"step": "after_snapshot", "error": traceback.format_exc()})
            require(not cleanup["errors"], "caret cleanup has recorded failures")
            cleanup["restored"] = True
            self.report["status"] = "RESTORED" if kind is None else "FAILED_OPERATION_RESTORED"
        except BaseException:
            self.report["status"] = "CLEANUP_FAILED"
            cleanup["error"] = traceback.format_exc()
            raise
        finally:
            self.flush()
        return False


def verify_receipt(directory, policy, context, runner_proof):
    """Portable verification; no Win32 getter/setter or registry access."""
    directory = Path(directory)
    report = json.loads((directory / "owner.json").read_bytes())
    before = json.loads((directory / "before.json").read_bytes())
    validate_snapshot(before)
    validate_restorable_value(before["value"])
    validate_runner_proof(runner_proof)
    require(report["baseline_admitted"] is True and "admission_error" not in report, "supported exact baseline")
    require(report["schema"] == SCHEMA and report["policy"] == policy and report["context"] == context,
            "caret owner identity")
    require(report["key"] == KEY and report["value_name"] == VALUE and report["max_bytes"] == MAX_BYTES,
            "one-value caret scope")
    require(report["baseline"] == before and report["owner_pid"] > 0 and report["sid"].startswith("S-1-"),
            "caret owner baseline identity")
    applied = report["apply"]
    require(applied["before"] == before and applied["persistent_write"] == (policy == "persisted-and-runtime"),
            "declared prelaunch treatment")
    setting = applied["runtime_set"]
    require(setting == {"requested": INFINITE, "set_succeeded": True,
                        "last_error_on_failure": None, "readback": INFINITE}, "actual initial runtime setter")
    validate_snapshot(applied["after"])
    require(applied["after"]["runtime"] == INFINITE, "initial runtime readback")
    if policy == "persisted-and-runtime":
        require(applied["after"]["value"] == TARGET, "initial persistent treatment readback")
    boundaries = report["boundaries"]
    require([row["name"] for row in boundaries] == ["before-phase", "after-phase"], "complete phase boundaries")
    for row in boundaries:
        validate_snapshot(row["snapshot"])
    require(boundaries[0]["proof"] == {"state": "NO_LAUNCH_ATTEMPTED"}, "before-launch ownership")
    require(boundaries[1]["proof"] == runner_proof, "after-phase actual ownership proof")
    require(boundaries[0]["snapshot"] == applied["after"], "caret changed before phase launch")
    if policy == "persisted-and-runtime":
        require(all(row["snapshot"]["value"] == TARGET and row["snapshot"]["runtime"] == INFINITE
                    for row in boundaries), "persistent treatment did not hold across the complete phase")
    cleanup = report["cleanup"]
    require(cleanup["quiescent"] is True and cleanup["proof_verified"] is True and cleanup["proof"] == runner_proof
            and cleanup["restored"] is True and cleanup["errors"] == [] and "error" not in cleanup, "proven quiescent caret cleanup")
    require(cleanup["before"] == boundaries[1]["snapshot"] and cleanup["after"] == before, "literal restored host snapshot")
    require(cleanup["runtime_set"] == {"requested": before["runtime"], "set_succeeded": True,
                                      "last_error_on_failure": None, "readback": before["runtime"]},
            "actual host runtime restoration")
    validate_value(cleanup["raw_before_restore"])
    require(type(cleanup["raw_restore_written"]) is bool
            and cleanup["raw_restore_written"] == (cleanup["raw_before_restore"] != before["value"])
            and report["status"] in ("RESTORED", "FAILED_OPERATION_RESTORED"), "cleanup outcome")
    if policy == "persisted-and-runtime":
        require(report["status"] == "RESTORED" and "operation_error" not in report,
                "persistent phase cannot qualify an operation failure")
    elif report["status"] == "RESTORED":
        require("operation_error" not in report, "restored status cannot hide an operation error")
    else:
        require(type(report.get("operation_error")) is str and report["operation_error"],
                "failed-operation receipt retains its reason")
    require(report["registry_storage_contract"] == "EMPIRICAL_PROPOSAL_NOT_DOCUMENTED", "no storage-contract claim")
    return report
