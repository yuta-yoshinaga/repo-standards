#!/usr/bin/env python3
"""Compare GitHub repository settings with the checked-in expectations."""

import argparse
import concurrent.futures
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote


BOOLEAN_SETTINGS = {
    "allow_squash_merge", "allow_merge_commit", "allow_rebase_merge",
    "allow_auto_merge", "allow_update_branch", "delete_branch_on_merge",
    "actions_can_approve_pull_requests", "branch_pull_request_required",
    "branch_status_checks_required", "branch_force_push_blocked",
    "branch_deletion_blocked",
}
STRING_SETTINGS = {
    "secret_scanning", "secret_scanning_push_protection",
    "dependabot_security_updates", "actions_default_permissions",
}
SETTING_NAMES = BOOLEAN_SETTINGS | STRING_SETTINGS


class CheckError(Exception):
    pass


def gh_get(endpoint):
    """The sole GitHub CLI boundary; returns decoded JSON or raises CheckError."""
    try:
        result = subprocess.run(
            ["gh", "api", endpoint], capture_output=True, text=True, check=False
        )
    except OSError as exc:
        raise CheckError(f"gh を起動できません: {exc}") from exc
    if result.returncode:
        raise CheckError((result.stderr or result.stdout or "gh api に失敗しました").strip())
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise CheckError(f"GitHub API の JSON を解析できません: {exc}") from exc


def load_expected(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckError(f"設定ファイルを読めません: {exc}") from exc
    if not isinstance(data, dict):
        raise CheckError("設定ファイルは JSON オブジェクトである必要があります")
    for key in ("owner", "repositories", "defaults", "exceptions"):
        if key not in data:
            raise CheckError(f"設定ファイルに {key} がありません")
    repos, defaults, exceptions = data["repositories"], data["defaults"], data["exceptions"]
    if not isinstance(data["owner"], str) or not data["owner"]:
        raise CheckError("owner は空でない文字列にしてください")
    if not isinstance(repos, list) or any(not isinstance(x, str) or not x for x in repos):
        raise CheckError("repositories は名前の配列にしてください")
    if len(repos) != len(set(repos)):
        raise CheckError("repositories に重複があります")
    if not isinstance(defaults, dict) or not isinstance(exceptions, dict):
        raise CheckError("defaults と exceptions はオブジェクトにしてください")
    unknown = (set(defaults) | {s for values in exceptions.values() if isinstance(values, dict) for s in values}) - SETTING_NAMES
    if unknown:
        raise CheckError(f"未知の設定名: {', '.join(sorted(unknown))}")
    if set(defaults) != SETTING_NAMES:
        raise CheckError("defaults に必要な設定名が揃っていません")
    for name, value in defaults.items():
        if name in BOOLEAN_SETTINGS and type(value) is not bool:
            raise CheckError(f"{name} の既定値は true または false にしてください")
        if name in STRING_SETTINGS and (not isinstance(value, str) or not value):
            raise CheckError(f"{name} の既定値は空でない文字列にしてください")
    for repo, values in exceptions.items():
        if repo not in repos:
            raise CheckError(f"repositories にない例外です: {repo}")
        if not isinstance(values, dict):
            raise CheckError(f"{repo} の例外はオブジェクトにしてください")
        for name, spec in values.items():
            if not isinstance(spec, dict) or "value" not in spec or not isinstance(spec.get("reason"), str) or not spec["reason"].strip():
                raise CheckError(f"{repo}.{name} の例外には value と空でない reason が必要です")
            if spec["value"] == defaults[name] and type(spec["value"]) is type(defaults[name]):
                raise CheckError(f"{repo}.{name} の例外値が既定値と同じです")
            if name in BOOLEAN_SETTINGS and type(spec["value"]) is not bool:
                raise CheckError(f"{repo}.{name} の例外値は true または false にしてください")
            if name in STRING_SETTINGS and not isinstance(spec["value"], str):
                raise CheckError(f"{repo}.{name} の例外値は文字列にしてください")
    return data


def _required(obj, key, context):
    if not isinstance(obj, dict) or key not in obj or obj[key] is None:
        raise CheckError(f"{context}: {key} を取得できません")
    return obj[key]


def _branch_values(owner, repo, branch):
    prefix = f"repos/{owner}/{repo}"
    encoded_branch = quote(branch, safe="")
    rules = gh_get(f"{prefix}/rules/branches/{encoded_branch}")
    if not isinstance(rules, list):
        raise CheckError("ブランチ ruleset の応答が配列ではありません")
    pr = status = force = deletion = False
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        kind = rule.get("type")
        pr |= kind == "pull_request"
        params = rule.get("parameters")
        if kind == "required_status_checks" and isinstance(params, dict):
            checks = params.get("required_status_checks")
            status |= isinstance(checks, list) and bool(checks)
        force |= kind == "non_fast_forward"
        deletion |= kind == "deletion"
    try:
        protection = gh_get(f"{prefix}/branches/{encoded_branch}/protection")
    except CheckError as exc:
        # gh's message carries the HTTP status and body for API errors.
        message = str(exc)
        if "404" not in message or "Branch not protected" not in message:
            raise
        protection = {}
    reviews = protection.get("required_pull_request_reviews") if isinstance(protection, dict) else None
    checks = protection.get("required_status_checks") if isinstance(protection, dict) else None
    force_cfg = protection.get("allow_force_pushes") if isinstance(protection, dict) else None
    delete_cfg = protection.get("allow_deletions") if isinstance(protection, dict) else None
    status_checks = isinstance(checks, dict) and (bool(checks.get("contexts")) or bool(checks.get("checks")))
    force_blocked = isinstance(force_cfg, dict) and force_cfg.get("enabled") is False
    deletion_blocked = isinstance(delete_cfg, dict) and delete_cfg.get("enabled") is False
    return {
        "branch_pull_request_required": pr or reviews is not None,
        "branch_status_checks_required": status or status_checks,
        "branch_force_push_blocked": force or force_blocked,
        "branch_deletion_blocked": deletion or deletion_blocked,
    }


def inspect_repository(owner, repo):
    prefix = f"repos/{owner}/{repo}"
    info = gh_get(prefix)
    actual = {}
    for name in ("allow_squash_merge", "allow_merge_commit", "allow_rebase_merge", "allow_auto_merge", "allow_update_branch", "delete_branch_on_merge"):
        actual[name] = _required(info, name, repo)
    security = _required(info, "security_and_analysis", repo)
    for key, api_name in (("secret_scanning", "secret_scanning"), ("secret_scanning_push_protection", "secret_scanning_push_protection"), ("dependabot_security_updates", "dependabot_security_updates")):
        item = _required(security, api_name, repo)
        actual[key] = _required(item, "status", f"{repo}.{key}")
    actions = gh_get(f"{prefix}/actions/permissions/workflow")
    permissions = _required(actions, "default_workflow_permissions", repo)
    if permissions not in ("read", "write"):
        raise CheckError(f"{repo}: default_workflow_permissions が不明です")
    actual["actions_default_permissions"] = permissions
    actual["actions_can_approve_pull_requests"] = _required(actions, "can_approve_pull_request_reviews", repo)
    branch = _required(info, "default_branch", repo)
    actual.update(_branch_values(owner, repo, branch))
    for name in SETTING_NAMES:
        if name not in actual or actual[name] is None:
            raise CheckError(f"{repo}.{name}: 値を取得できません")
    return actual


def check(expected, names):
    results = {}
    errors = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(inspect_repository, expected["owner"], name): name for name in names}
        for future in concurrent.futures.as_completed(futures):
            name = futures[future]
            try:
                results[name] = future.result()
            except Exception as exc:
                errors[name] = str(exc)
    differences = {}
    for name in names:
        if name not in results:
            continue
        wanted = dict(expected["defaults"])
        for setting, spec in expected["exceptions"].get(name, {}).items():
            wanted[setting] = spec["value"]
        differences[name] = [(setting, results[name][setting], value) for setting, value in wanted.items() if results[name][setting] != value]
    return differences, errors


