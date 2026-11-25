import importlib.util
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace


def load_transcribe():
    path = Path(__file__).resolve().parents[1] / "server" / "image" / "transcribe.py"
    spec = importlib.util.spec_from_file_location("reelbox_transcribe", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FormatTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()

    def test_timestamp(self):
        """id: ADR-0005"""
        self.assertEqual(self.mod.format_timestamp(0), "00:00:00.000")
        self.assertEqual(self.mod.format_timestamp(1.5), "00:00:01.500")
        self.assertEqual(self.mod.format_timestamp(3661.25), "01:01:01.250")
        self.assertEqual(self.mod.format_timestamp(-2), "00:00:00.000")

    def test_txt_is_the_spoken_words(self):
        """id: ADR-0005"""
        text = self.mod.format_txt(
            [
                {"start": 0, "end": 1.2, "text": "  Hello  there "},
                SimpleNamespace(start=1.2, end=2, text="from the reel"),
                {"start": 2, "end": 3, "text": "   "},
            ]
        )
        self.assertEqual(text, "Hello there\nfrom the reel\n")

    def test_vtt_has_timings_and_escapes_text(self):
        """id: ADR-0005"""
        vtt = self.mod.format_vtt(
            [
                {"start": 0, "end": 1.25, "text": "Tom & Jerry <3>"},
            ]
        )
        self.assertTrue(vtt.startswith("WEBVTT\n"))
        self.assertIn("00:00:00.000 --> 00:00:01.250\n", vtt)
        self.assertIn("Tom &amp; Jerry &lt;3&gt;\n", vtt)
        self.assertNotIn("<3>", vtt)

    def test_empty_speech_still_has_a_vtt_header(self):
        """id: ADR-0005"""
        self.assertEqual(self.mod.format_txt([]), "")
        self.assertEqual(
            self.mod.format_vtt([{"start": 0, "end": 1, "text": "  "}]), "WEBVTT\n"
        )

    def test_zero_length_cue_is_at_least_one_millisecond(self):
        """id: ADR-0005"""
        vtt = self.mod.format_vtt([{"start": 1, "end": 1, "text": "hi"}])
        self.assertIn("00:00:01.000 --> 00:00:01.001", vtt)

    def test_transcript_sits_beside_the_media_file(self):
        """id: ADR-0005"""
        txt, vtt = self.mod.transcript_paths(Path("/downloads/saved reels/clip.MP4"))
        self.assertEqual(txt, Path("/downloads/saved reels/clip.txt"))
        self.assertEqual(vtt, Path("/downloads/saved reels/clip.vtt"))


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()
        import tempfile

        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root))

    def test_directory_keeps_video_and_audio_and_skips_photos(self):
        """id: ADR-0005"""
        folder = self.root / "saved reels"
        folder.mkdir()
        (folder / "clip.mp4").write_bytes(b"video")
        (folder / "song.m4a").write_bytes(b"audio")
        (folder / "cover.jpg").write_bytes(b"photo")
        (folder / "clip.info.json").write_text("{}", encoding="utf-8")
        nested = folder / "more"
        nested.mkdir()
        (nested / "other.webm").write_bytes(b"video")
        found = self.mod.collect_media([folder, nested / "other.webm"])
        self.assertEqual(
            [path.name for path in found],
            ["clip.mp4", "other.webm", "song.m4a"],
        )

    def test_explicit_photo_is_rejected(self):
        """id: ADR-0005"""
        photo = self.root / "still.png"
        photo.write_bytes(b"photo")
        with self.assertRaises(self.mod.UserError) as caught:
            self.mod.collect_media([photo])
        self.assertIn("audio track", str(caught.exception))

    def test_missing_file_is_rejected(self):
        """id: ADR-0005"""
        with self.assertRaises(self.mod.UserError):
            self.mod.collect_media([self.root / "missing.mp4"])


class ModelGuardTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()
        import tempfile

        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root))

    def test_import_does_not_load_faster_whisper(self):
        """id: ADR-0005"""
        self.assertNotIn("faster_whisper", sys.modules)

    def _quiet_worker(self, *args, **kwargs):
        import contextlib

        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            status = self.mod.worker_main(*args, **kwargs)
        return status, stdout.getvalue()

    def test_missing_weights_do_not_call_the_loader(self):
        """id: ADR-0005"""

        def factory(*_args, **_kwargs):
            raise AssertionError("weights should not be downloaded")

        status, out = self._quiet_worker(
            "base",
            self.root,
            False,
            None,
            factory=factory,
            stdin=io.StringIO(""),
        )
        self.assertEqual(status, 1)
        self.assertTrue(out.startswith("FAIL\t"))

    def test_cached_weights_load_on_cpu_without_download(self):
        """id: ADR-0005"""
        cache = (
            self.root / "models--Systran--faster-whisper-base" / "snapshots" / "abc123"
        )
        cache.mkdir(parents=True)
        (cache / "model.bin").write_bytes(b"not-a-real-model")
        calls = []

        def factory(*args, **kwargs):
            calls.append((args, kwargs))
            return SimpleNamespace(transcribe=lambda *_a, **_k: ([], None))

        def boom(**_kwargs):
            raise AssertionError("cached weights must not be downloaded")

        status, out = self._quiet_worker(
            "base",
            self.root,
            True,
            None,
            factory=factory,
            snapshot_download=boom,
            stdin=io.StringIO(""),
        )
        self.assertEqual(status, 0)
        self.assertEqual(calls[0][0], (str(cache),))
        self.assertEqual(calls[0][1]["device"], "cpu")
        self.assertEqual(calls[0][1]["compute_type"], "int8")
        self.assertTrue(calls[0][1]["local_files_only"])
        self.assertNotIn("download_root", calls[0][1])
        self.assertNotIn("cuda", calls[0][1].values())
        self.assertNotIn("TEMP\t", out)

    def test_local_model_directory_is_used_as_is(self):
        """id: ADR-0005"""
        local = self.root / "converted"
        local.mkdir()
        (local / "model.bin").write_bytes(b"x")
        calls = []

        def factory(*args, **kwargs):
            calls.append((args, kwargs))
            return SimpleNamespace(transcribe=lambda *_a, **_k: ([], None))

        status, out = self._quiet_worker(
            str(local),
            self.root / "empty",
            False,
            None,
            factory=factory,
            stdin=io.StringIO(""),
        )
        self.assertEqual(status, 0)
        self.assertEqual(calls[0][0], (str(local),))
        self.assertEqual(calls[0][1]["device"], "cpu")
        self.assertTrue(calls[0][1]["local_files_only"])
        self.assertNotIn("download_root", calls[0][1])
        self.assertNotIn("TEMP\t", out)

    def test_cached_weights_stay_local_even_if_download_is_allowed(self):
        """id: ADR-0005"""
        cache = (
            self.root / "models--Systran--faster-whisper-small" / "snapshots" / "abc123"
        )
        cache.mkdir(parents=True)
        (cache / "model.bin").write_bytes(b"not-a-real-model")
        calls = []

        def factory(*args, **kwargs):
            calls.append((args, kwargs))
            return SimpleNamespace(transcribe=lambda *_a, **_k: ([], None))

        def boom(**_kwargs):
            raise AssertionError("cached weights must not be downloaded")

        status, _out = self._quiet_worker(
            "small",
            self.root,
            True,
            None,
            factory=factory,
            snapshot_download=boom,
            stdin=io.StringIO(""),
        )
        self.assertEqual(status, 0)
        self.assertEqual(calls[0][0], (str(cache),))
        self.assertTrue(calls[0][1]["local_files_only"])
        self.assertEqual(calls[0][1]["device"], "cpu")

    def test_medium_download_names_the_multilingual_repo(self):
        """id: ADR-0005"""
        spec = self.mod.download_spec("medium", self.root)
        self.assertEqual(spec["repo_id"], "Systran/faster-whisper-medium")
        self.assertNotIn("medium.en", spec["repo_id"])
        self.assertIn("model.bin", spec["allow_patterns"])

    def test_download_prints_the_cache_without_touching_the_network(self):
        """id: ADR-0005"""
        import contextlib
        import os

        calls = []

        def fake_snapshot(**kwargs):
            calls.append(kwargs)
            cache = (
                self.root
                / "models--Systran--faster-whisper-medium"
                / "snapshots"
                / "rev"
            )
            cache.mkdir(parents=True)
            (cache / "model.bin").write_bytes(b"x")

        previous = os.environ.get("REELBOX_WHISPER_CACHE_DISPLAY")
        os.environ["REELBOX_WHISPER_CACHE_DISPLAY"] = (
            "/Users/ada/.cache/huggingface/hub"
        )
        buf = io.StringIO()
        try:
            with contextlib.redirect_stderr(buf):
                self.mod.prepare_model_dir(
                    "medium",
                    self.root,
                    True,
                    snapshot_download=fake_snapshot,
                )
        finally:
            if previous is None:
                os.environ.pop("REELBOX_WHISPER_CACHE_DISPLAY", None)
            else:
                os.environ["REELBOX_WHISPER_CACHE_DISPLAY"] = previous
        self.assertIn(
            "downloading Whisper medium into /Users/ada/.cache/huggingface/hub",
            buf.getvalue(),
        )
        self.assertEqual(calls[0]["repo_id"], "Systran/faster-whisper-medium")
        self.assertTrue(self.mod.weights_present("medium", self.root))

    def test_download_runs_before_the_model_is_constructed(self):
        """id: ADR-0005"""
        import contextlib

        order = []

        def fake_snapshot(**kwargs):
            order.append("download")
            self.assertEqual(kwargs["repo_id"], "Systran/faster-whisper-medium")
            self.assertFalse(kwargs["local_files_only"])
            cache = (
                self.root
                / "models--Systran--faster-whisper-medium"
                / "snapshots"
                / "rev"
            )
            cache.mkdir(parents=True)
            (cache / "model.bin").write_bytes(b"x")

        def factory(*args, **kwargs):
            order.append("factory")
            self.assertTrue((Path(args[0]) / "model.bin").is_file())
            self.assertEqual(kwargs["device"], "cpu")
            self.assertEqual(kwargs["compute_type"], "int8")
            self.assertTrue(kwargs["local_files_only"])
            return SimpleNamespace(transcribe=lambda *_a, **_k: ([], None))

        with (
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            status = self.mod.worker_main(
                "medium",
                self.root,
                True,
                None,
                factory=factory,
                snapshot_download=fake_snapshot,
                stdin=io.StringIO(""),
            )
        self.assertEqual(status, 0)
        self.assertEqual(order, ["download", "factory"])

    def test_download_is_allowed_only_when_requested(self):
        """id: ADR-0005"""
        import contextlib

        calls = []

        def fake_snapshot(**kwargs):
            calls.append(kwargs)
            cache = (
                self.root
                / "models--Systran--faster-whisper-small"
                / "snapshots"
                / "rev"
            )
            cache.mkdir(parents=True)
            (cache / "model.bin").write_bytes(b"x")

        with contextlib.redirect_stderr(io.StringIO()):
            self.mod.prepare_model_dir(
                "small",
                self.root,
                True,
                snapshot_download=fake_snapshot,
            )
        self.assertEqual(calls[0]["repo_id"], "Systran/faster-whisper-small")
        self.assertFalse(calls[0]["local_files_only"])

        def boom(**_kwargs):
            raise AssertionError("download is disabled")

        with self.assertRaises(self.mod.ModelNotAvailable):
            self.mod.prepare_model_dir(
                "base",
                self.root / "empty",
                False,
                snapshot_download=boom,
            )

    def test_unknown_model_name_is_rejected_before_download(self):
        """id: ADR-0005"""

        def fake_snapshot(**_kwargs):
            raise AssertionError("unknown model should not be downloaded")

        with self.assertRaises(self.mod.UserError):
            self.mod.prepare_model_dir(
                "../weights",
                self.root,
                True,
                snapshot_download=fake_snapshot,
            )

    def test_allow_download_env(self):
        """id: ADR-0005"""
        import os

        key = "REELBOX_WHISPER_ALLOW_DOWNLOAD"
        previous = os.environ.get(key)
        try:
            os.environ.pop(key, None)
            self.assertTrue(self.mod.allow_download_from_env())
            os.environ[key] = "0"
            self.assertFalse(self.mod.allow_download_from_env())
            os.environ[key] = "yes"
            self.assertTrue(self.mod.allow_download_from_env())
        finally:
            if previous is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = previous


class RunTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()
        import tempfile

        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root))
        self.media = self.root / "saved reels" / "clip.mp4"
        self.media.parent.mkdir()
        self.media.write_bytes(b"video")

    def _factory(self, segments=None, fail=False):
        parent = self

        class FakeModel:
            calls = 0

            def transcribe(self, path, **kwargs):
                FakeModel.calls += 1
                parent.assertTrue(kwargs.get("vad_filter"))
                parent.assertNotIn("initial_prompt", kwargs)
                parent.assertNotIn("hotwords", kwargs)
                parent.assertEqual(Path(path), parent.media)
                if fail:
                    raise RuntimeError("decode failed")
                produced = segments
                if produced is None:
                    produced = [
                        SimpleNamespace(start=0.0, end=1.25, text=" hello there")
                    ]
                return produced, None

        def factory(*_args, **_kwargs):
            factory.calls += 1
            return FakeModel()

        factory.calls = 0
        factory.model = FakeModel
        return factory

    def test_writes_txt_and_vtt_beside_the_video(self):
        """id: ADR-0005"""
        factory = self._factory()
        out = io.StringIO()
        status = self.mod.run(
            [self.media],
            model_name="base",
            model_dir=self.root / "models",
            allow_download=True,
            force=False,
            language="en",
            factory=factory,
            stdout=out,
        )
        self.assertEqual(status, 0)
        self.assertEqual(factory.calls, 1)
        txt = self.media.with_suffix(".txt")
        vtt = self.media.with_suffix(".vtt")
        self.assertEqual(txt.read_text(encoding="utf-8"), "hello there\n")
        self.assertIn("hello there", vtt.read_text(encoding="utf-8"))
        self.assertIn(str(txt), out.getvalue())
        self.assertFalse(txt.with_name(txt.name + ".partial").exists())

    def test_existing_transcript_skips_the_model(self):
        """id: ADR-0005"""
        txt = self.media.with_suffix(".txt")
        txt.write_text("already there\n", encoding="utf-8")

        def factory(*_args, **_kwargs):
            raise AssertionError("model should not load when the transcript exists")

        out = io.StringIO()
        status = self.mod.run(
            [self.media.parent],
            model_name="base",
            model_dir=self.root / "models",
            allow_download=False,
            force=False,
            language=None,
            factory=factory,
            stdout=out,
        )
        self.assertEqual(status, 0)
        self.assertIn("transcript exists", out.getvalue())
        self.assertIn("Pass --force", out.getvalue())
        self.assertEqual(txt.read_text(encoding="utf-8"), "already there\n")

    def test_force_rewrites_an_existing_transcript(self):
        """id: ADR-0005"""
        txt = self.media.with_suffix(".txt")
        txt.write_text("old\n", encoding="utf-8")
        out = io.StringIO()
        seen = {}

        class FakeModel:
            def transcribe(self, path, **kwargs):
                seen["while_transcribing"] = out.getvalue()
                seen["kwargs"] = kwargs
                seen["path"] = path
                return [SimpleNamespace(start=0.0, end=1.25, text=" hello there")], None

        def factory(*_args, **_kwargs):
            seen["before_load"] = out.getvalue()
            return FakeModel()

        status = self.mod.run(
            [self.media],
            model_name="medium",
            model_dir=self.root / "models",
            allow_download=True,
            force=True,
            language=None,
            factory=factory,
            stdout=out,
        )
        self.assertEqual(status, 0)
        self.assertIn(
            "re-transcribing 1 file(s) with Whisper medium",
            seen["before_load"],
        )
        self.assertIn(str(self.media), seen["before_load"])
        self.assertIn(
            "re-transcribing 1 file(s) with Whisper medium", seen["while_transcribing"]
        )
        self.assertTrue(seen["kwargs"].get("vad_filter"))
        self.assertNotIn("initial_prompt", seen["kwargs"])
        self.assertEqual(Path(seen["path"]), self.media)
        self.assertEqual(txt.read_text(encoding="utf-8"), "hello there\n")

    def test_a_failure_is_reported_and_the_command_continues(self):
        """id: ADR-0005"""
        other = self.media.with_name("other.mp4")
        other.write_bytes(b"video")
        calls = {"n": 0}

        class FakeModel:
            def transcribe(self, path, **_kwargs):
                calls["n"] += 1
                if Path(path).name == "clip.mp4":
                    raise RuntimeError("decode failed")
                return [SimpleNamespace(start=0, end=1, text="second file")], None

        err = io.StringIO()
        out = io.StringIO()
        status = self.mod.run(
            [self.media.parent],
            model_name="base",
            model_dir=self.root / "models",
            allow_download=True,
            force=False,
            language=None,
            factory=lambda *_args, **_kwargs: FakeModel(),
            stdout=out,
            stderr=err,
        )
        self.assertEqual(status, 1)
        self.assertIn("decode failed", err.getvalue())
        self.assertEqual(
            other.with_suffix(".txt").read_text(encoding="utf-8"), "second file\n"
        )
        self.assertFalse(self.media.with_suffix(".txt").exists())

    def test_no_media_does_not_load_a_model(self):
        """id: ADR-0005"""
        empty = self.root / "empty"
        empty.mkdir()

        def factory(*_args, **_kwargs):
            raise AssertionError("nothing to transcribe")

        out = io.StringIO()
        status = self.mod.run(
            [empty],
            model_name="base",
            model_dir=self.root / "models",
            allow_download=False,
            force=False,
            language=None,
            factory=factory,
            stdout=out,
        )
        self.assertEqual(status, 0)
        self.assertIn("No video or audio", out.getvalue())

    def test_skip_and_plan_list_print_downloads_relative_paths(self):
        """id: ADR-0005"""
        import os

        folder = self.root / "instagram" / "ada" / "saved videos"
        folder.mkdir(parents=True)
        kept = folder / "someone - a very long filename.mp4"
        kept.write_bytes(b"video")
        kept.with_suffix(".txt").write_text("already\n", encoding="utf-8")
        pending = folder / "other clip.mp4"
        pending.write_bytes(b"video")
        seen = {}

        class FakeModel:
            def transcribe(self, path, **_kwargs):
                seen["path"] = path
                return [SimpleNamespace(start=0, end=1, text=" words ")], None

        previous_root = self.mod.DOWNLOAD_ROOT
        previous = os.environ.get("REELBOX_DOWNLOADS_DISPLAY")
        self.mod.DOWNLOAD_ROOT = self.root
        os.environ["REELBOX_DOWNLOADS_DISPLAY"] = "/Users/ada/reelbox/downloads"
        out = io.StringIO()
        try:
            status = self.mod.run(
                [folder],
                model_name="base",
                model_dir=self.root / "models",
                allow_download=True,
                force=False,
                language=None,
                factory=lambda *_args, **_kwargs: FakeModel(),
                stdout=out,
            )
        finally:
            self.mod.DOWNLOAD_ROOT = previous_root
            if previous is None:
                os.environ.pop("REELBOX_DOWNLOADS_DISPLAY", None)
            else:
                os.environ["REELBOX_DOWNLOADS_DISPLAY"] = previous
        text = out.getvalue()
        self.assertEqual(status, 0)
        self.assertIn(
            "skip downloads/instagram/ada/saved videos/someone - a very long filename.mp4 (transcript exists)",
            text,
        )
        self.assertIn("  downloads/instagram/ada/saved videos/other clip.mp4", text)
        self.assertIn("wrote downloads/instagram/ada/saved videos/other clip.txt", text)
        self.assertNotIn("/Users/ada", text)
        self.assertNotIn(str(self.root), text)
        self.assertEqual(Path(seen["path"]), pending)
        self.assertEqual(
            kept.with_suffix(".txt").read_text(encoding="utf-8"), "already\n"
        )
        self.assertEqual(
            pending.with_suffix(".txt").read_text(encoding="utf-8"), "words\n"
        )


class CliTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()

    def test_default_model_is_multilingual_medium(self):
        """id: ADR-0005"""
        import os

        key = "REELBOX_WHISPER_MODEL"
        previous = os.environ.get(key)
        os.environ.pop(key, None)
        try:
            args = self.mod.parse_args([])
            self.assertEqual(args.model, "medium")
            self.assertIsNone(args.language)
            self.assertEqual(
                self.mod.repo_id_for("medium"),
                "Systran/faster-whisper-medium",
            )
            self.assertNotEqual(
                self.mod.repo_id_for("medium"),
                self.mod.repo_id_for("medium.en"),
            )
            os.environ[key] = "small"
            self.assertEqual(self.mod.parse_args([]).model, "small")
        finally:
            if previous is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = previous

    def test_auto_language_sends_no_vocabulary(self):
        """id: ADR-0005"""
        seen = {}

        class FakeModel:
            def transcribe(self, path, **kwargs):
                seen["path"] = path
                seen["kwargs"] = kwargs
                return [], None

        media = Path("/tmp/clip.mp4")
        self.mod.transcribe_file(media, FakeModel(), language=None)
        self.assertEqual(seen["kwargs"], {"vad_filter": True})
        self.assertNotIn("initial_prompt", seen["kwargs"])
        self.assertNotIn("hotwords", seen["kwargs"])

    def test_parse_options(self):
        """id: ADR-0005"""
        args = self.mod.parse_args(
            [
                "--model",
                "small",
                "--language",
                "en",
                "--force",
                "--no-download",
                "/downloads/clip.mp4",
            ]
        )
        self.assertEqual(args.model, "small")
        self.assertEqual(args.language, "en")
        self.assertTrue(args.force)
        self.assertTrue(args.no_download)
        self.assertEqual(args.paths, ["/downloads/clip.mp4"])

    def test_language_must_be_letters(self):
        """id: ADR-0005"""
        with self.assertRaises(self.mod.UserError):
            self.mod.validate_language("en-US")

    def test_shown_path_is_relative_to_downloads(self):
        """id: ADR-0005"""
        import os
        import tempfile

        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root))
        media = root / "instagram" / "clip.mp4"
        media.parent.mkdir()
        media.write_bytes(b"x")
        previous_root = self.mod.DOWNLOAD_ROOT
        previous = os.environ.get("REELBOX_DOWNLOADS_DISPLAY")
        self.mod.DOWNLOAD_ROOT = root
        os.environ["REELBOX_DOWNLOADS_DISPLAY"] = "/Users/ada/reelbox/downloads"
        try:
            self.assertEqual(self.mod.shown_path(media), "downloads/instagram/clip.mp4")
            self.assertNotIn("/Users/ada", self.mod.shown_path(media))
            host = Path(
                "/Users/ada/reelbox/downloads/youtube/watch-later/videos/clip.mp4"
            )
            self.mod.DOWNLOAD_ROOT = Path("/downloads")
            self.assertEqual(
                self.mod.shown_path(host),
                "downloads/youtube/watch-later/videos/clip.mp4",
            )
            self.assertEqual(
                self.mod.shown_path(Path("/tmp/elsewhere.mp4")), "/tmp/elsewhere.mp4"
            )
        finally:
            self.mod.DOWNLOAD_ROOT = previous_root
            if previous is None:
                os.environ.pop("REELBOX_DOWNLOADS_DISPLAY", None)
            else:
                os.environ["REELBOX_DOWNLOADS_DISPLAY"] = previous


class MemoryAndWorkerTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()
        import tempfile

        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root))

    def test_medium_is_skipped_when_it_would_be_killed(self):
        """id: ADR-0005"""
        chain, note = self.mod.fallback_chain("medium", 1500 * 1024**2)
        self.assertEqual(chain[0], "base")
        self.assertIn("base", chain)
        self.assertIn("killed", note)
        self.assertNotEqual(chain[0], "medium")

    def test_medium_stays_when_memory_is_enough(self):
        """id: ADR-0005"""
        chain, note = self.mod.fallback_chain("medium", 16 * 1024**3)
        self.assertEqual(chain[0], "medium")
        self.assertIsNone(note)
        self.assertIn("tiny", chain)

    def test_distil_models_use_their_own_size(self):
        """id: ADR-0005"""
        large = self.mod.ram_needed("large-v3")
        medium = self.mod.ram_needed("medium")
        small = self.mod.ram_needed("small")
        self.assertEqual(self.mod.ram_needed("large-v3-turbo"), medium)
        self.assertLess(self.mod.ram_needed("turbo"), large)
        for name in ("distil-large-v2", "distil-large-v3", "distil-large-v3.5"):
            need = self.mod.ram_needed(name)
            self.assertLess(need, large)
            self.assertLessEqual(need, medium)
            chain, note = self.mod.fallback_chain(name, 5 * 1024**3)
            self.assertEqual(chain[0], name)
            self.assertIsNone(note)
        self.assertLess(self.mod.ram_needed("distil-medium.en"), medium)
        self.assertLess(self.mod.ram_needed("distil-small.en"), small)
        fitted, note = self.mod.fallback_chain("distil-medium.en", 3 * 1024**3)
        self.assertEqual(fitted[0], "distil-medium.en")
        self.assertIsNone(note)
        self.assertTrue(all(name.endswith(".en") for name in fitted))
        downgraded, _note = self.mod.fallback_chain("medium", 3 * 1024**3)
        self.assertNotEqual(downgraded[0], "medium")

    def test_english_model_falls_back_to_english_models(self):
        """id: ADR-0005"""
        chain, note = self.mod.fallback_chain("medium.en", 1500 * 1024**2)
        self.assertEqual(chain[0], "base.en")
        self.assertIn("tiny.en", chain)
        self.assertTrue(all(name.endswith(".en") for name in chain))
        self.assertIn("killed", note)
        roomy, quiet = self.mod.fallback_chain("small.en", 16 * 1024**3)
        self.assertEqual(roomy, ["small.en", "base.en", "tiny.en"])
        self.assertIsNone(quiet)
        tight, _note = self.mod.fallback_chain("distil-small.en", 1500 * 1024**2)
        self.assertEqual(tight[0], "base.en")
        self.assertTrue(all(name.endswith(".en") for name in tight))

    def test_custom_repo_without_a_known_size_is_unchanged(self):
        """id: ADR-0005"""
        self.assertEqual(self.mod.ram_needed("org/my-whisper"), 4 * 1024**3)
        self.assertEqual(
            self.mod.ram_needed("Systran/faster-whisper-tiny"),
            self.mod.ram_needed("tiny"),
        )
        chain, note = self.mod.fallback_chain("org/my-whisper", 16 * 1024**3)
        self.assertEqual(chain[0], "org/my-whisper")
        self.assertIsNone(note)
        self.assertIn("medium", chain)
        self.assertNotIn("large-v3", chain)
        self.assertIsNone(self.mod.fallback_chain("org/my-whisper", None)[1])
        self.assertEqual(
            self.mod.fallback_chain("org/my-whisper", None)[0],
            ["org/my-whisper"],
        )

    def _huggingface_snapshot(self, model_name="medium"):
        repo = "models--Systran--faster-whisper-" + model_name
        folder = self.root / repo
        blob = folder / "blobs" / "abc"
        blob.parent.mkdir(parents=True)
        blob.write_bytes(b"weights")
        snapshot = folder / "snapshots" / "rev"
        snapshot.mkdir(parents=True)
        (snapshot / "model.bin").symlink_to(Path("../../blobs/abc"))
        (snapshot / "tokenizer.json").write_text("{}", encoding="utf-8")
        return snapshot

    def test_existing_snapshot_is_reused_without_download(self):
        """id: ADR-0005"""
        snapshot = self._huggingface_snapshot()

        def fake_snapshot(**_kwargs):
            raise AssertionError("a cached model must not be downloaded again")

        path = self.mod.prepare_model_dir(
            "medium",
            self.root,
            True,
            snapshot_download=fake_snapshot,
        )
        self.assertNotEqual(path, snapshot)
        self.assertNotIn(self.root, path.parents)
        self.assertFalse((path / "model.bin").is_symlink())
        self.assertEqual((path / "model.bin").read_bytes(), b"weights")
        self.assertTrue((snapshot / "model.bin").is_symlink())
        self.assertFalse((self.root / "ct2").exists())

    def test_regular_snapshot_is_the_cache_directory(self):
        """id: ADR-0005"""
        snapshot = (
            self.root / "models--Systran--faster-whisper-base" / "snapshots" / "rev"
        )
        snapshot.mkdir(parents=True)
        (snapshot / "model.bin").write_bytes(b"weights")

        def fake_snapshot(**_kwargs):
            raise AssertionError("a cached model must not be downloaded again")

        path = self.mod.prepare_model_dir(
            "base",
            self.root,
            False,
            snapshot_download=fake_snapshot,
        )
        self.assertEqual(path, snapshot)
        self.assertFalse((path / "model.bin").is_symlink())

    def test_symlink_snapshot_is_not_rewritten(self):
        """id: ADR-0005"""
        snapshot = self._huggingface_snapshot("small")
        path = self.mod.readable_model_dir(snapshot)
        self.assertNotEqual(path, snapshot)
        self.assertNotIn(self.root, path.parents)
        self.assertFalse((path / "model.bin").is_symlink())
        self.assertEqual((path / "model.bin").read_bytes(), b"weights")
        self.assertEqual((path / "tokenizer.json").read_text(encoding="utf-8"), "{}")
        self.assertTrue((snapshot / "model.bin").is_symlink())

    def test_download_uses_the_hub_cache_and_not_a_second_directory(self):
        """id: ADR-0005"""
        import contextlib

        def fake_snapshot(*_args, **kwargs):
            self.assertNotIn("local_dir", kwargs)
            self.assertEqual(kwargs["cache_dir"], str(self.root))
            self.assertEqual(kwargs["repo_id"], "Systran/faster-whisper-medium")
            self.assertFalse(kwargs["local_files_only"])
            repo = self.root / "models--Systran--faster-whisper-medium"
            blob = repo / "blobs" / "abc"
            blob.parent.mkdir(parents=True)
            blob.write_bytes(b"weights")
            snapshot = repo / "snapshots" / "rev"
            snapshot.mkdir(parents=True)
            (snapshot / "model.bin").symlink_to(Path("../../blobs/abc"))

        with contextlib.redirect_stderr(io.StringIO()):
            path = self.mod.prepare_model_dir(
                "medium",
                self.root,
                True,
                snapshot_download=fake_snapshot,
            )
        self.assertEqual((path / "model.bin").read_bytes(), b"weights")
        self.assertFalse((self.root / "ct2").exists())

    def test_missing_model_does_not_download_when_disabled(self):
        """id: ADR-0005"""

        def fake_snapshot(**_kwargs):
            raise AssertionError("download is disabled")

        with self.assertRaises(self.mod.ModelNotAvailable):
            self.mod.prepare_model_dir(
                "medium",
                self.root,
                False,
                snapshot_download=fake_snapshot,
            )

    def test_killed_model_load_still_transcribes_with_the_next_model(self):
        """id: ADR-0005"""
        media = self.root / "clip.mp4"
        media.write_bytes(b"video")

        class Proc:
            def __init__(self, lines, code_when_empty=None):
                self._lines = list(lines)
                self._code_when_empty = code_when_empty
                self.returncode = None
                self.stdin = io.StringIO()
                self.stdout = self

            def readline(self):
                if self._lines:
                    return self._lines.pop(0)
                if self._code_when_empty is not None:
                    self.returncode = self._code_when_empty
                return ""

            def poll(self):
                return self.returncode

            def wait(self, timeout=None):
                if self.returncode is None:
                    self.returncode = 0
                return self.returncode

            def kill(self):
                self.returncode = -9

        started = []

        def start(name):
            started.append(name)
            if name == "medium":
                return Proc([], 137)
            return Proc(["READY\n", "OK\n"])

        out = io.StringIO()
        err = io.StringIO()
        status = self.mod.drive_transcription(
            [media],
            ["medium", "base"],
            start,
            out,
            err,
        )
        self.assertEqual(status, 0)
        self.assertEqual(started, ["medium", "base"])
        self.assertIn(f"wrote {media.with_suffix('.txt')}", out.getvalue())
        self.assertIn("using Whisper base", err.getvalue())

    def test_a_crash_on_one_file_continues_with_the_next(self):
        """id: ADR-0005"""
        first = self.root / "a.mp4"
        second = self.root / "b.mp4"
        first.write_bytes(b"a")
        second.write_bytes(b"b")
        procs = [
            ProcLines(["READY\n", "OK\n"], 139),
            ProcLines(["READY\n", "OK\n"], None),
        ]

        def start(_name):
            return procs.pop(0)

        out = io.StringIO()
        err = io.StringIO()
        status = self.mod.drive_transcription(
            [first, second],
            ["small"],
            start,
            out,
            err,
        )
        self.assertEqual(status, 0)
        self.assertIn(str(first.with_suffix(".txt")), out.getvalue())
        self.assertIn(str(second.with_suffix(".txt")), out.getvalue())

    def test_host_absolute_symlink_is_reused(self):
        """id: ADR-0005"""
        import os

        repo = self.root / "models--Systran--faster-whisper-tiny"
        blob = repo / "blobs" / "abc"
        blob.parent.mkdir(parents=True)
        blob.write_bytes(b"weights")
        snapshot = repo / "snapshots" / "rev"
        snapshot.mkdir(parents=True)
        (repo / "refs").mkdir()
        (repo / "refs" / "main").write_text("rev\n", encoding="utf-8")
        host = Path(
            "/Users/ada/.cache/huggingface/hub/"
            "models--Systran--faster-whisper-tiny/blobs/abc"
        )
        (snapshot / "model.bin").symlink_to(host)
        (snapshot / "tokenizer.json").symlink_to(host)

        def fake_snapshot(**_kwargs):
            raise AssertionError("a cached model must not be downloaded again")

        self.assertTrue(self.mod.weights_present("tiny", self.root))
        path = self.mod.prepare_model_dir(
            "tiny",
            self.root,
            True,
            snapshot_download=fake_snapshot,
        )
        self.addCleanup(lambda: __import__("shutil").rmtree(path, ignore_errors=True))
        self.assertNotEqual(path, snapshot)
        self.assertEqual((path / "model.bin").read_bytes(), b"weights")
        self.assertEqual((path / "tokenizer.json").read_bytes(), b"weights")
        self.assertFalse((path / "model.bin").is_symlink())
        self.assertTrue((snapshot / "model.bin").is_symlink())
        self.assertEqual(os.readlink(snapshot / "model.bin"), str(host))

    def test_failed_copy_does_not_keep_a_temp_dir(self):
        """id: ADR-0005"""
        import tempfile

        snapshot = self.root / "snap"
        snapshot.mkdir()
        (snapshot / "model.bin").symlink_to(Path("/missing/model.bin"))
        before = set(Path(tempfile.gettempdir()).glob("reelbox-whisper-*"))
        with self.assertRaises(self.mod.ModelNotAvailable):
            self.mod.readable_model_dir(snapshot)
        after = set(Path(tempfile.gettempdir()).glob("reelbox-whisper-*"))
        self.assertEqual(before, after)

    def test_worker_transcribes_and_deletes_the_temp_copy(self):
        """id: ADR-0005"""
        import contextlib

        snapshot = self._huggingface_snapshot("base")
        media = self.root / "clip.mp4"
        media.write_bytes(b"video")
        seen = {}

        class FakeModel:
            def transcribe(self, path, **kwargs):
                seen["media"] = path
                seen["kwargs"] = kwargs
                return [SimpleNamespace(start=0.0, end=1.0, text=" hello ")], None

        def factory(path, **kwargs):
            seen["model"] = Path(path)
            seen["factory"] = kwargs
            self.assertEqual((Path(path) / "model.bin").read_bytes(), b"weights")
            self.assertFalse((Path(path) / "model.bin").is_symlink())
            return FakeModel()

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = self.mod.worker_main(
                "base",
                self.root,
                False,
                "en",
                factory=factory,
                stdin=io.StringIO(f"{media}\n"),
            )
        self.assertEqual(status, 0)
        self.assertIn("OK", out.getvalue())
        self.assertIn("TEMP\t", out.getvalue())
        self.assertEqual(
            media.with_suffix(".txt").read_text(encoding="utf-8"), "hello\n"
        )
        self.assertTrue(media.with_suffix(".vtt").is_file())
        self.assertEqual(seen["kwargs"].get("language"), "en")
        self.assertTrue(seen["kwargs"].get("vad_filter"))
        self.assertEqual(seen["factory"]["device"], "cpu")
        self.assertEqual(seen["factory"]["compute_type"], "int8")
        self.assertTrue(seen["factory"]["local_files_only"])
        self.assertNotEqual(seen["model"], snapshot)
        self.assertFalse(seen["model"].exists())
        self.assertTrue((snapshot / "model.bin").is_symlink())

    def test_worker_deletes_the_temp_copy_when_load_fails(self):
        """id: ADR-0005"""
        import contextlib

        self._huggingface_snapshot("small")
        seen = {}

        def factory(path, **_kwargs):
            seen["path"] = Path(path)
            self.assertTrue(seen["path"].is_dir())
            raise RuntimeError("cannot load")

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = self.mod.worker_main(
                "small",
                self.root,
                False,
                None,
                factory=factory,
                stdin=io.StringIO(""),
            )
        self.assertEqual(status, 1)
        self.assertIn("cannot load", out.getvalue())
        self.assertIn("TEMP\t", out.getvalue())
        self.assertFalse(seen["path"].exists())

    def test_parent_deletes_temp_copy_when_the_worker_finishes(self):
        """id: ADR-0005"""
        import tempfile

        temp = Path(tempfile.mkdtemp(prefix="reelbox-whisper-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(temp, ignore_errors=True))
        (temp / "model.bin").write_bytes(b"weights")
        media = self.root / "clip.mp4"
        media.write_bytes(b"video")
        during = {}

        class Watching(ProcLines):
            def readline(self):
                line = ProcLines.readline(self)
                if line.startswith("OK"):
                    during["exists"] = temp.exists()
                return line

        def start(_name):
            return Watching([f"TEMP\t{temp}\n", "READY\n", "OK\n"], None)

        status = self.mod.drive_transcription(
            [media],
            ["small"],
            start,
            io.StringIO(),
            io.StringIO(),
        )
        self.assertEqual(status, 0)
        self.assertTrue(during["exists"])
        self.assertFalse(temp.exists())

    def test_fallback_deletes_temp_copy_before_the_next_model(self):
        """id: ADR-0005"""
        import tempfile

        temp = Path(tempfile.mkdtemp(prefix="reelbox-whisper-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(temp, ignore_errors=True))
        (temp / "model.bin").write_bytes(b"weights")
        media = self.root / "clip.mp4"
        media.write_bytes(b"video")
        seen = {}

        def start(name):
            if name == "medium":
                return ProcLines([f"TEMP\t{temp}\n"], 137)
            seen["temp_gone"] = not temp.exists()
            return ProcLines(["READY\n", "OK\n"], None)

        err = io.StringIO()
        status = self.mod.drive_transcription(
            [media],
            ["medium", "base"],
            start,
            io.StringIO(),
            err,
        )
        self.assertEqual(status, 0)
        self.assertTrue(seen["temp_gone"])
        self.assertFalse(temp.exists())
        self.assertIn("using Whisper base", err.getvalue())

    def test_temp_cleanup_leaves_other_paths_alone(self):
        """id: ADR-0005"""
        kept = self.root / "reelbox-whisper-not-tmp"
        kept.mkdir()
        (kept / "model.bin").write_bytes(b"keep")
        media = self.root / "clip.mp4"
        media.write_bytes(b"video")

        def start(_name):
            return ProcLines([f"TEMP\t{kept}\n", "READY\n", "OK\n"], None)

        status = self.mod.drive_transcription(
            [media],
            ["tiny"],
            start,
            io.StringIO(),
            io.StringIO(),
        )
        self.assertEqual(status, 0)
        self.assertTrue((kept / "model.bin").is_file())

    def test_production_worker_is_a_child_process(self):
        """id: ADR-0005"""
        import subprocess

        seen = {}

        class FakePopen:
            def __init__(self, command, **kwargs):
                seen["command"] = list(command)
                seen["kwargs"] = kwargs

        original = subprocess.Popen
        subprocess.Popen = FakePopen
        try:
            self.mod._start_production_worker("small.en", self.root, False, "en")
            offline = seen["command"]
            self.mod._start_production_worker("tiny", self.root, True, None)
            online = seen["command"]
        finally:
            subprocess.Popen = original
        self.assertEqual(offline[offline.index("--model") + 1], "small.en")
        self.assertEqual(offline[offline.index("--language") + 1], "en")
        self.assertIn("--worker", offline)
        self.assertIn("--no-download", offline)
        self.assertEqual(online[online.index("--model") + 1], "tiny")
        self.assertNotIn("--no-download", online)
        self.assertNotIn("--language", online)
        self.assertTrue(seen["kwargs"]["text"])
        self.assertEqual(seen["kwargs"]["stdin"], subprocess.PIPE)
        self.assertEqual(seen["kwargs"]["stdout"], subprocess.PIPE)


class ProcLines:
    def __init__(self, lines, code_when_empty):
        self._lines = list(lines)
        self._code_when_empty = code_when_empty
        self.returncode = None
        self.stdin = io.StringIO()
        self.stdout = self

    def readline(self):
        if self._lines:
            return self._lines.pop(0)
        if self._code_when_empty is not None:
            self.returncode = self._code_when_empty
        return ""

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def kill(self):
        self.returncode = -9


if __name__ == "__main__":
    unittest.main()
