"""Build MANIFEST.json — SHA-256 hashes of all tracked files.

Excludes: 05_handoff/output/MANIFEST.json (self), 05_handoff/output/BOOTSTRAP_ANSWERS.json (transient).
"""
import hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "05_handoff" / "output"
OUT.mkdir(parents=True, exist_ok=True)

EXCLUDE = {
    "05_handoff/output/MANIFEST.json",
    "05_handoff/output/BOOTSTRAP_ANSWERS.json",
}

def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout

tracked = subprocess.run(
    ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
).stdout.decode().split("\0")

files = {}
missing = []
for p in filter(None, tracked):
    if p in EXCLUDE:
        continue
    fp = ROOT / p
    if not fp.is_file():
        missing.append(p)
        continue
    files[p] = hashlib.sha256(fp.read_bytes()).hexdigest()

commit = git("rev-parse", "HEAD").strip()
dirty_lines = [l for l in git("status", "--porcelain").strip().splitlines()
               if "05_handoff/output/MANIFEST.json" not in l
               and "BOOTSTRAP_ANSWERS.json" not in l]

manifest = {
    "commit": commit,
    "generated_from_clean_tree": not dirty_lines,
    "dirty_files": dirty_lines,
    "file_count": len(files),
    "files": files,
}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print(f"MANIFEST.json written: commit={commit[:10]} files={len(files)} dirty={'yes' if dirty_lines else 'no'}")
if missing:
    print(f"WARN: {len(missing)} tracked files missing on disk:", missing[:5], "...")