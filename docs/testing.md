# テストの構成

どこで何を確かめているかをまとめる。ブランチと環境の流れは [README の「ブランチと環境」](../README.md) を参照。

## 全体の流れ

```mermaid
flowchart LR
    subgraph LOCAL["手元"]
        L1["mise test<br/>pytest"]
        L2["scripts/lib/test_*.sh<br/>shellcheck"]
        L3["個人環境に deploy<br/>実機の DSQL で確認（手動）"]
    end

    subgraph PR["PR の CI（develop / main 向け）"]
        P1["Lint & Test<br/>ruff・dsql-lint・pytest<br/>シェルのテスト・shellcheck"]
        P2["SAM validate & build"]
        P3["エミュレーターの試験ジョブ<br/>（関係するファイルを変えたときだけ・失敗しても止めない）"]
    end

    subgraph PUSH["push の CI"]
        D1["develop → dev にデプロイ<br/>マイグレーションも流れる"]
        D2["main → stg にデプロイ"]
        D3["承認 → prd にデプロイ<br/>（段階的に切り替え・アラームで自動で戻す #28）"]
    end

    LOCAL --> PR --> D1 --> D2 --> D3
```

## 層ごとの中身

```mermaid
flowchart TB
    A["① 静的検査<br/>ruff（lint・format）／dsql-lint・check-files（マイグレーション）／sam validate --lint<br/>shellcheck（CI と手元）／actionlint（手元のみ）"]
    B["② 単体テスト（pytest・モック）<br/>DSQL への接続・リトライ・SQL の組み立て・/hello<br/>マイグレーション（偽の DSQL で 1 文ずつ・再開・ロック）"]
    C["③ ビルド<br/>sam build（arm64）"]
    D["④ 結合に近い試験（AWS Emulator）<br/>クラスタ作成 → マイグレーションを流す<br/>（エミュレーターの制約で今は途中で失敗する）"]
    E["⑤ デプロイ時<br/>カスタムリソースでマイグレーション → アプリ"]
    F["⑥ 実機での確認（手動）<br/>個人環境の DSQL で使用感・OCC・遅延"]
    A --> B --> C --> D --> E --> F
```

| 層 | 何を確かめるか | どこで動くか | PR を止めるか |
|---|---|---|---|
| ① 静的検査 | コードの書き方、マイグレーション SQL が DSQL で通るか、マイグレーションファイルの重複・名前・分割、テンプレートの誤り | PR と push の CI（Lint & Test / SAM validate & build）、手元 | 止める |
| ② 単体テスト | 接続・リトライ・SQL の組み立て・API の応答・マイグレーションの流し方（DB はモックか偽の DB） | PR と push の CI（Lint & Test）、手元（`mise test`） | 止める |
| ② シェルのテスト | `.env` の読み込み、削除スクリプトが共有の環境を消さないこと、マイグレーションの失敗の検知（AWS CLI は偽物） | PR と push の CI（Lint & Test）、手元（`scripts/lib/test_*.sh`） | 止める |
| ③ ビルド | Lambda のパッケージが arm64 で作れるか | PR と push の CI（SAM validate & build） | 止める |
| ④ エミュレーター | 実際の SQL をエミュレーターの DSQL に流せるか | Actions の試験ジョブ（`emulator.yml`） | 止めない |
| ⑤ デプロイ時 | マイグレーションが流れ、その後アプリが入るか | dev / stg / prd へのデプロイ（CI から） | デプロイが失敗する |
| ⑥ 実機 | 使用感、OCC の競合、遅延、上限 | 個人環境（手動） | — |

## E2E はどこでやっているか

- **本物の DSQL を通した自動の E2E は、まだない**。
- いちばん近いのは **④ のエミュレーターの試験ジョブ**。Actions の上で AWS Emulator を起動し、DSQL のクラスタを作ってマイグレーションを流す。ただし、エミュレーターの制約で今は途中で失敗する。そのため PR は止めない。
  - パラメータ付きのクエリを受け付けない（aws/aws-emulator#698）
  - `CREATE INDEX ASYNC` を解釈できない
- 実機で通して確かめるのは、**⑤ のデプロイ時**（dev から順に）と、**⑥ の個人環境での手動確認**。

## 足りていないもの

| 項目 | 内容 | 対応 |
|---|---|---|
| マイグレーションの実機での確認 | `dsql_migrate` の単体テストは偽の DB で行う（1 文 1 トランザクション・再開・ロック・`CREATE INDEX ASYNC` の待ち）。実際の DSQL での動き（`sys.wait_for_job`・OCC の下でのロック・`ALTER TABLE ... ADD COLUMN`）は確かめていない | 個人環境で `scripts/migrate.sh` を流して確かめる |
| 実機での自動 E2E | デプロイ後に API を呼んで確かめる仕組みがない | 掲示板 API（#32）で、個人環境や dev に対する API の確認を作る |
| エミュレーターが通らない | 上の制約のため | aws/aws-emulator 側の修正を待つ。直ったら PR を止める扱いにする |
