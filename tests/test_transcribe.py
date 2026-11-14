import importlib.util
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace


def load_transcribe():
    path = Path(__file__).resolve().parents[1] / 'server' / 'image' / 'transcribe.py'
    spec = importlib.util.spec_from_file_location('reelbox_transcribe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FormatTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()

    def test_timestamp(self):
        self.assertEqual(self.mod.format_timestamp(0), '00:00:00.000')
        self.assertEqual(self.mod.format_timestamp(1.5), '00:00:01.500')
        self.assertEqual(self.mod.format_timestamp(3661.25), '01:01:01.250')
        self.assertEqual(self.mod.format_timestamp(-2), '00:00:00.000')

    def test_txt_is_the_spoken_words(self):
        text = self.mod.format_txt([
            {'start': 0, 'end': 1.2, 'text': '  Hello  there '},
            SimpleNamespace(start=1.2, end=2, text='from the reel'),
            {'start': 2, 'end': 3, 'text': '   '},
        ])
        self.assertEqual(text, 'Hello there\nfrom the reel\n')

    def test_vtt_has_timings_and_escapes_text(self):
        vtt = self.mod.format_vtt([
            {'start': 0, 'end': 1.25, 'text': 'Tom & Jerry <3>'},
        ])
        self.assertTrue(vtt.startswith('WEBVTT\n'))
        self.assertIn('00:00:00.000 --> 00:00:01.250\n', vtt)
        self.assertIn('Tom &amp; Jerry &lt;3&gt;\n', vtt)
        self.assertNotIn('<3>', vtt)

    def test_empty_speech_still_has_a_vtt_header(self):
        self.assertEqual(self.mod.format_txt([]), '')
        self.assertEqual(self.mod.format_vtt([{'start': 0, 'end': 1, 'text': '  '}]), 'WEBVTT\n')

    def test_zero_length_cue_is_at_least_one_millisecond(self):
        vtt = self.mod.format_vtt([{'start': 1, 'end': 1, 'text': 'hi'}])
        self.assertIn('00:00:01.000 --> 00:00:01.001', vtt)

    def test_transcript_sits_beside_the_media_file(self):
        txt, vtt = self.mod.transcript_paths(Path('/downloads/saved reels/clip.MP4'))
        self.assertEqual(txt, Path('/downloads/saved reels/clip.txt'))
        self.assertEqual(vtt, Path('/downloads/saved reels/clip.vtt'))


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()
        import tempfile
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.root))

    def test_directory_keeps_video_and_audio_and_skips_photos(self):
        folder = self.root / 'saved reels'
        folder.mkdir()
        (folder / 'clip.mp4').write_bytes(b'video')
        (folder / 'song.m4a').write_bytes(b'audio')
        (folder / 'cover.jpg').write_bytes(b'photo')
        (folder / 'clip.info.json').write_text('{}', encoding='utf-8')
        nested = folder / 'more'
        nested.mkdir()
        (nested / 'other.webm').write_bytes(b'video')
        found = self.mod.collect_media([folder, nested / 'other.webm'])
        self.assertEqual(
            [path.name for path in found],
            ['clip.mp4', 'other.webm', 'song.m4a'],
        )

    def test_explicit_photo_is_rejected(self):
        photo = self.root / 'still.png'
        photo.write_bytes(b'photo')
        with self.assertRaises(self.mod.UserError) as caught:
            self.mod.collect_media([photo])
        self.assertIn('audio track', str(caught.exception))

    def test_missing_file_is_rejected(self):
        with self.assertRaises(self.mod.UserError):
            self.mod.collect_media([self.root / 'missing.mp4'])


class ModelGuardTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()
        import tempfile
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.root))

    def test_import_does_not_load_faster_whisper(self):
        self.assertNotIn('faster_whisper', sys.modules)

    def test_missing_weights_do_not_call_the_loader(self):
        def factory(*_args, **_kwargs):
            raise AssertionError('weights should not be downloaded')

        with self.assertRaises(self.mod.ModelNotAvailable):
            self.mod.load_model('base', self.root, allow_download=False, factory=factory)

    def test_cached_weights_load_on_cpu_without_download(self):
        cache = (
            self.root / 'models--Systran--faster-whisper-base'
            / 'snapshots' / 'abc123'
        )
        cache.mkdir(parents=True)
        (cache / 'model.bin').write_bytes(b'not-a-real-model')
        calls = []

        def factory(*args, **kwargs):
            calls.append((args, kwargs))
            return 'loaded'

        loaded = self.mod.load_model('base', self.root, allow_download=False, factory=factory)
        self.assertEqual(loaded, 'loaded')
        self.assertEqual(calls[0][0], ('base',))
        self.assertEqual(calls[0][1]['device'], 'cpu')
        self.assertEqual(calls[0][1]['compute_type'], 'int8')
        self.assertTrue(calls[0][1]['local_files_only'])
        self.assertEqual(calls[0][1]['download_root'], str(self.root))
        self.assertNotIn('cuda', calls[0][1].values())

    def test_local_model_directory_is_used_as_is(self):
        local = self.root / 'converted'
        local.mkdir()
        (local / 'model.bin').write_bytes(b'x')
        calls = []

        def factory(*args, **kwargs):
            calls.append((args, kwargs))
            return 'loaded'

        self.mod.load_model(str(local), self.root / 'empty', allow_download=False, factory=factory)
        self.assertEqual(calls[0][0], (str(local),))
        self.assertEqual(calls[0][1]['device'], 'cpu')
        self.assertTrue(calls[0][1]['local_files_only'])
        self.assertNotIn('download_root', calls[0][1])

    def test_cached_weights_stay_local_even_if_download_is_allowed(self):
        cache = (
            self.root / 'models--Systran--faster-whisper-small'
            / 'snapshots' / 'abc123'
        )
        cache.mkdir(parents=True)
        (cache / 'model.bin').write_bytes(b'not-a-real-model')
        calls = []

        def factory(*args, **kwargs):
            calls.append((args, kwargs))
            return 'loaded'

        self.mod.load_model('small', self.root, allow_download=True, factory=factory)
        self.assertTrue(calls[0][1]['local_files_only'])
        self.assertEqual(calls[0][1]['device'], 'cpu')

    def test_medium_download_names_the_multilingual_repo(self):
        spec = self.mod.download_spec('medium', self.root)
        self.assertEqual(spec['repo_id'], 'Systran/faster-whisper-medium')
        self.assertNotIn('medium.en', spec['repo_id'])
        self.assertIn('model.bin', spec['allow_patterns'])

    def test_download_prints_the_cache_without_touching_the_network(self):
        import contextlib
        import os
        calls = []

        def fake_snapshot(**kwargs):
            calls.append(kwargs)
            cache = (
                self.root / 'models--Systran--faster-whisper-medium'
                / 'snapshots' / 'rev'
            )
            cache.mkdir(parents=True)
            (cache / 'model.bin').write_bytes(b'x')

        previous = os.environ.get('REELBOX_WHISPER_CACHE_DISPLAY')
        os.environ['REELBOX_WHISPER_CACHE_DISPLAY'] = '/Users/ada/reelbox/.cache/whisper'
        buf = io.StringIO()
        try:
            with contextlib.redirect_stderr(buf):
                self.mod.download_weights('medium', self.root, snapshot_download=fake_snapshot)
        finally:
            if previous is None:
                os.environ.pop('REELBOX_WHISPER_CACHE_DISPLAY', None)
            else:
                os.environ['REELBOX_WHISPER_CACHE_DISPLAY'] = previous
        self.assertIn('downloading Whisper medium into /Users/ada/reelbox/.cache/whisper', buf.getvalue())
        self.assertEqual(calls[0]['repo_id'], 'Systran/faster-whisper-medium')
        self.assertTrue(self.mod.weights_present('medium', self.root))

    def test_download_runs_before_the_model_is_constructed(self):
        order = []

        def download(name, directory):
            order.append('download')
            self.assertEqual(name, 'medium')
            cache = (
                Path(directory) / 'models--Systran--faster-whisper-medium'
                / 'snapshots' / 'rev'
            )
            cache.mkdir(parents=True)
            (cache / 'model.bin').write_bytes(b'x')

        def factory(*args, **kwargs):
            order.append('factory')
            self.assertEqual(args, ('medium',))
            self.assertEqual(kwargs['device'], 'cpu')
            self.assertEqual(kwargs['compute_type'], 'int8')
            self.assertTrue(kwargs['local_files_only'])
            return 'loaded'

        loaded = self.mod.load_model(
            'medium', self.root, allow_download=True, factory=factory, download=download,
        )
        self.assertEqual(order, ['download', 'factory'])
        self.assertEqual(loaded, 'loaded')

    def test_download_is_allowed_only_when_requested(self):
        calls = []

        def factory(*args, **kwargs):
            calls.append((args, kwargs))
            return 'loaded'

        self.mod.load_model('small', self.root, allow_download=True, factory=factory)
        self.assertEqual(calls[0][0], ('small',))
        self.assertFalse(calls[0][1]['local_files_only'])
        self.assertEqual(calls[0][1]['device'], 'cpu')

    def test_unknown_model_name_is_rejected_before_download(self):
        def factory(*_args, **_kwargs):
            raise AssertionError('unknown model should not be loaded')

        with self.assertRaises(self.mod.UserError):
            self.mod.load_model('../weights', self.root, allow_download=True, factory=factory)

    def test_allow_download_env(self):
        import os
        key = 'REELBOX_WHISPER_ALLOW_DOWNLOAD'
        previous = os.environ.get(key)
        try:
            os.environ.pop(key, None)
            self.assertTrue(self.mod.allow_download_from_env())
            os.environ[key] = '0'
            self.assertFalse(self.mod.allow_download_from_env())
            os.environ[key] = 'yes'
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
        self.addCleanup(lambda: __import__('shutil').rmtree(self.root))
        self.media = self.root / 'saved reels' / 'clip.mp4'
        self.media.parent.mkdir()
        self.media.write_bytes(b'video')

    def _factory(self, segments=None, fail=False):
        parent = self

        class FakeModel:
            calls = 0

            def transcribe(self, path, **kwargs):
                FakeModel.calls += 1
                parent.assertTrue(kwargs.get('vad_filter'))
                parent.assertNotIn('initial_prompt', kwargs)
                parent.assertNotIn('hotwords', kwargs)
                parent.assertEqual(Path(path), parent.media)
                if fail:
                    raise RuntimeError('decode failed')
                produced = segments
                if produced is None:
                    produced = [SimpleNamespace(start=0.0, end=1.25, text=' hello there')]
                return produced, None

        def factory(*_args, **_kwargs):
            factory.calls += 1
            return FakeModel()

        factory.calls = 0
        factory.model = FakeModel
        return factory

    def test_writes_txt_and_vtt_beside_the_video(self):
        factory = self._factory()
        out = io.StringIO()
        status = self.mod.run(
            [self.media],
            model_name='base',
            model_dir=self.root / 'models',
            allow_download=True,
            force=False,
            language='en',
            factory=factory,
            stdout=out,
        )
        self.assertEqual(status, 0)
        self.assertEqual(factory.calls, 1)
        txt = self.media.with_suffix('.txt')
        vtt = self.media.with_suffix('.vtt')
        self.assertEqual(txt.read_text(encoding='utf-8'), 'hello there\n')
        self.assertIn('hello there', vtt.read_text(encoding='utf-8'))
        self.assertIn(str(txt), out.getvalue())
        self.assertFalse(txt.with_name(txt.name + '.partial').exists())

    def test_existing_transcript_skips_the_model(self):
        txt = self.media.with_suffix('.txt')
        txt.write_text('already there\n', encoding='utf-8')

        def factory(*_args, **_kwargs):
            raise AssertionError('model should not load when the transcript exists')

        out = io.StringIO()
        status = self.mod.run(
            [self.media.parent],
            model_name='base',
            model_dir=self.root / 'models',
            allow_download=False,
            force=False,
            language=None,
            factory=factory,
            stdout=out,
        )
        self.assertEqual(status, 0)
        self.assertIn('transcript exists', out.getvalue())
        self.assertIn('Pass --force', out.getvalue())
        self.assertEqual(txt.read_text(encoding='utf-8'), 'already there\n')

    def test_force_rewrites_an_existing_transcript(self):
        txt = self.media.with_suffix('.txt')
        txt.write_text('old\n', encoding='utf-8')
        out = io.StringIO()
        seen = {}

        class FakeModel:
            def transcribe(self, path, **kwargs):
                seen['while_transcribing'] = out.getvalue()
                seen['kwargs'] = kwargs
                seen['path'] = path
                return [SimpleNamespace(start=0.0, end=1.25, text=' hello there')], None

        def factory(*_args, **_kwargs):
            seen['before_load'] = out.getvalue()
            return FakeModel()

        status = self.mod.run(
            [self.media],
            model_name='medium',
            model_dir=self.root / 'models',
            allow_download=True,
            force=True,
            language=None,
            factory=factory,
            stdout=out,
        )
        self.assertEqual(status, 0)
        self.assertIn(
            're-transcribing 1 file(s) with Whisper medium',
            seen['before_load'],
        )
        self.assertIn(str(self.media), seen['before_load'])
        self.assertIn('re-transcribing 1 file(s) with Whisper medium', seen['while_transcribing'])
        self.assertTrue(seen['kwargs'].get('vad_filter'))
        self.assertNotIn('initial_prompt', seen['kwargs'])
        self.assertEqual(Path(seen['path']), self.media)
        self.assertEqual(txt.read_text(encoding='utf-8'), 'hello there\n')

    def test_a_failure_is_reported_and_the_command_continues(self):
        other = self.media.with_name('other.mp4')
        other.write_bytes(b'video')
        calls = {'n': 0}

        class FakeModel:
            def transcribe(self, path, **_kwargs):
                calls['n'] += 1
                if Path(path).name == 'clip.mp4':
                    raise RuntimeError('decode failed')
                return [SimpleNamespace(start=0, end=1, text='second file')], None

        err = io.StringIO()
        out = io.StringIO()
        status = self.mod.run(
            [self.media.parent],
            model_name='base',
            model_dir=self.root / 'models',
            allow_download=True,
            force=False,
            language=None,
            factory=lambda *_args, **_kwargs: FakeModel(),
            stdout=out,
            stderr=err,
        )
        self.assertEqual(status, 1)
        self.assertIn('decode failed', err.getvalue())
        self.assertEqual(other.with_suffix('.txt').read_text(encoding='utf-8'), 'second file\n')
        self.assertFalse(self.media.with_suffix('.txt').exists())

    def test_no_media_does_not_load_a_model(self):
        empty = self.root / 'empty'
        empty.mkdir()

        def factory(*_args, **_kwargs):
            raise AssertionError('nothing to transcribe')

        out = io.StringIO()
        status = self.mod.run(
            [empty],
            model_name='base',
            model_dir=self.root / 'models',
            allow_download=False,
            force=False,
            language=None,
            factory=factory,
            stdout=out,
        )
        self.assertEqual(status, 0)
        self.assertIn('No video or audio', out.getvalue())

    def test_skip_and_plan_list_print_downloads_relative_paths(self):
        import os
        folder = self.root / 'instagram' / 'ada' / 'saved videos'
        folder.mkdir(parents=True)
        kept = folder / 'someone - a very long filename.mp4'
        kept.write_bytes(b'video')
        kept.with_suffix('.txt').write_text('already\n', encoding='utf-8')
        pending = folder / 'other clip.mp4'
        pending.write_bytes(b'video')
        seen = {}

        class FakeModel:
            def transcribe(self, path, **_kwargs):
                seen['path'] = path
                return [SimpleNamespace(start=0, end=1, text=' words ')], None

        previous_root = self.mod.DOWNLOAD_ROOT
        previous = os.environ.get('REELBOX_DOWNLOADS_DISPLAY')
        self.mod.DOWNLOAD_ROOT = self.root
        os.environ['REELBOX_DOWNLOADS_DISPLAY'] = '/Users/ada/reelbox/downloads'
        out = io.StringIO()
        try:
            status = self.mod.run(
                [folder],
                model_name='base',
                model_dir=self.root / 'models',
                allow_download=True,
                force=False,
                language=None,
                factory=lambda *_args, **_kwargs: FakeModel(),
                stdout=out,
            )
        finally:
            self.mod.DOWNLOAD_ROOT = previous_root
            if previous is None:
                os.environ.pop('REELBOX_DOWNLOADS_DISPLAY', None)
            else:
                os.environ['REELBOX_DOWNLOADS_DISPLAY'] = previous
        text = out.getvalue()
        self.assertEqual(status, 0)
        self.assertIn(
            'skip downloads/instagram/ada/saved videos/someone - a very long filename.mp4 (transcript exists)',
            text,
        )
        self.assertIn('  downloads/instagram/ada/saved videos/other clip.mp4', text)
        self.assertIn('wrote downloads/instagram/ada/saved videos/other clip.txt', text)
        self.assertNotIn('/Users/ada', text)
        self.assertNotIn(str(self.root), text)
        self.assertEqual(Path(seen['path']), pending)
        self.assertEqual(kept.with_suffix('.txt').read_text(encoding='utf-8'), 'already\n')
        self.assertEqual(pending.with_suffix('.txt').read_text(encoding='utf-8'), 'words\n')


class CliTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()

    def test_default_model_is_multilingual_medium(self):
        import os
        key = 'REELBOX_WHISPER_MODEL'
        previous = os.environ.get(key)
        os.environ.pop(key, None)
        try:
            args = self.mod.parse_args([])
            self.assertEqual(args.model, 'medium')
            self.assertIsNone(args.language)
            self.assertEqual(
                self.mod.repo_id_for('medium'),
                'Systran/faster-whisper-medium',
            )
            self.assertNotEqual(
                self.mod.repo_id_for('medium'),
                self.mod.repo_id_for('medium.en'),
            )
            os.environ[key] = 'small'
            self.assertEqual(self.mod.parse_args([]).model, 'small')
        finally:
            if previous is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = previous

    def test_auto_language_sends_no_vocabulary(self):
        seen = {}

        class FakeModel:
            def transcribe(self, path, **kwargs):
                seen['path'] = path
                seen['kwargs'] = kwargs
                return [], None

        media = Path('/tmp/clip.mp4')
        self.mod.transcribe_file(media, FakeModel(), language=None)
        self.assertEqual(seen['kwargs'], {'vad_filter': True})
        self.assertNotIn('initial_prompt', seen['kwargs'])
        self.assertNotIn('hotwords', seen['kwargs'])

    def test_parse_options(self):
        args = self.mod.parse_args([
            '--model', 'small',
            '--language', 'en',
            '--force',
            '--no-download',
            '/downloads/clip.mp4',
        ])
        self.assertEqual(args.model, 'small')
        self.assertEqual(args.language, 'en')
        self.assertTrue(args.force)
        self.assertTrue(args.no_download)
        self.assertEqual(args.paths, ['/downloads/clip.mp4'])

    def test_language_must_be_letters(self):
        with self.assertRaises(self.mod.UserError):
            self.mod.validate_language('en-US')

    def test_shown_path_is_relative_to_downloads(self):
        import os
        import tempfile
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(root))
        media = root / 'instagram' / 'clip.mp4'
        media.parent.mkdir()
        media.write_bytes(b'x')
        previous_root = self.mod.DOWNLOAD_ROOT
        previous = os.environ.get('REELBOX_DOWNLOADS_DISPLAY')
        self.mod.DOWNLOAD_ROOT = root
        os.environ['REELBOX_DOWNLOADS_DISPLAY'] = '/Users/ada/reelbox/downloads'
        try:
            self.assertEqual(self.mod.shown_path(media), 'downloads/instagram/clip.mp4')
            self.assertNotIn('/Users/ada', self.mod.shown_path(media))
            host = Path('/Users/ada/reelbox/downloads/youtube/watch-later/videos/clip.mp4')
            self.mod.DOWNLOAD_ROOT = Path('/downloads')
            self.assertEqual(
                self.mod.shown_path(host),
                'downloads/youtube/watch-later/videos/clip.mp4',
            )
            self.assertEqual(self.mod.shown_path(Path('/tmp/elsewhere.mp4')), '/tmp/elsewhere.mp4')
        finally:
            self.mod.DOWNLOAD_ROOT = previous_root
            if previous is None:
                os.environ.pop('REELBOX_DOWNLOADS_DISPLAY', None)
            else:
                os.environ['REELBOX_DOWNLOADS_DISPLAY'] = previous


class MemoryAndWorkerTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_transcribe()
        import tempfile
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.root))

    def test_medium_is_skipped_when_it_would_be_killed(self):
        chain, note = self.mod.fallback_chain('medium', 1500 * 1024 ** 2)
        self.assertEqual(chain[0], 'base')
        self.assertIn('base', chain)
        self.assertIn('killed', note)
        self.assertNotEqual(chain[0], 'medium')

    def test_medium_stays_when_memory_is_enough(self):
        chain, note = self.mod.fallback_chain('medium', 16 * 1024 ** 3)
        self.assertEqual(chain[0], 'medium')
        self.assertIsNone(note)
        self.assertIn('tiny', chain)

    def _huggingface_snapshot(self, model_name='medium'):
        repo = 'models--Systran--faster-whisper-' + model_name
        folder = self.root / repo
        blob = folder / 'blobs' / 'abc'
        blob.parent.mkdir(parents=True)
        blob.write_bytes(b'weights')
        snapshot = folder / 'snapshots' / 'rev'
        snapshot.mkdir(parents=True)
        (snapshot / 'model.bin').symlink_to(Path('../../blobs/abc'))
        (snapshot / 'tokenizer.json').write_text('{}', encoding='utf-8')
        return snapshot

    def test_existing_snapshot_is_reused_without_download(self):
        snapshot = self._huggingface_snapshot()

        def fake_snapshot(**_kwargs):
            raise AssertionError('a cached model must not be downloaded again')

        path = self.mod.prepare_model_dir(
            'medium', self.root, True, snapshot_download=fake_snapshot,
        )
        self.assertNotEqual(path, snapshot)
        self.assertNotIn(self.root, path.parents)
        self.assertFalse((path / 'model.bin').is_symlink())
        self.assertEqual((path / 'model.bin').read_bytes(), b'weights')
        self.assertTrue((snapshot / 'model.bin').is_symlink())
        self.assertFalse((self.root / 'ct2').exists())

    def test_regular_snapshot_is_the_cache_directory(self):
        snapshot = self.root / 'models--Systran--faster-whisper-base' / 'snapshots' / 'rev'
        snapshot.mkdir(parents=True)
        (snapshot / 'model.bin').write_bytes(b'weights')

        def fake_snapshot(**_kwargs):
            raise AssertionError('a cached model must not be downloaded again')

        path = self.mod.prepare_model_dir(
            'base', self.root, False, snapshot_download=fake_snapshot,
        )
        self.assertEqual(path, snapshot)
        self.assertFalse((path / 'model.bin').is_symlink())

    def test_symlink_snapshot_is_not_rewritten(self):
        snapshot = self._huggingface_snapshot('small')
        path = self.mod.readable_model_dir(snapshot)
        self.assertNotEqual(path, snapshot)
        self.assertNotIn(self.root, path.parents)
        self.assertFalse((path / 'model.bin').is_symlink())
        self.assertEqual((path / 'model.bin').read_bytes(), b'weights')
        self.assertEqual((path / 'tokenizer.json').read_text(encoding='utf-8'), '{}')
        self.assertTrue((snapshot / 'model.bin').is_symlink())

    def test_download_uses_the_hub_cache_and_not_a_second_directory(self):
        def fake_snapshot(*_args, **kwargs):
            self.assertNotIn('local_dir', kwargs)
            self.assertEqual(kwargs['cache_dir'], str(self.root))
            self.assertEqual(kwargs['repo_id'], 'Systran/faster-whisper-medium')
            self.assertFalse(kwargs['local_files_only'])
            repo = self.root / 'models--Systran--faster-whisper-medium'
            blob = repo / 'blobs' / 'abc'
            blob.parent.mkdir(parents=True)
            blob.write_bytes(b'weights')
            snapshot = repo / 'snapshots' / 'rev'
            snapshot.mkdir(parents=True)
            (snapshot / 'model.bin').symlink_to(Path('../../blobs/abc'))

        path = self.mod.prepare_model_dir(
            'medium', self.root, True, snapshot_download=fake_snapshot,
        )
        self.assertEqual((path / 'model.bin').read_bytes(), b'weights')
        self.assertFalse((self.root / 'ct2').exists())

    def test_missing_model_does_not_download_when_disabled(self):
        def fake_snapshot(**_kwargs):
            raise AssertionError('download is disabled')

        with self.assertRaises(self.mod.ModelNotAvailable):
            self.mod.prepare_model_dir(
                'medium', self.root, False, snapshot_download=fake_snapshot,
            )

    def test_killed_model_load_still_transcribes_with_the_next_model(self):
        media = self.root / 'clip.mp4'
        media.write_bytes(b'video')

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
                return ''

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
            if name == 'medium':
                return Proc([], 137)
            return Proc(['READY\n', 'OK\n'])

        out = io.StringIO()
        err = io.StringIO()
        status = self.mod.drive_transcription(
            [media], ['medium', 'base'], start, out, err,
        )
        self.assertEqual(status, 0)
        self.assertEqual(started, ['medium', 'base'])
        self.assertIn(f'wrote {media.with_suffix(".txt")}', out.getvalue())
        self.assertIn('using Whisper base', err.getvalue())

    def test_a_crash_on_one_file_continues_with_the_next(self):
        first = self.root / 'a.mp4'
        second = self.root / 'b.mp4'
        first.write_bytes(b'a')
        second.write_bytes(b'b')
        procs = [
            ProcLines(['READY\n', 'OK\n'], 139),
            ProcLines(['READY\n', 'OK\n'], None),
        ]

        def start(_name):
            return procs.pop(0)

        out = io.StringIO()
        err = io.StringIO()
        status = self.mod.drive_transcription(
            [first, second], ['small'], start, out, err,
        )
        self.assertEqual(status, 0)
        self.assertIn(str(first.with_suffix('.txt')), out.getvalue())
        self.assertIn(str(second.with_suffix('.txt')), out.getvalue())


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
        return ''

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def kill(self):
        self.returncode = -9


if __name__ == '__main__':
    unittest.main()
