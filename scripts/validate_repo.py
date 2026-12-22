#!/usr/bin/env python3
"""Validate the packaging design knowledge base (no third-party packages)."""
from __future__ import annotations
import argparse
import csv
import io
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse

if __package__:
    from .check_assets import check_assets
    from .check_full_project import check_full_project, declared_scope, FIELDS, load_csv
else:
    from check_assets import check_assets
    from check_full_project import check_full_project, declared_scope, FIELDS, load_csv

ROOT = Path(__file__).resolve().parent.parent


# ---- Expected skeleton --------------------------------------------------
ROOT_FILES = ['README.md', '导入与更新指南.md', '.gitignore', '.gitattributes']
MODULE_DIRS = [
    '00-包装设计链路', '01-包装类型与结构', '02-包装案例库', '03-包装材料',
    '04-结构与刀版', '05-印刷工艺与表面处理', '06-视觉设计与法规标注',
    '07-视觉风格库', '08-包装评估与测试', '09-法规与标准库',
    '10-项目阶段模板', '99-包装设计项目',
]
EXPECTED = {
    '00-包装设计链路': ['README.md', '01-跨系统协同与调度.md', '02-项目全流程与记录模板.md',
                  '03-验收与经验回写.md', '04-设计规范与数字资产前置原则.md',
                  '05-判型与资料血缘速查.md', '08-白酒全案专项执行规范.md'],
    '01-包装类型与结构': ['README.md'],
    '02-包装案例库': ['README.md'],
    '03-包装材料': ['README.md'],
    '04-结构与刀版': ['README.md', '白酒瓶型与装配接口.md'],
    '05-印刷工艺与表面处理': ['README.md'],
    '06-视觉设计与法规标注': ['README.md'],
    '07-视觉风格库': ['README.md', '个人设计偏好档案.md', '产品效果图与视觉迭代规范.md'],
    '08-包装评估与测试': ['README.md', '视觉设计人工评价表.csv'],
    '09-法规与标准库': ['README.md'],
    '10-项目阶段模板': ['白酒全案交付矩阵.md', '白酒项目版本与验收模板.csv'],
    '99-包装设计项目': ['00-项目索引与建档规范.md', '01-交付清单模板.md',
                  '02-人机协作与提示词日志模板.md'],
}
STAGES = ['01-立项调研', '02-定位与策略', '03-结构设计', '04-视觉设计',
          '05-打样验证', '06-量产跟进', '07-交付复盘']


CASE_FILES = ['00-案例概览与原图来源.md', '01-结构类型分析.md', '02-基础数据集.md',
              '02-基础数据集.csv', '03-材料分析.md', '04-工艺分析.md', '05-视觉编码分析.md',
              '06-法规标注分析.md', '07-评估与打样记录.md', '08-信息归档与回写.md']
FAMILIES = {f'S0{i}' for i in range(1, 8)}
MAIN_LABELS = {f'{i:02}' for i in [*range(1, 10), 11, 12, 17]}
LINK = re.compile(r'!?\[[^\]\n]*\]\(([^)\n]+)\)')


def front(source):
    if not source.startswith('---\n') or '\n---\n' not in source:
        return {}
    return {k.strip(): v.strip().strip('"') for line in source.split('\n---\n', 1)[0].splitlines()
            if ':' in line for k, v in [line.split(':', 1)]}


