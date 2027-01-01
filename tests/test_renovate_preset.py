import json
import unittest
from pathlib import Path


class RenovatePresetTests(unittest.TestCase):
    def test_shared_values(self):
        path = Path(__file__).parents[1] / "default.json"
        with path.open(encoding="utf-8") as file:
            config = json.load(file)

        self.assertEqual(config["extends"], ["config:recommended", "helpers:pinGitHubActionDigests"])
        self.assertEqual(config["timezone"], "Asia/Tokyo")
        self.assertEqual(config["schedule"], ["* 0-8 * * 1"])
        self.assertEqual(config["minimumReleaseAge"], "7 days")
        self.assertEqual(config["internalChecksFilter"], "strict")
        self.assertEqual(config["vulnerabilityAlerts"], {"enabled": False})


if __name__ == "__main__":
    unittest.main()
