import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))
from scripts import check_readme as cr


ROOT = Path(__file__).parents[1]
REPO = "reversihaskell"


def template_readme(repo=REPO):
    source = (ROOT / "docs/readme.md").read_text(encoding="utf-8")
    block = re.search(r"````markdown\n(.*?)\n````", source, re.S).group(1)
    links = "\n".join(
        f"- [{name}](https://github.com/{cr.OWNER}/{name})"
        for name in sorted(set(cr.KIND) - {repo}, key=str.lower)
    )
    return (block.replace("<repo>", repo)
            .replace("<名前>", repo)
            .replace("<言語>", "Haskell")
            .replace("<クラス、コードなど>", "クラス")
            .replace("<機能>", "対局")
            .replace("<手元で動かす手順>", "実行します。")
            .replace("<対局の流れ>", "サーバーで処理します。")
            .replace("<場所>", "server")
            .replace("<役割>", "対局を処理")
            .replace("<ほかのリポジトリすべてへのリンク>", links)
            .replace("<コマンド>", "test")
            .replace("<内容>", "試験") + "\n")


def template_contributing(repo=REPO, *, title=None, first_command="make setup", notes="変更前に既存のテストを確認してください", include_screen=None):
    title = title or repo
    source = cr.template("contributing.md")
    text = source.replace("<repo>", repo).replace("<名前>", title)
    text = text.replace("- <必要なもの>", "- Go")
    if first_command:
        text = text.replace("<初回に実行するコマンド>", first_command)
    else:
        text = text.replace("<初回に実行するコマンド>\n", "")
    text = text.replace("<確認のコマンド>", "make lint\nmake test\nmake coverage")
    if notes:
        text = text.replace("- <このリポジトリの注意>", "\n".join("- " + line for line in notes.splitlines()))
    else:
        text = text.replace("- <このリポジトリの注意>\n", "")
    screen = next(line for line in source.splitlines() if line.startswith("- 画面は "))
    if include_screen is False or (include_screen is None and repo in cr.NO_SHARED_PAGE):
        text = text.replace(screen + "\n", "")
    return text


