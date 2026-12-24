"""Run conformance tests against BOOTSTRAP_ANSWERS.json.

Exit 0 if all tests pass. Exit 1 otherwise.
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "05_handoff" / "output"
TESTS = OUT / "CONFORMANCE_TESTS.json"
ANSWERS = OUT / "BOOTSTRAP_ANSWERS.json"

if not TESTS.exists():
    print("FAIL: CONFORMANCE_TESTS.json missing")
    sys.exit(1)
if not ANSWERS.exists():
    print("FAIL: BOOTSTRAP_ANSWERS.json missing — new agent must answer tests first")
    sys.exit(1)

tests = json.loads(TESTS.read_text(encoding="utf-8"))
answers = json.loads(ANSWERS.read_text(encoding="utf-8"))

def norm(s):
    return re.sub(r"\s+", " ", str(s).lower()).strip()

fails = []
for t in tests:
    tid = t["id"]
    answer = answers.get(tid, "")
    if not answer:
        fails.append((tid, "MISSING_ANSWER", None))
        continue
    na = norm(answer)
    for expected in t["expect_contains"]:
        if norm(expected) not in na:
            fails.append((tid, "MISSING_SUBSTRING", expected))

if fails:
    print(f"FAIL: {len(fails)} missing items")
    for tid, reason, item in fails:
        print(f"  {tid}: {reason} -> {item!r}")
    sys.exit(1)

print(f"PASS: {len(tests)}/{len(tests)} conformance tests")