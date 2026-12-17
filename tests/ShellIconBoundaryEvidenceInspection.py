#!/usr/bin/env python3
"""Read pinned Shell diagnostic artifacts only; never execute products or replay.

Whole ZIP bytes/SHA and the complete safe central inventory are verified.
Only the fixed selected JSON/log members are streamed and CRC/hash checked.
Unstreamed images, BGRX, RGB, executables and archives have no new CRC claim.
"""
import ast
import binascii
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import signal
import stat
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "matedwq/JPEGSnoop"
SOURCE = "b9cd2d337f6834ee56255e5386bdd645b9597b70"
SOURCE_TREE = "5a88719fb85a7e8fa209bf6a17f92b4c6ae0b9fc"
SOURCE_FILES = 883
RUN = 49935928065
PRODUCER_BRANCH = "P7_Shell_Icon_Boundary_Continuation"
PRODUCER_WORKFLOW = ".github/workflows/shell-icon-boundary-diagnostic.yml"
BRANCH = "P7_Shell_Icon_Boundary_Evidence_Inspection"
NEW_FILES = (".github/workflows/shell-icon-boundary-evidence-inspection.yml",
             "tests/ShellIconBoundaryEvidenceInspection.py")
PINS = {
    "native": {"job": 153911267962, "job_name": "fixed_x64_observation", "conclusion": "success",
        "artifact": 17061758608, "artifact_name": "shell-icon-boundary-x64", "zip_bytes": 13386569,
        "zip_sha256": "54a6dfbe3aaf46250668091875ef42e1371f03b43074d951e3d47b91ebe4579d"},
    "linux": {"job": 153915100996, "job_name": "independent_replay", "conclusion": "success",
        "artifact": 17062419707, "artifact_name": "shell-icon-boundary-linux-replay", "zip_bytes": 216952,
        "zip_sha256": "82cadbeae9cdd4e6b75939b77d07ebd3400dc3ffb0257bcd606b4e43faa9fb42"},
}
ORDER = (("A1", "A"), ("B1", "B"), ("B2", "B"), ("A2", "A"))
STATES = ("frame-before", "open-1-initial", "open-2-initial", "open-2-after-diagnostic", "frame-after")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "_shell_icon_evidence_inspection"
API_LIMIT = 4 * 1024**2
JSON_LIMIT = 64 * 1024**2
SELECTED_LIMIT = 64 * 1024**2
ZIP_LIMIT = 640 * 1024**2
ENTRY_LIMIT = 2048
PRINT_LIMIT = 4 * 1024**2
PACKET_LIMIT = 2 * 1024**2
REPLAY_LOG_BUDGET = 1024**2
START = time.monotonic()
EMITTED = 0
EXPECTED = {"native": {"sealed.json", "native.json", "phase.json", "build.json", "desktop.jsonl",
    "controller.log", "replay-native.json", "environment/caret/before.json", "environment/caret/owner.json"},
    "linux": {"_shell_icon_replay.json"}}
for label, _ in ORDER:
    EXPECTED["native"].update({f"observations/{label}/report.json",
        f"observations/{label}/source/source.json", f"observations/{label}/source/attachment.json"})


def require(condition, description):
    if not condition:
        raise AssertionError(description)

def digest(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)
        stream.write("\n")

def emit(kind, **value):
    global EMITTED
    raw = json.dumps({"kind": kind, **value}, ensure_ascii=True, separators=(",", ":"))
    EMITTED += len(raw.encode("ascii")) + 1
    require(EMITTED <= PRINT_LIMIT, "bounded readable log exceeded")
    print(raw, flush=True)

def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result

def parse(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)

def safe_name(name, directory=False):
    require(isinstance(name, str) and name and "\0" not in name and "\\" not in name, "unsafe member name")
    require(len(name) <= 1024 and not any(ord(c) < 32 for c in name), "unbounded/control member name")
    value = name[:-1] if directory and name.endswith("/") else name
    posix, windows = PurePosixPath(value), PureWindowsPath(value)
    require(not posix.is_absolute() and not windows.drive and not windows.root, "absolute/drive member")
    require(str(posix) == value and all(p not in ("", ".", "..") for p in value.split("/")), "noncanonical member")
    require(":" not in value, "member alternate stream")
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return None


