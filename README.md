# repo-standards

設定の期待値、共有フック、Renovate の共通設定の配布元です。複数の GitHub リポジトリの設定を `settings/expected.json` の期待値と比較し、必要に応じて揃えます。

共有フックは [docs/shared-hooks.md](docs/shared-hooks.md) を参照してください。Renovate の共通設定は `"extends": ["github>yuta-yoshinaga/repo-standards"]` で使います。`main` に入った変更は、各リポジトリに PR を出さなくても次の Renovate の実行からすべてのリポジトリに反映されます（フックは SHA 固定なので、取り込むまで変わりません）。共通設定に入れるのは全リポジトリで同じ値だけにし、グループ分けなどは各リポジトリに書きます。

GitHub Actions でブラウザ試験の準備をする部品は [.github/actions/playwright](.github/actions/playwright/action.yml) にあります。ブラウザに必要な OS の部品をキャッシュし、配布元が遅いときは別の配布元に切り替えます。各リポジトリは SHA 固定で使うので、変えたら各リポジトリの SHA も上げます。

リバーシの README のひな形と確認の手順は [docs/readme.md](docs/readme.md) にあります。

リバーシの設計の基準 (役割の分け方と依存の向き) は [docs/design.md](docs/design.md) にあります。確認は `scripts/check_design.py` と [.github/actions/design](.github/actions/design/action.yml) で行います。この部品も SHA 固定です。

## 使い方

Python 3.12 と `gh` が必要です。`gh` で GitHub に認証した後、次のように実行します。

```sh
python3 -I scripts/repo_settings.py check
python3 -I scripts/repo_settings.py check reversigo reversiruby
python3 -I scripts/repo_settings.py apply --only allow_squash_merge reversigo
python3 -I scripts/repo_settings.py apply --yes --only allow_squash_merge reversigo
```

`apply` は `--yes` を付けるまで表示だけで、設定を変更しません。`--only` で対象設定を絞れます。ブランチの保護で自動で変えるのは、従来のブランチ保護があるリポジトリで PR を必須にすることだけです。必須チェックなどは「手で変える」と表示します。

`check` の終了コードは `0` が差なし、`1` が差あり、`2` が取得の失敗か設定ファイルの誤りです。`apply` は `0` が表示だけか、すべて反映、`1` が手で変える項目の残り、`2` が取得・変更の失敗か未反映です。取得に失敗した項目は一致として扱いません。

## 期待値

`expected.json` は `owner`、比較対象の `repositories`、全リポジトリに使う全設定名を含む `defaults`、個別の `exceptions` で構成します。設定名は実装が認識する名前を使い、値は Boolean または文字列です。例外部分は次の形です。

```json
{
  "owner": "example",
  "repositories": ["sample"],
  "defaults": { "allow_squash_merge": true },
  "exceptions": {
    "sample": {
      "allow_squash_merge": {
        "value": false,
        "reason": "このリポジトリ固有の理由"
      }
    }
  }
}
```

例外は `repositories` に含まれる名前にだけ追加できます。`reason` は空にできず、既定値と同じ例外は不要なためエラーになります。
