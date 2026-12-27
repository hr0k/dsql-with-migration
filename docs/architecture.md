# アーキテクチャ

## 現在の構成

GitHub Actions でテストとデプロイを行い、DB マイグレーションは CloudFormation のカスタムリソース（Lambda）が実行する。

```mermaid
flowchart LR
    subgraph GH["GitHub"]
        PR["Pull Request"] --> CI["CI<br/>ruff / pytest / dsql-lint<br/>sam validate / build"]
        MAIN["main へマージ<br/>stg・prd は手動"] --> CD["Deploy ワークフロー"]
    end

    subgraph AWS["AWS（1 スタック）"]
        CFN["CloudFormation"]
        MIG["Lambda<br/>マイグレーション<br/>カスタムリソース"]
        APIGW["API Gateway"]
        API["Lambda<br/>Web API"]
        DSQL[("Aurora DSQL")]
        BK["AWS Backup"]
    end

    CD -- "OIDC で AssumeRole<br/>sam deploy" --> CFN
    CFN -- "Create / Update" --> MIG
    MIG -- "DDL" --> DSQL
    CFN -- "マイグレーション完了後" --> APIGW
    APIGW --> API
    API -- "読み書き<br/>IAM 認証" --> DSQL
    DSQL -- "日次バックアップ" --> BK
```

## 目標の構成（#5）

マイグレーションはカスタムリソースをやめ、GitHub Actions のランナーから CLI で流す。スタックは DB とアプリに分ける。

```mermaid
flowchart LR
    subgraph GH["GitHub Actions"]
        direction TB
        S1["1. DB スタックをデプロイ"] --> S2["2. マイグレーション<br/>CLI で実行"]
        S2 --> S3["3. 未適用チェック<br/>status --check"]
        S3 --> S4["4. アプリスタックをデプロイ"]
    end

    subgraph DBS["DB スタック"]
        DSQL[("Aurora DSQL")]
        KMS["KMS"]
        BK["AWS Backup"]
    end

    subgraph APPS["アプリスタック"]
        APIGW["API Gateway"]
        APP["Lambda / Fargate<br/>Python・Go"]
    end

    S1 -- "デプロイ用ロール" --> DBS
    S2 -- "マイグレーション用ロール<br/>IAM 認証" --> DSQL
    S4 -- "デプロイ用ロール" --> APPS
    APIGW --> APP
    APP -- "公式コネクタ<br/>IAM 認証" --> DSQL
    KMS -.-|"暗号化"| DSQL
    DSQL -- "日次バックアップ" --> BK
```

- main へのマージごとに 1〜4 を毎回流す。DB スタックに変更がなくても流し、適用済みのマイグレーションは飛ばす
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
