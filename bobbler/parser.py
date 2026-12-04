"""Parser for iPod .scrobbler.log files."""

from dataclasses import dataclass
from pathlib import Path


# Unix timestamp for 2001-01-01 00:00:00 UTC (iPod epoch)
BAD_TIMESTAMP = 978307200
# Maximum gap in seconds between consecutive tracks to consider them a "run"
RUN_DELTA_SECONDS = 65


@dataclass
class Scrobble:
    """A single scrobble entry from the log."""
    artist: str
    album: str
    track: str
    track_num: int
    duration: int
    rating: str
    timestamp: int
    mbid: str
    file_idx: int
    original_ts: int
    edited: bool = False
    overlap: bool = False
    bad_date: bool = False
    run_id: int | None = None
    
    def is_eligible(self) -> bool:
        """Check if this scrobble is eligible for submission."""
        return not self.bad_date and self.rating != "S"
    
    def to_log_line(self) -> str:
        """Convert back to log file format."""
        return (f"{self.artist}\t{self.album}\t{self.track}\t{self.track_num}\t"
                f"{self.duration}\t{self.rating}\t{self.timestamp}\t{self.mbid}")


def parse_log(path: Path) -> list[Scrobble]:
    """
    Parse a .scrobbler.log file into Scrobble objects.
    
    Also detects album runs and overlapping entries.
    """
    rows = []
    
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#") or not line.strip():
                continue
            
            parts = line.split("\t")
            if len(parts) < 7:
                continue
            
            try:
                ts = int(parts[6])
            except ValueError:
                continue
            
            rows.append(Scrobble(
                artist=parts[0],
                album=parts[1],
                track=parts[2],
                track_num=int(parts[3]) if parts[3].isdigit() else 0,
                duration=int(parts[4]) if parts[4].isdigit() else 0,
                rating=parts[5],
                timestamp=ts,
                mbid=parts[7] if len(parts) > 7 else "",
                file_idx=len(rows),
                original_ts=ts,
                bad_date=ts < BAD_TIMESTAMP
            ))
    
    return _detect_album_runs(rows)


def _detect_album_runs(rows: list[Scrobble]) -> list[Scrobble]:
    """
    Detect consecutive album plays (runs) and overlapping entries.
    
    A "run" is consecutive tracks from the same album played in order
    with timestamps matching their durations.
    """
    # Reset run detection flags
    for r in rows:
        r.run_id = None
        r.overlap = False
        r.bad_date = r.timestamp < BAD_TIMESTAMP
    
    # Group tracks by (artist, album, track_num) for fast lookup
    by_key = {}
    for r in rows:
        key = (r.artist, r.album, r.track_num)
        by_key.setdefault(key, []).append(r)
    
    # Find album runs using chain detection
    visited = set()
    run_counter = 0
    
    for anchor in sorted(rows, key=lambda r: r.timestamp):
        if id(anchor) in visited:
            continue
        
        # Check if this track has a predecessor in the album
        prev_key = (anchor.artist, anchor.album, anchor.track_num - 1)
        has_predecessor = any(
            id(p) not in visited and 
            abs(p.timestamp + p.duration - anchor.timestamp) <= RUN_DELTA_SECONDS
            for p in by_key.get(prev_key, [])
        )
        
        if has_predecessor:
            continue  # Not the start of a chain
        
        # Build chain forward
        chain = [anchor]
        visited.add(id(anchor))
        current = anchor
        
        while True:
            next_key = (current.artist, current.album, current.track_num + 1)
            best_candidate = None
            best_delta = float("inf")
            
            for candidate in by_key.get(next_key, []):
                if id(candidate) in visited:
                    continue
                
                delta = abs(candidate.timestamp - (current.timestamp + current.duration))
                if delta <= RUN_DELTA_SECONDS and delta < best_delta:
                    best_candidate = candidate
                    best_delta = delta
            
            if not best_candidate:
                break
            
            visited.add(id(best_candidate))
            chain.append(best_candidate)
            current = best_candidate
        
        # Mark the chain with a run ID if it has multiple tracks
        if len(chain) > 1:
            for r in chain:
                r.run_id = run_counter
            run_counter += 1
    
    # Detect overlapping entries (track ends after next track starts)
    by_ts = sorted(rows, key=lambda r: r.timestamp)
    for i in range(len(by_ts) - 1):
        if by_ts[i].timestamp + by_ts[i].duration > by_ts[i + 1].timestamp:
            by_ts[i].overlap = True
            by_ts[i + 1].overlap = True
    
    return rows


def write_log(path: Path, rows: list[Scrobble]):
    """Write scrobbles back to a .scrobbler.log file."""
    header = (
        "#AUDIOSCROBBLER/1.1\n"
        "#TZ/UNKNOWN\n"
        "#CLIENT/Rockbox .scrobbler.log\n"
        "#ARTIST\t#ALBUM\t#TITLE\t#TRACKNUM\t#LENGTH\t#RATING\t#TIMESTAMP\t#MUSICBRAINZ_TRACKID\n"
    )
    
    lines = [r.to_log_line() for r in sorted(rows, key=lambda x: x.file_idx)]
    
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines) + "\n")
