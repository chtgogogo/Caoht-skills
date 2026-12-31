#!/usr/bin/env python3
"""Apply explicit lifecycle controls to one flat memory store.

Control changes are journaled and propagated through registered local descendants.
This tool never physically deletes memory and never claims external closure.
"""
import argparse
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import memory_recall as R
import memory_store as S

RECALLABLE = {'active', 'draft', 'promoted'}
TERMINAL = {'forgotten_pending', 'invalidated', 'superseded', 'conflict', 'archived', 'rejected_injection'}
MISSING = {'__memory_control_missing__': True}


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.control-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def event_path(root, event_id):
    key = hashlib.sha256(event_id.encode('utf-8')).hexdigest()
    return root / 'reports' / 'control-events' / (key + '.json')


def all_records(root):
    by_id = {}
    for lib in S.LIBS:
        for path, fm in S.records(root, lib):
            ident = fm.get('id')
            if ident in by_id:
                raise ValueError('record ID is not unique across store: ' + str(ident))
            by_id[ident] = {'path': path, 'fm': fm, 'library': lib}
    validate_graph(by_id)
    return by_id


def parent_ids(fields):
    refs = fields.get('derived_from') or []
    if isinstance(refs, str):
        refs = [refs]
    if not isinstance(refs, list):
        raise ValueError('derived_from must be a list')
    result = []
    for ref in refs:
        if isinstance(ref, dict):
            ident = ref.get('artifact_id')
            version = ref.get('version_id')
            if not ident or not version:
                raise ValueError('derived_from requires artifact_id and version_id')
        elif isinstance(ref, str):
            ident = ref.split('@', 1)[0]
        else:
            raise ValueError('invalid derived_from item')
        if ident in result:
            raise ValueError('duplicate derived_from parent: ' + str(ident))
        result.append(ident)
    return result


def validate_graph(by_id):
    edges = {}
    for ident, row in by_id.items():
        fields = row['fm']
        parents = parent_ids(fields)
        edges[ident] = parents
        parent_contexts = set()
        for parent in parents:
            if parent not in by_id:
                raise ValueError('derived_from target missing: %s -> %s' % (ident, parent))
            source = by_id[parent]['fm']
            if (source.get('owner'), source.get('scope')) != (fields.get('owner'), fields.get('scope')):
                raise ValueError('derived_from crosses owner/scope boundary: %s -> %s' % (ident, parent))
            if source.get('context'):
                parent_contexts.add(source['context'])
            ref = next((item for item in fields.get('derived_from', [])
                        if isinstance(item, dict) and item.get('artifact_id') == parent), None)
            if ref and ref.get('version_id') != source.get('version_id'):
                raise ValueError('derived_from version mismatch: %s -> %s' % (ident, parent))
        if len(parent_contexts) > 1:
            raise ValueError('derived_from merges different context branches at ' + ident)
        if parent_contexts and fields.get('context') != next(iter(parent_contexts)):
            raise ValueError('derived_from context mismatch at ' + ident)

    visiting, visited = set(), set()

    def visit(ident):
        if ident in visiting:
            raise ValueError('derived_from cycle detected at ' + ident)
        if ident in visited:
            return
        visiting.add(ident)
        for parent in edges[ident]:
            visit(parent)
        visiting.remove(ident)
        visited.add(ident)

    for ident in edges:
        visit(ident)


def descendants(roots, by_id):
    reverse = {ident: [] for ident in by_id}
    for child, row in by_id.items():
        for parent in parent_ids(row['fm']):
            reverse[parent].append(child)
    ordered, seen = [], set(roots)
    queue = list(roots)
    while queue:
        current = queue.pop(0)
        for child in sorted(reverse.get(current, [])):
            if child not in seen:
                seen.add(child)
                ordered.append(child)
                queue.append(child)
    return ordered


def read_text(path):
    return Path(path).read_text(encoding='utf-8-sig')


def set_frontmatter(path, values):
    text = read_text(path)
    match = R.FM_RE.match(text)
    if not match:
        raise ValueError('record frontmatter changed or is incomplete: ' + str(path))
    header = match.group(1)
    for key, value in values.items():
        encoded = json.dumps(value, ensure_ascii=False)
        pattern = r'^' + re.escape(key) + r'\s*:[^\n]*$'
        occurrences = len(re.findall(pattern, header, re.M))
        if occurrences > 1:
            raise ValueError('duplicate field during control update: ' + key)
        if occurrences:
            header = re.sub(pattern, lambda _: key + ': ' + encoded, header, flags=re.M)
        else:
            header += ('\n' if header and not header.endswith('\n') else '') + key + ': ' + encoded
    updated = '---\n' + header.rstrip('\n') + '\n---\n' + text[match.end():]
    if len(updated.split('---\n', 2)[1].encode('utf-8')) > R.FM_READ_LIMIT - 20:
        raise ValueError('updated header exceeds recall budget')
    S.atomic(path, updated)


