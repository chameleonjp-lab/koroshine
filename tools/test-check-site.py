"""Publication-byte regression tests using anonymous HTML and header fixtures."""
import contextlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('check_site', Path(__file__).with_name('check-site.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

QUEUE = 'const queue=1;\n'
HTML = b'\xef\xbb\xbf<!doctype html>\r\n<html><script id="score-queue">\r\nconst queue=1;\r\n</script><script>const demo=1;</script>\r\n</html>\r\n'
PNG = b'\x89PNG\r\n\x1a\n' + b'\0'*8 + (1200).to_bytes(4, 'big') + (630).to_bytes(4, 'big') + b'anonymous header fixture'

class StageIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.site = self.root / '_site'
        (self.root / 'assets').mkdir()
        (self.root / 'tools').mkdir()
        (self.root / 'tools/score-queue.cjs').write_text(QUEUE, encoding='utf-8')
        (self.root / 'index.html').write_bytes(HTML)
        (self.root / 'assets/social-preview.png').write_bytes(PNG)
        self.addCleanup(self.temp.cleanup)

    def stage(self):
        # All test output directories are fresh except the explicit preservation control.
        with patch.object(module, 'ROOT', self.root), patch.object(sys, 'argv', ['check-site.py', '--out', str(self.site)]), contextlib.redirect_stdout(io.StringIO()):
            module.main()

    def test_staged_html_and_preview_preserve_verified_bytes(self):
        source = self.root / 'index.html'
        source.chmod(0o640)
        os.utime(source, ns=(1700000000000000000, 1700000000000000000))
        self.stage()
        staged = self.site / 'index.html'
        self.assertEqual(staged.read_bytes(), HTML)
        self.assertEqual(staged.stat().st_mtime_ns, source.stat().st_mtime_ns)
        self.assertEqual(staged.stat().st_mode & 0o777, source.stat().st_mode & 0o777)
        self.assertEqual((self.site / 'assets/social-preview.png').read_bytes(), PNG)
        self.assertTrue((self.site / '.nojekyll').is_file())

    def test_lone_cr_and_unicode_preserve_raw_html_and_queue_contract(self):
        raw = '<html>\r<!-- café -->\r<script id="score-queue">\rconst queue=1;\r</script><script>const demo=1;</script>\r</html>'.encode('utf-8')
        (self.root / 'index.html').write_bytes(raw)
        self.stage()
        self.assertEqual((self.site / 'index.html').read_bytes(), raw)

    def test_queue_mismatch_stops_before_staging(self):
        (self.root / 'tools/score-queue.cjs').write_text('const queue=2;\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Embedded score queue differs'):
            self.stage()
        self.assertFalse(self.site.exists())

    def test_original_preview_verification_is_preserved(self):
        copy2 = shutil.copy2
        def corrupt_preview(source, dest):
            result = copy2(source, dest)
            if source.name == 'social-preview.png':
                dest.write_bytes(dest.read_bytes()[:-1] + b'x')
            return result
        with patch.object(module.shutil, 'copy2', side_effect=corrupt_preview):
            with self.assertRaisesRegex(ValueError, 'Staged preview bytes differ'):
                self.stage()
        self.assertFalse((self.site / '.nojekyll').exists())

    def test_invalid_utf8_stops_before_staging(self):
        (self.root / 'index.html').write_bytes(b'\xff')
        with self.assertRaises(UnicodeDecodeError):
            self.stage()
        self.assertFalse(self.site.exists())

    def test_source_changed_after_validation_is_rejected(self):
        copy2 = shutil.copy2
        def changed(source, dest):
            if source.name == 'index.html':
                source.write_bytes(source.read_bytes().replace(b'demo=1', b'demo=;'))
            return copy2(source, dest)
        with patch.object(module.shutil, 'copy2', side_effect=changed):
            with self.assertRaisesRegex(ValueError, 'Staged HTML differs from verified input'):
                self.stage()
        self.assertFalse((self.site / '.nojekyll').exists())

    def test_corrupt_staged_html_is_rejected(self):
        copy2 = shutil.copy2
        def corrupt(source, dest):
            result = copy2(source, dest)
            if source.name == 'index.html':
                dest.write_bytes(dest.read_bytes().replace(b'demo=1', b'demo=2'))
            return result
        with patch.object(module.shutil, 'copy2', side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, 'Staged HTML differs from verified input'):
                self.stage()
        self.assertFalse((self.site / '.nojekyll').exists())

    def test_newline_only_copy_change_is_not_accepted(self):
        copy2 = shutil.copy2
        def change_newline(source, dest):
            result = copy2(source, dest)
            if source.name == 'index.html':
                dest.write_bytes(dest.read_bytes().replace(b'\r\n', b'\n'))
            return result
        with patch.object(module.shutil, 'copy2', side_effect=change_newline):
            with self.assertRaisesRegex(ValueError, 'Staged HTML differs from verified input'):
                self.stage()
        self.assertFalse((self.site / '.nojekyll').exists())

    def test_staged_html_read_failure_prevents_marker(self):
        read_bytes = Path.read_bytes
        def fail_read(path):
            if path == self.site / 'index.html':
                raise OSError('synthetic staged HTML read failure')
            return read_bytes(path)
        with patch.object(Path, 'read_bytes', autospec=True, side_effect=fail_read):
            with self.assertRaisesRegex(OSError, 'synthetic staged HTML read failure'):
                self.stage()
        self.assertFalse((self.site / '.nojekyll').exists())

    def test_both_corruptions_preserve_existing_png_failure_priority(self):
        copy2 = shutil.copy2
        def corrupt(source, dest):
            result = copy2(source, dest)
            if source.name == 'index.html':
                dest.write_bytes(dest.read_bytes().replace(b'demo=1', b'demo=2'))
            if source.name == 'social-preview.png':
                dest.write_bytes(dest.read_bytes()[:-1] + b'x')
            return result
        with patch.object(module.shutil, 'copy2', side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, 'Staged preview bytes differ'):
                self.stage()
        self.assertFalse((self.site / '.nojekyll').exists())

    def test_existing_site_preserves_unrelated_output(self):
        self.site.mkdir()
        marker = self.site / 'anonymous-existing'
        marker.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'Existing _site preserved'):
            self.stage()
        self.assertEqual(marker.read_bytes(), b'keep')
        self.assertEqual(list(self.site.iterdir()), [marker])

if __name__ == '__main__':
    unittest.main()
