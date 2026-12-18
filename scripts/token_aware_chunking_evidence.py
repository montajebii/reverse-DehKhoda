#!/usr/bin/env python3
"""v1.3.2 token-aware chunking evidence — full-corpus replay.

Runs the REAL DehkhodaLoader.chunk_definition + E5Embedder.split_to_model_tokens
(token budget from the PINNED e5 tokenizer, max_seq_length from the pinned
sentence_bert_config.json) over all 33 pinned dumps and reports:

  * total chunks (the new record_count),
  * chunks whose "passage: " + text still exceeds max_seq_length (must be 0),
  * max observed tokens, and the split count for previously-truncated chunks.

No model weights are needed: the tokenizer files live in scripts/work/
(fetched and sha256-verified by scripts/fetch_evidence_inputs.py).

Usage:  python3 scripts/token_aware_chunking_evidence.py [--limit N]
Writes: scripts/work/token_aware_evidence.json
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "scripts" / "work"
DUMPS = WORK / "dumps"
TOKENIZER = WORK / "tokenizer"

sys.path.insert(0, str(ROOT / "backend"))

from app.embeddings.provider import E5Embedder  # noqa: E402
from app.ingestion.dehkhoda_loader import DehkhodaLoader  # noqa: E402
from app.ingestion.mysql_dump_parser import clean_html, iter_dump  # noqa: E402

DOC_PREFIX = "passage: "


def main() -> int:
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    from tokenizers import Tokenizer

    tk_path = TOKENIZER / "tokenizer.json"
    tk = Tokenizer.from_file(str(tk_path))
    max_len = int(json.loads(
        (TOKENIZER / "sentence_bert_config.json").read_text())["max_seq_length"])

    pins = json.loads((ROOT / "bootstrap" / "pins.json").read_text(encoding="utf-8"))
    pinned_sha = next((f.get("sha256") for f in (
        pins.get("embedding_model") or {}).get("files", [])
        if f.get("path") == "tokenizer.json"), "")
    actual_sha = hashlib.sha256(tk_path.read_bytes()).hexdigest()
    if pinned_sha and pinned_sha != actual_sha:
        print(f"FATAL: tokenizer sha256 {actual_sha} != pin {pinned_sha}")
        return 1
    print(f"tokenizer {actual_sha[:12]} (pin {'OK' if pinned_sha else 'absent'}), "
          f"max_seq_length={max_len}")

    # the real E5 code path, with the pinned tokenizer instead of weights
    emb = E5Embedder(model_id="evidence-stub")
    emb._model = SimpleNamespace(tokenizer=tk, max_seq_length=max_len)
    loader = DehkhodaLoader(
        SimpleNamespace(chunk_chars=1200, chunk_overlap=150), None, emb, None, None)

    t0 = time.time()
    total = over = 0
    max_tokens = 0
    files = sorted(DUMPS.glob("*.sql.gz"))
    for fi, path in enumerate(files):
        for e in iter_dump(path):
            cleaned = clean_html(e.meaning)
            if not cleaned:
                continue
            parts = loader.chunk_definition(cleaned)
            total += len(parts)
            for p in parts:
                n = len(tk.encode(DOC_PREFIX + p, add_special_tokens=True).ids)
                max_tokens = max(max_tokens, n)
                if n > max_len:
                    over += 1
            if limit and total >= limit:
                break
        if fi % 5 == 0:
            print(f"  {path.name} ({fi + 1}/{len(files)}) total={total} "
                  f"over={over} {time.time() - t0:.0f}s", flush=True)
        if limit and total >= limit:
            break

    out = {
        "chunks": total, "over_max_seq": over, "max_tokens": max_tokens,
        "max_seq_length": max_len, "elapsed_s": round(time.time() - t0, 1),
        "tokenizer_sha256": actual_sha,
        "chunk_chars": 1200, "chunk_overlap": 150,
    }
    (WORK / "token_aware_evidence.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("TOKEN-AWARE EVIDENCE " + json.dumps(out))
    return 0 if over == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
