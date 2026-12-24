#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包装视觉任务意图路由器 v2（仅标准库）。

对比 main 版 recommend_design.py 的修正：
- 先解析否定与锁定约束，再做意图识别；“不需要内托运输”不会把内托、运输推回来。
- 局部改图不再死认 4 个固定词组；支持“局部改图 / 只改瓶身颜色 / 换个配色 / 改一下水纹”等自然说法。
- “只做两个方案的白酒全案对比”不会因为含“只做”被误判为非全案；只有明确“不做全案/不需要全案”才关闭。
- 输出按顺序排列的 must_read（默认不超过 6 项，全部真实存在于磁盘）+ 独立的 conditional + reference_cases，
  不再把 34 个无优先级的文件一次性倒给 AI。
- 若提供 --project-dir，自动读取 project.json 的 active_baseline，把基线源稿文件列为最高优先级输入。
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

LOCK_TOPICS = "瓶型|器型|器形|字体|字标|书法字|文字|文案|比例|结构|构图|视角|尺寸|刀线|水纹|颜色|盒型|瓶肩|龙纹|盘龙|Logo|logo|商标"

SCOPE_KEYWORDS = {
    "insert": ["内托", "内衬", "定位托", "纸托"],
    "transport": ["运输", "物流", "装箱", "外箱", "跌落", "堆码"],
    "dieline": ["刀版", "刀模", "模切线"],
    "production_test": ["打样", "量产", "首件", "签样"],
    "box": ["外盒", "礼盒", "包装盒", "纸盒"],
    "scene": ["场景", "氛围大片", "背景道具"],
    "illustration": ["插画", "手绘插图"],
    "bottle_reform": ["重新建模", "开模", "改瓶型", "改器型"],
}

