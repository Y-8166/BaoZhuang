#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BaoZhuang Studio 基线校验器 v2（仅标准库）。

设计目标：杜绝 main 仓库中实测可绕过的“假通过”：
1. 文件必须真实存在于项目目录内，大小与 SHA-256 与基线清单一致；禁止 "private:任意字符串"。
2. 刀版/正背标/模型/效果图等设计交付物不能用 .md 说明文档冒充。
3. 人工签认检查 reviewer_type == human，并拦截常见 AI 名称（ChatGPT、豆包、Claude 等）。
4. V4 平面稿确认前必须有 V3 器型/模型基线冻结；全案 G06 必须在 G05 之后。
5. 同一基线内的关键参数（如水纹条数、瓶身厚度、净含量）在不同源文件间必须一致。
6. 公开仓模式下拦截未公开项目、PSD/AI/C4D 等源文件及 private: 伪定位。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

SCHEMA_VERSION = "2.0"
TRACKS = {"visual_plan", "local_edit", "full_baijiu", "competition_board"}
CONFIDENTIALITY = {"public-safe", "internal", "client-confidential"}
LEVELS = {"课程概念", "实样研究", "商业量产"}
PROJECT_STATUS = {"待启动", "调研中", "设计中", "打样中", "量产中", "已交付", "暂停", "已归档", "已取消"}
DELIV_STATUS = {"未开始", "进行中", "未检查", "已产出", "通过", "不通过", "不适用"}
GATE_RESULT = {"未检查", "通过", "不通过", "不适用"}

VISUAL_ORDER = ["V0", "V1", "V2", "V3", "V4", "V5", "V6"]
ENGINEERING_ORDER = [f"G{i:02d}" for i in range(1, 9)]
PHYSICAL_GATES = {"G05", "G07", "G08"}

REQUIRED_VISUAL_GATES = {
    "local_edit": ["V0", "V3", "V5"],
    "visual_plan": VISUAL_ORDER,
    "competition_board": VISUAL_ORDER,
    "full_baijiu": VISUAL_ORDER,
}

KINDS = {
    "model_3d", "model_meta", "orthographic_view", "engineering_drawing", "dieline",
    "label_artwork", "box_artwork", "wordmark", "brand_logo", "cmf_board", "cmf_spec",
    "render_hero", "render_series", "render_scene", "render_detail", "proposal",
    "prompt_log", "sample_photo", "legal_copy", "font_license", "reference_image",
}
DESIGN_KINDS = {
    "model_3d", "engineering_drawing", "dieline", "label_artwork", "box_artwork",
    "wordmark", "brand_logo", "cmf_board", "render_hero", "render_series",
    "render_scene", "render_detail", "proposal",
}
VISUAL_MEDIA_EXTS = {
    ".svg", ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".ai", ".psd", ".tif", ".tiff", ".dxf",
}
FORBIDDEN_PUBLIC_EXTS = {
    ".psd", ".psb", ".ai", ".indd", ".c4d", ".blend", ".max", ".skp", ".dxf", ".dwg",
}
FORBIDDEN_SOURCE_EXTS_FOR_MD_ONLY = DESIGN_KINDS - {"proposal"} | {"proposal"}
ALLOWED_STATES_BLOCKING_V6 = {"未开始", "未检查", "不通过"}

AI_REVIEWER_TOKENS = {
    "ai", "assistant", "chatgpt", "chatgpt-4o", "gpt", "gpt-4", "gpt-4o", "gpt-5",
    "claude", "codex", "doubao", "豆包", "workbuddy", "skydive", "gemini", "copilot",
    "cursor", "midjourney", "seedream", "即梦", "呱呱", "待核", "-", "none", "null", "",
}

VISUAL_DIMENSIONS = [
    "原创性", "品牌识别", "视觉层级", "构成张力",
    "材质可信度", "摄影表现", "系列一致性", "设计延展",
]

