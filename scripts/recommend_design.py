#!/usr/bin/env python3
"""Cross-system candidate router for packaging design tasks (self-testable)."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ROUTES: dict[tuple[str, ...], str] = {
    ('立项', '调研', '受众', '场景', '选题'): '10-项目阶段模板/01-立项调研/README.md',
    ('定位', '策略', '来源', '许可'): '10-项目阶段模板/02-定位与策略/README.md',
    ('结构', '盒型', '盒底', '刀版', '展开图', '公差'): '04-结构与刀版/README.md',
    ('判型', '分类', '类型'): '01-包装类型与结构/README.md',
    ('材料', '纸张', '玻璃', '金属', '薄膜', '复合', '内衬'): '03-包装材料/README.md',
    ('印刷', '工艺', '烫金', '击凸', 'uv', '覆膜', '专色', '柔印', '丝印', '凹印'):
        '05-印刷工艺与表面处理/README.md',
    ('视觉', '品牌', '字体', '色彩', '版式', '插画', '条码'): '06-视觉设计与法规标注/README.md',
    ('法规', '标注', '标签', 'gb 7718', 'gb 28050', '合规', '标准'): '09-法规与标准库/README.md',
    ('风格', 'style'): '07-视觉风格库/README.md',
    ('评估', '评分', '打样', '测试', '货架', '运输'): '08-包装评估与测试/README.md',
    ('项目', '台账', '建档'): '99-包装设计项目/00-项目索引与建档规范.md',
}


def recommend(query: str) -> list[str]:
    text = query.lower()
    hits = [target for keys, target in ROUTES.items()
            if any(k in text for k in keys)]
    # De-duplicate while preserving order.
    return list(dict.fromkeys(hits))


def self_test() -> None:
    cases = {
        '白酒礼盒的刀版和盒型结构': '04-结构与刀版/README.md',
        '食品标签强制标注合规': '09-法规与标准库/README.md',
        '软包装复合材料选型': '03-包装材料/README.md',
        '新包装项目如何建档': '99-包装设计项目/00-项目索引与建档规范.md',
    }
    for query, expected in cases:
        got = recommend(query)
        assert expected in got, f'{query!r}: expected {expected}, got {got}'
        for ref in got:
            assert (ROOT / ref).is_file(), f'missing route target: {ref}'
    print(f'OK: router self-test passed ({len(cases)} cases, {len(ROUTES)} routes).')


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        self_test()
    else:
        query = ' '.join(a for a in sys.argv[1:] if a != '--self-test')
        if not query:
            print('usage: python recommend_design.py [--self-test] <task description>')
            sys.exit(1)
        for ref in recommend(query):
            print(ref)
