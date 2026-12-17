"""§14 rebuild handoff: the rebuild must land in the SERVED storage.

HANDOFF §14: `--rebuild-index` ingested into whatever backend env state
applied (typically qdrant LOCAL mode at <data>/qdrant) while the sidecar
serves SERVER-mode storage (<data>/qdrant-server) -> the rebuild reported
success, wrote index.ready, and search returned [].

Contract asserted here (hermetic — no engine runs):
  * rebuild modes resolve/reuse the serving engine BEFORE applying env;
  * a missing engine is launched through the sidecar chain with
    defer_index_restore=True (never restore the snapshot we replace);
  * DEHKHODA_SKIP_AUTO_RESTORE=1 is set only when the chain is launched;
  * a healthy engine is reused (no second qdrant on the same storage);
  * restore / auto modes keep the old order (no engine bring-up here);
  * engine bring-up failure exits 1 BEFORE any ingestion is attempted.

Run:  python3 bootstrap/tests/test_rebuild_engine_handoff.py   (exit 0 = pass)
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from bootstrap import backend_launcher, cli, index_restore, paths  # noqa: E402
from bootstrap.events import Emitter  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(cond), detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


class QuietEmitter(Emitter):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)

    def progress(self, **kw) -> None:  # silence JSONL during the test
        pass

    def result(self, ok: bool, **kw) -> None:  # silence JSONL during the test
        pass


def exercise(healthy: bool, launch_fails: bool = False, **flags) -> list:
    """Run cli.step_index with recorders; return the ordered call log."""
    calls: list = []
    os.environ.pop("DEHKHODA_SKIP_AUTO_RESTORE", None)
    saved = (cli.apply_env_from_state, cli.Emitter,
             backend_launcher.health_check, backend_launcher.launch,
             index_restore.ensure_index)
    cli.Emitter = QuietEmitter  # type: ignore[assignment]
    cli.apply_env_from_state = lambda: (calls.append("apply_env") or {})  # type: ignore[assignment]
    backend_launcher.health_check = lambda em: (  # type: ignore[assignment]
        calls.append("health")
        or {"backend": "qdrant_native", "healthy": healthy})

    def _launch(em, preferred=None, defer_index_restore=False):
        calls.append(("launch", preferred, defer_index_restore))
        if launch_fails:
            raise RuntimeError("no engine could be started")
        return {"engine": "qdrant_native"}

    backend_launcher.launch = _launch  # type: ignore[assignment]
    index_restore.ensure_index = (  # type: ignore[assignment]
        lambda em, force_mode=None, recreate=False:
        (calls.append(("ensure_index", force_mode, recreate))
         or {"mode": force_mode or "auto", "record_count": 1}))
    args = argparse.Namespace(verify_index=False, diagnostics=False,
                              recreate=False, **flags)
    try:
        try:
            cli.step_index(args)
        except SystemExit as exc:
            calls.append(("exit", exc.code))
    finally:
        (cli.apply_env_from_state, cli.Emitter,
         backend_launcher.health_check, backend_launcher.launch,
         index_restore.ensure_index) = saved
    return calls


def main() -> int:
    # ---- 1. --rebuild-index, no healthy engine: launch BEFORE env --------
    calls = exercise(
        False, rebuild_index=True, bundle_dataset=False, bundle_index=False)
    expected = ["health", ("launch", None, True), "apply_env",
                ("ensure_index", "rebuilt_from_bundle", True)]
    check("rebuild: engine resolved before env application",
          calls == expected, str(calls))
    check("rebuild: chain launched with defer_index_restore=True",
          ("launch", None, True) in calls)
    check("rebuild: SKIP_AUTO_RESTORE set for the launched chain",
          os.environ.get("DEHKHODA_SKIP_AUTO_RESTORE") == "1")

    # ---- 2. --rebuild-index, healthy engine: reuse, never a 2nd one ------
    calls = exercise(
        True, rebuild_index=True, bundle_dataset=False, bundle_index=False)
    check("rebuild: healthy engine reused (no launch)",
          calls == ["health", "apply_env",
                    ("ensure_index", "rebuilt_from_bundle", True)], str(calls))
    check("rebuild: no SKIP_AUTO_RESTORE when nothing was launched",
          "DEHKHODA_SKIP_AUTO_RESTORE" not in os.environ)

    # ---- 3. --bundle-dataset: same handoff, not a forced recreate -------
    calls = exercise(
        False, rebuild_index=False, bundle_dataset=True, bundle_index=False)
    check("bundle-dataset: same engine handoff before env",
          calls == ["health", ("launch", None, True), "apply_env",
                    ("ensure_index", "rebuilt_from_bundle", False)], str(calls))

    # ---- 4. restore mode: unchanged (the restore path owns its engine) --
    calls = exercise(
        False, rebuild_index=False, bundle_dataset=False, bundle_index=True)
    check("bundle-index: no rebuild engine bring-up",
          calls == ["apply_env", ("ensure_index", "restored", False)], str(calls))

    # ---- 5. auto mode: unchanged ----------------------------------------
    calls = exercise(
        False, rebuild_index=False, bundle_dataset=False, bundle_index=False)
    check("auto mode: unchanged order",
          calls == ["apply_env", ("ensure_index", None, False)], str(calls))

    # ---- 6. engine bring-up failure: exit 1 before ingestion ------------
    calls = exercise(
        False, launch_fails=True, rebuild_index=True,
        bundle_dataset=False, bundle_index=False)
    check("rebuild: bring-up failure exits 1", ("exit", 1) in calls, str(calls))
    check("rebuild: failure reported before env/ingestion",
          calls == ["health", ("launch", None, True), ("exit", 1)], str(calls))

    # ---- 7. a failed rebuild cannot leave a stale 'ready' marker --------
    saved_rebuild = index_restore.rebuild_from_bundled_sql
    saved_data_dir = paths.data_dir
    with tempfile.TemporaryDirectory(prefix="dh-marker-") as td:
        paths.data_dir = lambda: Path(td)  # type: ignore[assignment]
        marker = Path(td) / "index.ready"
        marker.write_text('{"record_count": 1}', encoding="utf-8")

        def _boom(**kw):
            raise RuntimeError("rebuild failed midway")

        index_restore.rebuild_from_bundled_sql = _boom  # type: ignore[assignment]
        raised = None
        try:
            index_restore.ensure_index(QuietEmitter("test"),
                                       force_mode="rebuilt_from_bundle")
        except RuntimeError as exc:
            raised = exc
        finally:
            index_restore.rebuild_from_bundled_sql = saved_rebuild
            paths.data_dir = saved_data_dir
        check("failed rebuild leaves no stale ready marker",
              raised is not None and not marker.exists(),
              f"raised={raised!r} marker_exists={marker.exists()}")

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        for name, _, detail in failed:
            print(f"  FAILED: {name} {detail}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
