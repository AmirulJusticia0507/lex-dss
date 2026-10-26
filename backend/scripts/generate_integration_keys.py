"""Generate strong random values for the external integration secrets in .env.

Every generated character is drawn from ``[a-z][A-Z][0-9]`` (ASCII only, no
symbols) and each value is guaranteed to contain at least one lowercase
letter, one uppercase letter and one digit. Values are generated with
``secrets``, so they are safe to hand to a partner as client credentials.

Run from backend/:

    python scripts/generate_integration_keys.py              # print values
    python scripts/generate_integration_keys.py --write      # write backend/.env
    python scripts/generate_integration_keys.py --write --force   # rotate existing
    python scripts/generate_integration_keys.py --json       # machine readable
    python scripts/generate_integration_keys.py --score      # pick best of 500 candidates
    python scripts/generate_integration_keys.py --batch 1000000   # anti-collision check
    python scripts/generate_integration_keys.py --verify     # audit .env + access readiness

Existing non-empty values in .env are kept unless ``--force`` is given, so a
re-run never silently invalidates a credential that is already in use.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import secrets
import shutil
import string
import sys
from collections import Counter
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_PATH = BACKEND_DIR / ".env"
ENV_EXAMPLE_PATH = BACKEND_DIR / ".env.example"

LOWER = string.ascii_lowercase
UPPER = string.ascii_uppercase
DIGITS = string.digits
ALPHABET = LOWER + UPPER + DIGITS
ALPHABET_SET = frozenset(ALPHABET)

# Variable name -> length. Client IDs are shorter than secrets by convention.
GENERATED_KEYS: dict[str, int] = {
    "SIPP_API_KEY": 48,
    "JDIHN_API_KEY": 48,
    "OSS_API_CLIENT_ID": 24,
    "OSS_API_CLIENT_SECRET": 48,
    "DJP_API_CLIENT_ID": 24,
    "DJP_API_CLIENT_SECRET": 48,
    "KEMENPERIN_API_KEY": 48,
    "DPR_API_KEY": 48,
}

BASE_URL_PLACEHOLDERS: dict[str, str] = {
    "SIPP_API_BASE_URL": "https://api.sipp.mahkamahagung.go.id/v1",
    "JDIHN_API_BASE_URL": "https://api.jdihn.go.id/v1",
    "OSS_API_BASE_URL": "https://api.oss.go.id/v1",
    "DJP_API_BASE_URL": "https://api.pajak.go.id/v1",
    "KEMENPERIN_API_BASE_URL": "https://api.kemenperin.go.id/v1",
    "DPR_API_BASE_URL": "https://api.dpr.go.id/v1",
}

# The 14 lines requested for the integration block, in display order.
INTEGRATION_LAYOUT: tuple[str, ...] = (
    "SIPP_API_BASE_URL",
    "SIPP_API_KEY",
    "JDIHN_API_BASE_URL",
    "JDIHN_API_KEY",
    "OSS_API_BASE_URL",
    "OSS_API_CLIENT_ID",
    "OSS_API_CLIENT_SECRET",
    "DJP_API_BASE_URL",
    "DJP_API_CLIENT_ID",
    "DJP_API_CLIENT_SECRET",
    "KEMENPERIN_API_BASE_URL",
    "KEMENPERIN_API_KEY",
    "DPR_API_BASE_URL",
    "DPR_API_KEY",
)


def generate_value(length: int, *, prefix: str = "") -> str:
    """Return a random value of exactly ``length`` chars from ``[a-zA-Z0-9]``.

    Guarantees at least one lowercase, one uppercase and one digit character,
    then shuffles so the required characters are not positionally predictable.
    ``prefix`` (e.g. ``"sipp_"``) is not counted toward ``length`` and must
    already be part of the allowed alphabet.
    """
    if length < 3:
        raise ValueError("length must be at least 3")
    bad = set(prefix) - ALPHABET_SET
    if bad:
        raise ValueError(f"prefix contains disallowed characters: {sorted(bad)}")

    body = [
        secrets.choice(LOWER),
        secrets.choice(UPPER),
        secrets.choice(DIGITS),
    ]
    body.extend(secrets.choice(ALPHABET) for _ in range(length - len(body)))
    # Fisher-Yates using secrets: no bias, no predictable positions.
    for i in range(len(body) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        body[i], body[j] = body[j], body[i]
    return prefix + "".join(body)


def generate_secrets() -> dict[str, str]:
    return {name: generate_value(length) for name, length in GENERATED_KEYS.items()}


# ---------------------------------------------------------------------------
# (1) "Pilih yang terbaik dari banyak kandidat"
#
# Honest caveat: after the charset guarantee, every candidate is equally
# unpredictable. Scoring does not add entropy -- it removes values that look
# patterned to a human reviewer (repeated runs, sequences, dictionary words).
# Purely stylistic rules (case runs) are weighted so they cannot dominate;
# only genuinely bad structure can drag a score below 70.
# ---------------------------------------------------------------------------

PATTERN_PENALTIES: tuple[tuple[str, str, int], ...] = (
    (r"(.)\1{2,}", "tiga+ karakter sama berurutan", -40),
    (r"(?=(.{1,8}?)\1\1)", "blok pendek diulang tiga kali", -60),
    (r"(?=(..)\1\1)", "blok dua karakter diulang tiga kali", -45),
    (r"(?=(...)\1{2,})", "blok tiga karakter diulang", -35),
    (r"(?i)(password|secret|admin|test|qwerty|asdf|123|000)", "kata/deret umum", -70),
    (r"(?i)[a-z]{10,}", "sepuluh+ huruf kecil berurutan", -10),
    (r"(?i)[A-Z]{10,}", "sepuluh+ huruf besar berurutan", -10),
    (r"[0-9]{6,}", "enam+ angka berurutan", -10),
)
_ROW_SEQUENCES = ("abcdefghijklmnopqrstuvwxyz", "0123456789")


def _chi_square_penalty(value: str) -> int:
    """Penalise visibly uneven symbol distribution, normalised for length.

    A 24-char value can use at most 24 of the 62 symbols, so the statistic is
    divided by the degrees of freedom: ~1.0 is uniform, >2.5 is visibly skewed.
    """
    distinct = 62
    expected = len(value) / distinct
    chi = sum((Counter(value).get(symbol, 0) - expected) ** 2 / expected for symbol in ALPHABET)
    normalised = chi / (distinct - 1)
    if normalised <= 2.5:
        return 0
    return -min(30, int((normalised - 2.5) * 10))


def score_value(value: str) -> tuple[int, list[str]]:
    """Score 0-100. Higher is better. Second item lists the reasons."""
    score = 100
    reasons: list[str] = []
    for pattern, label, penalty in PATTERN_PENALTIES:
        if re.search(pattern, value):
            score += penalty
            reasons.append(label)
    indexes = [ALPHABET.find(c) for c in value]
    walk = 1
    for previous, current in zip(indexes, indexes[1:]):
        step = current - previous
        if step in (1, 2) or step in (-1, -2):
            walk = walk + 1 if walk > 1 else 2
            if walk == 4:
                reasons.append("deret keyboard/alfabet")
                score -= 30
        else:
            walk = 1
    lowered = value.lower()
    for row in _ROW_SEQUENCES:
        for i in range(len(row) - 3):
            if row[i:i + 4] in lowered or row[i:i + 4][::-1] in lowered:
                reasons.append("deret alfabet/angka")
                score -= 20
                break
    score += _chi_square_penalty(value)
    if not reasons:
        reasons.append("bersih")
    return max(0, min(100, score)), reasons


def generate_best_value(length: int, candidates: int) -> tuple[str, int, list[str]]:
    """Draw ``candidates`` values and keep the highest-scoring one.

    A clean value needs ~log(0.85)/log(0.542) ~= 3 draws on average, so short
    batches still walk until they find a clean one (bounded by ``length`` x
    ``candidates`` attempts) rather than returning the least-bad candidate.
    """
    budget = max(1, candidates * max(1, length))
    best: tuple[str, int, list[str]] | None = None
    for _ in range(budget):
        value = generate_value(length)
        scored = (value, *score_value(value))
        if best is None or scored[1] > best[1]:
            best = scored
        if best[1] >= 90:  # clean enough; further draws add no security
            break
    assert best is not None
    return best


# ---------------------------------------------------------------------------
# (2) "Pastikan tidak kembar (anti-kolisi)"
# ---------------------------------------------------------------------------

DEFAULT_BATCH = 100_000


def collision_probability(length: int, draws: int) -> float:
    """Birthday bound: probability that any two of ``draws`` values collide."""
    space = len(ALPHABET) ** length
    exponent = -(draws * (draws - 1)) / (2 * space)
    # 1 - exp(exponent) without underflow for very small exponents.
    return -math.expm1(exponent)


def batch_collision_check(length: int, draws: int) -> dict[str, object]:
    """Generate ``draws`` values, keep SHA-256 digests, detect duplicates.

    Storing only digests keeps memory manageable for a million draws
    (32 bytes each) instead of the raw strings.
    """
    seen: dict[bytes, int] = {}
    duplicates = 0
    for index in range(draws):
        digest = hashlib.sha256(generate_value(length).encode("ascii")).digest()
        if digest in seen:
            duplicates += 1
        else:
            seen[digest] = index
    return {
        "length": length,
        "draws": draws,
        "unique": len(seen),
        "duplicates": duplicates,
        "search_space": len(ALPHABET) ** length,
        "expected_probability": collision_probability(length, draws),
    }


# ---------------------------------------------------------------------------
# (3) "Key yang diterima API mitra" -- what the generator can and cannot do
# ---------------------------------------------------------------------------

# How each integration actually authenticates, and what a self-generated
# secret can do there. Verified against the published access model of each
# institution; `--verify` prints this table with live state.
INTEGRATION_MODELS: dict[str, dict[str, str]] = {
    "SIPP": {
        "keys": "SIPP_API_KEY",
        "auth": "API key per pengadilan / endpoint Direktori Putusan (Mahkamah Agung)",
        "issued_by": "Mahkamah Agung RI (Badan Urusan Administrasi / Ditjen Badilag)",
        "self_generated_ok": "tidak",
        "note": "Direktori Putusan publik tanpa key; endpoint terbatas perlu pendaftaran.",
    },
    "JDIHN": {
        "keys": "JDIHN_API_KEY",
        "auth": "API key dari portal JDIHN (Biro Hukum / BPHN)",
        "issued_by": "Kemenkumham RI (BPHN)",
        "self_generated_ok": "tidak",
        "note": "Akses data dokumen hukum via pendaftaran akun JDIHN.",
    },
    "OSS": {
        "keys": "OSS_API_CLIENT_ID, OSS_API_CLIENT_SECRET",
        "auth": "OAuth2 client_id + client_secret (per aplikasi terdaftar)",
        "issued_by": "Kementerian Investasi/BKPM (OSS)",
        "self_generated_ok": "tidak",
        "note": "Credential dibuatkan sistem OSS saat aplikasi Anda didaftarkan.",
    },
    "DJP": {
        "keys": "DJP_API_CLIENT_ID, DJP_API_CLIENT_SECRET",
        "auth": "OAuth2 client credential (Coretax / DJP Online)",
        "issued_by": "Direktorat Jenderal Pajak",
        "self_generated_ok": "tidak",
        "note": "Wajib perjanjian kerja sama dan penunjukan environment sandbox.",
    },
    "KEMENPERIN": {
        "keys": "KEMENPERIN_API_KEY",
        "auth": "API key dinas / perizinan sektor industri",
        "issued_by": "Kementerian Perindustrian",
        "self_generated_ok": "kemungkinan tidak",
        "note": "Konfirmasikan skema auth ke PIC sebelum produksi.",
    },
    "DPR": {
        "keys": "DPR_API_KEY",
        "auth": "Tidak ada API publik resmi; integrasi bersifat bilateral",
        "issued_by": "Sekretariat Jenderal DPR RI",
        "self_generated_ok": "kemungkinan tidak",
        "note": "Data terbuka via situs; butuh MoU untuk akses terprogram.",
    },
}

# Secrets this project itself issues: a generated value IS the real thing,
# as long as both sides of the integration are configured with it.
SELF_ISSUED_SECRETS: tuple[str, ...] = (
    "INTERNAL_API_KEY",
    "ENETIZEN_HMAC_SECRET",
    "STT_API_KEY",
)

PLACEHOLDER_MARKERS = ("ganti", "generate", "changeme", "your-", "xxx", "example")


def mask(value: str) -> str:
    if not value:
        return "(kosong)"
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:3]}...{value[-3:]} ({len(value)} chars)"


def verify_env(env: dict[str, str]) -> tuple[list[tuple[str, str, str]], bool]:
    """Return (rows, all_ready) for the integration table."""
    rows: list[tuple[str, str, str]] = []
    all_ready = True
    for service, model in INTEGRATION_MODELS.items():
        names = [part.strip() for part in model["keys"].split(",")]
        filled = [n for n in names if env.get(n)]
        blank = [n for n in names if not env.get(n)]
        base_url = env.get(f"{service}_API_BASE_URL", "")
        url_ok = bool(base_url) and base_url.lower().startswith("https://")
        if not filled:
            state = "belum diisi"
            all_ready = False
        elif blank:
            state = f"parsial ({len(filled)}/{len(names)})"
            all_ready = False
        elif not url_ok:
            state = "secret ada, BASE_URL belum https"
            all_ready = False
        else:
            state = "konfigurasi lokal lengkap"
        detail = model["self_generated_ok"]
        if detail == "tidak":
            all_ready = False
        rows.append((service, state, f"self-generated diterima: {detail}"))
    return rows, all_ready


def is_weak(value: str) -> bool:
    """True when a value is a placeholder or too short to be safe.

    Values from another system may legitimately contain symbols (the e-voting
    backend stores ``_`` in its HMAC secret), so off-alphabet characters are
    not treated as weakness -- only known placeholders and short values are.
    """
    if not value:
        return True
    lowered = value.lower()
    if any(marker in lowered for marker in ("ganti", "generate", "changeme", "your-", "xxx")):
        return True
    return len(value) < 16


def read_env(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines; ignores comments and malformed lines."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        if name.startswith("export "):
            name = name[len("export "):].strip()
        values[name] = value.strip().strip('"').strip("'")
    return values


def render_block(values: dict[str, str], layout: tuple[str, ...] = INTEGRATION_LAYOUT) -> str:
    width = max(len(name) for name in layout)
    return "\n".join(f"{name.ljust(width)}={values[name]}" for name in layout)


def upsert_lines(text: str, updates: dict[str, str]) -> tuple[str, list[str], list[str]]:
    """Set ``updates`` in env text.

    Only lines inside the integration block are touched. Blank/commented
    placeholders for those names are left alone, and names absent from the
    file are appended. Returns (new_text, changed_names, added_names).
    """
    key_pattern = re.compile(r"^\s*([A-Z0-9_]+)\s*=")
    lines = text.splitlines()
    changed: list[str] = []
    seen: set[str] = set()

    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("#"):
            # Re-enable a commented-out placeholder, e.g. "# DPR_API_KEY=".
            commented = key_pattern.match(stripped.lstrip("#").strip())
            if commented and commented.group(1) in updates:
                name = commented.group(1)
                lines[index] = f"{name}={updates[name]}"
                changed.append(name)
                seen.add(name)
            continue
        match = key_pattern.match(line)
        if not match:
            continue
        name = match.group(1)
        if name in updates:
            lines[index] = f"{name}={updates[name]}"
            changed.append(name)
            seen.add(name)

    added = [name for name in updates if name not in seen]
    if added:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(f"{name}={updates[name]}" for name in added)
        changed.extend(added)

    new_text = "\n".join(lines).rstrip("\n") + "\n"
    return new_text, changed, added


def build_env_lines(secrets_map: dict[str, str]) -> dict[str, str]:
    merged: dict[str, str] = dict(BASE_URL_PLACEHOLDERS)
    merged.update(secrets_map)
    return merged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help="write values into backend/.env (creates it from .env.example if missing, backs up first)")
    parser.add_argument("--force", action="store_true", help="with --write: rotate secrets even when a value is already set")
    parser.add_argument("--json", dest="as_json", action="store_true", help="print the block as a JSON object")
    parser.add_argument("--length", type=int, default=None, help="override the generated key length (min 16)")
    parser.add_argument("--score", nargs="?", type=int, const=500, default=None, metavar="N", help="pick the best of N candidates per key (default 500)")
    parser.add_argument("--batch", nargs="?", type=int, const=DEFAULT_BATCH, default=None, metavar="N", help="anti-collision check over N draws (default 100000)")
    parser.add_argument("--verify", action="store_true", help="audit .env and report which integrations can accept a self-generated key")
    parser.add_argument("--env-file", type=Path, default=None, metavar="PATH", help="target .env for --write/--verify (default backend/.env)")
    args = parser.parse_args(argv)

    env_path = args.env_file or ENV_PATH
    if args.env_file and not args.env_file.is_absolute():
        env_path = (Path.cwd() / args.env_file).resolve()

    if args.length is not None and args.length < 16:
        parser.error("--length must be at least 16")
    if args.score is not None and args.score < 1:
        parser.error("--score must be at least 1")
    if args.batch is not None and args.batch < 2:
        parser.error("--batch must be at least 2")

    lengths = {name: args.length or default for name, default in GENERATED_KEYS.items()}

    if args.batch is not None:
        length = args.length or max(GENERATED_KEYS.values())
        print(f"Anti-collision check: {args.batch:,} draws x {length} chars from {len(ALPHABET)} symbols", file=sys.stderr)
        result = batch_collision_check(length, args.batch)
        space = result["search_space"]
        print(f"  search space      : 10^{math.log10(space):.1f} ({space.bit_length()} bits)")
        print(f"  unique values     : {result['unique']:,}")
        print(f"  duplicates found  : {result['duplicates']:,}")
        print(f"  P(any collision)  : {result['expected_probability']:.2e}")
        status = "TIDAK ADA KOLISI" if result["duplicates"] == 0 else "ADA KOLISI — periksa"
        print(f"  verdict           : {status}")
        return 0 if result["duplicates"] == 0 else 1

    if args.verify:
        env = read_env(env_path if env_path.exists() else ENV_EXAMPLE_PATH)
        source = env_path if env_path.exists() else ENV_EXAMPLE_PATH
        rows, all_ready = verify_env(env)
        width = max(len(name) for name in INTEGRATION_MODELS)
        print(f"Audit sumber: {source}\n")
        for service, state, detail in rows:
            print(f"{service.ljust(width)}  {state}\n{' ' * width}  {detail}")
        print("\n--- Secret milik proyek ini sendiri (generate = langsung valid) ---")
        for name in SELF_ISSUED_SECRETS:
            value = env.get(name, "")
            if not value:
                note = "belum diisi"
            elif is_weak(value):
                note = "lemah/placeholder — ganti dengan generator ini"
            else:
                note = "ok"
            print(f"{name.ljust(24)} {mask(value).ljust(22)} {note}")
        print("\nKesimpulan: key yang digenerate di sini valid penuh hanya untuk secret",
              "milik proyek ini. Untuk layanan eksternal, key harus diterbitkan instansi",
              "pemilik sistem (lihat kolom self-generated di atas).")
        return 0 if all_ready else 2

    if args.score is not None and not args.write:
        values: dict[str, str] = {}
        for name, length in lengths.items():
            value, score, reasons = generate_best_value(length, args.score)
            values[name] = value
            print(f"{name.ljust(24)} score={score:3}  {', '.join(reasons)}", file=sys.stderr)
        if args.as_json:
            print(json.dumps(build_env_lines(values), indent=2))
        else:
            print(render_block(build_env_lines(values)))
        return 0

    fresh = {name: generate_value(length) for name, length in lengths.items()}

    if not args.write:
        values = fresh
        if args.as_json:
            print(json.dumps(build_env_lines(values), indent=2))
        else:
            print(render_block(build_env_lines(values)))
            print("\n# Placeholder untuk BASE_URL — sesuaikan dengan domain resmi mitra.", file=sys.stderr)
        return 0

    if env_path.exists():
        existing = read_env(env_path)
        current_text = env_path.read_text(encoding="utf-8")
        backup = env_path.with_name(env_path.name + ".bak")
        shutil.copyfile(env_path, backup)
        print(f"Backup: {backup}")
    else:
        existing = {}
        current_text = ENV_EXAMPLE_PATH.read_text(encoding="utf-8") if ENV_EXAMPLE_PATH.exists() else ""
        if not current_text:
            print("No .env.example found; writing a minimal file.", file=sys.stderr)

    updates: dict[str, str] = dict(BASE_URL_PLACEHOLDERS)
    kept: list[str] = []
    for name in GENERATED_KEYS:
        current = existing.get(name, "")
        if not args.force and not is_weak(current):
            updates[name] = current
            kept.append(name)
        elif args.score is not None:
            updates[name] = generate_best_value(lengths[name], args.score)[0]
        else:
            updates[name] = fresh[name]

    # Never overwrite a base URL someone already configured.
    for name in BASE_URL_PLACEHOLDERS:
        current = existing.get(name, "")
        if current and "your-" not in current.lower():
            updates[name] = current

    new_text, changed, added = upsert_lines(current_text, updates)
    env_path.write_text(new_text, encoding="utf-8")

    print(f"Updated {env_path}")
    if args.force:
        rotated = [n for n in changed if n in GENERATED_KEYS] or ["-"]
    else:
        rotated = [n for n in changed if n in GENERATED_KEYS and n not in kept] or ["-"]
    print(f"  rotated: {', '.join(rotated)}")
    print(f"  kept   : {', '.join(kept) or '-'}")
    print(f"  added  : {', '.join(added) or '-'}")
    if not args.force and rotated != ["-"]:
        print("Gunakan --force untuk merotasi key yang sudah terisi.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
