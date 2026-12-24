import unittest
from unittest.mock import patch

import visual_measurements as vision
from budget import quote
from evidence_units import grounded, readiness, scale_mm


class Evidence(unittest.TestCase):
    def test_units(self):
        for text, fragment, mm in [
            ("2 inches", "2", 50.8),
            ("width 1.25 cm", "1.25 cm", 12.5),
            ("12 mm", "12", 12),
            ("10", "10", 10),
            ("1″", "1", 25.4),
            ("2 wide", "2", 2),
        ]:
            self.assertTrue(grounded(text, fragment, mm))
        for text, fragment, mm in [
            ("2 inches", "2", 2),
            ("112", "12", 12),
            ("12.5", "12", 12),
            ("2 ft", "2", 2),
            ("2,5", "2", 2),
            ("1/2", "2", 2),
            ("2 1/2", "2", 2),
            ("10 and 20", "10 and 20", 20),
            ("10", "", 10),
            ("5.1", "1", 1),
            ("-12", "12", 12),
        ]:
            self.assertFalse(grounded(text, fragment, mm), text)

    def test_scale(self):
        self.assertEqual(scale_mm(120, 60, 25.4), 50.8)
        for n in [0, -1, True, float("nan"), float("inf"), 0.00001]:
            with self.assertRaises(ValueError):
                scale_mm(120, n, 25.4)

    def test_review(self):
        key = ("width", "left")

        def review(source="typed", blocked=False, mm=20):
            row = dict(
                dimension="width",
                region="left",
                blocked=blocked,
                selected=dict(source=source, value_mm=mm, confirmed=True),
            )
            return readiness([row], {key: (20, 0.25)})[str(key)]

        self.assertEqual(review(), "within tolerance")
        self.assertEqual(review("visual"), "estimate")
        self.assertEqual(review("typed", True), "review")
        self.assertEqual(review(mm=21), "outside tolerance")
        self.assertEqual(readiness([], {key: (20, 0.1)})[str(key)], "missing")
        for specs in [{}, {key: (20, -1)}]:
            with self.assertRaises(ValueError):
                readiness([], specs)

    def test_expired(self):
        with patch("budget.pricing_review", return_value=("1999", "2000")):
            with self.assertRaisesRegex(ValueError, "pricing"):
                quote("gpt-5.6-sol", 1)

    def test_vision(self):
        m = dict(
            region="face",
            dimension="depth",
            value_mm=50.8,
            source="spoken",
            seconds=1,
            quotation="2",
            frame_seconds=1,
            contacts="jaw edges",
            certainty="visible",
        )
        answer = dict(subject="block", summary="", question="", intent="", measurements=[m])

        def check():
            vision.check(
                answer,
                dict(segments=[dict(start=0, end=2, text="2 inches")]),
                [dict(seconds=1)],
                3,
            )

        check()
        for key, value in [
            ("seconds", True),
            ("value_mm", 2),
            ("frame_seconds", 2),
            ("certainty", "uncertain"),
            ("contacts", ""),
            ("value_mm", float("nan")),
        ]:
            with patch.dict(m, {key: value}), self.assertRaises(ValueError):
                check()
        with (
            patch.dict(m, {"source": "visual", "frame_seconds": -1, "certainty": "uncertain"}),
            patch.dict(answer, {"question": "Where?"}),
            self.assertRaises(ValueError),
        ):
            vision.check(answer, {}, [], 2)
