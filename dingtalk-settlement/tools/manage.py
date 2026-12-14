"""Online SQLite backup, verified offline restore, and immediate user-session revocation."""
import argparse
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
import sys

ROOT=Path(__file__).resolve().parent.parent

def backup(source,target):
    source,target=Path(source).resolve(),Path(target).resolve()
    if not source.exists():raise ValueError('数据库不存在')
    if source==target or target.exists():raise ValueError('备份目标必须是不存在的新文件')
    target.parent.mkdir(parents=True,exist_ok=True)
    src=sqlite3.connect(source);dst=sqlite3.connect(target)
    try:src.backup(dst)
    finally:src.close();dst.close()
    with closing(sqlite3.connect(target)) as db:
        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('备份校验失败')
    return target

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['backup','restore','revoke-user'])
    parser.add_argument('--db',default=str(ROOT/'data/settlement.sqlite3'))
    parser.add_argument('--output')
    parser.add_argument('--input')
    parser.add_argument('--user-id')
    parser.add_argument('--confirm',action='store_true')
    args=parser.parse_args();database=Path(args.db).resolve()
    if args.command=='backup':
        output=args.output or ROOT/'backups'/('settlement-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.sqlite3')
        print(backup(database,output))
    elif args.command=='revoke-user':
        if not args.user_id or not database.exists():raise SystemExit('请指定有效数据库和 --user-id')
        with closing(sqlite3.connect(database)) as db:
            count=db.execute('DELETE FROM sessions WHERE user_id=?',(args.user_id,)).rowcount
            db.commit()
        print(f'已注销 {count} 个模块会话')
    else:
        if not args.confirm or not args.input:raise SystemExit('先停止服务；指定 --input 备份文件，并加 --confirm 确认恢复')
        source=Path(args.input).resolve()
        if source==database or not source.exists():raise SystemExit('备份路径不正确')
        if Path(str(database)+'-wal').exists() or Path(str(database)+'-shm').exists():raise SystemExit('数据库仍有 WAL 文件，请确认服务已正常停止')
        with closing(sqlite3.connect(f'{source.as_uri()}?mode=ro',uri=True)) as check:
            if check.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise SystemExit('备份损坏，未恢复')
            if check.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone()[0]!='1':raise SystemExit('数据库版本不支持')
        if database.exists():backup(database,database.with_name(database.stem+'-before-restore-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.sqlite3'))
        database.parent.mkdir(parents=True,exist_ok=True)
        src=sqlite3.connect(f'{source.as_uri()}?mode=ro',uri=True);dst=sqlite3.connect(database)
        try:src.backup(dst)
        finally:src.close();dst.close()
        with closing(sqlite3.connect(database)) as db:
            db.execute('DELETE FROM sessions');db.execute('DELETE FROM tickets');db.commit()
        print('恢复完成；已有会话已失效，需要从主网站重新进入')

if __name__=='__main__':main()
