from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caterpillar.cli import _is_clean_shortlist_row, _json_object_or_empty


class ShortlistCliTest(unittest.TestCase):
    def test_clean_shortlist_hides_unreliable_dilution_rows(self) -> None:
        self.assertFalse(_is_clean_shortlist_row("unreliable_dilution", ""))
        self.assertFalse(_is_clean_shortlist_row("missing_inventory_gap, unreliable_dilution", ""))
        self.assertFalse(_is_clean_shortlist_row("", "unreliable_dilution"))
        self.assertTrue(_is_clean_shortlist_row("missing_receivables_gap", "missing_inventory_gap"))

    def test_json_object_or_empty_handles_missing_join_values(self) -> None:
        self.assertEqual(_json_object_or_empty(float("nan")), {})
        self.assertEqual(_json_object_or_empty(None), {})
        self.assertEqual(_json_object_or_empty(""), {})
        self.assertEqual(_json_object_or_empty('{"flag_reasons":["negative_fcf"]}'), {"flag_reasons": ["negative_fcf"]})


if __name__ == "__main__":
    unittest.main()
