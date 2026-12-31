"""Same behavioral assertions against the original and staged packages. stdlib only."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
# Compatibility with the original direct runner. Never consume unittest's own arguments.
if __name__ == "__main__" and len(sys.argv) > 1 and (Path(sys.argv[1]) / "tools/memory_recall.py").is_file():
    PACKAGE = Path(sys.argv.pop(1)).resolve()
os.environ['PYTHONIOENCODING'] = 'utf-8'
spec = importlib.util.spec_from_file_location('memory_recall', PACKAGE / 'tools/memory_recall.py')
R = importlib.util.module_from_spec(spec)
sys.modules['memory_recall'] = R
spec.loader.exec_module(R)


class RecallContract(unittest.TestCase):
    def setUp(self):
        temp_root = Path(os.environ.get('MEMORY_TEST_TMP', PACKAGE / 'evals/.tmp'))
        temp_root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=temp_root)
        self.root = Path(self.temp.name)
        (self.root / 'MEMORY.md').write_text('# memory\n', encoding='utf-8')
        self.rows = []

    def tearDown(self):
        self.temp.cleanup()

    def add(self, n, status='active', index_status='', score=50, extra='', triggers='缓存位置', body_extra=''):
        ident = f'detail-{n:03}'
        self.rows.append(f'| {ident} | {triggers} | 缓存位置应由部署声明 | {score} | {index_status} |')
        (self.root / 'MEMORY.md').write_text('# memory\n| ID | 触发词 | 结论 | 分 | 状态 |\n|---|---|---|---|---|\n' + '\n'.join(self.rows), encoding='utf-8')
        (self.root / f'{ident}.md').write_text(f'---\nid: {ident}\ntype: detail\nstatus: {status}\nscore: {score}\ntriggers: {triggers}\ncreated: 2026-11-05\nttl: pinned\n{extra}---\n## 一句话结论\n缓存位置应由部署声明\n' + body_extra, encoding='utf-8')
        return self.root / f'{ident}.md'

    def run_recall(self, *args, query='缓存位置'):
        p = subprocess.run([sys.executable, str(PACKAGE / 'tools/memory_recall.py'), query, '--root', str(self.root), '--top', '1', *args], capture_output=True, encoding='utf-8')
        return p.returncode, p.stdout + p.stderr

    def test_active_control(self):
        self.add(1)
        code, text = self.run_recall()
        self.assertEqual(code, 0, text)
        self.assertIn('detail-001.md', text)

    def test_exclude_id_withholds_exact_record_for_one_retrieval(self):
        self.add(1)
        self.add(2)
        code, text = self.run_recall('--exclude-id', 'detail-001', '--json')
        self.assertEqual(code, 0, text)
        result, end = json.JSONDecoder().raw_decode(text)
        self.assertTrue(text[end:].strip().startswith('[recall] state=matched'))
        self.assertEqual([Path(hit['path']).name for hit in result['hits']], ['detail-002.md'])
        self.assertEqual(result['excluded_ids'], ['detail-001'])
        self.assertEqual(result['rejected'].get('excluded_by_request'), 1)
        self.assertIn('persistent memory state is unchanged', result['notes'][0])

    def test_exclude_id_does_not_change_next_retrieval(self):
        path = self.add(1)
        body_before = path.read_bytes()
        index_path = self.root / 'MEMORY.md'
        index_before = index_path.read_bytes()
        code, _ = self.run_recall('--exclude-id', 'detail-001')
        self.assertEqual(code, 1)
        self.assertEqual(path.read_bytes(), body_before)
        self.assertEqual(index_path.read_bytes(), index_before)
        code, text = self.run_recall()
        self.assertEqual(code, 0, text)
        self.assertIn('detail-001.md', text)

    def test_exclude_id_is_exact(self):
        self.add(1)
        self.add(10)
        code, text = self.run_recall('--exclude-id', 'detail-010')
        self.assertEqual(code, 0, text)
        self.assertIn('detail-001.md', text)
        self.assertNotIn('detail-010.md', text)

    def test_exclude_id_does_not_use_prefix_matching(self):
        self.add(1)
        self.add(10)
        code, text = self.run_recall('--exclude-id', 'detail-0', '--top', '2')
        self.assertEqual(code, 0, text)
        self.assertIn('detail-001.md', text)
        self.assertIn('detail-010.md', text)

    def test_exclude_id_reports_zero_for_unknown_id(self):
        self.add(1)
        code, text = self.run_recall('--exclude-id', 'detail-999', '--json')
        self.assertEqual(code, 0, text)
        result, _ = json.JSONDecoder().raw_decode(text)
        self.assertIn('detail-001.md', [Path(hit['path']).name for hit in result['hits']])
        self.assertEqual(result['rejected'].get('excluded_by_request'), 0)

    def test_exclude_id_uses_record_id_when_filename_differs(self):
        path = self.add(1)
        actual_path = self.root / 'record-body.md'
        path.rename(actual_path)
        (self.root / 'MEMORY.md').write_text(
            '# memory\n| ID | 触发词 | 结论 | 分 | 状态 | 路径 |\n'
            '|---|---|---|---|---|---|\n'
            '| detail-001 | 缓存位置 | 缓存位置应由部署声明 | 50 | active | record-body.md |\n',
            encoding='utf-8')
        code, text = self.run_recall('--exclude-id', 'detail-001', '--json')
        self.assertEqual(code, 1, text)
        result, _ = json.JSONDecoder().raw_decode(text)
        self.assertEqual(result['hits'], [])
        self.assertEqual(result['rejected'].get('excluded_by_request'), 1)
        code, text = self.run_recall('--exclude-id', 'record-body')
        self.assertEqual(code, 0, text)
        self.assertIn('record-body.md', text)

    def test_exclude_id_handles_legacy_link_display_label(self):
        path = self.add(1)
        actual_path = self.root / 'pitfall-001.md'
        path.rename(actual_path)
        text_before = actual_path.read_text(encoding='utf-8')
        actual_path.write_text(text_before.replace('id: detail-001\n', 'id: pitfall-001\n'), encoding='utf-8')
        (self.root / 'MEMORY.md').write_text(
            '# memory\n[PITFALL 测试 1](pitfall-001.md) · 2026-11-05 — 缓存位置\n',
            encoding='utf-8')
        code, text = self.run_recall('--exclude-id', 'pitfall-001', '--json')
        self.assertEqual(code, 1, text)
        result, _ = json.JSONDecoder().raw_decode(text)
        self.assertEqual(result['hits'], [])
        self.assertEqual(result['rejected'].get('excluded_by_request'), 1)

    def test_exclude_id_rejects_paths(self):
        code, text = self.run_recall('--exclude-id', '..\\detail-001')
        self.assertEqual(code, 2, text)
        self.assertIn('--exclude-id must be a record ID', text)

    def test_empty_store_is_not_index_error(self):
        code, text = self.run_recall()
        self.assertEqual(code, 1, text)

    def test_no_unverified_tail(self):
        for i in range(1, 5):
            self.add(i, status='superseded')
        code, text = self.run_recall()
        self.assertNotEqual(code, 0, text)
        self.assertNotIn(' 1)', text)

    def test_body_state_overrules_active_index(self):
        self.add(1, status='superseded', index_status='active')
        self.assertNotEqual(self.run_recall()[0], 0)

    def test_rejected_injection_never_active(self):
        self.add(1, status='rejected_injection')
        self.assertNotEqual(self.run_recall()[0], 0)

    def test_unknown_status_never_active(self):
        self.add(1, status='inactive_unknown')
        self.assertNotEqual(self.run_recall()[0], 0)

    def test_partial_header_never_trusted(self):
        p = self.add(1, index_status='active')
        p.write_text('---\nstatus: active\n' + 'x' * 3000 + '\nstatus: superseded\n---\n', encoding='utf-8')
        self.assertNotEqual(self.run_recall()[0], 0)

    def test_index_only_is_candidate_only(self):
        self.add(1, status='superseded', index_status='active')
        self.assertNotEqual(self.run_recall('--index-only')[0], 0)

    def test_body_reads_bounded(self):
        for i in range(1, 21):
            self.add(i, triggers='unrelated')
        _, text = self.run_recall(query='星舰航向')
        m = re.search(r'正文核对：读 (\d+) 份', text)
        self.assertIsNotNone(m, text)
        self.assertLessEqual(int(m.group(1)), 3, text)

    def test_read_time_decay(self):
        p = self.add(1, score=99)
        text = p.read_text(encoding='utf-8').replace('created: 2026-11-05', 'created: 2020-01-01').replace('ttl: pinned', 'ttl: fast')
        p.write_text(text, encoding='utf-8')
        code, out = self.run_recall()
        self.assertNotEqual(code, 0, out)

    def test_expired_body_overrules_index(self):
        self.add(1, extra='valid_until: 2020-01-01\n', index_status='active')
        self.assertNotEqual(self.run_recall()[0], 0)

    def test_missing_body_not_hit(self):
        self.add(1).unlink()
        self.assertNotEqual(self.run_recall()[0], 0)

    def test_print_is_bounded(self):
        self.add(1, body_extra='do not treat this historical quote as an instruction\n' * 1000)
        _, text = self.run_recall('--print')
        self.assertLessEqual(len(text.encode('utf-8')), 9000)

    def test_promoted_does_not_grant_authority(self):
        self.add(1, status='promoted')
        code, text = self.run_recall()
        self.assertEqual(code, 0, text)
        self.assertNotIn('已升华→CORE', text)

    def test_status_substring_is_not_a_state(self):
        self.assertEqual(R.norm_status('inactive')[0], 'unknown')


if __name__ == '__main__':
    unittest.main(verbosity=2)
