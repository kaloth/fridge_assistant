"""Official inflation: reading the OECD's answers."""

import unittest

from tests.hastubs import load_module

HEAD = "DATAFLOW,REF_AREA,FREQ,TIME_PERIOD,OBS_VALUE,OBS_STATUS\n"


def answer(*rows):
    return HEAD + "".join(f"x,GBR,{'A' if len(p) == 4 else 'M'},{p},{v},A\n" for p, v in rows)


class TestRates(unittest.TestCase):
    def rates(self, *texts):
        mod = load_module("inflation")
        return [(r["year"], r["rate"], r["months"]) for r in mod.yearly_rates(list(texts))]

    def test_year_figure_wins_and_running_year_is_an_average(self):
        self.assertEqual(self.rates(answer(
            ("2025-01", 9), ("2026-02", 3), ("2025", 4.23), ("2026-01", 2), ("2024", ""), ("2023", "NaN"),
        )), [(2025, 4.2, 12), (2026, 2.5, 2)])

    def test_the_new_classification_wins(self):
        self.assertEqual(
            self.rates(answer(("2024", 1), ("2025", 2)), answer(("2025", 3))),
            [(2024, 1.0, 12), (2025, 3.0, 12)])

    def test_no_answer_or_an_error_page(self):
        self.assertEqual(self.rates(), [])
        self.assertEqual(self.rates("<html>busy</html>"), [])
