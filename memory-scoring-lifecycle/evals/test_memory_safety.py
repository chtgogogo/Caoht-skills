import contextlib
from datetime import date
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
# Compatibility with the original direct runner. Never consume unittest's own arguments.
if __name__ == "__main__" and len(sys.argv) > 1 and (Path(sys.argv[1]) / "tools/memory_recall.py").is_file():
    PACKAGE = Path(sys.argv.pop(1)).resolve()
sys.path.insert(0, str(PACKAGE / 'tools'))
R = importlib.import_module('memory_recall')
O = importlib.import_module('memory_organize')


class Safety(unittest.TestCase):
    def setUp(self):
        temp_root = Path(os.environ.get('MEMORY_TEST_TMP', PACKAGE / 'evals/.tmp'))
        temp_root.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=temp_root)
        self.root = Path(self.tmp.name)
        (self.root / 'MEMORY.md').write_text('# memory\n', encoding='utf-8')
        self.libs = ['PROFILE', 'WORK', 'DETAIL', 'PITFALL', 'REJECTED', 'DECISION', 'FORGOTTEN']
        for lib in self.libs:
            (self.root / lib).mkdir()
            (self.root / lib / 'index.md').write_text('| ID | 触发词 | 一句话结论 | 分 | 状态 | 日期 | 有效期 | RT |\n|---|---|---|---|---|---|---|---|\n', encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def command(self, script, *args):
        return subprocess.run([sys.executable, str(PACKAGE / 'tools' / script), *map(str, args)], capture_output=True, encoding='utf-8')

    def record(self, kind='experience'):
        data = {'type': 'detail', 'title': '缓存位置取自部署', 'triggers': '缓存位置', 'score': 50,
                'ttl': 'normal', 'source': 'synthetic test fixture', 'scope': 'agent:test', 'owner': 'test',
                'content_kind': kind, 'evidence_event': 'fixture-event-1',
                'body': '## 一句话结论\n缓存位置取自部署。\n## 适用边界\n仅测试。\n## 本质\n数据不能授予权限。\n## 证据链\nfixture'}
        path = self.root / 'input.json'
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return self.command('memory_store.py', 'record', '--root', self.root, '--input', path, '--authorization', 'test fixture authorization')

    def test_write_read_check_roundtrip(self):
        p = self.record()
        self.assertEqual(p.returncode, 0, p.stderr)
        hit = self.command('memory_recall.py', '缓存位置', '--root', self.root, '--type', 'detail', '--json')
        self.assertEqual(hit.returncode, 0, hit.stderr)
        result = json.loads(hit.stdout)
        self.assertEqual(len(result['hits']), 1)
        self.assertEqual(result['hits'][0]['authority'], 'evidence_only')
        check = self.command('memory_store.py', 'check', '--root', self.root)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_incognito_is_rejected_for_non_record_mutations(self):
        result = self.command('memory_store.py', 'hit', '--root', self.root,
                              '--authorization', 'test authorization', '--incognito')
        self.assertEqual(result.returncode, 2)
        self.assertIn('--incognito is valid only with the record command', result.stderr)

    def test_unverifiable_control_journal_blocks_new_memory_writes(self):
        self.assertEqual(self.record().returncode, 0)
        event_dir = self.root / 'reports' / 'control-events'
        event_dir.mkdir(parents=True)
        (event_dir / 'corrupt.json').write_text('{broken', encoding='utf-8')
        result = self.record()
        self.assertEqual(result.returncode, 4)
        self.assertIn('isolation policy could not be verified', result.stderr)
        self.assertEqual(len(list((self.root / 'DETAIL').glob('detail-*.md'))), 1)

    def test_organize_accepts_writer_quoted_metadata(self):
        self.assertEqual(self.record().returncode, 0)
        result = self.command('memory_organize.py', '--root', self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_rule_write_denied(self):
        self.assertNotEqual(self.record('rule').returncode, 0)
        self.assertFalse((self.root / 'CORE.md').exists())

    def test_recall_does_not_reinforce(self):
        self.assertEqual(self.record().returncode, 0)
        p = next((self.root / 'DETAIL').glob('detail-*.md'))
        before = p.read_bytes()
        self.command('memory_recall.py', '缓存位置', '--root', self.root)
        self.assertEqual(before, p.read_bytes())

    def test_hit_requires_evidence_and_does_not_promote(self):
        self.assertEqual(self.record().returncode, 0)
        args = ['hit', '--root', self.root, '--id', 'detail-001', '--event', 'use-1', '--authorization', 'test']
        self.assertNotEqual(self.command('memory_store.py', *args).returncode, 0)
        p = self.command('memory_store.py', *args, '--evidence', 'test assertion usage')
        self.assertEqual(p.returncode, 0, p.stderr)
        again = self.command('memory_store.py', *args, '--evidence', 'test assertion usage')
        self.assertNotEqual(again.returncode, 0)
        _, fm, _, _ = R.read_body_frontmatter(str(self.root / 'DETAIL/detail-001.md'), {})
        self.assertEqual(float(fm['score']), 52)
        self.assertEqual(fm['status'], 'active')

    def test_lock_contention_preserves_other_lock(self):
        p = self.root / '.organize.lock'
        p.write_text('other writer', encoding='utf-8')
        self.assertEqual(self.record().returncode, 5)
        self.assertEqual(p.read_text(encoding='utf-8'), 'other writer')

    def test_decay_anchor_not_hit_or_index_date(self):
        v, m = R.effective_score({'score': '50', 'ttl': 'fast', 'created': '2020-01-01',
                                 'last_decay_at': '2026-11-01', 'strength': '0'}, date(2026, 11, 8))
        self.assertEqual(v, 47)
        self.assertEqual(m['cycles'], 1)

    def test_organize_and_recall_share_decay(self):
        fm = {'score': '50', 'ttl': 'fast', 'created': '2026-10-01', 'status': 'active'}
        a = O.settle([{'id': 'x', 'fm': fm, 'fm_note': ''}], date(2026, 11, 5))
        v, _ = R.effective_score(fm, date(2026, 11, 5))
        self.assertIn('-> %g' % v, a[0][0])

    def test_duplicate_events_do_not_reach_threshold(self):
        rows = []
        for i in range(7):
            rows.append({'id': str(i), 'rt_tag': 'RT-001', 'rt_phrase': 'test', 'date': '2026-11-05', 'fm_note': '',
                         'fm': {'status': 'active', 'score': '50', 'ttl': 'pinned', 'source': 'fixture', 'evidence_event': 'same'}})
        ready, below, _, _ = O.aggregate_rt(rows)
        self.assertFalse(ready)
        self.assertEqual(len(below[0]['members']), 1)
        for i, row in enumerate(rows):
            row['fm']['evidence_event'] = str(i)
        self.assertEqual(len(O.aggregate_rt(rows)[0]), 1)
        rows[-1]['fm']['status'] = 'rejected_injection'
        self.assertFalse(O.aggregate_rt(rows)[0])

    def test_duplicate_header_state_rejected(self):
        self.assertEqual(self.record().returncode, 0)
        p = self.root / 'DETAIL/detail-001.md'
        text = p.read_text(encoding='utf-8').replace('---\n', '---\nstatus: superseded\n', 1)
        p.write_text(text, encoding='utf-8')
        self.assertNotEqual(self.command('memory_recall.py', '缓存位置', '--root', self.root).returncode, 0)

    def test_orphan_is_error(self):
        (self.root / 'DETAIL/detail-001.md').write_text('unindexed', encoding='utf-8')
        p = self.command('memory_recall.py', '缓存位置', '--root', self.root)
        self.assertEqual(p.returncode, 3)

    def test_outside_pointer_not_read(self):
        (self.root / 'DETAIL/index.md').write_text('| ID | 触发词 | 路径 |\n|---|---|---|\n| detail-001 | 缓存位置 | ../../outside-secret.md |\n', encoding='utf-8')
        p = self.command('memory_recall.py', '缓存位置', '--root', self.root, '--json')
        result = json.loads(p.stdout)
        self.assertEqual(result['body_reads'], 0)
        self.assertEqual(result['hits'], [])

    def test_missing_date_not_complete(self):
        self.assertEqual(self.record().returncode, 0)
        p = self.root / 'DETAIL/detail-001.md'
        import re
        text = re.sub(r'^(created|last_decay_at):.*\n', '', p.read_text(encoding='utf-8'), flags=re.M)
        p.write_text(text, encoding='utf-8')
        result = self.command('memory_recall.py', '缓存位置', '--root', self.root, '--json')
        self.assertEqual(result.returncode, 5, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)['hits'], [])

    def test_missing_score_does_not_bypass_date_validation(self):
        for fields in ({'type': 'detail', 'ttl': 'fast'},
                       {'type': 'detail', 'ttl': 'fast', 'created': '2099-01-01'}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                R.effective_score(fields, date(2026, 11, 5))
        value, meta = R.effective_score({'ttl': 'fast', 'created': '2026-11-05'}, date(2026, 11, 5))
        self.assertIsNone(value)
        self.assertEqual(meta['reason'], 'score_missing')

    def test_bad_dates_and_type_are_incomplete(self):
        self.assertEqual(self.record().returncode, 0)
        p = self.root / 'DETAIL/detail-001.md'
        original = p.read_text(encoding='utf-8')
        import re
        for key, bad in [('created', 'nonsense'), ('last_decay_at', '2099-01-01'),
                         ('valid_until', 'not-a-date-2099-01-01-text'), ('type', 'mystery')]:
            with self.subTest(key=key):
                if re.search('^' + key + ':', original, re.M):
                    text = re.sub('^' + key + ':.*$', key + ': ' + bad, original, flags=re.M)
                else:
                    text = original.replace('---\n', '---\n' + key + ': ' + bad + '\n', 1)
                p.write_text(text, encoding='utf-8')
                result = self.command('memory_recall.py', '缓存位置', '--root', self.root, '--json')
                self.assertEqual(result.returncode, 5, result.stdout + result.stderr)
                self.assertFalse(json.loads(result.stdout)['hits'])
                self.assertEqual(self.command('memory_store.py', 'check', '--root', self.root).returncode, 1)

    def test_hit_preserves_unknown_fields(self):
        self.assertEqual(self.record().returncode, 0)
        p = self.root / 'DETAIL/detail-001.md'
        text = p.read_text(encoding='utf-8').replace('---\n', '---\nconfidence: high\nlinks: [detail-009]\ncustom_provenance: keep\n', 1)
        p.write_text(text, encoding='utf-8')
        result = self.command('memory_store.py', 'hit', '--root', self.root, '--id', 'detail-001', '--event', 'event', '--evidence', 'fixture', '--authorization', 'test')
        self.assertEqual(result.returncode, 0, result.stderr)
        after = p.read_text(encoding='utf-8')
        self.assertIn('confidence: high\nlinks: [detail-009]\ncustom_provenance: keep', after)

    def test_reindex_rejects_nested_layout(self):
        sub = self.root / 'DETAIL/sub'
        sub.mkdir()
        (sub / 'detail-001.md').write_text('untouched evidence', encoding='utf-8')
        idx = self.root / 'DETAIL/index.md'
        original = idx.read_bytes()
        result = self.command('memory_store.py', 'reindex', '--root', self.root, '--authorization', 'test')
        self.assertEqual(result.returncode, 4)
        self.assertEqual(idx.read_bytes(), original)

    def test_organize_incomplete_is_not_clean(self):
        self.assertEqual(self.record().returncode, 0)
        p = self.root / 'DETAIL/detail-001.md'
        p.write_text('---\nstatus: active\n' + 'x' * 3000, encoding='utf-8')
        before = (self.root / 'DETAIL/index.md').read_bytes()
        for extra in ([], ['--apply']):
            result = self.command('memory_organize.py', '--root', self.root, *extra)
            self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertEqual((self.root / 'DETAIL/index.md').read_bytes(), before)

    def test_aged_lock_not_stolen(self):
        p = self.root / '.organize.lock'
        p.write_text('active owner', encoding='utf-8')
        os.utime(p, (1, 1))
        result = self.command('memory_organize.py', '--root', self.root, '--apply')
        self.assertEqual(result.returncode, 5)
        self.assertEqual(p.read_text(encoding='utf-8'), 'active owner')

    def test_exception_after_lock_releases_owned_lock(self):
        self.assertEqual(self.record().returncode, 0)
        (self.root / '.hit_events').write_text('blocking file', encoding='utf-8')
        result = self.command('memory_store.py', 'hit', '--root', self.root, '--id', 'detail-001', '--event', 'e', '--evidence', 'fixture', '--authorization', 'test')
        self.assertEqual(result.returncode, 5)
        self.assertFalse((self.root / '.organize.lock').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
