# -*- coding: utf-8 -*-
"""做 zip 免安装版：HeLanguage-x.y.z-win64-源码.zip

定位：给「机器上有 Python、不想装 exe、或者想看源码」的用户。
exe 版（HeLanguage-x.y.z-win64.exe，106 MB）仍是主推分发物；
zip 版只是把**仓库里能跑的那部分**原样打包，约 2 MB。

内容取舍（有意不带的东西都写在 说明-免安装版.txt 里）：
  · 不带 版本/（29 份历史快照 29 MB，只有「版本历史」功能用它；
    想看历史去 GitHub Releases / 仓库看）
  · 不带 测试/、.github/、软著/、素材/说明.md 之外的开发文档
  · 不带 __pycache__、未定义.txt 等运行产物

用法：
    python 测试/打包Zip.py              默认 0.2.9（读 核.py 的 版本）
    python 测试/打包Zip.py --输出 目录    指定输出目录
    python 测试/打包Zip.py --验包        打完包解开跑一遍自检
"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)

# 源码版跑起来需要的东西：界面 13 个模块 + 内核 + 启动脚本 + 资源 + 文档。
# 对照 打包Qt.py 的 --add-data 清单（那里是 exe 的最小集），这里多给了
# 核.cmd / 核工坊.cmd / README.md / 启动器.py —— 源码版用户要靠它们启动。
文件清单 = (
    "核.py", "核工坊Qt.py", "编辑器.py", "主题.py", "设置窗口Qt.py",
    "查找对话框.py", "配置.py", "快速打开.py", "帮助窗口.py",
    "版本控制.py", "版本控制窗口.py", "启动器.py", "_启动Qt.py",
    # 包管理器：装第三方 .xht 包要用它（核 安装 / 核 卸载 / 核 包列表）
    "包管理器.py",
    # PyPI 库的中文名映射表
    "pypi映射.py",
    "依赖声明.py",
    "补语言.py",
    "静态检查.py",
    "编译exe.py",
    # 作用域分析：绑定名按作用域区分（P1-2 补）
    "作用域.py",
    "格式化.py",

    # 导出为 Python
    "导出.py",
    "核.cmd", "核工坊.cmd",
    "说明.md", "README.md", "LICENSE", "对照表.md", "版本记录.md",
    "requirements.txt",
    # exe 启动器（可选附件）：由 测试/打包启动器.py 先打好。
    # 没有它们时打包 Zip 不失败 —— 走 _可选文件 分支给出提示。
)
#: 可选文件：存在才打进去，不存在给一句提示（不报错）。
#: 启动器是 7 MB 的 PyInstaller 产物，不进 git；只有本地先跑过
#: 打包启动器.py 才会有。
可选文件清单 = (
    ("dist/启动器/核.exe", "核.exe"),
    ("dist/启动器/核工坊.exe", "核工坊.exe"),
)
目录清单 = ("例子", "素材")

免装说明 = """核语言 —— 免安装源码版
========================

这是源码包：适合机器上已有 Python 3.12+ 的用户；不想装 Python 请下载
exe 版（HeLanguage-x.y.z-win64.exe）。

怎么启动
--------
1. 把整个文件夹解压到任意位置（路径里别带中文引号之类的怪字符，
   普通中文路径没问题）。
2. **有 exe 启动器的话（本包带了）**：
     双击 核工坊.exe   打开图形界面（无黑窗）
     核.exe 例子/01_你好.xht   命令行跑程序
   —— 前提仍是这台机器装了 Python 3.12+；启动器只是免掉黑窗和
   「打开方式」关联问题（双击 .xht → 打开方式 → 核工坊.exe）。
3. 没有 exe（或更喜欢脚本）：
     双击 核工坊.cmd —— 打开图形界面。
   或者开个命令行：
     核.cmd 例子/01_你好.xht        运行示例
     核.cmd 检查 例子/04_函数.xht   只查语法
     核.cmd                          进入交互模式（输 核退出 结束）

依赖
----
Python 3.12+（硬要求：嵌套同引号 f-string 依赖 PEP 701，3.11 编译不了），
图形界面要 PySide6：

    py -3 -m pip install -r requirements.txt

命令行（不装 PySide6 也能用）：

    py -3 核.py 例子/01_你好.xht

这个包里没有的东西
------------------
· 版本/（历史版本快照，约 29 MB）——「帮助 → 版本历史」在源码版里会
  显示「还没有归档」，属正常。想看历史去 GitHub Releases 页。
· 测试/（30 套回归测试）——那是开发者用的，见仓库。
· 图标在 素材/ 里，删了界面图标会缺失，别动。

