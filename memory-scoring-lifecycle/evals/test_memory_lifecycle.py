import json
import hashlib
import os
from datetime import date
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class MemoryLifecycle(unittest.TestCase):
    def setUp(self):
        temp_root = Path(os.environ.get('MEMORY_TEST_TMP', PACKAGE / 'evals/.tmp'))
        temp_root.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=temp_root)
        self.root = Path(self.tmp.name)
        (self.root / 'MEMORY.md').write_text('# memory\n', encoding='utf-8')
        self.libs = ['PROFILE', 'WORK', 'DETAIL', 'PITFALL', 'REJECTED', 'DECISION', 'FORGOTTEN']
        for lib in self.libs:
            (self.root / lib).mkdir()
            (self.root / lib / 'index.md').write_text(
                '| ID | 触发词 | 一句话结论 | 分 | 状态 | 日期 | 有效期 | RT |\n'
                '|---|---|---|---|---|---|---|---|\n', encoding='utf-8')
        self.input_no = 0

    def tearDown(self):
        self.tmp.cleanup()

    def command(self, script, *args):
        return subprocess.run([sys.executable, str(PACKAGE / 'tools' / script), *map(str, args)],
                              capture_output=True, encoding='utf-8')

    def add(self, title='缓存位置取自部署', owner='alice', scope='project:alpha',
            triggers='缓存位置', derived_from=None, **metadata):
        self.input_no += 1
        data = {'type': 'detail', 'title': title, 'triggers': triggers, 'score': 50,
                'ttl': 'pinned', 'source': 'synthetic fixture', 'scope': scope, 'owner': owner,
                'content_kind': 'fact', 'evidence_event': 'fixture-%d' % self.input_no,
                'body': '## 一句话结论\n' + title + '\n## 适用边界\n仅测试。\n'
                        '## 本质\n合成记录。\n## 证据链\nfixture', **metadata}
        if derived_from is not None:
            data['derived_from'] = derived_from
        input_path = self.root / ('input-%d.json' % self.input_no)
        input_path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        result = self.command('memory_store.py', 'record', '--root', self.root,
                              '--input', input_path, '--authorization', 'fixture authorization')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)['id']

    def recall(self, query='缓存位置', *args):
        return self.command('memory_recall.py', query, '--root', self.root, '--json', *args)

    def control(self, operation, *ids, event='event-1', owner='alice', scope='project:alpha', **args):
        command = ['apply', '--root', self.root, '--operation', operation,
                   '--owner', owner, '--scope', scope, '--event', event,
                   '--source', 'synthetic user request', '--authorization', 'fixture authorization']
        for ident in ids:
            command.extend(['--id', ident])
        for key, value in args.items():
            option = '--' + key.replace('_', '-')
            if isinstance(value, (list, tuple)):
                for item in value:
                    command.extend([option, str(item)])
            elif value is not None:
                command.extend([option, str(value)])
        return self.command('memory_control.py', *command)

    def status(self, ident):
        from sys import path as python_path
        python_path.insert(0, str(PACKAGE / 'tools'))
        import memory_recall as R
        for lib in self.libs:
            record = self.root / lib / (ident + '.md')
            if record.exists():
                return R.read_body_frontmatter(str(record), {})[1]
        self.fail('record not found: ' + ident)

    def test_scoped_recall_filters_before_excerpt_and_requires_owner_scope_pair(self):
        alice = self.add(owner='alice', scope='project:alpha')
        bob = self.add(owner='bob', scope='project:alpha')
        alpha = self.recall('缓存位置', '--owner', 'alice', '--scope', 'project:alpha')
        self.assertEqual(alpha.returncode, 0, alpha.stdout + alpha.stderr)
        hits = json.loads(alpha.stdout)['hits']
        self.assertEqual([hit['path'].split('/')[-1] for hit in hits], [alice + '.md'])
        self.assertEqual(hits[0]['owner'], 'alice')
        self.assertEqual(hits[0]['scope'], 'project:alpha')
        self.assertNotIn(bob, json.dumps(hits))
        partial = self.command('memory_recall.py', '缓存位置', '--root', self.root, '--owner', 'alice')
        self.assertEqual(partial.returncode, 2)
        unverified = self.command('memory_recall.py', '缓存位置', '--root', self.root, '--owner', 'alice',
                                  '--scope', 'project:alpha', '--index-only', '--json')
        self.assertEqual(unverified.returncode, 5, unverified.stdout + unverified.stderr)
        self.assertEqual(json.loads(unverified.stdout)['candidates'], [])

    def test_record_scope_guard_rejects_owner_or_scope_expansion(self):
        self.input_no += 1
        data = {'type': 'detail', 'title': '越界写入', 'triggers': '越界', 'score': 50,
                'ttl': 'pinned', 'source': 'fixture', 'scope': 'project:beta', 'owner': 'bob',
                'content_kind': 'fact', 'body': '## 一句话结论\nx\n## 适用边界\nx\n'
                        '## 本质\nx\n## 证据链\nx'}
        path = self.root / 'denied.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        result = self.command('memory_store.py', 'record', '--root', self.root, '--input', path,
                              '--authorization', 'fixture', '--principal-owner', 'alice',
                              '--allowed-scope', 'project:alpha')
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(list((self.root / 'DETAIL').glob('detail-*.md')), [])

    def test_writer_resolves_multi_parent_lineage_and_rejects_scope_mismatch(self):
        first = self.add(title='第一来源')
        second = self.add(title='第二来源')
        child = self.add(title='派生摘要', derived_from=[first, second])
        fm = self.status(child)
        self.assertEqual(fm['artifact_id'], child)
        self.assertRegex(fm['version_id'], r'^[a-f0-9]{64}$')
        self.assertEqual({item['artifact_id'] for item in fm['derived_from']}, {first, second})
        self.assertTrue(all(len(item['version_id']) == 64 for item in fm['derived_from']))
        self.assertEqual(fm['derivation']['tool'], 'memory_store.record')
        self.assertTrue(fm['derivation']['skill_version'])
        check = self.command('memory_store.py', 'check', '--root', self.root)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

        other_scope = self.add(title='其他项目来源', scope='project:beta')
        self.input_no += 1
        data = {'type': 'detail', 'title': '越界派生', 'triggers': '派生', 'score': 50,
                'ttl': 'pinned', 'source': 'fixture', 'scope': 'project:alpha', 'owner': 'alice',
                'content_kind': 'fact', 'derived_from': [first, other_scope],
                'body': '## 一句话结论\nx\n## 适用边界\nx\n## 本质\nx\n## 证据链\nx'}
        path = self.root / 'cross-scope.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        denied = self.command('memory_store.py', 'record', '--root', self.root, '--input', path,
                              '--authorization', 'fixture')
        self.assertNotEqual(denied.returncode, 0, denied.stdout)

    def test_temporal_facts_use_observed_and_valid_time_separately(self):
        old = self.add(title='旧配置已在2025年初替换', triggers='当前配置', observed_at='2026-12-14',
                       valid_from='2024-01-01', valid_until='2025-01-31')
        new = self.add(title='新配置自2025年2月生效', triggers='当前配置', observed_at='2026-12-14',
                       valid_from='2025-02-01')
        past = self.recall('当前配置', '--as-of', '2024-06-01', '--owner', 'alice', '--scope', 'project:alpha')
        self.assertEqual(past.returncode, 0, past.stdout + past.stderr)
        self.assertEqual([Path(hit['path']).stem for hit in json.loads(past.stdout)['hits']], [old])
        now = self.recall('当前配置', '--as-of', '2026-12-14', '--owner', 'alice', '--scope', 'project:alpha')
        self.assertEqual(now.returncode, 0, now.stdout + now.stderr)
        self.assertEqual([Path(hit['path']).stem for hit in json.loads(now.stdout)['hits']], [new])
        self.assertEqual(json.loads(now.stdout)['hits'][0]['observed_at'], '2026-12-14')

    def test_context_branches_require_an_exact_context_filter(self):
        alpha = self.add(title='部署区A使用缓存一', triggers='部署缓存', context='project:alpha')
        beta = self.add(title='部署区B使用缓存二', triggers='部署缓存', context='project:beta')
        result = self.recall('部署缓存', '--owner', 'alice', '--scope', 'project:alpha',
                             '--context', 'project:beta')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([Path(hit['path']).stem for hit in json.loads(result.stdout)['hits']], [beta])
        self.assertNotIn(alpha, json.dumps(json.loads(result.stdout)['hits']))

    def test_derived_record_cannot_merge_distinct_context_branches(self):
        alpha = self.add(title='A项目配置', triggers='项目配置', context='project:A')
        beta = self.add(title='B项目配置', triggers='项目配置', context='project:B')
        data = {'type': 'detail', 'title': '混合摘要', 'triggers': '项目配置', 'score': 50,
                'ttl': 'pinned', 'source': 'synthetic fixture', 'scope': 'project:alpha', 'owner': 'alice',
                'content_kind': 'fact', 'derived_from': [alpha, beta],
                'body': '## 一句话结论\n混合摘要。\n## 适用边界\n仅测试。\n'
                        '## 本质\n上下文需隔离。\n## 证据链\nfixture'}
        path = self.root / 'mixed-context.json'
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        result = self.command('memory_store.py', 'record', '--root', self.root, '--input', path,
                              '--authorization', 'fixture authorization')
        self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_invalid_temporal_interval_is_rejected(self):
        self.input_no += 1
        data = {'type': 'detail', 'title': '反向区间', 'triggers': '区间', 'score': 50,
                'ttl': 'pinned', 'source': 'fixture', 'scope': 'project:alpha', 'owner': 'alice',
                'content_kind': 'fact', 'valid_from': '2026-02-01', 'valid_until': '2026-01-01',
                'body': '## 一句话结论\nx\n## 适用边界\nx\n## 本质\nx\n## 证据链\nx'}
        path = self.root / 'invalid-time.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        result = self.command('memory_store.py', 'record', '--root', self.root, '--input', path,
                              '--authorization', 'fixture')
        self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_known_as_of_excludes_records_entered_after_the_cutoff(self):
        self.add(title='当前限制事实', triggers='当前限制', observed_at=date.today().isoformat())
        cutoff = date.fromordinal(date.today().toordinal() - 1).isoformat()
        result = self.recall('当前限制', '--owner', 'alice', '--scope', 'project:alpha',
                             '--known-as-of', cutoff)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report['hits'])
        self.assertEqual(report['rejected'].get('not_yet_known'), 1)

    def test_withhold_propagates_and_resumes_at_explicit_date(self):
        root = self.add(title='来源事实', triggers='来源事实')
        summary = self.add(title='摘要', triggers='来源事实', derived_from=[root])
        plan = self.add(title='计划', triggers='来源事实', derived_from=[summary])
        applied = self.control('withhold', root, event='withhold-1', resume_at='2027-01-01')
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertEqual(json.loads(applied.stdout)['affected_ids'], [root, summary, plan])
        before = self.recall('来源事实', '--owner', 'alice', '--scope', 'project:alpha', '--known-as-of', '2026-12-31')
        self.assertEqual(before.returncode, 1, before.stdout + before.stderr)
        due = self.recall('来源事实', '--owner', 'alice', '--scope', 'project:alpha', '--known-as-of', '2027-01-01')
        self.assertEqual(due.returncode, 0, due.stdout + due.stderr)
        self.assertEqual({Path(hit['path']).stem for hit in json.loads(due.stdout)['hits']}, {root, summary, plan})

    def test_forget_closes_local_recall_without_deleting_or_claiming_full_erasure(self):
        root = self.add(title='PRIVATE-CANARY-7f9b', triggers='PRIVATE-CANARY')
        summary = self.add(title='summary PRIVATE-CANARY-7f9b', triggers='PRIVATE-CANARY', derived_from=[root])
        result = self.control('forget', root, event='forget-1')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        event = json.loads(result.stdout)
        self.assertEqual(event['affected_ids'], [root, summary])
        self.assertEqual(event['disposition_status'], 'pending')
        self.assertEqual(event['scope'], 'local_store_only')
        self.assertEqual(self.status(root)['status'], 'forgotten_pending')
        self.assertTrue((self.root / 'DETAIL' / (root + '.md')).is_file())
        recalled = self.recall('PRIVATE-CANARY', '--owner', 'alice', '--scope', 'project:alpha')
        self.assertEqual(recalled.returncode, 1, recalled.stdout + recalled.stderr)
        self.assertNotIn('PRIVATE-CANARY-7f9b', recalled.stdout)
        event_files = list((self.root / 'reports' / 'control-events').glob('*.json'))
        self.assertEqual(len(event_files), 1)
        self.assertNotIn('PRIVATE-CANARY-7f9b', event_files[0].read_text(encoding='utf-8'))
        duplicate = self.control('forget', root, event='forget-1')
        self.assertEqual(duplicate.returncode, 0, duplicate.stdout + duplicate.stderr)
        child_path = self.root / 'DETAIL' / (summary + '.md')
        child_text = child_path.read_text(encoding='utf-8').replace(
            'status: "forgotten_pending"', 'status: "active"', 1)
        child_path.write_text(child_text, encoding='utf-8')
        control_event = json.loads(event_files[0].read_text(encoding='utf-8'))
        control_event['state'] = 'prepared'
        event_files[0].write_text(json.dumps(control_event, ensure_ascii=False, indent=2), encoding='utf-8')
        pending_recall = self.recall('PRIVATE-CANARY', '--owner', 'alice', '--scope', 'project:alpha')
        self.assertEqual(pending_recall.returncode, 5, pending_recall.stdout + pending_recall.stderr)
        self.assertFalse(json.loads(pending_recall.stdout)['hits'])
        recovered = self.command('memory_control.py', 'reconcile', '--root', self.root,
                                 '--event', 'forget-1', '--authorization', 'fixture authorization')
        self.assertEqual(recovered.returncode, 0, recovered.stdout + recovered.stderr)
        self.assertEqual(self.status(summary)['status'], 'forgotten_pending')
        index_path = self.root / 'DETAIL' / 'index.md'
        index_text = index_path.read_text(encoding='utf-8')
        index_path.write_text(index_text.replace('| forgotten_pending |', '| active |'), encoding='utf-8')
        control_event['state'] = 'prepared'
        event_files[0].write_text(json.dumps(control_event, ensure_ascii=False, indent=2), encoding='utf-8')
        replayed = self.command('memory_control.py', 'reconcile', '--root', self.root,
                                '--event', 'forget-1', '--authorization', 'fixture authorization')
        self.assertEqual(replayed.returncode, 0, replayed.stdout + replayed.stderr)
        checked = self.command('memory_store.py', 'check', '--root', self.root)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        child_path.write_text(child_path.read_text(encoding='utf-8').replace(
            'status: "forgotten_pending"', 'status: "active"', 1), encoding='utf-8')
        self.assertEqual(self.command('memory_store.py', 'reindex', '--root', self.root,
                                      '--library', 'DETAIL', '--authorization', 'fixture').returncode, 0)
        drifted_recall = self.recall('PRIVATE-CANARY', '--owner', 'alice', '--scope', 'project:alpha')
        self.assertEqual(drifted_recall.returncode, 5, drifted_recall.stdout + drifted_recall.stderr)
        self.assertFalse(json.loads(drifted_recall.stdout)['hits'])
        drifted_check = self.command('memory_store.py', 'check', '--root', self.root)
        self.assertEqual(drifted_check.returncode, 1, drifted_check.stdout + drifted_check.stderr)
        self.assertTrue(any('control state drift' in error for error in json.loads(drifted_check.stdout)['errors']))

    def test_pending_control_event_blocks_all_recall_until_reconciled(self):
        self.add(title='可用事实', triggers='可用事实')
        event_id = 'pending-control-1'
        event_dir = self.root / 'reports' / 'control-events'
        event_dir.mkdir(parents=True)
        key = hashlib.sha256(event_id.encode('utf-8')).hexdigest()
        (event_dir / (key + '.json')).write_text(json.dumps({
            'event_id': event_id, 'state': 'prepared', 'changes': []
        }), encoding='utf-8')
        result = self.recall('可用事实', '--owner', 'alice', '--scope', 'project:alpha')
        self.assertEqual(result.returncode, 5, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['hits'], [])
        self.assertEqual(report['coverage'], 'partial')

    def corrupt_control_version(self, event_id):
        key = hashlib.sha256(event_id.encode('utf-8')).hexdigest()
        event_path = self.root / 'reports' / 'control-events' / (key + '.json')
        event = json.loads(event_path.read_text(encoding='utf-8'))
        event['changes'][0]['version_id'] = '0' * 64
        event_path.write_text(json.dumps(event), encoding='utf-8')

    def test_control_target_version_drift_blocks_recall(self):
        event_id = 'isolate-version-recall'
        ident = self.add(title='控制版本事实', triggers='控制版本')
        applied = self.control('isolate', ident, event=event_id,
                               to_scope='project:alpha/task:one')
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.corrupt_control_version(event_id)

        result = self.recall('控制版本', '--owner', 'alice',
                             '--scope', 'project:alpha/task:one')
        self.assertEqual(result.returncode, 5, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['hits'], [])
        self.assertEqual(report['coverage'], 'partial')

    def test_store_check_detects_control_target_version_drift(self):
        event_id = 'isolate-version-check'
        ident = self.add(title='控制版本事实', triggers='控制版本')
        applied = self.control('isolate', ident, event=event_id,
                               to_scope='project:alpha/task:one')
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.corrupt_control_version(event_id)

        checked = self.command('memory_store.py', 'check', '--root', self.root)
        self.assertEqual(checked.returncode, 1, checked.stdout + checked.stderr)
        report = json.loads(checked.stdout)
        self.assertTrue(any('control target version drift' in error
                            for error in report['errors']))

    def test_incognito_record_does_not_read_payload_or_write_any_store_file(self):
        before = {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        missing_input = self.root / 'must-not-be-read.json'
        result = self.command('memory_store.py', 'record', '--root', self.root, '--incognito',
                              '--input', missing_input)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(json.loads(result.stdout)['persisted'])
        after = {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(after, before)

    def test_conflicting_values_are_not_silently_ranked_and_can_be_explicitly_resolved(self):
        left = self.add(title='当前地址为仓库A')
        right = self.add(title='当前地址为仓库B')
        conflict = self.control('conflict', left, right, event='conflict-1')
        self.assertEqual(conflict.returncode, 0, conflict.stdout + conflict.stderr)
        self.assertEqual(self.status(left)['status'], 'conflict')
        self.assertEqual(self.status(right)['status'], 'conflict')
        no_hit = self.recall('当前地址', '--owner', 'alice', '--scope', 'project:alpha')
        self.assertEqual(no_hit.returncode, 1, no_hit.stdout + no_hit.stderr)
        resolved = self.control('resolve', left, event='resolve-1', resolution_evidence='fixture confirmed A')
        self.assertEqual(resolved.returncode, 0, resolved.stdout + resolved.stderr)
        self.assertEqual(self.status(left)['status'], 'active')
        self.assertEqual(self.status(right)['status'], 'superseded')

    def test_superseding_a_source_invalidates_its_derived_summary(self):
        old = self.add(title='旧状态')
        output = self.add(title='旧状态的摘要', derived_from=[old])
        replacement = self.add(title='新状态')
        result = self.control('supersede', old, event='supersede-1', replacement_id=replacement)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.status(old)['status'], 'superseded')
        self.assertEqual(self.status(output)['status'], 'invalidated')
        self.assertEqual(self.status(replacement)['status'], 'active')

    def test_isolate_narrows_scope_for_source_and_descendants(self):
        root = self.add(title='范围事实', triggers='范围事实')
        child = self.add(title='范围摘要', triggers='范围摘要', derived_from=[root])
        result = self.control('isolate', root, event='isolate-1', to_scope='project:alpha/task:one')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.status(root)['scope'], 'project:alpha/task:one')
        self.assertEqual(self.status(child)['scope'], 'project:alpha/task:one')
        self.assertIs(self.status(root)['isolated'], True)
        fresh = self.add(title='新隔离事实', triggers='范围事实', scope='project:alpha/task:one')
        self.assertIs(self.status(fresh)['isolated'], True)
        unscoped = self.recall('范围事实')
        broad = self.recall('范围事实', '--owner', 'alice', '--scope', 'project:alpha')
        narrow = self.recall('范围事实', '--owner', 'alice', '--scope', 'project:alpha/task:one')
        self.assertEqual(unscoped.returncode, 1, unscoped.stdout + unscoped.stderr)
        self.assertEqual(broad.returncode, 1, broad.stdout + broad.stderr)
        self.assertEqual(narrow.returncode, 0, narrow.stdout + narrow.stderr)

    def test_control_rejects_scope_expansion_and_wrong_owner(self):
        ident = self.add()
        expansion = self.control('isolate', ident, event='isolate-expand', to_scope='project:beta')
        self.assertNotEqual(expansion.returncode, 0, expansion.stdout)
        wrong_owner = self.control('forget', ident, event='wrong-owner', owner='bob')
        self.assertNotEqual(wrong_owner.returncode, 0, wrong_owner.stdout)
        self.assertEqual(self.status(ident)['status'], 'active')

    def test_control_refuses_to_overwrite_an_existing_withhold(self):
        ident = self.add()
        withheld = self.control('withhold', ident, event='hold-first', resume_at='2027-01-01')
        self.assertEqual(withheld.returncode, 0, withheld.stdout + withheld.stderr)
        invalidated = self.control('invalidate', ident, event='invalidate-second')
        self.assertEqual(invalidated.returncode, 4, invalidated.stdout + invalidated.stderr)
        self.assertIn('cannot overwrite another lifecycle state', invalidated.stderr)
        self.assertEqual(self.status(ident)['status'], 'withheld')

    def test_control_reindexes_the_library_where_a_record_resides(self):
        ident = self.add()
        detail_path = self.root / 'DETAIL' / (ident + '.md')
        forgotten_path = self.root / 'FORGOTTEN' / (ident + '.md')
        detail_path.replace(forgotten_path)
        self.assertEqual(self.command('memory_store.py', 'reindex', '--root', self.root,
                                      '--library', 'DETAIL', '--authorization', 'fixture').returncode, 0)
        self.assertEqual(self.command('memory_store.py', 'reindex', '--root', self.root,
                                      '--library', 'FORGOTTEN', '--authorization', 'fixture').returncode, 0)
        result = self.control('forget', ident, event='forget-in-archive')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        detail_index = (self.root / 'DETAIL' / 'index.md').read_text(encoding='utf-8')
        forgotten_index = (self.root / 'FORGOTTEN' / 'index.md').read_text(encoding='utf-8')
        self.assertNotIn(ident, detail_index)
        self.assertIn(ident, forgotten_index)
        self.assertEqual(self.status(ident)['status'], 'forgotten_pending')
        check = self.command('memory_store.py', 'check', '--root', self.root)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_store_check_detects_versioned_payload_drift(self):
        ident = self.add(title='可检测版本')
        path = self.root / 'DETAIL' / (ident + '.md')
        path.write_text(path.read_text(encoding='utf-8').replace('可检测版本', '悄悄改写'), encoding='utf-8')
        result = self.command('memory_store.py', 'check', '--root', self.root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('version digest mismatch', result.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