OPENER = urllib.request.build_opener(NoRedirect())

def request_api(route):
    require(route.startswith("/repos/" + REPO + "/"), "API route outside pinned repository")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "Authorization": "Bearer " + os.environ["GH_TOKEN"]}
    return urllib.request.Request("https://api.github.com" + route, headers=headers)

def api(route):
    with OPENER.open(request_api(route), timeout=30) as response:
        require(response.status == 200, "unexpected JSON API status")
        raw = response.read(API_LIMIT + 1)
    require(len(raw) <= API_LIMIT, "API payload cap")
    return parse(raw)

def download(arch, pin):
    route = "/repos/" + REPO + "/actions/artifacts/" + str(pin["artifact"]) + "/zip"
    try:
        response = OPENER.open(request_api(route), timeout=30)
    except urllib.error.HTTPError as error:
        require(error.code == 302, "artifact API must return one authenticated redirect")
        location = error.headers.get("Location", "")
        error.close()
    else:
        response.close()
        raise AssertionError("artifact archive endpoint did not return its expected redirect")
    target = urllib.parse.urlsplit(location)
    require(target.scheme == "https" and target.hostname and not target.username and not target.password,
            "artifact redirect must be HTTPS without credentials")
    require(not target.fragment and target.port in (None, 443), "unexpected archive redirect authority")
    # The API token is sent only to api.github.com, never to its signed redirect.
    request = urllib.request.Request(location, headers={"Accept": "application/octet-stream"})
    count = 0
    checksum = hashlib.sha256()
    with OPENER.open(request, timeout=30) as response, (OUT / arch / "original-artifact.zip").open("xb") as output:
        require(response.status == 200, "archive download status")
        length = response.headers.get("Content-Length")
        if length is not None:
            require(int(length) == pin["zip_bytes"], "archive HTTP size differs")
        while True:
            chunk = response.read(1024**2)
            if not chunk:
                break
            count += len(chunk)
            require(count <= pin["zip_bytes"] <= ZIP_LIMIT, "archive download exceeds pinned size")
            output.write(chunk)
            checksum.update(chunk)
    require(count == pin["zip_bytes"] and checksum.hexdigest() == pin["zip_sha256"], "archive bytes/SHA256 differ")
    return {"bytes": count, "sha256": checksum.hexdigest()}

def read_member(archive, inventory, identities, arch, name, cap=JSON_LIMIT, retain=True):
    safe_name(name)
    require(name in inventory and not inventory[name]["directory"], "required member absent: " + name)
    row = inventory[name]
    require(row["bytes"] <= cap, "bounded selected member: " + name)
    if name in identities:
        require(identities[name]["retained"] and retain, "duplicate nonretained stream")
        raw = (OUT / arch / "selected" / name).read_bytes()
        require(digest(raw) == {key: identities[name][key] for key in ("bytes", "sha256")},
                "retained selected member changed")
        return raw
    require(sum(item["bytes"] for item in identities.values()) + row["bytes"] <= SELECTED_LIMIT,
            "total selected-stream expansion cap")
    pieces, count, crc, checksum = [], 0, 0, hashlib.sha256()
    with archive.open(name, "r") as source:
        while True:
            piece = source.read(1024**2)
            if not piece:
                break
            count += len(piece)
            require(count <= row["bytes"], "selected member exceeds declared size")
            checksum.update(piece); crc = binascii.crc32(piece, crc); pieces.append(piece)
    raw = b"".join(pieces)
    require(count == row["bytes"] and f"{crc & 0xffffffff:08x}" == row["crc32"],
            "selected original size/CRC mismatch: " + name)
    identities[name] = {"bytes": count, "sha256": checksum.hexdigest(),
                        "crc32": row["crc32"], "crc_checked": True, "retained": retain}
    if retain:
        target = OUT / arch / "selected" / name
        require(target.resolve().is_relative_to(OUT / arch / "selected"), "selected path escaped")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            output.write(raw)
    return raw

