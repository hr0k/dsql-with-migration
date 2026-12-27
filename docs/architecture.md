# アーキテクチャ

## 現在の構成

GitHub Actions でテストとデプロイを行い、DB マイグレーションは CloudFormation のカスタムリソース（Lambda）が実行する。

<img src="./pic/architecture-current.png" alt="現在の構成" width="900">

## 目標の構成（#5）

マイグレーションはカスタムリソースをやめ、GitHub Actions のランナーから CLI で流す。スタックは DB とアプリに分ける。

<img src="./pic/architecture-target.png" alt="目標の構成" width="900">

- 各環境へのデプロイ（develop → dev、main → stg・prd）のたびに 1〜4 を毎回流す。DB スタックに変更がなくても流し、適用済みのマイグレーションは飛ばす
- PR では DB に書き込まない（lint と「何が流れるか」の表示まで）
- GitHub に渡すロールは用途で分け、マイグレーション用ロールだけが DSQL に接続できる

## デプロイの順番（目標）

```mermaid
sequenceDiagram
    participant GA as GitHub Actions
    participant CFN as CloudFormation
    participant DB as Aurora DSQL
    GA->>CFN: DB スタックをデプロイ（変更なしなら通過）
    GA->>DB: 未適用のマイグレーションを 1 文ずつ実行
    Note over GA,DB: ASYNC インデックスは完了を待つ
    GA->>DB: status --check（未適用が残っていれば中止）
    GA->>CFN: アプリスタックをデプロイ
```

## 図の更新

構成図は AWS の [diagram-as-code](https://github.com/awslabs/diagram-as-code)（`awsdac`）で描いている。元データは `docs/diagrams/*.yaml`。

```bash
DIAGRAM_FONT=/path/to/BIZUDGothic-Regular.ttf ./scripts/render-diagrams.sh
```

日本語と英字の両方を含む TrueType フォント（`.ttf`）が必要。`.ttc` や CFF 形式の `.otf` は読めない。
