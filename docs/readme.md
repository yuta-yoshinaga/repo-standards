# リバーシの README のひな形

`CONTRIBUTING.md` のひな形は [contributing.md](contributing.md) にあります。

リバーシの各リポジトリの README は、この形に揃えます。言語を増やすときは、ここから写して `<...>` を埋めてください。

確認には Python 3.12 と `curl` を使います。

```sh
python3 -I scripts/check_readme.py                                 # 全リポジトリの develop
python3 -I scripts/check_readme.py --file README.md reversihaskell  # コミット前の手元のファイル
```

`--file` では、同じ場所の `CONTRIBUTING.md` も確認します。

リポジトリを増やしたら、`scripts/check_readme.py` の `KINDS` と `settings/expected.json` に名前を足します。ほかの README に新しい版へのリンクがなければ、確認が失敗します。[プロフィールページ](https://github.com/yuta-yoshinaga/yuta-yoshinaga)の `generate.py` の `VERSIONS` にも足し、`python3 -I generate.py` を実行します。

## 見出しの順番

| 種類 | 見出し |
|---|---|
| サーバー版 | できること → ルール → 動かし方 → 仕組み → ほかの版 → 開発 → コントリビューション → ライセンス |
| Electron 版 | できること → ルール → アプリの入れ方 → 動かし方 → 仕組み → ほかの版 → 開発 → コントリビューション → ライセンス |
| WPF 版、Windows Forms 版 | できること → ルール → アプリの入れ方 → 仕組み → ほかの版 → 開発 → コントリビューション → ライセンス |

- 「ルール」は 4 色の版だけに書きます
- `###` の小見出しは自由です。Go 版との違いは「仕組み」の中に書きます
- 「コントリビューション」の節は、どのリポジトリでも同じ文にします
- `electron_reversi` の `Privacy policy` は、署名を申し込んだ SignPath Foundation の条件なので、名前を変えません。`electron_reversi4color` は「データの保存と通信」も置けます

## サーバー版

`遊んでみる` の URL は、リポジトリ名を小文字にしたものです。

````markdown
# <名前>

[![CI](https://github.com/yuta-yoshinaga/<repo>/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/yuta-yoshinaga/<repo>/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/yuta-yoshinaga/<repo>)](https://github.com/yuta-yoshinaga/<repo>/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

ブラウザで遊べるリバーシです。ルールの判定と CPU の思考は、<言語> で書いたサーバーが行います。

**[遊んでみる](https://<repo>.onrender.com/)**（しばらくアクセスがないとサーバーが止まるため、最初の表示に時間がかかることがあります）

<img src="docs/images/board.png" alt="対局中の画面" width="480">

## できること

- <機能>

## 動かし方

<手元で動かす手順>

## 仕組み

<対局の流れ>

| 場所 | 役割 |
|---|---|
| `<場所>` | <役割> |

<クラス、コードなど>の説明は [API ドキュメント](https://yuta-yoshinaga.github.io/<repo>/) で読めます。`develop` にマージするたびに更新されます。

## ほかの版

<ほかのリポジトリすべてへのリンク>

## 開発

| コマンド | 内容 |
|---|---|
| `<コマンド>` | <内容> |

ほかのコマンドと開発の決まりは [CLAUDE.md](CLAUDE.md) にあります。変更は `develop` 向けの Pull Request で送ってください。

`master` にマージすると[本番環境](https://<repo>.onrender.com/)に反映され、[Release](https://github.com/yuta-yoshinaga/<repo>/releases) も作られます。

## コントリビューション

コントリビューション歓迎です！手順は [CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。

1. Fork する
2. `develop` からブランチを作る (`git switch -c feat/amazing-feature`)
3. コミットする (`git commit -m 'feat: add amazing feature'`)
4. push する (`git push origin feat/amazing-feature`)
5. `develop` へ Pull Request を送る

## ライセンス

[MIT](LICENSE)
````

API ドキュメントへのリンクは「仕組み」のこの 1 文だけにします。ほかに書けるのは、「開発」のブランチの表の `develop` の行だけです。`reversicobol` は、COBOL に合う標準の道具がないので API ドキュメントを作りません。この 1 文も書きません。

## アプリ版で違うところ

- 「遊んでみる」の行は、WPF 版と Windows Forms 版では `**[アプリをダウンロード](https://github.com/yuta-yoshinaga/<repo>/releases/latest)**` で始めます。Electron 版は GitHub Pages で遊べるので、そこへのリンクも並べます
- Electron 版の GitHub Pages はゲーム本体で、API ドキュメントはありません
- 画像は `.github/images/board.png` にも置けます
- 「開発」の最後の文は「`master` にマージすると、アプリを添付した [Release](https://github.com/yuta-yoshinaga/<repo>/releases) が作られます。」とします

WPF 版と Windows Forms 版の「仕組み」と「開発」は、次の形にします。`<App>` はアプリのフォルダ名です。Windows Forms 版の画面は `FormMain.cs` と `SettingForm.cs` です。

````markdown
## 仕組み

| 場所 | 役割 |
|---|---|
| `<App>/Model/` | ルール、CPU、設定、戦績、更新の確認。画面には依存しない |
| `<App>/MainWindow.xaml` | 対局の画面 |
| `<App>/SettingWindow.xaml` | 設定の画面 |
| `<App>.Tests/` | `Model/` の試験 |
| `tools/<試験のフォルダ>/` | Windows で本物のアプリを操作する試験 |
| `installer/` | インストーラーの設定 |

クラスの説明は [API ドキュメント](https://yuta-yoshinaga.github.io/<repo>/) で読めます。`develop` にマージするたびに更新されます。

## 開発

```sh
git clone https://github.com/yuta-yoshinaga/<repo>.git
cd <repo>
```

Docker または .NET SDK 10 が必要です。

| コマンド | 内容 |
|---|---|
| `bash scripts/lint.sh` | アプリと試験のビルド。警告があれば失敗 |
| `bash scripts/test.sh` | `Model/` の試験 |

ほかのコマンドと開発の決まりは [CLAUDE.md](CLAUDE.md) にあります。変更は `develop` 向けの Pull Request で送ってください。

`master` にマージすると、アプリを添付した [Release](https://github.com/yuta-yoshinaga/<repo>/releases) が作られます。
````