def literal_assignment(path, name):
    tree = ast.parse((ROOT / path).read_bytes(), filename=path)
    values = [node.value for node in tree.body if isinstance(node, ast.Assign)
              and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id == name]
    require(len(values) == 1, "one published literal source declaration: " + name)
    return ast.literal_eval(values[0])

def verify_source():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
            "inspection repository/attempt")
    require(os.environ.get("GITHUB_REF_NAME") == BRANCH and os.environ.get("GITHUB_EVENT_NAME") == "push",
            "inspection branch/event")
    base = "/repos/" + REPO
    controller = os.environ["GITHUB_SHA"]
    commit = api(base + "/git/commits/" + controller)
    require([row["sha"] for row in commit["parents"]] == [SOURCE], "inspection direct parent changed")
    comparison = api(base + "/compare/" + SOURCE + "..." + controller)
    require(comparison["total_commits"] == 1 and comparison["status"] == "ahead", "inspection commit count")
    require({row["filename"]: row["status"] for row in comparison["files"]} == {name: "added" for name in NEW_FILES},
            "only two new support files may differ")
    tree = api(base + "/git/trees/" + SOURCE_TREE + "?recursive=1")
    require(tree["sha"] == SOURCE_TREE and tree["truncated"] is False, "complete pinned source tree")
    rows = [row for row in tree["tree"] if row["type"] == "blob"]
    require(len(rows) == SOURCE_FILES and len({row["path"] for row in rows}) == SOURCE_FILES,
            "exact original tracked source count")
    sources = {}
    for row in rows:
        name = safe_name(row["path"]); path = ROOT / name
        require(row["mode"] in ("100644", "100755") and name not in NEW_FILES
                and path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT),
                "source path/mode binding")
        raw = path.read_bytes()
        require(hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() == row["sha"],
                "checked-out original source blob differs: " + name)
        sources[name] = digest(raw)
    require(literal_assignment("tests/ShellIconBoundaryDiagnostic.py", "ORDER") == ORDER
            and literal_assignment("tests/ShellIconBoundaryDiagnostic.py", "STATE_NAMES") == STATES,
            "unchanged fixed four-role five-state protocol")
    require(literal_assignment("tests/ShellIconBoundaryDiagnostic.py", "PHASE_SECONDS") == 180,
            "unchanged fixed phase budget")
    save("source-binding.json", {"inspection_commit": commit, "comparison": comparison,
        "original_tree": tree, "source_identities": sources,
        "inspector_sources": {name: digest((ROOT / name).read_bytes()) for name in NEW_FILES}})
    emit("source_binding", original_source=SOURCE, original_tree=SOURCE_TREE,
         original_files=len(sources), inspection_source=controller,
         source_receipt=digest((OUT / "source-binding.json").read_bytes()))
    return sources

def verify_api(arch, pin):
    base = "/repos/" + REPO
    run = api(base + "/actions/runs/" + str(RUN))
    job = api(base + "/actions/jobs/" + str(pin["job"]))
    artifact = api(base + "/actions/artifacts/" + str(pin["artifact"]))
    require(run["id"] == RUN and run["run_attempt"] == 1 and run["head_sha"] == SOURCE
            and run["head_branch"] == PRODUCER_BRANCH and run["event"] == "push"
            and run["path"] == PRODUCER_WORKFLOW
            and run["head_commit"]["tree_id"] == SOURCE_TREE and run["repository"]["id"] == 1445577784,
            "original source/run/workflow binding")
    require(job["id"] == pin["job"] and job["run_id"] == RUN and job["run_attempt"] == 1
            and job["head_sha"] == SOURCE and job["name"] == pin["job_name"]
            and job["status"] == "completed" and job["conclusion"] == pin["conclusion"],
            "only the exact completed original diagnostic job")
    require(artifact["id"] == pin["artifact"] and artifact["name"] == pin["artifact_name"]
            and artifact["size_in_bytes"] == pin["zip_bytes"]
            and artifact["digest"] == "sha256:" + pin["zip_sha256"] and artifact["expired"] is False,
            "artifact size/SHA/name binding")
    require(artifact["workflow_run"] == {"id": RUN, "repository_id": 1445577784,
        "head_repository_id": 1445577784, "head_branch": PRODUCER_BRANCH, "head_sha": SOURCE},
        "artifact producer source binding")
    require(artifact["archive_download_url"] == "https://api.github.com" + base
            + "/actions/artifacts/" + str(pin["artifact"]) + "/zip", "artifact API route")
    require(job["started_at"] <= artifact["created_at"] <= job["completed_at"], "artifact job lifetime")
    save(arch + "/api-binding.json", {"run": run, "job": job, "artifact": artifact})
    emit("pinned_artifact", architecture=arch, job=pin["job"], artifact=pin["artifact"],
         bytes=pin["zip_bytes"], sha256=pin["zip_sha256"], source=SOURCE, attempt=1,
         producer_conclusion=job["conclusion"])
    return job