def before_after_changes(by_id, updates):
    changes = []
    for ident in updates:
        row = by_id[ident]
        before = {}
        after = {}
        for key, value in updates[ident].items():
            old = row['fm'].get(key, MISSING)
            if old != value:
                before[key] = old
                after[key] = value
        if after:
            changes.append({'artifact_id': ident, 'version_id': row['fm'].get('version_id'),
                            'path': str(row['path'].relative_to(row['path'].parents[1])).replace('\\', '/'),
                            'before': before, 'after': after})
    return changes


def value_now(fields, key):
    return fields.get(key, MISSING)


def apply_changes(root, changes):
    by_id = all_records(root)
    touched = set()
    for item in changes:
        ident = item['artifact_id']
        if ident not in by_id:
            raise ValueError('control target disappeared: ' + ident)
        row = by_id[ident]
        if item.get('version_id') and row['fm'].get('version_id') != item['version_id']:
            raise ValueError('control target version changed: ' + ident)
        patch = {}
        for key, after in item['after'].items():
            current = value_now(row['fm'], key)
            before = item['before'][key]
            if current == after:
                touched.add(row['library'])
                continue
            if current != before:
                raise ValueError('control target drift at %s:%s' % (ident, key))
            if after == MISSING:
                raise ValueError('control cannot delete metadata field')
            patch[key] = after
        if patch:
            set_frontmatter(row['path'], patch)
            touched.add(row['library'])
    for library in sorted(touched):
        S.reindex(root, library)


