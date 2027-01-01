# リポジトリ設定チェック

複数の GitHub リポジトリの設定を `settings/expected.json` の期待値と比較します。読み取り専用で、設定を変更しません。現在あるコマンドは `check` だけです。

## 使い方

Python 3.12 と `gh` が必要です。`gh` で GitHub に認証した後、次のように実行します。

```sh
python3 -I scripts/repo_settings.py check
python3 -I scripts/repo_settings.py check reversigo reversiruby
```

終了コードは `0` が差なし、`1` が設定差あり、`2` が取得失敗または設定ファイルの誤りです。取得に失敗した項目は一致として扱いません。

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
