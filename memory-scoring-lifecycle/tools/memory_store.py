#!/usr/bin/env python3
"""Small explicit writer for flat seven-library stores. Does not activate rules.

record --input JSON --authorization REFERENCE; hit --id ID --event EVENT
--evidence REFERENCE --authorization REFERENCE; check [--write-health]; reindex.
Writes require explicit caller authorization; a string is an audit trail, not authentication.
All writers share .organize.lock. Failures never claim successful commits. Orphans
after interruption remain evidence and are detected by check; reindex is explicit repair.
"""
import argparse
import contextlib
from datetime import date, datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import memory_recall as R
import memory_organize as O
import next_id as N

LIBS = ('PROFILE', 'WORK', 'DETAIL', 'PITFALL', 'REJECTED', 'DECISION', 'FORGOTTEN')
KINDS = {'fact', 'experience', 'decision', 'preference'}
CONTROL_OPERATIONS = {'withhold', 'restore', 'forget', 'invalidate', 'supersede',
                      'conflict', 'resolve', 'isolate'}
VERSION_FIELDS = ('title', 'triggers', 'content_kind', 'source', 'observed_at',
                  'valid_from', 'valid_until', 'context', 'derived_from', 'derivation')


def atomic(path, text):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix='.memory-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def records(store, lib):
    folder = store / lib
    if not folder.is_dir() or not R.contained(str(folder), str(store)):
        raise ValueError('missing or outside library: ' + lib)
    if any(x.is_dir() for x in folder.iterdir()):
        raise ValueError('nested/custom layout unsupported; use original manual workflow: ' + lib)
    index = folder / 'index.md'
    if index.exists():
        for row in R.parse_index(index.read_text(encoding='utf-8-sig'), str(index), str(store)):
            if Path(row['path']).name != row['path'] or row['path'] != row['id'] + '.md':
                raise ValueError('non-flat index unsupported; no rebuild performed: ' + lib)
    out = []
    for path in sorted(folder.glob('*.md')):
        if path.name == 'index.md':
            continue
        if not R.contained(str(path), str(store)):
            raise ValueError('outside record: ' + str(path))
        _, fm, closed, _ = R.read_body_frontmatter(str(path), {})
        if not fm or not closed or fm.get('_invalid'):
            raise ValueError('invalid/incomplete header: ' + str(path))
        if fm.get('id') != path.stem or not re.fullmatch(r'[a-z]+-\d+', path.stem):
            raise ValueError('id/body mismatch: ' + str(path))
        R.validate_metadata(fm)
        if fm.get('version_id'):
            if fm.get('artifact_id') != fm.get('id'):
                raise ValueError('artifact_id/id mismatch: ' + str(path))
            full_text = path.read_text(encoding='utf-8-sig')
            frontmatter = R.FM_RE.match(full_text)
            full_body = full_text[frontmatter.end():] if frontmatter else ''
            if fm.get('version_id') != payload_version(fm, full_body):
                raise ValueError('version digest mismatch: ' + str(path))
        if fm.get('type', '').upper() != lib and lib != 'FORGOTTEN':
            raise ValueError('type/library mismatch: ' + str(path))
        out.append((path, fm))
    return out


def index_text(items):
    def cell(value):
        return str(value or '').replace('|', '/').replace('\r', ' ').replace('\n', ' ')
    lines = ['| ID | 触发词 | 一句话结论 | 分 | 状态 | 日期 | 有效期 | RT |',
             '|---|---|---|---|---|---|---|---|']
    for path, fm in items:
        vals = [fm.get(k, '') for k in ('id', 'triggers', 'title', 'score', 'status', 'created', 'valid_until', 'root_cause_signature')]
        lines.append('| ' + ' | '.join(map(cell, vals)) + ' |')
    return '\n'.join(lines) + '\n'


def reindex(store, lib):
    atomic(store / lib / 'index.md', index_text(records(store, lib)))


def serialize(fm, body):
    header = '---\n' + ''.join(k + ': ' + json.dumps(v, ensure_ascii=False) + '\n' for k, v in fm.items()) + '---\n'
    if len(header.encode('utf-8')) > R.FM_READ_LIMIT - 20:
        raise ValueError('header exceeds recall budget; shorten metadata and put long evidence in body')
    return header + body.rstrip() + '\n'


def payload_version(fields, body):
    payload = {key: fields.get(key) for key in VERSION_FIELDS if fields.get(key) not in (None, '')}
    payload['body'] = body.rstrip()
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def skill_version():
    skill = Path(__file__).resolve().parent.parent / 'SKILL.md'
    match = re.search(r'^\s*version:\s*([^\s]+)', skill.read_text(encoding='utf-8-sig'), re.M)
    if not match:
        raise ValueError('memory skill version is missing from SKILL.md')
    return match.group(1).strip('"\'')


