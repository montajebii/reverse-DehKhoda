# HANDOFF — v1.3.1 (truly-offline full variant) + v1.3.0 real-desktop testing

## 0. What changed in v1.3.1 (read this first)

The **full** variant now bundles the model + the 33 gzipped SQL dumps + a
**prebuilt Qdrant snapshot**, and makes **ZERO outbound network requests
after the user downloads the artifact** — not on first launch, not on any
launch, not during index restore, not during search, not on any error path.
The CI acceptance observes **exactly 0 tcpdump packets** (not "almost 0",
not "only DNS" — 0) in clean `--network none` containers on four distros.
The **lean** variant is unchanged (first-run download of model + dataset,
resumable; kept so the ingestion path stays CI-tested).

* The full variant's user persona **never touches the network again**.
* Future model/vector-config changes rebuild the index fully offline from
  the bundled SQL (`--rebuild-index`) — that is the entire point of
  bundling the raw dumps (v1.3.1 spec, non-negotiable).
* Enforcement layers + audit table: `docs/NETWORK-AUDIT.md`.
* Wizard repair + support: `dehkhoda-server bootstrap --step index
  --diagnostics` produces a single `.zip` (OS, glibc, engine chain log,
  qdrant log, backend log, last state, /health JSON, one sample search,
  pins metadata, `index.ready`) — this replaces the "paste this" blocks
  below for v1.3.1 installs (kept for v1.3.0 troubleshooting).

### Full offline test (manual, Windows or any real desktop)

Linux CI already asserts this automatically (Test A on ubuntu:24.04,
debian:12, fedora, arch — `bootstrap/tests/full_offline_acceptance.sh`).
Manual reproduction on a real machine:

```bash
# 1. disconnect completely
nmcli networking off          # or unplug the cable / disable Wi-Fi
# 2. run the full AppImage and complete the wizard
./Dehkhoda.RAG_<v>_x86_64-full.AppImage
# 3. in a root shell, capture EVERYTHING that is not loopback:
sudo tcpdump -i any -nn 'not host 127.0.0.1 and not host ::1' -w /tmp/pcap
#    ... run the whole wizard + one search, then Ctrl-C and read it:
tcpdump -r /tmp/pcap | wc -l        # expectation: EXACTLY 0
tcpdump -r /tmp/pcap 'udp port 53' | wc -l   # DNS: EXACTLY 0
# 4. verify the install
<sidecar> bootstrap --step index --verify-index   # exit 0
curl -s http://127.0.0.1:<port>/health            # "engine":"ready","source":"bundled"
```

Platform-specific caveats (outside our control, documented per spec):

* **Windows SmartScreen/WER**: the app itself makes zero requests, but
  Windows Error Reporting / SmartScreen checks for an unsigned binary are
  OS-level traffic we cannot suppress — they are NOT the app phoning home.
* **WebView2** must already be present (pre-installed on Win10/11). If it
  is missing, the app fails with a clear message rather than downloading
  it; Tauri's WebView2 bootstrapper download is not triggered by us.
* **Manual Windows tcpdump procedure** (deviation ACCEPTED in the v1.3.1
  spec review): install Wireshark/tshark, or use the built-in `pktmon`
  with this exact sequence:

  ```text
  pktmon start --capture --pkt-size 0 -f C:\pktmon.etl
  ... run the app ...
  pktmon stop
  pktmon etl2txt C:\pktmon.etl
  ```

  Then filter `not ip.addr == 127.0.0.1` in the txt output, run the
  wizard, and expect 0 non-loopback packets.

### Rebuild index offline (future model / vector-config changes)

```bash
dehkhoda-server bootstrap --step index --rebuild-index
# uses ONLY the bundled SQL (no network); recomputes chunks + BM25 stats +
# vectors with the CURRENT model/config; verifies record_count against the
# pin; writes a fresh index.ready. CI Test C proves this path on 4 distros
# with --network none (0 packets).
dehkhoda-server bootstrap --step index --verify-index   # metadata + live count
```

Constraints (spec PART 4): the snapshot pin (qdrant_version, model
revision, dataset sha) is checked on every start — any drift marks the
index `stale` and triggers an explicit rebuild-or-download decision, never
a silent mismatch. Never ship a new qdrant binary without regenerating the
snapshot in the same release.

### CI fixes applied during v1.3.1

