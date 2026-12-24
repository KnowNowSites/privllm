"""Verify MANIFEST.json against current files.

Exit 0 if all hashes match. Exit 1 and list mismatches otherwise.
Commit field is informational (not checked against HEAD).
"""
import hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "05_handoff" / "output" / "MANIFEST.json"
EXCLUDE = {
    "05_handoff/output/MANIFEST.json",
    "05_handoff/output/BOOTSTRAP_ANSWERS.json",
}

if not MANIFEST.exists():
    print("FAIL: MANIFEST.json missing — run build_manifest.py first")
    sys.exit(1)

m = json.loads(MANIFEST.read_text(encoding="utf-8"))
expected = m["files"]

changed, removed, added = [], [], []
for p, h in expected.items():
    fp = ROOT / p
    if not fp.is_file():
        removed.append(p)
        continue
    actual = hashlib.sha256(fp.read_bytes()).hexdigest()
    if actual != h:
        changed.append(p)

tracked = subprocess.run(
    ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
).stdout.decode().split("\0")
for p in filter(None, tracked):
    if p in EXCLUDE:
        continue
    if p not in expected:
        added.append(p)

print(f"Manifest commit: {m['commit'][:10]}")
print(f"Files in manifest: {len(expected)}")
print(f"Changed: {len(changed)}  Removed: {len(removed)}  Added: {len(added)}")
if changed: print("CHANGED:", changed[:10])
if removed: print("REMOVED:", removed[:10])
if added:   print("ADDED:", added[:10])

if changed or removed or added:
    print("FAIL: manifest drift detected")
    sys.exit(1)
print("OK: all hashes match")