import unittest

from evaluate import dataset, evaluate


class Replay(unittest.TestCase):
    def test_known_defects(self):
        result = evaluate(dataset())
        self.assertEqual(result["conflict_recall"], 1)
        self.assertEqual(result["missing_recall"], 1)
        self.assertEqual(result["max_mm"], 27)
        self.assertEqual(result["unsafe_proposals"], 0)
        self.assertEqual(result["repeat_matches"], 10)
        self.assertLess(result["feature_matches"], result["cases"])
        self.assertEqual(result["fit_approvals"], 0)
        self.assertIsNone(evaluate([])["mae_mm"])
