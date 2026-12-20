# -*- coding: utf-8 -*-
"""核工坊 打包入口（同时充当内核解释器）。

两种身份：
  1. 双击 / 无参数      → 打开图形界面
  2. 核工坊.exe --内核 文件.xht
     → 不打开界面，直接在进程内转译并执行 .xht，行为等同 `python 核.py 文件.xht`

第 2 种身份是打包版的关键：exe 里已经内置了 核.py，运行用户程序时
就重新调用自己，因此**不需要目标机器安装 Python**。
"""

import os
import sys
from 异常边界 import 可恢复异常


def _资源目录():
    """PyInstaller 单文件模式下，资源被解到 sys._MEIPASS。"""
    基 = getattr(sys, "_MEIPASS", None)
    if 基:
        return 基
    return os.path.dirname(os.path.abspath(__file__))


def 准备路径():
    基 = _资源目录()
    for 子 in ("", "素材", "例子"):
        目录 = os.path.join(基, 子) if 子 else 基
        if os.path.isdir(目录) and 目录 not in sys.path:
            sys.path.insert(0, 目录)
    return 基


#: 作为内核被调用时使用的参数名。
内核参数 = "--内核"

#: 内核被调用时，告诉 核工坊 用哪种方式宿主运行。
环境标记 = "核_EXE_内核"


def 主():
    准备路径()
    参数 = sys.argv[1:]

    if 参数 and 参数[0] == 内核参数:
        import 核

        # **走 主入口()，不是 命令行()**：主入口 会先做 准备输出()/准备输入()。
        # 打包成 exe 后 stdin/stdout 跟随系统代码页（gbk），而核工坊是按
        # UTF-8 读写管道的 —— 绕过那一步，用户在界面里输入的「小明」
        # 会变成「灏忔槑」，程序打印的中文也会变成乱码。
        # （Qt 入口 _启动Qt.py 一直是这么做的，这里与它对齐；
        #  运行文件() 内部也会再调一次，那两步可重入，没有副作用。）
        sys.argv = ["核"] + 参数[1:]
        return 核.主入口()

    if 参数 and 参数[0] == "--自检":
        return _自检拖放()

    if 参数 and 参数[0] == "--自检界面":
        return _自检界面(参数[1:])

    import 核工坊

    # 显式导入一次，让 PyInstaller 的静态分析能把它打进 exe
    for 模块名 in ("拖放", "圆角", "设置窗口", "配置"):
        try:
            __import__(模块名)
        except ImportError:
            pass

    核工坊.宿主EXE = os.path.abspath(sys.executable) if getattr(sys, "frozen", False) else None
    return 核工坊.启动(参数)


def _不覆盖的名字(目录, 名):
    """自检产物不覆盖同目录下用户已有的同名文件。"""
    路径 = os.path.join(目录, 名)
    if not os.path.exists(路径):
        return 路径
    基, 后 = os.path.splitext(名)
    序 = 2
    while True:
        候选 = os.path.join(目录, "%s_%d%s" % (基, 序, 后))
        if not os.path.exists(候选):
            return 候选
        序 += 1


