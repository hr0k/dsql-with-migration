# DSQL Module (Lambda Layer)

複数のLambda関数で共有される共通モジュール。Lambda Layerとして全関数にデプロイされます。

## 構成

- **dsql_client.py**: IAM認証を使用したDSQL接続クライアント
- **settings.py**: 環境変数と定数管理（Pydantic使用）

## 使用例

### DSQL接続

```python
from dsql.dsql_client import get_dsql_connection

# 接続
conn = get_dsql_connection()
cursor = conn.cursor()

# クエリ実行
cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
results = cursor.fetchall()

# クリーンアップ
cursor.close()
conn.close()
```

### 設定の使用

```python
from dsql.settings import settings

# 環境変数
log_level = settings.env.LOG_LEVEL
region = settings.env.AWS_REGION
endpoint = settings.env.DSQL_CLUSTER_ENDPOINT

# 定数
db_name = settings.const.DB_NAME
db_user = settings.const.DB_USER
token_expiry = settings.const.DB_TOKEN_EXPIRY_SECONDS
```

## 環境変数

Lambda Layer経由で以下の環境変数が必要です：

- `DSQL_CLUSTER_ENDPOINT`: DSQLクラスターのエンドポイント
- `AWS_REGION`: AWSリージョン（デフォルト: us-east-1）
- `LOG_LEVEL`: ログレベル（デフォルト: INFO）

## Lambda Layerとして使用

このモジュールは `template.yaml` で以下のように定義されています：

```yaml
CommonLayer:
  Type: AWS::Serverless::LayerVersion
  Properties:
    LayerName: !Sub "${AWS::StackName}-common-layer"
    ContentUri: src/layers/common/
    CompatibleRuntimes:
      - python3.13
```

全てのLambda関数は `Globals` セクションで自動的にこのLayerを使用します。

