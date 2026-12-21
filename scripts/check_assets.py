"""Consistency checks for the educational layouts and bilingual style profiles."""
import json
from math import isfinite
from xml.etree import ElementTree as ET

SYSTEMS = set('style_identity color_system lighting_system composition_system scale_system painting_language edge_hierarchy finish_control information_density material_system subject_system anchor_system tension_system'.split())
FIELDS = set('style_identity color_system material_finish typography illustration_language composition texture ornament_system lighting information_density'.split())


def profile(obj, locale, folder, cases):
    def require(ok, reason):
        if not ok:
            raise ValueError(reason)
    style = obj['style_profile']
    pack = obj['packaging']
    ref = pack['source_case']
    require(obj['locale'] == locale and f"{style['id']}@v{style['version']}" == folder, 'identity')
    require(ref in cases and pack['evidence_path'] == cases[ref], 'case evidence')
    require(set(style['systems']) == SYSTEMS and set(pack['field_map']) == FIELDS, 'systems')
    require(all(v and set(v) <= SYSTEMS for v in pack['field_map'].values()), 'field map')
    require(obj['theme'] is None and obj['adaptation'] == [], 'base profile')
    signature = []
    seen = set()
    for key in sorted(SYSTEMS):
        spec = style['systems'][key]
        require(isinstance(spec['locked'], list) and isinstance(spec['adaptive'], list), key)
        signature.append(len(spec['locked']))
        for rule in spec['adaptive']:
            require(rule['id'] not in seen, 'duplicate rule')
            seen.add(rule['id'])
            ids = [c['id'] for c in rule['cases']]
            require(len(set(ids)) == len(ids) and rule['default_case'] in ids, 'branch')
            require(all(c['when'] and c['use'] for c in rule['cases']), 'empty instruction')
            signature.append((key, rule['id'], ids, rule['default_case']))
    return pack, signature, obj['format'], len(style['negative_prompt'])


def diagram(file, bounds, count):
    svg = ET.parse(file).getroot()
    if (svg.get('width'), svg.get('height'), svg.get('viewBox')) != ('297mm','210mm','0 0 297 210'):
        raise ValueError('default sheet must be A4')
    layers = {g.get('id'): g for g in svg.findall('{*}g')}
    if set(layers) != {'GLUE','CUT','CREASE','NOTES'}:
        raise ValueError('layer names')
    def points(el):
        coords = [tuple(map(float, pair.split(','))) for pair in el.attrib['points'].split()]
        if not all(isfinite(x) and isfinite(y) and 0 <= x <= 297 and 0 <= y <= 210 for x,y in coords):
            raise ValueError('sheet extents')
        return coords
    polygons = layers['CUT'].findall('{*}polygon')
    if len(polygons) != 1:
        raise ValueError('one closed cut outline expected')
    cut = points(polygons[0])
    if len(set(cut)) != len(cut):
        raise ValueError('repeated vertex')
    extents = tuple(round(max(axis)-min(axis), 4) for axis in zip(*cut))
    if extents != bounds:
        raise ValueError('cut bounds')
    segments = [points(e) for e in layers['CREASE'].findall('{*}polyline')]
    if len(segments) != count or any(len(s) != 2 or s[0] == s[1] for s in segments):
        raise ValueError('crease count or length')
    if len({frozenset(s) for s in segments}) != count:
        raise ValueError('repeated crease')


def check_assets(root, index):
    errors = []
    cases = {r['case_id']: r['path'].replace('00-案例概览与原图来源.md','05-视觉编码分析.md')
             for r in index}
    directory = root / '07-视觉风格库'
    folders = {'botanical-night@v1', 'white-index@v1'}
    folders.update(p.name for p in directory.glob('*@v*') if p.is_dir())
    for folder in sorted(folders):
        try:
            specs = [profile(json.loads((directory / folder / name).read_text(encoding='utf-8-sig')),
                             locale, folder, cases)
                     for locale,name in [('zh-CN','母版.zh.json'),('en','master.en.json')]]
            if specs[0] != specs[1]:
                raise ValueError('bilingual mismatch')
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            errors.append(f'style profile {folder}: {exc}')
    samples = root / '04-结构与刀版' / '教学刀版'
    for kind, extents, count in [('RTE',(194.88,166),12), ('STE',(194.88,166),12),
                                 ('SLEEVE',(209.52,110),4), ('TRAY',(156,118),8)]:
        try:
            diagram(samples / (kind + '.svg'), extents, count)
        except (ET.ParseError, OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f'dieline {kind}: {exc}')
    return errors