# 资源定义：(逻辑键, 仓库相对候选路径, 工具包内相对候选路径, 说明, 关联 scope 标签)
R = {
    "render_rule": ("效果图与视觉迭代规范", "07-视觉风格库/产品效果图与视觉迭代规范.md", "规范/效果图核对与风格调用实作.md", "锁定几何/字标，单变量出图与前后对比", []),
    "local_edit_tpl": ("局部改图任务单", "10-项目阶段模板/04-视觉设计/局部改图任务单.md", "templates/局部改图任务单.md", "锁定项/唯一变化/前后对比任务单", []),
    "pref": ("个人设计偏好档案", "07-视觉风格库/个人设计偏好档案.md", "规范/效果图核对与风格调用实作.md", "保留项→变化项→禁止项→同视角对比顺序", []),
    "style_readme": ("视觉风格库索引", "07-视觉风格库/README.md", "规范/效果图核对与风格调用实作.md", "风格母版 locked/adaptive 调用规则", []),
    "cmc": ("印刷与 CMF 工艺边界", "05-印刷工艺与表面处理/README.md", "规范/效果图核对与风格调用实作.md", "色值不等于签色，材质/磨砂/烫金须询样", []),
    "v_eval": ("八维人工视觉评价表", "08-包装评估与测试/视觉设计人工评价表.csv", "规范/效果图核对与风格调用实作.md", "人工实评 8 维量表（AI 不代签）", []),
    "label_spec": ("从草图到系列平面稿", "06-视觉设计与法规标注/从草图到系列平面稿.md", "规范/00-包装视觉设计端到端链路-v2.md", "黑白草图→系列平面稿→展开面", []),
    "flat_check": ("图纸与效果图核对", "10-项目阶段模板/04-视觉设计/图纸与效果图核对.md", "规范/效果图核对与风格调用实作.md", "平面稿/三视图/展开图/效果图各自画法与核对", []),
    "label_constrain": ("器型与平面约束卡", "10-项目阶段模板/04-视觉设计/器型与平面约束卡.md", "templates/器型与平面约束卡.md", "曲率/出血/安全区/字高/折线避让与刀版图层", ["dieline"]),
    "label_reg": ("06 视觉与法规标注", "06-视觉设计与法规标注/README.md", "规范/00-包装视觉设计端到端链路-v2.md", "逐面信息层级与阅读顺序", []),
    "baijiu_label": ("白酒标签专项核验", "09-法规与标准库/白酒标签与包装专项核验.md", None, "酒标强制字段、字高、条码、适用标准版本", []),
    "struct_readme": ("04 结构与刀版", "04-结构与刀版/README.md", None, "刀版分层 CUT/CREASE/GLUE/SAFE/ART 与尺寸链", ["dieline"]),
    "dieline_teach": ("教学刀版工具", "04-结构与刀版/教学刀版/README.md", None, "RTE/STE 等可改尺寸分层 SVG 教学刀版", ["dieline"]),
    "bottle_iface": ("白酒瓶型与装配接口", "04-结构与刀版/白酒瓶型与装配接口.md", None, "瓶、盖、托、盒、标区接口", ["dieline"]),
    "proposal_tpl": ("提案大纲模板", "10-项目阶段模板/04-视觉设计/提案大纲模板.md", "templates/提案大纲模板.md", "痛点→使命→价值→符号→器型→平面→效果→边界叙事链", []),
    "board_tpl": ("视觉提案与展板交付", "10-项目阶段模板/04-视觉设计/视觉提案与展板交付.md", "templates/提案大纲模板.md", "小稿先行、同光同角度比较、展板三次检查", []),
    "chain_v2": ("端到端包装视觉链路 v2", "00-包装设计链路/09-包装视觉设计端到端链路-v2.md", "规范/00-包装视觉设计端到端链路-v2.md", "V0–V6 视觉门与 G01–G08 衔接总纲", []),
    "lighting": ("效果图布光与镜头实作", "07-视觉风格库/包装效果图布光与镜头实作.md", "规范/效果图核对与风格调用实作.md", "中性光先读字、固定材质比灯光", []),
    "brand_card": ("品牌与官方标识卡", "10-项目阶段模板/02-定位与策略/品牌与官方标识卡.md", "templates/品牌与官方标识卡.md", "官方 Logo 源文件、保护区、母品牌资产继承", []),
    "full_spec": ("白酒全案专项执行规范", "00-包装设计链路/08-白酒全案专项执行规范.md", None, "白酒全案合同与七阶段", []),
    "flow_main": ("项目全流程与 G01–G08", "00-包装设计链路/02-项目全流程与记录模板.md", None, "八道工程关口与回退规则", []),
    "matrix": ("白酒全案交付矩阵", "10-项目阶段模板/白酒全案交付矩阵.md", None, "全案交付角色参考（v2 改为按路线裁剪）", ["transport", "insert"]),
    "box_iface": ("尺寸链与装配", "04-结构与刀版/白酒瓶型与装配接口.md", None, "只改瓶/盒接口时查尺寸余隙", ["dieline"]),
}


