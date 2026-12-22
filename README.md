# Tilawah — terminal-native Qur'an audio player

Stream or play offline 114 surahs from a Top-15 menu of the most-listened
reciters, keep a personal shelf downloaded from YouTube, set a sleep timer —
all in one terminal binary with an Islamic-geometric ambient visual.
No daemon, no heavy dependencies: Python 3.10+ standard library does the
work; `mpv` / `yt-dlp` / `ffmpeg` plug in when present. Saved tracks get a
real rhythm-reactive pulse visualizer (loudness-scanned per file).

## Install — pick your OS

### Debian / Ubuntu / Kali / Mint / Pop!_OS (recommended)

Two lines:
```bash
echo "deb [trusted=yes] https://alkokandiy.github.io/tilawah/ ./" \
  | sudo tee /etc/apt/sources.list.d/tilawah.list
sudo apt update && sudo apt install tilawah
```

Or one line:
```bash
curl -sSL https://alkokandiy.github.io/tilawah/install.sh | sh
```

### macOS (Homebrew)

```bash
brew install alkokandiy/tap/tilawah
```

That pulls in `mpv`, `yt-dlp` and `ffmpeg` as recommended dependencies, so
playback, the YouTube shelf and `shrink-shelf` all work out of the box.


<details>
<summary>Fallback: install straight from git (unreleased <code>main</code>, or if the tap is down)</summary>

```bash
bash <(curl -sSL https://raw.githubusercontent.com/alkokandiy/tilawah/main/scripts/setup-macos.sh)
```

The script brews the audio dependencies and installs Tilawah with `pipx`.
It uses `pipx` rather than `pip3 install --user` because Homebrew's Python is
PEP 668 "externally managed" and refuses plain `pip` installs with
`error: externally-managed-environment`.
</details>

### Fedora / RHEL

```bash
bash <(curl -sSL https://raw.githubusercontent.com/alkokandiy/tilawah/main/scripts/setup-fedora.sh)
```

### Arch / Manjaro

```bash
bash <(curl -sSL https://raw.githubusercontent.com/alkokandiy/tilawah/main/scripts/setup-arch.sh)
```

### Windows (PowerShell)

```powershell
irm https://raw.githubusercontent.com/alkokandiy/tilawah/main/scripts/setup-windows.ps1 | iex
```

### From source (any OS)

```bash
pipx install git+https://github.com/alkokandiy/tilawah.git
```

`pipx`, not `pip`: Arch, Fedora 39+ and Homebrew all mark their system Python
PEP 668 "externally managed", where `pip install` refuses to write anything and
exits with `error: externally-managed-environment`. `pipx` gives Tilawah its
own virtualenv and links the `tilawah` command onto your PATH. Inside a
virtualenv you have activated yourself, plain `pip install` is fine.

### Manual .deb download

```bash
bash scripts/download.sh              # saves into the current directory
sudo apt install ./tilawah_*_all.deb
sudo apt install mpv yt-dlp ffmpeg    # playback + YouTube shelf
```

`download.sh` prints the exact `sudo apt install` line for the file it just
saved, with an absolute path, so you can paste it from any directory. Pass a
destination to download somewhere else: `bash scripts/download.sh ~/Desktop`.

The package is `Architecture: all` — one file installs on amd64, arm64, armhf,
i386 and riscv64 alike, since Tilawah is pure Python with no compiled
extensions.

Missing anything? `tilawah doctor` names it and prints the exact fix.

## Use

```bash
tilawah                          # launch the TUI
tilawah setup <YouTube-URL>      # first run: remember URL + pre-download the shelf
tilawah play -r "Mishary Alafasi" -s 36
tilawah download -r "Mishary Alafasi" -s 36     # one surah
tilawah download -r NAME --surahs 36 37 38      # several
tilawah download -r NAME --all                  # whole reciter
tilawah reciters [query]  |  tilawah surahs [query]   # library (offline OK)
tilawah add-link <YouTube-URL>                # paste a link, audio lands on shelf
tilawah favs | tilawah history | tilawah shelf | tilawah resume
tilawah shrink-shelf --bitrate 96k              # save disk (duration-verified)

My Shelf is a permanent 36-track catalog (the author's top picks): `[x]`
means saved on your machine, `[ ]` means Enter fetches it first (with
progress), then it plays - the rest keep downloading in the background
while you listen. Tracks stay playable even if videos leave YouTube,
because local files always win.
tilawah theme dawn  |  tilawah doctor
tilawah tui --offline --calm     # offline + low-motion (slow SSH)
```

