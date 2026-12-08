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
[[ "$src" == /tmp/ai-support-dispatch.* ]]
python=/opt/ai-opportunity/venv/bin/python
files=(templates/support_workbench.html support_desk/server.py support_desk/dist/app.js support_desk/dist/index.html support_desk/dist/style.css support_desk/dist/embedded.css)
hashes=(5dbe666873931d526f7bc85663a55575a7697c5ea85197057fb436e8bf0d5b89 8761e176983401b8feb6069dee99824e1673836b3d2e70272ee0cbd472a909ac 2bdd43233c65062e6ece69ecfa860fbed24f31bf819aa3c483dcfd04d2deea85 315e7eb3ed5b663d2e5817d5afd1e016a9f17bd607cee484f27ea1301338a5a7 3be9dc34db04a7a86b807b056b23055c9267c556c32c250a14cf165d17dbda57 d3210935bedd1ce85d4755c12fcf9dbd27e982f2e0714dbb0d953cbd7f6e0985)
sudo -n true
systemctl is-active --quiet "$service"
for i in "${!files[@]}"; do
 [[ "$(sha256sum "$target/${files[i]}"|cut -d ' ' -f 1)" == "${hashes[i]}" ]]
done
(cd "$src" && sha256sum -c manifest.sha256)
"$python" "$src/support-desk-draft/test_workflow.py"
cd "$target"
set -a
source ./.env
set +a
[[ "$DATABASE_PATH" == "$target/data/opportunities.db" && -z "${SUPPORT_DESK_DB:-}" ]]
backup="$target/backups/releases/$(date +%Y%m%d-%H%M%S)-support-dispatch"
sudo -n install -d -o ubuntu -g ubuntu -m 750 "$backup"
tar -czf "$backup/code-before.tar.gz" "${files[@]}"
"$python" -c 'import sqlite3,sys; d=sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True); b=sqlite3.connect(sys.argv[2]); d.backup(b); assert b.execute("PRAGMA integrity_check").fetchone()[0]=="ok"; b.close(); d.close()' "$target/data/support_desk.sqlite3" "$backup/support_desk.sqlite3"
rollback() {
 trap - ERR
 sudo -n tar -xzf "$backup/code-before.tar.gz" -C "$target"
 sudo -n systemctl kill --kill-who=main --signal=HUP "$service"
 printf 'ROLLED_BACK code only; backup=%s\n' "$backup" >&2
}
trap rollback ERR
for file in server.py dist/app.js dist/index.html dist/style.css dist/embedded.css; do
 sudo -n install -o root -g root -m 644 "$src/support-desk-draft/$file" "$target/support_desk/$file"
done
sudo -n install -o root -g root -m 644 "$src/templates/support_workbench.html" "$target/templates/support_workbench.html"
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
