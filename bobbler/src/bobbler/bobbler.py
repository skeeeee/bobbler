#!/usr/bin/env python3
"""
bobbler.py — iPod .scrobbler.log CLI & GUI tool

Default mode: auto-detects .scrobbler.log on a connected external drive.

Usage:
  python bobbler.py                             # auto-detect log on external drive
  python bobbler.py -p /path/to/.scrobbler.log  # manual path
  python bobbler.py -e                          # open GUI editor (auto-detects log)
  python bobbler.py -p <file> -e               # open GUI editor with specific file
  python bobbler.py --tz 8                      # submit with UTC+8 offset applied
  python bobbler.py --dry-run                   # preview without submitting
  python bobbler.py --save-creds               # save credentials to ~/.bobbler.cfg
  python bobbler.py --keep                      # do not delete log file after submitting
  python bobbler.py --fix --wrong-tz 0 --tz 8  # fix wrongly submitted scrobbles
"""

import argparse
import configparser
import getpass
import glob
import json
import hashlib
import os
import platform
import string
import sys
import time
import urllib.parse
import urllib.request
import urllib.error
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, timezone
from pathlib import Path

# ── Constants ─────────────────────────────────────────────────────────────────
BAD_TS       = 978307200
RUN_DELTA    = 65
LFM_API_URL  = "https://ws.audioscrobbler.com/2.0/"
CONFIG_PATH  = Path.home() / ".bobbler.cfg"
LOG_FILENAME = ".scrobbler.log"
LFM_API_KEY    = "28c0154f421917604411cfa95131a21d"
LFM_API_SECRET = "9ae5f35e884187c50cb315d550b183bc"

# ── Drive detection ───────────────────────────────────────────────────────────
def find_external_drives() -> list[Path]:
    system = platform.system()
    roots  = []
    if system == "Windows":
        import ctypes
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for i, letter in enumerate(string.ascii_uppercase):
            if bitmask & (1 << i):
                drive = Path(f"{letter}:\\")
                dtype = ctypes.windll.kernel32.GetDriveTypeW(str(drive))
                if dtype == 2 or (dtype == 3 and letter.upper() != "C"):
                    roots.append(drive)
    elif system == "Darwin":
        volumes = Path("/Volumes")
        if volumes.exists():
            roots = [p for p in volumes.iterdir() if p.is_dir() and p.name != "Macintosh HD"]
    else:
        username = os.environ.get("USER") or os.environ.get("LOGNAME") or ""
        patterns = ["/media/*/*", f"/media/{username}/*", "/run/media/*/*", f"/run/media/{username}/*", "/mnt/*"]
        seen = set()
        for pat in patterns:
            for p in glob.glob(pat):
                rp = os.path.realpath(p)
                if rp not in seen and os.path.isdir(p):
                    seen.add(rp)
                    roots.append(Path(p))
    return roots

def find_log_on_drives() -> Path | None:
    drives = find_external_drives()
    candidates = [drive / LOG_FILENAME for drive in drives if (drive / LOG_FILENAME).exists()]
    if len(candidates) == 1:
        return candidates[0]
    elif len(candidates) > 1:
        print("Multiple .scrobbler.log files found:")
        for i, c in enumerate(candidates):
            print(f"  [{i+1}] {c}")
        choice = input("Choose [1]: ").strip()
        idx = int(choice) - 1 if choice.isdigit() else 0
        return candidates[max(0, min(idx, len(candidates)-1))]
    return None

def resolve_log(args) -> Path:
    if args.path:
        p = Path(args.path)
        if not p.exists():
            print(f"Error: file not found: {p}")
            sys.exit(1)
        return p
    print("Searching for .scrobbler.log on external drives…")
    log = find_log_on_drives()
    if log:
        print(f"Found: {log}")
        return log
    drives = find_external_drives()
    if drives:
        print(f"No .scrobbler.log found on: {', '.join(str(d) for d in drives)}")
    else:
        print("No external drives detected.")
    print("Use -p <path> to specify the file manually.")
    sys.exit(1)

# ── Helpers ───────────────────────────────────────────────────────────────────
def md5(s: str) -> str:
    return hashlib.md5(s.encode("utf-8")).hexdigest()

def build_sig(params: dict, secret: str) -> str:
    keys = sorted(k for k in params if k != "format")
    raw  = "".join(k + str(params[k]) for k in keys) + secret
    return md5(raw)

def ts_to_str(ts: int) -> str:
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M:%S")

def fmt_dur(s: int) -> str:
    return f"{s//60}:{s%60:02d}"

