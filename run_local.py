#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地开发启动器：读取 .env.local 后启动 Flask 开发服务器。

用法：
    ./.venv/bin/python run_local.py            # 默认 5000 端口
    ./.venv/bin/python run_local.py 5001       # 指定端口
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


def load_env():
    path = os.path.join(BASE, ".env.local")
    if not os.path.exists(path):
        print("缺少 .env.local，请先创建")
        sys.exit(1)
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ[k.strip()] = v.strip()


def main():
    load_env()
    # 校验 JSON 类配置可解析
    try:
        json.loads(os.environ.get("INITIAL_PASSWORDS_JSON", "{}"))
    except json.JSONDecodeError as e:
        print("INITIAL_PASSWORDS_JSON 格式错误:", e)
        sys.exit(1)

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    os.environ.setdefault("FLASK_ENV", "development")

    from app import app

    print("=" * 56)
    print("  AI商机管理平台 — 本地开发环境")
    print(f"  地址: http://127.0.0.1:{port}")
    print("  账号: admin / LocalDev2026abc")
    print(f"  数据库: {os.environ.get('DATABASE_PATH')}")
    print("=" * 56)
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
