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
[[ "$src" == /tmp/ai-xiaoban-deployment.* ]]
python=/opt/ai-opportunity/venv/bin/python
files=(app.py db_migrations.py templates/opportunities.html templates/opportunity_detail.html static/xiaoban.css)
added=templates/xiaoban_deployment.html
expected=(b2554ae6cbb2e7b0b3b465ae18b34aea201439e4a670869051a7304ab63a3baa a03aaf6f1ae71879aab2bedef76bf48622692f7fd221a2c70336a009007147b9 4fe4d61254084626b46db2b3e538e5e2884f4c00e14a66e4dcce5bbb61b00213 c1431dd08234f211be27b46246fddd23b175265b991ddc703d688ee888593455 f92b7097e6ad807dc720132ccc5abb856a79c71f6b87f2b9d3d011bc1fb94ba9)
sudo -n true
systemctl is-active --quiet "$service"
for i in "${!files[@]}"; do
  [[ "$(sha256sum "$target/${files[i]}" | cut -d ' ' -f1)" == "${expected[i]}" ]]
done
[[ ! -e "$target/$added" ]]
(cd "$src" && sha256sum -c manifest.sha256)
if [[ "$mode" == stage ]]; then
  export PYTHONPATH="$src:$target"
  export XIAOBAN_MATERIAL_FOLDER="$target/assets/xiaoban-materials"
  for test in test_xiaoban_dispatch.py test_signed_followup.py test_invalid_ledger.py; do
    "$python" "$src/tests/$test"
  done
  unset PYTHONPATH XIAOBAN_MATERIAL_FOLDER
fi
cd "$target"
set -a
source ./.env
set +a
[[ "$DATABASE_PATH" == "$target/data/opportunities.db" ]]
backup="$target/backups/releases/$(date +%Y%m%d-%H%M%S)-xiaoban-deployment"
sudo -n install -d -o ubuntu -g ubuntu -m 750 "$backup"
tar -czf "$backup/code-before.tar.gz" "${files[@]}"
"$python" -c 'import sqlite3,sys; src=sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True); assert src.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] in (4,5); out=sqlite3.connect(sys.argv[2]); src.backup(out); assert out.execute("PRAGMA integrity_check").fetchone()[0]=="ok"; out.close(); src.close()' "$DATABASE_PATH" "$backup/opportunities.db"
if [[ "$mode" == prod ]]; then
  tar -czf "$backup/uploads.tar.gz" -C "$target/data" uploads
  tar -tzf "$backup/uploads.tar.gz" >/dev/null
fi
rollback() {
  trap - ERR
  sudo -n tar -xzf "$backup/code-before.tar.gz" -C "$target"
  sudo -n rm -f -- "$target/$added"
  sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
  printf 'ROLLED_BACK code; additive DB migration retained; backup=%s\n' "$backup" >&2
}
"$python" "$src/db_migrations.py" --database "$DATABASE_PATH"
trap rollback ERR
for file in "$added" db_migrations.py static/xiaoban.css templates/opportunities.html templates/opportunity_detail.html app.py; do
  sudo -n install -o root -g root -m 644 "$src/$file" "$target/$file"
done
sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
verified=0
for attempt in 1 2 3 4 5; do
  if PYTHONPATH="$target" "$python" "$src/deploy/verify_xiaoban_release.py" "http://127.0.0.1:$port"; then
    verified=1
    break
  fi
  sleep 1
done
[[ "$verified" == 1 ]]
systemctl is-active --quiet "$service"
trap - ERR
printf 'RELEASE_OK mode=%s backup=%s\n' "$mode" "$backup"
