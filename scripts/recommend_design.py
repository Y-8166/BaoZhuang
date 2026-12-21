#!/usr/bin/env python3
"""按关键词定位方法及有来源的研究案例，不替代人工判型。"""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASE = ROOT / '02-包装案例库'
ROUTES = [
    ('流程 关口 门禁 变更 验收', '00-包装设计链路/02-项目全流程与记录模板.md', '确定交付级别和放行证据'),
    ('立项 调研 受众 选题 场景', '10-项目阶段模板/01-立项调研/README.md', '定义 SKU、任务与渠道'),
    ('定位 策略 许可 来源', '10-项目阶段模板/02-定位与策略/README.md', '比较同口径候选并核实来源'),
    ('判型 分类 类型 结构 拆解', '01-包装类型与结构/README.md', '按部件和成型依据判型'),
    ('案例 竞品 参考 研究', '02-包装案例库/README.md', '先查来源与证据范围'),
    ('材料 纸 玻璃 金属 塑料 薄膜 复合 内衬 酒 瓶 食品 接触 软包 阻隔 内托 纸包 盖垫 环保', '03-包装材料/README.md', '核对接触路径和材料证据'),
    ('结构 盒 瓶 酒 盖 袋 软包 内托 刀版 展开图 公差 纸包 瓦楞 密封', '04-结构与刀版/README.md', '检查成型、接口和极限尺寸'),
    ('印刷 印前 工艺 烫 击凸 uv 覆膜 专色 柔印 丝印 凹印 色差 成本 报价 量产 磨砂', '05-印刷工艺与表面处理/README.md', '按基材、数量与签样条件询价'),
    ('视觉 品牌 字体 色彩 版式 插画 条码 标签 标注 礼盒 sku 货架', '06-视觉设计与法规标注/README.md', '逐面检查识别与文案'),
    ('风格 style 母版', '07-视觉风格库/README.md', '分离固定关系与可调参数'),
    ('评估 评分 打样 测试 货架 运输 堆码 密封 快递 量产 跌落', '08-包装评估与测试/README.md', '分开记录人工评价与验证'),
    ('法规 标注 标签 条码 gb 合规 标准 酒 食品 接触 过度包装 茶叶 营养', '09-法规与标准库/README.md', '核对目标市场、产品类别和生效日期'),
    ('项目 台账 建档 归档', '99-包装设计项目/00-项目索引与建档规范.md', '真实项目在 99 登记'),
    ('课程 作业 提交', '99-包装设计项目/01-课程作业提交清单模板.md', '核对交付物与未验证项'),
]


def candidates(query):
    q = query.lower()
    results = []
    for words, path, reason in ROUTES:
        hits = [s for s in words.split() if s in q]
        if hits:
            results.append(dict(path=path, reason=reason, hits=hits))
    with (CASE / '案例索引.csv').open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            keys = [row['case_id'].lower(), row['title'].lower()]
            if row['structure_primary'] != 'unknown':
                keys.append(row['structure_primary'].lower())
            for term in ('可口可乐', '曲线', '瓶', '利乐', '纸包', '无菌', '斜顶', 'apple', 'watch'):
                if term in row['title'].lower():
                    keys.append(term)
            if any(t in q for t in ('白酒', '酒瓶', '酒水')) and row['structure_primary'] == 'S03':
                keys.append('酒')
            if '环保' in q and '13' in row['topics'].split('/'):
                keys.append('环保')
            hits = [k for k in keys if k in q]
            if hits:
                results.append(dict(path=CASE.name + '/' + row['path'], hits=hits,
                                    reason=row['title'] + ' · ' + row['status']
                                    + ' · 仅供类比，须复核适用性'))
    return results or [dict(path='README.md', hits=[], reason='未匹配，请先明确部件、品类或任务')]


def recommend(query):
    return [row['path'] for row in candidates(query)]


def self_test():
    cases = {
        '白酒礼盒的刀版和盒型结构': ['03-', '04-', '06-', '09-', '02-'],
        '食品标签强制标注合规': ['06-', '09-'],
        '软包装复合材料选型': ['03-', '04-'],
        '新包装项目如何建档': ['99-'],
        'GB7718': ['09-'],
        '量产报价': ['05-', '08-'],
        '利乐纸包案例': ['02-包装案例库/02-'],
        'zzzz': ['README.md'],
    }
    for query, prefixes in cases.items():
        found = recommend(query)
        for prefix in prefixes:
            if not any(p.startswith(prefix) for p in found):
                raise AssertionError((query, prefix, found))
    for _, ref, _ in ROUTES:
        if not (ROOT / ref).is_file():
            raise FileNotFoundError(ref)
    print(f'OK: {len(cases)} queries, {len(ROUTES)} routes.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('query', nargs='*')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        self_test()
    elif not args.query:
        parser.error('请输入包装任务或 --self-test')
    else:
        rows = candidates(' '.join(args.query))
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for row in rows:
                print(row['path'])
