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
    ('rte ste 反插 同向插口 正插 套筒 托盘 展开图 刀版 dxf svg 白样', '04-结构与刀版/教学刀版/README.md', '查看纸样，导出分层 SVG 或 DXF'),
    ('夜色植绘 深色植物 botanical-night', '07-视觉风格库/botanical-night@v1/README.md', '深底与植物轮廓研究'),
    ('白底色标 系列识别 white-index', '07-视觉风格库/white-index@v1/README.md', '类别色与图标研究'),
    ('印刷 印前 工艺 烫 击凸 uv 覆膜 专色 柔印 丝印 凹印 色差 成本 报价 量产 磨砂', '05-印刷工艺与表面处理/README.md', '按基材、数量与签样条件询价'),
    ('视觉 品牌 字体 色彩 版式 插画 条码 标签 标注 礼盒 sku 货架', '06-视觉设计与法规标注/README.md', '逐面检查识别与文案'),
    ('效果图 渲染 摄影 机位 材质探索', '07-视觉风格库/产品效果图与视觉迭代规范.md', '锁定主体与单变量视觉比较'),
    ('设计习惯 个人审美 个人风格', '07-视觉风格库/个人设计偏好档案.md', '按项目启用，保留本次确认项'),
    ('视觉评分 审美评价 画面质审', '08-包装评估与测试/视觉设计人工评价表.csv', '独立人工视觉评价，不放行工程'),
    ('风格 style 母版', '07-视觉风格库/README.md', '分离固定关系与可调参数'),
    ('评估 评分 打样 测试 货架 运输 堆码 密封 快递 量产 跌落', '08-包装评估与测试/README.md', '分开记录人工评价与验证'),
    ('白酒标签 酒标 白酒标志 10346 7718 100号 12904', '09-法规与标准库/白酒标签与包装专项核验.md', '白酒身份、标签版本、最小销售单元与储运标志'),
    ('法规 标注 标签 条码 gb 合规 标准 酒 食品 接触 过度包装 茶叶 营养', '09-法规与标准库/README.md', '核对目标市场、产品类别和生效日期'),
    ('项目 台账 建档 归档', '99-包装设计项目/00-项目索引与建档规范.md', '真实项目在 99 登记'),
    ('课程 作业 提交 交付', '99-包装设计项目/01-交付清单模板.md', '核对交付物与未验证项'),
]


FULL_ROUTES = [
    ('00-包装设计链路/08-白酒全案专项执行规范.md', '专项合同与七阶段'),
    ('00-包装设计链路/02-项目全流程与记录模板.md', '原门禁和回退规则'),
    ('10-项目阶段模板/01-立项调研/README.md', '目标受众、SKU 与范围'),
    ('10-项目阶段模板/02-定位与策略/README.md', '主题与两案选择依据'),
    ('02-包装案例库/README.md', '公开研究案例与证据'),
    ('03-包装材料/README.md', '材料及食品接触证据'),
    ('04-结构与刀版/白酒瓶型与装配接口.md', '瓶、盖、托、盒及运输接口'),
    ('04-结构与刀版/README.md', '尺寸链及刀版'),
    ('06-视觉设计与法规标注/README.md', '逐面信息与品牌'),
    ('07-视觉风格库/个人设计偏好档案.md', '按需启用个人偏好'),
    ('07-视觉风格库/风格档案模板.md', 'VSCF 风格取样与锁定'),
    ('07-视觉风格库/产品效果图与视觉迭代规范.md', '效果图质审'),
    ('05-印刷工艺与表面处理/README.md', 'CMF、工艺与签样'),
    ('08-包装评估与测试/视觉设计人工评价表.csv', '视觉人工评价'),
    ('08-包装评估与测试/03-实样与运输验证.md', '实样、运输及门禁证据'),
    ('09-法规与标准库/README.md', '合规核查'),
    ('09-法规与标准库/白酒标签与包装专项核验.md', '白酒标签标志、容器、外盒、运输及适用性'),
    ('10-项目阶段模板/白酒全案交付矩阵.md', '必查角色与级别'),
    ('10-项目阶段模板/白酒项目版本与验收模板.csv', '部件清单与版本证据'),
    ('99-包装设计项目/00-项目索引与建档规范.md', '真实项目登记'),
    ('99-包装设计项目/01-交付清单模板.md', '交付清点和遗留项'),
]
FULL_ROLES = ['product', 'bottle', 'closure', 'decoration', 'insert',
              'box_a', 'box_b', 'transport', 'photography', 'sources', 'risks']


