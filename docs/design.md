# リバーシの設計の基準

リバーシの各リポジトリで揃えるのは、**役割の分け方**と**依存の向き**です。ファイル名、関数名、フォルダの置き方は、その言語とフレームワークの流儀に合わせます。

動きの基準は [reversigo](https://github.com/yuta-yoshinaga/reversigo) の対局の記録と[画面とサーバーの約束](https://github.com/yuta-yoshinaga/reversigo/blob/develop/docs/page-server-contract.md)、ルールの部分の分け方の手本は [reversikotlin](https://github.com/yuta-yoshinaga/reversikotlin) です。

## 役割

| 役割 | すること | 知ってはいけないこと |
|---|---|---|
| ルール (`domain`) | 盤、対局の進行、CPU、設定の値の検査。起きたことを「出来事」として残す | JSON、HTTP、Cookie、画面の部品、ほかの 3 つの役割 |
| 対局の操作 (`usecase`) | 開始、再開、やり直し、着手、待った、再描画を 1 つずつ受け、出来事を出力の窓口に渡す | JSON、HTTP、窓口の中身 |
| 変換 (`adapter`) | フォームと設定の JSON を読んで操作を呼ぶ。出来事を応答の JSON にする | 待ち受け、セッション、Cookie、ファイル |
| 外側 (`web` か `infrastructure`) | 待ち受け、セッション、Cookie、`public/` の配信、乱数 | なし |

依存の向きは、外側 → 変換 → 対局の操作 → ルールです。内側を飛び越えて使うのはかまいません (例: セッションが対局を持つ)。逆向きは禁止です。起動する所 (`main`) は、どれを使ってもかまいません。

メモリや文字列の補助のように、リバーシと関係のない部品は `base` に置き、どこから使ってもかまいません。

## ルールの部品

| 部品 | すること |
|---|---|
| `Board` | 石、置ける場所、裏返し、石の数 |
| `Game` | 手番、パス、終局、待った、棋譜からの復元 |
| `Cpu` | 強さごとの手の選び方 |
| `Search` | 先読み |
| `Setting` | 設定の値と検査。JSON は読まず、画面の JSON の項目名も持たない (serde などの注釈も付けない) |
| `Event` | 起きたことの種類。表示の順番どおりに並べる |
| `Picker` | 乱数の窓口。試験では決まった数列に替える |

小さな部品は、隣の部品と同じファイルでかまいません。4 色版も同じ分け方にします。

## 種類ごとの当てはめ方

| 種類 | 当てはめ方 |
|---|---|
| 言語だけで作ったサーバー版 | 4 つの役割をフォルダかモジュールで分ける |
| Rails、Django、Spring、ASP.NET などを使う版 | フォルダはフレームワークの決まりに従う。コントローラーは変換と外側を兼ねてよいが、ルールと対局の操作は別のクラスにする |
| WPF 版、Windows Forms 版 | ルールを `Model` に置き、画面の部品 (`System.Windows.Controls`、`System.Windows.Forms` など) を使わない。色の値 `System.Drawing.Color` は使ってよい。対局の操作と変換は画面のクラスから分けられる所だけでよい |
| Electron 版 | `electron_reversi` は reversinodejs から作るので、そちらに従う。`electron_reversi4color` は 1 ファイルのまま、中をルールと窓口に分ける |

COBOL のように関数を値として渡せない言語では、窓口を「名前の決まったプログラムを呼ぶ」形にしてかまいません。呼ぶ側は JSON を知らず、変換の側がその名前のプログラムを用意します。

## 同じコードを持つ版

言語が同じ版では、片方を元にして、もう片方へ写します。写した側では直しません。写しが元とずれたら CI を失敗させます。

| 元 | 写す先 | 対象 |
|---|---|---|
| reversijava | reversispring | `model` の全ファイル |
| reversiform | reversiwpf、reversi4colorform、reversi4colorwpf | `HslColor`、`ReversiAnz`、`ReversiCursor`、`ReversiHistory`、`ReversiPoint`、`ReversiRecord`、`ReversiSave` |
| reversiform | reversiwpf | `MyReversi`、`ReversiSearch` |
| reversiform | reversi4colorform、reversi4colorwpf | `ReversiTheme` |
| reversi4colorform | reversi4colorwpf | `MyReversi`、`ReversiConst`、`ReversiSearch`、`ReversiSetting` |
| reversigo | 画面を共有する版 | `public/` (今の `shared-page` の仕組みのまま) |

C# のファイルは、名前空間の行だけが違ってかまいません。

## 守られているかの確認

`scripts/check_design.py` が、依存の向きと、写したコードのずれを調べます。対象のリポジトリは、CI で [.github/actions/design](../.github/actions/design/action.yml) を SHA 固定で使います。手元では次のように実行します。

```sh
python3 -I scripts/check_design.py check reversirust --root ../reversirust
python3 -I scripts/check_design.py sync reversispring --root ../reversispring   # 元の develop からもう一度写す
```

元のリポジトリの `develop` と比べるので、元だけを変えると、写した側の CI が失敗します。元をマージしたら、すぐに `sync` して写した側にも Pull Request を出してください。

- コマンドの振り分けは、必ず対局の操作を通します。変換がルールを直接呼ぶと、依存の向きの確認では見つかりません。
- 依存の向きは、各リポジトリの CI で確かめます。Swift や Haskell のように、ビルドの設定で逆向きの依存がコンパイルできないなら、それで十分です。できない言語では試験を足します。
- 設計を変えるときは、先に対局の記録の試験を用意し、変更の前後で応答が同じことを確かめます。**記録を新しい実装に合わせて作り直しません。**
- 設計の変更と、動きの変更は、別の Pull Request にします。

## いまの状態

2027-01-02 に調べた結果です。揃えたら、この表も直します。

| リポジトリ | 役割の分け方 | 依存の向きの確認 | 残っていること |
|---|---|---|---|
| reversikotlin | 基準どおり | 試験 | なし |
| reversiswift、reversihaskell | 基準どおり | ビルド | なし |
| reversiobjectivec | 基準どおり | ビルド (見えるヘッダーを層ごとに限る) | なし |
| reversic、reversicplusplus、reversid、reversizig | 基準どおり | なし | 確認を足す |
| reversirust | `Setting` と `Color` に serde の注釈がある | なし | JSON の読み取りを変換へ移し、確認を足す |
| reversielixir | 対局の操作がない。`Setting` が JSON を読む | なし | 対局の操作を作り、読み取りを変換へ移し、確認を足す |
| reversicobol | 対局の操作がない。設定の検査が変換にある | なし | 対局の操作を作り、検査をルールへ移し、確認を足す |
| reversigo | 役割は基準どおり。ルールの部品は前の形 | 試験 | ルールの部品を分ける |
| reversiphp、reversi4colorphp | 役割は分かれている。ルールの部品は前の形 | 試験 | ルールの部品を分ける |
| reversijava、reversispring、reversi4colorjava、reversinodejs、ReversiPython、reversiruby、ReversiAspDotNetCore | ルール、進行、応答の組み立てが混ざっている | なし | 対局の記録の試験を確かめ、なければ足してから分ける |
| reversiwpf、reversiform、reversi4colorwpf、reversi4colorform | 大きなクラスが残っている | なし | 写しの確認を足す。分けるのは、対局の記録の試験を足してから |
| electron_reversi | reversinodejs に従う | なし | reversinodejs と一緒に進む |
| electron_reversi4color | 1 ファイルに混ざっている | なし | 中を分ける |
