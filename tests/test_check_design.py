import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))
from scripts import check_design as cd
from scripts.check_readme import KIND

# A small checkout of each repository that keeps the rules.
GOOD = {
    'reversic': {
        'src/main.c': '#include "web/app.h"\n', 'src/base/text.h': '', 'src/domain/game.h': '#include "base/text.h"\n',
        'src/domain/game.c': '#include "game.h"\n', 'src/usecase/interactor.c': '#include "domain/game.h"\n',
        'src/usecase/interactor.h': '', 'src/adapter/controller.h': '#include "usecase/interactor.h"\n',
        'src/web/app.h': '#include "adapter/controller.h"\n'},
    'reversicplusplus': {
        'src/main.cpp': '', 'src/web.hpp': '#include "infrastructure/web/app.hpp"\n', 'src/domain/game.hpp': '',
        'src/usecase/interactor.hpp': '#include "../domain/game.hpp"\n',
        'src/adapter/controller.hpp': '#include "usecase/interactor.hpp"\n',
        'src/infrastructure/web/app.hpp': '#include "adapter/controller.hpp"\n'},
    'reversid': {
        'source/reversid/domain/game.d': 'module reversid.domain.game;\nimport reversid.domain.board : Board;\n',
        'source/reversid/usecase/interactor.d': 'import reversid.domain;\n',
        'source/reversid/adapter/controller.d': 'import reversid.usecase.interactor : Interactor;\n',
        'source/reversid/infrastructure/web/app.d': 'import reversid.adapter.controller;\n'},
    'reversizig': {
        'src/main.zig': '', 'src/root.zig': '', 'src/domain.zig': 'pub const Game = @import("domain/game.zig").Game;\n',
        'src/domain/game.zig': 'const std = @import("std");\n',
        'src/usecase/interactor.zig': 'const Game = @import("../domain/game.zig").Game;\n',
        'src/adapter/controller.zig': 'const I = @import("../usecase/interactor.zig");\n',
        'src/web.zig': 'pub const App = @import("infrastructure/web/app.zig").App;\n',
        'src/infrastructure/web/app.zig': 'const c = @import("../../adapter/controller.zig");\n'},
    'reversirust': {
        'src/main.rs': '', 'src/lib.rs': '', 'src/domain/game.rs': 'use super::{Board, Color};\n',
        'src/usecase/mod.rs': 'use crate::domain::{Game, Setting};\n',
        'src/adapter/controller.rs': 'use crate::{domain::Game, usecase::Interactor};\nuse serde::Deserialize;\n',
        'src/infrastructure/web/router.rs': 'use crate::adapter::controller;\n'},
    'reversielixir': {
        'lib/reversi_elixir/application.ex': '',
        'lib/reversi_elixir/domain/game.ex': 'alias ReversiElixir.Domain.{Board, Cpu}\n',
        'lib/reversi_elixir/usecase/interactor.ex': 'alias ReversiElixir.Domain.Game\n',
        'lib/reversi_elixir/adapter/controller.ex': 'alias ReversiElixir.UseCase.Interactor\n',
        'lib/reversi_elixir/web/router.ex': 'alias ReversiElixir.Adapter.Controller\n'},
    'reversicobol': {
        'src/main.cob': '', 'src/domain/game.cob': 'program-id. game-play.\n    call "emit-begin" using reply\n',
        'src/usecase/interactor.cob': 'program-id. interactor-play.\n    call "game-play" using game\n',
        'src/adapter/events.cob': 'program-id. emit-begin.\n',
        'src/adapter/controller.cob': 'program-id. controller.\n    call "interactor-play" using game\n',
        'src/web/app.cob': 'program-id. app.\n    call "controller" using game\n'},
}
# One line that breaks the direction: repository, file, line, what the message must say.
REVERSE = [
    ('reversic', 'src/domain/game.c', '#include "adapter/controller.h"', 'domain must not use adapter'),
    ('reversic', 'src/base/text.h', '#include "domain/game.h"', 'base must not use domain'),
    ('reversic', 'src/domain/game.c', '#include <sys/socket.h>', 'must not know JSON or HTTP'),
    ('reversic', 'src/domain/game.c', '#include "gone.h"', 'cannot tell the role'),
    ('reversicplusplus', 'src/adapter/controller.hpp', '#include "../infrastructure/web/app.hpp"', 'adapter must not use outer'),
    ('reversicplusplus', 'src/domain/game.hpp', '#include "web.hpp"', 'domain must not use outer'),
    ('reversid', 'source/reversid/domain/game.d', 'public import std.stdio, reversid.usecase.interactor;', 'domain must not use usecase'),
    ('reversid', 'source/reversid/usecase/interactor.d', 'import std.json;', 'must not know JSON or HTTP'),
    ('reversizig', 'src/domain/game.zig', 'const w = @import("../web.zig");', 'domain must not use outer'),
    ('reversizig', 'src/usecase/interactor.zig', 'const c = @import("../adapter/controller.zig");', 'usecase must not use adapter'),
    ('reversirust', 'src/domain/game.rs', 'fn f() { crate::adapter::controller::execute() }', 'domain must not use adapter'),
    ('reversirust', 'src/domain/game.rs', 'use crate::{\n    domain::{Board, Color},\n    usecase::Interactor,\n};', 'domain must not use usecase'),
    ('reversirust', 'src/domain/game.rs', 'use super::super::adapter::controller;', 'domain must not use adapter'),
    ('reversirust', 'src/domain/game.rs', '#[derive(serde::Deserialize)]', 'must not know JSON or HTTP'),
    ('reversielixir', 'lib/reversi_elixir/domain/game.ex', 'alias ReversiElixir.{Domain.Board, Web.Router}', 'domain must not use outer'),
    ('reversielixir', 'lib/reversi_elixir/domain/game.ex', 'JSON.decode(text)', 'must not know JSON or HTTP'),
    ('reversielixir', 'lib/reversi_elixir/adapter/controller.ex', 'alias ReversiElixir.Domain.Game', 'leave this to the use cases'),
    ('reversicobol', 'src/domain/game.cob', "    CALL 'controller' using game", 'domain must not use adapter'),
    ('reversicobol', 'src/domain/game.cob', '    call program-name using game', 'must be written out'),
    ('reversicobol', 'src/adapter/controller.cob', '    call "game-play" using game', 'leave this to the use cases'),
]