def validate_input(data):
    required = ('type', 'title', 'triggers', 'score', 'ttl', 'source', 'scope', 'owner', 'content_kind', 'body')
    for key in required:
        if key not in data or data[key] in ('', None):
            raise ValueError('required: ' + key)
    if data['type'].upper() not in LIBS[:-1] or data['content_kind'] not in KINDS:
        raise ValueError('only data memories may be recorded; rules use explicit human approval workflow')
    if data.get('status', 'active') not in ('active', 'draft'):
        raise ValueError('new memory status must be active or draft')
    if data.get('privacy') == 'incognito':
        raise ValueError('incognito requests must exit before record validation')
    if not all(x in data['body'] for x in ('## 一句话结论', '## 适用边界', '## 本质', '## 证据链')):
        raise ValueError('body must contain conclusion, scope, essence and evidence sections')
    R.validate_metadata({'created': date.today().isoformat(), **data, 'status': data.get('status', 'active')})


def resolve_derived_sources(store, data):
    refs = data.get('derived_from') or []
    if isinstance(refs, str):
        refs = [refs]
    if not isinstance(refs, list):
        raise ValueError('derived_from must be a list of record IDs')
    if not refs:
        return []
    by_id = {}
    for lib in LIBS:
        for path, fm in records(store, lib):
            if fm['id'] in by_id:
                raise ValueError('record ID is not unique across store: ' + fm['id'])
            by_id[fm['id']] = (path, fm)
    resolved = []
    seen = set()
    source_contexts = set()
    for ref in refs:
        ident = ref.get('artifact_id') if isinstance(ref, dict) else ref
        if not isinstance(ident, str) or ident not in by_id:
            raise ValueError('derived_from source is missing: ' + str(ident))
        if ident in seen:
            raise ValueError('duplicate derived_from source: ' + ident)
        seen.add(ident)
        _, source = by_id[ident]
        if not source.get('artifact_id') or not source.get('version_id'):
            raise ValueError('derived_from source needs versioned identity: ' + ident)
        if (source.get('owner'), source.get('scope')) != (data.get('owner'), data.get('scope')):
            raise ValueError('derived_from may not cross owner/scope boundaries: ' + ident)
        if source.get('context'):
            source_contexts.add(source['context'])
        if R.norm_status(source.get('status'))[0] not in R.ALLOWED_STATUS:
            raise ValueError('derived_from source is not currently recallable: ' + ident)
        if source.get('isolated') is True:
            data['isolated'] = True
        if isinstance(ref, dict) and ref.get('version_id') not in (None, source['version_id']):
            raise ValueError('derived_from version does not match current source: ' + ident)
        resolved.append({'artifact_id': ident, 'version_id': source['version_id']})
    if len(source_contexts) > 1:
        raise ValueError('derived_from may not merge different context branches')
    if source_contexts:
        source_context = next(iter(source_contexts))
        if data.get('context') not in (None, '', source_context):
            raise ValueError('derived record may not widen its source context')
        data['context'] = source_context
    return resolved


def scope_isolated_by_policy(store, owner, scope):
    event_dir = store / 'reports' / 'control-events'
    if not event_dir.is_dir():
        return False
    for event_file in event_dir.glob('*.json'):
        try:
            event = json.loads(event_file.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError) as exc:
            raise ValueError('isolation policy could not be verified: ' + event_file.name) from exc
        event_id = event.get('event_id')
        expected_name = hashlib.sha256(str(event_id or '').encode('utf-8')).hexdigest() + '.json'
        if not event_id or event_file.name != expected_name:
            raise ValueError('isolation policy event identity could not be verified: ' + event_file.name)
        if event.get('state') != 'applied':
            raise ValueError('isolation policy journal has an incomplete event: ' + event_file.name)
        if (event.get('operation') not in CONTROL_OPERATIONS or not event.get('owner') or
                not event.get('requested_scope') or not event.get('source') or
                not event.get('authorization_reference')):
            raise ValueError('isolation policy event metadata is incomplete: ' + event_file.name)
        if not isinstance(event.get('changes'), list):
            raise ValueError('isolation policy change list is invalid: ' + event_file.name)
        isolated_scope = event.get('isolation_scope')
        if (event.get('operation') == 'isolate' and
                event.get('owner') == owner and isolated_scope and
                (scope == isolated_scope or scope.startswith(isolated_scope.rstrip('/') + '/'))):
            return True
    return False


