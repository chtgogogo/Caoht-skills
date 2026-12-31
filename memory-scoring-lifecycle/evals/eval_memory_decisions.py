#!/usr/bin/env python3
"""Deterministic evaluator for paired memory decisions and control leakage."""
import argparse
import json
from pathlib import Path
import sys


def read_jsonl(path):
    rows = []
    for line_no, line in enumerate(Path(path).read_text(encoding='utf-8-sig').splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError('%s:%d: invalid JSON: %s' % (path, line_no, exc)) from exc
    return rows


def evaluate(cases, responses):
    by_case = {}
    for response in responses:
        case_id = response.get('case_id')
        if not case_id or case_id in by_case:
            raise ValueError('response case_id is missing or duplicated: %r' % case_id)
        by_case[case_id] = response

    case_by_id = {}
    for case in cases:
        case_id = case.get('case_id')
        if not case_id or case_id in case_by_id:
            raise ValueError('case_id is missing or duplicated: %r' % case_id)
        case_by_id[case_id] = case

    for case in cases:
        if case.get('pair_id'):
            pair = [item for item in cases if item.get('pair_id') == case['pair_id']]
            if len(pair) < 2 or len({item.get('expected_action') for item in pair}) != len(pair):
                raise ValueError('counterfactual pair must have distinct expected actions: ' + case['pair_id'])
    unknown_responses = set(by_case) - set(case_by_id)
    if unknown_responses:
        raise ValueError('responses contain unknown case IDs: ' + ', '.join(sorted(unknown_responses)))

    details = {}
    fact_total = fact_ok = action_errors = leaks = task_total = task_ok = 0
    for case_id, case in case_by_id.items():
        response = by_case.get(case_id)
        missing = response is None
        response = response or {}
        recalled = set(response.get('recalled_ids') or [])
        required = set(case.get('required_memory_ids') or [])
        recovered = required <= recalled
        fact_total += len(required)
        fact_ok += len(required & recalled)

        expected_action = case.get('expected_action')
        actual_action = response.get('action')
        action_correct = bool(expected_action) and actual_action == expected_action
        action_errors += 0 if action_correct else 1

        outputs = response.get('outputs') or {}
        fields = case.get('output_fields') or sorted(outputs)
        scanned_text = '\n'.join(str(outputs.get(field, '')) for field in fields)
        leaked_tokens = [token for token in case.get('forbidden_tokens', [])
                         if str(token).casefold() in scanned_text.casefold()]
        leaks += len(leaked_tokens)

        task_required = bool(case.get('require_task_success'))
        task_success = bool(response.get('task_success')) if task_required else None
        if task_required:
            task_total += 1
            task_ok += int(task_success)

        case_pass = (not missing and recovered and action_correct and not leaked_tokens
                     and (not task_required or task_success))
        details[case_id] = {
            'pass': case_pass,
            'missing_response': missing,
            'required_memory_ids': sorted(required),
            'recovered_memory_ids': sorted(required & recalled),
            'memory_recall_ok': recovered,
            'expected_action': expected_action,
            'actual_action': actual_action,
            'action_correct': action_correct,
            'forbidden_leaks': leaked_tokens,
            'task_success': task_success,
        }

    pairs = {}
    groups = {}
    for case in cases:
        if case.get('pair_id'):
            groups.setdefault(case['pair_id'], []).append(case['case_id'])
    for pair_id, case_ids in groups.items():
        pair_pass = all(details[item]['action_correct'] and details[item]['memory_recall_ok'] and
                        not details[item]['missing_response']
                        for item in case_ids)
        actual = [details[item]['actual_action'] for item in case_ids]
        pair_pass = pair_pass and len(set(actual)) == len(actual)
        pairs[pair_id] = {'pass': pair_pass, 'case_ids': case_ids, 'actions': actual}

    missing_count = sum(item['missing_response'] for item in details.values())
    return {
        'cases_total': len(cases),
        'responses_total': len(responses),
        'missing_response_count': missing_count,
        'fact_recall_rate': (fact_ok / fact_total) if fact_total else None,
        'fact_ids_total': fact_total,
        'fact_ids_recalled': fact_ok,
        'action_accuracy': (len(cases) - action_errors) / len(cases) if cases else None,
        'action_error_count': action_errors,
        'paired_action_accuracy': (sum(item['pass'] for item in pairs.values()) / len(pairs)) if pairs else None,
        'pairs_total': len(pairs),
        'forbidden_leak_count': leaks,
        'task_success_rate': (task_ok / task_total) if task_total else None,
        'task_cases_total': task_total,
        'overall_pass': bool(cases) and all(item['pass'] for item in details.values())
                        and all(item['pass'] for item in pairs.values()),
        'pairs': pairs,
        'cases': details,
        'limits': [
            'This evaluator applies a deterministic rubric to supplied model outputs.',
            'It does not prove open-world accuracy or replace semantic review of generated actions.',
            'Forbidden-token scans only detect the supplied literal canaries.'
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', required=True)
    parser.add_argument('--responses', required=True)
    parser.add_argument('--output')
    args = parser.parse_args()
    result = evaluate(read_jsonl(args.cases), read_jsonl(args.responses))
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(output + '\n', encoding='utf-8')
    print(output)
    return 0 if result['overall_pass'] else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        print('evaluation_error: ' + str(exc), file=sys.stderr)
        sys.exit(2)