def _自检界面(参数):
    """让打包后的 exe 自己截自己的图并写出自检报告。

    用法：核工坊.exe --自检界面 [输出目录]

    为什么要这么做：外部截图工具要么抓不到 DWM 绘制的标题栏
    （PrintWindow），要么会被别的窗口盖住（屏幕抓取），
    反复造成「图标/主题没生效」的误判。窗口自己截图则所见即所得。
    """
    import json
    import time

    import 核工坊

    输出目录 = 参数[0] if 参数 else os.path.dirname(os.path.abspath(sys.executable))
    os.makedirs(输出目录, exist_ok=True)

    窗口 = 核工坊.主窗口()
    根 = 窗口.根
    # 等到欢迎页图标确实加载出来（打包版冷启动较慢），否则报告会误报「无图标」
    截止 = time.time() + 10
    while time.time() < 截止:
        根.update()
        time.sleep(0.05)
        if getattr(窗口, "欢迎图", None) is not None:
            break
    for _ in range(20):
        根.update()
        time.sleep(0.02)

    # --截图 模式：打开示例文件并运行，好让文档配图里有真实内容。
    # 窗口自己截图，不受其它窗口遮挡影响。
    if "--截图" in 参数:
        样例 = os.path.join(核工坊.这里, "例子", "03_容器与函数.xht")
        if os.path.exists(样例):
            窗口.对照变量.set(True)
            窗口._显示对照表()
            窗口.打开(样例)
            for _ in range(30):
                根.update()
                time.sleep(0.02)
            窗口.运行()
            截止 = time.time() + 12
            while time.time() < 截止:
                根.update()
                time.sleep(0.02)
                if 窗口.进程 is None:
                    break
            for _ in range(20):
                根.update()
                time.sleep(0.03)

    # 若欢迎图缺失，直接把失败原因记进报告，便于定位（打包后没有控制台可看）
    欢迎失败 = ""
    if getattr(窗口, "欢迎图", None) is None:
        try:
            import traceback

            import tkinter as tk

            tk.PhotoImage(file=核工坊.图标PNG, master=根)
            欢迎失败 = "PhotoImage 能加载，但窗口里没有欢迎图"
        except 可恢复异常:
            欢迎失败 = "加载图标失败：" + traceback.format_exc().splitlines()[-1]

    报告 = {
        "运行方式": "打包 exe" if getattr(sys, "frozen", False) else "源码",
        "界面版本": _内核版本(),
        "配置目录": 核工坊.配置目录(),
        "默认项目目录": 核工坊.默认项目目录(),
        "实际项目目录": 窗口.项目目录,
        "工具栏": [b.文本 for b in 窗口.按钮集],
        "左条": list(窗口.左按钮),
        "有设置对话框": hasattr(窗口, "打开设置"),
        "欢迎图": getattr(窗口, "欢迎图", None) is not None,
        "图标PNG存在": os.path.exists(核工坊.图标PNG),
        "欢迎失败原因": 欢迎失败,
        "主题": 窗口.主题["名"],
    }

    # 逐个主题截图：窗口自己抓自己，不受其它窗口影响
    图集 = {}
    for 主题名 in ("深色", "浅色"):
        窗口.换主题(主题名)
        # 换主题会重建控件，先充分刷新到布局稳定，再交给 _截自己
        for _ in range(60):
            根.update()
            time.sleep(0.03)
        time.sleep(0.4)
        路径 = _不覆盖的名字(输出目录, "自检_%s.png" % 主题名)
        图集[主题名] = _截自己(窗口, 路径)

    报告["截图"] = 图集
    报告路径 = _不覆盖的名字(输出目录, "自检报告.json")
    with open(报告路径, "w", encoding="utf-8") as f:
        json.dump(报告, f, ensure_ascii=False, indent=2)

    print("自检报告已写入：%s" % 报告路径)
    print(json.dumps(报告, ensure_ascii=False, indent=2))
    窗口.销毁()
    return 0