def write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())


class LayerTests(unittest.TestCase):
    def check(self, repo, files):
        with tempfile.TemporaryDirectory() as folder:
            write(Path(folder), files)
            return cd.check_layers(Path(folder), cd.LAYERS[repo])

    def test_every_repository_with_rules_has_a_good_example(self):
        self.assertEqual(set(GOOD), set(cd.LAYERS))
        for repo, files in GOOD.items():
            with self.subTest(repo):
                self.assertEqual(self.check(repo, files), [])

    def test_one_wrong_line_is_found(self):
        for repo, name, line, message in REVERSE:
            with self.subTest(repo=repo, line=line):
                found = self.check(repo, {**GOOD[repo], name: GOOD[repo][name] + line + '\n'})
                self.assertEqual(len(found), 1, found)
                self.assertIn(message, found[0])

    def test_a_comment_is_not_a_dependency(self):
        for repo, name, line, _ in REVERSE:
            with self.subTest(repo=repo, line=line):
                mark = cd.COMMENT.get(Path(name).suffix, '//')
                comment = ''.join(f'{mark} {part}\n' for part in line.splitlines())
                self.assertEqual(self.check(repo, {**GOOD[repo], name: GOOD[repo][name] + comment}), [])

    def test_a_folder_without_a_role_is_found(self):
        found = self.check('reversirust', {**GOOD['reversirust'], 'src/helpers/x.rs': ''})
        self.assertEqual(found, ['helpers/x.rs: belongs to no role of docs/design.md'])

    def test_sources_that_are_not_understood_do_not_pass(self):
        for repo in cd.LAYERS:
            with self.subTest(repo):
                found = self.check(repo, {name: '' for name in GOOD[repo]})
                self.assertIn('adapter does not use usecase', found)
                self.assertTrue(self.check(repo, {}))


class CopyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        self.sources = {'a': self.top / 'a'}
        self.root = self.top / 'b'

    def files(self, there, here, suffix='.cs', names=None):
        write(self.sources['a'], {f'A/Model/{n}{suffix}': t for n, t in there.items()})
        write(self.root, {f'B/Model/{n}{suffix}': t for n, t in here.items()})
        return [('a', 'A/Model', 'B/Model', names)]

    def test_namespace_bom_and_line_endings_may_differ(self):
        copies = self.files({'X': 'namespace A.Model\n{ }\n'}, {'X': '\ufeffnamespace B\r\n{ }\r\n'}, names=['X.cs'])
        self.assertEqual(cd.check_copies(self.root, copies, self.sources), [])

    def test_a_changed_copy_is_found_and_sync_repairs_it(self):
        copies = self.files({'X': 'namespace A\n{ 1 }\n', 'Y': 'namespace A\n'},
                            {'X': 'namespace B\n{ 2 }\n', 'Y': 'namespace B\n'}, names=['X.cs', 'Y.cs'])
        found = cd.check_copies(self.root, copies, self.sources)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith('B/Model/X.cs: differs from a.'), found)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            cd.sync(self.root, copies, self.sources)
        self.assertEqual(out.getvalue(), 'copied B/Model/X.cs\n')
        self.assertEqual((self.root / 'B/Model/X.cs').read_text(), 'namespace B\n{ 1 }\n')
        self.assertEqual(cd.check_copies(self.root, copies, self.sources), [])

    def test_the_package_of_java_must_be_equal(self):
        copies = self.files({'X': 'package a;\n'}, {'X': 'package b;\n'}, '.java')
        self.assertEqual(len(cd.check_copies(self.root, copies, self.sources)), 1)

    def test_a_whole_folder_finds_missing_and_extra_files(self):
        copies = self.files({'X': '', 'New': ''}, {'X': '', 'Own': ''}, '.java')
        self.assertEqual(cd.check_copies(self.root, copies, self.sources),
                         ['B/Model/New.java: missing, it is in a', 'B/Model/Own.java: a has no such file'])
        with self.assertRaises(cd.CannotCheck):  # sync never removes a file
            cd.sync(self.root, copies, self.sources)
        self.assertTrue((self.root / 'B/Model/Own.java').is_file())

    def test_sync_makes_a_new_folder(self):
        write(self.sources['a'], {'A/Model/X.java': 'package a;\n'})
        self.root.mkdir()
        with contextlib.redirect_stdout(io.StringIO()):
            cd.sync(self.root, [('a', 'A/Model', 'B/Model', None)], self.sources)
        self.assertEqual((self.root / 'B/Model/X.java').read_text(), 'package a;\n')

    def test_a_folder_in_a_copied_folder_is_not_ignored(self):
        copies = self.files({'X': ''}, {'X': ''}, '.java')
        write(self.sources['a'], {'A/Model/inside/Y.java': ''})
        with self.assertRaises(cd.CannotCheck):
            cd.check_copies(self.root, copies, self.sources)

    def test_a_source_without_the_folder_cannot_be_checked(self):
        with self.assertRaises(cd.CannotCheck):
            cd.check_copies(self.root, [('a', 'Gone', 'B/Model', None)], self.sources)


class MainTests(unittest.TestCase):
    def main(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return cd.main(list(args))

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder:
            write(Path(folder), GOOD['reversic'])
            self.assertEqual(self.main('check', 'reversic', '--root', folder), 0)
            write(Path(folder), {'src/domain/game.c': '#include "web/app.h"\n'})
            self.assertEqual(self.main('check', 'reversic', '--root', folder), 1)
            self.assertEqual(self.main('check', 'unknown', '--root', folder), 2)
            self.assertEqual(self.main('check', 'reversic', '--root', folder + '/gone'), 2)

    def test_a_source_that_cannot_be_fetched_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(cd, 'fetch', side_effect=cd.CannotCheck('no answer')):
            self.assertEqual(self.main('check', 'reversispring', '--root', folder), 2)

    def test_names_are_repositories(self):
        names = set(cd.LAYERS) | set(cd.COPIES) | {copy[0] for copies in cd.COPIES.values() for copy in copies}
        self.assertEqual(names - set(KIND), set())


if __name__ == '__main__':
    unittest.main()
