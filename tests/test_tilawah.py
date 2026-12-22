"""Tilawah test suite — stdlib unittest, no third-party deps.

Run:  python3 -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tilawah import api, art, config, downloader, themes
from tilawah.db import Store
from tilawah.player import DummyBackend, Player


class ApiShapeTest(unittest.TestCase):
    def test_audio_url_pattern(self):
        self.assertEqual(api.audio_url("https://server6.mp3quran.net/akdr/", 1),
                         "https://server6.mp3quran.net/akdr/001.mp3")
        self.assertEqual(api.audio_url("https://server9.mp3quran.net/akrm", 114),
                         "https://server9.mp3quran.net/akrm/114.mp3")

    def test_available_surahs(self):
        m = {"surah_list": "1,2,3,5,114"}
        self.assertEqual(api.available_surahs(m), [1, 2, 3, 5, 114])

    def test_curate_top_picks(self):
        recs = [{"id": i, "name": n, "moshaf": [{"id": 1, "name": "M", "server": "https://x/",
                 "surah_total": 1, "surah_list": "1", "rewaya_id": 1}]}
                for i, n in enumerate(["Yasser Al-Dosari", "Mohammed Al-Lohaidan",
                                       "Some Obscure Reader", "Mishary Alafasi"])]
        top, rest = api.curate(recs)
        names = [r["name"] for r in top]
        self.assertIn("Yasser Al-Dosari", names)
        self.assertIn("Mohammed Al-Lohaidan", names)
        self.assertIn("Mishary Alafasi", names)
        self.assertEqual([r["name"] for r in rest], ["Some Obscure Reader"])
        self.assertEqual(api.preferred_moshaf_index(
            {"moshaf": [{"name": "A"}, {"name": "Hafs - Murattal"}]}), 1)
        self.assertEqual(api.preferred_moshaf_index(
            {"moshaf": [{"name": "Rewayat AlDorai - Murattal",
                         "surah_list": "12,14,25,87,97,99"},
                        {"name": "Rewayat Hafs A'n Assem - Murattal",
                         "surah_list": ",".join(str(i) for i in range(1, 115))}]}), 1)

    def test_live_reciters_shape(self):
        try:
            recs = api.fetch_reciters()
        except Exception as e:
            self.skipTest(f"offline: {e}")
        self.assertGreater(len(recs), 100)
        r0 = recs[0]
        for k in ("id", "name", "moshaf"):
            self.assertIn(k, r0)
        m0 = r0["moshaf"][0]
        for k in ("server", "surah_list", "surah_total"):
            self.assertIn(k, m0)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.s = Store(os.path.join(self.d, "t.db"))

    def tearDown(self):
        self.s.close()

    def test_fav_history_position(self):
        self.assertTrue(self.s.toggle_favorite("R", "M", 36))
        self.assertTrue(self.s.is_favorite("R", "M", 36))
        self.assertFalse(self.s.toggle_favorite("R", "M", 36))
        self.s.add_history("R", "M", 36, 12, "stream")
        self.assertEqual(len(self.s.get_history()), 1)
        self.s.save_position("R", "M", 36, 90.5)
        self.assertAlmostEqual(self.s.get_position("R", "M", 36), 90.5)
        self.assertEqual(self.s.last_position()["surah"], 36)
        self.s.upsert_track("T", "U", "/f.mp3")
        self.assertEqual(len(self.s.get_playlist()), 1)

    def test_catalog_roundtrip(self):
        recs = [{"id": 1, "name": "Test Reciter", "letter": "T",
                 "moshaf": [{"id": 1, "name": "M", "server": "https://x/",
                             "surah_total": 2, "surah_list": "1,2", "rewaya_id": 1}]}]
        self.s.save_reciters(recs)
        back = self.s.load_reciters()
        self.assertEqual(back[0]["name"], "Test Reciter")
        self.assertEqual(back[0]["moshaf"][0]["server"], "https://x/")


class PlayerTest(unittest.TestCase):
    def tracks(self):
        return [{"reciter": "R", "moshaf": "M", "surah": n,
                 "url": f"https://x/{n:03d}.mp3", "duration": 100.0} for n in (1, 2, 3)]

    def test_queue_next_prev_repeat(self):
        p = Player(store=None, backend=DummyBackend())
        p.set_queue(self.tracks())
        self.assertIsNone(p.play())
        self.assertTrue(p.playing)
        p.next()
        self.assertEqual(p.current()["surah"], 2)
        p.prev()
        p.backend._pos = 0.0
        p.prev()
        self.assertEqual(p.current()["surah"], 1)
        p.cycle_repeat()
        self.assertEqual(p.repeat, "one")
        p.next(auto=True)  # repeat-one replays
        self.assertEqual(p.current()["surah"], 1)

    def test_shuffle_jump_seek_volume(self):
        p = Player(store=None, backend=DummyBackend())
        p.set_queue(self.tracks())
        p.toggle_shuffle()
        self.assertTrue(p.shuffle)
        p.play()
        p.jump(2)
        self.assertEqual(len(p.queue_view()), 3)
        p.set_volume(50)
        self.assertEqual(p.volume, 50)
        pos = p.seek(10)
        self.assertGreaterEqual(pos, 10)

    def test_sleep_timer_fires(self):
        p = Player(store=None, backend=DummyBackend())
        p.set_queue(self.tracks())
        p.play()
        p.start_sleep(0.01, fade=5)  # ~0.6s
        time.sleep(1.5)
        self.assertFalse(p.playing)

    def test_close_and_sleep_guard(self):
        p = Player(store=None, backend=DummyBackend())
        p.set_queue(self.tracks())
        p.play()
        p.start_sleep(0)  # ignored, keeps playing
        self.assertIsNone(p.sleep_until)
        p.close()  # must not raise, backend silenced
        self.assertFalse(p.playing)

    def test_resolve_labels_what_plays(self):
        import tempfile
        fd, fp = tempfile.mkstemp(suffix=".mp3")
        os.write(fd, b"x" * 64)
        os.close(fd)
        try:
            p = Player(store=None, backend=DummyBackend())
            _src, via = p._resolve({"reciter": "R", "moshaf": "M", "surah": 1,
                                    "url": "https://x/001.mp3", "filepath": fp})
            self.assertEqual(via, "saved file")
            _src, via = p._resolve({"reciter": "R", "moshaf": "M", "surah": 1,
                                    "url": "https://x/001.mp3"})
            self.assertEqual(via, "stream")
            p.close()
        finally:
            os.remove(fp)

    def test_resolve_labels_source(self):
        import tempfile
        fd, fp = tempfile.mkstemp(suffix=".mp3")
        os.write(fd, b"x" * 64)
        os.close(fd)
        try:
            p = Player(store=None, backend=DummyBackend(), offline=True)
            src, via = p._resolve({"reciter": "R", "moshaf": "M", "surah": 1,
                                   "url": "https://x/001.mp3", "filepath": fp})
            self.assertEqual(via, "saved file")
            self.assertEqual(src["filepath"], fp)
            p2 = Player(store=None, backend=DummyBackend(), offline=True)
            with self.assertRaises(RuntimeError):
                p2._resolve({"reciter": "R", "moshaf": "M", "surah": 1,
                             "url": "https://x/001.mp3"})
        finally:
            os.remove(fp)

    def test_offline_without_cache_errors_cleanly(self):
        p = Player(store=None, backend=DummyBackend(), offline=True)
        p.set_queue([{"reciter": "R", "moshaf": "M", "surah": 1,
                      "url": "https://x/001.mp3"}])
        err = p.play()
        self.assertIn("offline", err)


class VisualTest(unittest.TestCase):
    def test_motif_frames_differ_and_sized(self):
        f1 = art.motif_frame(30, 10, 0.0)
        f2 = art.motif_frame(30, 10, 2.0)
        self.assertEqual(len(f1), 10)
        self.assertTrue(all(len(r) == 30 for r in f1))
        self.assertNotEqual(f1, f2)

    def test_avatar_and_splash(self):
        a = art.avatar_ansi("Mishary Rashid Alafasy", 20)
        self.assertTrue(a)
        self.assertTrue(art.splash_lines(40))

    def test_photo_fallback_never_raises(self):
        lines, cached = art.photo_to_ansi("/nonexistent/photo.jpg", 20,
                                          cache_dir=tempfile.mkdtemp())
        self.assertTrue(lines)
        self.assertFalse(cached)

    def test_themes(self):
        for name in ("night", "dawn", "minimal"):
            self.assertIn("border", themes.get(name))


class MiscTest(unittest.TestCase):
    def test_fetch_wraps_midread_error(self):
        import tempfile
        import urllib.request
        from unittest import mock
        from tilawah import downloader

        class BadResp:
            status = 200
            headers = {"Content-Length": "1000000"}

            def read(self, _n):
                raise ConnectionResetError("conn dropped")

            def close(self):
                pass

        dest = os.path.join(tempfile.mkdtemp(), "001.mp3")
        with mock.patch.object(urllib.request, "urlopen", return_value=BadResp()):
            with self.assertRaises(downloader.DownloadError):
                downloader.fetch("https://x/001.mp3", dest)

    def test_fetch_removes_error_page(self):
        import tempfile
        import urllib.request
        from unittest import mock
        from tilawah import downloader

        class TinyResp:
            status = 200
            headers = {"Content-Length": "5120"}

            def read(self, _n):
                return b"<html>nope</html>"

            def close(self):
                pass

        calls = {"n": 0}

        class OnceResp(TinyResp):
            def read(self, _n):
                calls["n"] += 1
                if calls["n"] > 1:
                    return b""
                return super().read(_n)

        dest = os.path.join(tempfile.mkdtemp(), "001.mp3")
        with mock.patch.object(urllib.request, "urlopen", return_value=OnceResp()):
            with self.assertRaises(downloader.DownloadError):
                downloader.fetch("https://x/001.mp3", dest)
        self.assertFalse(os.path.exists(dest))

    def test_mpv_sockets_unique_per_backend(self):
        import subprocess
        from unittest import mock
        from tilawah.player import MpvBackend

        class FakeProc:
            def terminate(self):
                pass

        with mock.patch("shutil.which", return_value="/usr/bin/mpv"), \
             mock.patch.object(subprocess, "Popen", return_value=FakeProc()), \
             mock.patch("os.path.exists", return_value=True):
            a = MpvBackend()
            b = MpvBackend()
        self.assertNotEqual(a.sock_path, b.sock_path)

    def test_safe_stdio_never_strict(self):
        import sys
        from tilawah import cli

        class Strict:
            errors = "strict"

            def reconfigure(self, **kw):
                self.errors = kw.get("errors", self.errors)

        fake = Strict()
        real = (sys.stdout, sys.stderr)
        sys.stdout = sys.stderr = fake
        try:
            cli._safe_stdio()
        finally:
            sys.stdout, sys.stderr = real
        self.assertEqual(fake.errors, "backslashreplace")

    def test_pick_moshaf_guards(self):
        from tilawah import cli
        self.assertIsNone(cli._pick_moshaf({"name": "X", "moshaf": []}, 0))
        self.assertIsNone(cli._pick_moshaf({"name": "X"}, 0))
        self.assertIsNone(cli._pick_moshaf(None, 0))
        ms = [{"name": "a"}, {"name": "b"}]
        self.assertEqual(cli._pick_moshaf({"moshaf": ms}, 5)["name"], "b")
        self.assertEqual(cli._pick_moshaf({"moshaf": ms}, -3)["name"], "a")
        self.assertEqual(cli._pick_moshaf({"moshaf": ms}, "x")["name"], "a")

    def test_bar(self):
        self.assertIn("#", downloader.bar(50, 100))
        self.assertIn("?", downloader.bar(1, 0))

    def test_platform_hints(self):
        import shutil
        import sys
        from unittest import mock
        from tilawah import deps
        real = sys.platform
        with mock.patch.object(shutil, "which", return_value=None):
            try:
                sys.platform = "darwin"
                self.assertIn("brew install mpv", deps.mpv()[1])
                sys.platform = "win32"
                self.assertIn("pip install yt-dlp", deps.yt_dlp()[1])
                saved = dict(sys.modules)
                sys.modules["curses"] = None
                sys.modules["_curses"] = None
                try:
                    self.assertIn("windows-curses", deps.windows_curses()[1])
                finally:
                    sys.modules.clear()
                    sys.modules.update(saved)
                sys.platform = "linux"
                self.assertTrue(deps.install_cmd("mpv").startswith("sudo "))
            finally:
                sys.platform = real
        self.assertIn("Pillow", deps.pillow()[1] or "Pillow")

    def test_xdg_paths(self):
        import sys
        from tilawah import config
        cp, dp = str(config.config_path()), str(config.db_path())
        if sys.platform == "win32":
            self.assertIn("tilawah", cp)
            self.assertTrue(cp.endswith("config.toml"))
            self.assertTrue(dp.endswith("tilawah.db"))
        else:
            self.assertTrue(cp.endswith("tilawah/config.toml"))
            self.assertTrue(dp.endswith("tilawah/tilawah.db"))

    def test_config_roundtrip(self):
        cfg = dict(config.DEFAULTS)
        cfg["theme"] = "dawn"
        d = tempfile.mkdtemp()
        os.environ["XDG_CONFIG_HOME"] = d
        try:
            config.save(cfg)
            self.assertEqual(config.load()["theme"], "dawn")
        finally:
            del os.environ["XDG_CONFIG_HOME"]


class TuiRenderTest(unittest.TestCase):
    def test_all_panels_paint_headless(self):
        from tilawah.tui import App

        class Stub:
            def __init__(self, h=30, w=100):
                self.h, self.w = h, w
            def getmaxyx(self):
                return (self.h, self.w)
            def addstr(self, y, x, s, *a):
                assert 0 <= y < self.h and 0 <= x < self.w
            def erase(self):
                pass
            def refresh(self):
                pass

        d = tempfile.mkdtemp()
        store = Store(os.path.join(d, "t.db"))
        cfg = dict(config.DEFAULTS)
        p = Player(store=None, backend=DummyBackend())
        p.set_queue([{"reciter": "R", "moshaf": "M", "surah": 1,
                      "url": "https://x/001.mp3", "duration": 60}])
        p.play()
        for panel in range(4):
            for fs in (False, True):
                app = App(store, dict(cfg), p, [], d, refresh=False)
                app.panel = panel
                app.fullscreen = fs
                app._paint(Stub())
                app.close()
        store.close()


class ControlTest(unittest.TestCase):
    def _app(self, reciters=()):
        import tempfile
        from tilawah.tui import App
        d = tempfile.mkdtemp()
        store = Store(os.path.join(d, "t.db"))
        cfg = dict(config.DEFAULTS)
        p = Player(store=None, backend=DummyBackend())
        p.volume = 80
        app = App(store, dict(cfg), p, list(reciters), d, refresh=False)
        self.addCleanup(app.close)
        self.addCleanup(store.close)
        app._store_dir = d
        return app

    def test_volume_direction_fixed(self):
        try:
            import curses
        except ImportError:  # Windows: use the app's own stub constants
            from tilawah import tui as _t
            curses = _t.curses
        app = self._app()
        app.panel = 0
        app._key(curses.KEY_UP)
        self.assertEqual(app.player.volume, 85)
        app._key(ord("k"))
        self.assertEqual(app.player.volume, 90)
        app._key(curses.KEY_DOWN)
        self.assertEqual(app.player.volume, 85)
        app._key(ord("j"))
        self.assertEqual(app.player.volume, 80)
        app.store.close()

    def test_wasd_moves_lists(self):
        try:
            import curses
        except ImportError:  # Windows: use the app's own stub constants
            from tilawah import tui as _t
            curses = _t.curses
        app = self._app()
        app.panel = 2
        app._key(ord("s"))
        self.assertEqual(app.shelf_sel, 1)
        app._key(ord("w"))
        self.assertEqual(app.shelf_sel, 0)
        app._key(curses.KEY_DOWN)
        self.assertEqual(app.shelf_sel, 1)
        app.store.close()

    def test_panel_digits_and_esc(self):
        app = self._app()
        app._key(ord("3"))
        self.assertEqual(app.panel, 2)
        app._key(27)
        self.assertEqual(app.panel, 0)
        app.store.close()

    def test_juz30_range(self):
        from tilawah import api
        self.assertEqual(len(api.JUZ30), 37)
        self.assertEqual(api.JUZ30[0], 78)
        self.assertEqual(api.JUZ30[-1], 114)

    def test_gate_holds_and_releases(self):
        p = Player(store=None, backend=DummyBackend())
        p.set_queue([{"reciter": "R", "moshaf": "M", "surah": 1,
                      "url": "https://x/001.mp3", "duration": 60}])
        p.on_track_request = lambda t: False
        self.assertEqual(p.play_index(0), "held")
        self.assertFalse(p.playing)
        p.on_track_request = lambda t: True
        self.assertIsNone(p.play_index(0))
        self.assertTrue(p.playing)
        p.close()

    def test_new_queue_switches_source(self):
        import tempfile
        loads = []

        class Rec(DummyBackend):
            def play(self, source, start_at=0, volume=80):
                loads.append(source.get("filepath") or source.get("url"))
                return super().play(source, start_at, volume)

        fd, fp = tempfile.mkstemp(suffix=".mp3")
        os.write(fd, b"x" * 64)
        os.close(fd)
        try:
            p = Player(store=None, backend=Rec())
            p.set_queue([{"reciter": "R", "moshaf": "M", "surah": 1,
                          "url": "https://x/001.mp3", "duration": 60}], 0)
            p.play()
            p.set_queue([{"reciter": "Shelf", "moshaf": "", "title": "T",
                          "filepath": fp, "url": ""}], 0)
            p.play_index(0)
            self.assertEqual(loads, ["https://x/001.mp3", fp])
            self.assertEqual(p.current().get("title"), "T")
            p.close()
        finally:
            os.remove(fp)

    def test_early_eof_hook(self):
        fired = []
        p = Player(store=None, backend=DummyBackend())
        p.on_track_ended_early = lambda t, pos: fired.append((t, pos))
        # ends at 2.8s: past the 2.5s load-grace, inside the 8s early window
        p.set_queue([{"reciter": "R", "moshaf": "M", "surah": 1,
                      "url": "https://x/001.mp3", "duration": 2.8}])
        p.play()
        time.sleep(5)
        self.assertEqual(len(fired), 1)
        self.assertLess(fired[0][1], 3.0)
        p.close()

    def test_big_font_and_borders(self):
        from tilawah import art
        rows = art.big("TILAWAH")
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(rows))
        self.assertTrue(all(set(r) <= set("# ") for r in rows))
        sp = art.splash_big(56, "1.0.8")
        self.assertTrue(sp[0].startswith("\u2554"))
        self.assertIn("v1.0.8", "\n".join(sp))
        self.assertIn("press any key", "\n".join(sp))

    def test_pulse_rows_shape(self):
        from tilawah import art
        curve = {"v": [i / 40 for i in range(40)], "dur": 100.0}
        rows = art.pulse_rows(curve, 50.0, 100.0, 30, height=3)
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(len(r) == 30 for r in rows))
        self.assertEqual(art.pulse_rows(None, 0, 0, 30), [])

    def test_energy_curve_loud_vs_quiet(self):
        import shutil
        import subprocess
        if shutil.which("ffmpeg") is None:
            self.skipTest("no ffmpeg")
        from tilawah import nrg
        d = tempfile.mkdtemp()
        varied = os.path.join(d, "varied.wav")
        flat = os.path.join(d, "flat.wav")
        jobs = ((varied, "sine=frequency=440:duration=4,tremolo=f=1:d=1.0"),
                (flat, "sine=frequency=440:duration=4,volume=0.05"))
        for out, filt in jobs:
            filt_in = filt.split(",", 1)
            r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                                "-f", "lavfi", "-i", filt_in[0],
                                "-af", filt_in[1], out], timeout=60)
            self.assertEqual(r.returncode, 0)
        cv = nrg.energy_curve(varied, buckets=32, cache_dir=d)
        cf = nrg.energy_curve(flat, buckets=32, cache_dir=d)
        self.assertIsNotNone(cv)
        self.assertIsNotNone(cf)
        self.assertGreater(max(cv["v"]) - min(cv["v"]), 0.5)  # breathes
        self.assertLess(max(cf["v"]) - min(cf["v"]), 0.25)    # flat stays flat
        self.assertTrue(all(0.0 <= v <= 1.0 for v in cv["v"]))

    def test_player_fills_nrg(self):
        import shutil
        import subprocess
        import time as _t
        if shutil.which("ffmpeg") is None:
            self.skipTest("no ffmpeg")
        from tilawah import nrg
        d = tempfile.mkdtemp()
        wav = os.path.join(d, "t.wav")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=2", wav],
                       timeout=60, check=True)
        p = Player(store=None, backend=DummyBackend(), cache_dir=d)
        p.set_queue([{"reciter": "R", "moshaf": "M", "surah": 1,
                      "filepath": wav, "duration": 60.0}])
        p.play()
        for _ in range(100):
            if p.current().get("_nrg"):
                break
            _t.sleep(0.2)
        self.assertIn("_nrg", p.current())
        p.close()

    def test_save_dialog_options(self):
        app = self._app([{"id": 1, "name": "Test Reciter", "letter": "T",
                          "moshaf": [{"id": 1, "name": "M", "server": "https://x/",
                                      "surah_total": 3, "surah_list": "78,79,114",
                                      "rewaya_id": 1}]}])
        app.panel = 1
        app._dl_open()
        self.assertEqual(app.mode, "download")
        labels = [label for _k, label, _it in app.dl_opts]
        self.assertTrue(any("Juz 30" in lb and "(3 surahs)" in lb for lb in labels))
        self.assertTrue(any(lb.startswith("whole Test Reciter") for lb in labels))
        app.store.close()

    def test_fetch_gate_needs_saved_state(self):
        import tempfile
        app = self._app()
        dd = tempfile.mkdtemp()
        app.cfg["download_dir"] = dd
        app.cfg["play_mode"] = "download"
        t = {"reciter": "Some Reciter", "moshaf": "M", "surah": 7,
             "url": "https://x/007.mp3"}
        self.assertTrue(app._needs_fetch(t))
        os.makedirs(os.path.join(dd, "Some Reciter"), exist_ok=True)
        with open(os.path.join(dd, "Some Reciter", "007.mp3"), "wb") as fh:
            fh.write(b"x" * 40000)
        self.assertTrue(app._is_saved(t))
        self.assertFalse(app._needs_fetch(t))
        app.cfg["play_mode"] = "stream"
        self.assertFalse(app._needs_fetch({"reciter": "R", "moshaf": "M",
                                           "surah": 1, "url": "https://x/001.mp3"}))
        app.store.close()

    def test_audio_note_names_backend(self):
        from tilawah.player import DummyBackend

        class Loud(DummyBackend):
            name = "mpv"

        app = self._app()
        self.assertIn("mpv", app._audio_note().lower())
        app.player.backend = Loud()
        self.assertEqual(app._audio_note(), "")
        app.store.close()

    def test_poll_fetch_completes_to_play(self):
        import tempfile
        app = self._app()
        dd = tempfile.mkdtemp()
        app.cfg["download_dir"] = dd
        os.makedirs(os.path.join(dd, "R"), exist_ok=True)
        with open(os.path.join(dd, "R", "001.mp3"), "wb") as fh:
            fh.write(b"x" * 40000)
        app.player.set_queue([{"reciter": "R", "moshaf": "M", "surah": 1,
                               "url": "https://x/001.mp3", "duration": 60}])
        app.player.index = 0
        app.fetch = {"running": False, "ok": True, "cancel": False,
                     "label": "R - surah 001"}
        app._pending = {"queue": True}
        app.mode = "fetch"
        app._poll_fetch()
        self.assertIsNone(app.fetch)
        self.assertEqual(app.mode, "browse")
        self.assertTrue(app.player.playing)
        app.player.close()
        app.store.close()

    def test_playlist_helpers(self):
        from tilawah import ytpl
        self.assertTrue(ytpl.DEFAULT_PLAYLIST_URL.startswith("https://"))
        self.assertIn("list=", ytpl.DEFAULT_PLAYLIST_URL)
        self.assertEqual(ytpl._dl_pct("[download]  45.2% of ~12MB"), 45.2)
        self.assertEqual(ytpl._dl_pct("[download] 100%"), 100.0)
        self.assertIsNone(ytpl._dl_pct("[info] hello"))

    def test_ingest_survives_binary_garbage(self):
        import stat
        import subprocess
        import tempfile
        from unittest import mock
        if os.name != "posix":
            self.skipTest("posix fake-binary harness")
        from tilawah import ytpl
        d = tempfile.mkdtemp()
        # ingest only registers files really on disk (phantom yt-dlp paths
        # are skipped), so the fake binary must point at a real file.
        real = os.path.join(d, "real-track.mp3")
        with open(real, "wb") as fh:
            fh.write(b"x" * 2048)
        fake = os.path.join(d, "yt-dlp")
        with open(fake, "wb") as fh:
            fh.write(b"#!/usr/bin/env python3\n")
            fh.write(b"import sys\n")
            fh.write(b"sys.stdout.buffer.write(b'\\xff\\xfe not text at all\\x0a')\n")
            fh.write(("sys.stdout.buffer.write(b'Real Title ||| " + real + "\\x0a')\n").encode())
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = d + os.pathsep + old_path
        try:
            with mock.patch.object(ytpl.deps, "yt_dlp", return_value=(True, None)):
                tracks = ytpl.ingest("https://youtu.be/abc", d, max_items=1, single=True)
        finally:
            os.environ["PATH"] = old_path
        self.assertEqual(len(tracks), 1)
        self.assertEqual(tracks[0]["title"], "Real Title")

    def test_single_vs_playlist_cmd(self):
        from pathlib import Path
        from tilawah import ytpl
        one = ytpl._build_cmd("https://youtu.be/abc", Path("/tmp/x"), 40, True)
        many = ytpl._build_cmd("https://youtube.com/playlist?list=PLx", Path("/tmp/x"), 40, False)
        self.assertIn("--no-playlist", one)
        self.assertIn("--yes-playlist", many)
        self.assertIn("1", one[one.index("--max-downloads") + 1])
        self.assertNotIn("playlist_index", one[one.index("-o") + 1])
        self.assertIn("playlist_index", many[many.index("-o") + 1])

    def test_build_cmd_android_fallback_and_resilience(self):
        from pathlib import Path
        from tilawah import ytpl
        # str dest must not crash (callers pass both str and Path)
        one = ytpl._build_cmd("https://youtu.be/abc", "/tmp/x", 40, True)
        self.assertIn("--no-playlist", one)
        # android client first: bypasses YouTube's web bot-check (2026-09)
        self.assertIn("--extractor-args", one)
        ea = one[one.index("--extractor-args") + 1]
        self.assertIn("android", ea)
        # one bad video must not kill the shelf
        self.assertIn("--ignore-errors", one)
        self.assertIn("--no-abort-on-error", one)
        self.assertIn("--retries", one)

    def test_explain_failure_actionable(self):
        from tilawah import ytpl
        self.assertIn("bot check", ytpl._explain_failure(
            ["ERROR: [youtube] abc: Sign in to confirm you’re not a bot"]).lower())
        self.assertIn("429", ytpl._explain_failure(
            ["WARNING: Unable to download webpage: HTTP Error 429: Too Many Requests"]))
        self.assertIn("js runtime", ytpl._explain_failure(
            ["WARNING: No supported JavaScript runtime could be found"]).lower())
        self.assertIn("private", ytpl._explain_failure(
            ["ERROR: [youtube] abc: Private video"]).lower())

    def test_ingest_skips_phantom_paths(self):
        import stat
        import tempfile
        from unittest import mock
        if os.name != "posix":
            self.skipTest("posix fake-binary harness")
        from tilawah import ytpl
        d = tempfile.mkdtemp()
        fake = os.path.join(d, "yt-dlp")
        with open(fake, "wb") as fh:
            fh.write(b"#!/usr/bin/env python3\n")
            fh.write(b"import sys\n")
            fh.write(b"sys.stdout.buffer.write(b'Ghost ||| /tmp/does-not-exist-xyz.mp3\\x0a')\n")
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = d + os.pathsep + old_path
        try:
            with mock.patch.object(ytpl.deps, "yt_dlp", return_value=(True, None)):
                with self.assertRaises(ytpl.PlaylistError):
                    ytpl.ingest("https://youtu.be/abc", d, max_items=1, single=True)
        finally:
            os.environ["PATH"] = old_path

    def test_url_prompt_mode(self):
        app = self._app()
        app._key(ord("u"))
        self.assertEqual(app.mode, "url")
        app._key(ord("h"))
        app._key(ord("i"))
        self.assertEqual(app.buf, "hi")
        app._key(27)
        self.assertEqual(app.mode, "browse")
        app._key(ord("u"))
        app._key(10)  # Enter on empty URL just closes, no threads
        self.assertEqual(app.mode, "browse")
        self.assertIsNone(app.shelf_job)
        app.store.close()


    def test_viz_tip_once(self):
        import shutil
        import tempfile
        from unittest import mock
        app = self._app()
        dd = tempfile.mkdtemp()
        fp = os.path.join(dd, "001.mp3")
        with open(fp, "wb") as fh:
            fh.write(b"x" * 40000)
        track = {"reciter": "R", "moshaf": "M", "surah": 1, "filepath": fp}
        with mock.patch.object(shutil, "which", return_value=None):
            app._maybe_viz_tip(track)
            self.assertTrue("ffmpeg" in app.msg)
            app.say("other")
            app._maybe_viz_tip(track)  # second time stays silent
            self.assertEqual(app.msg, "other")
        app.store.close()

    def test_deps_api_shape(self):
        from tilawah import deps
        for fn in (deps.mpv, deps.yt_dlp, deps.ffmpeg, deps.pillow):
            ok, hint = fn()
            self.assertIsInstance(ok, bool)
            self.assertTrue(hint is None or (isinstance(hint, str) and hint))
        self.assertTrue(callable(deps.audio_check))
        self.assertTrue(callable(deps.install_cmd))

    def test_shelf_status_engine(self):
        import tempfile
        from tilawah import ytpl
        from tilawah.db import Store
        d = tempfile.mkdtemp()
        dd = os.path.join(d, "dl")
        os.makedirs(os.path.join(dd, "Playlist"))
        store = Store(os.path.join(d, "t.db"))
        rows = ytpl.shelf_status(store, dd)
        self.assertEqual(len(rows), 36)
        self.assertFalse(any(r["present"] for r in rows))
        # NN-prefix file resolves without any DB row
        first = rows[0]
        fp = os.path.join(dd, "Playlist", f"{first['idx']:02d} - something.webm")
        with open(fp, "wb") as fh:
            fh.write(b"x" * 2048)
        rows = ytpl.shelf_status(store, dd)
        hit = [r for r in rows if r["idx"] == first["idx"]][0]
        self.assertTrue(hit["present"])
        self.assertEqual(hit["filepath"], fp)
        # custom extra link appends once, never dupes (own file!)
        fp2 = os.path.join(dd, "Playlist", "my-lecture.webm")
        with open(fp2, "wb") as fh:
            fh.write(b"y" * 2048)
        store.upsert_track("My Lecture", "https://youtu.be/zzz", fp2)
        rows = ytpl.shelf_status(store, dd)
        extras = [r for r in rows if not r["static"]]
        self.assertEqual(len(extras), 1)
        self.assertEqual(extras[0]["title"], "My Lecture")
        self.assertEqual(len(rows), 37)
        store.close()

    def test_shelf_enter_fetches_then_plays(self):
        import shutil
        import tempfile
        from unittest import mock
        if shutil.which("yt-dlp") is None:
            self.skipTest("no yt-dlp - app shows install hint instead")
        from tilawah import ytpl
        app = self._app()
        dd = tempfile.mkdtemp()
        app.cfg["download_dir"] = dd
        app.cfg["play_mode"] = "download"
        app.panel = 2
        created = {}

        def fake_ingest(url, download_dir, store=None, progress=None,
                        max_items=40, file_progress=None, stop=None, single=False):
            from tilawah.db import Store as _S
            vid = url.rsplit("v=", 1)[-1]
            fp = os.path.join(dd, "Playlist", f"got-{vid}.webm")
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, "wb") as fh:
                fh.write(b"x" * 2048)
            title = f"Video {vid}"
            if store is not None:
                store.upsert_track(title, url + "#" + title, fp)
            if file_progress:
                file_progress(100.0, "done")
            created[vid] = fp
            return [{"title": title, "filepath": fp, "url": url}]

        with mock.patch.object(ytpl, "ingest", side_effect=fake_ingest):
            app._shelf_cache = ytpl.shelf_status(app.store, dd)
            app.shelf_sel = 0
            app._enter()
            self.assertEqual(app.mode, "fetch")
            for _ in range(100):
                app._poll_fetch()
                app._poll_shelf()
                if app.mode == "browse" and not (app.fetch and app.fetch.get("running")):
                    break
                time.sleep(0.2)
            self.assertTrue(app.player.playing)
            self.assertTrue(created)
            if app.shelf_job:
                app.shelf_job["stop"].set()
        app.close()  # joins bg workers before the store closes
        app.player.close()
        app.store.close()

    def test_about_content(self):
        from tilawah import about as _about_mod
        self.assertEqual(len(_about_mod.HADITHS), 2)
        self.assertEqual(len(_about_mod.SHELF_CHANNELS), 31)
        ls = _about_mod.lines(76)
        text = "\n".join(ls)
        for needle in ("Bukhari 5050", "Ahmad 8494",
                       "Tilawah", "mp3quran.net", "Raghad"):
            self.assertIn(needle, text)
        self.assertTrue(all(len(r) <= 76 for r in ls))

    def test_about_panel_wiring(self):
        app = self._app()
        self.assertEqual(len(app.panels), 4)
        self.assertEqual(app.panels[3], "About")
        app._key(ord("4"))
        self.assertEqual(app.panel, 3)
        app._key(ord("j"))
        self.assertEqual(app.about_sel, 1)
        app.store.close()

    def test_tui_no_terminal_fails_clean(self):
        try:
            import curses as _real_curses
        except ImportError:  # Windows: broken curses package, use the stub
            from tilawah import tui as _tui_stub
            _real_curses = _tui_stub.curses
        import types
        from unittest import mock
        from tilawah import cli
        args = types.SimpleNamespace(calm=False, offline=False, theme="",
                                     refresh=False, backend="dummy", resume=False)
        with mock.patch.object(cli, "get_catalog", return_value=([], False)), \
             mock.patch("tilawah.tui.App"), \
             mock.patch.object(_real_curses, "wrapper",
                               side_effect=_real_curses.error("nocbreak"),
                               create=True):
            rc = cli.cmd_tui(args)
        self.assertEqual(rc, 1)

    def test_poll_fetch_announces_play(self):
        import tempfile
        app = self._app()
        dd = tempfile.mkdtemp()
        app.cfg["download_dir"] = dd
        os.makedirs(os.path.join(dd, "R"), exist_ok=True)
        with open(os.path.join(dd, "R", "001.mp3"), "wb") as fh:
            fh.write(b"x" * 40000)
        app.player.set_queue([{"reciter": "R", "moshaf": "M", "surah": 1,
                               "url": "https://x/001.mp3", "duration": 60}])
        app.player.index = 0
        app.fetch = {"running": False, "ok": True, "cancel": False,
                     "label": "R - surah 001"}
        app._pending = {"queue": True}
        app.mode = "fetch"
        app._poll_fetch()
        self.assertTrue(app.player.playing)
        self.assertIn("playing", app.msg)
        app.player.close()
        app.store.close()

    def test_space_during_fetch_reports_progress(self):
        app = self._app()
        app.mode = "fetch"
        app.fetch = {"running": True, "kind": "yt", "pct": 42.0,
                     "label": "Some track"}
        self.assertIsNone(app._key(ord(" ")))
        self.assertIn("42%", app.msg)
        self.assertFalse(app.player.playing)
        self.assertFalse(app.player.paused)
        app.store.close()

class ArtKuficTest(unittest.TestCase):
    def test_kufic_font(self):
        from tilawah import art
        rows = art.kufic("TILAWAH")
        self.assertEqual(len(rows), 7)
        self.assertTrue(all(rows))
        self.assertTrue(all(set(r) <= set("# ") for r in rows))

    def test_classic_splash_bounds(self):
        from tilawah import art
        sp = art.splash_classic(60, "1.5.0")
        self.assertGreater(len(sp), 10)
        self.assertTrue(all(len(r) <= 60 for r in sp))
        text = "\n".join(sp)
        self.assertIn("v1.5.0", text)
        self.assertIn("press any key", text)
        self.assertIn("mp3quran.net", text)


if __name__ == "__main__":
    unittest.main()


class TruncatedDownloadTest(unittest.TestCase):
    """A download that stops early must never look like a finished one.

    Before this, fetch() wrote straight to the final name and already_cached()
    trusted any file over 32 KB. One cancelled surah left a truncated mp3 that
    the player happily played, the downloader refused to re-fetch, and the UI
    told the user to press D to repair — which refused in turn. Nothing but
    deleting the file by hand could break that loop.
    """

    def _resp(self, payload, total=None, status=200):
        chunks = [payload, b""]

        class Resp:
            headers = {"Content-Length": str(total if total is not None else len(payload))}

            def __init__(self):
                self.status = status

            def read(self, _n):
                return chunks.pop(0)

            def close(self):
                pass

        return Resp()

    def test_short_read_is_not_promoted_to_the_final_name(self):
        import tempfile
        import urllib.request
        from pathlib import Path
        from unittest import mock
        from tilawah import downloader

        dest = Path(tempfile.mkdtemp()) / "001.mp3"
        body = b"\xff\xfb" + b"x" * (64 * 1024)   # well over MIN_VALID
        # the server promises far more than it delivers
        resp = self._resp(body, total=len(body) * 4)
        with mock.patch.object(urllib.request, "urlopen", return_value=resp):
            with self.assertRaises(downloader.DownloadError):
                downloader.fetch("https://x/001.mp3", dest)

        self.assertFalse(dest.exists(), "a short read must not take the final name")
        self.assertFalse(downloader.already_cached(dest))
        part = dest.with_name(dest.name + ".part")
        self.assertTrue(part.exists(), "the partial should survive for the next resume")

    def test_a_complete_download_is_renamed_into_place(self):
        import tempfile
        import urllib.request
        from pathlib import Path
        from unittest import mock
        from tilawah import downloader

        dest = Path(tempfile.mkdtemp()) / "001.mp3"
        body = b"\xff\xfb" + b"x" * (64 * 1024)
        with mock.patch.object(urllib.request, "urlopen", return_value=self._resp(body)):
            out = downloader.fetch("https://x/001.mp3", dest)

        self.assertEqual(Path(out), dest)
        self.assertTrue(dest.exists())
        self.assertEqual(dest.stat().st_size, len(body))
        self.assertFalse(dest.with_name(dest.name + ".part").exists(),
                         "the .part file should be gone once it is renamed")
        self.assertTrue(downloader.already_cached(dest))

    def test_force_repairs_a_file_left_truncated_by_an_older_version(self):
        import tempfile
        import urllib.request
        from pathlib import Path
        from unittest import mock
        from tilawah import downloader

        dest = Path(tempfile.mkdtemp()) / "001.mp3"
        dest.write_bytes(b"x" * (40 * 1024))      # the poisoned file, final name
        self.assertTrue(downloader.already_cached(dest))

        body = b"\xff\xfb" + b"y" * (80 * 1024)
        with mock.patch.object(urllib.request, "urlopen", return_value=self._resp(body)):
            downloader.fetch("https://x/001.mp3", dest, force=True)

        self.assertEqual(dest.stat().st_size, len(body), "force must replace it")


class ResumePositionTest(unittest.TestCase):
    """stop() must read the position before stopping the thing that holds it.

    It called backend.stop() first, so pos() returned 0 and every track the
    user quit out of was stored at 0. Seven of the nine rows in the author's
    own database were 0.0 because of this.
    """

    def test_stop_saves_the_position_it_was_at(self):
        from tilawah import player as P

        saved = {}

        class Backend:
            def __init__(self):
                self.position = 93.5
                self.stopped = False

            def stop(self):
                self.stopped = True
                self.position = 0.0   # what a real backend does

            def pos(self):
                return self.position

            def dur(self):
                return 300.0

        p = P.Player.__new__(P.Player)          # no device, no threads
        p.backend = Backend()
        p.playing = True
        p.paused = False
        p.sleep_until = None
        p._save_pos = lambda: saved.update(at=p.backend.pos())

        p.stop()

        self.assertTrue(p.backend.stopped)
        self.assertEqual(saved.get("at"), 93.5,
                         "the position must be read before the backend is stopped")


class AdvertisedControlsTest(unittest.TestCase):
    """The keys the footer and help promise must be the keys that work."""

    def _app(self, reciters=()):
        # Deliberately not a subclass of ControlTest: inheriting it would
        # re-run every one of its tests under this name as well.
        import tempfile
        from tilawah.tui import App
        d = tempfile.mkdtemp()
        store = Store(os.path.join(d, "t.db"))
        p = Player(store=None, backend=DummyBackend())
        p.volume = 80
        app = App(store, dict(config.DEFAULTS), p, list(reciters), d, refresh=False)
        self.addCleanup(app.close)
        self.addCleanup(store.close)
        app._store_dir = d
        return app

    def _reciters(self):
        return [{"name": "R one", "moshaf": [{"name": "Hafs", "server": "https://x/",
                                              "surah_list": ",".join(str(i) for i in range(1, 11))}]},
                {"name": "R two", "moshaf": [{"name": "Hafs", "server": "https://y/",
                                              "surah_list": "1,2,3"}]}]

    def test_wasd_moves_in_the_reciters_panel(self):
        # w, a and d were each bound to narration / save-reciter / save-surah
        # before they could act as movement, so a WASD user could not cross
        # from the reciter column into the surah column at all.
        app = self._app(self._reciters())
        app.panel = 1
        app.list_view = "reciters"
        app.col = 0

        app._key(ord("s"))
        self.assertEqual(app.rec_sel, 1, "s should move down the reciter list")
        app._key(ord("w"))
        self.assertEqual(app.rec_sel, 0, "w should move back up")
        app._key(ord("d"))
        self.assertEqual(app.col, 1, "d should cross into the surah column")
        app._key(ord("a"))
        self.assertEqual(app.col, 0, "a should cross back")

    def test_cursor_stops_at_the_end_of_the_list(self):
        app = self._app(self._reciters())
        app.panel = 1
        app.list_view = "reciters"
        app.col = 0
        for _ in range(50):
            app._key(ord("j"))
        self.assertEqual(app.rec_sel, len(app.visible_reciters()) - 1,
                         "holding j must not walk the cursor past the last row")
        for _ in range(50):
            app._key(ord("k"))
        self.assertEqual(app.rec_sel, 0)

    def test_help_can_reach_the_quit_key_on_a_small_terminal(self):
        from tilawah.tui import KEYMAP_DOC

        class Stub:
            def __init__(self, h, w):
                self.h, self.w, self.seen = h, w, []

            def getmaxyx(self):
                return (self.h, self.w)

            def addstr(self, y, x, s, *a):
                assert 0 <= y < self.h and 0 <= x < self.w
                self.seen.append(s)

            def erase(self):
                pass

            def refresh(self):
                pass

        app = self._app()
        app.show_help = True
        screen = Stub(24, 80)          # the terminal everyone actually has
        app._paint(screen)
        first = "\n".join(screen.seen)
        self.assertNotIn("quit", first, "precondition: q is below the fold at 24 rows")

        for _ in range(len(KEYMAP_DOC)):
            app._key(ord("j"))
        screen.seen.clear()
        app._paint(screen)
        self.assertIn("quit", "\n".join(screen.seen),
                      "scrolling the help must reveal the quit key")

    def test_help_lists_only_keys_that_exist(self):
        from tilawah.tui import KEYMAP_DOC
        listed = {k for k, _ in KEYMAP_DOC}
        for gone in ("w", "a", "d"):
            self.assertNotIn(gone, listed,
                             f"{gone} is movement now, not a command")
        self.assertIn("N", listed, "narration moved to N and must be documented")


class StatedCountsTest(unittest.TestCase):
    """Every number the program states about itself must be the real one."""

    def test_the_curated_list_really_holds_twenty(self):
        self.assertEqual(len(api.CURATED_TOP20), 20,
                         "it is called Top 20 in four places")

    def test_curated_names_are_unique(self):
        self.assertEqual(len(set(api.CURATED_TOP20)), len(api.CURATED_TOP20))

    def test_no_frozen_catalogue_size_in_the_interface(self):
        from tilawah import tui, cli
        for mod in (tui, cli):
            src = open(mod.__file__, encoding="utf-8").read()
            # the comment in api.py may cite it; user-facing strings may not
            self.assertNotIn("242", src,
                             f"{mod.__name__} states a catalogue size that the "
                             "API decides, not the code")


class SmallTerminalTest(unittest.TestCase):
    """Below 20x15 the panels drew past the bottom of the screen.

    Nothing crashed, because every addstr is wrapped in except curses.error,
    so the content silently vanished and the player looked broken instead.
    """

    class _Stub:
        def __init__(self, h, w):
            self.h, self.w, self.seen = h, w, []

        def getmaxyx(self):
            return (self.h, self.w)

        def addstr(self, y, x, s, *a):
            assert 0 <= y < self.h and 0 <= x < self.w, f"({y},{x}) at {self.h}x{self.w}"
            self.seen.append(s)

        def erase(self):
            pass

        def refresh(self):
            pass

    def _app(self):
        import tempfile
        from tilawah.tui import App
        d = tempfile.mkdtemp()
        store = Store(os.path.join(d, "t.db"))
        p = Player(store=None, backend=DummyBackend())
        app = App(store, dict(config.DEFAULTS), p, [], d, refresh=False)
        self.addCleanup(app.close)
        self.addCleanup(store.close)
        return app

    def test_nothing_is_drawn_off_screen_at_any_size(self):
        app = self._app()
        for h, w in [(3, 10), (6, 20), (10, 40), (14, 80), (15, 20),
                     (24, 80), (50, 200)]:
            for panel in range(4):
                app.panel = panel
                app._paint(self._Stub(h, w))   # asserts inside addstr

    def test_a_too_small_terminal_says_so(self):
        app = self._app()
        screen = self._Stub(10, 40)
        app._paint(screen)
        text = " ".join(screen.seen)
        self.assertIn("too small", text)
        self.assertIn("20x15", text, "it should say what size it needs")
        self.assertIn("40x10", text, "and what size it has")


class PlayerScreenTest(unittest.TestCase):
    """What the Now Playing screen must actually tell the user.

    It showed a truncated one-line description, a bar and a meter. It never
    said what was coming next, never said whether the file was on disk, and
    shuffle and repeat only appeared once they were already on — so there was
    no way to find out the features existed.
    """

    class _Screen:
        def __init__(self, h, w):
            self.h, self.w = h, w
            self.buf = [[" "] * w for _ in range(h)]

        def getmaxyx(self):
            return (self.h, self.w)

        def addstr(self, y, x, s, *a):
            assert 0 <= y < self.h and 0 <= x < self.w, f"({y},{x}) at {self.h}x{self.w}"
            for i, c in enumerate(s):
                if 0 <= x + i < self.w:
                    self.buf[y][x + i] = c

        def erase(self):
            self.buf = [[" "] * self.w for _ in range(self.h)]

        def refresh(self):
            pass

        def text(self):
            return "\n".join("".join(r) for r in self.buf)

    def _app(self, tracks):
        import tempfile
        from tilawah.tui import App
        d = tempfile.mkdtemp()
        store = Store(os.path.join(d, "t.db"))
        p = Player(store=None, backend=DummyBackend())
        p.set_queue(tracks)
        p.play()
        app = App(store, dict(config.DEFAULTS), p, [], d, refresh=False)
        app.panel = 0
        self.addCleanup(app.close)
        self.addCleanup(store.close)
        return app

    def _tracks(self):
        return [{"reciter": "Nasser Alqatami", "moshaf": "Hafs", "surah": n,
                 "url": f"https://x/{n:03d}.mp3", "duration": 1405,
                 "filepath": f"/x/{n:03d}.mp3", "_via": "saved file"}
                for n in (23, 24, 25)]

    def test_it_says_what_plays_next(self):
        app = self._app(self._tracks())
        sc = self._Screen(26, 90)
        app._paint(sc, static_t=2.0)
        screen = sc.text()
        self.assertIn("next", screen)
        self.assertIn("An-Nur", screen, "the next surah should be named")

    def test_shuffle_and_repeat_are_visible_when_off(self):
        app = self._app(self._tracks())
        sc = self._Screen(26, 90)
        app._paint(sc, static_t=2.0)
        screen = sc.text()
        self.assertIn("shuffle off", screen,
                      "a control the user cannot see is a control they cannot find")
        self.assertIn("repeat off", screen)

    def test_it_says_whether_the_file_is_on_disk(self):
        app = self._app(self._tracks())
        sc = self._Screen(26, 90)
        app._paint(sc, static_t=2.0)
        self.assertIn("on disk", sc.text())

        streamed = [dict(t, filepath="", _via="stream") for t in self._tracks()]
        app2 = self._app(streamed)
        sc2 = self._Screen(26, 90)
        app2._paint(sc2, static_t=2.0)
        self.assertIn("streaming", sc2.text())

    def test_the_arabic_name_is_on_the_screen(self):
        app = self._app(self._tracks())
        sc = self._Screen(26, 90)
        app._paint(sc, static_t=2.0)
        self.assertIn("المؤمنون", sc.text(),
                      "a Qur'an player should name the surah in Arabic")

    def test_the_player_grows_with_the_terminal(self):
        app = self._app(self._tracks())
        small, large = self._Screen(20, 90), self._Screen(40, 90)
        app._paint(small, static_t=2.0)
        app._paint(large, static_t=2.0)

        def box_rows(sc):
            return sum(1 for row in sc.buf if "║" in "".join(row))

        self.assertGreater(box_rows(large), box_rows(small),
                           "the box was a fixed 13 rows whatever the terminal")


class VisualiserTest(unittest.TestCase):
    def test_the_top_row_of_the_meter_can_light(self):
        # thresholds were (height - r) / height, so row 0 needed v >= 1.0 and
        # never filled. At height 2 that blinded half the meter.
        import math
        from tilawah import art
        curve = {"v": [abs(math.sin(i / 7.0)) * 0.95 for i in range(200)],
                 "hop": 0.5}
        rows = art.pulse_rows(curve, 30.0, 300.0, 40, height=2)
        self.assertTrue(rows, "the meter returned nothing")
        self.assertIn("\u2588", rows[0],
                      "the top row of the meter must be reachable")


class TitleTest(unittest.TestCase):
    """Real shelf titles, written by uploaders, not by us."""

    NAMES = ["Yasser Al-Dosari", "Mohammed Al-Lohaidan", "Asim Al-Luhaidan",
             "Ahmad Al-Ajmy", "Ahmad Talib bin Humaid", "Abdullah Qaulan",
             "Ahmad Saud", "Shaik Abu Bakr Al Shatri", "Mishary Alafasi",
             "Abdulbari Mohammad", "Abdul Aziz Al-Ahmad"]

    def p(self, title):
        from tilawah import titles
        return titles.pretty(title, self.NAMES, 0)

    def test_it_finds_the_surah_and_the_reciter(self):
        self.assertEqual(
            self.p("Soothing recitation of Surah Waqiah by Yasser al Dosari, "
                   "MUST WATCH!!!"),
            "056 Al-Waqi'ah  \u00b7  Yasser Al-Dosari")

    def test_a_reciter_named_after_a_surah_is_not_the_surah(self):
        # "Surah At-Tur ... by Muhammad Al-Luhaidan" was read as surah 47,
        # Muhammad, because the reciter is called Muhammad.
        out = self.p("Surah At-Tur (Complete | 1-49) by Muhammad Al-Luhaidan "
                     "- QURAN is LIFE")
        self.assertTrue(out.startswith("052 At-Tur"), out)

    def test_it_reads_a_surah_number(self):
        out = self.p("Muhammad al-Luhaydan - Surah 19 \u00abMaryam\u00bb")
        self.assertTrue(out.startswith("019 Maryam"), out)

    def test_it_keeps_the_ayat(self):
        out = self.p("Remember me I'll Remember you | Sheikh Muhammad "
                     "Al-Luhaidan | Surah Al-Baqarah | Ayah 150-157 | 1446")
        self.assertIn("002 Al-Baqarah", out)
        self.assertIn("ayah 150-157", out)

    def test_it_reads_an_arabic_title(self):
        out = self.p("\u0633\u0648\u0631\u0629 \u0627\u0644\u0645\u0624\u0645\u0646\u0648\u0646 (63-98) "
                     "\u0634\u064a\u062e \u0627\u0628\u0648 \u0628\u0643\u0631 \u0627\u0644\u0634\u0627\u0637\u0631\u064a")
        self.assertTrue(out.startswith("023 Al-Mu'minun"), out)

    def test_it_will_not_guess_a_reciter(self):
        # One word cannot be both halves of the evidence: "Ahmad" was
        # matching both the first name and, loosely, the nisba Humaid.
        out = self.p("Surah Maryam | Ahmad Al Amin")
        self.assertEqual(out, "019 Maryam")

    def test_a_shared_nisba_is_left_unattributed(self):
        # Asim and Mohammed Al-Lohaidan cannot be told apart from the nisba.
        from tilawah import titles
        self.assertIsNone(titles.find_reciter("Al-Luhaidan recitation",
                                              ["Asim Al-Luhaidan",
                                               "Mohammed Al-Lohaidan"]))

    def test_a_common_word_is_not_a_name(self):
        from tilawah import titles
        self.assertIsNone(
            titles.find_reciter("Surah Al-Qalam Quran recitation",
                                ["Abdullah Qaulan"]))

    def test_a_sentence_that_is_not_a_surah_survives(self):
        self.assertEqual(self.p("Who is Allah?"), "Who is Allah?")

    def test_clickbait_goes(self):
        from tilawah import titles
        out = titles.clean("Amazing recitation!!! #quran #shorts")
        self.assertNotIn("#", out)
        self.assertNotIn("!!!", out)


class SearchTest(unittest.TestCase):
    def test_search_reaches_past_the_curated_list(self):
        # Searching only the Top 20 returned nothing for the other 226, with
        # no sign that they existed.
        import tempfile
        from tilawah.tui import App
        d = tempfile.mkdtemp()
        store = Store(os.path.join(d, "t.db"))
        recs = [{"id": i, "name": n, "moshaf": [{"name": "Hafs", "server": "s",
                                                 "surah_list": "1,2"}]}
                for i, n in enumerate(["Mishary Alafasi", "Obscure Reciter"], 1)]
        app = App(store, dict(config.DEFAULTS), Player(store=None,
                  backend=DummyBackend()), recs, d, refresh=False)
        self.addCleanup(app.close)
        self.addCleanup(store.close)
        app.show_all = False
        app.filter = "obscure"
        names = [r["name"] for r in app.visible_reciters()]
        self.assertIn("Obscure Reciter", names)

    def test_escape_clears_the_search(self):
        # Esc left the typed text behind, so the list stayed empty and the
        # user could not tell why.
        import tempfile
        from tilawah.tui import App
        d = tempfile.mkdtemp()
        store = Store(os.path.join(d, "t.db"))
        app = App(store, dict(config.DEFAULTS), Player(store=None,
                  backend=DummyBackend()), [], d, refresh=False)
        self.addCleanup(app.close)
        self.addCleanup(store.close)
        app.mode = "search"
        app.filter = "?"
        app._key(27)
        self.assertEqual(app.filter, "")
        self.assertEqual(app.mode, "browse")


class AdvertisedKeysTest(unittest.TestCase):
    """Every key the footer names must actually do something.

    The Reciters footer read "move: arrows/hjkl/WASD" while A cycled the
    animation and D opened the save dialog, so two of those four letters did
    the opposite of moving and two did nothing at all.
    """

    class _Stub:
        def __init__(self, h, w):
            self.h, self.w = h, w

        def getmaxyx(self):
            return (self.h, self.w)

        def addstr(self, *a):
            pass

        def erase(self):
            pass

        def refresh(self):
            pass

    def _app(self, panel, col=0):
        import tempfile
        from tilawah.tui import App
        d = tempfile.mkdtemp()
        store = Store(os.path.join(d, "t.db"))
        p = Player(store=None, backend=DummyBackend())
        p.set_queue([{"reciter": "R", "moshaf": "M", "surah": n, "url": f"u{n}",
                      "duration": 500} for n in (1, 2, 3)])
        p.play()
        p.index = 1
        p.seek(+60)
        recs = [{"id": i, "name": f"Reciter {i}",
                 "moshaf": [{"name": "Hafs", "server": "s",
                             "surah_list": "1,2,3"}]} for i in range(1, 9)]
        app = App(store, dict(config.DEFAULTS), p, recs, d, refresh=False)
        app.panel = panel
        app.rec_sel, app.sur_sel, app.about_sel = 3, 5, 3
        app.col = col
        app.shelf_sel = 1
        app._shelf_cache = [
            {"present": True, "title": f"Surah Al-Kahf {i}",
             "filepath": f"/x/{i}.mp3", "url": f"https://y/{i}"}
            for i in range(4)]
        self.addCleanup(app.close)
        self.addCleanup(store.close)
        return app

    @staticmethod
    def _state(a):
        try:
            pos = round(a.player.backend.pos(), 2)
        except Exception:
            pos = None
        return (a.panel, a.mode, a.show_help, a.filter, a.rec_sel, a.sur_sel,
                a.shelf_sel, a.about_sel, a.col, a.list_view, a.player.index,
                a.player.volume, a.player.paused, a.player.playing,
                a.player.muted, a.player.shuffle, a.player.repeat, a.msg,
                a.show_all, tuple(a.box), pos, a.anim)

    NAMED = {
        "Space": ord(" "), "Enter": 10, "n": ord("n"), "/": ord("/"),
        "?": ord("?"), "Y": ord("Y"), "D": ord("D"), "Tab": 9,
        "j": ord("j"), "k": ord("k"), "h": ord("h"), "l": ord("l"),
        "w": ord("w"), "a": ord("a"), "s": ord("s"), "d": ord("d"),
    }

    def test_every_key_named_in_the_footer_acts(self):
        from tilawah.tui import HINTS
        import re as _re
        dead = []
        for panel, hint in HINTS.items():
            names = set()
            for token in _re.split(r"\s*-\s*", hint):
                word = token.strip().split()[0] if token.strip() else ""
                if word in self.NAMED:
                    names.add(word)
                for letters in _re.findall(r"\b([a-z]{4})\b", token):
                    if letters in ("hjkl", "wasd"):
                        names.update(letters)
            for name in sorted(names):
                # Try from either column: a key that moves left is inert when
                # the cursor is already at the left, and that is not a bug.
                acted = False
                for col in (0, 1):
                    app = self._app(panel, col)
                    before = self._state(app)
                    app._key(self.NAMED[name])
                    if self._state(app) != before:
                        acted = True
                        break
                if not acted:
                    dead.append(f"panel {panel}: {name}")
        self.assertEqual(dead, [], f"advertised but inert: {dead}")

    def test_uppercase_wasd_is_not_claimed(self):
        from tilawah.tui import HINTS
        self.assertNotIn("WASD", HINTS[1],
                         "A cycles the animation and D saves; they never moved")


class ShelfQueueTest(unittest.TestCase):
    def test_playing_from_the_shelf_queues_the_shelf(self):
        # Enter queued the single track under the cursor, so n and p had
        # nowhere to go and Now Playing always read "end of the list".
        import tempfile
        from tilawah.tui import App
        d = tempfile.mkdtemp()
        store = Store(os.path.join(d, "t.db"))
        p = Player(store=None, backend=DummyBackend())
        app = App(store, dict(config.DEFAULTS), p, [], d, refresh=False)
        self.addCleanup(app.close)
        self.addCleanup(store.close)
        app.panel = 2
        app._shelf_cache = [
            {"present": True, "title": f"Surah Al-Kahf part {i}",
             "filepath": f"/x/{i}.mp3", "url": f"https://y/{i}"}
            for i in range(4)]
        app.shelf_sel = 1
        app._key(10)
        self.assertEqual(len(p.queue), 4, "the whole shelf should be queued")
        self.assertEqual(p.index, 1, "and it should start where the cursor was")
        self.assertIsNotNone(p.peek_next(), "so next has somewhere to go")