In the TUI press `?` for all keys. The short version: `1-4` jump between
panels, `Enter` plays, `/` finds a reciter, `Space` pauses, `D` opens the
save center (one surah / whole reciter / Juz 30 / all), `Y` fetches your
shelf tracks to a new device, `v` fullscreen, `t` sleep timer, `Esc`
always walks back to Now Playing, `q` quits.
Movement is arrows, vim `hjkl` or `WASD` - your choice.

Plays fetch first: pressing play on anything unsaved shows a big progress
overlay (percent, MB, time left, cancel) and starts audio the moment the
file lands. Set `play_mode = "stream"` in config (or `play --stream`) for
instant streaming instead.

## Config & data (XDG)

- `~/.config/tilawah/config.toml` — default reciter/narration, theme
  (night/dawn/minimal), animation (orbit/star/waves), download dir, playlist
  URL, offline mode, sleep default, volume, reduced motion.
- `~/.local/share/tilawah/tilawah.db` — catalog cache, history, favorites,
  positions, shelf (SQLite).
- `~/Tilawah/` — downloaded audio (changeable).

## For maintainers

```bash
make test          # stdlib unittest suite (no pytest needed)
sh packaging/build-deb.sh       # tilawah_X.Y.Z-1_all.deb, no root, no debhelper
sh packaging/publish-apt.sh     # apt-repo/ ready to upload to any static host
```

Every push to `main` and every pull request runs the whole pipeline except the
publishing steps, so a tag is never the first time packaging runs. Pushing a
tag `vX.Y.Z` then runs the tests, builds the sdist/wheel and the `.deb`,
installs that `.deb` and runs the installed binary, attaches everything to the
release, and publishes the APT repository to GitHub Pages — indexing the exact
`.deb` it just tested, downloaded back from the release rather than rebuilt.
The last step curls the published `Packages` file and fails if the version did
not move, because a green pipeline with a stale server is the failure mode this
project has actually hit (see LESSONS.md, section G).

The version comes from `tilawah/__init__.py` and nowhere else: `packaging/control`
carries a `Version: 0-1` placeholder that `packaging/build-deb.sh` patches and
then *asserts*, and the man page's `.TH` line is stamped the same way.

For a *signed* APT repo: `TILAWAH_GPG_KEY=ABCDEF12 sh packaging/publish-apt.sh`.

### Publishing the Homebrew tap

`Formula/tilawah.rb` in this repository is the source of truth for the
formula. It is served from https://github.com/alkokandiy/homebrew-tap, which
is what `brew install alkokandiy/tap/tilawah` resolves to (the `homebrew-`
prefix is what lets Homebrew shorten the name to `alkokandiy/tap`).

To ship a new version:

1. The tap repository already exists. Copy the updated formula into its
   `Formula/` directory and push.
2. The `sha256` in `Formula/tilawah.rb` is already the real checksum for
   v1.8.7, computed on 2026-12-22 and verified against two separate
   downloads. After any future release, recompute it:
   ```bash
   curl -fsSL https://github.com/alkokandiy/tilawah/archive/refs/tags/vX.Y.Z.tar.gz \
     | shasum -a 256
   ```
3. Copy the formula into the tap at `Formula/tilawah.rb` and push it.
4. Check it before announcing it:
   ```bash
   brew tap alkokandiy/tap
   brew audit --strict --online alkokandiy/tap/tilawah
   brew install --build-from-source alkokandiy/tap/tilawah
   brew test alkokandiy/tap/tilawah
   ```

Until step 1 is done, `brew install alkokandiy/tap/tilawah` fails with
"Invalid tap name" and macOS users need the fallback script above. On each
release, bump `url` and `sha256` in the tap's copy of the formula.

## Honest limitations (v1)

- **Reciter photos:** mp3quran.net serves no portraits, so per-reciter art is
  a generated geometric medallion (or your own photo via Pillow). See
  DECISIONS.md.
- **`--mini` corner-overlay mode is not implemented** (stretch goal).
- **Key rebinding via config file is not implemented** (fixed keymap, `?`).
- **ffplay fallback** seeks by restarting with `-ss` — use mpv for full control.
