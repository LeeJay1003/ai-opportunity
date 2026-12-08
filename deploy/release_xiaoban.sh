#!/usr/bin/env bash
# Install only this specialty's code after checking the previously inspected baseline.
set -euo pipefail
mode="${1:?stage or prod}"
source_dir="${2:?extracted release directory}"
case "$mode" in
  stage) target=/opt/ai-opportunity-staging; service=ai-opportunity-staging; port=8001 ;;
  prod) target=/opt/ai-opportunity; service=ai-opportunity; port=8000 ;;
  *) exit 2 ;;
esac
[[ "$source_dir" == /tmp/ai-xiaoban-release.* && -f "$source_dir/app.py" ]]
python=/opt/ai-opportunity/venv/bin/python
sudo -n true
systemctl is-active --quiet "$service"
[[ "$(sha256sum "$target/app.py" | cut -d ' ' -f1)" == 9933bee23bd3c2895468fcd881597b03ad5d756d28c9df579cc4e1b2d1851c7d ]]
[[ "$(sha256sum "$target/templates/base.html" | cut -d ' ' -f1)" == fd9cf94edc8281a3b0aad5f96a72374db9f176e1387fc3f819543c368b28dc33 ]]
[[ "$(sha256sum "$target/templates/opportunities.html" | cut -d ' ' -f1)" == 41208dcc77ab0f8f9c6c84ed3688e10308e85f2eb304b5ccce9e333bea097f25 ]]
[[ "$(sha256sum "$target/static/platform.js" | cut -d ' ' -f1)" == bdc69c84ee170f1d471de3e9ef2ca3f7ba436e3c98b405aa94461ae4e9ac91f9 ]]
stamp="$(date +%Y%m%d-%H%M%S)-xiaoban"
backup="$target/backups/releases/$stamp"
sudo -n install -d -o ubuntu -g ubuntu -m 750 "$backup"
tar -czf "$backup/code-before.tar.gz" -C "$target" app.py templates/base.html templates/opportunities.html static/platform.js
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
for file in app.py templates/base.html templates/opportunities.html static/platform.js static/xiaoban.css; do
  sudo -n install -o root -g root -m 644 "$source_dir/$file" "$target/$file"
done
sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
cd "$target"
set -a
source ./.env
set +a
# Retry only while the graceful worker reload is in progress.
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
