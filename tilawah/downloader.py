"""Resumable, polite downloader with real progress bars (stdlib only).

- Skips files that already exist with a plausible size (>32KB).
- Resumes partial files with HTTP Range (server sends Accept-Ranges: bytes).
- One connection at a time + small delay between files; never parallel-hammer.
- Progress callback receives (downloaded_bytes, total_bytes_or_0).
"""

import os
import time
import urllib.request
from pathlib import Path

from . import api

UA = api.UA
GAP_BETWEEN_FILES = 0.25
CHUNK = 64 * 1024
MIN_VALID = 32 * 1024


class DownloadError(Exception):
    pass


class Cancelled(Exception):
    """Raised by progress callbacks to abort a download mid-file.

    The partial stays on disk as <dest>.part so the next attempt resumes via
    Range. It is never left at the final name: a half-written surah that looks
    complete is worse than no file, because every later check believes it.
    """


def _local_name(download_dir, reciter_name, surah_number):
    safe = "".join(c if (c.isalnum() or c in " -_") else "_" for c in reciter_name).strip()
    return Path(str(download_dir)).expanduser() / safe / f"{int(surah_number):03d}.mp3"


def already_cached(path):
    """True only for a download that finished.

    The final name is written by an atomic rename at the end of fetch(), so
    its existence is the proof. Size is still checked as a floor against
    files left by older versions, which wrote partials straight to this name.
    """
    try:
        return Path(path).stat().st_size > MIN_VALID
    except OSError:
        return False


def fetch(url, dest, progress=None, timeout=30, force=False):
    """Download one URL to dest with resume. Returns dest path.

    Bytes go to <dest>.part and are renamed into place only once the transfer
    completes, so an interrupted download can never be mistaken for a finished
    one. force=True re-downloads even when the final file is present, which is
    how a file left truncated by an older version gets repaired.
    """
    dest = Path(dest)
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if already_cached(dest) and not force:
        if progress:
            sz = dest.stat().st_size
            progress(sz, sz)
        return dest
    start = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    if start:
        req.add_header("Range", f"bytes={start}-")
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except Exception as e:
        raise DownloadError(f"download failed for {url}: {e}")
    total = resp.headers.get("Content-Length")
    total = (int(total) + start) if total else 0
    mode = "ab" if start and resp.status == 206 else "wb"
    if mode == "wb":
        start = 0
    downloaded = start
    try:
        with open(part, mode) as fh:
            while True:
                try:
                    chunk = resp.read(CHUNK)
                except Exception as e:
                    raise DownloadError(f"download interrupted for {url}: {e}")
                if not chunk:
                    break
                fh.write(chunk)
                downloaded += len(chunk)
                if progress:
                    progress(downloaded, total)
    finally:
        try:
            resp.close()
        except Exception:
            pass
    try:
        final = part.stat().st_size
    except OSError:
        final = 0
    if final <= MIN_VALID:
        try:
            os.remove(part)  # error page, never audio: must not poison resumes
        except OSError:
            pass
        raise DownloadError(f"downloaded file too small, likely an error page: {url}")
    if total and final < total:
        # Short read that still ended cleanly. Keep the partial for the next
        # resume, but do not promote it: that is the bug this guards against.
        raise DownloadError(
            f"download incomplete ({final} of {total} bytes): {url}")
    os.replace(part, dest)
    return dest


def download_surah(server, reciter_name, surah_number, download_dir, progress=None):
    url = api.audio_url(server, surah_number)
    dest = _local_name(download_dir, reciter_name, surah_number)
    time.sleep(GAP_BETWEEN_FILES)
    return fetch(url, dest, progress=progress)


def download_reciter(reciter, moshaf_index, download_dir, progress=None, only=()):
    """Download a whole reciter/moshaf (or a subset `only` of surah numbers)."""
    moshaf = reciter["moshaf"][moshaf_index]
    surahs = [s for s in api.available_surahs(moshaf) if (not only or s in set(only))]
    results = []
    for i, s in enumerate(surahs):
        def cb(d, t, i=i, s=s):
            if progress:
                progress(s, i, len(surahs), d, t)
        try:
            results.append(str(download_surah(
                moshaf["server"], reciter["name"], s, download_dir, progress=cb)))
        except DownloadError as e:
            results.append(f"ERROR {s}: {e}")
    return results


def bar(downloaded, total, width=24):
    if not total:
        return "[" + "?" * width + "]"
    fill = int(width * downloaded / total)
    return "[" + "#" * fill + "-" * (width - fill) + "]"
