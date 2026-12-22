class Tilawah < Formula
  include Language::Python::Virtualenv

  desc "Terminal-native Qur'an audio player (streaming, offline, YouTube shelf)"
  homepage "https://github.com/alkokandiy/tilawah"
  url "https://github.com/alkokandiy/tilawah/archive/refs/tags/v1.8.7.tar.gz"
  # sha256 of the v1.8.7 release tarball, computed 2026-12-22 and checked
  # twice against a fresh download. To recompute after a new release:
  #
  #   curl -fsSL https://github.com/alkokandiy/tilawah/archive/refs/tags/vX.Y.Z.tar.gz | shasum -a 256
  #
  sha256 "af08761417ae447da436b8c3aae392a76b25b7fb5ca899951755869f3fa73843"
  license "MIT"
  head "https://github.com/alkokandiy/tilawah.git", branch: "main"

  # Tilawah is pure Python standard library: pyproject.toml declares
  # `dependencies = []`, so this virtualenv has no `resource` blocks. The only
  # extra (`art` -> Pillow) is optional and deliberately left out; a user who
  # wants the Pillow-rendered reciter art can add it to the installed venv with
  #   "#{libexec}/bin/pip install Pillow"
  depends_on "python@3.12"

  # Runtime companions. Tilawah starts and runs without all three — `tilawah
  # doctor` names whichever is missing and prints the fix — but:
  #   mpv    full transport control (seek, pause, volume) and gapless playback;
  #          without it Tilawah falls back to ffplay, which seeks by restarting
  #   yt-dlp the personal YouTube shelf (`tilawah setup`, `tilawah add-link`)
  #   ffmpeg ffplay fallback playback, loudness scan for the pulse visualizer,
  #          and `tilawah shrink-shelf` re-encoding
  # `:recommended` means Homebrew installs them by default but the formula does
  # not hard-require them, which is exactly Tilawah's relationship to all three.
  # (Build options such as `--without-mpv` are a tap-only feature and have been
  # removed from homebrew/core; if this formula is ever submitted there, these
  # three become plain `depends_on` or move into `caveats`.)
  depends_on "ffmpeg" => :recommended
  depends_on "mpv" => :recommended
  depends_on "yt-dlp" => :recommended

  def install
    virtualenv_install_with_resources

    # packaging/tilawah.1 carries a placeholder version in its .TH line; stamp
    # it with the version actually being installed, the same way
    # packaging/build-deb.sh does for the .deb.
    inreplace "packaging/tilawah.1", /"tilawah [0-9][^"]*"/, %("tilawah #{version}")
    man1.install "packaging/tilawah.1"
  end

  def caveats
    <<~EOS
      Tilawah keeps its data under the XDG paths:
        ~/.config/tilawah/config.toml      configuration
        ~/.local/share/tilawah/tilawah.db  catalog cache, history, favorites
        ~/Tilawah/                         downloaded audio (configurable)

      Run `tilawah doctor` to check playback dependencies and connectivity.
    EOS
  end

  test do
    # Real invocations, both fully offline: --version proves the entry point
    # and the installed version agree, and `surahs` exercises the bundled
    # 114-surah table (no network, no config, no database).
    assert_match "tilawah #{version}", shell_output("#{bin}/tilawah --version")
    assert_match "Al-Fatihah", shell_output("#{bin}/tilawah surahs")
    assert_match "An-Nas", shell_output("#{bin}/tilawah surahs 114")
  end
end
