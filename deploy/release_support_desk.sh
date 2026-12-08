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
[[ "$src" == /tmp/ai-support-desk.* ]]
python=/opt/ai-opportunity/venv/bin/python
sudo -n true
systemctl is-active --quiet "$service"
[[ "$(sha256sum "$target/app.py"|cut -d ' ' -f 1)" == 8223e0622755b46e593d24f24b6d8d7e476ebde914835c994ab2ca8161ab3149 ]]
[[ "$(sha256sum "$target/templates/base.html"|cut -d ' ' -f 1)" == 0b040ea77a2b8f2e0002dbf96fe6a901af79688a9c9baa2bde0f0d34ba779510 ]]
[[ ! -e "$target/support_desk" && ! -e "$target/data/support_desk.sqlite3" ]]
(cd "$src" && sha256sum -c manifest.sha256)
"$python" "$src/support-desk-draft/test_workflow.py"
cd "$target"
set -a
source ./.env
set +a
[[ "$DATABASE_PATH" == "$target/data/opportunities.db" ]]
[[ -z "${SUPPORT_DESK_DB:-}" ]]
backup="$target/backups/releases/$(date +%Y%m%d-%H%M%S)-support-desk"
sudo -n install -d -o ubuntu -g ubuntu -m 750 "$backup"
tar -czf "$backup/code-before.tar.gz" app.py templates/base.html
if [[ "$mode" == prod ]]; then
 "$python" -c 'import sqlite3,sys; d=sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True); b=sqlite3.connect(sys.argv[2]); d.backup(b); assert b.execute("PRAGMA integrity_check").fetchone()[0]=="ok"; b.close(); d.close()' "$DATABASE_PATH" "$backup/opportunities.db"
fi
rollback() {
 trap - ERR
 sudo -n tar -xzf "$backup/code-before.tar.gz" -C "$target"
 sudo -n mv -n "$target/support_desk/enabled" "$target/support_desk/disabled" || true
 sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
 printf 'ROLLED_BACK code; databases preserved; backup=%s\n' "$backup" >&2
}
sudo -n install -d -o root -g root -m 755 "$target/support_desk/dist"
sudo -n install -o ubuntu -g ubuntu -m 600 /dev/null "$target/data/support_desk.sqlite3"
trap rollback ERR
for file in server.py integration.py grid-directory.json dist/index.html dist/app.js dist/style.css enabled; do
 sudo -n install -o root -g root -m 644 "$src/support-desk-draft/$file" "$target/support_desk/$file"
done
sudo -n install -o root -g root -m 644 "$src/templates/base.html" "$target/templates/base.html"
sudo -n install -o root -g root -m 644 "$src/app.py" "$target/app.py"
sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
ok=0
for attempt in 1 2 3 4 5; do
 if PYTHONPATH="$target" "$python" "$src/deploy/verify_support_desk.py" "http://127.0.0.1:$port"; then ok=1; break; fi
 sleep 1
done
[[ "$ok" == 1 ]]
systemctl is-active --quiet "$service"
trap - ERR
printf 'RELEASE_OK mode=%s backup=%s\n' "$mode" "$backup"
