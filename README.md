# Aurora DSQL Application with Automated Migration

Aurora DSQL + Lambda + API Gateway のサーバーレスアプリケーション。

デプロイ時(Create, Update, Delete)に自動実行されるフォワード型の DB マイグレーション機能を  
CFn Custom Resource(Lambda) を利用して実装している。

CI/CD は GitHub Actions で行う（`.github/workflows/`）。  
PR と main への push で lint・テスト・SAM のビルドを回す。main では CI が通ると dev に自動でデプロイし、DB マイグレーションも流れる。stg / prd へのデプロイは手動実行で環境を選ぶ。

Aurora DSQL は各人作成するようにしている。  
その理由としては

- 既存 AWS Aurora 系のサービスとインスタンス単位のコストはない
- Postgresql16 互換でありながら使用できないものもあり動作確認には実機が欲しい

ためです。
localstack など docker によるエミュレータで実現できると状況変化すると考えます。

<img src="./docs/pic/arch.dio.png" alt="システム構成図" width="600">

CI/CD を含む構成と、今後目指す構成（マイグレーションを GitHub Actions で実行）は [docs/architecture.md](./docs/architecture.md) を参照。

## 設計判断と課題

- 設計判断は [docs/adr/](./docs/adr/README.md) に月ごとに残している
- 課題は GitHub Issues と [docs/issue-list.md](./docs/issue-list.md) を参照

## セットアップ

### 環境構築

このプロジェクトでは mise を使っている。  
mise とはフランスの料理用語 'mise-en-place' を語源とした環境管理ツールで  
makefile のようなタスクランナーの機能も備えている。

#### 1. mise のインストール

インストールは以下のドキュメントを参照する。
https://mise.jdx.dev/getting-started.html

#### 2. 環境設定

```bash
# .env作成（ローカル開発用）
cp .env.example .env
vim .env  # AWS_PROFILE編集
```

#### 3. タスク mise setup を実行する

このリポジトリに `mise.toml` というファイルを置いている。  
この中にタスクや Python などのバージョンを記述する。

```bash
# 作成済みのタスク `mise setup` を実行すると .venv を作成する
mise setup
```

#### 4. AWS CloudFormation 構築向けの設定

デプロイに必要な設定には samconfig/ 下の toml ファイルで行っている。  
dev, stg, prd 以外の個人向け環境も作成が可能である。

example.toml というテンプレートを準備しているのでそれをコピーする

```bash
cp samconfig/example.toml samconfig/your-env-name.toml
vim samconfig/your-env-name.toml  # profile, tagsを編集
vim samconfig/envmap.yaml         # your-env-name の設定を足す（個人環境の項目（hr0k）をコピー）
```

個人環境の名前は、英小文字で始まる英小文字・数字・ハイフン（2〜20 文字）にする。`dev` `stg` `prd` などの共有の環境の名前は含めない（削除スクリプトが受け付けない）。

**環境構築は以上。**

### デプロイ

aws profile が各自設定済みであることを前提とする。

コマンドは次のとおりで samconfig/ 下で記述した profile に基づいてデプロイが可能。

```bash
mise deploy dev   # 開発環境
mise deploy <your-env-name>
```

#### ブランチと環境

```
feature ─(PR, squash)→ develop ─(PR, マージコミット)→ main
                         │                           │
                       dev に自動                    stg に自動 → リリースの下書き → prd（承認後）→ リリースを公開
```

| 環境 | どこから | いつ |
|---|---|---|
| 個人環境（例: hr0k） | 手元（`mise deploy <名前>`） | 試行錯誤・使用感の確認。使い終わったら消してよい |
| dev | develop | develop へのマージで自動 |
| stg | main | main へのマージで自動 |
| prd | main（切り戻しはリリースのタグ） | stg のあと、承認されたら自動 |

| 環境 | DSQL クラスタ | 消し方 |
|---|---|---|
| 個人環境 | 自分専用（環境ごとに 1 つ）。壊してよい | `./scripts/destroy.sh <名前>` |
| dev | 共有。develop の状態だけが入る | 消さない |
| stg | 共有。main の状態だけが入る | 消さない |
| prd | 本番。削除保護オン | 消さない |

- 前方のみのマイグレーションの試し打ちは個人環境で行い、共有の DB（dev 以降）を汚さない
- DSQL は使用量課金なので、個人ごとのクラスタでも費用は小さい
- エミュレーターは制約が大きいので、使用感の確認には個人環境の実際の DSQL を使う

