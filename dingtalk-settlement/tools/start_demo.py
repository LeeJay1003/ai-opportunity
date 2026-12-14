"""Windows portable demo launcher; reuse a running demo or choose an available port."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import urllib.request
import webbrowser

ROOT=Path(__file__).resolve().parent.parent
def main():
    try:
        with urllib.request.urlopen('http://127.0.0.1:3010/api/health',timeout=1) as response:
            state=json.load(response)
        if state.get('demo') and state.get('version')=='2.6.0':
            webbrowser.open('http://127.0.0.1:3010/');print('演示服务已运行，已打开浏览器。');return
    except Exception:pass
    with socket.socket() as probe:
        try:probe.bind(('127.0.0.1',3010));port=3010
        except OSError:port=0
    command=[sys.executable,'-I','-B','-X','utf8',str(ROOT/'app/server.py'),'--demo','--port',str(port),'--open-browser']
    print('正在启动演示，浏览器将自动打开。关闭此窗口或按 Ctrl+C 停止；数据保存在 data/demo.sqlite3。',flush=True)
    raise SystemExit(subprocess.call(command,cwd=ROOT))

if __name__=='__main__':main()
