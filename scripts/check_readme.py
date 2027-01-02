#!/usr/bin/env python3
"""Check that README.md and CONTRIBUTING.md of every Reversi repository follow docs/.

    check_readme.py                       # the develop branch of every repository
    check_readme.py reversigo reversiruby # only these
    check_readme.py --file README.md reversigo   # a local file, before a commit

Exit code: 0 no difference, 1 differences, 2 a README could not be read.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys

OWNER = 'yuta-yoshinaga'
KINDS = {
    'server': ['ReversiAspDotNetCore', 'ReversiPython', 'reversic', 'reversicobol', 'reversicplusplus', 'reversid',
               'reversielixir', 'reversigo', 'reversihaskell', 'reversijava', 'reversikotlin', 'reversinodejs',
               'reversiobjectivec', 'reversiphp', 'reversiruby', 'reversirust', 'reversispring', 'reversiswift',
               'reversizig', 'reversi4colorjava', 'reversi4colorphp'],
    'electron': ['electron_reversi', 'electron_reversi4color'],
    'desktop': ['reversiwpf', 'reversiform', 'reversi4colorwpf', 'reversi4colorform'],
}
# These have their own screens, or are the source of the shared page.
NO_SHARED_PAGE = {*KINDS['desktop'], 'reversigo'}
# COBOL has no usual documentation tool, and Doxygen cannot read it.
NO_API_DOCS = {'reversicobol'}
DOCS = Path(__file__).resolve().parents[1] / 'docs'
KIND = {repo: kind for kind, repos in KINDS.items() for repo in repos}
INSTALL = 'アプリの入れ方'
# Required headings, in this order. ルール is required in the four-colour games only.
HEADINGS = {
    'server': ['できること', 'ルール', '動かし方', '仕組み', 'ほかの版', '開発', 'コントリビューション', 'ライセンス'],
    'electron': ['できること', 'ルール', INSTALL, '動かし方', '仕組み', 'ほかの版', '開発', 'コントリビューション', 'ライセンス'],
    'desktop': ['できること', 'ルール', INSTALL, '仕組み', 'ほかの版', '開発', 'コントリビューション', 'ライセンス'],
}
# Allowed besides the required ones. SignPath asks for "Privacy policy" by that name.
EXTRA = {'electron_reversi': ['Privacy policy'], 'electron_reversi4color': ['データの保存と通信']}


def outside_code(text):
    """Blank out fenced code, so that a comment in a shell example is not a heading."""
    return re.sub(r'^(```|~~~).*?^\1[ \t]*$', '', text, flags=re.M | re.S)


def sections(text):
    parts = re.split(r'^## +(.+?)[ \t]*$', outside_code(text), flags=re.M)
    return parts[0], list(zip(parts[1::2], parts[2::2]))


def badges(repo):
    url = f'https://github.com/{OWNER}/{repo}'
    return [
        f'[![CI]({url}/actions/workflows/ci.yml/badge.svg?branch=develop)]({url}/actions/workflows/ci.yml)',
        f'[![Release](https://img.shields.io/github/v/release/{OWNER}/{repo})]({url}/releases)',
        '[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)',
    ]


def check(repo, text):
    """Return the differences between a README and the template."""
    text = text.replace('\r\n', '\n')  # some of the repositories keep CRLF
    kind = KIND[repo]
    url = f'https://github.com/{OWNER}/{repo}'
    pages = f'https://{OWNER}.github.io/{repo}/'
    head, body = sections(text)
    found = []

    # Head: title, badges, one sentence, where to play, a picture. One blank line between each.
    blocks = [b.strip('\n') for b in re.split(r'\n{2,}', head.strip('\n'))]
    if len(blocks) != 5:
        found.append(f'head: {len(blocks)} blocks, expected 5 (title, badges, summary, play link, picture)')
    if not re.fullmatch(r'# \S.*', blocks[0]):
        found.append('head: the title must be alone, with a blank line after it')
    if '\n'.join(badges(repo)) not in blocks:
        found.append('head: the badges must be CI, Release, License, exactly as in the template')
    play = {'server': f'**[遊んでみる](https://{repo.lower()}.onrender.com/)**', 'electron': f']({pages})**',
            'desktop': f'**[アプリをダウンロード]({url}/releases/latest)**'}[kind]
    if not any(b.startswith('**[') and play in b for b in blocks):
        found.append('head: no line with ' + play)
    if not re.fullmatch(r'<img src="(docs|\.github)/images/board\.png" alt="対局中の画面" width="\d+">', blocks[-1]):
        found.append('head: the last block must be the picture of a game')

    names = [name for name, _ in body]
    want = [h for h in HEADINGS[kind] if h != 'ルール' or '4color' in repo]
    if [n for n in names if n not in EXTRA.get(repo, [])] != want:
        found.append('headings: ' + ' / '.join(names) + '\n      expected: ' + ' / '.join(want))
    content = {}
    for name, value in body:
        content.setdefault(name, value)

    # The API documentation. Pages of the Electron games is the game itself.
    if repo in NO_API_DOCS:
        if 'API ドキュメント' in text:
            found.append('this repository has no API documentation')
    elif kind != 'electron':
        sentence = re.compile(r'^\S.*の説明は \[API ドキュメント\]\(' + re.escape(pages)
                              + r'\) で読めます。`develop` にマージするたびに更新されます。$', re.M)
        if not sentence.search(content.get('仕組み', '')):
            found.append('仕組み: no sentence that links to the API documentation ' + pages)
        other = [line for line in outside_code(text).splitlines()
                 if pages in line and not sentence.match(line) and not line.startswith('| `develop` |')]
        if other:
            found.append('the API documentation is linked again: ' + ' // '.join(other))
    elif 'API ドキュメント' in text:
        found.append('an Electron game has no API documentation, its page is the game')

    others = content.get('ほかの版', '')
    links = re.findall(r'\]\(https://github\.com/' + OWNER + r'/([\w.-]+)\)', others)
    linked = set(links)
    if linked != set(KIND) - {repo}:
        found.append('ほかの版: missing ' + str(sorted(set(KIND) - {repo} - linked))
                     + ', unexpected ' + str(sorted(linked - set(KIND) | linked & {repo})))

    if len(links) != len(linked):
        found.append('ほかの版: linked more than once: ' + str(sorted({r for r in links if links.count(r) > 1})))

    develop = content.get('開発', '')
    for part in ('[CLAUDE.md](CLAUDE.md)', '変更は `develop` 向けの Pull Request で送ってください。',
                 '`master`', f'[Release]({url}/releases)'):
        if part not in develop:
            found.append('開発: does not say ' + part)
    if content.get('コントリビューション', '').strip() != invitation().strip():
        found.append('コントリビューション: must be exactly as in the template')
    if not content.get('ライセンス', '').strip().startswith('[MIT](LICENSE)'):
        found.append('ライセンス: must start with [MIT](LICENSE)')
    if re.search(r'\n{3}(?!$)', text):
        found.append('two blank lines in a row')
    if not text.endswith('\n') or text.endswith('\n\n'):
        found.append('the file must end with one newline')
    return found


def missing_scripts(text, root):
    """Return the scripts that the README of a local checkout names but that do not exist."""
    names = set(re.findall(r'(?<![\w./-])((?:\./)?(?:\.claude/)?scripts/[\w./-]+\.(?:sh|ps1|py))', text))
    return ['no such file: ' + name for name in sorted(names) if not (root / name).is_file()]


def template(name):
    """Return the first example in a document of docs/."""
    text = (DOCS / name).read_text(encoding='utf-8')
    return re.search(r'^````markdown\n(.*?)^````$', text, flags=re.M | re.S)[1]


def invitation():
    """Return the section コントリビューション, which is the same in every README."""
    return re.search(r'^## コントリビューション\n(.*?)(?=^## )', template('readme.md'), flags=re.M | re.S)[1]


def check_contributing(repo, text, title):
    """Return the differences between a CONTRIBUTING.md and the template.

    Every line must be the same, except where the template has a <slot>.
    """
    slots = {
        '- <必要なもの>': r'(?:- \S.*\n)+',
        '<初回に実行するコマンド>': r'(?:(?!```)\S.*\n)*',
        '<確認のコマンド>': r'(?:(?!```)\S.*\n)+',
        '- <このリポジトリの注意>': r'(?:- \S.*\n)*',
    }
    text = text.replace('\r\n', '\n')
    position = 0
    for line in template('contributing.md').replace('<repo>', repo).replace('<名前>', title).splitlines():
        if line.startswith('- 画面は [reversigo]') and repo in NO_SHARED_PAGE:
            if line in text:
                return ['CONTRIBUTING.md: the page is not a copy here, remove: ' + line]
            continue
        # A slot takes every line of its kind, so it must stop before the next fixed line.
        pattern = slots.get(line)
        if pattern:
            end = re.compile(pattern).match(text, position)
            following = text[position:end.end()] if end else ''
            fixed = [m.start() for m in re.finditer(r'^- (?:ほかの道具と版は|画面は \[reversigo\]|`\.claude/hooks/shared-hooks)', following, flags=re.M)]
            stop = position + fixed[0] if fixed else (end.end() if end else position)
            if stop == position and pattern.endswith('+'):
                return ['CONTRIBUTING.md: nothing in place of ' + line]
            position = stop
        elif text.startswith(line + '\n', position):
            position += len(line) + 1
        else:
            return ['CONTRIBUTING.md: expected: ' + line + '\n      found: ' + text[position:].split('\n')[0]]
    rest = text[position:]
    found = ['CONTRIBUTING.md: unexpected at the end: ' + rest.strip()[:80]] if rest else []
    return found + ['CONTRIBUTING.md: a <slot> was not filled: ' + s for s in re.findall(r'<[^\x00-\x7f][^>\n]*>', text)]


def title_of(readme):
    return readme.replace('\r\n', '\n').split('\n')[0].removeprefix('# ')


def fetch(repo, name='README.md'):
    url = f'https://raw.githubusercontent.com/{OWNER}/{repo}/develop/{name}'
    return subprocess.run(['curl', '-fsSL', '--retry', '5', '--retry-all-errors', '--max-time', '30', url],
                          check=True, capture_output=True).stdout.decode('utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('repositories', nargs='*')
    parser.add_argument('--file', help='check this file as the README of the one repository named')
    args = parser.parse_args(argv)
    repos = args.repositories or sorted(KIND, key=str.lower)
    unknown = [r for r in repos if r not in KIND]
    if unknown:
        parser.error('unknown repository: ' + ', '.join(unknown))
    if args.file and len(args.repositories) != 1:
        parser.error('--file needs exactly one repository')

    def read(repo):
        try:
            if args.file:
                path = Path(args.file)
                text = path.read_text(encoding='utf-8')
                guide = (path.parent / 'CONTRIBUTING.md').read_text(encoding='utf-8')
                return (check(repo, text) + check_contributing(repo, guide, title_of(text))
                        + missing_scripts(text + guide, path.parent))
            text = fetch(repo)
            return check(repo, text) + check_contributing(repo, fetch(repo, 'CONTRIBUTING.md'), title_of(text))
        except (OSError, UnicodeError, subprocess.CalledProcessError) as error:
            return error

    status = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for repo, result in zip(repos, pool.map(read, repos)):
            if isinstance(result, Exception):
                print(f'{repo}: cannot read: {result}')
                status = 2
            elif result:
                print(f'{repo}:')
                for line in result:
                    print('  - ' + line)
                status = max(status, 1)
            else:
                print(f'{repo}: ok')
    return status


if __name__ == '__main__':
    sys.exit(main())
