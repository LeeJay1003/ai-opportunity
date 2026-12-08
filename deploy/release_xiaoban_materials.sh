#!/usr/bin/env bash
set -Eeuo pipefail
umask 027
mode="${1:?stage or prod}"
src="${2:?release directory}"
case "$mode" in
  stage) target=/opt/ai-opportunity-staging; service=ai-opportunity-staging; port=8001 ;;
  prod) target=/opt/ai-opportunity; service=ai-opportunity; port=8000 ;;
  *) exit 2 ;;
esac
[[ "$src" == /tmp/ai-xiaoban-materials.* ]]
python=/opt/ai-opportunity/venv/bin/python
files=(app.py templates/opportunities.html static/xiaoban.css)
added=(templates/xiaoban_product.html assets/xiaoban-materials/promotion.pptx assets/xiaoban-materials/features.docx assets/xiaoban-materials/manual-1.3.7.html)
expected=(ddd12860115e3af529e759b1f1a0073912cd678cb4d5f4c9fa07e998070d9a6d caf8ae33d973da00f4baa67aed0eab736c0a2f61d26fdb33cc77dc5096b550f0 90dd3324f728d2cc7ab87d3dd3d10d445f168f15424e4dc66216f7aa9b1382ca)
sudo -n true
systemctl is-active --quiet "$service"
for i in "${!files[@]}"; do
  [[ "$(sha256sum "$target/${files[i]}" | cut -d ' ' -f1)" == "${expected[i]}" ]]
done
for file in "${added[@]}"; do [[ ! -e "$target/$file" ]]; done
(cd "$src" && sha256sum -c manifest.sha256)
[[ -z "$(sed -n '/^XIAOBAN_MATERIAL_FOLDER=/p' "$target/.env")" ]]
sudo -n install -d -m 755 "$target/assets/xiaoban-materials"
stamp=$(date +%Y%m%d-%H%M%S)-xiaoban-materials
backup="$target/backups/releases/$stamp"
sudo -n install -d -o ubuntu -g ubuntu -m 750 "$backup"
tar -czf "$backup/code-before.tar.gz" -C "$target" "${files[@]}"
if [[ "$mode" == prod ]]; then
  "$python" -c 'import sqlite3,sys; src=sqlite3.connect("file:/opt/ai-opportunity/data/opportunities.db?mode=ro",uri=True); out=sqlite3.connect(sys.argv[1]); src.backup(out); assert out.execute("PRAGMA integrity_check").fetchone()[0]=="ok"; out.close(); src.close()' "$backup/opportunities.db"
  tar -czf "$backup/uploads.tar.gz" -C "$target/data" uploads
  tar -tzf "$backup/uploads.tar.gz" >/dev/null
fi
rollback() {
  trap - ERR
  sudo -n tar -xzf "$backup/code-before.tar.gz" -C "$target"
  for file in "${added[@]}"; do sudo -n rm -f -- "$target/$file"; done
  sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
  printf 'ROLLED_BACK mode=%s backup=%s\n' "$mode" "$backup" >&2
}
if [[ "$mode" == stage ]]; then
  PYTHONPATH="$src:$target" "$python" "$src/tests/test_xiaoban_dispatch.py"
fi
trap rollback ERR
for file in "${added[@]}" static/xiaoban.css templates/opportunities.html app.py; do
  sudo -n install -o root -g root -m 644 "$src/$file" "$target/$file"
done
sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
verified=0
for attempt in 1 2 3 4 5; do
  if [[ "$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/xiaoban/materials/manual")" == 302 ]] &&
     curl -fsS --max-time 5 "http://127.0.0.1:$port/static/xiaoban.css?v=20261126-1" | grep -q xiaoban-product-grid; then
    verified=1
    break
  fi
  sleep 1
done
[[ "$verified" == 1 ]]
systemctl is-active --quiet "$service"
trap - ERR
printf 'RELEASE_OK mode=%s backup=%s\n' "$mode" "$backup"