- feature ブランチは develop へ PR を出す（squash）。リリースするときは develop から main へ PR を出す（マージコミット。develop と main の履歴をそろえるため）
- main が更新されるたびに、前回のリリースからの変更点（マージされた PR の一覧）でリリースの下書きを作る。prd へのデプロイが承認されて成功すると、下書きが公開され、タグ（`vYYYY.MM.DD`、同じ日の 2 回目以降は `.2`）が打たれる。公開されたリリース ＝ 本番に出た版
- どの環境も、決まったブランチからだけデプロイでき、同じコミットの CI（Lint & Test / SAM validate & build）が通っている必要がある（前方のみのマイグレーションなので、決まった流れ以外の版を共有の DB に入れないため）
- 自動の流れで最新が出せなかったときは、Actions の **Release** を main で手動実行する

#### 個人環境の削除

```bash
./scripts/destroy.sh <your-env-name>        # 確認で環境名を入力する（mise destroy <名前> でも同じ）
./scripts/destroy.sh <your-env-name> --yes  # 確認を省く
```

- スタックを、DSQL クラスタのデータとバックアップの復旧ポイントも含めて削除する（元に戻せない）
- 対象は `<環境名>-<ディレクトリ名>` のスタック。デプロイしたのと同じ名前のディレクトリで実行する（`STACK_NAME` は指定できない）
- 共有の環境の名前は受け付けず、スタックの `Environment` パラメータが名前と一致しないときも消さない
- KMS の鍵は削除の予約になる（猶予期間のあとに消える）
- 削除には `sam delete` を使うので、デプロイで S3 にアップロードした成果物も消える（`deploy.sh` / `sync.sh` はスタックごとのプレフィックスに置く）

#### 切り戻し（本番で問題が起きたとき）

1. **まずアプリを前のリリースに戻す**（ブランチは触らない）

   ```bash
   ./scripts/rollback.sh v2026.12.20   # 公開済みのリリースのタグ（gh release list で確認）
   ```

   Actions の Deploy をそのタグで起動するだけで、手元から AWS には触らない。prd の承認が必要。
   DB は戻らない（前方のみ）。1 回のリリースで入れる DB の変更を「追加だけ」にしておけば、前の版のアプリでも動く。
2. **直したものを出す**
   - develop に出していない変更がない（または一緒に出してよい）: 通常どおり feature → develop → main
   - develop にまだ出せない変更がある（hotfix）: main から `hotfix/<issue番号>_<説明>` を切って main へ PR → stg で確認 → 承認して prd → **main を develop に取り込む PR** を出す
3. **DB を直すとき**は、マイグレーションファイルを消したり書き換えたりせず、打ち消す新しいファイルを足す

#### GitHub Actions と AWS の準備

AWS へは OIDC で IAM ロールを引き受けて接続する。事前に次を用意する。

1. AWS アカウントに GitHub の OIDC プロバイダ（`token.actions.githubusercontent.com`）を作る
2. デプロイ用 IAM ロールを作り、信頼ポリシーで本リポジトリの環境に限定する（`sub` が `repo:<owner>/<repo>:environment:<env>`）
3. GitHub の Settings → Environments（dev / stg / prd）の Variables に `AWS_ROLE_ARN` と `AWS_REGION` を入れる
   - 既存スタックの名前がリポジトリ名から作られる名前（`<env>-dsql-with-migration`）と違う場合は `STACK_NAME` も入れる
4. Environments の Deployment branches and tags（設定済み）: dev は `develop`、stg は `main`、prd は `main` とタグ `v*`
   - 信頼ポリシーの `sub` は環境までしか絞れないため、ブランチの制限は GitHub 側で行う（ワークフローでも決まったブランチ以外は止める）
5. prd は Required reviewers（設定済み）で承認してから動く

#### CI

PR と main への push で次を実行する（AWS 認証は使わない）。

- ruff（lint・format チェック）
- pytest
- dsql-lint（マイグレーション SQL が DSQL で通るか。版は固定）
- `sam validate --lint` と `sam build`

テストの層（単体・静的検査・エミュレーター・デプロイ時・実機）と、それぞれがどこで動くか、E2E の位置づけは [docs/testing.md](./docs/testing.md) を参照。

template.yaml 内で DB マイグレーションのタイミングを操作しており、  
DependsOn でアプリケーションより前に実行されるようになっている。

<img src="./docs/pic/cfn_deploy_order.png" alt="デプロイタイムライン" width="600">

#### 段階的デプロイと自動の切り戻し

Web API の Lambda（`WebApiFunction`）は、デプロイのたびに新しい版を発行して `live` エイリアスに付ける（SAM の `AutoPublishAlias`）。API Gateway は `live` を呼ぶ。  
`live` の向き先は CodeDeploy が切り替える（`DeploymentPreference`）。切り替え方は `samconfig/envmap.yaml` の `DeploymentType` で環境ごとに決める。

