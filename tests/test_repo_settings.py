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


class ApplyTests(unittest.TestCase):
    def setup_data(self):
        data = expected()
        return data, data["repositories"][0]

    def current(self, data, **changes):
        result = copy.deepcopy(data["defaults"])
        result.update(changes)
        return result

    def test_dry_run_never_writes(self):
        data, repo = self.setup_data()
        current = self.current(data, allow_squash_merge=not data["defaults"]["allow_squash_merge"])
        out = io.StringIO()
        with patch.object(rs, "inspect_repository", return_value=(current, "main", False)), patch.object(rs, "gh_write") as write, contextlib.redirect_stdout(out):
            self.assertEqual(rs.apply(data, [repo]), 0)
        write.assert_not_called()
        self.assertIn("→", out.getvalue())

    def test_write_methods_endpoints_and_grouping(self):
        current = {"allow_squash_merge": False, "allow_merge_commit": False, "secret_scanning": "disabled", "secret_scanning_push_protection": "disabled", "actions_default_permissions": "read", "actions_can_approve_pull_requests": False}
        changes = [("allow_squash_merge", False, True), ("allow_merge_commit", False, True), ("secret_scanning", "disabled", "enabled"), ("secret_scanning_push_protection", "disabled", "enabled"), ("actions_can_approve_pull_requests", False, True)]
        with patch.object(rs, "gh_write") as write:
            rs._write_repository("o", "r", changes, current, "main")
        got = [(c.args[0], c.args[1], c.args[2] if len(c.args) > 2 else None) for c in write.call_args_list]
        self.assertIn(("PATCH", "repos/o/r", {"allow_squash_merge": True, "allow_merge_commit": True}), got)
        self.assertIn(("PATCH", "repos/o/r", {"security_and_analysis": {"secret_scanning": {"status": "enabled"}, "secret_scanning_push_protection": {"status": "enabled"}}}), got)
        self.assertIn(("PUT", "repos/o/r/actions/permissions/workflow", {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": True}), got)

    def test_dependabot_and_branch_write(self):
        current = {"dependabot_security_updates": "disabled"}
        with patch.object(rs, "gh_write") as write:
            rs._write_repository("o", "r", [("dependabot_security_updates", "disabled", "enabled"), ("branch_pull_request_required", False, True)], current, "topic/a")
        self.assertEqual([c.args[:2] for c in write.call_args_list], [("PUT", "repos/o/r/vulnerability-alerts"), ("PUT", "repos/o/r/automated-security-fixes"), ("PATCH", "repos/o/r/branches/topic%2Fa/protection/required_pull_request_reviews")])
        with patch.object(rs, "gh_write") as write:
            rs._write_repository("o", "r", [("dependabot_security_updates", "enabled", "disabled")], current, "main")
        self.assertEqual(write.call_args.args[:2], ("DELETE", "repos/o/r/automated-security-fixes"))

    def test_without_legacy_protection_is_manual_and_only_validation(self):
        data, repo = self.setup_data()
        data["defaults"]["branch_pull_request_required"] = True
        current = self.current(data, branch_pull_request_required=False)
        output = io.StringIO()
        with patch.object(rs, "inspect_repository", return_value=(current, "main", False)), patch.object(rs, "gh_write") as write, contextlib.redirect_stdout(output):
            self.assertEqual(rs.apply(data, [repo]), 0)
            self.assertEqual(rs.apply(data, [repo], yes=True), 1)
        write.assert_not_called()
        self.assertIn("(手で変える)", output.getvalue())
        with self.assertRaises(rs.CheckError):
            rs.apply(data, [repo], ["unknown"])

    def run_apply(self, data, state, only=None, yes=True, stale_reads=0, broken_reads=(), broken_writes=()):
        """Run apply against an in-memory GitHub. Returns exit code, stdout, stderr, and writes."""
        reads, writes = {}, []

        def inspect(_owner, repo, include_details=False):
            if repo in broken_reads:
                raise rs.CheckError("read failed")
            reads[repo] = reads.get(repo, 0) + 1
            if reads[repo] == 1:
                before[repo] = dict(state[repo])
            # The first read is the real state; after a write, old values can linger.
            lingering = 1 < reads[repo] <= 1 + stale_reads
            values = dict(before[repo] if lingering else state[repo])
            return (values, "main", True) if include_details else values

        def write(method, endpoint, body=None):
            repo = endpoint.split("/")[2]
            if repo in broken_writes:
                raise rs.CheckError("write failed")
            writes.append((method, endpoint, body))
            state[repo].update(body)

        before = {}
        out, err = io.StringIO(), io.StringIO()
        with patch.object(rs, "inspect_repository", side_effect=inspect), patch.object(rs, "gh_write", side_effect=write), \
                patch.object(rs, "wait_before_retry"), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = rs.apply(data, list(state), only, yes)
        return code, out.getvalue(), err.getvalue(), writes

    def test_exception_is_the_target_and_only_narrows_the_settings(self):
        data, repo = self.setup_data()
        data["exceptions"][repo] = {"allow_squash_merge": {"value": False, "reason": "test"}}
        state = {repo: self.current(data, allow_squash_merge=True, allow_rebase_merge=False)}
        code, out, _err, writes = self.run_apply(data, state, ["allow_squash_merge"])
        self.assertEqual(code, 0)
        self.assertEqual(writes, [("PATCH", f"repos/yuta-yoshinaga/{repo}", {"allow_squash_merge": False})])
        self.assertNotIn("allow_rebase_merge", out)

    def test_change_that_shows_late_is_applied(self):
        data, repo = self.setup_data()
        code, out, err, _writes = self.run_apply(data, {repo: self.current(data, allow_squash_merge=False)}, stale_reads=2)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("1 リポジトリの 1 項目を変えました。", out)

    def test_change_that_never_shows_is_an_error_and_not_counted(self):
        data, repo = self.setup_data()
        code, out, err, _writes = self.run_apply(data, {repo: self.current(data, allow_squash_merge=False)}, stale_reads=99)
        self.assertEqual(code, 2)
        self.assertIn("反映されていません", err)
        self.assertIn("0 リポジトリの 0 項目を変えました。", out)

    def test_failed_write_is_not_counted_and_others_continue(self):
        data, first = self.setup_data()
        second = data["repositories"][2]
        state = {name: self.current(data, allow_squash_merge=False) for name in (first, second)}
        code, out, err, writes = self.run_apply(data, state, broken_writes=(first,))
        self.assertEqual(code, 2)
        self.assertIn(f"{first}: 変更失敗", err)
        self.assertEqual([w[1] for w in writes], [f"repos/yuta-yoshinaga/{second}"])
        self.assertIn("1 リポジトリの 1 項目を変えました。", out)

    def test_repository_that_cannot_be_read_is_not_written(self):
        data, first = self.setup_data()
        second = data["repositories"][2]
        state = {name: self.current(data, allow_squash_merge=False) for name in (first, second)}
        for yes, expected_writes in ((False, 0), (True, 1)):
            with self.subTest(yes=yes):
                code, _out, err, writes = self.run_apply(data, copy.deepcopy(state), yes=yes, broken_reads=(first,))
                self.assertEqual(code, 2)
                self.assertIn(f"{first}: 取得失敗", err)
                self.assertEqual(len(writes), expected_writes)

    def test_changing_one_actions_value_sends_the_current_other_value(self):
        for current, change, body in (
            ({"actions_default_permissions": "write", "actions_can_approve_pull_requests": False},
             ("actions_default_permissions", "write", "read"), {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False}),
            ({"actions_default_permissions": "write", "actions_can_approve_pull_requests": False},
             ("actions_can_approve_pull_requests", False, True), {"default_workflow_permissions": "write", "can_approve_pull_request_reviews": True}),
        ):
            with self.subTest(change=change), patch.object(rs, "gh_write") as write:
                rs._write_repository("o", "r", [change], current, "main")
                write.assert_called_once_with("PUT", "repos/o/r/actions/permissions/workflow", body)


if __name__ == "__main__":
    unittest.main()