def validate(root=ROOT):
    root = root.resolve()
    issues = []
    case, mat, structure, score, standard = [root / MODULE_DIRS[i] for i in (2, 3, 4, 8, 9)]

    def require(p):
        if not p.is_file():
            issues.append(f'missing file: {p.relative_to(root)}')

    def read(p):
        try:
            return p.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError) as err:
            issues.append(f'cannot read {p.name}: {err}')
            return ''

    def table(path, fields):
        require(path)
        if not path.is_file():
            return []
        try:
            rows = list(csv.reader(io.StringIO(read(path)), strict=True))
        except csv.Error as err:
            issues.append(f'invalid CSV {path.name}: {err}')
            return []
        if len(rows) < 2 or rows[0] != fields.split():
            issues.append(f'empty or wrong header: {path.name}')
            return []
        data = []
        seen = set()
        for i, row in enumerate(rows[1:], 2):
            if len(row) != len(rows[0]):
                issues.append(f'wrong width: {path.name}:{i}')
                continue
            data.append(dict(zip(rows[0], row)))
            if path.name != '02-人工评估表.csv':
                key = row[1] if path.name == '02-基础数据集.csv' else row[0]
                if not all(c.strip() for c in row) or key in seen:
                    issues.append(f'blank field or duplicate key: {path.name}:{i}')
                seen.add(key)
        return data

    for name in ROOT_FILES + ['scripts/validate_repo.py', 'scripts/recommend_design.py',
                              '.github/workflows/validate-packaging.yml', '10-项目阶段模板/README.md']:
        require(root / name)
    for module, files in EXPECTED.items():
        for name in files:
            require(root / module / name)
    for stage in STAGES:
        require(root / MODULE_DIRS[10] / stage / 'README.md')

    docs = {}
    numbers = {}
    for path in root.rglob('*'):
        if {'.git', '__pycache__', '.venv', '.pytest_cache'} & set(path.relative_to(root).parts):
            continue
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            issues.append(f'check symlink: {rel}')
            continue
        match = re.match(r'^(\d{2})-(?!CASE-)', path.name)
        if match:
            key = (path.parent, match[1])
            if key in numbers and (path.stem != numbers[key][0] or path.is_dir() or numbers[key][1]):
                issues.append(f'duplicate numbering: {rel} vs {numbers[key]}')
            numbers[key] = (path.stem, path.is_dir())
        if not path.is_file():
            continue
        if rel.startswith(MODULE_DIRS[1] + '/') and path.suffix.lower() in {
            '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp', '.tif', '.tiff', '.avif'
        }:
            issues.append(f'image in 01: {rel}')
        if path.suffix.lower() != '.md':
            continue
        docs[path] = src = read(path)
        src = re.sub(r'^[ \t]*(~~~|```)[^\n]*\n.*?^[ \t]*\1[ \t]*$', '', src, flags=re.M | re.S)
        for link in LINK.findall(re.sub(r'`[^`\n]*`', '', src)):
            link = link.strip()
            if not link or link.startswith(('#', '//')) or urlparse(link).scheme:
                continue
            target = (path.parent / unquote(urlparse(link).path)).resolve()
            if not target.is_relative_to(root) or not target.exists():
                issues.append(f'broken or escaping link: {rel} -> {link}')

    index = table(case / '案例索引.csv',
                  'case_id title label_primary topics structure_primary status path')
    registered = set()
    by_id = {r['case_id']: r['structure_primary'] for r in index}
    for row in index:
        cid, label, family = (row[k] for k in ('case_id', 'label_primary', 'structure_primary'))
        parts = row['path'].split('/')
        if (label not in MAIN_LABELS or not re.fullmatch(r'\d{2}-CASE-\d{4}', cid)
                or cid[:2] != label or family not in FAMILIES | {'unknown'}
                or row['status'] not in {'review-needed', 'reviewed'}
                or (family == 'unknown' and row['status'] == 'reviewed')
                or any(t != '-' and not re.fullmatch(r'0[1-9]|1[0-7]', t)
                       for t in row['topics'].split('/'))):
            issues.append(f'case metadata: {cid}')
        if (len(parts) != 4 or not parts[0].startswith(label + '-') or parts[1] != '案例'
                or parts[2] != cid + '-' + row['title'] or parts[3] != CASE_FILES[0]
                or '\\' in row['path'] or not (case / row['path']).resolve().is_relative_to(case)):
            issues.append(f'case path: {cid}')
            continue
        overview = case / row['path']
        registered.add(overview.parent)
        for name in CASE_FILES:
            require(overview.parent / name)
        meta = front(docs.get(overview, ''))
        for k in ('case_id', 'label_primary', 'structure_primary', 'status'):
            if meta.get(k) != row[k]:
                issues.append(f'index mismatch: {cid} {k}')
        if not meta.get('source_url', '').startswith('https://'):
            issues.append(f'case source: {cid}')
        try:
            date.fromisoformat(meta.get('updated', ''))
        except ValueError:
            issues.append(f'case date: {cid}')
        for observation in table(overview.parent / CASE_FILES[3],
                                 'case_id row_id value unit field source_locator qualifier'):
            if observation['case_id'] != cid:
                issues.append(f'observation ID: {cid}')
    for folder in case.glob('*/案例/*'):
        if folder.is_dir() and folder not in registered:
            issues.append(f'unindexed case: {folder.name}')

    for code in sorted(FAMILIES):
        found = list((root / MODULE_DIRS[1]).glob(code[1:] + '-*.md'))
        meta = front(docs.get(found[0], '')) if len(found) == 1 else {}
        try:
            refs = json.loads(meta.get('supporting_cases', 'null'))
        except ValueError:
            refs = None
        if (meta.get('structure_family') != code or not isinstance(refs, list)
                or any(not isinstance(c, str) or by_id.get(c) != code for c in refs)):
            issues.append(f'family or evidence: {code}')
    for r in table(structure / '结构索引.csv', 'struct_id family case_id object confirmed unknowns'):
        if (not re.fullmatch(r'STRUCT-\d{4}', r['struct_id']) or r['family'] not in FAMILIES
                or by_id.get(r['case_id']) != r['family']):
            issues.append(f'structure reference: {r["struct_id"]}')
    for r in table(mat / '材料选型.csv', 'mat_id family parameters candidate_use verify risk'):
        if not re.fullmatch(r'MAT-\d{4}', r['mat_id']):
            issues.append(f'material ID: {r["mat_id"]}')
    for r in table(standard / '标准索引.csv',
                   'std_id code title kind status_at_review effective_date scope source_url checked_at'):
        try:
            checked = date.fromisoformat(r['checked_at'])
            if r['effective_date'] != '待核':
                start = date.fromisoformat(r['effective_date'])
                if (start > checked) != (r['status_at_review'] in {'待实施', '待施行'}):
                    issues.append(f'standard timeline: {r["code"]}')
        except ValueError:
            issues.append(f'standard date: {r["code"]}')
        if not re.fullmatch(r'STD-\d{4}', r['std_id']) or not r['source_url'].startswith('https://'):
            issues.append(f'standard ID or URL: {r["code"]}')

    rubric = table(score / '02-人工评估表.csv',
                   '口径 维度 证据 1分 3分 5分 项目或案例 SKU与版本 目标 人工实评 状态 依据与反例 评估者 日期 改进与复核')
    guide = docs.get(score / 'README.md', '')
    if len(rubric) != 7 or len({r['维度'] for r in rubric}) != 7:
        issues.append('expected seven scoring dimensions')
    for row in rubric:
        cells = list(row.values())
        if (not all(cells[:6]) or cells[0] not in guide or '| ' + ' | '.join(cells[1:6]) + ' |' not in guide
                or any(cells[6:10] + cells[11:]) or cells[10] != '未测试'):
            issues.append(f'score template drift: {cells[1]}')

    project = root / MODULE_DIRS[-1]
    ledger = docs.get(project / EXPECTED[project.name][0], '')
    ids = re.findall(r'^\|\s*(PROJECT-\d{4})\s*\|', ledger, flags=re.M)
    folders = []
    for folder in project.glob('PROJECT-*'):
        if folder.is_dir():
            require(folder / '00-项目说明.md')
            folders.append(folder.name[:12])
            if declared_scope(folder):
                issues.extend(check_full_project(folder))
            if not re.fullmatch(r'PROJECT-\d{4}-.+', folder.name):
                issues.append(f'project folder: {folder.name}')
    if sorted(ids) != sorted(folders) or len(set(ids)) != len(ids):
        issues.append('project ledger mismatch')
    # The specialist template contains field names only, not fabricated project data.
    try:
        template = load_csv(root / '10-项目阶段模板/白酒项目版本与验收模板.csv', FIELDS)
        if template:
            issues.append('full project CSV template must contain no project facts')
    except (OSError, ValueError, csv.Error) as exc:
        issues.append(f'full project CSV template: {exc}')
    try:
        visual_fields = '维度 证据 1分 3分 5分 项目或案例 SKU与版本 人工实评 状态 依据与反例 评估者 日期 改进与复核'.split()
        visual = load_csv(score / '视觉设计人工评价表.csv', visual_fields)
        expected = set('原创性 品牌识别 视觉层级 构成张力 材质可信度 摄影表现 系列一致性 设计延展'.split())
        if len(visual) != 8 or {r['维度'] for r in visual} != expected:
            issues.append('visual rubric dimensions')
        for row in visual:
            if not all(row[k] for k in visual_fields[:5]) or row['状态'] != '未检查' or any(row[k] for k in visual_fields[5:8] + visual_fields[9:]):
                issues.append(f'visual rubric template drift: {row["维度"]}')
    except (OSError, ValueError, csv.Error) as exc:
        issues.append(f'visual rubric CSV: {exc}')
    issues.extend(check_assets(root, index))
    return issues


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', help='Check the delivery completeness of one declared full project ID')
    args = parser.parse_args()
    errors = validate()
    if args.project:
        if not re.fullmatch(r'PROJECT-\d{4}', args.project):
            parser.error('expected PROJECT-xxxx')
        matches = list((ROOT / MODULE_DIRS[-1]).glob(args.project + '-*'))
        if len(matches) != 1 or not declared_scope(matches[0]):
            parser.error('no unique declared full project')
        errors.extend(check_full_project(matches[0], delivery=True))
        errors = list(dict.fromkeys(errors))
    for error in errors:
        print('ERROR:', error)
    if errors:
        raise SystemExit(1)
    print('OK: required files, numbering, local links, cases, diagrams, styles, tables and project ledger.')