def _strip_spans(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for a, b in spans:
        for i in range(max(0, a), min(len(chars), b)):
            chars[i] = " "
    return "".join(chars)


def parse_constraints(query: str) -> dict:
    locked: list[str] = []
    adaptive: list[str] = []
    excluded_scopes: set[str] = set()
    excluded_keywords: list[str] = []
    spans: list[tuple[int, int]] = []

    # 1. 明确排除的任务范围：不需要/不做/不要/无需 X（只匹配范围词，不把“不要改瓶型”当范围排除）
    for m in re.finditer(r"(不需要|不做|不要|无需|免做)(?:做|加|出)?([^，。,;；]{1,12})", query):
        seg = m.group(2)
        hit_any = False
        for sc, kws in SCOPE_KEYWORDS.items():
            for kw in kws:
                if kw in seg:
                    excluded_scopes.add(sc)
                    excluded_keywords.append(kw)
                    hit_any = True
        if hit_any:
            spans.append(m.span())

    # 2. “XX 不变 / 不要改 XX / 保留 XX” → locked
    for m in re.finditer(rf"({LOCK_TOPICS})(?:及({LOCK_TOPICS}))?(?:保持不变|不变|勿动|禁止改动)", query):
        locked.append(m.group(1))
        if m.group(2):
            locked.append(m.group(2))
        spans.append(m.span())
    for m in re.finditer(rf"(?:不要|别|不可|不能|严禁)(?:再)?(?:改变|改动|修改|改|变动|更换)?({LOCK_TOPICS})", query):
        locked.append(m.group(1))
        # 这里只锁元素，不排除结构模块本身，但若语义为“不要改瓶型”，同时标记禁止瓶型重构
        if m.group(1) in ("瓶型", "器型", "器形", "瓶肩"):
            locked.append("器型几何")
        spans.append(m.span())
    for m in re.finditer(r"([^，。,;；]{1,8})(?:别动|勿改|不要动)", query):
        locked.append(m.group(1).strip())
        spans.append(m.span())
    for m in re.finditer(r"保留([^，。,;；]{1,8})", query):
        topic = m.group(1).strip()
        if topic and not topic.startswith(("不", "原样别")):
            locked.append(topic)
        spans.append(m.span())

    # 3. “只改 X / 仅改 X / 把 X 改成 Y / 让 X 再浅一点” → adaptive（唯一允许变化的对象）
    for m in re.finditer(r"(?:只改|仅改|只更换|仅更换|只调整)([^，。,;；]{1,12})", query):
        adaptive.append(m.group(1).strip())
    for m in re.finditer(r"只把([^，。,;；]{1,8})改成([^，。,;；]{1,12})", query):
        adaptive.append(m.group(1).strip())
    for m in re.finditer(r"(?:把|将)([^，。,;；]{1,8}?)(?:改成|调成|改为|换成|调整成|修改为)", query):
        adaptive.append(m.group(1).strip())

    # 一般修改动词（如“帮我把水纹改成更浅一点”）也触发局部改图强信号
    has_mod_verb = bool(re.search(r"(只改|仅改|局部改|不要改|不改变|不改|改成|调成|换成|改一下|调浅|加深|调深|改浅|改深)", query))
    score_keep = ""
    if has_mod_verb:
        score_keep = " 局部改图 "

    clean_q = _strip_spans(query, spans) + score_keep + " " + " ".join(adaptive)
    return {
        "locked": list(dict.fromkeys(x for x in locked if x)),
        "adaptive": list(dict.fromkeys(x for x in adaptive if x)),
        "excluded_scopes": sorted(excluded_scopes),
        "excluded_keywords": list(dict.fromkeys(excluded_keywords)),
        "clean_q": clean_q,
    }


def classify_intent(query: str, cons: dict) -> tuple[str, list[str], bool]:
    # 意图打分必须基于用户原话 query（以及对锁定区间掩码后的文本），绝不能对 parse_constraints 注入的“局部改图”自打分
    q_clean = _strip_spans(query, [(0, 0)])  # 原话（保留锁定语义供判“不改风格”等）
    scores = {k: 0 for k in ("local_edit", "colorway_cmf", "label_flat_artwork", "proposal_deck", "render_scene", "dieline_structure", "style_research", "competitor_case")}

    def add(cat, terms, w):
        for t in terms:
            if t in q_clean or t.lower() in q_clean.lower():
                scores[cat] += w

    add("local_edit", ["局部改图", "局部修改", "局部改", "微调", "局部视觉"], 5)
    if re.search(r"(只改|仅改|只把|只更换|仅更换|改成|调成|换成)", query):
        scores["local_edit"] += 4
    if cons["locked"] and any(ch in query for ch in ("改", "换", "调")):
        scores["local_edit"] += 3

    add("colorway_cmf", ["配色", "色彩方案", "改色", "换色", "玻璃色", "颜色搭配"], 5)
    add("colorway_cmf", ["颜色", "cmf", "CMF", "磨砂", "渐变", "材质", "哑光", "烤漆", "雾面"], 3)
    add("label_flat_artwork", ["正背标", "瓶标", "酒标", "标签", "背标", "贴标", "平面稿", "出血", "安全区", "字高", "警示语", "法定", "条码", "逐面", "校稿"], 4)
    add("proposal_deck", ["提案", "汇报", "展板", "海报排版", "叙事", "超级符号", "使命", "口号", "品牌故事", "版式大纲", "作品提交"], 4)
    add("render_scene", ["效果图", "棚拍", "同框", "场景图", "渲染", "摄影", "布光", "主图", "出片"], 4)
    add("dieline_structure", ["刀版", "刀模", "盒型", "插口", "天地盖", "尺寸链", "公差", "白样", "装配", "三视图", "建模"], 3)
    add("style_research", ["风格", "绿色治愈", "治愈风", "水彩", "水墨", "东方极简", "极简", "国潮", "奇幻", "蓝调", "森系", "画风", "母版"], 4)
    add("competitor_case", ["竞品", "案例", "拆解", "参考品牌", "对标"], 3)

    # “把 X 改成 <某风格/画风>”是风格驱动改稿，应优先走风格母版路线，同时仍读取局部改图任务单锁定字体等项
    if re.search(r"(改成|改为|换成|调成|调整成).{0,10}(风|风格|画风|美学)", query):
        scores["style_research"] += 8
    # 若用户明确锁定“风格/画风不变”，禁止把风格库作为主路线
    if any(k in cons["locked"] for k in ("风格", "画风", "视觉风格")) or re.search(r"(风格|画风)(不变|不动|别改|不要改)", query):
        scores["style_research"] = 0
    if "潮牌" in query and not scores["style_research"]:
        scores["style_research"] += 2

    if "结构" in query and "结构" not in cons["locked"]:
        scores["dieline_structure"] += 2

    explicit_no_full = any(x in query for x in ("不做全案", "不要全案", "不需要全案", "无需全案"))
    has_full = ("全案" in query) and not explicit_no_full
    narrow_lock = bool(re.search(r"(只改|仅改|局部改|仅瓶身|只调整)", query))
    is_full = has_full and not narrow_lock

    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    primary = ordered[0][0] if ordered[0][1] > 0 else ("label_flat_artwork" if not is_full else "full_baijiu")
    if is_full:
        primary = "full_baijiu"
    # 颜色+局部改图同属 L2 微循环，合并主路线避免分裂
    if primary == "colorway_cmf" and (scores["local_edit"] >= 3 or cons["adaptive"]):
        sub = ["colorway_cmf"]
    else:
        sub = [k for k, s in ordered if s > 0 and k != primary][:2]
    return primary, sub, is_full


PR2A_NEW_METHOD_FILES = {
    "00-包装设计链路/09-包装视觉设计工作路线.md",
    "06-视觉设计与法规标注/从草图到系列平面稿.md",
    "07-视觉风格库/包装效果图布光与镜头实作.md",
    "10-项目阶段模板/02-定位与策略/从产品依据到包装形态.md",
    "10-项目阶段模板/02-定位与策略/调研与灵感提炼.md",
    "10-项目阶段模板/03-结构设计/形态草图与选型.md",
    "10-项目阶段模板/04-视觉设计/图纸与效果图核对.md",
    "10-项目阶段模板/04-视觉设计/视觉提案与展板交付.md",
}


def _find_repo_root() -> Path | None:
    here = Path(__file__).resolve()
    cwd = Path.cwd().resolve()
    for start in (cwd, here.parent.parent):
        for p in [start] + list(start.parents):
            if (p / "00-包装设计链路").is_dir() and (p / "02-包装案例库").is_dir():
                return p
    return None


def route_task(query: str, repo_root: Path | str | None = None, toolkit_dir: Path | str | None = None, project_dir: Path | str | None = None) -> dict:
    repo = Path(repo_root).resolve() if repo_root else _find_repo_root()
    tk = Path(toolkit_dir).resolve() if toolkit_dir else Path(__file__).resolve().parent.parent

    cons = parse_constraints(query)
    primary, sub_intents, is_full = classify_intent(query, cons)
    excl = set(cons["excluded_scopes"])

    plans = {
        "local_edit": ("L2 局部改图/CMF 微循环", ["V0 确认基线与禁改清单", "单变量修改（只改 adaptive，不动 locked）", "V3 引用原基线核验", "V5 同视角前后叠图对比", "只升受影响版本轴（如只改色仅升 cmf_rev）"], ["render_rule", "local_edit_tpl", "pref", "cmc", "v_eval"]),
        "colorway_cmf": ("L2 CMF 配色/材质变体", ["V0 锁定瓶型与字标", "CMF 变体试色（区分屏幕色与专色/喷涂参数）", "同光源同机位比较", "V5 人工评审与版本升 cmf_rev"], ["cmc", "render_rule", "local_edit_tpl", "style_readme", "v_eval"]),
        "label_flat_artwork": ("S4 包装平面与标签深化", ["V0 任务与官方标识核对", "V3 器型/瓶型基线冻结检查（未冻结先用比例模型试排，标概念）", "黑白构成与字阶层级", "正背标/盒面平面稿与法定字段字高核对", "V4 刀版映射、出血安全区与图层检查"], ["label_reg", "label_spec", "label_constrain", "baijiu_label", "flat_check", "render_rule"]),
        "proposal_deck": ("V6 提案叙事与展板/汇报编排", ["V5 核对入册图件均为已确认版本", "按叙事链排小稿（痛点→使命→价值→符号→器型→平面→效果→边界）", "同光同角度做方案对比并写明主推", "远看缩略图、近看笔画与图注、换环境复开 PDF/源文件"], ["proposal_tpl", "board_tpl", "flat_check", "v_eval", "chain_v2"]),
        "render_scene": ("S5 效果图与场景验证", ["V3 锁定模型/母图（同龙同瓶不重新抽卡）", "中性光灰模/底图核几何与贴图方向", "固定材质比灯光或固定灯光比材质", "V5 正侧背/开盒/系列同框核对与人工视觉评分"], ["render_rule", "lighting", "flat_check", "pref", "v_eval"]),
        "dieline_structure": ("S3 器型结构与刀版接口", ["S1 判型与竞品器型参考", "S3 器型路线选择（沿用现有 / 公版选型 / 原创改型）", "1:1 mm 分层刀版与尺寸链校核", "G04/G05 结构工程关与 V3 模型冻结分离"], ["struct_readme", "bottle_iface", "dieline_teach", "label_constrain", "chain_v2"]),
        "style_research": ("L2 风格定向改稿与风格库调用", ["读取风格母版的 locked 与 adaptive（不照搬原品牌专有色值字标）", "V0 锁定本次不改项（如字体/器型/构图）", "单变量生成/重绘并保留提示词与母图引用", "V5 对比锁定项漂移并实评"], ["style_readme", "render_rule", "local_edit_tpl", "pref", "v_eval"]),
        "competitor_case": ("L0 竞品视觉拆解与判型", ["判型与品类标签核对", "按九段体例拆解器型/结构/视觉/材质/工艺，标注未知与反证", "原创分析线稿/构图网格/抽象色票沉淀，第三方原图按权利分级存放"], ["label_reg", "chain_v2"]),
        "full_baijiu": ("L3 器型+视觉白酒全案", ["S0–S1 立项与判型", "S2 定位与品牌资产/超级符号", "S3 结构草图并行（允许临时比例模型试排）", "汇合门 V3：器型/模型基线冻结", "S4 平面深化与刀版映射（V4）", "S5 效果图与系列一致性（V5）+ 8 维人工视觉评价", "S6 提案交付（V6）与 S7 打样签样（G05–G08）"], ["chain_v2", "full_spec", "flow_main", "render_rule", "label_spec", "matrix"]),
    }
    route_name, stages, keys = plans[primary]
    # 若主路线为风格但用户明确“改/换”且锁定字体/瓶型，补 local_edit_tpl（已在 keys 内）

    must_read = []
    used_paths = set()

    def add_file(path_str: str, reason: str, source: str):
        key = path_str.replace("\\", "/").lower()
        if key in used_paths:
            return
        used_paths.add(key)
        must_read.append({"order": len(must_read) + 1, "path": path_str, "source": source, "reason": reason})

    # 0. 项目基线文件优先
    baseline_note = None
    if project_dir:
        pdir = Path(project_dir).resolve()
        pj = pdir / "project.json"
        if pj.is_file():
            pdata = json.loads(pj.read_text(encoding="utf-8-sig"))
            ab = pdata.get("active_baseline")
            bl = next((b for b in pdata.get("baselines") or [] if b.get("id") == ab), None)
            if bl:
                baseline_note = f"项目 {pdata.get('project_id')} 当前冻结基线 {ab}（必须以此为准）"
                for fe in (bl.get("files") or [])[:4]:
                    fp = pdir / fe["path"]
                    if fp.is_file():
                        add_file(fp.as_posix(), f"当前冻结基线 {ab} 内 {fe.get('kind', '文件')}（SHA-256 已登记）", "baseline")

    unmerged_refs = []
    for k in keys:
        label, repo_rel, tk_rel, why, scopes = R[k]
        if set(scopes) & excl:
            continue
        placed = False
        if repo_rel:
            cand = repo / repo_rel if repo else None
            if cand and cand.is_file():
                add_file(repo_rel, f"{label}：{why}", "repo")
                placed = True
        if not placed and tk_rel:
            cand = tk / tk_rel
            if cand.is_file():
                add_file(str(cand), f"{label}（工具包版）：{why}", "toolkit")
                placed = True
        if not placed:
            if repo_rel in PR2A_NEW_METHOD_FILES:
                st, nt = "待合并 PR-2A", "属于 PR #2 方法新增文件；合并 PR-2A 后此处会自动指向仓库原文"
            elif repo_rel:
                st, nt = "仓库暂无此同名文件", "目标仓库中未找到该候选文件；如需纳入仓库可从工具包模板/规范复制后入库"
            else:
                st, nt = "仅仓库候选（当前未指定或不在仓库内运行）", "传入 --repo 指向包装仓库根目录后可解析仓库内文件"
            unmerged_refs.append({"resource": label, "expected_repo_path": repo_rel, "status": st, "note": nt})

    # 排除项兜底：即使未来新增资源，也绝不输出包含被排除关键词的必读路径
    clean_must = []
    for item in must_read:
        ptxt = item["path"]
        if any(kw in ptxt for kw in cons["excluded_keywords"] if kw in ("内托", "运输", "刀版", "打样")):
            continue
        item["order"] = len(clean_must) + 1
        clean_must.append(item)
    clean_must = clean_must[:6]

    # 参考案例独立列出，最多 3 条，不淹没方法主链
    ref_cases = []
    if repo:
        idx_csv = repo / "02-包装案例库" / "案例索引.csv"
        if idx_csv.is_file():
            q_clean = cons["clean_q"]
            try:
                with idx_csv.open(encoding="utf-8-sig", newline="") as f:
                    for row in csv.DictReader(f):
                        title = row.get("title", "")
                        if any(kw in title for kw in cons["excluded_keywords"]):
                            continue
                        matched = []
                        for term in ("曲线瓶", "玻璃瓶", "白酒", "光瓶", "礼盒", "茶", "化妆品", "酒"):
                            if len(term) >= 2 and term in q_clean and term in title:
                                matched.append(term)
                        if matched:
                            ref_cases.append({"case_id": row.get("case_id"), "title": title, "path": "02-包装案例库/" + row.get("path", ""), "reason": "标题匹配 " + "/".join(matched) + "（仅供类比，注意来源权利）"})
            except OSError:
                pass
            ref_cases = ref_cases[:3]

    warnings = []
    scope_hint = None
    # 经验规则（baijiu-bottle-color-scope）：用户只说“配色/给我几个配色/出配色效果图”且未指明对象时，
    # 白酒瓶语境默认指瓶身玻璃颜色，而非外盒纸张配色。
    mentions_color = any(k in query for k in ("配色", "颜色方案", "给我几个色", "出配色", "换个色"))
    explicit_box_color = any(k in query for k in ("外盒配色", "盒身配色", "纸盒配色", "盒子配色", "外盒颜色", "盒面颜色", "包装整体配色"))
    mentions_bottle = any(k in query for k in ("白酒", "酒瓶", "瓶", "井序", "酒"))
    if mentions_color and mentions_bottle and not explicit_box_color:
        scope_hint = "用户未指定配色对象时，白酒瓶任务默认对象为【瓶身玻璃色/玻璃质感】：先出单瓶玻璃色效果图，保持瓶型、水纹浮雕与瓶身文字不变；外盒配色另行确认再做。"
        warnings.append("【默认对象提醒】只提“配色”未指明外盒时，默认先改瓶身玻璃色并出单瓶效果图（保持器型/水纹/字标不变）；若你想改的是外盒或整套配色，请补充说明。")
    if cons["adaptive"] and not cons["locked"]:
        warnings.append("你指定了“只改 …”，但未明确列出其余禁改项；执行局部改图前请确认是否默认锁定瓶型、视角、构图和字标。")
    if "器型几何" in cons["locked"] and primary == "dieline_structure":
        warnings.append("输入同时要求改结构与不改器型，存在冲突；请确认是只改盒型/内托还是改瓶身。")

    return {
        "query": query,
        "primary_intent": primary,
        "route_name": route_name,
        "sub_intents": sub_intents,
        "is_baijiu_full_route": is_full,
        "default_scope_hint": scope_hint,
        "constraints": {k: cons[k] for k in ("locked", "adaptive", "excluded_scopes", "excluded_keywords")},
        "project_baseline_context": baseline_note,
        "stages": stages,
        "must_read": clean_must,
        "excluded_deliverables_note": f"按你的否定指令，已排除范围：{cons['excluded_scopes'] or '无'}；本次任务不主动添加这些部件或环节。",
        "reference_cases": ref_cases,
        "unmerged_resources": unmerged_refs,
        "warnings": warnings,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("query", nargs="*")
    ap.add_argument("--repo", help="仓库根目录路径")
    ap.add_argument("--toolkit-dir", help="工具包根目录路径（默认同级 scripts 上一级）")
    ap.add_argument("--project-dir", help="当前项目目录（用于读取 active_baseline）")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        cases = [
            ("只做瓶身贴标视觉 不需要做内托运输", lambda r: r["primary_intent"] == "label_flat_artwork" and "insert" in r["constraints"]["excluded_scopes"] and "transport" in r["constraints"]["excluded_scopes"]),
            ("局部改图 只改瓶身颜色 瓶型不变 文字不变 不改器型", lambda r: r["primary_intent"] in ("local_edit", "colorway_cmf") and any("瓶型" in x for x in r["constraints"]["locked"]) and any("效果图与视觉迭代" in x["path"] or "局部改图任务单" in x["path"] for x in r["must_read"])),
            ("把包装盒改成绿色治愈风 字体不变", lambda r: r["primary_intent"] == "style_research" and any("风格" in x["path"] for x in r["must_read"]) and any("字体" in x for x in r["constraints"]["locked"])),
            ("提案排版 品牌叙事 超级符号", lambda r: r["primary_intent"] == "proposal_deck" and any("提案" in x["path"] or "展板" in x["path"] for x in r["must_read"])),
            ("只做两个方案对比的白酒全案", lambda r: r["is_baijiu_full_route"] is True),
        ]
        for q, check in cases:
            res = route_task(q, repo_root=args.repo, toolkit_dir=args.toolkit_dir, project_dir=args.project_dir)
            if not check(res):
                raise AssertionError(f"自测失败：{q} -> {json.dumps(res, ensure_ascii=False)}")
        print(f"OK: 路由 v2 自测通过 {len(cases)} 组。")
        return 0

    if not args.query:
        ap.error("请输入任务描述或 --self-test")
    res = route_task(" ".join(args.query), repo_root=args.repo, toolkit_dir=args.toolkit_dir, project_dir=args.project_dir)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"路线：{res['route_name']}（{res['primary_intent']}）")
        print("锁定不动：", "、".join(res["constraints"]["locked"]) or "（未明确，请确认）")
        print("唯一改动：", "、".join(res["constraints"]["adaptive"]) or "（待明确）")
        print("已排除范围：", "、".join(res["constraints"]["excluded_scopes"]) or "无")
        print("执行步骤：")
        for s in res["stages"]:
            print("  -", s)
        print("先读这些（按顺序）：")
        for m in res["must_read"]:
            print(f"  {m['order']}. [{m['source']}] {m['path']} —— {m['reason']}")
        if res["reference_cases"]:
            print("可选参考案例（≤3 个，仅供类比）：")
            for c in res["reference_cases"]:
                print(f"  - {c['case_id']} {c['title']}（{c['reason']}）")
        for w in res["warnings"]:
            print("提示：", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
