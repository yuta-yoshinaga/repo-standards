#!/usr/bin/env python3
"""Check a local checkout of a Reversi repository against docs/design.md.

    check_design.py check reversirust --root ../reversirust
    check_design.py sync reversispring --root ../reversispring   # copy the shared code again
    ... --source ../reversijava      # a local checkout instead of the develop branch on GitHub

Exit code: 0 no difference, 1 differences, 2 the check could not run.
"""
import argparse
from pathlib import Path
import posixpath
import re
import subprocess
import sys
import tempfile
import time

OWNER = 'yuta-yoshinaga'
RANK = {'base': 0, 'domain': 1, 'usecase': 2, 'adapter': 3, 'outer': 4}
JSON_OR_HTTP = {
    '.c': r'#\s*include\s*<(?:sys/socket|netinet|arpa|netdb)',
    '.cpp': r'#\s*include\s*<(?:nlohmann|httplib|boost|sys/socket|netinet)',
    '.d': r'\b(?:std\.json|std\.socket|std\.net|vibe)\b',
    '.ex': r'\b(?:JSON|Jason|Plug|Bandit)\b',
    '.rs': r'\b(?:serde|serde_json|axum|hyper|tokio|std::net)\b',
    '.zig': r'\bstd\.(?:json|http|net)\b',
}
JSON_OR_HTTP['.h'] = JSON_OR_HTTP['.c']
JSON_OR_HTTP['.hpp'] = JSON_OR_HTTP['.cpp']
COMMENT = {'.cob': '*>', '.ex': '#'}

# root: where the sources are. layers: folder or file below root -> role. free: files outside the roles.
# controller: files that must leave every command to the use cases.
LAYERS = {
    'reversic': {
        'root': 'src', 'suffixes': ['.c', '.h'], 'free': ['main.c'],
        'layers': {'base': 'base', 'domain': 'domain', 'usecase': 'usecase', 'adapter': 'adapter', 'web': 'outer'}},
    'reversicplusplus': {
        'root': 'src', 'suffixes': ['.cpp', '.hpp'], 'free': ['main.cpp'],
        'layers': {'domain': 'domain', 'usecase': 'usecase', 'adapter': 'adapter', 'infrastructure': 'outer',
                   'web.hpp': 'outer'}},
    'reversid': {
        'root': 'source/reversid', 'suffixes': ['.d'], 'free': [], 'prefix': r'\breversid\.',
        'layers': {'domain': 'domain', 'usecase': 'usecase', 'adapter': 'adapter', 'infrastructure': 'outer'}},
    'reversizig': {
        'root': 'src', 'suffixes': ['.zig'], 'free': ['main.zig', 'root.zig'],
        'layers': {'domain': 'domain', 'domain.zig': 'domain', 'usecase': 'usecase', 'adapter': 'adapter',
                   'infrastructure': 'outer', 'web.zig': 'outer'}},
    'reversirust': {
        'root': 'src', 'suffixes': ['.rs'], 'free': ['main.rs', 'lib.rs'],
        'prefix': r'\b(?:crate|reversirust|super::super)::',
        'layers': {'domain': 'domain', 'usecase': 'usecase', 'adapter': 'adapter', 'infrastructure': 'outer'}},
    'reversielixir': {
        'root': 'lib/reversi_elixir', 'suffixes': ['.ex'], 'free': ['application.ex'], 'prefix': r'\bReversiElixir\.',
        'controller': ['adapter/controller.ex'],
        'layers': {'domain': 'domain', 'usecase': 'usecase', 'adapter': 'adapter', 'web': 'outer'}},
    'reversicobol': {
        'root': 'src', 'suffixes': ['.cob'], 'free': ['main.cob'],
        # The rules report events to these names. The adapter has the programs.
        'ports': r'emit-[a-z-]+', 'controller': ['adapter/controller.cob'],
        'layers': {'domain': 'domain', 'usecase': 'usecase', 'adapter': 'adapter', 'web': 'outer'}},
}

FORM = ('reversiform', 'ReversiForm/Model')
FORM4 = ('reversi4colorform', 'Reversi4colorForm/Model')
ALL_FORMS = ['HslColor.cs', 'ReversiAnz.cs', 'ReversiCursor.cs', 'ReversiHistory.cs', 'ReversiPoint.cs',
             'ReversiRecord.cs', 'ReversiSave.cs']
