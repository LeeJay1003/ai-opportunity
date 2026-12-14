"""Generate deployment configuration without putting shared secrets in argv."""
import argparse
import os
from pathlib import Path
import secrets
import sys

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from app.server import Config

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--origin',required=True,help='现有网站来源，例如 https://www.example.com')
    parser.add_argument('--base-path',default='/settlement/')
    args=parser.parse_args()
    target=ROOT/'.env'
    if target.exists():raise SystemExit('.env 已存在，未覆盖。请直接编辑现有配置。')
    secret=secrets.token_urlsafe(48)
    Config(origin=args.origin,base_path=args.base_path,secret=secret)
    content=f'APP_PUBLIC_ORIGIN={args.origin.rstrip("/")}\nAPP_BASE_PATH={args.base_path}\nAPP_HOST=127.0.0.1\nAPP_PORT=3010\nSSO_SHARED_SECRET={secret}\n'
    with target.open('x',encoding='utf-8') as f:f.write(content)
    try:os.chmod(target,0o600)
    except OSError:pass
    print('已生成 .env。SSO_SHARED_SECRET 请由网站维护方安全同步至主网站后端，不要放入网页代码。')

if __name__=='__main__':main()
