# Aurora DSQL Application with Automated Migration

Aurora DSQL + Lambda + API Gateway のサーバーレスアプリケーション。
デプロイ時に自動実行されるフォワード型のDBマイグレーション機能。

## 開発
### miseのインストール


### samconfig/example.toml　と　envmap.ymlを編集する

```bash
# 1. 環境設定ファイルを作成
cp samconfig/example.toml samconfig/myenv.toml

# 2. 以下を編集
# - profile: 自分のAWSプロファイル名
# - tags: Owner と CostCategory
vim samconfig/myenv.toml

# 3. デプロイ
./scripts/deploy.sh myenv
# スタック名: myenv-dsql-with-migration
```

### ローカル開発も行う場合

**デプロイに加えて、ローカルでテストや開発を行う場合:**

```bash
# 1. samconfig を設定（上記と同じ）
cp samconfig/example.toml samconfig/myenv.toml
vim samconfig/myenv.toml

# 2. .env を設定（ローカル開発用）
cp .env.example .env
vim .env  # AWS_REGION, AWS_PROFILE を編集

# 3. 開発環境セットアップ
mise run setup
source .venv/bin/activate

# 4. テスト実行
mise run test

# 5. デプロイ
./scripts/deploy.sh myenv
```

### ローカル PostgreSQL（オプション）
DSQLはpostgresとの完全な互換性がないため、構築した個人環境で事前検証を行う必要があることに注意。

**このステップは完全にオプション。**

- テスト: モックを使用（PostgreSQL不要）

**ローカルPostgreSQLは、マイグレーションSQLを事前チェックしたい場合のみ使用:**

```bash
# PostgreSQLを起動
mise run db-up

# マイグレーションSQLをテスト
mise run db-migrate 001_init.sql
mise run db-migrate 002_create_posts.sql

# 全マイグレーションを一括実行
mise run db-migrate-all

# psqlに接続（確認用）
mise run db-psql
# dsql_local=> \dt    -- テーブル一覧
# dsql_local=> \q     -- 終了

# SQLクエリをワンライナーで実行
mise run db-query "SELECT * FROM posts;"

# 停止
mise run db-down
```



**GUIツール（DBeaver、TablePlusなど）で接続:**

```
Host:     localhost
Port:     5432
Database: dsql_local
User:     postgres
Password: postgres
```

接続情報は以下にも記載されています:
- `docker-compose.yml` (environment セクション)

## デプロイ

デプロイスクリプトを使用（スタック名は自動生成: `${環境名}-${ディレクトリ名}`）:

```bash
# 方法1: スクリプト直接実行
./scripts/deploy.sh dev  # 開発環境
./scripts/deploy.sh stg  # ステージング環境
./scripts/deploy.sh prd  # 本番環境（確認プロンプト付き）

# 方法2: mise経由（推奨）
mise run deploy dev
mise run deploy stg
mise run deploy prd
```

**スタック名の自動生成:**
- `dev-dsql-with-migration` (dev環境)
- `stg-dsql-with-migration` (stg環境)
- `prd-dsql-with-migration` (prd環境)
- プロジェクトディレクトリ名を変更しても自動対応

## 新規環境の追加

新しい環境（個人環境、チーム環境など）を追加する手順：

### 1. samconfig ファイルを作成

```bash
# テンプレートからコピー
cp samconfig/example.toml samconfig/myenv.toml
```

### 2. 設定を編集

**編集が必要な項目（2箇所のみ）:**

```toml
# samconfig/myenv.toml

[default.global.parameters]
profile = "your-aws-profile"  # ← 自分のAWSプロファイル名

[default.deploy.parameters]
tags = "ManagedBy=SAM CostCategory=dev Owner=your-name"  # ← タグを編集
```

**その他の設定はそのままでOK:**
- `confirm_changeset = true`: 本番環境なら true、自動デプロイなら false
- `cached = true`: ビルドキャッシュを有効化
- `watch = true`: sam sync でファイル監視

### 3. デプロイ

```bash
./scripts/deploy.sh myenv
# スタック名: myenv-dsql-with-migration
```

### 4. 開発モード（オプション）

コード変更を自動デプロイ:

```bash
mise run sync-watch myenv
```

## 環境の使い分け