JAVA = 'jp/gr/java_conf/yuta_yoshinaga/reversi/'
# repository: [(source repository, its folder, the folder here, files or None for the whole folder)]
COPIES = {
    'reversispring': [('reversijava', f'src/{JAVA}{part}', f'src/main/java/{JAVA}{part}', None)
                      for part in ('model', 'usecase', 'adapter')],
    'reversiwpf': [(*FORM, 'ReversiWpf/Model', [*ALL_FORMS, 'MyReversi.cs', 'ReversiSearch.cs'])],
    'reversi4colorform': [(*FORM, FORM4[1], [*ALL_FORMS, 'ReversiTheme.cs'])],
    'reversi4colorwpf': [
        (*FORM, 'Reversi4ColorWpf/Model', [*ALL_FORMS, 'ReversiTheme.cs']),
        (*FORM4, 'Reversi4ColorWpf/Model', ['MyReversi.cs', 'ReversiConst.cs', 'ReversiSearch.cs', 'ReversiSetting.cs'])],
}


class CannotCheck(Exception):
    pass


def code(path):
    """Return the text without the lines that are only a comment."""
    mark = COMMENT.get(path.suffix, '//')
    lines = path.read_text(encoding='utf-8').splitlines()
    return '\n'.join('' if line.lstrip().startswith(mark) else line for line in lines)


def layer(name, rules):
    """Return the role of a file below the root, or None."""
    return rules['layers'].get(name.split('/')[0])


def named(text, prefix):
    """Yield what follows a prefix: prefix::name, or every first name in prefix::{a::b, c}."""
    for match in re.finditer(prefix, text):
        rest = text[match.end():]
        if not rest.startswith('{'):
            word = re.match(r'\w+', rest)
            if word:
                yield word[0]
            continue
        depth, start = 0, True
        for part in re.finditer(r'[{},]|\w+', rest):
            if part[0] == '{':
                depth += 1
            elif part[0] == '}':
                depth -= 1
                if depth == 0:
                    break
            elif part[0] == ',':
                start = start or depth == 1
            elif depth == 1 and start:
                yield part[0]
                start = False


def uses(path, name, rules, programs):
    """Yield (what, role) for everything of this repository that a file uses."""
    text = code(path)
    here = posixpath.dirname(name)
    if path.suffix == '.cob':
        for target in re.findall(r'''\bcall\s+["']([^"']+)["']''', text, flags=re.I):
            target = target.lower()
            if target in programs and not re.fullmatch(rules['ports'], target):
                yield target, programs[target]
        for target in re.findall(r'''\bcall\s+([^"'\s]+)''', text, flags=re.I):
            yield f'call {target} (the name must be written out)', 'unknown'
    elif 'prefix' in rules:
        for target in named(text, rules['prefix']):
            role = rules['layers'].get(target.lower())
            if role:
                yield target, role
    else:
        pattern = r'@import\("([^"]+\.zig)"\)' if path.suffix == '.zig' else r'#\s*include\s*"([^"]+)"'
        for target in re.findall(pattern, text):
            beside = posixpath.normpath(posixpath.join(here, target))
            root = path.parents[name.count('/')]
            found = beside if (root / beside).is_file() else posixpath.normpath(target)
            yield target, layer(found, rules) or 'unknown'


def check_layers(root, rules):
    top = root / rules['root']
    files = {p.relative_to(top).as_posix(): p for p in sorted(top.rglob('*')) if p.suffix in rules['suffixes']}
    found, seen, controller = [], set(), set(rules.get('controller', []))
    programs = {}
    for name, path in files.items():
        if path.suffix == '.cob':
            for program in re.findall(r'^\s*program-id\.\s*([\w-]+)', code(path), flags=re.M | re.I):
                programs[program.lower()] = layer(name, rules) or 'outer'
    for name in sorted(controller - set(files)):
        found.append(f'{name}: no such file')
    for name, path in files.items():
        if name in rules['free']:
            continue
        role = layer(name, rules)
        if role is None:
            found.append(f'{name}: belongs to no role of docs/design.md')
            continue
        seen.add(role)
        for target, other in uses(path, name, rules, programs):
            seen.add((role, other))
            if other == 'unknown':
                found.append(f'{name}: cannot tell the role of {target}')
            elif RANK[other] > RANK[role]:
                found.append(f'{name}: {role} must not use {other} ({target})')
            elif name in controller and other == 'domain':
                found.append(f'{name}: must leave this to the use cases ({target})')
        outside = JSON_OR_HTTP.get(path.suffix)
        if outside and role in ('base', 'domain', 'usecase'):
            for hit in sorted(set(re.findall(outside, code(path)))):
                found.append(f'{name}: {role} must not know JSON or HTTP ({hit})')
    # Without these the check would pass because it understood nothing.
    for role in sorted(set(rules['layers'].values())):
        if role not in seen:
            found.append(f'no source file has the role {role}')
    for pair in (('usecase', 'domain'), ('adapter', 'usecase'), ('outer', 'adapter')):
        if pair not in seen:
            found.append(f'{pair[0]} does not use {pair[1]}')
    return found


