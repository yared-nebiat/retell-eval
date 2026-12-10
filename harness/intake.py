"""Copy your newest Sound Recorder recording into a case folder.

    python harness/intake.py <case_id> [--replace] [--source <folder>]
    python harness/intake.py --status

- Takes the newest audio file (by modified time) in the Sound Recorder folder: your Documents
  folder + "Sound Recordings" (here C:\\Users\\<you>\\OneDrive\\Documents\\Sound Recordings, since
  Documents is redirected to OneDrive). --source overrides it.
- Copies it to cases/<case_id>/audio.<ext> (audio.m4a for Sound Recorder). Refuses if the case
  already has audio, unless --replace (which removes the old audio.* first).
- Prints the source name and time, size, duration, and SHA-256; warns if the recording is old or
  if another case already has the same bytes.
- Only touches cases/<case_id>/audio.*. Never reads or writes expected.json, never runs the app.
"""

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

EVAL_ROOT = Path(__file__).resolve().parent.parent
CASES = EVAL_ROOT / "cases"
AUDIO_EXTS = {".m4a", ".mp4", ".mp3", ".wav", ".webm", ".ogg", ".flac", ".aac"}
OLD_AFTER_MIN = 30


def recorder_folder():
    """Documents folder (as Windows has it, incl. OneDrive redirection) + 'Sound Recordings'."""
    candidates = []
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
        docs = os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0])
        candidates.append(Path(docs) / "Sound Recordings")
    except (ImportError, OSError):
        pass
    home = Path.home()
    candidates += [home / "OneDrive" / "Documents" / "Sound Recordings", home / "Documents" / "Sound Recordings"]
    for c in candidates:
        if c.is_dir():
            return c
    sys.exit("error: can't find the Sound Recordings folder; pass --source <folder>")


def duration_sec(path):
    """Duration via ffprobe; for .m4a/.mp4 falls back to the file's mvhd header."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, timeout=30)
        if out.returncode == 0 and out.stdout.strip():
            return float(out.stdout.strip())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    if path.suffix.lower() in (".m4a", ".mp4"):
        data = path.read_bytes()
        i = data.find(b"mvhd")
        if i > 0:
            version = data[i + 4]
            if version == 1:
                scale, dur = struct.unpack(">IQ", data[i + 24:i + 36])
            else:
                scale, dur = struct.unpack(">II", data[i + 16:i + 24])
            if scale and dur:  # Sound Recorder files store 0 here: report unknown, not 0 s
                return dur / scale
    return None


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def case_audio(case_dir):
    return sorted(p for p in case_dir.glob("audio.*") if p.suffix.lower() in AUDIO_EXTS)


def describe(path):
    d = duration_sec(path)
    size = path.stat().st_size
    return f"{size / 1024:,.0f} KB, " + (f"{d:.1f} s" if d is not None else "duration unknown")


def case_ids():
    return sorted(p.name for p in CASES.iterdir() if p.is_dir() and not p.name.startswith("_"))


def status():
    missing = []
    for cid in case_ids():
        audio = case_audio(CASES / cid)
        if not audio:
            missing.append(cid)
            print(f"  {cid:5} MISSING")
        else:
            extra = "  (more than one audio file!)" if len(audio) > 1 else ""
            print(f"  {cid:5} {audio[0].name}  {describe(audio[0])}{extra}")
    print(f"\nStill missing audio: {', '.join(missing) if missing else 'none'}")
    return 0


def intake(cid, replace, source):
    case_dir = CASES / cid
    if not (case_dir / "expected.json").is_file():
        sys.exit(f"error: no case {cid!r} (have {case_ids()})")
    folder = source or recorder_folder()
    recs = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS]
    if not recs:
        sys.exit(f"error: no recordings in {folder}")
    newest = max(recs, key=lambda p: p.stat().st_mtime)

    # Sound Recorder may still be finishing the file: wait until its size stops changing
    for _ in range(10):
        size = newest.stat().st_size
        time.sleep(0.5)
        if newest.stat().st_size == size and size > 0:
            break
    else:
        sys.exit(f"error: {newest.name} is still changing size; stop the recording and try again")

    existing = case_audio(case_dir)
    if existing and not replace:
        sys.exit(f"error: {cid} already has {', '.join(p.name for p in existing)}; use --replace to swap it")

    new_hash = sha256(newest)
    for other in case_ids():
        for p in case_audio(CASES / other):
            if other != cid and sha256(p) == new_hash:
                print(f"WARNING: these are the same bytes as cases/{other}/{p.name}")

    age_min = (time.time() - newest.stat().st_mtime) / 60
    mtime = datetime.fromtimestamp(newest.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    for p in existing:
        p.unlink()
    dest = case_dir / f"audio{newest.suffix.lower()}"
    shutil.copy2(newest, dest)
    if sha256(dest) != new_hash:
        sys.exit("error: the copy doesn't match the source; try again")

    print(f"{'Replaced' if existing else 'Copied'}: {folder / newest.name}  (recorded {mtime})")
    print(f"     -> {dest.relative_to(EVAL_ROOT)}")
    print(f"     {describe(dest)}, sha256 {new_hash[:16]}...")
    if age_min > OLD_AFTER_MIN:
        print(f"WARNING: this recording is {age_min:.0f} minutes old. Is it the one you just made?")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("case", nargs="?", help="case id, e.g. c01")
    ap.add_argument("--replace", action="store_true", help="replace the case's existing audio")
    ap.add_argument("--source", type=Path, help="folder to take the newest recording from")
    ap.add_argument("--status", action="store_true", help="list each case's audio and which are missing")
    a = ap.parse_args(argv)
    if a.status:
        return status()
    if not a.case:
        ap.error("give a case id, or --status")
    return intake(a.case, a.replace, a.source)


if __name__ == "__main__":
    sys.exit(main())