class CheckReadmeTests(unittest.TestCase):
    def test_template_is_a_valid_readme(self):
        self.assertEqual(cr.check(REPO, template_readme()), [])

    def test_contributing_template_is_valid(self):
        self.assertEqual(cr.check_contributing(REPO, template_contributing(), REPO), [])

    def test_contributing_accepts_crlf(self):
        text = template_contributing().replace("\n", "\r\n")
        self.assertEqual(cr.check_contributing(REPO, text, REPO), [])

    def test_contributing_fixed_line_change_reports_that_line(self):
        text = template_contributing().replace("興味を持っていただき、ありがとうございます。", "興味を持っていただき、感謝します。")
        differences = cr.check_contributing(REPO, text, REPO)
        self.assertEqual(len(differences), 1)
        self.assertTrue(differences[0].startswith("CONTRIBUTING.md: expected: 興味を持っていただき、ありがとうございます。"), differences)

    def test_contributing_missing_fixed_line_reports_that_line(self):
        text = template_contributing().replace("興味を持っていただき、ありがとうございます。変更を送るときの手順をまとめました。\n", "")
        differences = cr.check_contributing(REPO, text, REPO)
        self.assertEqual(len(differences), 1)
        self.assertTrue(differences[0].startswith("CONTRIBUTING.md: expected: 興味を持っていただき、ありがとうございます。変更を送るときの手順をまとめました。"), differences)

    def test_contributing_reports_unfilled_slot(self):
        text = template_contributing().replace("- Go", "- <必要なもの>")
        differences = cr.check_contributing(REPO, text, REPO)
        self.assertEqual(len(differences), 1)
        self.assertTrue(differences[0].startswith("CONTRIBUTING.md: a <slot> was not filled: <必要なもの>"), differences)

    def test_contributing_requires_one_or_more_requirements(self):
        text = template_contributing().replace("- Go\n", "")
        differences = cr.check_contributing(REPO, text, REPO)
        self.assertEqual(len(differences), 1)
        self.assertTrue(differences[0].startswith("CONTRIBUTING.md: nothing in place of - <必要なもの>"), differences)

    def test_contributing_optional_first_command_and_note_can_be_omitted(self):
        self.assertEqual(cr.check_contributing(REPO, template_contributing(first_command="", notes=""), REPO), [])

    def test_contributing_accepts_two_note_lines(self):
        text = template_contributing(notes="改行コードを変えない\n記録した正解データを書き換えない")
        self.assertEqual(cr.check_contributing(REPO, text, REPO), [])

    def test_contributing_rejects_trailing_line(self):
        text = template_contributing() + "余分な行\n"
        differences = cr.check_contributing(REPO, text, REPO)
        self.assertEqual(len(differences), 1)
        self.assertTrue(differences[0].startswith("CONTRIBUTING.md: unexpected at the end: 余分な行"), differences)

    def test_contributing_title_must_match_readme(self):
        text = template_contributing(title="別の名前")
        differences = cr.check_contributing(REPO, text, REPO)
        self.assertEqual(len(differences), 1)
        self.assertTrue(differences[0].startswith("CONTRIBUTING.md: expected: # reversihaskell へのコントリビューション"), differences)

    def test_contributing_shared_screen_line_is_required_only_when_shared(self):
        screen = next(line for line in cr.template("contributing.md").splitlines() if line.startswith("- 画面は "))
        for repo in ("reversigo", "reversiwpf"):
            text = template_contributing(repo, include_screen=True)
            differences = cr.check_contributing(repo, text, repo)
            self.assertEqual(len(differences), 1)
            self.assertTrue(differences[0].startswith("CONTRIBUTING.md: the page is not a copy here, remove: " + screen), differences)
        self.assertEqual(cr.check_contributing(REPO, template_contributing(REPO), REPO), [])

    def test_contributing_requires_shared_screen_line_for_other_repositories(self):
        text = template_contributing().replace("- 画面は [reversigo](https://github.com/yuta-yoshinaga/reversigo) のコピーです。画面を直すときは reversigo に送ってください\n", "")
        differences = cr.check_contributing(REPO, text, REPO)
        self.assertEqual(len(differences), 1)
        self.assertTrue(differences[0].startswith("CONTRIBUTING.md: expected: - 画面は [reversigo]"), differences)

    def test_readme_contribution_section_must_match(self):
        text = template_readme().replace("コントリビューション歓迎です！", "コントリビューションを歓迎します！")
        differences = cr.check(REPO, text)
        self.assertEqual(len(differences), 1)
        self.assertTrue(differences[0].startswith("コントリビューション: must be exactly as in the template"), differences)

    def test_single_readme_differences(self):
        def remove_api(text):
            return re.sub(r"^.*の説明は \[API ドキュメント\].*\n\n", "", text, flags=re.M)

        def duplicate_api_url(text):
            url = f"https://{cr.OWNER}.github.io/{REPO}/"
            return text.replace("## 仕組み", f"{url}\n\n## 仕組み")

        def rename_heading(text):
            return text.replace("## 動かし方", "## 実行方法")

        def reorder_headings(text):
            start = text.index("## 動かし方")
            middle = text.index("## 仕組み", start)
            end = text.index("## ほかの版", middle)
            movement, mechanism = text[start:middle], text[middle:end]
            return text[:start] + mechanism + movement + text[end:]

        def remove_sibling(text):
            return re.sub(r"^- \[.*?\]\(https://github\.com/yuta-yoshinaga/(?!reversihaskell)[^)]+\)\n", "", text, count=1, flags=re.M)

        def add_self(text):
            return text.replace("## 開発", f"- [自分](https://github.com/{cr.OWNER}/{REPO})\n\n## 開発")

        def link_twice(text):
            return text.replace("## 開発", f"- [x](https://github.com/{cr.OWNER}/reversigo)\n\n## 開発")

        def two_blank_lines(text):
            return text.replace("## 開発", "\n## 開発")

        def yellow_badge(text):
            return text.replace("License-MIT-blue.svg", "License-MIT-yellow.svg")

        def remove_image(text):
            return re.sub(r'^<img .*?>\n', "", text, count=1, flags=re.M)

        def remove_pr(text):
            return text.replace("変更は `develop` 向けの Pull Request で送ってください。", "変更を送ってください。")

        def two_final_newlines(text):
            return text.rstrip("\n") + "\n\n"

        cases = [(remove_api, "仕組み: no sentence"), (duplicate_api_url, "the API documentation is linked again"),
                 (rename_heading, "headings:"), (reorder_headings, "headings:"),
                 (remove_sibling, "ほかの版: missing ['"), (add_self, "ほかの版: missing [], unexpected ['"),
                 (link_twice, "ほかの版: linked more than once: ['reversigo']"),
                 (two_blank_lines, "two blank lines in a row"),
                 (yellow_badge, "head: the badges"), (remove_image, "head: 4 blocks"),
                 (remove_pr, "開発: does not say 変更は"), (two_final_newlines, "the file must end")]
        for mutate, expected in cases:
            with self.subTest(mutation=mutate.__name__):
                differences = cr.check(REPO, mutate(template_readme()))
                self.assertTrue(differences and differences[0].startswith(expected), differences)
                if mutate is remove_image:
                    self.assertGreater(len(differences), 1)
                else:
                    self.assertEqual(len(differences), 1, differences)

    def test_develop_table_row_may_link_to_api(self):
        text = template_readme().replace("| `test` | 試験 |", f"| `develop` | [API](https://{cr.OWNER}.github.io/{REPO}/) |")
        self.assertEqual(cr.check(REPO, text), [])

    def test_crlf_is_accepted(self):
        self.assertEqual(cr.check(REPO, template_readme().replace("\n", "\r\n")), [])

    def test_heading_inside_code_block_is_ignored(self):
        text = template_readme().replace("## できること", "```sh\n## コード例\n```\n\n## できること", 1)
        self.assertEqual(cr.check(REPO, text), [])

    def test_rules_heading_required_only_for_four_colour_repositories(self):
        two_colour = template_readme("reversihaskell")
        self.assertFalse(any("headings:" in issue for issue in cr.check("reversihaskell", two_colour)))
        four_colour = template_readme("reversi4colorjava")
        self.assertTrue(any("headings:" in issue for issue in cr.check("reversi4colorjava", four_colour)))
        four_colour = four_colour.replace("## 動かし方", "## ルール\n\n4 色です。\n\n## 動かし方")
        self.assertFalse(any("headings:" in issue for issue in cr.check("reversi4colorjava", four_colour)))
        extra_rule = two_colour.replace("## 動かし方", "## ルール\n\n2 色です。\n\n## 動かし方")
        headings = [issue for issue in cr.check("reversihaskell", extra_rule) if issue.startswith("headings:")]
        self.assertEqual(len(headings), 1)

    def test_electron_does_not_require_api_sentence(self):
        text = re.sub(r"^.*の説明は \[API ドキュメント\].*\n", "", template_readme("electron_reversi"), flags=re.M)
        self.assertFalse(any(issue.startswith("仕組み: no sentence") for issue in cr.check("electron_reversi", text)))
        wrong = "an Electron game has no API documentation, its page is the game"
        self.assertNotIn(wrong, cr.check("electron_reversi", text))
        self.assertIn(wrong, cr.check("electron_reversi", template_readme("electron_reversi")))

    def test_cobol_has_no_api_documentation(self):
        text = template_readme("reversicobol")
        self.assertEqual(cr.check("reversicobol", text), ["this repository has no API documentation"])
        text = re.sub(r"^.*の説明は \[API ドキュメント\].*\n\n", "", text, flags=re.M)
        self.assertEqual(cr.check("reversicobol", text), [])

    def test_local_file_may_name_only_scripts_that_exist(self):
        text = "`bash scripts/a.sh` `.claude/scripts/b.sh` `https://example.com/scripts/c.sh` `scripts/d.sh`"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("scripts/a.sh", ".claude/scripts/b.sh"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).touch()
            self.assertEqual(cr.missing_scripts(text, root), ["no such file: scripts/d.sh"])
            readme = root / "README.md"
            readme.write_text(template_readme(), encoding="utf-8")
            (root / "CONTRIBUTING.md").write_text(template_contributing(), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cr.main(["--file", str(readme), REPO]), 0)
                readme.write_text(template_readme().replace("`test`", "`scripts/d.sh`"), encoding="utf-8")
                self.assertEqual(cr.main(["--file", str(readme), REPO]), 1)

    def test_desktop_requires_download_line(self):
        text = template_readme("reversiwpf")
        self.assertTrue(any("no line with **[アプリをダウンロード]" in issue for issue in cr.check("reversiwpf", text)))

    def test_main_exit_codes_and_fetch_replacement(self):
        clean = template_readme()
        contributing = template_contributing()
        def fetched(repo, name="README.md"):
            return contributing if name == "CONTRIBUTING.md" else clean
        output = io.StringIO()
        with patch.object(cr, "fetch", side_effect=fetched) as fetch, contextlib.redirect_stdout(output):
            self.assertEqual(cr.main([REPO]), 0)
        self.assertEqual(fetch.call_args_list, [unittest.mock.call(REPO), unittest.mock.call(REPO, "CONTRIBUTING.md")])
        self.assertIn("ok", output.getvalue())

        output = io.StringIO()
        with patch.object(cr, "fetch", side_effect=lambda repo, name="README.md": clean + "\n" if name == "README.md" else contributing) as fetch, contextlib.redirect_stdout(output):
            self.assertEqual(cr.main([REPO]), 1)
        self.assertEqual(fetch.call_args_list, [unittest.mock.call(REPO), unittest.mock.call(REPO, "CONTRIBUTING.md")])

        output = io.StringIO()
        with patch.object(cr, "fetch", side_effect=OSError("offline")), contextlib.redirect_stdout(output):
            self.assertEqual(cr.main([REPO]), 2)
        self.assertIn("cannot read", output.getvalue())

        output = io.StringIO()
        with patch.object(cr, "fetch", side_effect=[clean, OSError("missing CONTRIBUTING.md")]), contextlib.redirect_stdout(output):
            self.assertEqual(cr.main([REPO]), 2)
        self.assertIn("cannot read", output.getvalue())

    def test_main_rejects_unknown_and_file_with_two_repositories(self):
        for args, expected in ((["unknown-repo"], "unknown repository"),
                               (["--file", "README.md", "reversihaskell", "reversigo"], "--file needs exactly one repository")):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    cr.main(args)
                self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