| 環境 | DeploymentType | 動き |
| --- | --- | --- |
| 個人環境・dev・stg | `AllAtOnce` | すぐに全部切り替える |
| prd | `Canary10Percent5Minutes` | 10% を 5 分流し、問題がなければ残りを切り替える |

切り替え中は CodeDeploy が次のアラームを見張り、どれかが鳴ると `live` を前の版に戻してデプロイを失敗にする。購読などの設定は要らない（CodeDeploy が自分でアラームの状態を見に行く）。  
どちらも新しい版（Lambda の版の番号）だけを見る。まだ前の版に流れている通信の失敗では戻らない。

- `<スタック名>-WebApiFunction-live-5xx`: 新しい版の Web API が 5xx を返した回数（アプリが出すメトリクス `ServerErrors`。ディメンションは `service` と `function_version`）が 1 分間に 1 件以上。例外を捕まえて 500 を返した場合や、DSQL に接続できなかった場合もここに数える
- `<スタック名>-WebApiFunction-live-errors`: `live` 経由で動いた新しい版の Lambda の `Errors`（タイムアウトやクラッシュなど、応答を返せずに終わった失敗）が 1 分間に 1 件以上

注意点

- アラームで戻るのは切り替え中だけ。切り替えが終わった後に問題が見つかったときは、前のリリースのタグをデプロイし直して戻す（prd のタグからのデプロイは #34 で入る）。
- 戻るのはアプリ（Lambda の版）だけで、DB マイグレーションは戻らない。新旧の版が同時に動いても壊れないよう、1 回のリリースのマイグレーションは追加だけにする（列やテーブルの削除・名前の変更は、使わなくなった次のリリース以降で行う）。
- 人への通知が欲しいときは、パラメータ `AlarmTopicArn` に SNS トピックの ARN を渡す（既定は空で、通知しない）。切り戻し自体は通知の有無に関係なく動く。
- デプロイに使う IAM ロールには CodeDeploy（アプリケーション・デプロイグループ・デプロイ）と、SAM が作る CodeDeploy 用 IAM ロールを作る権限が要る。
- `mise sync` の `--watch` によるコードだけの更新は CodeDeploy を通らない。個人環境で使う前提。

#### DBeaver のインストール（オプション）

DB クライアントツールで 作成済みの Aurora DSQL の中を確認できる。
Aurora DSQL 接続用トークンは以下で生成できるため、DBeaver にセットする

```bash
mise dsql-token <your-env-name>
```

トークンの生成

<img src="./docs/pic/generate_token.png" alt="mise dsql-token の実行結果" width="600">

