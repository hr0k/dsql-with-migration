# Aurora DSQL Application with Automated Migration

Aurora DSQL + Lambda + API Gateway のサーバーレスアプリケーション。  
デプロイ時(Create, Update, Delete)に自動実行されるフォワード型のDBマイグレーション機能を  
CFn Custom Resource(Lambda)を利用して実装している。  


![システム構成図](./docs/pic/arch.dio.png)


## セットアップ

### 環境設定

```bash
# 1. samconfig作成
cp samconfig/example.toml samconfig/myenv.toml
vim samconfig/myenv.toml  # profile, tagsを編集

# 2. .env作成（ローカル開発用）
cp .env.example .env
vim .env  # AWS_PROFILE編集

# 3. 開発環境セットアップ
mise run setup
```

### デプロイ

```bash
mise run deploy dev   # 開発環境
mise run deploy stg   # ステージング
mise run deploy prd   # 本番（確認プロンプト）
```

## プロジェクト構造

```
src/
├── layers/common/dsql/       # Lambda Layer (共有モジュール)
└── functions/
    ├── api/web-api/          # Web API
    └── infra/
        └── db_migration/     # DBマイグレーション
            └── migrations/   # SQLファイル
```

## DBマイグレーション

### マイグレーション追加

```bash
# migrations/に新規SQLファイル作成
# 例: 003_create_comments.sql
```

```sql
-- DSQL制約: SERIAL, FOREIGN KEY, DEFAULT不可
CREATE TABLE comments (
    id VARCHAR(36) PRIMARY KEY,
    post_id VARCHAR(36) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL
);
```

### ローカルPostgreSQLでテスト（オプション）

```bash
mise run db-up
mise run db-migrate 003_create_comments.sql
mise run db-down
```

## 開発

```bash
# テスト
mise run test

# コード品質チェック
mise run check

# 自動デプロイモード
mise run sync-watch myenv
```

## APIエンドポイント

- `GET /hello` - DSQL接続テスト
- `GET /health` - ヘルスチェック

## DSQL制約

| PostgreSQL機能 | DSQL | 代替 |
|--------------|------|------|
| SERIAL | ❌ | UUID |
| FOREIGN KEY | ❌ | アプリ層で管理 |
| DEFAULT | ⚠️ | INSERT時に明示 |

## Copyright

Copyright (c) 2024 hr0k. All Rights Reserved.
