"""Validate declared full-baijiu manifests; never infer physical or human approval."""
import csv
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

FIELDS = 'sku role_id level status structure_version visual_version deliverable source_ref evidence_ref reviewer checked_at notes'.split()
ROLES = set('product bottle closure decoration insert box_a box_b transport photography sources risks'.split())
LEVEL_ROLES = {'课程概念': ROLES, '实样研究': ROLES | {'sample_evidence'},
               '商业量产': ROLES | {'sample_evidence', 'production_evidence'}}
STATES = {'未检查', '已产出', '通过', '不通过', '不适用'}
MANIFEST = '白酒全案清单.csv'
GATES = '门禁记录.csv'
GATE_FIELDS = 'gate_id sku structure_version visual_version check_result evidence_ref reviewer checked_at notes'.split()


def load_csv(path, fields):
    with path.open(encoding='utf-8-sig', newline='') as f:
        r = csv.DictReader(f, strict=True)
        if r.fieldnames != fields:
            raise ValueError('wrong header')
        rows = list(r)
        if any(None in row or any(v is None for v in row.values()) for row in rows):
            raise ValueError('wrong row width')
        return rows


def locator(value, folder):
    if value.startswith('private:'):
        return bool(value[8:].strip())  # private records are locators, not verified bytes
    if value.startswith('https://'):
        return bool(urlparse(value).hostname)
    try:
        p = (folder / value).resolve()
        return bool(value) and p.is_relative_to(folder.resolve()) and p.is_file()
    except (OSError, ValueError):
        return False


def valid_date(value):
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def project_meta(folder):
    p = folder / '00-项目说明.md'
    if not p.is_file():
        return {}
    text = p.read_text(encoding='utf-8-sig')
    if not text.startswith('---\n') or '\n---\n' not in text:
        return {}
    return {k.strip(): v.strip() for line in text.split('\n---\n', 1)[0].splitlines()
            if ':' in line for k, v in [line.split(':', 1)]}


def declared_scope(folder):
    return project_meta(folder).get('scope') == '白酒全案' or (folder / MANIFEST).exists()


def check_full_project(folder, delivery=False):
    """Return integrity errors, plus unfulfilled delivery roles if delivery=True."""
    errors, gaps = [], []
    prefix = folder.name
    meta = project_meta(folder)
    def err(msg):
        errors.append(f'full project {prefix}: {msg}')
    def gap(msg):
        gaps.append(f'full project {prefix}: {msg}')

    try:
        rows = load_csv(folder / MANIFEST, FIELDS)
    except (OSError, ValueError, csv.Error) as e:
        return [f'full project {prefix}: {MANIFEST}: {e}']
    pairs, grouped = set(), {}
    for row in rows:
        sku, role, level, state = (row[k] for k in ('sku', 'role_id', 'level', 'status'))
        key = (sku, role)
        if not sku or level not in LEVEL_ROLES or role not in (ROLES | {'sample_evidence','production_evidence'}) or state not in STATES:
            err(f'invalid role/status {key}')
            continue
        if role not in LEVEL_ROLES[level]:
            err(f'role outside declared level {key}')
        if key in pairs:
            err(f'duplicate role {key}')
        pairs.add(key)
        grouped.setdefault(sku, []).append(row)
        if not row['structure_version'] or not row['visual_version']:
            err(f'missing version {key}')
        if state in {'已产出','通过'}:
            if not row['deliverable'] or not locator(row['source_ref'], folder):
                err(f'missing deliverable/source {key}')
        if state in {'通过','不适用'}:
            if not row['reviewer'] or row['reviewer'].lower() in {'ai','assistant','呱呱','待核','-'} or not valid_date(row['checked_at']):
                err(f'missing human signoff {key}')
        if state == '通过' and not locator(row['evidence_ref'], folder):
            err(f'pass without evidence {key}')
        if state == '不适用' and not row['notes'].strip():
            err(f'not applicable without reason {key}')
        if state in {'未检查','不通过'}:
            if not row['notes'].strip():
                err(f'missing gap reason {key}')
            gap(f'unfulfilled role {key}: {state}')
    declared = set(meta.get('sku_ids', '').split())
    if meta.get('scope') != '白酒全案' or not declared:
        err('missing scope or sku_ids in project metadata')
    if meta.get('status') in {'已交付', '量产中'}:
        delivery = True
    if not grouped:
        gap('no SKU/role rows')
    for sku in sorted(declared - set(grouped)):
        gap(f'missing declared SKU {sku}')
    for sku in sorted(set(grouped) - declared):
        err(f'undeclared SKU {sku}')
    for sku, sku_rows in grouped.items():
        levels = {r['level'] for r in sku_rows}
        versions = {(r['structure_version'], r['visual_version']) for r in sku_rows}
        if len(levels) != 1 or len(versions) != 1:
            err(f'version or level drift {sku}')
        required = set().union(*(LEVEL_ROLES[l] for l in levels))
        actual = {r['role_id'] for r in sku_rows}
        for role in sorted(required - actual):
            gap(f'missing role {sku}/{role}')
        for row in sku_rows:
            if row['role_id'] in {'sample_evidence','production_evidence'} and row['status'] != '通过':
                gap(f'physical evidence not approved {sku}/{row["role_id"]}')

    try:
        gates = load_csv(folder / GATES, GATE_FIELDS)
    except (OSError, ValueError, csv.Error) as e:
        err(f'{GATES}: {e}')
        gates = []
    seen, status = set(), {}
    for g in gates:
        sku, gate, result = g['sku'], g['gate_id'], g['check_result']
        key = (sku, gate)
        if sku not in grouped or gate not in {f'G{i:02}' for i in range(1,9)} or result not in {'未检查','通过','不通过','不适用'} or key in seen:
            err(f'invalid gate {key}')
            continue
        seen.add(key)
        status[key] = result
        current = grouped[sku][0]
        if (g['structure_version'],g['visual_version']) != (current['structure_version'],current['visual_version']):
            err(f'gate version drift {key}')
        if result in {'通过','不适用'}:
            if not g['reviewer'] or g['reviewer'].lower() in {'ai','assistant','呱呱','待核','-'} or not valid_date(g['checked_at']) or not locator(g['evidence_ref'],folder):
                err(f'gate approval without evidence/signoff {key}')
            if result == '不适用' and not g['notes'].strip():
                err(f'gate not applicable without reason {key}')
        if result == '通过' and current['level'] == '课程概念' and gate in {'G05','G07','G08'}:
            err(f'concept cannot pass physical gate {key}')
    for sku, sku_rows in grouped.items():
        for i in range(1,9):
            k=(sku, f'G{i:02}')
            if k not in seen:
                gap(f'missing gate {k}')
            elif sku_rows[0]['level'] == '商业量产' and status[k] not in {'通过','不适用'}:
                gap(f'production gate not approved {k}')
        for gate in ('G05','G07','G08'):
            if status.get((sku,gate)) == '通过':
                prev = {'G05':'G04','G07':'G05','G08':'G07'}[gate]
                if status.get((sku,prev)) != '通过':
                    err(f'gate sequence {sku}/{gate}')
    return errors + (gaps if delivery else [])
