from pathlib import Path

from weft.runner import run_in_checkout

ROOT = Path(__file__).parent.parent


def test_the_evidence_of_req_1_is_complete():
    run = run_in_checkout(ROOT, "test-evidence", "main", "REQ-1")
    assert run.content is not None, run.findings
