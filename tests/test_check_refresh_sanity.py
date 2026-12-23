import json
import tempfile
import unittest
from pathlib import Path

from scripts.check_refresh_sanity import check


def write(directory: Path, name: str, active: int, sold: int, models: int = 5) -> None:
    listings = [{"state": "active", "model": f"m{i % models}"} for i in range(active)]
    listings += [{"state": "sold", "model": f"m{i % models}"} for i in range(sold)]
    (directory / name).write_text(json.dumps({"listings": listings}))


class SanityTest(unittest.TestCase):
    def test_normal_change_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp), "auto-2026-11-04.json", 1000, 100)
            write(Path(tmp), "auto-2026-11-05.json", 980, 105)
            self.assertEqual(check(Path(tmp)), [])

    def test_big_drop_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp), "auto-2026-11-04.json", 1000, 100)
            write(Path(tmp), "auto-2026-11-05.json", 300, 100)
            problems = check(Path(tmp))
            self.assertTrue(any("판매중" in problem for problem in problems))

    def test_first_run_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp), "auto-2026-11-05.json", 10, 1)
            self.assertEqual(check(Path(tmp)), [])

    def test_market_and_valid_average_drop(self):
        with tempfile.TemporaryDirectory() as tmp:
            imports, averages = Path(tmp) / "imports", Path(tmp) / "aggregates"
            imports.mkdir()
            averages.mkdir()
            for index in (1, 2):
                listings = [dict(model="x", state="active", marketplace="joongna" if i < index * 5 else "bunjang") for i in range(10)]
                rows = [dict(model=str(i), sample_size=int(index == 1), average_price_krw=100000) for i in range(5)]
                (imports / f"auto-{index}.json").write_text(json.dumps(dict(listings=listings)))
                (averages / f"sold-averages-{index}.json").write_text(json.dumps(dict(rows=rows)))
            problems = str(check(imports))
            self.assertIn("번개장터", problems)
            self.assertIn("유효 평균 모델", problems)


if __name__ == "__main__":
    unittest.main()