def selected_metadata(channel,name):
    if name in EXPECTED[channel]:
        return True
    if channel!="native":
        return False
    if name.startswith("environment/") and name.endswith((".json",".jsonl")):
        return True
    for label,_ in ORDER:
        if name.startswith("observations/"+label+"/") and name.endswith((".json",".jsonl")):
            return True
    for role in ("A","B"):
        prefix="build/"+role+"/"
        if name.startswith(prefix) and name[len(prefix):] in (
            "source-manifest.json","observed-source-manifest.json","observer-additions.json",
            "version-only-patch.json","build.log","configure.log","restore.log"):
            return True
    return name=="build/runner-build.log"


def inspect_zip(archive,channel,pin):
    entries=archive.infolist()
    require(0<len(entries)<=ENTRY_LIMIT,"complete ZIP entry-count cap")
    names,folded,inventory=set(),set(),{}
    for row in entries:
        require(row.orig_filename==row.filename,"truncated or normalized ZIP name")
        name=safe_name(row.filename,row.is_dir())
        require(name not in names and name.casefold() not in folded,"duplicate/ambiguous ZIP name")
        names.add(name);folded.add(name.casefold())
        mode=stat.S_IFMT(row.external_attr>>16)
        require(mode in (0,stat.S_IFREG,stat.S_IFDIR),"ZIP special file/symlink")
        require(not(row.flag_bits&1) and row.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),
                "encrypted/unsupported ZIP member")
        require(0<=row.file_size<=JSON_LIMIT and (not row.is_dir() or row.file_size==0),"original per-file cap")
        require(0<=row.header_offset<pin["zip_bytes"] and 0<=row.compress_size<=pin["zip_bytes"],
                "central entry outside pinned archive")
        inventory[row.filename]={"bytes":row.file_size,"compressed_bytes":row.compress_size,
            "crc32":f"{row.CRC:08x}","directory":row.is_dir(),"compression":row.compress_type,
            "header_offset":row.header_offset,
            "metadata_selected":not row.is_dir() and selected_metadata(channel,row.filename),
            "crc_checked":False}
    files=[row for row in inventory.values() if not row["directory"]]
    # The producer seals <=512 files/512MiB; sealed.json and native replay
    # are two additional files. No unseen raw/image member is decompressed.
    require(len(files)<=(514 if channel=="native" else 1),"producer file-count bound")
    expanded=sum(row["bytes"] for row in files)
    require(expanded<=(640*1024**2 if channel=="native" else JSON_LIMIT),"producer expansion bound")
    selected=[name for name,row in inventory.items() if row["metadata_selected"]]
    require(sum(inventory[name]["bytes"] for name in selected)<=SELECTED_LIMIT,"selected metadata expansion cap")
    summary={"entries":len(entries),"files":len(files),"total_expanded_bytes_reported_not_decompressed":expanded,
        "selected_members":selected,"missing_expected_members":sorted(EXPECTED[channel]-set(inventory)),
        "all_member_crc_checked":False,"selected_crc_scope_only":True}
    save(channel+"/zip-inventory.json",inventory)
    save(channel+"/central-directory-summary.json",summary)
    emit("central_directory",channel=channel,summary=summary)
    return inventory,summary