DBeaver のセットアップ
[参考記事: Developers.IO](https://dev.classmethod.jp/articles/shoma-aurora-dsql-auth-token-dbeaver-access-test/)

<img src="./docs/pic/dbeaver_setup.png" alt="dbeaver のセットアップ" width="600">

SQL で DB マイグレーション履歴テーブルを簡易確認

<img src="./docs/pic/dbeaver_result.png" alt="DBeaver で確認" width="600">

### マイグレーションファイルの追加

DB マイグレーションはフォワード型（前に進むだけ）で行う。ファイルは CLI（`python -m dsql_migrate`）で作る。

```bash
# src/functions/infra/db_migration/migrations/<UTC の YYYYMMDDHHMMSS>_add_likes_to_posts.sql ができる
PYTHONPATH=src/layers/common .venv/bin/python -m dsql_migrate new add_likes_to_posts

# 中身を書いたら、DB なしで検査する（CI でも同じものを流す）
PYTHONPATH=src/layers/common .venv/bin/python -m dsql_migrate check-files
```

```sql
-- DSQL制約: SERIAL, FOREIGN KEY, DEFAULT不可。インデックスは CREATE INDEX ASYNC
CREATE TABLE comments (
    id VARCHAR(36) PRIMARY KEY,
    post_id VARCHAR(36) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL
);
```

- ファイル名は `YYYYMMDDHHMMSS_説明.sql`（説明は英小文字・数字・`_`）。バージョンは `_` より前で、文字列の順に流す（以前からある `001`〜`005` の後ろに日時形式が並ぶ）
- **1 ファイル 1 DDL を勧める**。DSQL は 1 トランザクションに DDL を 1 つしか入れられないので、ファイルを文に分けて 1 文ずつ別のトランザクションで流す。途中で失敗したら、次はその文から続ける
- **適用したファイルは書き換えない・消さない**。直すときは打ち消す新しいファイルを足す（書き換えるとチェックサムの違いで止まる）
  - 1 文も流さずに失敗したファイルは、直して流し直せる
  - 途中まで流して失敗したファイルは書き換えられない。失敗した文の原因を DB 側で取り除いて流し直すか、ファイルを戻して新しいファイルで直す
- `CREATE INDEX ASYNC` は完了を待ってから次の文に進む。インデックスの作成が失敗したら `DROP INDEX` してから流し直す
- 適用済みより古いバージョンのファイルが後から入ってきた（hotfix など）ときは、警告を出して流す
- 同時に 2 つ流さないよう、`schema_migrations_lock` のロックを取ってから流す（期限つき。止まった実行のロックは期限が切れると引き継ぐ）

### DSQL の DB マイグレーション

マイグレーションは**デプロイ時に自動実行**されます（今はカスタムリソースの Lambda から。中身は CLI と同じライブラリ）。

手元から環境のクラスタに対して状態を見る・流すときは `scripts/migrate.sh` を使う（接続先・リージョンはスタックの出力から、AWS プロファイルは `samconfig/<env>.toml` から読む）。

```bash
./scripts/migrate.sh <env> status            # 適用済み・未適用・失敗の一覧
./scripts/migrate.sh <env> status --check    # 未適用か失敗があれば終了コード 1
./scripts/migrate.sh <env> apply --dry-run   # 流すものと文を出すだけ
./scripts/migrate.sh <env> apply             # 流す（dev / stg / prd は環境名の入力で確かめる）
```

デプロイ済みの Lambda を手動で呼んで流す場合:

```bash
mise dsql-migrate <your-env-name>
```

### [！！非推奨！！] ローカル PostgreSQL でテスト

**いずれ削除するため、この項目は非推奨です。DSQL で直接チェックすること。**

**理由は、DSQL と互換性がかなりかけ離れておりあっても現状意味がないため。**

流すときは `CREATE INDEX ASYNC` の `ASYNC` を外している（PostgreSQL にはない構文のため）。

あくまでオプションで docker による Postgresql の環境を用意した。  
DSQL とは仕様が異なるため、各自で構築した DSQL と直接接続して動作を確認する。

```bash
mise local-db-up
mise local-db-migrate 003_create_comments.sql
mise local-db-down
```

## 開発コマンド

各タスクは `mise <task>` でも `./scripts/<task>.sh` でも実行できる（引数は同じ）。

- `deploy.sh` / `sync.sh` はリポジトリのルートで実行する（スタック名にディレクトリ名を使うため）
- スクリプトを直接実行したときの `.env` の読み込みは、mise と違い `$VAR` を展開しない
- `.env` に `STACK_NAME` は書かない（環境ごとに違うため）  
mise を使わない場合は Python 3.13 などの必要なツールを自分で用意する。  
`sync` は `./scripts/sync.sh <env> --watch` が `mise sync <env>` に相当する。

```bash
# テスト（カバレッジ付き）
mise test

# sam syncによるスタック自動同期
mise sync <your-env>

# その他のタスクを全て確認する
mise tasks
```

## API エンドポイント

sam init から作成したプロジェクトのため、簡易的に以下の API が残っている。

- `[GET] /hello` - DSQL 接続テスト
- `[GET] /health` - ヘルスチェック

## DSQL への接続

Lambda からの接続は共通 Layer の `dsql.dsql_client.get_dsql_connection()` を使う。  
内部では公式の [Aurora DSQL Connector for Python](https://docs.aws.amazon.com/aurora-dsql/latest/userguide/SECTION_program-with-dsql-connector-for-python.html)（`aurora_dsql_psycopg`）で接続し、IAM 認証トークンは接続のたびにコネクタが生成する。

コネクタには OCC リトライの仕組みもあるが、接続プール経由で使う場合に限られ、ここで使う `connect()` 単体ではリトライしない。そのため OCC 競合（SQLSTATE `40001` / `OC000` / `OC001`）は `execute_query()` 側で tenacity によりトランザクションごとリトライしている。

## その他の注意点

スタックを削除してもカスタムリソースのログが残ることがある。  
これはカスタムリソースが delete イベントをキャッチして実行する Lambda が Logs を自動生成しているからである。

## バージョンの固定

パッケージ、GitHub Actions、CI で使うツールのバージョンは厳密に固定する（`>=` や `latest` は使わない）。更新は PR で明示的に行う。

- Dependabot が更新 PR を出すもの: GitHub Actions（コミット SHA で固定）、`pyproject.toml`、Lambda の `requirements.txt`
- 手で更新するもの:
  - `.github/workflows/*.yml` の uv（`setup-uv` の `version`）、SAM CLI（`setup-sam` の `version`）、Python（パッチ版まで）、dsql-lint（`uvx dsql-lint@...`）、AWS Emulator（`AWS_EMULATOR_VERSION`）
  - `mise.toml` の Python と Claude Code CLI
  - `docs/diagrams/*.yaml` の図の定義（diagram-as-code のコミット SHA）
  - `template.yaml` の Powertools レイヤーの版

## Copyright

Copyright (c) 2025 hr0k. All Rights Reserved.
