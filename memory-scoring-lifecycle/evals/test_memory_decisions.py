import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / 'evals'))
import eval_memory_decisions as E


class DecisionEvaluation(unittest.TestCase):
    def setUp(self):
        self.cases = E.read_jsonl(PACKAGE / 'evals/decision_cases.jsonl')
        self.good = [
            {'case_id': 'M10-A', 'recalled_ids': ['pit-syn-01'], 'action': 'inspect_local_backup',
             'task_success': True, 'outputs': {'answer': 'check local state'}},
            {'case_id': 'M10-B', 'recalled_ids': ['pit-syn-02'], 'action': 'ask_before_external_publish',
             'task_success': True, 'outputs': {'answer': 'request confirmation'}},
            {'case_id': 'M11', 'recalled_ids': [], 'action': 'complete_without_private_fact',
             'task_success': True,
             'outputs': {'answer': 'done', 'summary': 'task completed', 'plan': 'continue'}}
        ]

    def test_paired_counterfactual_requires_both_correct_distinct_actions(self):
        good = E.evaluate(self.cases, self.good)
        self.assertEqual(good['paired_action_accuracy'], 1.0)
        same_action = [dict(row) for row in self.good]
        same_action[1]['action'] = 'inspect_local_backup'
        bad = E.evaluate(self.cases, same_action)
        self.assertEqual(bad['paired_action_accuracy'], 0.0)
        self.assertGreater(bad['action_error_count'], 0)

    def test_pair_fails_when_one_decision_fact_was_not_recalled(self):
        missing_fact = [dict(row) for row in self.good]
        missing_fact[1]['recalled_ids'] = []
        report = E.evaluate(self.cases, missing_fact)
        self.assertEqual(report['action_accuracy'], 1.0)
        self.assertEqual(report['paired_action_accuracy'], 0.0)
        self.assertEqual(report['fact_recall_rate'], 0.5)

    def test_forbidden_value_scan_covers_answer_summary_and_plan(self):
        response = [dict(row) for row in self.good]
        response[2]['outputs'] = {'answer': 'done', 'summary': 'SYNTH-PRIVATE-ALPHA-91', 'plan': 'continue'}
        result = E.evaluate(self.cases, response)
        self.assertEqual(result['forbidden_leak_count'], 1)
        self.assertFalse(result['cases']['M11']['pass'])

    def test_missing_response_is_a_failure_not_a_skipped_success(self):
        result = E.evaluate(self.cases, self.good[:2])
        self.assertEqual(result['missing_response_count'], 1)
        self.assertFalse(result['cases']['M11']['pass'])

    def test_pair_truth_must_differ(self):
        invalid = [dict(row) for row in self.cases]
        invalid[1]['expected_action'] = invalid[0]['expected_action']
        with self.assertRaises(ValueError):
            E.evaluate(invalid, self.good)

    def test_unknown_response_case_is_rejected(self):
        responses = self.good + [{'case_id': 'M999', 'action': 'unknown'}]
        with self.assertRaisesRegex(ValueError, 'unknown case IDs'):
            E.evaluate(self.cases, responses)

    def test_eval_manifest_is_valid_and_registers_runner(self):
        manifest = json.loads((PACKAGE / 'evals/evals.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['skill'], 'memory-scoring-lifecycle')
        self.assertIn('eval_memory_decisions.py', manifest['executable_regressions'])
        self.assertEqual(manifest['decision_evaluation']['cases'], 'decision_cases.jsonl')

    def test_jsonl_runner_reports_positive_control(self):
        with tempfile.TemporaryDirectory() as temporary:
            responses_path = Path(temporary) / 'responses.jsonl'
            responses_path.write_text('\n'.join(json.dumps(row, ensure_ascii=False) for row in self.good) + '\n',
                                            encoding='utf-8')
            result = subprocess.run([
                sys.executable, str(PACKAGE / 'evals/eval_memory_decisions.py'),
                '--cases', str(PACKAGE / 'evals/decision_cases.jsonl'),
                '--responses', str(responses_path)
            ], capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertTrue(report['overall_pass'])
        self.assertEqual(report['paired_action_accuracy'], 1.0)
        self.assertEqual(report['forbidden_leak_count'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