def make_updates(args, roots, by_id):
    for ident in roots:
        fm = by_id[ident]['fm']
        if fm.get('owner') != args.owner or fm.get('scope') != args.scope:
            raise ValueError('owner/scope must match every requested root')
    operation = args.operation
    affected_descendants = descendants(roots, by_id)
    if operation == 'conflict' and set(roots) & set(affected_descendants):
        raise ValueError('conflict roots may not depend on one another')
    affected = list(dict.fromkeys(roots + affected_descendants))
    for ident in affected:
        fm = by_id[ident]['fm']
        if fm.get('owner') != args.owner or fm.get('scope') != args.scope:
            raise ValueError('registered descendant crosses requested owner/scope: ' + ident)

    event_id = args.event
    updates = {}
    if operation == 'withhold':
        resume_at = args.resume_at
        if not resume_at and not args.resume_condition:
            raise ValueError('withhold requires --resume-at or --resume-condition')
        if resume_at and (not R.parse_iso(resume_at) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', resume_at)):
            raise ValueError('--resume-at must be an ISO date')
        for ident in affected:
            fm = by_id[ident]['fm']
            status = R.norm_status(fm.get('status'))[0]
            if status not in RECALLABLE:
                raise ValueError('only recallable records can be withheld: ' + ident)
            updates[ident] = {'status': 'withheld', 'withheld_previous_status': status,
                              'withheld_resume_at': resume_at or '',
                              'withheld_resume_condition': args.resume_condition or '',
                              'last_control_event': event_id}
    elif operation == 'restore':
        for ident in affected:
            fm = by_id[ident]['fm']
            if R.norm_status(fm.get('status'))[0] != 'withheld':
                raise ValueError('restore requires withheld records: ' + ident)
            previous = R.norm_status(fm.get('withheld_previous_status'))[0]
            if previous not in RECALLABLE:
                raise ValueError('withheld record has no safe previous state: ' + ident)
            updates[ident] = {'status': previous, 'last_control_event': event_id}
    elif operation in ('forget', 'invalidate'):
        state = 'forgotten_pending' if operation == 'forget' else 'invalidated'
        if operation == 'invalidate':
            blocked = [ident for ident in affected
                       if R.norm_status(by_id[ident]['fm'].get('status'))[0]
                       not in RECALLABLE | {'invalidated'}]
            if blocked:
                raise ValueError('invalidate cannot overwrite another lifecycle state: ' + ', '.join(blocked))
        for ident in affected:
            updates[ident] = {'status': state, 'last_control_event': event_id}
        if operation == 'forget':
            for ident in roots:
                updates[ident]['disposition_status'] = 'pending'
    elif operation == 'supersede':
        if len(roots) != 1:
            raise ValueError('supersede requires exactly one source --id')
        if R.norm_status(by_id[roots[0]]['fm'].get('status'))[0] not in RECALLABLE:
            raise ValueError('supersede requires a recallable source')
        blocked = [ident for ident in affected_descendants
                   if R.norm_status(by_id[ident]['fm'].get('status'))[0]
                   not in RECALLABLE | {'invalidated'}]
        if blocked:
            raise ValueError('supersede cannot overwrite another lifecycle state: ' + ', '.join(blocked))
        replacement = args.replacement_id
        if not replacement or replacement not in by_id or replacement in affected:
            raise ValueError('supersede requires a different existing --replacement-id')
        replacement_fm = by_id[replacement]['fm']
        if (replacement_fm.get('owner'), replacement_fm.get('scope')) != (args.owner, args.scope):
            raise ValueError('replacement must have the same owner and scope')
        if R.norm_status(replacement_fm.get('status'))[0] not in RECALLABLE:
            raise ValueError('replacement must be recallable')
        for ident in affected:
            updates[ident] = {'status': 'superseded' if ident == roots[0] else 'invalidated',
                              'last_control_event': event_id}
        updates[roots[0]]['superseded_by'] = replacement
    elif operation == 'conflict':
        if len(roots) < 2:
            raise ValueError('conflict requires at least two --id values')
        for ident in roots:
            if R.norm_status(by_id[ident]['fm'].get('status'))[0] not in RECALLABLE:
                raise ValueError('only recallable records can enter conflict: ' + ident)
            updates[ident] = {'status': 'conflict', 'conflict_group': event_id,
                              'last_control_event': event_id}
        blocked = [ident for ident in affected_descendants
                   if R.norm_status(by_id[ident]['fm'].get('status'))[0]
                   not in RECALLABLE | {'invalidated'}]
        if blocked:
            raise ValueError('conflict cannot overwrite another lifecycle state: ' + ', '.join(blocked))
        for ident in affected_descendants:
            updates[ident] = {'status': 'invalidated', 'last_control_event': event_id}
    elif operation == 'resolve':
        if len(roots) != 1:
            raise ValueError('resolve requires exactly one selected --id')
        selected = roots[0]
        selected_fm = by_id[selected]['fm']
        group = selected_fm.get('conflict_group')
        if R.norm_status(selected_fm.get('status'))[0] != 'conflict' or not group:
            raise ValueError('selected record is not in an unresolved conflict')
        members = [ident for ident, row in by_id.items()
                   if row['fm'].get('conflict_group') == group]
        if selected not in members or len(members) < 2 or not args.resolution_evidence:
            raise ValueError('resolve requires conflict members and --resolution-evidence')
        for ident in members:
            fm = by_id[ident]['fm']
            if (fm.get('owner'), fm.get('scope')) != (args.owner, args.scope):
                raise ValueError('conflict group crosses requested scope')
            updates[ident] = {'status': 'active' if ident == selected else 'superseded',
                              'last_control_event': event_id,
                              'resolution_evidence': args.resolution_evidence}
            if ident != selected:
                updates[ident]['superseded_by'] = selected
        affected = members
    elif operation == 'isolate':
        target_scope = args.to_scope
        if not target_scope or not target_scope.startswith(args.scope.rstrip('/') + '/'):
            raise ValueError('--to-scope must be a strict child of current --scope')
        for ident in affected:
            if R.norm_status(by_id[ident]['fm'].get('status'))[0] not in RECALLABLE | {'withheld'}:
                raise ValueError('only active or withheld records can be isolated: ' + ident)
            updates[ident] = {'scope': target_scope, 'isolated': True,
                              'last_control_event': event_id}
    else:
        raise ValueError('unsupported control operation')

    changes = before_after_changes(by_id, updates)
    return affected, changes


def request_fingerprint(request):
    canonical = json.dumps(request, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def request_payload(args):
    return {'operation': args.operation if args.command == 'apply' else None,
            'ids': list(dict.fromkeys(args.id or [])) if args.command == 'apply' else [],
            'owner': getattr(args, 'owner', None), 'scope': getattr(args, 'scope', None),
            'event': args.event, 'source': getattr(args, 'source', None),
            'authorization': args.authorization, 'resume_at': getattr(args, 'resume_at', None),
            'resume_condition': getattr(args, 'resume_condition', None),
            'replacement_id': getattr(args, 'replacement_id', None),
            'to_scope': getattr(args, 'to_scope', None),
            'resolution_evidence': getattr(args, 'resolution_evidence', None)}


def prepare_event(root, args):
    if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,120}', args.event):
        raise ValueError('--event must be a stable ID without path separators')
    roots = list(dict.fromkeys(args.id or []))
    if not roots:
        raise ValueError('at least one --id is required')
    by_id = all_records(root)
    missing = [ident for ident in roots if ident not in by_id]
    if missing:
        raise ValueError('unknown target IDs: ' + ', '.join(missing))
    affected, changes = make_updates(args, roots, by_id)
    request = request_payload(args)
    disposition = args.operation == 'forget'
    return {
        'event_id': args.event,
        'state': 'prepared',
        'operation': args.operation,
        'owner': args.owner,
        'scope': 'local_store_only' if disposition else args.scope,
        'requested_scope': args.scope,
        'source': args.source,
        'authorization_reference': args.authorization,
        'created_at': datetime.now().astimezone().isoformat(),
        'request_fingerprint': request_fingerprint(request),
        'requested_ids': roots,
        'affected_ids': affected,
        'isolation_scope': args.to_scope if args.operation == 'isolate' else None,
        'changes': changes,
        'external_consumers': 'unknown',
        'disposition_status': 'pending' if disposition else 'not_applicable',
        'closure_status': 'registered_local_descendants_only',
        'physical_deletion': False,
    }, request


def execute_event(root, event):
    apply_changes(root, event['changes'])
    event['state'] = 'applied'
    event['applied_at'] = datetime.now().astimezone().isoformat()
    atomic_json(event_path(root, event['event_id']), event)


def lock_store(root):
    lock = root / '.organize.lock'
    stream = lock.open('x', encoding='utf-8')
    stream.write('memory_control pid=%d started=%s\n' % (os.getpid(), datetime.now().isoformat()))
    stream.flush()
    os.fsync(stream.fileno())
    return lock, stream


def add_common(parser):
    parser.add_argument('--root', required=True)
    parser.add_argument('--authorization', required=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    apply_parser = sub.add_parser('apply')
    add_common(apply_parser)
    apply_parser.add_argument('--operation', required=True,
                              choices=('withhold', 'restore', 'forget', 'invalidate', 'supersede',
                                       'conflict', 'resolve', 'isolate'))
    apply_parser.add_argument('--id', action='append', default=[])
    apply_parser.add_argument('--owner', required=True)
    apply_parser.add_argument('--scope', required=True)
    apply_parser.add_argument('--event', required=True)
    apply_parser.add_argument('--source', required=True)
    apply_parser.add_argument('--resume-at')
    apply_parser.add_argument('--resume-condition')
    apply_parser.add_argument('--replacement-id')
    apply_parser.add_argument('--to-scope')
    apply_parser.add_argument('--resolution-evidence')

    reconcile_parser = sub.add_parser('reconcile')
    add_common(reconcile_parser)
    reconcile_parser.add_argument('--event', required=True)

    args = parser.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        parser.error('root must exist')
    if not args.authorization.strip():
        parser.error('--authorization must be a nonempty reference')
    if args.command == 'apply' and not all((args.owner.strip(), args.scope.strip(), args.source.strip())):
        parser.error('--owner, --scope, and --source must be nonempty')
    lock = None
    stream = None
    try:
        lock, stream = lock_store(root)
        if args.command == 'apply':
            path = event_path(root, args.event)
            if path.exists():
                previous = json.loads(path.read_text(encoding='utf-8'))
                request = request_payload(args)
                if previous.get('request_fingerprint') != request_fingerprint(request):
                    raise ValueError('event ID already belongs to a different request')
                if previous.get('state') == 'applied':
                    print(json.dumps(previous, ensure_ascii=False))
                    return 0
                raise ValueError('event is prepared but incomplete; run reconcile with the same authorization')
            event, _ = prepare_event(root, args)
            atomic_json(path, event)
            execute_event(root, event)
            print(json.dumps(event, ensure_ascii=False))
            return 0

        path = event_path(root, args.event)
        if not path.is_file():
            raise ValueError('control event not found')
        event = json.loads(path.read_text(encoding='utf-8'))
        if event.get('authorization_reference') != args.authorization:
            raise ValueError('reconcile authorization reference does not match prepared event')
        if event.get('state') == 'applied':
            print(json.dumps(event, ensure_ascii=False))
            return 0
        if event.get('state') != 'prepared':
            raise ValueError('control event has unsupported recovery state')
        execute_event(root, event)
        print(json.dumps(event, ensure_ascii=False))
        return 0
    except FileExistsError:
        print('state=locked; no change applied', file=sys.stderr)
        return 5
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print('control_error: ' + str(exc), file=sys.stderr)
        return 4
    finally:
        if stream:
            stream.close()
        if lock and lock.exists():
            lock.unlink()


if __name__ == '__main__':
    sys.exit(main())
