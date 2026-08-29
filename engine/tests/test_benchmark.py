from pathlib import Path

from harness.benchmark import BenchmarkStore, aggregate, read_suite, validate_suite


def test_suite_store_and_aggregate_are_reproducible(tmp_path: Path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "benchmarks").mkdir()
    (root / "benchmarks" / "smoke.yaml").write_text("""
name: Smoke
cases:
  - id: answer
    type: prompt
    input: diga Harness
    expected:
      contains: [Harness]
""".lstrip(), encoding="utf-8")
    suite = read_suite(root, "smoke")
    assert validate_suite(suite)["cases"] == 1

    store = BenchmarkStore(root)
    store.put("models", "fast", {"name": "Fast", "modelRef": "fast"})
    store.put("profiles", "default", {"name": "Completo", "mode": "logical"})
    store.put("comparisons", "cmp", {"name": "Comparação", "suiteId": "smoke"}, "ready")
    assert store.get("comparisons", "cmp")["state"] == "ready"

    summary = aggregate([
        {"variantId": "a", "warmup": False, "quality": 90, "cost": .02, "latencyMs": 100, "tokens": 1000, "success": True},
        {"variantId": "b", "warmup": False, "quality": 80, "cost": .01, "latencyMs": 200, "tokens": 900, "success": True},
    ], {"quality": 50, "cost": 15, "latency": 15, "tokens": 10, "reliability": 10})
    assert len(summary) == 2
    assert all("qualityPerDollar" in item for item in summary)

