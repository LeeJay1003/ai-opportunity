#!/usr/bin/env bash
set -Eeuo pipefail
umask 027
mode="${1:?stage or prod}"
src="${2:?release source}"
case "$mode" in
 stage) target=/opt/ai-opportunity-staging; service=ai-opportunity-staging; port=8001 ;;
 prod) target=/opt/ai-opportunity; service=ai-opportunity; port=8000 ;;
 *) exit 2 ;;
esac
[[ "$src" == /tmp/ai-support-shell.* ]]
python=/opt/ai-opportunity/venv/bin/python
old=(app.py templates/base.html support_desk/server.py support_desk/dist/app.js support_desk/dist/index.html)
hashes=(f0feffa94a3140ad503afe9e549445048547ab330e6a0c3c5b6c84bcb8244bad b5561ec62ff1935843c82c70d7ada43683a732f1d4400c3282ae50d986417eae f1ff697d582f42942147483df99ccdf31df264405e028e9e30eaccfde0d93d91 1fb62cd1df011ebc094861f0424cc818fafcb91350bb11292794725168612486 8468502d09d6edd4accd69546f391f1bec916f3a7ca23b487167313020f5fe00)
sudo -n true
systemctl is-active --quiet "$service"
for i in "${!old[@]}"; do
 [[ "$(sha256sum "$target/${old[i]}"|cut -d ' ' -f 1)" == "${hashes[i]}" ]]
done
[[ ! -e "$target/templates/support_workbench.html" && ! -e "$target/support_desk/dist/embedded.css" ]]
(cd "$src" && sha256sum -c manifest.sha256)
"$python" "$src/support-desk-draft/test_workflow.py"
cd "$target"
set -a
source ./.env
set +a
[[ "$DATABASE_PATH" == "$target/data/opportunities.db" && -z "${SUPPORT_DESK_DB:-}" ]]
backup="$target/backups/releases/$(date +%Y%m%d-%H%M%S)-support-shell"
sudo -n install -d -o ubuntu -g ubuntu -m 750 "$backup"
tar -czf "$backup/code-before.tar.gz" "${old[@]}"
"$python" -c 'import sqlite3,sys; d=sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True); b=sqlite3.connect(sys.argv[2]); d.backup(b); assert b.execute("PRAGMA integrity_check").fetchone()[0]=="ok"; b.close(); d.close()' "$target/data/support_desk.sqlite3" "$backup/support_desk.sqlite3"
rollback() {
 trap - ERR
 sudo -n tar -xzf "$backup/code-before.tar.gz" -C "$target"
 sudo -n rm -f -- "$target/templates/support_workbench.html" "$target/support_desk/dist/embedded.css"
 sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
 printf 'ROLLED_BACK code; databases preserved; backup=%s\n' "$backup" >&2
}
trap rollback ERR
for file in server.py dist/app.js dist/index.html dist/embedded.css; do
 sudo -n install -o root -g root -m 644 "$src/support-desk-draft/$file" "$target/support_desk/$file"
done
for file in templates/support_workbench.html templates/base.html app.py; do
 sudo -n install -o root -g root -m 644 "$src/$file" "$target/$file"
done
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
