import importlib.util
import unittest
from pathlib import Path


def load_entrypoint():
    path = Path(__file__).resolve().parents[1] / 'server' / 'image' / 'entrypoint.py'
    spec = importlib.util.spec_from_file_location('reelbox_entrypoint', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EntrypointTests(unittest.TestCase):
    def test_rewrites_the_read_only_cookie_path(self):
        entry = load_entrypoint()
        argv = entry.rewrite_cookie_args([
            '--cookies', '/cookies/cookies.txt',
            '--no-update',
            'https://www.instagram.com/ada/saved/',
        ])
        self.assertEqual(argv, [
            '--cookies', '/tmp/cookies.txt',
            '--no-update',
            'https://www.instagram.com/ada/saved/',
        ])

    def test_leaves_other_cookie_paths_alone(self):
        entry = load_entrypoint()
        argv = entry.rewrite_cookie_args(['--cookies', '/elsewhere/cookies.txt', 'https://example.com/a'])
        self.assertEqual(argv, ['--cookies', '/elsewhere/cookies.txt', 'https://example.com/a'])

    def test_rewrites_the_equals_form(self):
        entry = load_entrypoint()
        argv = entry.rewrite_cookie_args(['--cookies=/cookies/cookies.txt'])
        self.assertEqual(argv, ['--cookies=/tmp/cookies.txt'])

    def test_stages_the_jar_only_when_the_command_reads_it(self):
        entry = load_entrypoint()
        self.assertTrue(entry.uses_cookie_mount(['--cookies', '/cookies/cookies.txt', '--no-update']))
        self.assertTrue(entry.uses_cookie_mount(['--cookies=/cookies/cookies.txt']))
        self.assertFalse(entry.uses_cookie_mount(['--no-update', 'https://example.com/a']))
        self.assertFalse(entry.uses_cookie_mount(['--cookies', '/elsewhere/cookies.txt']))


if __name__ == '__main__':
    unittest.main()