def packet_events(kind,channel,value):
    # Complete JSON values, compactly serialized only for log transport.
    # Original member bytes/SHA remain separate and retained unchanged.
    text=json.dumps(value,ensure_ascii=True,separators=(",",":"))
    events=[{"kind":"json_packet","packet_kind":kind,"channel":channel,
        "identity":digest(text.encode("ascii")),"chunks":max(1,(len(text)+5999)//6000),
        "serialization":"complete provided JSON values; compact ASCII transport, not original file bytes",
        "reconstruction":"concatenate json_utf8 in chunk order; ASCII encode; SHA check; JSON parse"}]
    for index in range(events[0]["chunks"]):
        events.append({"kind":"json_packet_chunk","packet_kind":kind,"channel":channel,
            "chunk":index,"json_utf8":text[index*6000:(index+1)*6000]})
    cost=sum(len(json.dumps(event,ensure_ascii=True,separators=(",",":")).encode("ascii"))+1 for event in events)
    return events,len(text),cost


def packet(kind,channel,value,fallback=None,log_budget=None):
    events,size,cost=packet_events(kind,channel,value)
    if (size>PACKET_LIMIT or EMITTED+cost>PRINT_LIMIT-65536
            or (log_budget is not None and cost>log_budget)):
        require(fallback is not None,"complete packet exceeds explicit cap; retained JSON requires scoped escalation")
        value=fallback
        events,size,cost=packet_events(kind,channel,value)
    require(size<=PACKET_LIMIT and EMITTED+cost<=PRINT_LIMIT-65536
            and (log_budget is None or cost<=log_budget),
            "bounded projected packet exceeded; nothing silently truncated")
    for event in events:
        kind=event.pop("kind")
        emit(kind,**event)


def projected_replay(name,identity,value):
    missing=[]
    def project(item,path):
        if isinstance(item,dict):
            return {key:project(child,path+[key]) for key,child in item.items()}
        if isinstance(item,list):
            if path and path[-1]=="changed_pixels" and len(item)>256:
                encoded=json.dumps(item,ensure_ascii=True,separators=(",",":")).encode("ascii")
                missing.append({"json_path":path,"items":len(item),"section_identity":digest(encoded)})
                return {"not_printed_in_projection":True,"items":len(item),
                        "complete_original_member_retained":True,"section_identity":digest(encoded)}
            return [project(child,path+[index]) for index,child in enumerate(item)]
        return item
    result=project(value,[])
    return {"projection":True,"reason":"bounded stdout; only large changed_pixels lists omitted explicitly",
        "original_member":name,"original_member_identity":identity,
        "omitted_sections":missing,"value":result,"qualification_unchanged":True}


def report_projection(name,identity,value):
    excluded={"states","desktop_capture_scenes","desktop_capture_times","desktop_bgrx",
        "external_capture_environment","passive_ui_state","observed_startup"}
    result={key:child for key,child in value.items() if key not in excluded}
    states=value.get("states",{})
    result["state_summary"]={key:{"samples":len(child.get("samples",[])),
        "raw_samples":[{"file":sample.get("file"),"raw":sample.get("raw")} for sample in child.get("samples",[])],
        "children":len(child.get("state",{}).get("children",[])),
        "window":{field:child.get("state",{}).get("window",{}).get(field) for field in ("class","text","rect","dpi")}}
        for key,child in states.items()}
    result["retained_counts"]={key:len(value.get(key,{})) for key in excluded}
    result["caret_before_after_counts"]=dict(Counter(
        json.dumps([row.get("caret_before"),row.get("caret_after")],separators=(",",":"))
        for row in value.get("external_capture_environment",[])))
    return {"projection":True,"reason":"no duplicated complete control trees in stdout",
        "original_member":name,"original_member_identity":identity,"value":result,
        "omitted_fields":sorted(set(value)&excluded),"complete_original_member_retained":True}


def validate_available_bindings(channel,documents,sources,identities):
    expected={"repository":REPO,"controller_commit":SOURCE,"controller_tree":SOURCE_TREE,
              "run_id":RUN,"run_attempt":1,"arch":"x64"}
    for name in ("native.json","phase.json","build.json","replay-native.json","_shell_icon_replay.json"):
        if name not in documents:
            continue
        row=documents[name]
        require(row["binding"]==expected,"retained producer binding differs: "+name)
        require(row["scope"]=="DIAGNOSTIC_ONLY_SHELL_ICON_BOUNDARY","retained diagnostic scope")
    native=documents.get("native.json")
    if native is not None and "controller_after" in native:
        require(native["controller_after"]==sources,"actual producer final source manifest")
    built=documents.get("build.json")
    if built is not None:
        require(built["controller_before"]==sources,"actual producer source manifest")
        if "roles" in built:
            for role,row in built["roles"].items():
                require(role in ("A","B"),"unknown build role")
                require(row["revision"]==(SOURCE if role=="B" else "a3b71686340c479512bf4e1a47ba5fc873fcc6d7"),
                        "actual role source revision")
                require(row["never_release_product"] is True and row["ordinary_release_executable"] is False,
                        "observer products cannot be ordinary release candidates")
    for label,role in ORDER:
        name="observations/"+label+"/report.json"
        if name not in documents:
            continue
        row=documents[name]
        require(row["schema"]=="jpeg-snoop-shell-icon-boundary-continuation-v2"
                and row["scope"]=="DIAGNOSTIC_ONLY_SHELL_ICON_BOUNDARY","role diagnostic schema")
        require(row["label"]==label and row["role"]==role and row["mode"]=="shell-icon-boundary-"+label,
                "actual fixed role binding")
        if built is not None and role in built.get("roles",{}):
            require(row["exe"]==built["roles"][role]["exe"],"retained role/build EXE identity differs")
        source_name="observations/"+label+"/source/source.json"
        if source_name in documents:
            source=documents[source_name]
            require(source["pid"]==row["process"]["pid"]
                    and source["creation_filetime"]==row["process"]["creation_filetime"],"source packet actual process")
            require(source["schema"]=="shell-icon-boundary-source-continuation-v2","current source packet schema")
    sealed=documents.get("sealed.json")
    if sealed is not None:
        require(sealed["binding"]==expected and sealed["release_ready"] is False,"sealed source/run identity")
        for name,row in identities.items():
            if name in ("sealed.json","replay-native.json"):
                continue
            require(name in sealed["files"] and sealed["files"][name]=={key:row[key] for key in ("bytes","sha256")},
                    "selected member differs from producer seal: "+name)


def inspect_channel(channel,pin,sources):
    directory=OUT/channel;directory.mkdir()
    verify_api(channel,pin)
    archive_identity=download(channel,pin)
    identities={};documents={}
    try:
        with zipfile.ZipFile(directory/"original-artifact.zip") as archive:
            inventory,central=inspect_zip(archive,channel,pin)
            # Save early primary errors before reading secondary registry or build metadata.
            first=["replay-native.json","_shell_icon_replay.json","native.json","phase.json"]
            names=[name for name in first if name in inventory and inventory[name]["metadata_selected"]]
            names+=sorted(name for name,row in inventory.items() if row["metadata_selected"] and name not in names)
            for name in names:
                raw=read_member(archive,inventory,identities,channel,name)
                if name.endswith(".json"):
                    documents[name]=parse(raw)
                if name in first:
                    value=documents[name]
                    emit("primary_record",channel=channel,member=name,identity=digest(raw),
                         status=value.get("status"),error=value.get("error"),failures=value.get("failures"),
                         counts=value.get("counts"),release_ready=value.get("release_ready"))
            validate_available_bindings(channel,documents,sources,identities)
    finally:
        save(channel+"/selected-member-identities.json",identities)
    summary={"archive":archive_identity,"central_directory":central,
        "statuses":{name:documents[name].get("status") for name in EXPECTED[channel] if name in documents},
        "selected_members":len(identities),"selected_streamed_bytes":sum(row["bytes"] for row in identities.values()),
        "whole_zip_identity_verified":True,"all_member_crc_checked":False,
        "every_selected_member_crc_and_sha_checked":True,"product_and_replay_execution":False}
    save(channel+"/summary.json",summary)
    return summary,documents,identities


def inspect():
    require(all(type(pin["artifact"]) is int and type(pin["job"]) is int
                and type(pin["zip_bytes"]) is int and len(pin["zip_sha256"])==64 for pin in PINS.values()),
            "all immutable completed artifact pins required")
    sources=verify_source()
    values={}
    for channel,pin in PINS.items():
        values[channel]=inspect_channel(channel,pin,sources)
    # All full original JSON/log files were retained before any bounded projection.
    documents=values["native"][1];identities=values["native"][2]
    for name in ("native.json","phase.json","environment/caret/before.json","environment/caret/owner.json"):
        if name in documents:
            identity={key:identities[name][key] for key in ("bytes","sha256")}
            packet("primary_metadata","native",{"projection":False,"original_member":name,
                "original_member_identity":identity,"value":documents[name]})
    for label,_ in ORDER:
        name="observations/"+label+"/source/source.json"
        if name in documents:
            packet("source_"+label,"native",{"projection":False,"original_member":name,
                "original_member_identity":{key:identities[name][key] for key in ("bytes","sha256")},
                "value":documents[name]})
        name="observations/"+label+"/report.json"
        if name in documents:
            packet("role_"+label,"native",report_projection(name,
                {key:identities[name][key] for key in ("bytes","sha256")},documents[name]))
    # Primary metadata is emitted first. Each replay has a predeclared transport
    # budget; its full original JSON remains in the selected artifact regardless.
    for channel in ("native","linux"):
        summary,documents,identities=values[channel]
        for name in ("replay-native.json","_shell_icon_replay.json"):
            if name in documents:
                identity={key:identities[name][key] for key in ("bytes","sha256")}
                packet("replay",channel,{"projection":False,"original_member":name,
                    "original_member_identity":identity,"value":documents[name]},
                    projected_replay(name,identity,documents[name]),REPLAY_LOG_BUDGET)
    left=values["native"][1].get("replay-native.json")
    right=values["linux"][1].get("_shell_icon_replay.json")
    equality={"both_available":left is not None and right is not None,
        "parsed_JSON_equal":None if left is None or right is None else left==right,
        "not_an_execution_or_qualification":True}
    if equality["both_available"]:
        first=values["native"][2]["replay-native.json"]
        second=values["linux"][2]["_shell_icon_replay.json"]
        equality["original_member_byte_identities_equal"]=all(first[key]==second[key] for key in ("bytes","sha256"))
    require({name:digest((ROOT/name).read_bytes()) for name in sources}==sources,"source changed during read-only inspection")
    result={"schema":"shell-icon-boundary-evidence-inspection-v1",
        "status":"READ_ONLY_INSPECTION_COMPLETE_PRODUCER_OUTCOMES_UNCHANGED","release_ready":False,
        "run":RUN,"attempt":1,"producer_source":SOURCE,"inspection_source":os.environ["GITHUB_SHA"],
        "source_files":len(sources),"results":{key:value[0] for key,value in values.items()},
        "replay_report_equality":equality,"compiled_binary_hashes_scope":"retained build/report declarations only; no PE stream read",
        "qualification_or_replay_calls":0,"product_executions":0,"compiler_executions":0,"project_imports":0,
        "stdout_limit":PRINT_LIMIT,"packet_limit":PACKET_LIMIT,"replay_log_budget":REPLAY_LOG_BUDGET,
         "elapsed_seconds":time.monotonic()-START}
    save("inspection.json",result)
    emit("inspection_result",result=result)


def no_execution(event,arguments):
    if event.startswith(("subprocess.","os.system","os.exec","os.posix_spawn","os.spawn",
                         "ctypes.dlopen","winreg.")):
        raise AssertionError("process/Windows execution outside read-only inspector: "+event)


def timeout(signum,frame):
    raise TimeoutError("fixed 480-second read-only inspection deadline")


if __name__=="__main__":
    require(sys.platform.startswith("linux"),"read-only Linux inspector")
    sys.addaudithook(no_execution)
    signal.signal(signal.SIGALRM,timeout)
    signal.alarm(480)
    OUT.mkdir(exist_ok=False)
    try:
        inspect()
    except BaseException:
        failure={"status":"FAIL_READ_ONLY_INSPECTION","release_ready":False,
            "producer_outcome_not_reclassified":True,"error":traceback.format_exc()}
        save("inspection-failure.json",failure)
        print(json.dumps(failure,ensure_ascii=True),flush=True)
        raise
    finally:
        signal.alarm(0)