def _show(value):
    if value is True:
        return "true"
    if value is False:
        return "false"
    return str(value)


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("check", help="設定を期待値と比較します")
    command.add_argument("repositories", nargs="*")
    args = parser.parse_args(argv)
    path = Path(__file__).resolve().parent.parent / "settings" / "expected.json"
    try:
        expected = load_expected(path)
        names = args.repositories or expected["repositories"]
        unknown = [name for name in names if name not in expected["repositories"]]
        if unknown:
            raise CheckError(f"repositories にない名前です: {', '.join(unknown)}")
        differences, errors = check(expected, names)
    except CheckError as exc:
        print(f"設定エラー: {exc}", file=sys.stderr)
        return 2
    for name in names:
        if name in errors:
            print(f"{name}: 取得失敗: {errors[name]}", file=sys.stderr)
        if differences.get(name):
            print(name)
            for setting, actual, wanted in differences[name]:
                print(f"  {setting}: {_show(actual)} (期待 {_show(wanted)})")
    count = sum(bool(differences.get(name)) for name in names)
    if errors:
        print(f"{len(names)} リポジトリ中 {count} 件に差があります。", end="")
    elif count:
        print(f"{len(names)} リポジトリ中 {count} 件に差があります。", end="")
    else:
        print(f"{len(names)} リポジトリすべてが期待どおりです。", end="")
    if errors:
        print(f" 取得失敗 {len(errors)} 件。", end="")
    print()
    return 2 if errors else (1 if count else 0)


if __name__ == "__main__":
    raise SystemExit(main())
