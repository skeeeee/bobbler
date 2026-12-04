"""Command-line interface for bobbler."""

import argparse
import logging
import sys
import time
from pathlib import Path

from .config import Config
from .drives import find_single_log, find_external_drives
from .lastfm import create_client, LastFmError
from .parser import parse_log, Scrobble
from .utils import timestamp_to_string, validate_timezone_offset, chunk_list


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def resolve_log_path(args) -> Path:
    """Resolve the log file path from args or auto-detection."""
    if args.path:
        p = Path(args.path)
        if not p.exists():
            logger.error(f"File not found: {p}")
            sys.exit(1)
        return p
    
    logger.info("Searching for .scrobbler.log on external drives...")
    log = find_single_log()
    
    if log:
        logger.info(f"Found: {log}")
        return log
    
    drives = find_external_drives()
    if drives:
        logger.warning(f"No .scrobbler.log found on: {', '.join(str(d) for d in drives)}")
    else:
        logger.warning("No external drives detected.")
    
    print("Use -p <path> to specify the file manually.")
    sys.exit(1)


def print_preview(scrobbles: list[Scrobble], tz: int, limit: int = 10):
    """Print a preview of scrobbles to be submitted."""
    eligible = [s for s in scrobbles if s.is_eligible()]
    
    if not eligible:
        print("No eligible scrobbles.")
        return
    
    print(f"\n{'─' * 84}")
    print(f"  {'ARTIST':<26} {'TRACK':<28} {'STORED (UTC)':<22} {'SUBMITTED AS (UTC)'}")
    print(f"{'─' * 84}")
    
    # Show first and last entries if too many
    if len(eligible) > limit:
        show = eligible[:limit // 2] + [None] + eligible[-(limit // 2):]
    else:
        show = eligible
    
    for s in show:
        if s is None:
            print(f"  {'···':^82}")
            continue
        
        stored = timestamp_to_string(s.timestamp)
        submitted = timestamp_to_string(s.timestamp - tz * 3600)
        diff = f" (−{tz}h)" if tz > 0 else (f" (+{abs(tz)}h)" if tz < 0 else "")
        print(f"  {s.artist[:25]:<26} {s.track[:27]:<28} {stored}  {submitted}{diff}")
    
    print(f"{'─' * 84}")
    
    bad = sum(1 for s in scrobbles if s.bad_date)
    skip = sum(1 for s in scrobbles if s.rating == "S")
    
    print(f"  {len(eligible)} eligible  ·  {bad} bad-date excluded  ·  {skip} skipped excluded")
    if tz != 0:
        print(f"  TZ adjustment: UTC{tz:+d} → timestamps shifted by {-tz:+d}h before submit")
    print()


def submit_scrobbles(
    scrobbles: list[Scrobble],
    config: Config,
    tz_offset: int,
    username: str = None,
    password: str = None
) -> tuple[int, int]:
    """
    Submit scrobbles to Last.fm.
    
    Returns (accepted_count, failed_count)
    """
    client = create_client()
    
    # Get credentials
    username = username or config.get_username()
    password = password or config.get_password()
    
    if not username or not password:
        logger.error("No credentials available")
        sys.exit(1)
    
    # Authenticate
    try:
        logger.info("Authenticating with Last.fm...")
        session_key = client.get_session(username, password)
    except LastFmError as e:
        logger.error(f"Authentication failed: {e}")
        sys.exit(1)
    
    # Filter eligible scrobbles
    eligible = [s for s in scrobbles if s.is_eligible()]
    
    if not eligible:
        logger.warning("No eligible scrobbles to submit")
        return 0, 0
    
    # Submit in batches
    BATCH_SIZE = 50
    total_accepted = 0
    total_failed = 0
    all_errors = []
    
    batches = list(chunk_list(eligible, BATCH_SIZE))
    
    for i, batch in enumerate(batches):
        # Convert to dict format for API
        batch_data = [
            {
                "artist": s.artist,
                "track": s.track,
                "album": s.album,
                "timestamp": s.timestamp,
                "duration": s.duration
            }
            for s in batch
        ]
        
        try:
            accepted, failed, errors = client.submit_batch(batch_data, session_key, tz_offset)
            total_accepted += accepted
            total_failed += failed
            all_errors.extend(errors)
            
            processed = min((i + 1) * BATCH_SIZE, len(eligible))
            print(f"\r  Submitted {processed}/{len(eligible)}...", end="", flush=True)
            
        except Exception as e:
            logger.error(f"Batch submission failed: {e}")
            total_failed += len(batch)
            all_errors.append(f"Batch failed: {e}")
    
    print()
    
    if all_errors:
        print("\nIssues encountered:")
        for err in all_errors[:10]:
            print(err)
        if len(all_errors) > 10:
            print(f"...and {len(all_errors) - 10} more")
    
    return total_accepted, total_failed


def do_fix(
    scrobbles: list[Scrobble],
    config: Config,
    wrong_tz: int,
    correct_tz: int,
    username: str = None,
    password: str = None
):
    """Fix wrongly-submitted scrobbles by deleting and resubmitting."""
    client = create_client()
    
    # Get credentials
    username = username or config.get_username()
    password = password or config.get_password()
    
    if not username or not password:
        logger.error("No credentials available")
        sys.exit(1)
    
    # Authenticate
    try:
        session_key = client.get_session(username, password)
    except LastFmError as e:
        logger.error(f"Authentication failed: {e}")
        sys.exit(1)
    
    eligible = [s for s in scrobbles if s.is_eligible()]
    
    if not eligible:
        print("No eligible scrobbles in log.")
        return
    
    # Calculate wrong timestamps
    wrong_entries = [
        {
            "artist": s.artist,
            "track": s.track,
            "album": s.album,
            "duration": s.duration,
            "timestamp": s.timestamp,
            "wrong_ts": s.timestamp - wrong_tz * 3600
        }
        for s in eligible
    ]
    
    from_ts = min(e["wrong_ts"] for e in wrong_entries) - 60
    to_ts = max(e["wrong_ts"] for e in wrong_entries) + 60
    
    print(f"\nFetching your Last.fm scrobbles between:")
    print(f"  {timestamp_to_string(from_ts)} UTC")
    print(f"  {timestamp_to_string(to_ts)} UTC")
    
    try:
        lfm_scrobbles = client.fetch_recent_tracks(username, session_key, from_ts, to_ts)
    except Exception as e:
        logger.error(f"Failed to fetch scrobbles: {e}")
        return
    
    print(f"  Found {len(lfm_scrobbles)} scrobbles on Last.fm in that range.")
    
    # Match entries
    to_delete = []
    for entry in wrong_entries:
        for lfm in lfm_scrobbles:
            if (lfm["artist"].lower() == entry["artist"].lower() and
                lfm["track"].lower() == entry["track"].lower() and
                abs(lfm["timestamp"] - entry["wrong_ts"]) <= 30):
                to_delete.append({
                    "artist": lfm["artist"],
                    "track": lfm["track"],
                    "album": lfm["album"],
                    "timestamp": lfm["timestamp"],
                    "correct_ts": entry["timestamp"] - correct_tz * 3600,
                    "duration": entry["duration"]
                })
                break
    
    if not to_delete:
        print("\nNo matching scrobbles found on Last.fm.")
        print("They may have already been removed, or the wrong-tz value doesn't match.")
        return
    
    print(f"\n  {len(to_delete)} matching scrobbles found to fix.")
    print(f"  Wrong  tz: UTC{wrong_tz:+d}  →  submitted as: {timestamp_to_string(to_delete[0]['timestamp'])} UTC")
    print(f"  Correct tz: UTC{correct_tz:+d}  →  will submit as: {timestamp_to_string(to_delete[0]['correct_ts'])} UTC")
    print()
    
    # Show sample
    print("  Sample (first 5):")
    for e in to_delete[:5]:
        print(f"    {e['artist'][:25]:<25} {e['track'][:30]:<30} "
              f"{timestamp_to_string(e['timestamp'])} → {timestamp_to_string(e['correct_ts'])}")
    if len(to_delete) > 5:
        print(f"    … and {len(to_delete) - 5} more")
    print()
    
    try:
        confirm = input(f"Delete {len(to_delete)} scrobbles from Last.fm and resubmit? [y/N] ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return
    
    if confirm != "y":
        print("Cancelled.")
        return
    
    # Delete phase
    print("\nDeleting...")
    deleted, failed = 0, 0
    
    for i, e in enumerate(to_delete):
        try:
            ok = client.delete_scrobble(e["artist"], e["track"], e["timestamp"], session_key)
            if ok:
                deleted += 1
            else:
                failed += 1
        except Exception:
            failed += 1
        
        print(f"\r  [{deleted + failed}/{len(to_delete)}] deleted={deleted} failed={failed}",
              end="", flush=True)
        time.sleep(0.1)
    
    print()
    
    if deleted == 0:
        print("No scrobbles were deleted.")
        print("Check that your account has the 'library.removeScrobble' permission enabled.")
        return
    
    print(f"\n  Deleted {deleted} scrobbles.")
    
    # Resubmit phase
    print("Resubmitting with correct timestamps...")
    resubmit_data = [
        {
            "artist": e["artist"],
            "track": e["track"],
            "album": e["album"],
            "timestamp": e["correct_ts"],
            "duration": e["duration"]
        }
        for e in to_delete
    ]
    
    ok, fail, all_errors = 0, 0, []
    BATCH_SIZE = 50
    
    for i in range(0, len(resubmit_data), BATCH_SIZE):
        batch = resubmit_data[i:i + BATCH_SIZE]
        try:
            a, f, errs = client.submit_batch(batch, session_key, tz=0)
            ok += a
            fail += f
            all_errors.extend(errs)
        except Exception as ex:
            fail += len(batch)
            all_errors.append(f"Batch failed: {ex}")
        
        print(f"\r  [{min(i + BATCH_SIZE, len(resubmit_data))}/{len(resubmit_data)}] submitted",
              end="", flush=True)
        time.sleep(0.1)
    
    print()
    print(f"\n{ok} resubmitted, {fail} failed.")
    
    if all_errors:
        print("Issues:")
        for e in all_errors[:10]:
            print(f"  {e}")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="bobbler",
        description="iPod .scrobbler.log → Last.fm submission tool"
    )
    parser.add_argument("-p", "--path", metavar="FILE", help="Path to .scrobbler.log")
    parser.add_argument("-e", "--edit", action="store_true", help="Open the GUI editor")
    parser.add_argument("--tz", type=int, default=None, metavar="OFFSET",
                       help="Timezone offset (e.g. 8 = UTC+8)")
    parser.add_argument("--dry-run", action="store_true", help="Preview without submitting")
    parser.add_argument("--username", default=None)
    parser.add_argument("--password", default=None)
    parser.add_argument("--save-creds", action="store_true",
                       help="Save credentials and exit")
    parser.add_argument("--keep", action="store_true",
                       help="Keep log file after submitting")
    parser.add_argument("--fix", action="store_true",
                       help="Delete wrongly-submitted scrobbles and resubmit correctly")
    parser.add_argument("--wrong-tz", type=int, default=None, metavar="OFFSET",
                       help="The wrong TZ offset used when submitting (required with --fix)")
    
    args = parser.parse_args()
    
    # Save credentials mode
    if args.save_creds:
        config = Config()
        config.prompt_and_save()
        return
    
    # Load config
    config = Config()
    if not config.has_credentials():
        config.prompt_and_save()
    
    # Get timezone offset
    if args.tz is not None:
        if not validate_timezone_offset(args.tz):
            logger.error(f"Invalid timezone offset: {args.tz}. Must be between -12 and +14.")
            sys.exit(1)
        tz = args.tz
    else:
        tz = config.get_tz_offset()
    
    # Resolve log file
    log_path = resolve_log_path(args)
    
    # Parse log
    logger.info(f"Parsing {log_path}...")
    try:
        scrobbles = parse_log(log_path)
    except Exception as e:
        logger.error(f"Failed to parse log: {e}")
        sys.exit(1)
    
    # GUI mode
    if args.edit:
        from .gui import launch_gui
        launch_gui(scrobbles, config, tz, log_path, args.keep)
        return
    
    # Print stats
    eligible = [s for s in scrobbles if s.is_eligible()]
    bad_dates = sum(1 for s in scrobbles if s.bad_date)
    
    print(f"\n  File     : {log_path}")
    print(f"  Entries  : {len(scrobbles)} total  ·  {bad_dates} bad-date")
    print(f"  Eligible : {len(eligible)}")
    print(f"  TZ offset: UTC{tz:+d}")
    
    if not eligible:
        print("\nNothing to submit.")
        return
    
    # Dry run mode
    if args.dry_run:
        print_preview(scrobbles, tz)
        print("Dry run — nothing submitted.")
        return
    
    # Fix mode
    if args.fix:
        if args.wrong_tz is None:
            print("--fix requires --wrong-tz <offset> (the offset that was wrongly used before).")
            print("Example: bobbler --fix --wrong-tz 0 --tz 8")
            return
        
        do_fix(scrobbles, config, args.wrong_tz, tz, args.username, args.password)
        return
    
    # Confirm submission
    try:
        confirm = input(f"Submit {len(eligible)} scrobbles to Last.fm? [y/N] ").strip().lower()
        if confirm != "y":
            return
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return
    
    # Submit
    accepted, failed = submit_scrobbles(scrobbles, config, tz, args.username, args.password)
    print(f"{accepted} accepted, {failed} rejected.")
    
    # Delete log if successful and not --keep
    if accepted > 0 and not args.keep:
        try:
            answer = input(f"Delete {log_path.name} from the iPod? [y/N] ").strip().lower()
            if answer == "y":
                if log_path.exists():
                    log_path.unlink()
                    print(f"Deleted {log_path.name}.")
                else:
                    print(f"{log_path.name} no longer exists.")
        except (KeyboardInterrupt, EOFError):
            pass
        except OSError as e:
            logger.error(f"Could not delete {log_path.name}: {e}")


def cli():
    """Entry point for console script."""
    main()


if __name__ == "__main__":
    main()