KNOWN_SVG_LAYERS = {
    "CUT", "CREASE", "GLUE", "PERF", "WINDOW", "SAFE", "ART", "FINISH",
    "DIM", "NOTES", "VIEWS", "ARTWORK", "WHITE", "DYE", "TECH", "GLUE",
}
SVG_GRAPHIC_TAGS = {
    "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "image", "use", "g",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def local_name(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def safe_join(root: Path, rel: str) -> Path | None:
    if not isinstance(rel, str) or not rel.strip():
        return None
    s = rel.strip()
    if s.startswith(("private:", "http://", "https://", "file:", "/")) or re.match(r"^[A-Za-z]:[\\/]", s):
        return None
    try:
        p = (root / s).resolve()
        p.relative_to(root.resolve())
        return p
    except (OSError, ValueError):
        return None


def valid_date(v) -> bool:
    if not isinstance(v, str):
        return False
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def is_human_signer(reviewer, reviewer_type) -> bool:
    if reviewer_type != "human":
        return False
    if not isinstance(reviewer, str):
        return False
    r = reviewer.strip()
    if not r or r.lower() in AI_REVIEWER_TOKENS:
        return False
    return True


def lookup_json_key(data, dotted: str):
    cur = data
    for part in str(dotted).split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            raise KeyError(dotted)
    return cur


def _values_equal(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 1e-9
    return a == b


def _layer_group_key(lname: str) -> str:
    # 支持 'CUT'、'GLUE / reference'、'DIM / dimensions' 等命名；空标签安全返回空串
    s = (lname or "").strip().upper()
    if not s:
        return ""
    token = s.split()[0].split("/")[0].strip()
    return token


def check_svg_layers(path: Path, strict: bool = False, expect_dieline: bool | None = None) -> tuple[list[str], list[str], dict]:
    """检查 SVG 图层分组、散落根节点图形；仅在判定为刀版时强制 CUT/CREASE 图层。"""
    errors: list[str] = []
    warnings: list[str] = []
    info: dict = {}
    try:
        tree = ET.parse(path)
    except (ET.ParseError, OSError) as e:
        return [f"SVG 无法解析：{path.name}（{e}）"], warnings, info
    root = tree.getroot()
    layers: list[tuple[str, int]] = []
    loose: list[str] = []

    for idx, child in enumerate(list(root)):
        tag = local_name(child.tag)
        if tag in ("defs", "metadata", "namedview", "title", "desc", "style", "script"):
            continue
        if tag == "switch":
            loose.append("根节点直接放置 switch 图形")
            continue
        if tag == "g":
            label = next((v for k, v in child.attrib.items() if local_name(k) == "label"), "")
            cid = child.attrib.get("id", "")
            lname = (label or cid).strip()
            # Illustrator 导出的图层常是 <g id="图层_1">（无 groupmode）；命名子分组如 <g id="front"> 也算已分组。
            # 只有既无 id 又无 label 的裸 <g> 直接挂在根下，才算未命名散组（会阻碍在 AI 图层面板里单独开关某类对象）。
            if lname:
                layers.append((lname, idx))
            else:
                n_sub = len(list(child))
                loose.append(f"根节点存在 1 个无 id/label 的未命名 <g>（内含 {n_sub} 个子元素，无法按名称单独隐藏）")
        elif tag in SVG_GRAPHIC_TAGS:
            txt = (child.text or "").strip().replace("\n", " ")
            desc = f"根节点直接放置 <{tag}>" + (f"（文本：{txt[:24]}）" if txt else "")
            loose.append(desc)

    layer_keys = [_layer_group_key(l[0]) for l in layers]
    # 兼容 '图层 1'、'CUT' 大小写与常见刀线命名（排除 'CUT 注释说明' 之外的含 CUT 独立组）
    has_cut_named = any(("CUT" in l[0].upper() or "刀线" in l[0] or "模切" in l[0]) for l in layers)
    has_crease_named = any(("CREASE" in l[0].upper() or "压痕" in l[0] or "折线" in l[0] or "压线" in l[0]) for l in layers)
    fname = path.name
    if expect_dieline is None:
        # 只有明确刀线组或文件名明确写“刀版/刀模/dieline”才按刀版强制 CUT/CREASE；
        # 文件名含“展开”可能是平面视觉稿或教学插图，不据此强判刀版。
        expect_dieline = has_cut_named or any(k in fname for k in ("刀版", "刀模", "dieline", "Dieline", "DIE"))

    cut_idx = next((idx for lname, idx in layers if _layer_group_key(lname) == "CUT" or "CUT" in lname.upper() or "刀线" in lname), None)
    crease_idx = next((idx for lname, idx in layers if _layer_group_key(lname) == "CREASE" or "CREASE" in lname.upper() or "折线" in lname or "压痕" in lname), None)
    art_positions = [idx for lname, idx in layers if _layer_group_key(lname) in ("ART", "ARTWORK", "印刷", "图文", "ARTWORK")]
    order_warning = None
    if expect_dieline and cut_idx is not None and art_positions and any(p > cut_idx for p in art_positions):
        order_warning = f"{path.name}：刀版 ART 印刷图形层位于 CUT 刀线之上，叠放查看刀线可能被遮挡；请将 CUT/CREASE 置于 ART 之上"

    info = {
        "layers": [l[0] for l in layers],
        "loose_count": len(loose),
        "loose_examples": loose[:5],
        "expect_dieline": expect_dieline,
        "art_above_cut": bool(order_warning),
    }
    target_loose = errors if strict else warnings
    if loose:
        target_loose.append(f"{path.name}：有 {len(loose)} 个图形/文字未归入图层组（如 {loose[0]}），隐藏 DIM/CUT 时会残留")
    if expect_dieline and (cut_idx is None or crease_idx is None):
        target_loose.append(f"{path.name}：刀版缺少标准 CUT 或 CREASE 图层（当前图层：{[l[0] for l in layers]}）")
    if not layers:
        target_loose.append(f"{path.name}：未找到任何带名称的图层或分组（建议给图层命名，如 CUT/CREASE/ART 或 Illustrator 中文图层名）")
    if order_warning:
        warnings.append(order_warning)
        if strict:
            errors.append(order_warning)
    return errors, warnings, info


def _check_evidence_refs(item: dict, folder: Path, label: str, require_media: bool, errors: list[str]):
    refs = item.get("evidence_refs") or []
    if not isinstance(refs, list) or not refs:
        errors.append(f"{label}：通过/不适用必须提供项目内真实存在的 evidence_refs")
        return
    has_media = False
    for r in refs:
        p = safe_join(folder, r)
        if p is None:
            errors.append(f"{label}：非法或伪定位 evidence_ref：{r!r}（禁止 private: 字符串或外链冒充已存证据）")
        elif not p.is_file() or p.stat().st_size == 0:
            errors.append(f"{label}：证据文件不存在或为空：{r}")
        elif p.suffix.lower() in VISUAL_MEDIA_EXTS:
            has_media = True
    if require_media and not has_media:
        errors.append(f"{label}：视觉相关放行证据不能只给 .md 文字记录，至少包含一项图稿/矢量/PDF/渲染图")


def _check_sequence(gates_by_id: dict, order: list[str], applicable: list[str], label: str, errors: list[str]):
    """按顺序检查相邻关口：前置关口未通过则本关口不得判通过（前置为“不适用”须有理由与人审）。"""
    last_passed_idx = -1
    skipped_ok_upto = -1
    for idx, gid in enumerate(order):
        if gid not in applicable:
            continue
        g = gates_by_id.get(gid)
        if not g:
            continue
        res = g.get("result")
        if res == "不适用":
            if is_human_signer(g.get("reviewer"), g.get("reviewer_type")) and str(g.get("scope_reason", "")).strip():
                continue
            else:
                errors.append(f"{label}：{gid} 标为“不适用”但缺人工确认或适用边界说明")
                continue
        if res == "通过":
            # 找到前一个适用关口状态
            prev_states = []
            for j in range(idx - 1, -1, -1):
                if order[j] not in applicable:
                    continue
                pg = gates_by_id.get(order[j])
                if not pg:
                    continue
                pr = pg.get("result")
                if pr == "不适用" and is_human_signer(pg.get("reviewer"), pg.get("reviewer_type")) and str(pg.get("scope_reason", "")).strip():
                    continue
                prev_states.append((order[j], pr))
                break
            if prev_states and prev_states[0][1] != "通过":
                errors.append(f"{label}：关口顺序错误，{gid} 已通过，但前置关口 {prev_states[0][0]} 状态为 {prev_states[0][1]!r}")
            elif not prev_states and idx > 0:
                # 前面所有适用关口都被合法跳过，允许；若无任何前置适用关口则 idx==0 才合法
                pass


def validate_project(folder: Path | str, public_repo: bool = False, compute_hash: bool = True, strict_svg: bool = False) -> tuple[list[str], list[str]]:
    folder = Path(folder).resolve()
    errors: list[str] = []
    warnings: list[str] = []

    pj = folder / "project.json"
    if not pj.is_file():
        return [f"{folder.name}：缺少 project.json（v2 项目主数据文件）"], warnings
    try:
        data = json.loads(pj.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, OSError) as e:
        return [f"{folder.name}：project.json 解析失败（{e}）"], warnings

    pid = data.get("project_id", "")
    if data.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"{pid or folder.name}：schema_version 必须为 {SCHEMA_VERSION}")
    is_draft = pid.startswith("DRAFT-")
    if not re.fullmatch(r"PROJECT-\d{4}", str(pid)) and not re.fullmatch(r"DRAFT-\d{8}-\d{6}-[a-z0-9]+", str(pid)):
        errors.append(f"{pid}：project_id 格式非法（须为 PROJECT-000N 或 DRAFT-YYYYMMDD-HHMMSS-xxxx）")
    if not is_draft and not str(data.get("reserved_issue", "")).strip():
        errors.append(f"{pid}：正式 PROJECT 编号必须登记预留来源 reserved_issue（GitHub 私有仓 Issue URL 或预留登记表引用），防止多 AI 撞号")
    if data.get("track") not in TRACKS:
        errors.append(f"{pid}：track 非法（可选 {sorted(TRACKS)}）")
    track = data.get("track")
    if data.get("confidentiality") not in CONFIDENTIALITY:
        errors.append(f"{pid}：confidentiality 非法")
    if data.get("level") not in LEVELS:
        errors.append(f"{pid}：level 非法（课程概念/实样研究/商业量产）")
    if data.get("status") and data.get("status") not in PROJECT_STATUS:
        errors.append(f"{pid}：status 不在标准项目状态枚举内")

    # ---- 公开仓防泄密检查 ----
    if public_repo:
        if data.get("confidentiality") != "public-safe":
            errors.append(f"{pid}：非公开项目（confidentiality={data.get('confidentiality')}）不得进入公开仓")
        for f in folder.rglob("*"):
            if f.is_file() and f.suffix.lower() in FORBIDDEN_PUBLIC_EXTS:
                errors.append(f"公开仓禁止存放源稿文件：{f.relative_to(folder)}（.ai/.psd/.c4d/.dxf 等应存私有仓或本地受控目录）")
            if f.is_file() and f.suffix.lower() in (".zip", ".7z", ".rar"):
                errors.append(f"公开仓禁止存放压缩源档包：{f.relative_to(folder)}")
        raw_text = pj.read_text(encoding="utf-8-sig")
        if "private:" in raw_text:
            errors.append(f"{pid}：公开仓 project.json 含 private: 伪定位字符串")

    # ---- 品牌与字标前置 ----
    brand = data.get("brand_assets", {}) or {}
    logo_refs = brand.get("official_logo_files") or []
    if not logo_refs:
        warnings.append(f"{pid}：尚未登记官方标识源文件（brand_assets.official_logo_files）；V4 平面稿放行前必须补齐")

    # ---- 基线与哈希 ----
    baselines = {b.get("id"): b for b in (data.get("baselines") or []) if isinstance(b, dict)}
    active_id = data.get("active_baseline")
    active_bl = baselines.get(active_id)
    if not active_bl:
        warnings.append(f"{pid}：尚未冻结 active_baseline 基线（未进入 V3 前允许，冻结后必填；局部改图也必须冻结原稿基线）")

    baseline_hashes: dict[str, dict[str, str]] = {}
    for bid, bl in baselines.items():
        baseline_hashes[bid] = {}
        for fent in bl.get("files") or []:
            rel = fent.get("path", "")
            baseline_hashes[bid][rel] = fent.get("sha256", "")
            p = safe_join(folder, rel)
            if p is None:
                errors.append(f"基线 {bid}：文件路径非法 {rel!r}")
                continue
            if not p.is_file():
                errors.append(f"基线 {bid}：登记文件不存在 {rel}")
                continue
            sz = p.stat().st_size
            if sz == 0:
                errors.append(f"基线 {bid}：文件为空 {rel}")
            if "size_bytes" in fent and fent["size_bytes"] != sz:
                errors.append(f"基线 {bid}：文件大小与登记不符 {rel}（登记 {fent['size_bytes']}，实测 {sz}）——文件被改过但未升版")
            sha = fent.get("sha256", "")
            if not re.fullmatch(r"[0-9a-f]{64}", str(sha)):
                errors.append(f"基线 {bid}：{rel} 缺少合法 sha256")
            elif compute_hash:
                actual = sha256_file(p)
                if actual != sha:
                    errors.append(f"基线 {bid}：SHA-256 不一致 {rel}——文件已改动但基线未更新，请走基线变更流程")

    # ---- 参数不变量跨文件一致性（拦截“三道水纹 vs 四条波纹”） ----
    invariants = data.get("visual_invariants") or {}
    if active_bl:
        for src in active_bl.get("parameter_sources") or []:
            if isinstance(src, str):
                rel, keymap = src, None
            else:
                rel = src.get("path", "")
                keymap = src.get("fields") or src.get("keys")
            sp = safe_join(folder, rel)
            if sp is None or not sp.is_file():
                errors.append(f"基线 {active_id}：参数来源文件不存在 {rel}")
                continue
            try:
                sdata = json.loads(sp.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, OSError) as e:
                errors.append(f"参数来源 {rel} 不是合法 JSON：{e}")
                continue
            if isinstance(keymap, list):
                kiter = [(k, k) for k in keymap if k in invariants]
            elif isinstance(keymap, dict):
                kiter = [(k, v) for k, v in keymap.items() if k in invariants]
            else:
                kiter = [(k, k) for k in invariants.keys()]
            for inv_key, json_path in kiter:
                try:
                    sval = lookup_json_key(sdata, json_path)
                except KeyError:
                    continue
                if not _values_equal(invariants[inv_key], sval):
                    errors.append(f"参数不变量冲突：{inv_key} 项目锁定为 {invariants[inv_key]!r}，但 {rel} 中为 {sval!r}（须先改源模型/源规则并升基线，不能只改提案文字）")

    # ---- 门禁记录 ----
    gates_data = data.get("gates", {}) or {}
    vlist = gates_data.get("visual") or []
    elist = gates_data.get("engineering") or []
    vmap = {g.get("gate_id"): g for g in vlist if isinstance(g, dict)}
    emap = {g.get("gate_id"): g for g in elist if isinstance(g, dict)}

    def check_one_gate(g, gid, label):
        res = g.get("result")
        if res not in GATE_RESULT:
            errors.append(f"{label} {gid}：result 非法 {res!r}")
            return
        if res == "未检查":
            return
        if not is_human_signer(g.get("reviewer"), g.get("reviewer_type")):
            errors.append(f"{label} {gid}：人工确认无效（reviewer={g.get('reviewer')!r}, reviewer_type={g.get('reviewer_type')!r}；AI 不得代签，须真人姓名）")
        if not valid_date(g.get("checked_at")):
            errors.append(f"{label} {gid}：checked_at 非合法日期")
        if res == "不适用":
            if not str(g.get("scope_reason", "")).strip():
                errors.append(f"{label} {gid}：不适用必须写明 scope_reason")
            _check_evidence_refs(g, folder, f"{label} {gid}", require_media=False, errors=errors)
            return
        require_media = label == "视觉门" and gid in {"V3", "V4", "V5", "V6"}
        _check_evidence_refs(g, folder, f"{label} {gid}", require_media=require_media, errors=errors)
        if gid in PHYSICAL_GATES and res == "通过":
            if data.get("level") == "课程概念":
                errors.append(f"{label} {gid}：课程概念级不得判实物工程关 G05/G07/G08 为通过（器型概念冻结请走视觉门 V3）")
            if g.get("concept_only") is True:
                errors.append(f"{label} {gid}：concept_only=true 的记录不得判实物门通过")

    applicable_v = REQUIRED_VISUAL_GATES.get(track, VISUAL_ORDER)
    seen_v = set()
    for g in vlist:
        gid = g.get("gate_id")
        if gid not in VISUAL_ORDER or gid in seen_v:
            errors.append(f"视觉门 gate_id 非法或重复：{gid!r}")
            continue
        seen_v.add(gid)
        check_one_gate(g, gid, "视觉门")
    for gid in applicable_v:
        if gid not in seen_v:
            errors.append(f"{pid}：当前路线 {track} 缺少必需视觉门记录 {gid}")

    seen_e = set()
    for g in elist:
        gid = g.get("gate_id")
        if gid not in ENGINEERING_ORDER or gid in seen_e:
            errors.append(f"工程门 gate_id 非法或重复：{gid!r}")
            continue
        seen_e.add(gid)
        check_one_gate(g, gid, "工程门")

    if track == "full_baijiu":
        for gid in ENGINEERING_ORDER:
            if gid not in seen_e:
                errors.append(f"{pid}：全案路线缺少工程门 {gid}")
    _check_sequence(vmap, VISUAL_ORDER, applicable_v, "视觉门", errors)
    if track == "full_baijiu":
        _check_sequence(emap, ENGINEERING_ORDER, ENGINEERING_ORDER, "工程门", errors)

    # V3 未冻结，V4 不得通过（通用汇合原则：不区分是否实物白样）
    if vmap.get("V4", {}).get("result") == "通过":
        if vmap.get("V3", {}).get("result") != "通过":
            errors.append("汇合规则：V4 平面稿确认通过前，必须先通过 V3 器型/模型基线冻结（允许 V3 用 3D/矢量模型签认，不强制白样）")
        # 官方标识与字标前置
        if not logo_refs:
            errors.append("V4 平面稿确认：brand_assets.official_logo_files 为空（古井/品牌衍生优先使用官方标识源文件）")
        for lr in logo_refs:
            lp = safe_join(folder, lr)
            if lp is None or not lp.is_file() or lp.suffix.lower() not in VISUAL_MEDIA_EXTS | {".eps"}:
                errors.append(f"V4 平面稿确认：官方标识文件不存在或格式非图形源稿：{lr}")
        if brand.get("font_licenses_checked") is not True and not str(brand.get("font_license_notes", "")).strip():
            errors.append("V4 平面稿确认：字体授权未核对（需 font_licenses_checked=true 或 font_license_notes 说明开源/授权依据）")
        # 平面交付物中至少有一件正背标/外盒稿或刀版已产出
        arts = [d for d in (data.get("deliverables") or []) if d.get("kind") in ("label_artwork", "box_artwork", "dieline") and d.get("status") in ("已产出", "通过")]
        if not arts:
            errors.append("V4 平面稿确认：没有任何已产出的 label_artwork / box_artwork / dieline 交付物")
        # G06 通过证据若为刀版 SVG，自动做严格图层检查
        for d in data.get("deliverables") or []:
            if d.get("kind") == "dieline" and d.get("status") == "通过":
                for fr in d.get("file_refs") or []:
                    fp = safe_join(folder, fr)
                    if fp and fp.is_file() and fp.suffix.lower() == ".svg":
                        se, sw, _ = check_svg_layers(fp, strict=True)
                        errors.extend([f"刀版放行图层检查未过：{x}" for x in se])

    # 工程门顺序（只要填写了通过记录，无论哪条路线，均不得在前置门“未检查”时跳级判通过；前置“不适用”须已写明 scope_reason）
    for idx_e, gid in enumerate(ENGINEERING_ORDER):
        if emap.get(gid, {}).get("result") != "通过":
            continue
        for prev_gid in ENGINEERING_ORDER[:idx_e]:
            prev_res = emap.get(prev_gid, {}).get("result")
            if prev_res not in ("通过", "不适用"):
                errors.append(f"工程门 {gid} 判通过前，前置门 {prev_gid} 必须已通过或标明不适用（当前：{prev_res or '未记录'}）")

    # 只要 G05 判“通过”，就必须有真实实物/白样照片（不依赖 G06 是否已判），不能用说明文档或电脑效果图代替
    if emap.get("G05", {}).get("result") == "通过":
        sample_imgs = [
            d for d in (data.get("deliverables") or [])
            if d.get("kind") == "sample_photo" and d.get("status") in ("通过", "已产出")
        ]
        photo_refs = emap["G05"].get("evidence_photo_files") or []
        ref_imgs = [r for r in (emap["G05"].get("evidence_refs") or []) if Path(str(r)).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")]
        if not sample_imgs and not photo_refs and not ref_imgs:
            errors.append("工程门 G05 通过：缺少 sample_photo 类型的实物/白样照片交付物或照片证据（不能用说明文档或效果图代替）")

    # ---- 交付物清单（动态槽位，不强制 11 角色） ----
    seen_ids = set()
    deliverables = data.get("deliverables") or []
    for d in deliverables:
        did = str(d.get("id", ""))
        kind = d.get("kind")
        st = d.get("status")
        label = f"交付物 {did or '(无ID)'}"
        if not did or did in seen_ids:
            errors.append(f"{label}：id 为空或重复")
        seen_ids.add(did)
        if kind not in KINDS:
            errors.append(f"{label}：kind 非法 {kind!r}")
        if st not in DELIV_STATUS:
            errors.append(f"{label}：status 非法 {st!r}")
            continue
        if did in ("box_a", "box_b") and not d.get("structure_option_id"):
            warnings.append(f"{label}：沿用了固定槽位 box_a/box_b 但未绑定 structure_option_id；建议改用结构选项 ID 而非硬编码 A/B 槽位")

        if st in ("已产出", "通过"):
            refs = d.get("file_refs") or []
            if not refs:
                errors.append(f"{label}：状态为 {st} 但 file_refs 为空")
            bid = d.get("baseline_id") or active_id
            is_hist = d.get("is_historical_reference") is True
            if not bid or bid not in baselines:
                errors.append(f"{label}：未绑定有效 baseline_id")
            elif active_id and bid != active_id and not is_hist:
                errors.append(f"{label}：引用的基线 {bid} 不是当前有效基线 {active_id}；若用于历史对照展示，须显式标 is_historical_reference=true")
            for r in refs:
                p = safe_join(folder, r)
                if p is None:
                    errors.append(f"{label}：file_ref 非法或越界 {r!r}（禁止 private: 或绝对外部路径）")
                    continue
                if not p.is_file() or p.stat().st_size == 0:
                    errors.append(f"{label}：交付文件不存在或为空 {r}")
                    continue
                if kind in DESIGN_KINDS and p.suffix.lower() == ".md":
                    errors.append(f"{label}：交付物类型为 {kind}，不能用 Markdown 说明文档冒充设计源稿（{r}）")
                # 必须在对应基线 manifest 中登记
                if bid in baselines and r not in baseline_hashes.get(bid, {}):
                    errors.append(f"{label}：交付文件 {r} 未登记进基线 {bid} 的 files 清单（无法追溯冻结版本）")

            if kind == "proposal":
                rendered_bid = d.get("rendered_baseline_id") or bid
                if active_id and rendered_bid != active_id and not is_hist:
                    errors.append(f"{label}：提案 PDF/文件渲染自旧基线 {rendered_bid}，当前批准基线已是 {active_id}；请重出提案或显式声明基线变更说明")
                decl_inv = d.get("declared_invariants") or {}
                for k, v in decl_inv.items():
                    if k in invariants and not _values_equal(v, invariants[k]):
                        errors.append(f"{label}：提案声明参数 {k}={v!r} 与项目当前锁定值 {invariants[k]!r} 不一致（疑似文案改了、器型或参数没同步）")

        if st == "通过":
            if not is_human_signer(d.get("reviewer"), d.get("reviewer_type")):
                errors.append(f"{label}：判为通过但无有效人工确认（reviewer={d.get('reviewer')!r}, reviewer_type={d.get('reviewer_type')!r}）")
            if not valid_date(d.get("checked_at")):
                errors.append(f"{label}：判为通过但 checked_at 缺失或格式错误")
            ev = d.get("file_refs") or d.get("evidence_refs") or []
            if not ev:
                errors.append(f"{label}：判为通过但 file_refs 为空")
            for r in ev:
                ep = safe_join(folder, r)
                if ep is None or not ep.is_file():
                    errors.append(f"{label}：验收证据不存在：{r}")
        if st in ("不适用", "不通过", "未检查") and not str(d.get("reason") or d.get("notes") or "").strip():
            if st == "不适用":
                errors.append(f"{label}：不适用必须写 reason")

    # V6 提案交付通过：不得仍有阻断交付项
    if vmap.get("V6", {}).get("result") == "通过":
        blocking = [d.get("id") for d in deliverables if d.get("status") in ALLOWED_STATES_BLOCKING_V6 and not d.get("optional", False)]
        if blocking:
            errors.append(f"V6 提案交付通过时，仍有未完成的交付物：{blocking}")
        has_proposal = any(d.get("kind") == "proposal" and d.get("status") in ("已产出", "通过") for d in deliverables)
        if not has_proposal:
            errors.append("V6 提案交付通过时，至少需要一件 proposal 类型的交付文件")

    # ---- 8 维人工视觉量表（防 AI 代填、防非半分制、防超界） ----
    for idx, vr in enumerate(data.get("visual_reviews") or []):
        label = f"视觉人工评价[{idx}]"
        scores = vr.get("scores") or {}
        non_null = [v for v in scores.values() if v is not None]
        if non_null and (vr.get("evaluator_type") != "human" or not is_human_signer(vr.get("evaluator"), "human")):
            errors.append(f"{label}：填写了具体分数但评估者不是真人（AI 只能写诊断意见，不能代填人工量表分数）")
        if non_null and not valid_date(vr.get("date")):
            errors.append(f"{label}：已填写分数但缺少合法评价日期 date")
        for dim, val in scores.items():
            if dim not in VISUAL_DIMENSIONS:
                errors.append(f"{label}：未知视觉维度 {dim!r}（标准 8 维见 08）")
            elif val is not None:
                if not isinstance(val, (int, float)) or isinstance(val, bool) or not (1 <= val <= 5) or (val * 2) % 1 != 0:
                    errors.append(f"{label}：{dim} 分数 {val!r} 非法（须为 1.0–5.0 的半分步进）")

    return errors, warnings


def scan_public_tree(repo_root: Path | str) -> tuple[list[str], list[str]]:
    """公开仓模式：扫描整个公开仓中是否混入私有项目或设计源文件，并检查 99 下的 v2 项目。"""
    root = Path(repo_root).resolve()
    errors: list[str] = []
    warnings: list[str] = []
    p99 = root / "99-包装设计项目"
    checked_dirs = []
    if p99.is_dir():
        for d in sorted(p99.iterdir()):
            if d.is_dir() and re.match(r"^(PROJECT-\d{4}|DRAFT-)", d.name):
                checked_dirs.append(d)
                if (d / "project.json").is_file():
                    e, w = validate_project(d, public_repo=True)
                    errors.extend(e)
                    warnings.extend(w)
                else:
                    # 旧版公开项目目录只检查是否塞入私有源文件或 private: 伪引用
                    for f in d.rglob("*"):
                        if f.is_file() and f.suffix.lower() in FORBIDDEN_PUBLIC_EXTS:
                            errors.append(f"公开仓 99 项目混入私有源稿：{f.relative_to(root)}")
    # 全仓大文件与压缩包检查（非 .git）
    for f in root.rglob("*"):
        if not f.is_file() or ".git" in f.parts:
            continue
        if f.suffix.lower() in (".zip", ".7z", ".rar") and f.stat().st_size > 2 * 1024 * 1024:
            errors.append(f"公开仓存在大于 2MB 的压缩包（易含未公开源稿）：{f.relative_to(root)}")
    return errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", help="单个项目目录路径")
    ap.add_argument("--public-repo", help="公开仓根目录路径：扫描公开仓并校验其中项目不泄密")
    ap.add_argument("--all-under", help="扫描指定目录下所有含 project.json 的项目目录")
    ap.add_argument("--no-hash", action="store_true", help="只检查路径与结构，不计算 SHA-256（快速预览）")
    ap.add_argument("--strict-svg", action="store_true", help="对基线内所有刀版 SVG 强制图层与散落节点检查")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    all_errors, all_warnings = [], []
    if args.project:
        e, w = validate_project(Path(args.project), compute_hash=not args.no_hash)
        all_errors += e
        all_warnings += w
        if args.strict_svg:
            folder = Path(args.project)
            data = json.loads((folder / "project.json").read_text(encoding="utf-8-sig"))
            for b in data.get("baselines") or []:
                for fe in b.get("files") or []:
                    if fe.get("kind") == "dieline" and str(fe.get("path", "")).lower().endswith(".svg"):
                        fp = safe_join(folder, fe["path"])
                        if fp and fp.is_file():
                            se, sw, _ = check_svg_layers(fp, strict=True)
                            all_errors += [f"严格刀版检查：{x}" for x in se]
                            all_warnings += sw
    if args.all_under:
        base = Path(args.all_under)
        for pj in sorted(base.rglob("project.json")):
            if "inbox" in pj.parts or "_drafts" in pj.parts:
                # 草稿也检查基本 JSON，但若缺 reserved_issue 在草稿态不报错（validate_project 已按 DRAFT 豁免）
                if "inbox" in pj.parts:
                    continue
            e, w = validate_project(pj.parent, compute_hash=not args.no_hash)
            all_errors += e
            all_warnings += w
    if args.public_repo:
        e, w = scan_public_tree(Path(args.public_repo))
        all_errors += e
        all_warnings += w
    if not (args.project or args.all_under or args.public_repo):
        ap.error("请指定 --project、--all-under 或 --public-repo 之一")

    # 去重保序
    all_errors = list(dict.fromkeys(all_errors))
    all_warnings = list(dict.fromkeys(all_warnings))
    if args.json:
        print(json.dumps({"ok": not all_errors, "errors": all_errors, "warnings": all_warnings}, ensure_ascii=False, indent=2))
    else:
        for x in all_errors:
            print("ERROR:", x)
        for x in all_warnings:
            print("WARN:", x)
        if not all_errors:
            print(f"OK: v2 基线与项目校验通过（{len(all_warnings)} 条提示）。")
    return 0 if not all_errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
