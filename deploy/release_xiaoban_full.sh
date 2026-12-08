#!/usr/bin/env bash
set -euo pipefail
mode="${1:?stage or prod}"
source_dir="${2:?extracted release directory}"
case "$mode" in
  stage) target=/opt/ai-opportunity-staging; service=ai-opportunity-staging; port=8001 ;;
  prod) target=/opt/ai-opportunity; service=ai-opportunity; port=8000 ;;
  *) exit 2 ;;
esac
[[ "$source_dir" == /tmp/ai-xiaoban-full.* && -f "$source_dir/app.py" ]]
python=/opt/ai-opportunity/venv/bin/python
sudo -n true
systemctl is-active --quiet "$service"
[[ "$(sha256sum "$target/app.py" | cut -d ' ' -f1)" == cc2f03e70a018fd9c7028312613fe636c80bde0b121ba64b2fe80f4d524930d9 ]]
[[ "$(sha256sum "$target/templates/opportunities.html" | cut -d ' ' -f1)" == e8c26fead2a6e2afcdc53c7c70df9fbb183cca3ac30b0bb0b50ee4d44c87fc0b ]]
stamp="$(date +%Y%m%d-%H%M%S)-xiaoban-full"
backup="$target/backups/releases/$stamp"
sudo -n install -d -o ubuntu -g ubuntu -m 750 "$backup"
tar -czf "$backup/code-before.tar.gz" -C "$target" app.py templates/opportunities.html
if [[ "$mode" == prod ]]; then
  "$python" -c 'import sqlite3,sys; source=sqlite3.connect("file:/opt/ai-opportunity/data/opportunities.db?mode=ro",uri=True); backup=sqlite3.connect(sys.argv[1]); source.backup(backup); assert backup.execute("PRAGMA integrity_check").fetchone()[0]=="ok"; backup.close(); source.close()' "$backup/opportunities.db"
  chmod 640 "$backup/opportunities.db"
  if [[ -d "$target/data/uploads" ]]; then
    tar -czf "$backup/uploads.tar.gz" -C "$target/data" uploads
    chmod 640 "$backup/uploads.tar.gz"
  fi
fi
installed=0
rollback() {
  if [[ "$installed" == 1 ]]; then
    sudo -n tar -xzf "$backup/code-before.tar.gz" -C "$target"
    sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
    printf 'ROLLED_BACK code; database preserved; backup=%s\n' "$backup" >&2
  fi
}
trap rollback ERR
"$python" -m py_compile "$source_dir/app.py"
installed=1
for file in app.py templates/opportunities.html; do
  sudo -n install -o root -g root -m 644 "$source_dir/$file" "$target/$file"
done
sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
cd "$target"
set -a
source ./.env
set +a
passed=0
for attempt in 1 2 3 4 5; do
  if PYTHONPATH="$target" "$python" "$source_dir/deploy/verify_xiaoban_release.py" "http://127.0.0.1:$port"; then
    passed=1
    break
  fi
  sleep 2
done
[[ "$passed" == 1 ]]
systemctl is-active --quiet "$service"
trap - ERR
printf 'RELEASE_OK mode=%s backup=%s\n' "$mode" "$backup"
