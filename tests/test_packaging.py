"""Mutation tests on isolated copies. Run python -m unittest discover -s tests."""
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.recommend_design import candidates
from scripts.validate_repo import ROOT, validate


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
        self.assertTrue(any('02-CASE-0001' in row['path'] for row in results))


if __name__ == '__main__':
    unittest.main()
