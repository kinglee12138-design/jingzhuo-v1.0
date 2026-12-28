"""Verify the pre-committed protocol and proof of review before opening any corpus.

Synthetic mode checks only the public files and the two *declared* digest values.
The live path has no override for the source, the review location or the receipt.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path, PurePosixPath

KIT = "jz_lvshi_confirm_v1"
ENGINE = "aiXIANGFA/jingzhuo-v1-desktop/app/bazi_calibration.py"
LV = "jz_clean_v1/lvshi/"
DATA = LV + "merged/lvshi_merged.jsonl"
MANIFEST = LV + "sealed/SHA256SUMS.txt"
PINS = {
    DATA: "d5f98c2e51bd5fcc0b7258741d460452ba861f8bf96aba739f2c070b0cb3863b",
    MANIFEST: "138589482be33e30e2f99fbe1c264d57f42a21207ea4e61686ae10f97a8c3e4e",
}
# These names and counts were supplied by the custodian, without reading the manifest.
SCOPES = {LV + "merged/": 4, LV + "merge.py": 1, LV + "labels/": 6, LV + "v2/": 4,
          LV + "scan/": 5, LV + "sealed/": 2, "jz_lvshi_clean_v1/qa_chatgpt/": 29}
PUBLIC = {ENGINE} | {KIT + "/" + x for x in (
    "PREREG.md", "FEATURES.md", "README.md", "requirements.txt",
    "scripts/seal_guard.py", "scripts/lvshi_confirm_features.py",
    "scripts/run_lvshi_confirm.py", "scripts/confirm_stats.py", "scripts/cohort.py",
    "tests/conftest.py", "tests/test_features.py", "tests/test_lvshi_confirm.py",
)}
LOCK = KIT + "/locked_inputs.sha256"


class GateError(RuntimeError):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()


def valid_name(name):
    p = PurePosixPath(name)
    if (not name or str(p) != name or p.is_absolute() or '\\' in name or
            any(part.startswith('.') or '\0' in part for part in p.parts)):
        raise GateError("Unsafe manifest path")


def safe(root: Path, name: str) -> Path:
    valid_name(name)
    node = root
    for part in PurePosixPath(name).parts:
        node = node / part
        if node.is_symlink():
            raise GateError("Unexpected symlink")
    if not node.is_file():
        raise GateError("Missing required file: " + name)
    return node


def parse_manifest(raw):
    found = {}
    for line in raw.decode('utf-8').splitlines():
        match = re.fullmatch(r'([0-9a-fA-F]{64}) [ *](.+)', line)
        if match is None:
            raise GateError("Malformed SHA-256 line")
        value, name = match.groups()
        valid_name(name)
        if name in found:
            raise GateError("Duplicate path in SHA-256 list")
        found[name] = value.lower()
    if not found:
        raise GateError("Empty SHA-256 list")
    return found


def check_public(root):
    raw = safe(root, LOCK).read_bytes()
    entries = parse_manifest(raw)
    if set(entries) != PUBLIC | set(PINS) or any(entries[p] != h for p,h in PINS.items()):
        raise GateError("Locked file set or the custodian's declared hashes changed")
    for name in sorted(PUBLIC):
        if digest(safe(root, name).read_bytes()) != entries[name]:
            raise GateError("Public input digest mismatch: " + name)
    return digest(raw)


def check_inventory(entries):
    if entries.get(DATA) != PINS[DATA]:
        raise GateError("Main data entry missing or inconsistent")
    counts = Counter()
    for name in entries:
        scopes = [s for s in SCOPES if name.startswith(s) and (s.endswith('/') or s == name)]
        if len(scopes) != 1:
            raise GateError("File outside reviewed scopes")
        if name.startswith(LV + "labels/") and not re.fullmatch(r'shard_[1-6]\.jsonl', Path(name).name):
            raise GateError("Unapproved label draft")
        if name.startswith(LV+"sealed/") and name not in (LV+"sealed/GEMINI_REVIEW.md",
                                                         LV+"sealed/SEAL_MANIFEST.md"):
            raise GateError("Unknown sealed metadata")
        counts[scopes[0]] += 1
    if dict(counts) != SCOPES:
        raise GateError("Manifest inventory mismatch")


def exclusive_write(path, payload):
    with path.open('xb') as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())


def bind_review(root, lock_sha):
    """Recorded human review is a workflow requirement, not a digital signature."""
    approval_path = safe(root, KIT + '/review_approval.json')
    raw = approval_path.read_bytes()
    review = json.loads(raw)
    expected = dict(custodian="Gemini", reviewer="DeepSeek", decision="approved_once",
                    sealed_sha256=PINS[MANIFEST], data_sha256=PINS[DATA],
                    locked_inputs_sha256=lock_sha)
    if not isinstance(review, dict) or any(review.get(k) != v for k,v in expected.items()):
        raise GateError("No review for this precise seal and code lock")
    if not isinstance(review.get('review_ref'), str) or not review['review_ref'].strip():
        raise GateError("Missing review reference")
    return digest(raw)


def committed_lock(root, lock_sha):
    """Read only the suite lock at the local commit, never stage data or follow its paths."""
    command=['git','-C',str(root),'show','HEAD:'+LOCK]
    result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=False)
    if result.returncode or digest(result.stdout) != lock_sha:
        raise GateError("The pre-run lock must already be committed locally")


def open_once(root, lock_sha):
    # Recheck local lock immediately before the single-use path.
    if check_public(root) != lock_sha:
        raise GateError("Input lock changed")
    receipt = root / KIT / 'results_once'
    if receipt.exists() or receipt.is_symlink():
        raise GateError("Single-use receipt already exists")
    review_sha = bind_review(root, lock_sha)
    committed_lock(root,lock_sha)
    raw = safe(root, MANIFEST).read_bytes()
    if digest(raw) != PINS[MANIFEST]:
        raise GateError("Seal digest mismatch")
    entries = parse_manifest(raw)
    check_inventory(entries)
    # Claim before reading ANY listed file, including ancillary private copies.
    try:
        receipt.mkdir(mode=0o700, exist_ok=False)
    except FileExistsError as exc:
        raise GateError("Single-use claim already taken") from exc
    proof = {'locked_inputs_sha256': lock_sha, 'approval_sha256': review_sha,
             'sealed_sha256': digest(raw), 'data_sha256': PINS[DATA], 'files': len(entries)}
    exclusive_write(receipt/'OPENED.json', json.dumps(proof, sort_keys=True).encode())
    # Read main payload last, then parse these same verified bytes. No second open.
    for name in sorted(entries, key=lambda n:(n == DATA, n)):
        data = safe(root, name).read_bytes()
        if digest(data) != entries[name]:
            raise GateError("Sealed integrity check failed, claim retained")
    return receipt, data, proof