def post_lfm(params: dict) -> dict:
    params["api_sig"] = build_sig(params, LFM_API_SECRET)
    params["format"]  = "json"
    body = urllib.parse.urlencode(params).encode("utf-8")
    req  = urllib.request.Request(
        LFM_API_URL, data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "User-Agent": "bobbler/1.0"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            return json.loads(body)
        except Exception:
            raise RuntimeError(f"HTTP {e.code}: {body}")

# ── Config ────────────────────────────────────────────────────────────────────
def load_config() -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    if CONFIG_PATH.exists():
        cfg.read(CONFIG_PATH)
    return cfg

def save_config(cfg: configparser.ConfigParser):
    if "lastfm" not in cfg:
        cfg["lastfm"] = {}
    with open(CONFIG_PATH, "w") as f:
        cfg.write(f)
    CONFIG_PATH.chmod(0o600)

def get_creds(args, cfg) -> dict:
    section  = cfg["lastfm"] if "lastfm" in cfg else {}
    username = args.username or section.get("username") or input("Last.fm username: ").strip()
    password = args.password or section.get("password") or getpass.getpass("Last.fm password: ")
    return {"api_key": LFM_API_KEY, "api_secret": LFM_API_SECRET, "username": username, "password": password}

def save_creds_interactive():
    cfg = load_config()
    if "lastfm" not in cfg:
        cfg["lastfm"] = {}
    cfg["lastfm"]["username"] = input("Last.fm username: ").strip()
    cfg["lastfm"]["password"] = getpass.getpass("Last.fm password: ")
    tz = input("Default TZ offset (e.g. 8 for UTC+8, 0 for none) [0]: ").strip()
    cfg["lastfm"]["tz_offset"] = tz if tz.lstrip("-").isdigit() else "0"
    save_config(cfg)
    print(f"Saved to {CONFIG_PATH}")

def prompt_and_save_creds(cfg) -> dict:
    print("No saved credentials found. Let's set them up.\n")
    if "lastfm" not in cfg:
        cfg["lastfm"] = {}
    cfg["lastfm"]["username"] = input("Last.fm username: ").strip()
    cfg["lastfm"]["password"] = getpass.getpass("Last.fm password: ")
    tz = input("Default TZ offset (e.g. 8 for UTC+8, 0 for none) [0]: ").strip()
    cfg["lastfm"]["tz_offset"] = tz if tz.lstrip("-").isdigit() else "0"
    save_config(cfg)
    print(f"Credentials saved to {CONFIG_PATH}. You won't be asked again.\n")
    return cfg

# ── Parse & Analyze ───────────────────────────────────────────────────────────
def parse_log(path: Path) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#") or not line.strip(): continue
            parts = line.split("\t")
            if len(parts) < 7: continue
            try:
                ts = int(parts[6])
            except ValueError: continue
            rows.append({
                "artist": parts[0], "album": parts[1], "track": parts[2],
                "num": int(parts[3]) if parts[3].isdigit() else 0,
                "dur": int(parts[4]) if parts[4].isdigit() else 0,
                "rating": parts[5], "ts": ts,
                "mbid": parts[7] if len(parts) > 7 else "",
                "file_idx": len(rows), "original_ts": ts,
                "edited": False, "overlap": False, "bad_date": ts < BAD_TS, "run_id": None
            })
    return build_chains(rows)

def build_chains(rows: list[dict]) -> list[dict]:
    for r in rows:
        r["run_id"] = None
        r["overlap"] = False
        r["bad_date"] = r["ts"] < BAD_TS

    by_key = {}
    for r in rows:
        k = (r["artist"], r["album"], r["num"])
        by_key.setdefault(k, []).append(r)

    visited = set()
    run_counter = 0
    for anchor in sorted(rows, key=lambda r: r["ts"]):
        if id(anchor) in visited: continue
        prev_key = (anchor["artist"], anchor["album"], anchor["num"] - 1)
        has_pred = any(
            id(p) not in visited and abs(p["ts"] + p["dur"] - anchor["ts"]) <= RUN_DELTA
            for p in by_key.get(prev_key, [])
        )
        if has_pred: continue
        chain = [anchor]
        visited.add(id(anchor))
        cur = anchor
        while True:
            next_key = (cur["artist"], cur["album"], cur["num"] + 1)
            best, best_d = None, float("inf")
            for c in by_key.get(next_key, []):
                if id(c) in visited: continue
                d = abs(c["ts"] - (cur["ts"] + cur["dur"]))
                if d <= RUN_DELTA and d < best_d:
                    best, best_d = c, d
            if not best: break
            visited.add(id(best))
            chain.append(best)
            cur = best
        if len(chain) > 1:
            for r in chain: r["run_id"] = run_counter
            run_counter += 1

    by_ts = sorted(rows, key=lambda r: r["ts"])
    for i in range(len(by_ts) - 1):
        if by_ts[i]["ts"] + by_ts[i]["dur"] > by_ts[i+1]["ts"]:
            by_ts[i]["overlap"] = True
            by_ts[i+1]["overlap"] = True

    return rows

def eligible(rows: list[dict]) -> list[dict]:
    return [r for r in rows if not r["bad_date"] and r["rating"] != "S"]

# ── Last.fm Auth & Submit ─────────────────────────────────────────────────────
def lfm_get_session(creds: dict) -> str:
    data = post_lfm({
        "method":   "auth.getMobileSession",
        "api_key":  creds["api_key"],
        "username": creds["username"],
        "password": creds["password"],
    })
    if "error" in data:
        raise RuntimeError(f"Error {data['error']}: {data['message']}")
    return data["session"]["key"]

IGNORED_CODES = {
    "1": "Artist filtered", "2": "Track filtered",
    "3": "Timestamp too old (>2 weeks)", "4": "Timestamp too new",
    "5": "Daily scrobble limit exceeded",
}

def lfm_submit_batch(batch: list[dict], creds: dict, sk: str, tz: int) -> tuple[int, int, list[str]]:
    params = {"method": "track.scrobble", "api_key": creds["api_key"], "sk": sk}
    for j, r in enumerate(batch):
        params[f"artist[{j}]"]    = r["artist"]
        params[f"track[{j}]"]     = r["track"]
        params[f"album[{j}]"]     = r["album"]
        params[f"timestamp[{j}]"] = r["ts"] - tz * 3600
        params[f"duration[{j}]"]  = r["dur"]
    data = post_lfm(params)
    if "error" in data:
        return 0, len(batch), [f"API Error {data['error']}: {data['message']}"]
    attr     = data.get("scrobbles", {}).get("@attr", {})
    accepted = int(attr.get("accepted", 0))
    ignored  = int(attr.get("ignored",  0))
    errors   = []
    sl = data.get("scrobbles", {}).get("scrobble", [])
    if isinstance(sl, dict): sl = [sl]
    for s in sl:
        code = str(s.get("ignoredMessage", {}).get("code", "0"))
        if code != "0":
            errors.append(f"  {s.get('artist',{}).get('#text','?')} — {s.get('track',{}).get('#text','?')}: {IGNORED_CODES.get(code, f'Ignored (code {code})')}")
    return accepted, ignored, errors

# ── Fix: delete wrongly-submitted scrobbles and resubmit ─────────────────────
def lfm_fetch_recent(username: str, sk: str, from_ts: int, to_ts: int) -> list[dict]:
    """Fetch all scrobbles from Last.fm between from_ts and to_ts."""
    results = []
    page    = 1
    while True:
        data = post_lfm({
            "method":   "user.getRecentTracks",
            "api_key":  LFM_API_KEY,
            "sk":       sk,
            "user":     username,
            "from":     from_ts,
            "to":       to_ts,
            "limit":    200,
            "page":     page,
        })
        if "error" in data:
            raise RuntimeError(f"Error {data['error']}: {data['message']}")
        tracks     = data.get("recenttracks", {}).get("track", [])
        if isinstance(tracks, dict): tracks = [tracks]
        attr       = data.get("recenttracks", {}).get("@attr", {})
        total_pages = int(attr.get("totalPages", 1))
        for t in tracks:
            # Skip "now playing" entries
            if t.get("@attr", {}).get("nowplaying"): continue
            ts_str = t.get("date", {}).get("uts")
            if not ts_str: continue
            results.append({
                "artist": t.get("artist", {}).get("#text", ""),
                "track":  t.get("name", ""),
                "album":  t.get("album", {}).get("#text", ""),
                "ts":     int(ts_str),
            })
        if page >= total_pages: break
        page += 1
        time.sleep(0.25)  # be polite to the API
    return results

def lfm_delete_scrobble(artist: str, track: str, ts: int, sk: str) -> bool:
    data = post_lfm({
        "method":   "library.removeScrobble",
        "api_key":  LFM_API_KEY,
        "sk":       sk,
        "artist":   artist,
        "track":    track,
        "timestamp": ts,
    })
    return "error" not in data

def do_fix(rows: list[dict], creds: dict, sk: str, wrong_tz: int, correct_tz: int):
    """
    Find and delete scrobbles that were submitted with wrong_tz,
    then resubmit them with correct_tz.
    """
    el = eligible(rows)
    if not el:
        print("No eligible scrobbles in log.")
        return

    # Calculate the wrong timestamps (what was actually submitted to Last.fm)
    wrong_entries = [{"artist": r["artist"], "track": r["track"], "album": r["album"],
                      "dur": r["dur"], "ts": r["ts"], "wrong_ts": r["ts"] - wrong_tz * 3600}
                     for r in el]

    from_ts = min(e["wrong_ts"] for e in wrong_entries) - 60
    to_ts   = max(e["wrong_ts"] for e in wrong_entries) + 60

    print(f"\nFetching your Last.fm scrobbles between:")
    print(f"  {ts_to_str(from_ts)} UTC")
    print(f"  {ts_to_str(to_ts)} UTC")

    try:
        lfm_scrobbles = lfm_fetch_recent(creds["username"], sk, from_ts, to_ts)
    except Exception as e:
        print(f"Failed to fetch scrobbles: {e}")
        return

    print(f"  Found {len(lfm_scrobbles)} scrobbles on Last.fm in that range.")

    # Match: artist+track must match AND timestamp must be within 30s of wrong_ts
    to_delete = []
    for entry in wrong_entries:
        for lfm in lfm_scrobbles:
            if (lfm["artist"].lower() == entry["artist"].lower() and
                lfm["track"].lower()  == entry["track"].lower() and
                abs(lfm["ts"] - entry["wrong_ts"]) <= 30):
                to_delete.append({"artist": lfm["artist"], "track": lfm["track"],
                                   "album": lfm["album"], "ts": lfm["ts"],
                                   "correct_ts": entry["ts"] - correct_tz * 3600,
                                   "dur": entry["dur"]})
                break

    if not to_delete:
        print("\nNo matching scrobbles found on Last.fm. They may have already been removed,")
        print("or the wrong-tz value doesn't match what was submitted.")
        return

    print(f"\n  {len(to_delete)} matching scrobbles found to fix.")
    print(f"  Wrong  tz: UTC{wrong_tz:+d}  →  submitted as: {ts_to_str(to_delete[0]['ts'])} UTC")
    print(f"  Correct tz: UTC{correct_tz:+d}  →  will submit as: {ts_to_str(to_delete[0]['correct_ts'])} UTC")
    print()

    # Show sample
    print("  Sample (first 5):")
    for e in to_delete[:5]:
        print(f"    {e['artist'][:25]:<25} {e['track'][:30]:<30} {ts_to_str(e['ts'])} → {ts_to_str(e['correct_ts'])}")
    if len(to_delete) > 5:
        print(f"    … and {len(to_delete)-5} more")
    print()

    try:
        confirm = input(f"Delete {len(to_delete)} scrobbles from Last.fm and resubmit with correct timestamps? [y/N] ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return
    if confirm != "y":
        print("Cancelled.")
        return

    # Delete
    print("\nDeleting…")
    deleted, failed = 0, 0
    for i, e in enumerate(to_delete):
        ok = lfm_delete_scrobble(e["artist"], e["track"], e["ts"], sk)
        if ok: deleted += 1
        else:  failed  += 1
        print(f"\r  [{deleted+failed}/{len(to_delete)}] deleted={deleted} failed={failed}", end="", flush=True)
        time.sleep(0.1)
    print()

    if deleted == 0:
        print("No scrobbles were deleted. The fix may require Last.fm account permission.")
        print("Check that your account has the 'library.removeScrobble' permission enabled.")
        return

    print(f"\n  Deleted {deleted} scrobbles.")

    # Resubmit with correct timestamps
    print("Resubmitting with correct timestamps…")
    # Build fake rows with already-adjusted timestamps for submission (tz=0 since we pre-adjust)
    resubmit_rows = [{"artist": e["artist"], "track": e["track"], "album": e["album"],
                      "ts": e["correct_ts"], "dur": e["dur"]} for e in to_delete]

    ok, fail, all_errors = 0, 0, []
    BATCH = 50
    for i in range(0, len(resubmit_rows), BATCH):
        batch = resubmit_rows[i:i+BATCH]
        try:
            a, f, errs = lfm_submit_batch(batch, creds, sk, tz=0)  # already adjusted
            ok += a; fail += f; all_errors.extend(errs)
        except Exception as ex:
            fail += len(batch)
            all_errors.append(f"Batch failed: {ex}")
        print(f"\r  [{min(i+BATCH, len(resubmit_rows))}/{len(resubmit_rows)}] submitted", end="", flush=True)
        time.sleep(0.1)
    print()
    print(f"\n{ok} resubmitted, {fail} failed.")
    if all_errors:
        print("Issues:")
        for e in all_errors[:10]: print(f"  {e}")

# ── Preview ───────────────────────────────────────────────────────────────────
def print_preview(rows: list[dict], tz: int, limit: int = 10):
    el = eligible(rows)
    if not el:
        print("No eligible scrobbles.")
        return
    print(f"\n{'─'*84}")
    print(f"  {'ARTIST':<26} {'TRACK':<28} {'STORED (UTC)':<22} {'SUBMITTED AS (UTC)'}")
    print(f"{'─'*84}")
    show = (el[:limit//2] + [None] + el[-(limit//2):]) if len(el) > limit else el
    for r in show:
        if r is None:
            print(f"  {'···':^82}")
            continue
        stored    = ts_to_str(r["ts"])
        submitted = ts_to_str(r["ts"] - tz * 3600)
        diff      = f" (−{tz}h)" if tz > 0 else (f" (+{abs(tz)}h)" if tz < 0 else "")
        print(f"  {r['artist'][:25]:<26} {r['track'][:27]:<28} {stored}  {submitted}{diff if tz else ''}")
    print(f"{'─'*84}")
    bad  = sum(1 for r in rows if r["bad_date"])
    skip = sum(1 for r in rows if r["rating"] == "S")
    print(f"  {len(el)} eligible  ·  {bad} bad-date excluded  ·  {skip} skipped excluded")
    if tz != 0:
        print(f"  TZ adjustment: UTC{tz:+d} → timestamps shifted by {-tz:+d}h before submit")
    print()

# ── GUI ───────────────────────────────────────────────────────────────────────
# ── Native GUI Application ────────────────────────────────────────────────────
def get_editor_path() -> Path:
    try:
        from importlib.resources import files
        ref = files("bobbler").joinpath("bobbler_editor.html")
        p = Path(str(ref))
        if p.exists():
            return p
        import tempfile, shutil
        tmp = Path(tempfile.mktemp(suffix=".html"))
        with ref.open("rb") as src, open(tmp, "wb") as dst:
            shutil.copyfileobj(src, dst)
        return tmp
    except Exception:
        return Path(__file__).parent / "bobbler_editor.html"

class ScrobbleApp(tk.Tk):
    def __init__(self, rows: list[dict], creds: dict, initial_tz: int, log_path: Path, keep_log: bool):
        super().__init__()
        self.rows     = rows
        self.creds    = creds
        self.log_path = log_path
        self.title(f"Bobbler — {log_path.name}")
        self.geometry("1100x650")
        self.build_ui(initial_tz, keep_log)

    def build_ui(self, initial_tz, keep_log):
        # Toolbar
        top = tk.Frame(self, pady=5)
        top.pack(fill=tk.X, padx=10)
        tk.Button(top, text="Edit Selected", command=self.edit_single).pack(side=tk.LEFT, padx=3)
        tk.Button(top, text="Delete Selected", command=self.delete_selected, fg="red").pack(side=tk.LEFT, padx=3)
        tk.Button(top, text="Batch Chain…", command=self.batch_chain).pack(side=tk.LEFT, padx=3)
        tk.Button(top, text="Save .log", command=self.save_log).pack(side=tk.LEFT, padx=3)

        # Stats
        self.lbl_stats = tk.Label(top, text="", fg="#6b7280")
        self.lbl_stats.pack(side=tk.LEFT, padx=10)

        # Table
        cols = ("idx", "artist", "album", "track", "num", "utc", "local", "dur", "rating", "flags")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="extended")
        headers = {"idx":"#","artist":"Artist","album":"Album","track":"Track","num":"T#",
                   "utc":"UTC","local":"Local","dur":"Dur","rating":"Rtg","flags":"Flags"}
        widths  = {"idx":40,"artist":160,"album":160,"track":200,"num":40,
                   "utc":150,"local":150,"dur":55,"rating":40,"flags":120}
        for c in cols:
            self.tree.heading(c, text=headers[c])
            self.tree.column(c, width=widths[c], anchor="w")
        self.tree.tag_configure("bad",     background="#3b1111")
        self.tree.tag_configure("overlap", background="#3b2e00")
        self.tree.tag_configure("edited",  background="#0f2b1a")

        vsb = ttk.Scrollbar(self, orient="vertical",   command=self.tree.yview)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=10)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        hsb.pack(side=tk.BOTTOM, fill=tk.X)

        # Bottom bar
        bottom = tk.Frame(self, pady=8)
        bottom.pack(fill=tk.X, padx=10)
        tk.Label(bottom, text="TZ offset:").pack(side=tk.LEFT)
        self.tz_var = tk.IntVar(value=initial_tz)
        ttk.Combobox(bottom, textvariable=self.tz_var, values=list(range(-12, 15)), width=4, state="readonly").pack(side=tk.LEFT, padx=5)
        self.tz_var.trace_add("write", lambda *args: self.refresh_table())
        self.keep_var = tk.BooleanVar(value=keep_log)
        tk.Checkbutton(bottom, text="Keep log file after submit", variable=self.keep_var).pack(side=tk.LEFT, padx=10)
        tk.Button(bottom, text="⬆ Submit to Last.fm", command=self.submit_lfm, bg="#c084fc", fg="white").pack(side=tk.RIGHT, padx=10)

        self.refresh_table()

    def refresh_table(self):
        self.tree.delete(*self.tree.get_children())
        tz_off = self.tz_var.get()
        bad, ovl = 0, 0
        runs = set(r["run_id"] for r in self.rows if r["run_id"] is not None)
        for r in sorted(self.rows, key=lambda x: x["ts"]):
            flags = []
            if r["bad_date"]:  flags.append("BAD DATE"); bad += 1
            if r["overlap"]:   flags.append("OVERLAP");  ovl += 1
            if r["run_id"] is not None: flags.append(f"RUN {r['run_id']}")
            tags = ()
            if r["bad_date"]:  tags = ("bad",)
            elif r["overlap"]: tags = ("overlap",)
            elif r["edited"]:  tags = ("edited",)
            self.tree.insert("", "end", iid=str(r["file_idx"]), values=(
                r["file_idx"]+1, r["artist"], r["album"], r["track"], r["num"],
                ts_to_str(r["ts"]), ts_to_str(r["ts"] + tz_off * 3600), fmt_dur(r["dur"]), r["rating"], ", ".join(flags)
            ), tags=tags)
        self.lbl_stats.config(text=f"{len(self.rows)} tracks | {bad} bad dates | {ovl} overlaps | {len(runs)} album runs")
        self.update_batch_toolbar()

    def update_batch_toolbar(self):
        pass

    def delete_selected(self):
        sel = self.tree.selection()
        if not sel: return
        if not messagebox.askyesno("Confirm", f"Delete {len(sel)} selected entr{'y' if len(sel)==1 else 'ies'}?"):
            return
        idxs = {int(s) for s in sel}
        self.rows = [r for r in self.rows if r["file_idx"] not in idxs]
        self.rows = build_chains(self.rows)
        self.refresh_table()

    def batch_chain(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Batch Chain", "Select at least 2 entries first.")
            return
        selected_rows = [r for r in self.rows if str(r["file_idx"]) in sel]
        if len(selected_rows) < 2:
            messagebox.showinfo("Batch Chain", "Select at least 2 entries.")
            return

        top = tk.Toplevel(self)
        top.title("Consecutive Plays")
        top.geometry("420x320")
        top.grab_set()

        tk.Label(top, text=f"Chain {len(selected_rows)} entries from a start time.", pady=10).pack()
        tk.Label(top, text="Start time (YYYY-MM-DD HH:MM:SS UTC):").pack()
        e_time = tk.Entry(top, width=30)
        e_time.pack(pady=5)

        tk.Label(top, text="Order by:").pack(pady=(10,0))
        order_var = tk.StringVar(value="fileline")
        for val, lbl in [("fileline","File order (iPod play order)"),
                         ("tracknum","Track number"),
                         ("selected","Selection order")]:
            tk.Radiobutton(top, text=lbl, variable=order_var, value=val).pack(anchor="w", padx=30)

        def apply():
            try:
                dt = datetime.strptime(e_time.get().strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                cursor = int(dt.timestamp())
            except:
                messagebox.showerror("Error", "Invalid time format.", parent=top)
                return
            ordered = sorted(selected_rows, key=lambda x: x["num"] if order_var.get() == "tracknum" else x["file_idx"])
            for r in ordered:
                r["ts"] = cursor
                r["edited"] = True
                cursor += r["dur"]
            self.rows = build_chains(self.rows)
            self.refresh_table()
            top.destroy()

        tk.Button(top, text="Apply Chain", command=apply, bg="#c084fc", fg="white").pack(pady=15)

    def edit_single(self):
        sel = self.tree.selection()
        if not sel: return
        r = next(row for row in self.rows if str(row["file_idx"]) == sel[0])

        top = tk.Toplevel(self)
        top.title("Edit Scrobble")
        top.geometry("400x320")
        top.grab_set()

        entries = {}
        for i, (label, key) in enumerate([("Artist", "artist"), ("Album", "album"), ("Track", "track")]):
            tk.Label(top, text=label).grid(row=i, column=0, sticky="e", padx=10, pady=5)
            e = tk.Entry(top, width=40)
            e.insert(0, r[key])
            e.grid(row=i, column=1, pady=5)
            entries[key] = e

        tk.Label(top, text="Time (UTC):").grid(row=3, column=0, sticky="e", padx=10, pady=5)
        e_time = tk.Entry(top, width=40)
        e_time.insert(0, ts_to_str(r["ts"]) if not r["bad_date"] else "")
        e_time.grid(row=3, column=1, pady=5)

        chain_var = tk.BooleanVar(value=False)
        chain_rows = [x for x in self.rows if x["run_id"] == r["run_id"]] if r["run_id"] is not None else []
        if len(chain_rows) > 1:
            tk.Checkbutton(top, text=f"Apply time chaining to full album run ({len(chain_rows)} tracks)", variable=chain_var).grid(row=4, column=0, columnspan=2, pady=10)

        def apply():
            try:
                dt = datetime.strptime(e_time.get().strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                new_ts = int(dt.timestamp())
            except:
                messagebox.showerror("Error", "Invalid time format.", parent=top)
                return
            if chain_var.get():
                cursor = new_ts
                for cr in sorted(chain_rows, key=lambda x: x["num"]):
                    cr["ts"] = cursor
                    cr["edited"] = True
                    cursor += cr["dur"]
            else:
                r["ts"] = new_ts
                r["artist"], r["album"], r["track"] = entries["artist"].get(), entries["album"].get(), entries["track"].get()
                r["edited"] = True
            self.rows = build_chains(self.rows)
            self.refresh_table()
            top.destroy()

        tk.Button(top, text="Save Changes", command=apply, bg="#4ade80").grid(row=5, column=0, columnspan=2, pady=15)

    def save_log(self):
        f = filedialog.asksaveasfilename(initialfile=".scrobbler.log", defaultextension=".log")
        if not f: return
        hdr = "#AUDIOSCROBBLER/1.1\n#TZ/UNKNOWN\n#CLIENT/Rockbox .scrobbler.log\n#ARTIST\t#ALBUM\t#TITLE\t#TRACKNUM\t#LENGTH\t#RATING\t#TIMESTAMP\t#MUSICBRAINZ_TRACKID\n"
        lines = [f"{r['artist']}\t{r['album']}\t{r['track']}\t{r['num']}\t{r['dur']}\t{r['rating']}\t{r['ts']}\t{r['mbid']}" for r in sorted(self.rows, key=lambda x: x["file_idx"])]
        with open(f, "w", encoding="utf-8") as out:
            out.write(hdr + "\n".join(lines) + "\n")
        messagebox.showinfo("Saved", f"Successfully saved {len(lines)} entries to {Path(f).name}.")

    def submit_lfm(self):
        el = eligible(self.rows)
        if not el:
            messagebox.showinfo("Nothing to submit", "No eligible scrobbles. Fix bad dates first.")
            return
        tz_off = self.tz_var.get()
        if not messagebox.askyesno("Confirm Submit", f"Submit {len(el)} scrobbles to Last.fm as {self.creds['username']}?\n\nTimezone offset applied before submit: UTC{'+' if tz_off>0 else ''}{tz_off}"):
            return
        prog = tk.Toplevel(self)
        prog.title("Submitting...")
        prog.geometry("300x100")
        prog.grab_set()
        lbl = tk.Label(prog, text="Authenticating...", pady=20)
        lbl.pack()
        self.update()
        try: sk = lfm_get_session(self.creds)
        except Exception as e: prog.destroy(); messagebox.showerror("Auth Failed", str(e)); return
        BATCH, ok, fail, errs = 50, 0, 0, []
        for i in range(0, len(el), BATCH):
            lbl.config(text=f"Submitting {min(i+BATCH, len(el))}/{len(el)}...")
            self.update()
            batch = el[i:i+BATCH]
            try:
                a, f, e = lfm_submit_batch(batch, self.creds, sk, tz_off)
                ok += a; fail += f; errs.extend(e)
            except Exception as ex:
                fail += len(batch)
                errs.append(f"Batch failed: {ex}")
        prog.destroy()
        res = f"{ok} accepted, {fail} rejected."
        if errs: res += "\n\nIssues:\n" + "\n".join(errs[:10]) + (f"\n...and {len(errs)-10} more." if len(errs)>10 else "")

        if ok > 0 and not self.keep_var.get():
            if messagebox.askyesno("Delete Log?", f"Successfully submitted {ok} scrobbles.\n\nDelete {self.log_path.name} from the iPod?"):
                try:
                    os.remove(self.log_path)
                    res += f"\n\nDeleted {self.log_path.name}."
                except OSError as e:
                    res += f"\n\nCould not delete {self.log_path.name}: {e}"

        messagebox.showinfo("Complete", res)

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(prog="bobbler", description="iPod .scrobbler.log → Last.fm submission tool")
    parser.add_argument("-p", "--path",       metavar="FILE", help="Path to .scrobbler.log")
    parser.add_argument("-e", "--edit",       action="store_true", help="Open the GUI editor")
    parser.add_argument("--tz",               type=int, default=None, metavar="OFFSET", help="Timezone offset (e.g. 8 = UTC+8)")
    parser.add_argument("--dry-run",          action="store_true", help="Preview without submitting")
    parser.add_argument("--username",         default=None)
    parser.add_argument("--password",         default=None)
    parser.add_argument("--save-creds",       action="store_true", help="Save credentials and exit")
    parser.add_argument("--keep",             action="store_true", help="Keep log file after submitting")
    parser.add_argument("--fix",              action="store_true", help="Delete wrongly-submitted scrobbles and resubmit correctly")
    parser.add_argument("--wrong-tz",         type=int, default=None, metavar="OFFSET", help="The wrong TZ offset that was used when submitting (required with --fix)")
    args = parser.parse_args()

    if args.save_creds:
        save_creds_interactive()
        return

    cfg = load_config()
    if not CONFIG_PATH.exists() or "lastfm" not in cfg or not cfg["lastfm"].get("username"):
        cfg = prompt_and_save_creds(cfg)

    tz    = args.tz if args.tz is not None else int(cfg["lastfm"].get("tz_offset", 0) if "lastfm" in cfg else 0)
    log   = resolve_log(args)
    creds = get_creds(args, cfg)
    rows  = parse_log(log)

    if args.edit:
        app = ScrobbleApp(rows, creds, tz, log, args.keep)
        app.mainloop()
        return

    el = eligible(rows)
    print(f"\n  File     : {log}")
    print(f"  Entries  : {len(rows)} total  ·  {sum(1 for r in rows if r['bad_date'])} bad-date")
    print(f"  Eligible : {len(el)}\n  TZ offset: UTC{tz:+d}")

    if not el: return print("\nNothing to submit.")

    if args.dry_run:
        print_preview(rows, tz)
        return print("Dry run — nothing submitted.")

    if args.fix:
        if args.wrong_tz is None:
            print("--fix requires --wrong-tz <offset> (the offset that was wrongly used before).")
            print("Example: bobbler --fix --wrong-tz 0 --tz 8")
            return
        try: sk = lfm_get_session(creds)
        except Exception as e: return print(f"Auth failed: {e}")
        do_fix(rows, creds, sk, wrong_tz=args.wrong_tz, correct_tz=tz)
        return

    try:
        if input(f"Submit {len(el)} scrobbles to Last.fm? [y/N] ").strip().lower() != "y": return
    except: return

    try: sk = lfm_get_session(creds)
    except Exception as e: return print(f"Auth failed: {e}")

    ok, fail = 0, 0
    for i in range(0, len(el), 50):
        a, f, errs = lfm_submit_batch(el[i:i+50], creds, sk, tz)
        ok += a; fail += f
        print(f"\r  Submitted {min(i+50, len(el))}/{len(el)}...", end="", flush=True)
    print(f"\n{ok} accepted, {fail} rejected.")

    if ok > 0 and not args.keep:
        try:
            answer = input(f"Delete {log.name} from the iPod? [y/N] ").strip().lower()
        except: answer = "n"
        if answer == "y":
            try:
                os.remove(log)
                print(f"Deleted {log.name}.")
            except OSError as e:
                print(f"Could not delete {log.name}: {e}")

if __name__ == "__main__":
    main()

def cli():
    main()