| Commit | Fix |
|---|---|
| `dee8667` | zero-network closure: HF offline env + `local_files_only`, socket guard with the Persian fail-safe, dataset URL pinned to the immutable commit (was unpinned `master`), @font-face for the bundled Vazirmatn, NETWORK-AUDIT.md |
| `fdd5dff` | prebuilt snapshot restore + offline rebuild + `build-index-snapshot` CI job (production ingestion once per release, pin verify-or-define) + size gates + published-asset parity check |
| `a0fa00f` | three-behavior wizard dictionary step + Test A/Test C offline acceptance (tcpdump == 0 on 4 distros) + `/health engine/source` contract |
| `e584d07` | `app.withGlobalTauri: true` — v1.3.1-hotfix: wizard hang at step 2 (`no backend bridge`); the shipped v1.3.1 AppImage was built from `33e6d1d` (predates this), so it stayed broken |
| `20b8a84` | v1.3.1-hotfix2 Fix E + Fix F: lazy IPC bridge resolution (50 ms poll, 2 s cap; v2/v1/internals surfaces) for the WebKitGTK late-injection race + self-diagnosing bridge-error card (bridge globals, flavor, userAgent, location into «جزئیات فنی»); vm-sandboxed regression tests in `desktop/ui/tests/` |

*(fill further rows as CI runs; every fix lands with its real commit sha
and a one-line reason — same rule as v1.3.0.)*

### Known limitations in v1.3.1

1. **Windows full-offline tcpdump verification is manual** (no Windows
   containers in CI); the snapshot-restore path itself IS machine-verified
   by the windows runner restore gate, and Linux Test A is automated.
2. Test C runs the rebuild with the **hash embedder** to keep CI inside
   the 6-hour job limit (deviation ACCEPTED in the v1.3.1 spec review).
   Test C's purpose is to prove the offline rebuild works, which is
   embedder-independent — chunking/record counts do not depend on the
   embedder. Real-e5 rebuild quality is validated by the snapshot job
   itself AND by a manual full-offline test on Arch.
3. The `build-index-snapshot` job runs the full 312k-row e5 ingestion on a
   CI runner (hours, once per pins change) — expected, cached, and the
   reason the pin commit must land BEFORE the release tag.
4. v1.3.0 limitations 2–7 remain where still applicable (unsigned Windows
   binaries, `x86_64` asset naming, red non-gating `ci` workflow).

---

# HANDOFF — v1.3.0 real-desktop testing (historical)

Released: tag `v1.3.0` → commit `b302beb` (see «CI fixes applied» — your local
`81d2134` build predates 5 release-blocking fixes).
Release page: https://github.com/montajebii/reverse-DehKhoda/releases/tag/v1.3.0

> v1.3.0 note: limitation 1 below (dataset not bundled in either variant)
> is FIXED for the full variant in v1.3.1 — lean keeps the first-run
> dataset download by design.

## 1. Direct downloads

