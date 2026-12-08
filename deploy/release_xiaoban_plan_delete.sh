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
[[ "$src" == /tmp/ai-xiaoban-plan-delete.* ]]
python=/opt/ai-opportunity/venv/bin/python
files=(app.py templates/xiaoban_deployment.html)
expected=(807397646781f802561a355b1efdf6e581c407e1f0f8c6f042a1d8e800873873 521adc077b5c83e889a0925b62f0456c398de80abab6a3adca60272b2919a687)
sudo -n true
systemctl is-active --quiet "$service"
for i in "${!files[@]}"; do
  [[ "$(sha256sum "$target/${files[i]}" | cut -d ' ' -f1)" == "${expected[i]}" ]]
done
(cd "$src" && sha256sum -c manifest.sha256)
if [[ "$mode" == stage ]]; then
  PYTHONPATH="$src:$target" XIAOBAN_MATERIAL_FOLDER="$target/assets/xiaoban-materials" "$python" "$src/tests/test_xiaoban_dispatch.py"
fi
cd "$target"
set -a
source ./.env
set +a
[[ "$DATABASE_PATH" == "$target/data/opportunities.db" ]]
backup="$target/backups/releases/$(date +%Y%m%d-%H%M%S)-xiaoban-plan-delete"
sudo -n install -d -o ubuntu -g ubuntu -m 750 "$backup"
tar -czf "$backup/code-before.tar.gz" "${files[@]}"
if [[ "$mode" == prod ]]; then
  "$python" -c 'import sqlite3,sys; src=sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True); assert src.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]==5; out=sqlite3.connect(sys.argv[2]); src.backup(out); assert out.execute("PRAGMA integrity_check").fetchone()[0]=="ok"; out.close(); src.close()' "$DATABASE_PATH" "$backup/opportunities.db"
  tar -czf "$backup/uploads.tar.gz" -C "$target/data" uploads
  tar -tzf "$backup/uploads.tar.gz" >/dev/null
fi
rollback() {
  trap - ERR
  sudo -n tar -xzf "$backup/code-before.tar.gz" -C "$target"
  sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
  printf 'ROLLED_BACK code only; backup=%s\n' "$backup" >&2
}
trap rollback ERR
for file in templates/xiaoban_deployment.html app.py; do
  sudo -n install -o root -g root -m 644 "$src/$file" "$target/$file"
done
sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
verified=0
for attempt in 1 2 3 4 5; do
  # A registered POST-only route returns 405 to GET without touching data.
  if [[ "$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/opportunities/0/xiaoban-deployment/plan/delete")" == 405 ]] &&
      PYTHONPATH="$target" "$python" "$src/deploy/verify_xiaoban_release.py" "http://127.0.0.1:$port"; then
    verified=1
    break
  fi
  sleep 1
done
[[ "$verified" == 1 ]]
systemctl is-active --quiet "$service"
trap - ERR
printf 'RELEASE_OK mode=%s backup=%s\n' "$mode" "$backup"
