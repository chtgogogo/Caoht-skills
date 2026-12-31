"""Regression tests for project-acceptance. Only synthetic, disposable projects."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/profile_project.py'


class CoverageTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.parent = Path(sandbox.name)
        self.root = self.parent / '项目 with spaces'
        self.root.mkdir()

    def profile(self, *options, expected=0):
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), str(self.root),
                                 '--strict-coverage', *options], capture_output=True,
                                env={**os.environ, "PYTHONUTF8":"1"}, text=True, encoding="utf8")
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout)

    def test_empty_tree_is_unknown(self):
        self.assertTrue(self.profile(expected=3)['coverage']['insufficient'])

    def test_no_readable_candidates(self):
        (self.root / 'picture.png').write_bytes(b'\x89PNG\0')
        self.assertTrue(self.profile(expected=3)['coverage']['insufficient'])

    def test_no_reads_respects_framework_and_tool_limits(self):
        (self.root / 'package.json').write_text('{"dependencies":{"react":"1"}}', encoding="utf8")
        (self.root / 'pyproject.toml').write_text('[tool.ruff]', encoding="utf8")
        (self.root / 'requirements.txt').write_text('a==1', encoding="utf8")
        item = self.profile('--max-read-bytes', '0', expected=3)
        self.assertFalse(item['frameworks'])
        self.assertNotIn('pyproject.toml', item['tooling']['lint'])
        self.assertEqual(item['tooling']['requirements_locked'], '0/0')

    def test_compatible_or_wildcard_is_not_an_exact_pin(self):
        (self.root / 'requirements.txt').write_text(
            'a==1.2.0\nb~=2.0\nc==1.*\nd>=2 # e==0\n', encoding='utf8')
        self.assertEqual(self.profile()['tooling']['requirements_locked'], '1/4')

    def test_nonobject_manifest_does_not_crash(self):
        (self.root / 'package.json').write_text('[]', encoding='utf8')
        (self.root / 'app.py').write_text('pass', encoding='utf8')
        self.assertFalse(self.profile()['frameworks'])

    def test_negative_limit_is_rejected(self):
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), str(self.root),
                                 '--max-files', '-1'], capture_output=True)
        self.assertEqual(result.returncode, 2)

    def test_scoped_success(self):
        (self.root / 'app.py').write_text('a=0\n', encoding='utf8')
        item = self.profile()
        self.assertEqual(item['coverage']['language_scan']['scanned'], 1)
        self.assertFalse(item['coverage']['insufficient'])

    def test_zero_file_limit(self):
        (self.root / 'app.py').write_text('x=0\n', encoding='utf8')
        item = self.profile('--max-files','0',expected=3)
        self.assertEqual(item['coverage']['walk']['files_collected'],0)

    def test_omitted_file_is_counted(self):
        for f in ['b.py','a.py']:
            (self.root / f).write_text('a=0\n', encoding='utf8')
        item = self.profile('--max-files','1',expected=3)
        self.assertEqual(item['coverage']['walk']['files_excluded_by_file_cap'],1)

    @unittest.skipUnless(shutil.which('git'), 'git required')
    def test_parent_repository_is_not_the_project(self):
        def git(*args):
            subprocess.run(['git', '-C', str(self.parent),*args],
                           capture_output=True, check=True)
        git('init','-q')
        git('-c','user.name=fixture','-c','user.email=fixture@example.invalid',
            'commit','--allow-empty','--no-gpg-sign','-q','-m','PARENT_ONLY')
        (self.parent / 'OUTSIDE_ONLY.md').touch()
        (self.root / 'app.py').write_text('a=0\n', encoding='utf8')
        data = self.profile()
        self.assertIsNone(data['git'])
        self.assertNotIn('PARENT_ONLY', json.dumps(data))
        self.assertNotIn('OUTSIDE_ONLY', json.dumps(data))
        self.root = self.parent
        own = self.profile()
        self.assertTrue(own['git']['is_repo'])

    def test_directory_link_does_not_count_outside_files(self):
        ext = self.parent / 'outside'
        ext.mkdir()
        (ext / 'sibling.py').write_text('a=1\n', encoding='utf8')
        link = self.root / 'shortcut'
        if os.name == 'nt':
            shell = shutil.which('pwsh') or shutil.which('powershell')
            if not shell:
                self.skipTest('PowerShell needed for junction test')
            subprocess.run([shell, '-NoProfile','-Command',
                            'New-Item -ItemType Junction -Path $env:TEST_LINK -Target $env:TEST_TARGET | Out-Null'],
                           env=dict(os.environ, TEST_LINK=str(link), TEST_TARGET=str(ext)), check=True)
            self.assertTrue(link.is_dir())
            self.addCleanup(os.rmdir, link)
        else:
            link.symlink_to(ext, target_is_directory=True)
        (self.root / 'app.py').write_text('a=0\n', encoding='utf8')
        data = self.profile(expected=3)
        self.assertIn('shortcut', data['coverage']['unchecked_dirs'])
        self.assertEqual(data['coverage']['language_scan']['scanned'], 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