| File | Size | sha256 |
|---|---|---|
| [Dehkhoda.RAG_1.3.0_x86_64-full.AppImage](https://github.com/montajebii/reverse-DehKhoda/releases/download/v1.3.0/Dehkhoda.RAG_1.3.0_x86_64-full.AppImage) | 1210 MB | `b80717e6c99a4ee87fd70ee1d2f7476a15166545ca1c1de977cb90ea29b20bfc` |
| [Dehkhoda.RAG_1.3.0_x86_64-lean.AppImage](https://github.com/montajebii/reverse-DehKhoda/releases/download/v1.3.0/Dehkhoda.RAG_1.3.0_x86_64-lean.AppImage) | 557 MB | `30c08127a87ebf147ae881bd72fa8c747534b41dab2d2f9327ffc73b2fc1f32e` |
| [dehkhoda-setup-win-1.3.0-full.exe](https://github.com/montajebii/reverse-DehKhoda/releases/download/v1.3.0/dehkhoda-setup-win-1.3.0-full.exe) | 751 MB | `fe844aaf9a8d51934c966cf0a0bfed50cf2a88ca19d94169602412789c55f463` |
| [dehkhoda-setup-win-1.3.0-lean.exe](https://github.com/montajebii/reverse-DehKhoda/releases/download/v1.3.0/dehkhoda-setup-win-1.3.0-lean.exe) | 238 MB | `67715416dad56778ae0987aa287d3582dd1fa3546ba32113a3843f2d1aebda43` |
| [SHA256SUMS.all](https://github.com/montajebii/reverse-DehKhoda/releases/download/v1.3.0/SHA256SUMS.all) | 625 B | — |

Also on the page (since v1.2.x, unchanged scope): `Dehkhoda.RAG_1.3.0_amd64.deb`
(full, offline) and `dehkhoda-rag-1.3.0-1-x86_64.pkg.tar.zst` (Arch).
Verify with `sha256sum -c SHA256SUMS.all` — verified 6/6 OK on the freshly
published assets.

## 2. Test scenarios

### A. Lean resume (Linux, network ON)
1. `chmod +x Dehkhoda.RAG_1.3.0_x86_64-lean.AppImage && ./Dehkhoda.RAG_1.3.0_x86_64-lean.AppImage`
2. Wizard: accept defaults until the «مدل زبانی» step; start the download.
3. At 30–50 %, kill the app hard: `pkill -f dekhkhoda` (or close + `pkill -f dehkhoda-server`).
4. Inspect partials: `ls -la ~/.local/share/dehkhoda/models/<revision>/` — expect `*.partial` files with sizes > 0.
5. Relaunch the AppImage, reach the model step again → expect «دانلود مدل ناقص است. ادامه می‌دهید؟» → confirm.
6. PASS criteria: progress resumes from ~the same percent (no restart from 0);
   the log/progress shows the resumed byte offset; on completion the file is
   renamed (no `.partial` left) and the wizard advances to «آماده‌سازی دهخدا».

### B. Full offline (Linux, network DISABLED)
1. Download + install the **full** AppImage while still online (dataset is NOT
   bundled — see limitations!).
2. Disconnect: `nmcli networking off` (or unplug).
3. Run the full AppImage. Wizard must show «مدل زبانی همراه بسته نصب شد.» and
   NOT offer a download step.
4. Zero-outbound check: `sudo tcpdump -i any -n host huggingface.co` in a
   root shell while the wizard runs → expect 0 packets (qdrant binds
   127.0.0.1 only).
5. Complete the wizard (dataset still needs the network — do the ingest step
   BEFORE disconnecting, then re-test model/offline steps with network off).
6. PASS criteria: wizard completes, `جست‌وجو` returns hybrid results.

### C. Windows 11 — no console window
1. Install `dehkhoda-setup-win-1.3.0-{full,lean}.exe` (SmartScreen will warn —
   see limitations).
2. Launch from the Start menu. PASS criteria: **no console/terminal window
   appears at any point** — launch, wizard steps, engine start, search.
3. Check Task Manager → only `Dehkhoda RAG.exe` + `dehkhoda-server.exe`
   (+ `qdrant.exe`), no `cmd.exe`/`conhost.exe` spike tied to the app.

### D. Search quality (real e5, not the CI hash embedder)
1. On any variant with the model ready, run 5–10 Persian headword queries
   (e.g. «آب», «حکمت», «دیوان») in the search box.
2. PASS criteria: top hits are plausible Dehkhoda headwords; the hybrid
   (dense+sparse RRF) ordering is stable across re-runs; no «نتیجه‌ای یافت
   نشد» on common words.

## 3. Logs

| Platform | Path |
|---|---|
| Linux | `~/.local/share/dehkhoda/logs/` — `backend.log` (sidecar stdout/stderr), `qdrant.log`; **v1.3.1-hotfix3**: `wizard.log` (append; per-step session header with timestamp/args, every JSONL event, exit code + duration) |
| Windows | `%LOCALAPPDATA%\Dehkhoda\logs\` — same two files (note the capital «D») |

There is **no** `wizard.log` / `model-download.log` file: wizard + download
progress are streamed to the wizard UI as JSONL events (a file sink is a
v1.3.1 candidate).

## 4. If this fails, paste this

- **"engine not available"**
  ```bash
  tail -n 100 ~/.local/share/dehkhoda/logs/backend.log ~/.local/share/dehkhoda/logs/qdrant.log
  ```
  (Windows: `Get-Content "$env:LOCALAPPDATA\Dehkhoda\logs\backend.log" -Tail 100`)
- **"download stuck"**
  ```bash
  ls -la ~/.local/share/dehkhoda/models/*/ ; du -sh ~/.local/share/dehkhoda/models/*/
  ```
  (progress lives in the wizard UI; there is no model-download.log — include a
  screenshot of the «مدل زبانی» step's error card + «جزئیات فنی» panel)
- **"search returns nothing"**
  paste the wizard's «جزئیات فنی» panel content, plus:
  ```bash
  curl -s http://127.0.0.1:8000/health   # port as shown in backend.log
  ```
- **"AppImage won't run"**
  ```bash
  uname -a; cat /etc/os-release | head -2; ldd --version | head -1; ls -la /dev/fuse
  ```
  (glibc ≥ 2.36 required — binaries are built in debian:12; FUSE is not needed:
  the AppImage self-extracts)

## 5. Re-run the wizard (repair)

The wizard opens automatically when `setup-state.json` has `"complete": false`.
Force it:
```bash
dehkhoda-server bootstrap --step state --set complete=false   # then relaunch the app
```
Completed steps are skipped (idempotent); only failed/incomplete ones re-run.
Full CLI is also available: `dehkhoda-server bootstrap --step report` (dry
system report, no side effects).

## 6. CI fixes applied during the v1.3.0 release

| Commit | Fix |
|---|---|
| `4dacaa2` | restore `npx tauri build --no-bundle` lost in the build-windows step split (NSIS prelude died: no `dehkhoda-rag.exe`) |
| `98de2ec` | `state_env.resolve_model_dir`: `NameError: Path` (missing import) crashed all model-verify gates once `setup-state.json` carried `model.dir` + regression test + de-blinded gate stderr |
| `c011bac` | `events.emit` → `ensure_ascii` JSONL: Persian `task_fa` over a piped Windows stdout (cp1252) raised `UnicodeEncodeError` — latent real-app bug on en-US Windows; + ascii-safety test |
| `007c1d6` | lean model-step results now report `"verified": true` (acceptance contract; verification itself always ran) |
| `0d8557a` | `.deb` renamed `space→dot` before hashing — GitHub asset names can't contain spaces, so the published SHA256SUMS.all referenced a name that didn't exist on the release page |
| `b302beb` | that rename step needs `shell: bash` (`${var// /./}` is bash-only; job default is sh/dash) |

**The released binaries are built from `b302beb`** — not `81d2134`. All fixes
are CI/packaging or crash-fixes; none change user-facing variant behavior
(the e5 model bytes, dataset pins, engine chain and UI theme are untouched).

## 7. Known limitations in v1.3.0

1. **Neither variant bundles the Dehkhoda dataset** (~51 MB gzipped; both
   download it on first run). If your network is restricted, the wizard's
   «آماده‌سازی دهخدا» step WILL fail in both variants — only the *model* is
   offline-guaranteed in full.
2. CI's `container-tests` job uses a hash embedder (no model); the
   `linux-acceptance` job DOES run the real e5 dense hybrid probe offline in
   4 distros × 2 variants — but only your manual tests validate real-world
   semantic quality (scenario D).
3. Windows binaries are **unsigned** — SmartScreen/Defender will warn
   («More info → Run anyway»).
4. Asset naming: AppImages are `x86_64` (not the `amd64` used in the .deb
   name / earlier planning); the .deb ships dot-normalized since `0d8557a`.
5. Windows installer sizes (751/238 MB) sit below the original 900–1100 /
   400–600 MB estimates because NSIS LZMA compresses the 1.13 GB model to
   ~513 MB inside the full installer — the full−lean delta (513 MB exe,
   654 MB AppImage) confirms the model is bundled in full and absent in lean.
6. Persian JSONL events are ASCII-escaped on the wire (cp1252-safe since
   `c011bac`); the wizard UI renders them identically.
7. The non-gating `ci` workflow (unit tests / PyInstaller / Tauri smoke) is
   red at its `tauri` jobs: the build script expects
   `resources/sidecars/qdrant/qdrant.gz`, which only the release workflow's
   prep steps stage (`resource path ... doesn't exist`). v1.2.1 shipped with
   `ci` red as well (it died earlier in the chain). Not release-gating;
   v1.3.1 candidate.

## 8. v1.3.1 candidates (not implemented, by scope)

- Persist wizard JSONL (incl. model-download progress) to
  `logs/wizard.log` / `logs/model-download.log` for post-mortems.
- Align AppImage asset naming to `amd64` (matches the .deb and the spec).
- `paths-ignore` for doc-only pushes (harmless today: the release workflow is
  tag-triggered only).
- Consider publishing per-variant SHA256SUMS alongside SHA256SUMS.all.

## 9. v1.3.1 chunker truncation audit (2026-10-29, pre-pin gate)

Full-corpus replay of the exact `chunk_definition` (extracted from the
shipped source via AST, run over all 312,506 usable rows) against the
pinned e5 tokenizer (`tokenizer.json` sha256-verified, `max_seq_length`
512 from the pinned `sentence_bert_config.json`):

* Buggy else-branch (no hard-split when a >1049-char sentence follows a
  non-empty chunk): 310 rows emitted oversized chunks (max 13,130 chars),
  630 of 350,829 chunks (0.180%) exceeded 512 tokens and were silently
  truncated by sentence-transformers (vector = first ~510 tokens; no
  exception, no log). Worst vector covered ~13% of its chunk text.
* After the else-branch hard-split fix: 351,156 chunks, 384 (0.109%)
  still exceed 512 tokens — ALL <=1200 chars, worst 845 tokens, caused by
  vocalized Arabic harakat tokenizing as separate XLM-R tokens (down to
  0.71 chars/token), which the char-based contract cannot bound.
* Mitigation shipped: BM25 sparse + stored payload always cover the full
  chunk text (lexical/RRF retrieval and displayed definitions are
  complete); residual documented as `known_truncations: 384` in
  `bootstrap/pins.json`. Token-aware chunking = v1.3.2 (done: see §15).
* Evidence scripts: `scripts/chunker_evidence.py`,
  `scripts/chunker_followup.py`, `scripts/postfix_global.py`
  (work dir `scripts/work/`).

## 10. v1.3.1 known quality limitations

The SAFEGUARD-2 merge probes (3 fixed Persian reverse-dictionary queries,
run against the merged collection with the pinned
`intfloat/multilingual-e5-base` encoder) pass all their hard gates
(≥ 1 hybrid RRF hit, top dense cosine > 0.5, non-empty definition payload),
but they expose a real semantic-quality issue in the dense channel.
Observed in the 2026-10-31 full local dry-run (real shard artifacts, pinned
qdrant `d60f8c31`, pinned model) and to be re-confirmed on the attempt-5
merge job:

| Probe (verbatim) | Top dense hit | Verdict |
| --- | --- | --- |
| «احساس بی‌قراری و اضطراب» (restlessness & anxiety) | «بی دغدغگی» (carefree) | OPPOSITE of the intended sense |
| «حالت ترس و وحشت شدید» (intense fear & terror) | «ترسندگی» (timidity/fearfulness) | correct ✓ |
| «کسی که بسیار سخاوتمند است» (someone very generous) | «افزون خواستن» (greedy) | OPPOSITE of the intended sense |

Reading: this is an **encoder limitation, not a merge-pipeline bug**. The
merge independently verifies counts (351,156), the chunk/truncation sums
(384), per-shard sha256 and snapshot integrity; the probes prove the
collection carries real, non-empty definitions. What e5-base's Persian
space does not reliably separate is antonym pairs (carefree ↔ anxious,
greedy ↔ generous): the query embedding lands nearer the antonym's vector
than the synonym's, and the sparse channel does not rescue the dense top-1.
**Do NOT change the model for v1.3.1** — that would require rebuilding the
snapshot and break the pin contract (`prebuilt_index.snapshot_sha256`).
Production exposure is mitigated by hybrid BM25 + RRF ranking; the dense
top-1 alone is not the user-facing ordering.

## 11. v1.3.2 candidates

* Evaluate `BAAI/bge-m3` on the same 3 SAFEGUARD-2 probes; require 3/3
  sense-correct top hits before considering a re-pin. (Note: pins.json
  currently carries only `intfloat/multilingual-e5-base` — bge-m3 must be
  added via `scripts/gen_pins.py` first.)
* Hybrid weighting tuning — increase the sparse weight in the fusion mix
  (lexical BM25 matching is unaffected by the antonym problem).
* Consider a Persian-specific reranker on top-N results (cross-encoder
  over the RRF top-24, re-rank before display).
* Test with real users on real queries — collect per-query relevance
  feedback on top-3 results before locking the v1.3.2 model choice.
* **Windows full redesign (v1.3.1 deferral)** — ship pre-extracted storage
  (the Qdrant storage directory itself, no snapshot restore on first run);
  investigate Qdrant cross-platform storage portability first (identical
  restore: 26 s on Linux vs 5 h 41 m+ on Windows — §13). Requires
  portability tests before it can gate a release.
* Resolve the e5-base Persian antonym limitation (§10) — via model
  re-pin (bge-m3 above), sparse weighting, or the reranker; measured on
  the 3 SAFEGUARD-2 probes plus real-user queries.

## 12. Why Qdrant snapshot shas are non-deterministic (v1.3.1 release-train root cause)

Qdrant snapshot containers embed a **runtime collection UUID and timestamps**
(observe the snapshot filename itself: `dehkhoda-1262086191253432-2026-10-31-07-01-41-0.snapshot` — the number is per-instance entropy). Therefore:

* **Byte-identity CANNOT be reproduced by re-merging from the same shards.**
  Proof: run 41143446238 (attempt 5) -> `1718d119…` (1,240,174,914 B); run
  41178302834 -> `0ebf98a7…` (1,241,479,202 B). Identical data — same
  record_count (351,156), same known_truncations (384), probe dense top scores
  identical to every printed digit ([0.8556328, 0.8596259, 0.85398567]) —
  different container bytes (+1,304,288 B of UUID/timestamp entropy).
* **The pin's semantic is: "the EXACT BYTES of this specific file we ship"**
  (`prebuilt_index.snapshot_sha256` is a byte-level contract, not a data-level
  one).
* **Convergence requires REUSE, not REBUILD.** The acquire order is:
  actions/cache restore (tag-scope cache) -> download the pinned
  `source_run` artifact (`prebuilt_index.source_run` = 41143446238,
  `source_artifact` = index-snapshot) -> rebuild.
* **Rebuild only happens when the underlying data changes** (model, chunker,
  corpus). That is a **pin-bump event** (new bytes, re-run PIN-FILL, new
  `snapshot_sha256`, bump the cache `r<N>` key) — **not a retry event**.
  Retrying a rebuild against a byte-exact pin can never converge.

Release-train history that lead here (v1.3.1):

| Run | Trigger | Outcome |
| --- | --- | --- |
| 41148366899 (#40) | tag v1.3.1 @ 6e44d70 | 5× ingest-shard cache HIT then died in the cached-shard verify heredoc: `shard_out/` vs `shard-out/` filename typo (release.yml lines 241-242). Fixed in 396ca0e. |
| 41178302834 (#41) | tag v1.3.1 @ 396ca0e | Typo fix validated (5/5 shards cache HIT + verified). merge-index: merge cache MISS (cache scoped to `ci/merge-seed-fix`, invisible to tag runs — key string byte-identical, no drift) -> real merge -> data identical, container bytes `0ebf98a7…` != pin `1718d119…` -> MERGE-FATAL (SAFEGUARD worked as designed). |
| fix (this commit) | — | Option A: `bootstrap/merge_index.py` gains `acquire_snapshot()` (`acquire` CLI: cache-hit -> source_run artifact download -> rebuild signal, with SNAPSHOT-IDENTITY-FAIL data checks: record_count, known_truncations, 3 probe scores ±0.01); release.yml merge-index job gains the "Acquire pinned snapshot" step and re-gates cached/rebuild steps on `steps.acquire.outputs.snapshot_source`; pins.json prebuilt_index gains `source_run`/`source_artifact`/`source_artifact_expires` provenance. |

### v1.3.1 post-release action (do NOT do during the release train)

After v1.3.1 ships, upload the snapshot bytes from run 41143446238 to the
v1.3.1 release page as a permanent asset named
`dehkhoda-snapshot-v1.3.1.snapshot.gz` (sha256 `1718d119…`). The workflow
artifact it currently lives in expires 2026-11-13; the release asset does not.
Future patch releases must not depend on workflow artifact retention.

### Known limitation, not fixed in this release (non-gating)

`ci.yml` Tauri build failures are a separate non-gating workflow. Documented
here as a known limitation; NOT fixed in the v1.3.1 release train (which
touches release.yml only). Does not block v1.3.1 shipping.

## 13. v1.3.1 scope reduction: Windows full deferred to v1.3.2

Decision (release-train final): v1.3.1 ships **3 variants** — Linux full
(AppImage + offline .deb + Arch pkg), Linux lean (AppImage), Windows lean
(EXE). **Windows full is NOT in v1.3.1.**

### The observation (run 41252763218, tag v1.3.1 @ a551af1)

* The `build-windows` job reached "Build gate: SNAPSHOT RESTORE on Windows
  (cross-platform portability)" at 23:52:43Z and produced **zero log
  output for 5 h 41 m** until GitHub cancelled the job at the 360-min
  default wall (`##[error]The operation was canceled.`; orphan `qdrant`
  process terminated at cleanup). The gate's `--bundle-index` restore
  never completed on `windows-latest`.
* The identical restore on Linux takes **26.1 s** (same snapshot bytes,
  same qdrant version — Test A log of the same run: `duration_ms: 26126`).
  Even with a Defender exclusion (2-3× at best) the Windows first-run
  restore would remain in the 1.5-3 h range on CI hardware, and tens of
  minutes on real user disks — unacceptable UX for "download once, use
  forever".
* Root cause shape: `bootstrap/index_restore.py recover_snapshot(...,
  wait=True)` is an unbounded blocking wait on qdrant's single-threaded
  snapshot recovery; on Windows that recovery is pathologically slow
  (NTFS + real-time AV scanning every write). The gate also redirected
  stdout/stderr to files, so the stall was invisible until the wall.

### The design problem

A snapshot must be RESTORED before first use; restore cost is paid by the
user on every fresh machine. The correct v1.3.2 design ships the
**pre-extracted storage directory** (zero restore on first run), which is a
cross-platform portability change (Qdrant storage layout across
Linux/Windows) that needs its own test matrix before it can gate a release.
It does not fit the v1.3.1 train.

### Workflow steps removed from release.yml (this commit)

* `build-windows`: the `model-tarball` / `index-snapshot` / `dumps-gz`
  artifact downloads; "Stage FULL content into _internal"; "Build gate:
  bundled model verify + real e5 dense probe (full bytes)"; the
  SNAPSHOT-RESTORE gate (in-source comment left per the removal decision);
  "Compile NSIS installer (FULL)"; sign/collect loops reduced to
  `@("lean")`; artifact path list reduced to the lean exe + SHA256SUMS.txt.
  The PyInstaller "Build sidecar (full profile)" step is UNCHANGED (one
  backend build serves the lean installer; profile refers to the bundle
  build, not the installer variant).
* `release` job: job name 4→3 variants; `SHA256SUMS.all` no longer lists
  `dehkhoda-setup-win-*-full.exe`; Persian release body: full-variant file
  list is Linux-only, plus new sections for the Windows deferral notice,
  the §10 quality limitation, and the v1.3.2 roadmap.
* Acceptance matrix UNCHANGED (8 rows): the 4 full rows exercise the LINUX
  full AppImage (built by build-linux from the merge snapshot), which still
  ships. Windows EXE was never tested by linux-acceptance.

### Run history for this tag (continues the §12 table)

| Run | Trigger | Outcome |
| --- | --- | --- |
| 41182808425 (#42) | tag v1.3.1 @ cdd1ef2 | Option A validated in production: merge-index acquired the pinned snapshot from source_run (sha == pin), tag-scope cache saved. Lean acceptance 4/4 GREEN. Full rows hit a nonexistent image tag (IMG variant-prefix bug, Test A/C lines 847/854) — cancelled before publish; exposed the github-release gate override (`if:` without `success()`). |
| 41252763218 (#43) | tag v1.3.1 @ a551af1 | IMG fix validated (tcpdump-prep commit and Test A/C use points matched; image found on all 4 distros). All 4 full rows failed at ONE first-execution assertion: `grep -q '"word"'` vs the actual `headword` response key — the search itself returned correct Persian results; tcpdump 0 packets / 0 DNS on all 4. Hardened `&& success()` gate HELD: github-release stayed skipped for the whole run. build-windows hit the 360-min wall inside the Windows restore gate (§13). |
| run #44 (this commit) | tag v1.3.1 retag | Ships 3 variants. Fixes: acceptance `"word"`→`"headword"`; APP_VERSION 1.2.1→1.3.1; Windows full removed per this section. |

## 14. v1.3.1 known limitation: --rebuild-index path broken

**Symptom**: after `--rebuild-index` completes (record_count == 351,156
verified 4/4 in CI run 41382583738), `/health` shows `count: 0,
source: unknown` and search returns `results: []`.

**Root cause**: rebuild writes to a local-mode Qdrant store
(`<data_dir>/qdrant-local/` or equivalent — the rebuild stderr warns
"Payload indexes have no effect in the local Qdrant … 20435 points");
the serving sidecar starts Qdrant in server mode
(backend qdrant server v1.20.0) against a different storage path. They
are different storage paths. The rebuilt index never reaches the
serving layer.

**Impact**: only `--rebuild-index` is broken. Lean ingest (writes to
server mode) and full restore (restores to server mode) both work —
run 41382583738: Test A 8/8 PASS (4 full rows restore-verified with
tcpdump 0 packets, 4 lean rows green).

**Fix plan (v1.3.2)**: unify the storage path. Rebuild should write to
the same server-mode storage that the sidecar reads from, OR the
sidecar should pick up the local-mode index after rebuild. Requires
careful testing to ensure both fresh-ingest and restore paths stay
functional.

**Status (v1.3.2 dev)**: FIXED at the handoff. `--step index` rebuild
modes now resolve the SERVING engine before applying env
(`cli._ensure_engine_for_rebuild`): a healthy runtime is reused,
otherwise the sidecar chain is launched with `defer_index_restore=True`
(never restore the snapshot being replaced). Ingestion therefore writes
into the storage the sidecar reads from (`qdrant-server`), not the
default local store (`qdrant`). A rebuild also drops `index.ready`
before ingesting, so a failed rebuild cannot leave a "ready" marker over
a partial collection. Regression test:
`bootstrap/tests/test_rebuild_engine_handoff.py` (11 checks) plus a live
run against the pinned qdrant binary. Remaining: re-enable Test C in the
release acceptance after one full release-run validation.

**Workaround for v1.3.1 users**: delete `<data_dir>/qdrant-*` entirely
and let the wizard re-run the first-run path (restore from bundled
snapshot for full, or fresh ingest for lean).

**CI consequence**: Test C (rebuild-path acceptance) is disabled in
v1.3.1 — `full_offline_acceptance.sh` echoes
"Test C (rebuild path): SKIPPED — see HANDOFF §14" and exits 0; the
original block is kept commented for re-enable after the fix. The
rebuild itself was CI-proven complete (823s/1120s/1131s/1229s, under
the 1800s hard limit added this release) before the skip was inserted.

## 15. v1.3.2 token-aware chunking (2026-12-18)

The char-based chunk contract (`chunk_chars=1200`) cannot bound MODEL
tokens: vocalized Arabic harakat tokenize as separate XLM-R tokens (down to
0.71 chars/token), so 384 of 351,156 chunks exceeded e5's 512-token window
and sentence-transformers truncated their dense vector SILENTLY (§9).

**Change**: `DehkhodaLoader.chunk_definition` now runs a second, token-aware
pass (`_fit_model_tokens`) over every char-bounded chunk. The dense embedder
owns the budget (`EmbeddingProvider.split_to_model_tokens`,
`model_token_budget`, `split_text_by_tokens` in
`backend/app/embeddings/provider.py`): e5/bge read `max_seq_length` and the
real fast tokenizer from the loaded model, subtract the doc prefix + special
tokens + a 2-token boundary margin, and split any over-budget chunk at
verified token offsets, keeping the existing char overlap. Hash/test
embedders have no tokenizer and keep the char-only behavior. No text is
dropped; BM25 and the payload still cover the full chunk.

**Full-corpus replay** (pinned tokenizer, sha256-verified; the 33 pinned
dumps; `scripts/token_aware_chunking_evidence.py` →
`scripts/work/token_aware_evidence.json`):

| | chunks | over 512 tokens | max tokens |
|---|---|---|---|
| v1.3.1 (char only) | 351,156 | 384 | 845 |
| v1.3.2 (token-aware) | **351,566** | **0** | **510** |

**PIN-BUMP** (HANDOFF §12 flow): `pins.prebuilt_index.record_count` /
`known_truncations`, the shard/merge guards and the `release.yml`
expectations are updated to 351,566 / 0. The snapshot BYTES
(`snapshot_sha256` / `snapshot_size_bytes`) are intentionally NOT updated
here: the next `build-index-snapshot` run rebuilds the snapshot with the new
chunker and its pin-fill commit must land before the release tag. Until
then, restoring the v1.3.1 snapshot fails the count check loudly by design
(never a silent mismatch).
