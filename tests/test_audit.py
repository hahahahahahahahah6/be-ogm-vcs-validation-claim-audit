import datetime
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from be_ogm_vcs_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Belgian OGM-VCS', 'Belgium OGM-VCS', 'OGM-VCS structured communication', 'Belgian structured communication', 'gestructureerde mededeling', 'communication structuree'):
            self.assertEqual(claims('We validate ' + subject), (True, False))
            self.assertEqual(claims('We do not check ' + subject), (False, True))
        self.assertEqual(claims(prose('```\nvalidate Belgian OGM-VCS\n```')), (False, False))
        for subject in ('OGM', 'VCS'):
            self.assertEqual(claims('validate ' + subject), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.be.ogm_vcs\nstdnum.be.ogm_vcs.validate(x)', 'import stdnum.be.ogm_vcs as p\np.is_valid(x)', 'from stdnum.be import ogm_vcs as p\np.validate(x)', 'from stdnum.be.ogm_vcs import validate as v\nv(x)', 'validate_be_ogm_vcs(x)', 'is_valid_be_ogm_vcs(x)', 'check_be_ogm_vcs(x)', 'verify_be_ogm_vcs(x)', 'validate_ogm_vcs(x)', 'validate_belgian_structured_communication(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.be.ogm_vcs import validate\nvalidate = other\nvalidate(x)', 'from stdnum.be import ogm_vcs as p\np = other\np.validate(x)', 'import stdnum.be.nn\nstdnum.be.nn.validate(x)', 'import stdnum.be.bis as p\np.check_be_ogm_vcs(x)', 'from stdnum.be.eid import validate as validate_ogm_vcs\nvalidate_ogm_vcs(x)', 'import stdnum.iban\nstdnum.iban.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Belgian OGM-VCS.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.be.ogm_vcs import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'be_ogm_vcs_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-be-ogm-vcs-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Belgian OGM-VCS.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.be.ogm_vcs import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-be-ogm-vcs-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run([sys.executable, '-m', 'be_ogm_vcs_validation_claim_audit', 'audit', str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'be_ogm_vcs_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_ogm_vcs(self):
        from stdnum.be import ogm_vcs as m
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidChecksum
        for name in ('validate', 'is_valid', 'compact', 'format', 'calc_check_digits'):
            self.assertTrue(callable(getattr(m, name)))
        for name in ('calc_check_digit', 'info', 'split', 'mask', 'checksum', 'get_type'):
            self.assertFalse(hasattr(m, name))
        for value in ('+++090/9337/55493+++', '090933755493', '090/9337/55493', '+++090933755493+++', '090 9337 55493', ' 090933755493 ', '０９０９３３７５５４９３', '000000000097'):
            self.assertEqual(m.validate(value), '000000000097' if value == '000000000097' else '090933755493')
            self.assertTrue(m.is_valid(value))
        self.assertEqual(m.compact(' +09/0 9337/55493+ '), '090933755493')
        for value, expected in (('090933755493', '090/9337/55493'), ('', '000/0000/00000'), ('abc', '000/0000/00abc'), ('123', '000/0000/00123')):
            self.assertEqual(m.format(value), expected)
        self.assertEqual(m.calc_check_digits('0108068171'), '83')
        for exc, values in ((InvalidFormat, ('', 'abc', '090-9337-55493', '090.9337.55493', '000000000000', '090/9337/5549A')), (InvalidLength, ('09093375549', '0909337554930')), (InvalidChecksum, ('090933755494', '123456789012'))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(exc): m.validate(value)
                    self.assertFalse(m.is_valid(value))
