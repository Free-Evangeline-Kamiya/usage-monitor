import json
import unittest
from copy import deepcopy

from examples.preview import SAMPLE, preview


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads(SAMPLE.read_text(encoding="utf-8"))

    def test_plan_and_api(self):
        result = preview(self.snapshot)
        self.assertIn("5時間枠  82 %  リセット 2026-12-01T12:00:00Z", result)
        self.assertIn("週間枠  53 %", result)
        self.assertIn("実残高  12.80 USD", result)
        self.assertIn("今月の予算残額  未取得", result)

    def test_new_subscription_with_an_extra_quota(self):
        plan = deepcopy(self.snapshot["accounts"][0])
        plan.update(id="another", name="追加契約")
        plan["metrics"].append(dict(plan["metrics"][0], id="model", label="モデル別", value="0"))
        self.snapshot["accounts"].append(plan)
        result = preview(self.snapshot).split("追加契約")[1]
        self.assertIn("モデル別  0 %", result)

    def test_unknown_version(self):
        self.snapshot["version"] = 2
        with self.assertRaises(ValueError):
            preview(self.snapshot)