| 環境 | samconfig | 用途 | confirm_changeset |
|------|-----------|------|-------------------|
| **dev** | dev.toml | 開発環境 | true |
| **stg** | stg.toml | ステージング | true |
| **prd** | prd.toml | 本番環境 | true（必須） |
| **個人** | `<name>.toml` | 個人検証環境 | true |

**環境別パラメータ（envmap.yaml で自動切替）:**
- **LOG_LEVEL**: dev/stg=INFO, prd=WARN
- **DeletionProtection**: dev/stg=false, prd=true


## プロジェクト構造

```
src/
├── layers/
│   └── common/               # Lambda Layer (全関数で共有)
│       ├── dsql/             # DSQLモジュール
│       │   ├── dsql_client.py  # DSQL接続クライアント
│       │   └── settings.py     # 環境変数・定数管理
│       └── requirements.txt
│
└── functions/
    ├── api/web-api/          # Web API (モノリス Lambda)
    │   ├── app.py
    │   ├── settings.py       # API固有の設定
    │   └── routes/           # エンドポイント別ロジック
    │
    ├── batch/                # バッチ処理 (将来用)
    │
    └── infrastructure/
        └── db_migration/     # DBマイグレーション
            ├── app.py        # マイグレーション実行ロジック
            ├── settings.py   # マイグレーション固有の設定
            └── migrations/   # アプリケーションテーブル定義（SQLファイル）
                ├── 001_create_users_table.sql
                └── 002_create_posts_table.sql
```


## 主な機能

- **自動DBマイグレーション**: デプロイ時にSQLファイルを自動適用（Forward-only）
- **DSQL対応**: IAM認証、UUID主キー、FOREIGN KEY制約なし
- **Lambda Powertools**: 構造化ログ、X-Rayトレーシング、カスタムメトリクス
- **環境別設定**: EnvMap で LOG_LEVEL や DeletionProtection を自動切替

## DBマイグレーション

### マイグレーション追加

新しいテーブルを追加する場合:

```bash
# migrations/ ディレクトリに新しいSQLファイルを作成
# src/functions/infrastructure/db_migration/migrations/003_create_comments_table.sql
```

```sql
-- DSQL制約: SERIAL, FOREIGN KEY, DEFAULT使用不可
CREATE TABLE comments (
    id VARCHAR(36) PRIMARY KEY,  -- UUID
    post_id VARCHAR(36) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL
);
```

**ローカルでテスト:**
```bash
mise run db-up
mise run db-migrate 003_create_comments_table.sql
# または全マイグレーション実行
mise run db-migrate-all
```

**AWS環境にデプロイ:**
```bash
./scripts/deploy.sh dev
```

### マイグレーション履歴

```sql
SELECT version, filename, status, executed_at
FROM schema_migrations
ORDER BY version;
```

## API エンドポイント

| エンドポイント | メソッド | 説明 |
|--------------|---------|------|
| `/hello` | GET | DSQL接続テスト |
| `/health` | GET | ヘルスチェック |

```bash
curl http://localhost:3000/hello
curl http://localhost:3000/health
```

## DSQL制約と対応

| PostgreSQL機能 | DSQL対応 | 代替方法 |
|--------------|---------|---------|
| SERIAL/BIGSERIAL | ❌ | UUID (VARCHAR(36)) |
| FOREIGN KEY | ❌ | アプリケーション層で管理 |
| DEFAULT値 | ⚠️ | INSERT時に明示的に設定 |
| Sequences | ❌ | UUID生成 |

## テスト

### テスト構造

すべてのテストは `tests/` ディレクトリに配置：

```
tests/
├── test_dsql_client.py         # ユニットテスト
└── test_hello.py                # ユニットテスト
```

### テスト実行

```bash
# テスト実行
mise run test

# カバレッジ付き
mise run test-cov
```

## 開発フロー

```bash
# セットアップ
mise run setup && source .venv/bin/activate

# 開発サイクル
mise run check                    # コード品質チェック
./scripts/deploy.sh myenv         # 初回デプロイ
mise run sync-watch myenv         # 開発モード（自動デプロイ）
```

## クリーンアップ

```bash
sam delete --stack-name dsql-app-dev --profile <your profile>
```

## Copyright

Copyright (c) 2024 hiroki. All Rights Reserved.