def normal(data, suffix):
    """Return what must be equal in the source and the copy."""
    text = data.decode('utf-8-sig').replace('\r\n', '\n')
    return re.sub(r'^namespace +[\w.]+', 'namespace X', text, flags=re.M) if suffix == '.cs' else text


def copied(source, target, names):
    """Yield (name, file in the source, file here)."""
    if names is None:
        for folder in (source, target):
            inside = next((p for p in folder.glob('*') if p.is_dir()), None)
            if inside:
                raise CannotCheck(f'{inside.name}/ in a copied folder is not compared')
        names = sorted({p.name for folder in (source, target) for p in folder.glob('*') if p.is_file()})
    for name in names:
        yield name, source / name, target / name


def check_copies(root, copies, sources):
    found = []
    for repo, there, here, names in copies:
        source = sources[repo] / there
        if not source.is_dir():
            raise CannotCheck(f'{repo} has no folder {there}')
        for name, original, copy in copied(source, root / here, names):
            if not original.is_file():
                found.append(f'{here}/{name}: {repo} has no such file')
            elif not copy.is_file():
                found.append(f'{here}/{name}: missing, it is in {repo}')
            elif normal(original.read_bytes(), copy.suffix) != normal(copy.read_bytes(), copy.suffix):
                found.append(f'{here}/{name}: differs from {repo}. Change it there, then run check_design.py sync')
    return found


def sync(root, copies, sources):
    """Copy the files that differ. Keep the namespace of this repository."""
    for repo, there, here, names in copies:
        for name, original, copy in copied(sources[repo] / there, root / here, names):
            if not original.is_file():
                raise CannotCheck(f'{repo} has no {there}/{name}. Decide by hand what to do with {here}/{name}')
            if copy.is_file() and normal(original.read_bytes(), copy.suffix) == normal(copy.read_bytes(), copy.suffix):
                continue
            data = original.read_bytes()
            if copy.suffix == '.cs':
                space = here.split('/')[0].encode()
                if copy.is_file():
                    space = re.search(rb'^namespace +([\w.]+)', copy.read_bytes(), flags=re.M)[1]
                data = re.sub(rb'^namespace +[\w.]+', b'namespace ' + space, data, flags=re.M)
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(data)
            print('copied', f'{here}/{name}')


def fetch(repo, folder):
    """Get the develop branch. GitHub sometimes drops the connection, so try again."""
    target = Path(folder) / repo
    for attempt in range(3):
        try:
            result = subprocess.run(
                ['git', 'clone', '-q', '--depth', '1', '-b', 'develop', f'https://github.com/{OWNER}/{repo}', str(target)],
                capture_output=True, text=True, timeout=60)
            if result.returncode == 0:
                return target
            error = result.stderr.strip()
        except subprocess.TimeoutExpired:
            error = 'no answer in 60 seconds'
        subprocess.run(['rm', '-rf', str(target)], check=True)
        time.sleep(2 * attempt)
    raise CannotCheck(f'{repo}: {error}')


def run(command, repo, root, source=None):
    if not root.is_dir():
        raise CannotCheck(f'no such folder: {root}')
    copies = COPIES.get(repo, [])
    if repo not in LAYERS and not copies:
        raise CannotCheck(f'{repo}: no rules for this repository')
    with tempfile.TemporaryDirectory() as folder:
        sources = {}
        for name in sorted({copy[0] for copy in copies}):
            local = source and next((s for s in source if s.resolve().name == name), None)
            sources[name] = local or fetch(name, folder)
        if command == 'sync':
            sync(root, copies, sources)
        found = check_layers(root, LAYERS[repo]) if repo in LAYERS else []
        return found + check_copies(root, copies, sources)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['check', 'sync'])
    parser.add_argument('repository')
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--source', type=Path, action='append', help='a local checkout of a source repository')
    args = parser.parse_args(argv)
    try:
        found = run(args.command, args.repository, args.root, args.source)
    except (CannotCheck, OSError) as error:
        print(f'cannot check: {error}', file=sys.stderr)
        return 2
    for line in found:
        print(line)
    if not found:
        print(f'{args.repository}: ok')
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