def _截自己(窗口, 输出):
    """在窗口自己的进程里截图。

    先把窗口移到屏幕左上角，再用 PrintWindow 抓；PrintWindow 对
    普通控件足够，配合窗口自绘的标题栏，能反映真实观感。
    """
    import ctypes
    import time
    from ctypes import wintypes

    根 = 窗口.根
    try:
        u = ctypes.windll.user32
        # 64 位下 HWND 是指针宽度：不声明 restype 时 ctypes 按 c_int 返回，
        # 高 32 位被截掉，后面的 SetWindowPos/PrintWindow 拿到的是个假句柄。
        u.GetParent.argtypes = [wintypes.HWND]
        u.GetParent.restype = wintypes.HWND
        u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.GetWindowRect.restype = wintypes.BOOL
        u.GetWindowDC.argtypes = [wintypes.HWND]
        u.GetWindowDC.restype = ctypes.c_void_p
        u.PrintWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.UINT]
        u.PrintWindow.restype = wintypes.BOOL
        u.ReleaseDC.argtypes = [wintypes.HWND, ctypes.c_void_p]
        u.ReleaseDC.restype = ctypes.c_int
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.SetForegroundWindow.restype = wintypes.BOOL
        u.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, ctypes.c_uint,
        ]
        # GDI 的 HDC/HBITMAP 也是指针宽度。不声明 argtypes/restype 时
        # ctypes 按 c_int 处理，64 位下句柄可能被截断，PrintWindow 拿到的
        # 是一个无效 DC —— 自检截图会随机变成黑图或直接失败。
        g = ctypes.windll.gdi32
        g.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
        g.CreateCompatibleDC.restype = ctypes.c_void_p
        g.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        g.CreateCompatibleBitmap.restype = ctypes.c_void_p
        g.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        g.SelectObject.restype = ctypes.c_void_p
        g.DeleteObject.argtypes = [ctypes.c_void_p]
        g.DeleteObject.restype = wintypes.BOOL
        g.DeleteDC.argtypes = [ctypes.c_void_p]
        g.DeleteDC.restype = wintypes.BOOL
        g.GetDIBits.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, wintypes.UINT,
            ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT,
        ]
        g.GetDIBits.restype = ctypes.c_int
        根.attributes("-topmost", True)
        根.geometry("+0+0")
        根.update()
        句柄 = u.GetParent(根.winfo_id())
        # 必须带 SWP_NOSIZE，否则 SetWindowPos 会把窗口缩到最小尺寸（曾经截出 144x40）
        u.SetWindowPos(
            wintypes.HWND(句柄), wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0040
        )
        u.SetForegroundWindow(句柄)
        # 等窗口确实完成布局：尺寸稳定下来再截，否则会截到 144x40 这种半成品
        上次 = None
        for _ in range(80):
            根.update()
            time.sleep(0.05)
            矩形 = wintypes.RECT()
            u.GetWindowRect(句柄, ctypes.byref(矩形))
            现在 = (矩形.right - 矩形.left, 矩形.bottom - 矩形.top)
            if 现在 == 上次 and 现在[0] > 300 and 现在[1] > 300:
                break
            上次 = 现在

        矩形 = wintypes.RECT()
        u.GetWindowRect(句柄, ctypes.byref(矩形))
        宽 = 矩形.right - 矩形.left
        高 = 矩形.bottom - 矩形.top

        from PIL import Image

        # 两种抓法都试：桌面抓取对主题切换最即时，但多显示器/DPI 缩放下
        # 坐标会偏；PrintWindow 坐标准，但拿的是窗口缓存。
        # 先强制重绘，再用 PrintWindow 取完整窗口内容，拿到的就是当前配色。
        根.update_idletasks()
        根.update()
        time.sleep(0.25)

        屏幕 = u.GetWindowDC(句柄)
        内存 = None
        位图 = None
        旧位图 = None
        try:
            if not 屏幕:
                raise OSError("拿不到窗口 DC")
            内存 = g.CreateCompatibleDC(屏幕)
            if not 内存:
                raise OSError("拿不到内存 DC")
            位图 = g.CreateCompatibleBitmap(屏幕, 宽, 高)
            if not 位图:
                raise OSError("创建兼容位图失败")
            旧位图 = g.SelectObject(内存, 位图)
            u.PrintWindow(句柄, 内存, 2)  # PW_RENDERFULLCONTENT

            class 头(ctypes.Structure):
                _fields_ = [
                    ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD),
                ]

            信息 = 头()
            信息.biSize = ctypes.sizeof(头)
            信息.biWidth = 宽
            信息.biHeight = -高
            信息.biPlanes = 1
            信息.biBitCount = 32
            缓冲 = ctypes.create_string_buffer(宽 * 高 * 4)
            g.GetDIBits(
                内存, 位图, 0, 高,
                ctypes.cast(缓冲, ctypes.c_void_p),
                ctypes.cast(ctypes.byref(信息), ctypes.c_void_p),
                0,
            )
            Image.frombuffer(
                "RGBA", (宽, 高), 缓冲, "raw", "BGRA", 0, 1
            ).convert("RGB").save(输出)
        finally:
            # 位图还选在内存 DC 里时直接 DeleteObject 会失败（对象仍被占用），
            # 必须先选回旧对象再删；所有句柄都在同一处释放，前面任一步抛错
            # 也不会漏掉已拿到的 DC/位图，窗口也不会一直卡在置顶状态。
            if 内存 and 旧位图:
                g.SelectObject(内存, 旧位图)
            if 位图:
                g.DeleteObject(位图)
            if 内存:
                g.DeleteDC(内存)
            if 屏幕:
                u.ReleaseDC(句柄, 屏幕)
            根.attributes("-topmost", False)
        return {"路径": 输出, "宽": 宽, "高": 高}
    except 可恢复异常 as e:  # noqa: BLE001
        return {"错误": "%s: %s" % (type(e).__name__, e)}


