"""Mutation tests on isolated copies. Run python -m unittest discover -s tests."""
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.recommend_design import candidates, FULL_ROUTES, FULL_ROLES
from scripts.validate_repo import ROOT, validate
from scripts.check_full_project import check_full_project
import csv


class ValidationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'repo'
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns(
            '.git', '__pycache__', '.venv', '*.psd', '*.ai', '*.zip', '*.mp4'))

    def change(self, name, old, new):
        path = self.root / name
        body = path.read_text(encoding='utf-8')
        self.assertIn(old, body)
        path.write_text(body.replace(old, new, 1), encoding='utf-8')

    def check_error(self, fragment):
        errors = validate(self.root)
        self.assertTrue(any(fragment in e for e in errors), errors)

    def test_extension(self):
        (self.root / '03-包装材料/新材料.md').write_text('# 材料', encoding='utf-8')
        self.assertEqual(validate(self.root), [])

    def test_link(self):
        self.change('README.md', '# ', '[错误](../missing.md)\n# ')
        self.check_error('escaping link')

    def test_case_mismatch(self):
        self.change('02-包装案例库/案例索引.csv', 'S03,review-needed', 'S04,review-needed')
        self.check_error('index mismatch')

    def test_duplicate(self):
        self.change('03-包装材料/材料选型.csv', 'MAT-0002', 'MAT-0001')
        self.check_error('duplicate key')

    def test_scoring_drift(self):
        self.change('08-包装评估与测试/02-人工评估表.csv', '货架表现力', '错误维度')
        self.check_error('score template drift')

    def test_missing_module(self):
        (self.root / '04-结构与刀版').rename(self.root / '临时')
        self.check_error('missing file')

    def test_case_image(self):
        (self.root / '01-包装类型与结构/bad.png').touch()
        self.check_error('image in 01')

    def test_date(self):
        self.change('09-法规与标准库/标准索引.csv', '待实施,2027-03-16', '现行,2027-03-16')
        self.check_error('standard timeline')

    def test_unregistered_project(self):
        (self.root / '99-包装设计项目/PROJECT-9999-错误').mkdir()
        self.check_error('project ledger')

    def test_dieline(self):
        self.change('04-结构与刀版/教学刀版/RTE.svg', 'id="CREASE"', 'id="BAD"')
        self.check_error('dieline RTE')

    def test_style_branches(self):
        self.change('07-视觉风格库/white-index@v1/母版.zh.json',
                    '"default_case": "main"', '"default_case": "missing"')
        self.check_error('style profile')

    def test_style_evidence(self):
        self.change('07-视觉风格库/botanical-night@v1/master.en.json',
                    '"source_case": "03-CASE-0001"', '"source_case": "09-CASE-0001"')
        self.check_error('case evidence')

    def test_routes(self):
        results = candidates('白酒礼盒 结构 标签 成本 运输')
        self.assertTrue(all((ROOT / row['path']).is_file() for row in results))
        self.assertTrue(any('02-CASE-0038' in row['path'] for row in results))
        self.assertFalse(any('02-CASE-0001' in row['path'] for row in results))
        for q in ('白酒 跨品类 瓶', '白酒 对照 02-CASE-0001', '可口可乐曲线玻璃瓶'):
            self.assertTrue(any('02-CASE-0001' in r['path'] for r in candidates(q)))

    def test_visual_workflow(self):
        for q, expected in [('包装视觉设计', '包装视觉设计工作路线'),
                            ('同龙不同年份', '从草图到系列平面稿'),
                            ('白酒全案只做展板', '视觉提案与展板交付'),
                            ('国缘2049', '02-CASE-0039'),
                            ('辞典酱酒', '02-CASE-0040')]:
            rows = candidates(q)
            self.assertIn(expected, rows[0]['path'])
            self.assertTrue(all((ROOT / r['path']).is_file() for r in rows))
        for q in ('井序只改水纹', '白酒全案只出效果图'):
            rows = candidates(q)
            self.assertTrue(all(r['path'].startswith('07-') for r in rows))
            self.assertTrue(any('布光' in r['path'] for r in rows))
        self.assertEqual(len(candidates('白酒全案只做展板')), 1)
        rows = candidates('年份原浆白酒全案')
        for name in ('从产品依据到包装形态', '从草图到系列平面稿', '布光', '展板'):
            self.assertTrue(any(name in row['path'] for row in rows))

    def test_visual_assets(self):
        import xml.etree.ElementTree as ET
        for rel, groups in [
            ('10-项目阶段模板/03-结构设计/瓶型九稿.svg', {a + b for a in 'ABC' for b in '123'}),
            ('06-视觉设计与法规标注/同形三版.svg', {'layout-1', 'layout-2', 'layout-3'}),
            ('10-项目阶段模板/04-视觉设计/瓶体三视图.svg', set()),
            ('10-项目阶段模板/04-视觉设计/纸盒展开与成型.svg', {'front', 'side'}),
        ]:
            svg = ET.parse(self.root / rel).getroot()
            ids = [n.get('id') for n in svg.iter() if n.get('id')]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertTrue(groups <= set(ids))
            for use in svg.findall('.//{http://www.w3.org/2000/svg}use'):
                self.assertIn(use.attrib['href'].lstrip('#'), ids)
        res = candidates('只做包装平面图、三视图和瓶身效果图')
        for part in ('从草图到系列平面稿', '图纸与效果图核对', '布光'):
            self.assertTrue(any(part in x['path'] for x in res))

    def test_full_routes(self):
        for q in ('白酒包装全案设计', '井序产品全案', '双方案酒瓶礼盒'):
            res = candidates(q)
            self.assertEqual(res[0]['required_roles'], FULL_ROLES)
            self.assertEqual(res[0]['scope'], '白酒全案')
            self.assertTrue(set(x[0] for x in FULL_ROUTES) <= {x['path'] for x in res})
        res = candidates('商业量产 白酒全案')
        self.assertIn('production_evidence', res[0]['required_roles'])

    def test_partial_routes(self):
        for q in ('仅瓶身效果图', '更换瓶盖颜色', '白酒全案仅瓶身效果图'):
            res = candidates(q)
            self.assertFalse(any(r.get('scope') == '白酒全案' for r in res))
            self.assertTrue(all(r['path'].startswith('07-') for r in res))

    def full_folder(self):
        return self.root / '99-包装设计项目/PROJECT-0001-井序'

    def rewrite_csv(self, name, transform):
        path = self.full_folder() / name
        with path.open(encoding='utf-8', newline='') as f:
            reader = csv.DictReader(f)
            rows, names = list(reader), reader.fieldnames
        with path.open('w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=names)
            w.writeheader()
            w.writerows(transform(rows))

    def test_draft_is_not_delivery(self):
        self.assertEqual(validate(self.root), [])
        self.assertTrue(any('unfulfilled role' in e for e in check_full_project(self.full_folder(), delivery=True)))

    def test_missing_full_role(self):
        self.rewrite_csv('白酒全案清单.csv', lambda rows: [r for r in rows if r['role_id'] != 'closure'])
        self.assertTrue(any('missing role JX-01/closure' in e for e in check_full_project(self.full_folder(), delivery=True)))

    def test_version_drift(self):
        self.change('99-包装设计项目/PROJECT-0001-井序/白酒全案清单.csv', 'R02,R02', 'R01,R02')
        self.check_error('version or level drift')

    def test_missing_source(self):
        self.rewrite_csv('白酒全案清单.csv', lambda rows: [
            dict(r, source_ref='missing.svg') if r['role_id'] == 'bottle' else r for r in rows])
        self.check_error('missing deliverable/source')

    def test_fake_gate_pass(self):
        for gate in ('G05','G07','G08'):
            self.rewrite_csv('门禁记录.csv', lambda rows: [
                dict(r, check_result='通过') if r['gate_id'] == gate else r for r in rows])
            self.check_error('gate approval without evidence/signoff')
            self.check_error('concept cannot pass physical gate')

    def test_fake_role_pass(self):
        self.rewrite_csv('白酒全案清单.csv', lambda rows: [
            dict(r, status='通过') if r['role_id'] == 'bottle' else r for r in rows])
        self.check_error('pass without evidence')

    def test_missing_declared_sku(self):
        self.change('99-包装设计项目/PROJECT-0001-井序/00-项目说明.md', 'sku_ids: JX-01', 'sku_ids: JX-01 JX-02')
        self.assertTrue(any('missing declared SKU JX-02' in e for e in check_full_project(self.full_folder(), delivery=True)))

    def test_incomplete_cannot_be_delivered(self):
        self.change('99-包装设计项目/PROJECT-0001-井序/00-项目说明.md', 'status: 设计中', 'status: 已交付')
        self.check_error('unfulfilled role')

    def test_visual_score_template(self):
        self.change('08-包装评估与测试/视觉设计人工评价表.csv', '摄影表现,', '错误维度,')
        self.check_error('visual rubric dimensions')



if __name__ == '__main__':
    unittest.main()