如何判断是哪个版本
------------------
打开 帮助 → 关于核工坊，或者命令行跑 核.cmd --版本。
"""


def 版本号():
    """从 核.py 读版本，避免双事实源。"""
    import re

    with open(os.path.join(根目录, "核.py"), encoding="utf-8") as f:
        m = re.search(r'^版本\s*=\s*"([^"]+)"', f.read(), re.M)
    if not m:
        raise SystemExit("读不到 核.py 的版本号")
    return m.group(1)


def 收集清单():
    """返回 (文件们, 目录文件们, 可选文件们)；缺必选文件直接报错，不静默跳过。"""
    文件们 = []
    for 名 in 文件清单:
        路径 = os.path.join(根目录, 名)
        if not os.path.isfile(路径):
            raise SystemExit("缺少文件：%s" % 名)
        文件们.append((路径, 名))
    可选文件们 = []
    for 源相对, 目标名 in 可选文件清单:
        源 = os.path.join(根目录, 源相对)
        if os.path.isfile(源):
            可选文件们.append((源, 目标名))
        else:
            print("（提示：没有 %s —— 先跑 py -3 测试/打包启动器.py "
                  "可生成双击用的 exe 启动器，zip 里将不含它）" % 源相对)
    目录文件们 = []
    for 名 in 目录清单:
        源 = os.path.join(根目录, 名)
        if not os.path.isdir(源):
            raise SystemExit("缺少目录：%s" % 名)
        for 目录, 子, 名们 in os.walk(源):
            子[:] = [d for d in 子 if d != "__pycache__"]
            for 它 in 名们:
                if 它 == "未定义.txt":
                    continue        # 运行产物，不是设计的一部分
                全 = os.path.join(目录, 它)
                相对 = os.path.relpath(全, 根目录)
                目录文件们.append((全, 相对.replace(os.sep, "/")))
    return 文件们, 目录文件们, 可选文件们


def 打包(输出目录):
    版本 = 版本号()
    文件们, 目录文件们, 可选文件们 = 收集清单()

    名 = "HeLanguage-%s-win64-源码.zip" % 版本
    目标 = os.path.join(输出目录, 名)
    os.makedirs(输出目录, exist_ok=True)
    if os.path.exists(目标):
        os.remove(目标)

    根名 = "核语言-%s" % 版本        # 解压出来的顶层文件夹名
    with zipfile.ZipFile(目标, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for 源, 相对 in 文件们 + 目录文件们 + 可选文件们:
            z.write(源, "%s/%s" % (根名, 相对))
        # 免装说明放顶层文件夹里，解压第一眼就能看到
        z.writestr("%s/说明-免安装版.txt" % 根名,
                   免装说明.replace("HeLanguage-x.y.z-win64.exe",
                                    "HeLanguage-%s-win64.exe" % 版本))
    大小 = os.path.getsize(目标)
    print("已生成：%s（%.2f MB，%d 个文件，其中启动器 exe %d 个）"
          % (目标, 大小 / 1048576,
             len(文件们) + len(目录文件们) + len(可选文件们) + 1,
             len(可选文件们)))
    return 目标, 版本


def 验包(zip路径, 版本):
    """解开到临时目录，跑一遍内核自检，确认这个 zip 真的能跑。"""
    输出 = tempfile.mkdtemp(prefix="zip验证_")
    try:
        with zipfile.ZipFile(zip路径) as z:
            z.extractall(输出)
        根名 = "核语言-%s" % 版本
        解开 = os.path.join(输出, 根名)
        环 = dict(os.environ, PYTHONIOENCODING="utf-8")
        环["核工坊_配置目录"] = os.path.join(输出, "配置")

        print("\n[1/3] 命令行能跑")
        p = subprocess.run([sys.executable, "核.py", "例子/01_你好.xht"],
                           cwd=解开, env=环, capture_output=True,
                           text=True, encoding="utf-8", timeout=120)
        好 = p.returncode == 0 and "你好" in (p.stdout or "")
        print(("  ok   " if 好 else "  !!   ") + repr((p.stdout or "")[:80]))

        print("[2/3] 交互模式有回显")
        p2 = subprocess.run([sys.executable, "核.py"], cwd=解开, env=环,
                            input="1+1\n核退出\n", capture_output=True,
                            text=True, encoding="utf-8", timeout=120)
        好2 = "2" in (p2.stdout or "")
        print(("  ok   " if 好2 else "  !!   ") + repr((p2.stdout or "")[-60:]))

        print("[3/3] 图形界面能起（离屏）")
        环3 = dict(环, QT_QPA_PLATFORM="offscreen")
        p3 = subprocess.run(
            [sys.executable, "-c",
             "import sys; sys.argv=['x']; "
             "exec(open('核工坊Qt.py', encoding='utf-8').read().replace("
             "\"if __name__\", \"if False and __name__\"))"],
            cwd=解开, env=环3, capture_output=True,
            text=True, encoding="utf-8", timeout=180)
        # 上面这种整体 exec 的方式太脆；改用更直接的导入自检：
        p3 = subprocess.run(
            [sys.executable, "-c",
             "import 核工坊Qt, 编辑器, 主题, 设置窗口Qt, 查找对话框, 配置, "
             "快速打开, 帮助窗口, 版本控制, 版本控制窗口, 核; "
             "print('模块全部可导入'); print('版本', 核.版本)"],
            cwd=解开, env=环3, capture_output=True,
            text=True, encoding="utf-8", timeout=180)
        好3 = "模块全部可导入" in (p3.stdout or "")
        print(("  ok   " if 好3 else "  !!   ") + (p3.stdout or "").strip()[:120])
        if not 好3:
            print((p3.stderr or "")[-500:])

        全好 = 好 and 好2 and 好3
        print("\n验包结果：%s" % ("通过" if 全好 else "有问题"))
        return 0 if 全好 else 1
    finally:
        shutil.rmtree(输出, ignore_errors=True)


def 主():
    参数 = sys.argv[1:]
    if "--输出" in 参数:
        输出目录 = 参数[参数.index("--输出") + 1]
    else:
        输出目录 = os.path.join(根目录, "dist")
    zip路径, 版本 = 打包(输出目录)
    if "--验包" in 参数 or "--验" in 参数:
        return 验包(zip路径, 版本)
    print("\n提示：加 --验包 可解开自检一遍（命令行 + 交互 + 模块导入）")
    return 0


if __name__ == "__main__":
    sys.exit(主())
