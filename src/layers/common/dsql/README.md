# DSQL Module (Lambda Layer)

Lambda Layer として全関数で共有される共通モジュール。

## 構成

- `dsql_client.py` - IAM認証を使用したDSQL接続
- `settings.py` - 環境変数と定数管理

## 使用例

```python
from dsql.dsql_client import get_dsql_connection
from dsql.settings import settings

# 接続
conn = get_dsql_connection()
cursor = conn.cursor()
cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
results = cursor.fetchall()
cursor.close()
conn.close()

# 設定
log_level = settings.env.LOG_LEVEL
db_name = settings.const.DB_NAME
```
