# RTM → Minecraft統合版（Bedrock）mcaddon コンバーター

Minecraft Java版向けのRTM（Real Train Mod）車両パックを、MTC（Miniature Train Community）規格に準拠したMinecraft統合版（Bedrock Edition）のmcaddonパッケージに変換します。

## 概要

このプロジェクトは、Meshy変換パイプラインを使用してRTMの車両モデル（MQO形式）を統合版互換のポリメッシュに変換し、MTC規格のリソースパックおよびビヘイビアーパックとしてパッケージ化します。

## パイプライン

1. **MQO → OBJ → Bedrockジオメトリ**: UV、マテリアル、テクスチャを保持したまま、MetasequoiaのMQOファイルをMeshy互換の `geo.json` に変換します。
2. **MTC規格**: 以下の要素を含む完全なMTC形式のリソースパックを生成します。
* 適切なジオメトリ識別子を備えたエンティティ定義
* レンダーコントローラー（ファントム距離カリング、前照灯発光テクスチャ配列）
* アニメーション（ドア、ワイパー、パンタグラフ、車体傾斜、前照灯）
* `pre_animation` スクリプトを備えたアニメーションコントローラー
* テクスチャセットおよびマテリアル


3. **ビヘイビアーパック**: 乗車可能な座席、当たり判定（コリジョンボックス）、バリアント切り替えを備えたエンティティのスポーン定義を作成します。
4. **mcaddonパッケージ化**: リソースパック（RP）とビヘイビアーパック（BP）を、インストール可能な `.mcaddon` ファイルとしてパッケージ化します。

## 対応機能

| 機能 | ステータス |
| --- | --- |
| MQO解析（マテリアル、オブジェクト、頂点、面、UV） | ✅ |
| あいまい一致（ファジーマッチング）によるテクスチャ解決 | ✅ |
| MTCレンダーコントローラー | ✅ |
| アニメーションシステム（ドア、ワイパー、パンタグラフ、ノッチ、速度） | ✅ |
| 前照灯／トンネル発光テクスチャ配列（k0-k4, h0-h4） | ✅ |
| 方向幕／行先表示器（80種類以上の行先） | ✅ |
| 列車番号表示器（千の位／百の位／十の位／一の位／英字） | ✅ |
| エンティティスポーン機能付きビヘイビアーパック | ✅ |
| 座席付きで乗車可能な車両 | ✅ |
| mcaddonパッケージ化 | ✅ |

## 使い方

### RTMパックの変換

```bash
python3 rtm_to_mcaddon.py "/path/to/train_pack.zip" -n "MyTrainPack"

```

または、展開済みのディレクトリを指定することもできます：

```bash
python3 rtm_to_mcaddon.py "/path/to/extracted_train_pack" -n "MyTrainPack"

```

### 出力構造

```
output_mcaddon/
├── MyTrainPack.mcaddon          # インストール可能なmcaddonファイル
├── resource_pack/                # MTC規格のリソースパック
│   ├── manifest.json
│   ├── models/entity/*.geo.json
│   ├── entity/*.entity.json
│   ├── animations/*.animation.json
│   ├── animation_controllers/*.json
│   ├── render_controllers/*.rc.json
│   ├── textures/entity/*.png
│   ├── textures/entity/*.texture_set.json
│   ├── materials/entity.material
│   └── texts/*.lang
└── behavior_pack/                # ビヘイビアーパック
    ├── manifest.json
    ├── entity/*.entity.json
    └── spawn_rules/*.spawn_rules.json

```

## MTC規格との互換性

このコンバーターは、以下を含む **MTC（Miniature Train Community）** 規格に準拠した出力を生成します：

* 距離カリング（`< 64.0`）を備えた `phantom` レンダーコントローラー
* 前照灯発光用の10種類のテクスチャ配列を備えた `mtc_hlglow` レンダーコントローラー
* カント（軌道の傾斜）に対応する共通の車体傾斜アニメーション
* バリアントベースの車両切り替え（1〜15号車に対応）
* 前照灯／尾灯の状態を切り替えるマークバリアントシステム

## ファイル形式に関する補足

### MQOパーサー

以下の要素を含むMetasequoiaのMQO形式を処理します：

* スペース区切りのマテリアルカラー `col(r g b a)`
* 波括弧の対応付けによる複数行のオブジェクトブロック
* インデントに対応した頂点／面／UVブロックの解析
* あいまい一致（アンダースコアの挿入）を用いたWindowsパスの解決

### レンダーコントローラー

生成されるレンダーコントローラーはMTCの規約に従います：

* `controller.render.phantom` - 距離カリングを備えた基本レンダリング
* `controller.render.mtc_hlglow_s1` - テクスチャ配列を用いた前照灯の発光

### アニメーションコントローラー

* `tilt_common` - 全車両で共有される軌道の傾斜（roll/pitch/dh/db）
* ドア、ワイパー、ライト用のモデル別コントローラー
* 変数補間を用いた `pre_animation` スクリプト

## ライセンス

MIT

## 作成者

MTCおよび配布（haifu）車両パックのリファレンスを参考に、Claude Code（Anthropic）によって作成されました。
