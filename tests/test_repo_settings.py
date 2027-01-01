import copy
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))
from scripts import repo_settings as rs


def expected():
    return json.loads((Path(__file__).parents[1] / "settings/expected.json").read_text())


class ExpectedValidationTests(unittest.TestCase):
    def assert_invalid(self, mutate):
        value = expected()
        mutate(value)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "expected.json"
            path.write_text(json.dumps(value))
            with self.assertRaises(rs.CheckError):
                rs.load_expected(path)

    def test_real_expected_file_is_valid(self):
        self.assertEqual(len(rs.load_expected(Path(__file__).parents[1] / "settings/expected.json")["repositories"]), 25)

    def test_unknown_default_setting(self):
        self.assert_invalid(lambda x: x["defaults"].update(mystery=True))

    def test_unknown_exception_setting(self):
        self.assert_invalid(lambda x: x["exceptions"]["reversigo"].update(mystery={"value": True, "reason": "理由"}))

    def test_exception_repository_not_listed(self):
        self.assert_invalid(lambda x: x["exceptions"].update(other={"allow_squash_merge": {"value": False, "reason": "理由"}}))

    def test_blank_exception_reason(self):
        self.assert_invalid(lambda x: x["exceptions"]["reversigo"]["actions_can_approve_pull_requests"].update(reason="  "))

    def test_redundant_exception(self):
        self.assert_invalid(lambda x: x["exceptions"]["reversigo"]["actions_can_approve_pull_requests"].update(value=True))

    def test_duplicate_repository(self):
        self.assert_invalid(lambda x: x["repositories"].append(x["repositories"][0]))


class CheckTests(unittest.TestCase):
    def test_main_exit_codes_for_clean_difference_and_error(self):
        data = expected()
        name = data["repositories"][0]
        output = io.StringIO()
        with patch.object(rs, "load_expected", return_value=data), patch.object(rs, "check", return_value=({name: []}, {})), contextlib.redirect_stdout(output):
            self.assertEqual(rs.main(["check", name]), 0)
        self.assertIn("すべてが期待どおり", output.getvalue())

        output = io.StringIO()
        with patch.object(rs, "load_expected", return_value=data), patch.object(rs, "check", return_value=({name: [("allow_squash_merge", False, True)]}, {})), contextlib.redirect_stdout(output):
            self.assertEqual(rs.main(["check", name]), 1)
        self.assertIn("1 件に差があります", output.getvalue())

        output = io.StringIO()
        errors = io.StringIO()
        with patch.object(rs, "load_expected", return_value=data), patch.object(rs, "check", return_value=({}, {name: "offline"})), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(rs.main(["check", name]), 2)
        self.assertIn("取得失敗 1 件", output.getvalue())
        self.assertIn("offline", errors.getvalue())

    def test_clean_returns_zero(self):
        data = expected()
        actual = {key: value for key, value in data["defaults"].items()}
        with patch.object(rs, "inspect_repository", return_value=actual):
            differences, errors = rs.check(data, ["sample"])
        self.assertEqual(differences["sample"], [])
        self.assertEqual(errors, {})

    def test_difference_returns_one(self):
        data = expected()
        actual = copy.deepcopy(data["defaults"])
        actual["allow_squash_merge"] = False
        with patch.object(rs, "inspect_repository", return_value=actual):
            differences, errors = rs.check(data, ["sample"])
        self.assertEqual(differences["sample"], [("allow_squash_merge", False, True)])
        self.assertFalse(errors)

    def test_exception_is_applied(self):
        data = expected()
        actual = copy.deepcopy(data["defaults"])
        actual["actions_can_approve_pull_requests"] = False
        with patch.object(rs, "inspect_repository", return_value=actual):
            differences, _ = rs.check(data, ["reversigo"])
        self.assertFalse(differences["reversigo"])

    def test_api_failure_is_error_not_clean(self):
        data = expected()
        with patch.object(rs, "inspect_repository", side_effect=rs.CheckError("API failed")):
            differences, errors = rs.check(data, ["sample"])
        self.assertEqual(differences, {})
        self.assertIn("sample", errors)

    def test_404_with_different_body_is_failure(self):
        with patch.object(rs, "gh_get", side_effect=[[], rs.CheckError("HTTP 404: Something else")]):
            with self.assertRaises(rs.CheckError):
                rs._branch_values("owner", "repo", "main")

    def test_empty_required_checks_are_false(self):
        with patch.object(rs, "gh_get", side_effect=[
            [{"type": "required_status_checks", "parameters": {"required_status_checks": []}}],
            {"required_status_checks": {"contexts": [], "checks": []}},
        ]):
            values = rs._branch_values("owner", "repo", "main")
        self.assertFalse(values["branch_status_checks_required"])

    def test_ruleset_alone_satisfies_branch_settings(self):
        rules = [{"type": "pull_request"}, {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "ci"}]}}, {"type": "non_fast_forward"}, {"type": "deletion"}]
        with patch.object(rs, "gh_get", side_effect=[rules, rs.CheckError("HTTP 404: Branch not protected")]):
            values = rs._branch_values("owner", "repo", "main")
        self.assertTrue(all(values.values()))

    def test_legacy_protection_alone_satisfies_branch_settings(self):
        protection = {
            "required_pull_request_reviews": {},
            "required_status_checks": {"checks": [{"context": "ci"}], "contexts": []},
            "allow_force_pushes": {"enabled": False}, "allow_deletions": {"enabled": False},
        }
        with patch.object(rs, "gh_get", side_effect=[[], protection]):
            values = rs._branch_values("owner", "repo", "main")
        self.assertTrue(all(values.values()))

    def test_null_secret_setting_fails(self):
        info = {key: True for key in ("allow_squash_merge", "allow_merge_commit", "allow_rebase_merge", "allow_auto_merge", "allow_update_branch", "delete_branch_on_merge")}
        info.update(default_branch="main", security_and_analysis={"secret_scanning": {"status": None}})
        with patch.object(rs, "gh_get", return_value=info):
            with self.assertRaises(rs.CheckError):
                rs.inspect_repository("owner", "repo")

    def test_unknown_cli_repository_is_rejected(self):
        with patch.object(rs, "load_expected", return_value=expected()):
            self.assertEqual(rs.main(["check", "not-listed"]), 2)


if __name__ == "__main__":
    unittest.main()
