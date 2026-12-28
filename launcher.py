"""阅聚合桌面启动器。

用法：
  python launcher.py           无窗口启动服务（或复用已运行的），并打开浏览器
  python launcher.py --serve   前台运行服务，控制台窗口可见，关闭窗口即停止
  python launcher.py --check   只探测服务状态，不打开浏览器（自检用）

逻辑：先探测 /api/health，服务已在运行则跳过启动，避免端口冲突；
异常时弹出 Windows 提示框，方便在没有控制台的情况下看到原因。
"""

import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import webbrowser

BASE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(BASE, "app.py")
URL = "http://127.0.0.1:8765/"
HEALTH = URL + "api/health"


def share_suffix():
    """config.json 设了 share_code 时，自动给地址带上访问口令。"""
    try:
        with open(os.path.join(BASE, "config.json"), encoding="utf-8") as f:
            code = json.load(f).get("share_code") or ""
    except Exception:
        code = ""
    return ("?sharecode=" + urllib.parse.quote(code)) if code else ""


def healthy(timeout=0.8):
    """服务是否可访问。健康检查同样受口令网关保护，探测需带码。"""
    try:
        with urllib.request.urlopen(HEALTH + share_suffix(), timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def alert(message):
    """pythonw 无控制台，用系统弹窗报告错误。"""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, message, "阅聚合启动器", 0x30)
    except Exception:
        pass


def serve():
    """桌面启动器调用：前台运行服务，窗口可见，关闭窗口即停止服务。"""
    if healthy():
        print("阅聚合服务已在运行，直接打开页面：%s" % (URL + share_suffix()))
        webbrowser.open(URL + share_suffix())
        return
    print("正在启动阅聚合服务……关闭本窗口即停止服务。")
    import threading
    timer = threading.Timer(2.5, lambda: webbrowser.open(URL + share_suffix()))
    timer.daemon = True
    timer.start()
    subprocess.call([sys.executable, APP], cwd=BASE)


def main():
    if not os.path.exists(APP):
        alert("找不到 app.py：\n%s" % APP)
        return

    if not healthy():
        # sys.executable 即快捷方式所指向的解释器，无需硬编码 Python 路径。
        # DEVNULL 重定向保证 pythonw 下 app.py 的 print 不会因 stdout 为 None 报错。
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
        try:
            subprocess.Popen(
                [sys.executable, APP],
                cwd=BASE,
                creationflags=flags,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            alert("启动服务失败：\n%s" % exc)
            return

        for _ in range(30):
            if healthy():
                break
            time.sleep(0.5)
        else:
            alert("服务进程已启动，但 15 秒内未就绪。\n请稍后手动打开：%s" % (URL + share_suffix()))
            return

    webbrowser.open(URL + share_suffix())


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
    elif "--check" in sys.argv:
        print("healthy:", healthy())
    else:
        main()
