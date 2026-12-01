"""Re-run adversarial production-validator challenges; FAIL remains intentional evidence.

Controlled model verdicts are not live model error-rate measurements. This is
separate from the unit suite and must exit nonzero while release blockers remain.
"""
from pathlib import Path
import json
import runpy

ROOT = Path(__file__).resolve().parents[2]
if __name__ == '__main__':
    audit = runpy.run_path(str(ROOT / 'docs/audit/reproduce_release_findings.py'))
    audit['challenges']()
    records = audit['RESULTS']
    output = {'boundary': 'Adversarial controlled verdicts against current production validators, not live model accuracy.',
              'results': records}
    (ROOT / 'docs/audit-fixes/content-gate-evidence.json').write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    for record in records:
        print(record['id'], record['status'])
    raise SystemExit(any(record['status'] == 'FAIL' for record in records))
