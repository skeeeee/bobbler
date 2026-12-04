"""Drive detection utilities for bobbler."""

import glob
import os
import platform
import string
from pathlib import Path


LOG_FILENAME = ".scrobbler.log"


def find_external_drives() -> list[Path]:
    """Find all external/removable drives on the system."""
    system = platform.system()
    roots = []
    
    if system == "Windows":
        import ctypes
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for i, letter in enumerate(string.ascii_uppercase):
            if bitmask & (1 << i):
                drive = Path(f"{letter}:\\")
                dtype = ctypes.windll.kernel32.GetDriveTypeW(str(drive))
                # Type 2 = removable, Type 3 = fixed (exclude C: for safety)
                if dtype == 2 or (dtype == 3 and letter.upper() != "C"):
                    roots.append(drive)
    
    elif system == "Darwin":
        volumes = Path("/Volumes")
        if volumes.exists():
            roots = [
                p for p in volumes.iterdir()
                if p.is_dir() and p.name != "Macintosh HD"
            ]
    
    else:  # Linux
        username = os.environ.get("USER") or os.environ.get("LOGNAME") or ""
        patterns = [
            "/media/*/*",
            f"/media/{username}/*",
            "/run/media/*/*",
            f"/run/media/{username}/*",
            "/mnt/*"
        ]
        seen = set()
        for pat in patterns:
            for p in glob.glob(pat):
                rp = os.path.realpath(p)
                if rp not in seen and os.path.isdir(p):
                    seen.add(rp)
                    roots.append(Path(p))
    
    return roots


def find_scrobbler_logs() -> list[Path]:
    """Find all .scrobbler.log files on external drives."""
    drives = find_external_drives()
    return [
        drive / LOG_FILENAME
        for drive in drives
        if (drive / LOG_FILENAME).exists()
    ]


def find_single_log() -> Path | None:
    """
    Find a single .scrobbler.log on external drives.
    
    If multiple are found, prompts user to choose.
    Returns None if no logs found.
    """
    candidates = find_scrobbler_logs()
    
    if len(candidates) == 0:
        return None
    elif len(candidates) == 1:
        return candidates[0]
    else:
        print("Multiple .scrobbler.log files found:")
        for i, c in enumerate(candidates, 1):
            print(f"  [{i}] {c}")
        
        try:
            choice = input("Choose [1]: ").strip()
            idx = int(choice) - 1 if choice.isdigit() else 0
            idx = max(0, min(idx, len(candidates) - 1))
            return candidates[idx]
        except (ValueError, KeyboardInterrupt, EOFError):
            return candidates[0]
