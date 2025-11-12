# Mise Tasks

このプロジェクトでは [mise](https://mise.jdx.dev/) を使用してタスク管理を行っています。

## セットアップ

```bash
# miseインストール
curl https://mise.run | sh
# または
brew install mise

# シェル設定
echo 'eval "$(mise activate zsh)"' >> ~/.zshrc
source ~/.zshrc
```

## 利用可能なタスク

```bash
mise tasks  # 全タスク表示
```

## 主要タスク

### 環境構築

```bash
# 開発環境セットアップ（venv作成 + 依存関係インストール）
mise run setup
source .venv/bin/activate
```

### テスト

```bash
# すべてのテスト
mise run test

# ユニットテストのみ
mise run test-unit

# 統合テストのみ（デプロイ済みスタック必要）
export AWS_SAM_STACK_NAME=dsql-app-dev
mise run test-integration

# カバレッジ付き
mise run test-cov

# ウォッチモード
mise run test-watch
```

### SAM操作

```bash
# ビルド
mise run build

# デプロイ
mise run deploy

# 初回デプロイ
mise run deploy-guided

# ローカルAPI起動
mise run local-api
```

### コード品質

```bash
# 型チェック
mise run type-check

# 全チェック（型チェック + ユニットテスト）
mise run check
```

**Note**: RuffによるフォーマットとlintはVS Codeの保存時に自動実行されます。

### クリーンアップ

```bash
# ビルド成果物削除
mise run clean

# venv含めて全削除
mise run clean-all
```

## 開発フロー

```bash
# 初回
mise run setup
source .venv/bin/activate

# 開発中
mise run test-unit

# デプロイ前
mise run check
mise run build
mise run deploy
```

## トラブルシューティング

```bash
# miseコマンドが見つからない
which mise
source ~/.zshrc

# タスク詳細ログ
mise run --verbose test
```
