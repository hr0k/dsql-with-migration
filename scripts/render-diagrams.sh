#!/usr/bin/env bash
# docs/diagrams/*.yaml を AWS diagram-as-code (awsdac) で PNG にする。
# 必要なもの:
#   - awsdac: https://github.com/awslabs/diagram-as-code
#   - DIAGRAM_FONT: 日本語と英字を含む TrueType フォント（.ttf）のパス
#       例: BIZ UDGothic（https://github.com/google/fonts/tree/main/ofl/bizudgothic）
#       ※ .ttc や CFF の .otf は読めない
# 使い方: DIAGRAM_FONT=/path/to/BIZUDGothic-Regular.ttf ./scripts/render-diagrams.sh
set -euo pipefail
shopt -s nullglob

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if ! command -v awsdac >/dev/null 2>&1; then
    echo "Error: awsdac が見つかりません（https://github.com/awslabs/diagram-as-code）" >&2
    exit 1
fi
if [ -z "${DIAGRAM_FONT:-}" ] || [ ! -f "$DIAGRAM_FONT" ]; then
    echo "Error: DIAGRAM_FONT に日本語 TrueType フォント（.ttf）のパスを指定してください" >&2
    exit 1
fi

tmp_dir=$(mktemp -d)
trap 'rm -r "$tmp_dir"' EXIT

# フォントのパスは YAML の二重引用符内に入るので \ と " をエスケープし、
# さらに sed の置換文字列として \ & | をエスケープする
font_yaml=${DIAGRAM_FONT//\\/\\\\}
font_yaml=${font_yaml//\"/\\\"}
font_sed=$(printf '%s' "$font_yaml" | sed -e 's/[\\&|]/\\&/g')

sources=(docs/diagrams/*.yaml)
if [ "${#sources[@]}" -eq 0 ]; then
    echo "Error: docs/diagrams/*.yaml がありません" >&2
    exit 1
fi

for src in "${sources[@]}"; do
    name=$(basename "$src" .yaml)
    out="docs/pic/architecture-${name}.png"
    sed "s|__FONT__|${font_sed}|g" "$src" > "${tmp_dir}/${name}.yaml"
    awsdac "${tmp_dir}/${name}.yaml" -o "$out" -f
    echo "✅ ${out}"
done
