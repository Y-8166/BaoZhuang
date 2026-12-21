#!/usr/bin/env python3
"""Validate the packaging design knowledge base skeleton (no third-party packages)."""
from __future__ import annotations
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
issues: list[str] = []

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
                  '05-判型与资料血缘速查.md'],
    '01-包装类型与结构': ['README.md'],
    '02-包装案例库': ['README.md'],
    '03-包装材料': ['README.md'],
    '04-结构与刀版': ['README.md'],
    '05-印刷工艺与表面处理': ['README.md'],
    '06-视觉设计与法规标注': ['README.md'],
    '07-视觉风格库': ['README.md'],
    '08-包装评估与测试': ['README.md'],
    '09-法规与标准库': ['README.md'],
    '99-包装设计项目': ['00-项目索引与建档规范.md', '01-课程作业提交清单模板.md',
                  '02-人机协作与提示词日志模板.md'],
}
STAGES = ['01-立项调研', '02-定位与策略', '03-结构设计', '04-视觉设计',
          '05-打样验证', '06-量产跟进', '07-交付复盘']

for name in ROOT_FILES:
    if not (ROOT / name).is_file():
        issues.append(f'missing root file: {name}')
for d in MODULE_DIRS:
    if not (ROOT / d).is_dir():
        issues.append(f'missing module directory: {d}')
if not (ROOT / 'scripts').is_dir():
    issues.append('missing scripts/')
if not (ROOT / '.github' / 'workflows').is_dir():
    issues.append('missing .github/workflows/')

for module, files in EXPECTED.items():
    actual = sorted(p.name for p in (ROOT / module).iterdir() if p.is_file())
    if actual != sorted(files):
        issues.append(f'{module}: expected {sorted(files)}, got {actual}')

stage_root = ROOT / '10-项目阶段模板'
stage_dirs = sorted(p.name for p in stage_root.iterdir() if p.is_dir())
if stage_dirs != sorted(STAGES):
    issues.append(f'10/ stages expected {sorted(STAGES)}, got {stage_dirs}')
for s in STAGES:
    if not (stage_root / s / 'README.md').is_file():
        issues.append(f'missing stage README: 10/{s}/README.md')

scripts = sorted(p.name for p in (ROOT / 'scripts').iterdir() if p.is_file())
if scripts != ['recommend_design.py', 'validate_repo.py']:
    issues.append(f'scripts/ expected the two validators, got {scripts}')
workflows = sorted(p.name for p in (ROOT / '.github' / 'workflows').iterdir() if p.is_file())
if workflows != ['validate-packaging.yml']:
    issues.append(f'workflow mismatch: {workflows}')

# ---- Numbering uniqueness within each parent directory ------------------
for path in [ROOT, *[p for p in ROOT.rglob('*') if p.is_dir() and '.git' not in p.parts]]:
    seen: dict[str, str] = {}
    for child in path.iterdir():
        prefix = child.name[:2]
        if re.fullmatch(r'\d{2}', prefix):
            if prefix in seen and seen[prefix] != child.name:
                issues.append(f'duplicate numbering in {path.relative_to(ROOT) or "."}: '
                             f'{seen[prefix]} vs {child.name}')
            seen.setdefault(prefix, child.name)

# ---- No images inside the structural taxonomy ---------------------------
for p in (ROOT / '01-包装类型与结构').rglob('*'):
    if p.is_file() and p.suffix.lower() in {'.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp'}:
        issues.append(f'image not allowed in 01/: {p.relative_to(ROOT)}')

# ---- Relative markdown links must resolve inside the repository ---------
pattern = re.compile(r'!?\[[^\]\n]*\]\(([^\)\n]+)\)')
for f in sorted(ROOT.rglob('*.md')):
    src = f.read_text(encoding='utf-8')
    src = re.sub(r'^\s*(```|~~~)[\s\S]*?^\s*\1[^\n]*(?:\n|$)', '', src, flags=re.MULTILINE)
    src = re.sub(r'`[^`\n]*`', '', src)
    for link in pattern.findall(src):
        link = link.strip()
        if not link or link.startswith('#'):
            continue
        scheme = urlparse(link).scheme.lower()
        if scheme or link.startswith('//') or link.startswith('mailto:'):
            continue
        pure = unquote(link.split('#', 1)[0].split('?', 1)[0])
        target = (f.parent / pure).resolve()
        if not target.is_relative_to(ROOT.resolve()):
            issues.append(f'link escapes repository: {f.relative_to(ROOT)} -> {link}')
        elif not target.exists():
            issues.append(f'broken link: {f.relative_to(ROOT)} -> {link}')

if issues:
    for i in issues:
        print('ERROR:', i)
    sys.exit(1)
md_count = sum(1 for _ in ROOT.rglob('*.md'))
print(f'OK: {md_count} markdown documents, skeleton complete, numbering unique, '
      'no broken local links, no images in 01/.')