def is_baijiu_full(q):
    # Explicit scope limits take precedence over a mention of the parent project.
    if any(x in q for x in ('仅', '只改', '只做', '只要', '单项', '更换瓶盖颜色')):
        return False
    liquor = any(x in q for x in ('白酒', '井序', '酒瓶', '古井', '贡酒'))
    complete = any(x in q for x in ('全案', '完整产品', '整套包装', '双方案'))
    return liquor and complete


def candidates(query):
    q = query.lower()
    results = []
    if is_baijiu_full(q):
        level = next((v for v in ('商业量产', '实样研究', '课程概念') if v in q), '待确认')
        roles = FULL_ROLES + (['sample_evidence'] if level in ('实样研究', '商业量产') else []) + (
            ['production_evidence'] if level == '商业量产' else [])
        results = [dict(path=path, reason=reason, hits=['白酒全案']) for path, reason in FULL_ROUTES]
        results[0].update(scope='白酒全案', level=level, required_roles=roles)
    elif any(x in q for x in ('更换瓶盖颜色', '仅瓶身效果图', '瓶身效果图', '瓶盖颜色')):
        # The visual modification route is deliberately bounded, not a full project.
        results = [
            dict(path='07-视觉风格库/产品效果图与视觉迭代规范.md', reason='局部改动，保留原瓶型、视角及未指定参数', hits=['局部视觉']),
            dict(path='07-视觉风格库/个人设计偏好档案.md', reason='锁定参考和变更范围', hits=['局部视觉'])]
        return results
    for words, path, reason in ROUTES:
        hits = [s for s in words.split() if (s in q.split() if s == 'ste' else s in q)]
        if hits and not any(row['path'] == path for row in results):
            results.append(dict(path=path, reason=reason, hits=hits))
    with (CASE / '案例索引.csv').open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            keys = [row['case_id'].lower(), row['title'].lower()]
            if row['structure_primary'] != 'unknown':
                keys.append(row['structure_primary'].lower())
            for term in ('可口可乐', '曲线', '瓶', '利乐', '纸包', '无菌', '斜顶', 'apple', 'watch',
                         'vox', '茶', '磁吸', '护肤', '吸嘴', '补充', '易揭', '金枪鱼', '海鲜',
                         '托盘', 'teabox', 'nana', 'nemah', 'nēmah', '反插', '色标'):
                if term in row['title'].lower():
                    keys.append(term)
            synonyms = {'S01': ['折叠盒'], 'S02': ['硬盒'], 'S04': ['金属罐'],
                        'S05': ['自立袋', '软包'], 'S06': ['纸托']}
            keys.extend(synonyms.get(row['structure_primary'], []))
            if row['case_id'] == '03-CASE-0001':
                keys.append('rte')
            if row['case_id'] == '04-CASE-0001':
                keys.append('nemah')
            if any(t in q for t in ('白酒', '酒瓶', '酒水')) and row['structure_primary'] == 'S03':
                keys.append('酒')
            if '环保' in q and '13' in row['topics'].split('/'):
                keys.append('环保')
            hits = list(dict.fromkeys(k for k in keys if k in q))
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
        '反插茶盒 RTE': ['04-结构与刀版/教学刀版/', '02-包装案例库/03-'],
        '自立袋补充装': ['02-包装案例库/08-'],
        '白底色标': ['07-视觉风格库/white-index'],
        '磁吸硬盒': ['02-包装案例库/04-'],
        'zzzz': ['README.md'],
        '白酒标签 10346 7718': ['09-法规与标准库/白酒标签'],
        '白酒包装全案设计': ['00-包装设计链路/08-', '07-视觉风格库/个人', '10-项目阶段模板/白酒', '99-'],
        '井序产品全案': ['00-包装设计链路/08-', '04-结构与刀版/白酒'],
        '双方案酒瓶礼盒': ['00-包装设计链路/08-', '10-项目阶段模板/白酒'],
        '仅瓶身效果图': ['07-视觉风格库/产品效果图'],
    }
    for query, prefixes in cases.items():
        found = recommend(query)
        for prefix in prefixes:
            if not any(p.startswith(prefix) for p in found):
                raise AssertionError((query, prefix, found))
    for _, ref, _ in ROUTES:
        if not (ROOT / ref).is_file():
            raise FileNotFoundError(ref)
    for ref, _ in FULL_ROUTES:
        if not (ROOT / ref).is_file():
            raise FileNotFoundError(ref)
    for query in ('仅瓶身效果图', '更换瓶盖颜色', '白酒全案仅瓶身效果图'):
        assert not any(p.startswith('00-') or p.startswith('99-') for p in recommend(query)), query
    print(f'OK: {len(cases)} queries, {len(ROUTES)} general routes, {len(FULL_ROUTES)} full routes.')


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