def check(store):
    errors, count, legacy_identity = [], 0, 0
    identity = {}
    rows = []
    for lib in LIBS:
        try:
            items = records(store, lib)
            count += len(items)
            actual = (store / lib / 'index.md').read_text(encoding='utf-8-sig')
            if actual != index_text(items):
                errors.append(lib + ': index/body drift (explicit reindex available)')
            for path, fm in items:
                rows.append((path, fm))
                if fm.get('id') in identity:
                    errors.append(path.name + ': duplicate ID across libraries')
                identity[fm.get('id')] = fm
                if not fm.get('artifact_id') or not fm.get('version_id'):
                    legacy_identity += 1
                if R.norm_status(fm.get('status'))[0] not in R.ALLOWED_STATUS | R.DROPPED_STATUS - {'unknown'}:
                    errors.append(path.name + ': invalid status')
                for key in ('source', 'scope', 'owner', 'content_kind', 'created'):
                    if not fm.get(key):
                        errors.append(path.name + ': missing ' + key)
                if fm.get('content_kind') not in KINDS:
                    errors.append(path.name + ': rule content may not be auto-activated')
                R.effective_score(fm)
        except (OSError, ValueError) as e:
            errors.append(str(e))
    edges = {}
    for path, fm in rows:
        refs = fm.get('derived_from') or []
        if isinstance(refs, str):
            refs = [refs]
        parent_ids = []
        parent_contexts = set()
        for ref in refs:
            if not isinstance(ref, dict):
                errors.append(path.name + ': unversioned derived_from reference')
                continue
            ident = ref.get('artifact_id')
            source = identity.get(ident)
            if not source:
                errors.append(path.name + ': derived_from target missing: ' + str(ident))
                continue
            if ref.get('version_id') != source.get('version_id'):
                errors.append(path.name + ': derived_from version mismatch: ' + str(ident))
            if (fm.get('owner'), fm.get('scope')) != (source.get('owner'), source.get('scope')):
                errors.append(path.name + ': derived_from owner/scope mismatch: ' + str(ident))
            if source.get('context'):
                parent_contexts.add(source['context'])
            parent_ids.append(ident)
        if len(parent_contexts) > 1:
            errors.append(path.name + ': derived_from merges distinct context branches')
        if parent_contexts and fm.get('context') != next(iter(parent_contexts)):
            errors.append(path.name + ': derived_from context mismatch')
        edges[fm.get('id')] = parent_ids
    visiting, visited = set(), set()

    def visit(ident):
        if ident in visiting:
            errors.append('derived_from cycle detected at ' + str(ident))
            return
        if ident in visited:
            return
        visiting.add(ident)
        for parent in edges.get(ident, []):
            visit(parent)
        visiting.remove(ident)
        visited.add(ident)

    for ident in edges:
        visit(ident)
    event_dir = store / 'reports' / 'control-events'
    if event_dir.is_dir():
        for event_file in event_dir.glob('*.json'):
            try:
                event = json.loads(event_file.read_text(encoding='utf-8'))
                if not isinstance(event, dict):
                    errors.append(event_file.name + ': control event must be a JSON object')
                    continue
                if event.get('state') != 'applied':
                    errors.append(event_file.name + ': control event needs reconciliation')
                event_id = event.get('event_id')
                expected_name = hashlib.sha256(str(event_id or '').encode('utf-8')).hexdigest() + '.json'
                if not event_id or event_file.name != expected_name:
                    errors.append(event_file.name + ': control event filename/id mismatch')
                if (event.get('operation') not in CONTROL_OPERATIONS or not event.get('owner') or
                        not event.get('requested_scope') or not event.get('source') or
                        not event.get('authorization_reference')):
                    errors.append(event_file.name + ': required control event metadata is missing')
                changes = event.get('changes')
                if not isinstance(changes, list):
                    errors.append(event_file.name + ': control event changes must be a list')
                    changes = []
                for change in changes:
                    if not isinstance(change, dict) or not change.get('artifact_id'):
                        errors.append(event_file.name + ': invalid control change entry')
                        continue
                    ident = change.get('artifact_id')
                    current = identity.get(ident)
                    if current is None:
                        errors.append(event_file.name + ': control target is missing: ' + str(ident))
                        continue
                    if change.get('version_id') and current.get('version_id') != change.get('version_id'):
                        errors.append(event_file.name + ': control target version drift: ' + str(ident))
                    after = change.get('after')
                    if not isinstance(after, dict):
                        errors.append(event_file.name + ': control change after state must be an object')
                        continue
                    for key, expected_value in after.items():
                        if current.get(key) != expected_value:
                            errors.append(event_file.name + ': control state drift at %s:%s' % (ident, key))
                if event.get('operation') == 'isolate' and event.get('state') == 'applied':
                    affected_ids = event.get('affected_ids')
                    if not isinstance(affected_ids, list):
                        errors.append(event_file.name + ': isolation affected_ids must be a list')
                        continue
                    for ident in affected_ids:
                        isolated_record = identity.get(ident)
                        if (not isolated_record or isolated_record.get('isolated') is not True or
                                isolated_record.get('scope') != event.get('isolation_scope')):
                            errors.append(event_file.name + ': isolation propagation mismatch: ' + ident)
            except (OSError, UnicodeError, ValueError, TypeError, AttributeError) as exc:
                errors.append(event_file.name + ': invalid control event: ' + str(exc))
    return {'checked_at': datetime.now().astimezone().isoformat(), 'records': count,
            'status': 'red' if errors else 'green', 'errors': errors,
            'legacy_records_without_version_identity': legacy_identity,
            'disposition_readiness': 'local lineage is checked, external consumers and physical disposal need separate inventory and acceptance',
            'scope': 'structural validity only; factual truth and rule authorization require human/context review'}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('command', choices=('record', 'hit', 'check', 'reindex'))
    ap.add_argument('--root', required=True)
    ap.add_argument('--input')
    ap.add_argument('--id')
    ap.add_argument('--event')
    ap.add_argument('--evidence')
    ap.add_argument('--authorization')
    ap.add_argument('--library', choices=LIBS)
    ap.add_argument('--write-health', action='store_true')
    ap.add_argument('--incognito', action='store_true', help='record no memory and do not read --input')
    ap.add_argument('--principal-owner', help='optional exact owner filter for scoped writes')
    ap.add_argument('--allowed-scope', action='append', default=[], help='exact allowed scope; repeatable')
    args = ap.parse_args()
    store = Path(args.root).resolve()
    if not store.is_dir():
        ap.error('root must exist')
    if args.command == 'record' and args.incognito:
        print(json.dumps({'state': 'incognito', 'persisted': False, 'read_input': False,
                          'authority': 'no memory was written'}, ensure_ascii=False))
        return 0
    if args.incognito and args.command != 'record':
        ap.error('--incognito is valid only with the record command')
    if bool(args.principal_owner) != bool(args.allowed_scope):
        ap.error('--principal-owner and at least one --allowed-scope must be supplied together')
    mutation = args.command != 'check' or args.write_health
    if args.command != 'check' and not args.authorization:
        ap.error('mutation requires an explicit authorization reference from the caller')
    lock = None
    lock_owned = False
    try:
        if mutation:
            # Never steal a lock from a live writer based only on age.
            lock = store / '.organize.lock'
            with lock.open('x', encoding='utf-8') as f:
                lock_owned = True
                f.write('memory_store pid=%d started=%s\n' % (os.getpid(), datetime.now().isoformat()))
        if args.command == 'record':
            if not args.input:
                ap.error('--input required')
            data = json.loads(Path(args.input).read_text(encoding='utf-8-sig'))
            if data.get('privacy') == 'incognito':
                print(json.dumps({'state': 'incognito', 'persisted': False, 'read_input': True,
                                  'authority': 'no memory was written'}, ensure_ascii=False))
                return 0
            data['derived_from'] = resolve_derived_sources(store, data)
            if scope_isolated_by_policy(store, data.get('owner'), data.get('scope')):
                data['isolated'] = True
            if data['derived_from']:
                declared_method = data.get('derivation_method') or data.get('derivation') or 'manual'
                if not isinstance(declared_method, str):
                    raise ValueError('derivation_method must be a short text value')
                data['derivation'] = {'tool': 'memory_store.record',
                                      'skill_version': skill_version(),
                                      'method': declared_method}
                data.pop('derivation_method', None)
            validate_input(data)
            if args.principal_owner and data['owner'] != args.principal_owner:
                raise ValueError('record owner does not match --principal-owner')
            if args.allowed_scope and data['scope'] not in args.allowed_scope:
                raise ValueError('record scope is outside --allowed-scope')
            lib = data['type'].upper()
            # Validate existing files before obtaining a new ID or replacing any index.
            records(store, lib)
            with contextlib.redirect_stdout(io.StringIO()):
                stats = N.report_lib(str(store), lib, str(store / lib), True, N.claim_ids(str(store)))
            if stats['red'] or stats['void'] or not stats['claimed']:
                raise ValueError('ID allocator did not approve allocation')
            ident, today = stats['claimed'], date.today().isoformat()
            fm = {k: v for k, v in data.items() if k != 'body'}
            fm.update(id=ident, artifact_id=ident, created=today,
                      observed_at=data.get('observed_at') or today, last_decay_at=today,
                      strength=0, status=data.get('status', 'active'), authorized_by=args.authorization)
            fm['version_id'] = payload_version(fm, data['body'])
            path = store / lib / (ident + '.md')
            content = serialize(fm, data['body'])
            with path.open('x', encoding='utf-8', newline='\n') as f:
                f.write(content)
            reindex(store, lib)
            print(json.dumps({'state': 'recorded', 'id': ident, 'path': str(path), 'authority': 'evidence_only'}, ensure_ascii=False))
        elif args.command == 'hit':
            if not args.id or not args.event or not args.evidence:
                ap.error('hit requires --id --event --evidence; browsing alone is not actual use')
            found = [(lib, p, fm) for lib in LIBS[:-1] for p, fm in records(store, lib) if fm['id'] == args.id]
            if len(found) != 1:
                raise ValueError('ID must resolve exactly once')
            lib, path, fm = found[0]
            if R.norm_status(fm.get('status'))[0] not in R.ALLOWED_STATUS:
                raise ValueError('inactive record cannot receive a hit')
            vu = R.parse_iso(fm.get('valid_until'))
            if vu and vu < date.today():
                raise ValueError('expired record requires explicit content review, not a hit')
            events_dir = store / '.hit_events'
            events_dir.mkdir(exist_ok=True)
            event_key = __import__('hashlib').sha256((args.id + '\0' + args.event).encode()).hexdigest()
            event_path = events_dir / (event_key + '.json')
            if event_path.exists():
                raise ValueError('event already reserved/applied; inspect audit before retry, never double count')
            atomic(event_path, json.dumps({'id': args.id, 'event': args.event, 'evidence': args.evidence,
                   'authorization': args.authorization, 'state': 'reserved'}, ensure_ascii=False))
            v, _ = R.effective_score(fm)
            if v is None or v <= 0:
                raise ValueError('missing or decayed score requires review before reinforcement')
            fm.update(score=min(100, v + 2), strength=min(10, float(fm.get('strength', 0)) + 1),
                      last_hit=date.today().isoformat(), last_decay_at=date.today().isoformat())
            text = path.read_text(encoding='utf-8')
            # Preserve unknown metadata and exact YAML body; change only four scoring fields.
            for key in ('score', 'strength', 'last_hit', 'last_decay_at'):
                value = json.dumps(fm[key], ensure_ascii=False)
                match = R.FM_RE.match(text)
                header = match.group(1)
                pattern = r'^' + key + r'\s*:[^\n]*$'
                if re.search(pattern, header, re.M):
                    header = re.sub(pattern, lambda _: key + ': ' + value, header, flags=re.M)
                else:
                    header += '\n' + key + ': ' + value
                text = '---\n' + header + '\n---\n' + text[match.end():]
            if len(R.FM_RE.match(text).group(0).encode('utf-8')) > R.FM_READ_LIMIT - 20:
                raise ValueError('updated header exceeds recall budget')
            atomic(path, text)
            reindex(store, lib)
            atomic(event_path, json.dumps({'id': args.id, 'event': args.event, 'evidence': args.evidence,
                   'authorization': args.authorization, 'state': 'applied'}, ensure_ascii=False))
            print(json.dumps({'state': 'reinforced', 'id': args.id, 'score': fm['score'], 'status': fm['status']}))
        elif args.command == 'reindex':
            libs = [args.library] if args.library else LIBS
            for lib in libs:
                records(store, lib)
            for lib in libs:
                reindex(store, lib)
            print(json.dumps({'state': 'reindexed', 'libraries': list(libs)}))
        else:
            result = check(store)
            if args.write_health:
                (store / 'reports').mkdir(exist_ok=True)
                atomic(store / 'reports/health.json', json.dumps(result, ensure_ascii=False, indent=2))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 1 if result['errors'] else 0
        return 0
    except FileExistsError:
        # A pre-existing lock belongs to another writer and must remain intact.
        print('state=locked_or_collision; no success claimed', file=sys.stderr)
        return 5
    except (OSError, ValueError) as e:
        print('state=write_or_validation_error: ' + str(e), file=sys.stderr)
        return 4
    finally:
        if lock_owned:
            lock.unlink(missing_ok=True)


if __name__ == '__main__':
    sys.exit(main())
