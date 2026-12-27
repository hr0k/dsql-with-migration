# shellcheck shell=bash
# ローカル PostgreSQL（docker compose）にマイグレーションの SQL を流す。

# 使い方: run_local_sql <SQL ファイル>
# PostgreSQL は DSQL の CREATE INDEX ASYNC を解釈できないので、ASYNC を外して流す。
# また、行に全角スペースだけが残っていると構文エラーになるので空行にする（適用済みのファイルはチェックサムがあるので直さない。
# デプロイ時のマイグレーション（Python の strip）では空白として無視される）。
# SQL のエラーで psql が失敗するように ON_ERROR_STOP を付ける
run_local_sql() {
    sed -E \
        -e 's/(CREATE[[:space:]]+(UNIQUE[[:space:]]+)?INDEX)[[:space:]]+ASYNC([[:space:]])/\1\3/I' \
        -e 's/^([[:space:]]|　)+$//' \
        "$1" |
        docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U postgres -d dsql_local
}