def _自检拖放():
    """在进程内模拟一次文件拖入，验证拖放链路是否打通（打包后也可用）。

    用法：核工坊.exe --自检 <某个.xht 路径>
    """
    import ctypes
    import time
    from ctypes import wintypes

    import 核工坊

    class DROPFILES(ctypes.Structure):
        _fields_ = [
            ("pFiles", wintypes.DWORD),
            ("pt", wintypes.POINT),
            ("fNC", wintypes.BOOL),
            ("fWide", wintypes.BOOL),
        ]

    窗口 = 核工坊.主窗口()
    根 = 窗口.根
    for _ in range(40):
        根.update()
        time.sleep(0.02)

    # 拖放是延迟注册的（窗口句柄要等布局稳定）；这里等到确实注册上再发消息，
    # 否则会误判成「拖放失效」。
    import 拖放 as _拖放

    for _ in range(150):
        根.update()
        if getattr(窗口, "_拖放就绪", False) or _拖放._已启用:
            break
        time.sleep(0.02)
    根.update()
    if not _拖放._已启用:
        print("拖放自检：失败（窗口过程未注册）")
        根.destroy()
        return 1

    目标 = sys.argv[2] if len(sys.argv) > 2 else os.path.join(基目录(), "例子", "02_条件与循环.xht")

    u = ctypes.WinDLL("user32")
    k = ctypes.WinDLL("kernel32")
    # 同 _截自己：HWND 在 64 位下不能按默认 c_int 返回。
    u.GetParent.argtypes = [wintypes.HWND]
    u.GetParent.restype = wintypes.HWND
    u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.SendMessageW.restype = wintypes.LPARAM
    k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k.GlobalAlloc.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    k.GlobalUnlock.restype = wintypes.BOOL

    尺寸 = ctypes.sizeof(DROPFILES)
    头 = ctypes.create_string_buffer(尺寸)
    ctypes.memmove(头, ctypes.byref(DROPFILES(pFiles=尺寸, fWide=1)), 尺寸)

    # 用一个「尚未打开」的文件来验证：若拿已打开的文件发拖放消息，
    # 打开逻辑会复用现有标签、文档数不变，看起来像拖放失败。
    前 = len(窗口.文档集)
    已打开路径 = {os.path.normcase(os.path.abspath(d.文件路径)) for d in 窗口.文档集 if d.文件路径}
    自造文件 = None
    if os.path.normcase(os.path.abspath(目标)) in 已打开路径:
        # **造出来的临时文件要放 %TEMP%，不能放 例子/ 旁边**（本轮修）。
        # 以前这里写的是 os.path.dirname(目标)，也就是源码目录下的 例子/：
        # 自检跑一次就在用户的例子文件夹里留一个「拖放自检_另一个.xht」，
        # 打包版则落在解包临时目录（倒无所谓，但源码版是实打实地脏仓库）。
        # 现在放临时目录，并且结束前删掉。
        import tempfile

        # 临时名也必须唯一：固定叫「拖放自检_另一个.xht」时，
        # %TEMP% 里恰好有同名用户文件就会被 open("w") 截断，
        # 自检结束还会把它删掉。mkstemp 每次生成新名字，只删自己这座。
        自造文件 = None
        try:
            文件号, 自造文件 = tempfile.mkstemp(
                prefix="拖放自检_", suffix=".xht",
                dir=tempfile.gettempdir(),
            )
            with os.fdopen(文件号, "w", encoding="utf-8") as f:
                f.write('核说（"拖放自检"）\n')
            目标 = 自造文件
        except OSError:
            if 自造文件 is not None:
                try:
                    os.remove(自造文件)
                except OSError:
                    pass
            自造文件 = None
    # **只分配一块**：以前先把 目标 打包装箱，万一上面改成了自造文件，
    # 又打一次包 —— 前一个 GlobalAlloc 句柄既没人用也没人 GlobalFree，
    # 每次自检就漏一块系统内存。现在目标定下来之后才分配。
    块 = 头.raw + 目标.encode("utf-16-le") + b"\x00\x00"
    句柄 = k.GlobalAlloc(0x0042, len(块))
    指针 = k.GlobalLock(句柄)
    ctypes.memmove(指针, 块, len(块))
    k.GlobalUnlock(句柄)  # 解锁后再发消息；DragFinish（接收方）负责释放句柄
    u.SendMessageW(u.GetParent(根.winfo_id()), 0x0233, wintypes.WPARAM(句柄), 0)
    for _ in range(200):
        根.update()
        time.sleep(0.02)
        if len(窗口.文档集) > 前:
            break
    成功 = len(窗口.文档集) > 前
    print("拖放自检：%s" % ("通过" if 成功 else "失败"))
    print("  目标：%s" % 目标)
    print("  打开后文档数：%d" % len(窗口.文档集))
    根.destroy()
    if 自造文件:
        # 文档里已经读进内存了，磁盘上这份临时文件可以删
        try:
            os.remove(自造文件)
        except OSError:
            pass
    return 0 if 成功 else 1


def _内核版本():
    try:
        import 核

        return 核.版本
    except 可恢复异常:  # noqa: BLE001
        return "未知"


def 基目录():
    return _资源目录()


if __name__ == "__main__":
    sys.exit(主())
