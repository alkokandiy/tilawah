# What changed in tilawah, 22 December 2026

Written after three independent audits of the code — correctness, interface,
and packaging — and the repairs that followed. The guiding rule was the
owner's: **do not shrink a claim to fit the code; raise the code to meet the
claim.**

Nothing here is committed yet.

---

## Why it needed this

tilawah was built in two sessions in September 2026 by `muse-spark-1.3`, a
free contributor model, at `xhigh` effort. It worked, and the shape of it was
good. What a cheap model leaves behind is not broken architecture — it is a
layer of claims the code never quite honoured: numbers that disagreed with
the lists they counted, keys documented in four places and bound to something
else, an installer whose one-line form could not install.

## The three that would have cost real data

**A truncated download was permanently mistaken for a finished one.**
`already_cached()` returned true for any file over 32 KB, and `fetch()`
consulted it *before* the resume logic could run. Cancel a surah after 32 KB
and the partial file sat at the real filename for good: the downloader
skipped it as cached, the player played it, mpv hit EOF in seconds, and the
interface said "file may be broken, D re-saves it" — whereupon `D` refused,
because it also believed the file was saved. The only exit was deleting it by
hand. The docstring three lines above described the correct behaviour, which
the code did not implement.

Now the bytes go to `<name>.mp3.part` and are renamed into place only once the
transfer completes, with a `Content-Length` check so that a clean-but-short
read cannot be promoted either. `force=True` repairs a file an older version
already poisoned.

**Resume saved zero, every time.** `stop()` called `backend.stop()` before
`_save_pos()`, so the position was read after the thing holding it had
stopped. This was not theoretical: seven of the nine rows in the owner's live
database were `0.0`. The two that worked are the ones that go through
`next()`, which saves while audio is still playing. The fix is a one-line
swap.

**"Download before play" downloaded, then streamed anyway.** The fetch worker
never recorded where the file landed, so the track's filepath stayed empty and
playback went back over the network. The user waited for a full download, paid
for the bytes twice, and the interface reported `- stream`. It also meant the
loudness-reactive visualiser — real EBU R128, the best thing in the program —
almost never ran, because it needs a local file.

## The claims, made true

**"Top 20" was fifteen.** The list held 15 names and called itself 20 in four
separate places. Rather than relabel it 15, five reciters were added, each one
checked against the live catalogue for an exact spelling and all 114 surahs:
Mahmoud Khalil Al-Hussary, Mohammed Ayyub, Hani Arrifai, Khalifa Altunaiji,
Khaled Al-Qahtani. Al-Hussary's absence from a Qur'an player was the notable
one.

**"242 reciters" was already stale.** The number was frozen into three
user-facing strings. The API now serves 246. The interface counts instead of
asserting, so it cannot go wrong again. The same was done for the shelf, which
said "40-track" over 36 entries.

**The advertised one-liner installed nothing.** `packaging/install.sh` ran
`sudo apt install ./tilawah-latest.deb` with no `-y`, and because the script
is delivered through `curl | sh`, its stdin is the pipe at EOF — apt's
confirmation prompt read EOF and aborted. Everyone who ran the command in the
README got nothing. It now passes `-y` and `DEBIAN_FRONTEND=noninteractive`,
downloads into `mktemp -d` rather than a fixed world-writable path, selects
the asset by name instead of taking `[0]`, and prints a readable message on a
GitHub rate limit instead of a Python traceback.

**Three of six platform setup scripts could not work at all.** Arch, Fedora
and macOS each ran `pip3 install --user`, which PEP 668 systems refuse with
`error: externally-managed-environment`. All three use `pipx` now, with
`--break-system-packages` only as a last-resort fallback. Fedora additionally
enables RPM Fusion before reaching for mpv and ffmpeg, and degrades with an
explanation rather than aborting.

**The Homebrew formula did not exist.** The README had a section headed
"macOS (Homebrew)" and the portfolio repeated it, but there was no `.rb` file
anywhere — the script only used brew for the three media dependencies. There
is now a real formula with the standard Python virtualenv pattern, mpv,
yt-dlp and ffmpeg as recommended dependencies, and a `test do` block whose
three commands were each run before being written. Its `sha256` is the actual
v1.8.7 release tarball, computed and then verified against a second download.

**The release pipeline published an untested package.** The build job built a
`.deb` with `dpkg-buildpackage`; the publish job independently built a
*different* `.deb` with a different file layout and the same name. What users
installed from APT was never the artifact that had been tested — and the
`dpkg-buildpackage` one was not shipping the man page at all. There is one
builder now, and the publish job downloads and indexes the exact file the
build job released.

## The interface

**WASD was advertised in four places and could not work.** In the Reciters
panel `w`, `a` and `d` were each bound to switch-narration, save-reciter and
save-surah *before* they could act as movement — so a WASD user could never
cross from the reciter column into the surah column at all. Both save
shortcuts were redundant, since `D` already opens a save centre offering this
surah, the whole reciter, Juz 30 and all top picks. They are gone, narration
moved to `N`, and the keys the footer promises now move.

**The help overlay hid the quit key.** On an 80×24 terminal only 18 of 31
rows fitted, and the ones below the fold included `q`, `?` and the sleep
timer. A help screen that cannot tell you how to leave is the one screen that
must never truncate. It scrolls now, with `j`/`k` and a position indicator.

**Cursors walked off the end of every list.** Each was `max(0, sel + dy)` with
no upper bound, so holding `j` carried the selection past the last row: the
`>` marker vanished and Enter acted on whatever had been highlighted last. All
of them are clamped to their list's real length.

**Below 20×15 the panels drew past the bottom of the screen.** Nothing
crashed, because every `addstr` is wrapped in `except curses.error` — the
content simply disappeared and the player looked broken. It now says
"terminal too small, need 20x15, have 40x10". Verified across 280 paints at
seven sizes with zero out-of-bounds writes.

**The Arabic surah names finally reach the screen.** They had been sitting in
`surahs.py` since the beginning and were never displayed. They appear beside
the transliteration wherever the column measurably fits, which includes 80
columns:

```
> 001 - Al-Fatihah  الفاتحة
  002 - Al-Baqarah  البقرة
```

## Tests

60 before, 73 now. The 13 added were each checked in both directions — run
against the original code they fail, with messages like
`AssertionError: 0.0 != 93.5` and `DownloadError not raised`; against the
repaired code they pass. The pre-existing 60 passed before and after every one
of these fixes, which is precisely why none of this was caught earlier.

## Still open

- The formula has never been evaluated by Homebrew itself. `ruby -c` checks
  syntax only. Run `brew audit --strict --online` and `brew test` before
  relying on it.
- The release workflow has not run. The YAML is valid and every `run:` block
  passes `bash -n`, but `gh release download`, the Pages deploy and the
  post-deploy check need a real tag push.
- The Fedora, Arch and macOS scripts are untested on those systems.
- Four shelf entries are missing (indices 33, 35, 38 and 40). They are real
  YouTube IDs from a personal playlist and cannot be invented; re-running
  `tilawah get-playlist <url>` would recover them.
- `debian/changelog` still carries `tilawah@example.invalid` in 28 historical
  entries. Left alone deliberately: changelog trailers record who made each
  entry, and Debian does not require them to match the maintainer.
