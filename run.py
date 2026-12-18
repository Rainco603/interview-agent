# -*- coding: utf-8 -*-
"""项目启动入口：python run.py"""
import os
import sys
import socket
import threading
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.server import app  # noqa: E402

HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "5000"))
URL = f"http://{HOST}:{PORT}/"


def _wait_and_open_browser(timeout=40.0):
    """等 Flask 端口真正可连接后再打开浏览器，避免页面提前打开显示“无法访问”。"""
    import time

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((HOST, PORT), timeout=0.5):
                break
        except OSError:
            time.sleep(0.5)
    else:
        return
    time.sleep(0.3)
    try:
        webbrowser.open(URL)
    except Exception:
        pass


if __name__ == "__main__":
    threading.Thread(target=_wait_and_open_browser, daemon=True).start()
    print("=" * 60)
    print("  计算机岗位笔试面试智能体 Interview-Agent 已启动")
    print(f"  请在浏览器访问: {URL}")
    print("  按 Ctrl+C 停止服务")
    print("=" * 60)
    try:
        app.run(host=HOST, port=PORT, debug=False, use_reloader=False, threaded=True)
    except KeyboardInterrupt:
        print("\n已停止服务。")
    except OSError as exc:
        print("\n[启动失败] 端口 %d 无法监听：%s" % (PORT, exc))
        print("常见原因：已有一个 Interview-Agent 在运行（端口被占用）。")
        print("请先关闭旧的运行窗口，或换一个端口，例如：")
        print("    set PORT=5001 && run.bat")
        try:
            input("按回车键退出...")
        except EOFError:
            pass
