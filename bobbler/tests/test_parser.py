"""Tests for parser module."""

import tempfile
from pathlib import Path

from bobbler.parser import parse_log, write_log, Scrobble, BAD_TIMESTAMP


def test_parse_basic_log():
    """Test parsing a basic log file."""
    content = """#AUDIOSCROBBLER/1.1
#TZ/UNKNOWN
#CLIENT/Rockbox .scrobbler.log
#ARTIST	#ALBUM	#TITLE	#TRACKNUM	#LENGTH	#RATING	#TIMESTAMP	#MUSICBRAINZ_TRACKID
Artist1	Album1	Track1	1	180	L	1700000000	
Artist2	Album2	Track2	2	200	L	1700000200	
"""
    
    with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.log') as f:
        f.write(content)
        log_path = Path(f.name)
    
    try:
        scrobbles = parse_log(log_path)
        assert len(scrobbles) == 2
        assert scrobbles[0].artist == "Artist1"
        assert scrobbles[0].timestamp == 1700000000
        assert scrobbles[1].artist == "Artist2"
    finally:
        log_path.unlink()


def test_bad_timestamp_detection():
    """Test detection of bad timestamps (pre-2001)."""
    content = """#AUDIOSCROBBLER/1.1
#TZ/UNKNOWN
Artist1	Album1	Track1	1	180	L	900000000	
Artist2	Album2	Track2	2	200	L	1700000000	
"""
    
    with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.log') as f:
        f.write(content)
        log_path = Path(f.name)
    
    try:
        scrobbles = parse_log(log_path)
        assert len(scrobbles) == 2
        assert scrobbles[0].bad_date is True  # 900000000 is before 2001
        assert scrobbles[1].bad_date is False
        assert scrobbles[0].is_eligible() is False
        assert scrobbles[1].is_eligible() is True
    finally:
        log_path.unlink()


def test_album_run_detection():
    """Test detection of consecutive album plays."""
    # Create three consecutive tracks from same album
    base_ts = 1700000000
    content = f"""#AUDIOSCROBBLER/1.1
Artist1	Album1	Track1	1	180	L	{base_ts}	
Artist1	Album1	Track2	2	180	L	{base_ts + 180}	
Artist1	Album1	Track3	3	180	L	{base_ts + 360}	
"""
    
    with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.log') as f:
        f.write(content)
        log_path = Path(f.name)
    
    try:
        scrobbles = parse_log(log_path)
        assert len(scrobbles) == 3
        # All should be in the same run
        assert scrobbles[0].run_id is not None
        assert scrobbles[0].run_id == scrobbles[1].run_id
        assert scrobbles[1].run_id == scrobbles[2].run_id
    finally:
        log_path.unlink()


def test_overlap_detection():
    """Test detection of overlapping tracks."""
    base_ts = 1700000000
    # Second track starts before first ends
    content = f"""#AUDIOSCROBBLER/1.1
Artist1	Album1	Track1	1	180	L	{base_ts}	
Artist2	Album2	Track2	2	200	L	{base_ts + 100}	
"""
    
    with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.log') as f:
        f.write(content)
        log_path = Path(f.name)
    
    try:
        scrobbles = parse_log(log_path)
        assert len(scrobbles) == 2
        assert scrobbles[0].overlap is True
        assert scrobbles[1].overlap is True
    finally:
        log_path.unlink()


def test_skip_rating_eligibility():
    """Test that 'S' rated tracks are not eligible."""
    content = """#AUDIOSCROBBLER/1.1
Artist1	Album1	Track1	1	180	S	1700000000	
Artist2	Album2	Track2	2	200	L	1700000200	
"""
    
    with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.log') as f:
        f.write(content)
        log_path = Path(f.name)
    
    try:
        scrobbles = parse_log(log_path)
        assert len(scrobbles) == 2
        assert scrobbles[0].is_eligible() is False  # S rating
        assert scrobbles[1].is_eligible() is True
    finally:
        log_path.unlink()


def test_write_log():
    """Test writing scrobbles back to log file."""
    scrobbles = [
        Scrobble(
            artist="Artist1", album="Album1", track="Track1",
            track_num=1, duration=180, rating="L", timestamp=1700000000,
            mbid="", file_idx=0, original_ts=1700000000
        ),
        Scrobble(
            artist="Artist2", album="Album2", track="Track2",
            track_num=2, duration=200, rating="L", timestamp=1700000200,
            mbid="", file_idx=1, original_ts=1700000200
        ),
    ]
    
    with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.log') as f:
        log_path = Path(f.name)
    
    try:
        write_log(log_path, scrobbles)
        
        # Read it back
        parsed = parse_log(log_path)
        assert len(parsed) == 2
        assert parsed[0].artist == "Artist1"
        assert parsed[1].artist == "Artist2"
    finally:
        log_path.unlink()


if __name__ == "__main__":
    test_parse_basic_log()
    test_bad_timestamp_detection()
    test_album_run_detection()
    test_overlap_detection()
    test_skip_rating_eligibility()
    test_write_log()
    print("All parser tests passed!")
