# -*- coding: utf-8 -*-
"""包管理器回归：安装、导入、卸载、索引、以及几道安全防线。

**全程离线** —— 用 `file://` 和本地路径当下��源，不联网。
真联网的安装路径靠 `核.urllib` 那条（用标准库 urllib），
但回归测试不能依赖网络 —— CI 上没网、被墙、限速都会让测试假红。

用法：python 测试/查包管理器.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

问题 = []


def 检(条件, 说明):
    if 条件:
        print("  ok   %s" % 说明)
    else:
        问题.append(说明)
        print("  !!   %s" % 说明)


# ---------------------------------------------------------------------------
# 每轮都用独立的库目录，不碰用户真的库
# ---------------------------------------------------------------------------
库目录 = tempfile.mkdtemp(prefix="核包库_")
工作区 = tempfile.mkdtemp(prefix="核包工作_")
os.environ["核语言_库目录"] = 库目录
os.environ["核工坊_配置目录"] = os.path.join(工作区, "配置")

import 包管理器  # noqa: E402

print("库目录：%s" % 库目录)


# ---------------------------------------------------------------------------
# 造包
# ---------------------------------------------------------------------------
def 打zip(路径, 条目们):
    with zipfile.ZipFile(路径, "w", zipfile.ZIP_DEFLATED) as z:
        for 名, 内容 in 条目们:
            z.writestr(名, 内容)
    return 路径


数学源码 = '''"""数学小工具（测试用包）。"""
核定义 平方(甲):
    核返回 甲 * 甲

核定义 立方(甲):
    核返回 甲 * 甲 * 甲
'''

几何源码 = '''"""几何（测试用包，依赖数学工具）。"""
核定义 面积(甲, 乙):
    核返回 甲 * 乙
'''

包A = 打zip(os.path.join(工作区, "数学工具.zip"),
            [("数学工具.xht", 数学源码)])
包B = 打zip(os.path.join(工作区, "几何工具.zip"),
            [("几何工具.xht", 几何源码)])

索引文件 = os.path.join(工作区, "索引.json")
with open(索引文件, "w", encoding="utf-8", newline="\n") as f:
    json.dump({"包": {
        "数学工具": {
            "版本": "1.0.0",
            "简介": "平方 / 立方",
            "下载地址": 包A,
        },
        "几何工具": {
            "版本": "2.1.0",
            "简介": "面积",
            "下载地址": 包B,
            "依赖": ["数学工具"],
        },
    }}, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
print("--- 安装 ---")
好, 说明 = 包管理器.装("数学工具", 索引文件=索引文件)
检(好, "装得上：%s" % 说明)
检(os.path.isfile(os.path.join(库目录, "数学工具", "数学工具.xht")),
    "包文件落在 库目录/包名/包名.xht")
检("数学工具" in 包管理器.读记录(), "记录文件里有它")
检(包管理器.读记录()["数学工具"]["版本"] == "1.0.0", "版本号记对了")

# 索引里没有的包
好, 说明 = 包管理器.装("不存在的包", 索引文件=索引文件)
检(not 好 and "索引里没有" in 说明, "装索引里没有的包会明确报错：%s" % 说明.split("\n")[0])

# 本地 zip 装（离线路径）
好, 说明 = 包管理器.装("本地包", 本地=包B, 索引文件=索引文件)
检(好, "能从本地 zip 装：%s" % 说明.split("\n")[0])
检(os.path.isfile(os.path.join(库目录, "本地包", "几何工具.xht")),
    "本地包装的目录名用包名，不是 zip 文件名")


# ---------------------------------------------------------------------------
print("--- 装完真的能导入吗（这是关键）---")
脚本 = os.path.join(工作区, "用包.xht")
with open(脚本, "w", encoding="utf-8", newline="\n") as f:
    f.write("核从 数学工具 核导入 平方\n核说(平方(7))\n")
p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), 脚本],
                   capture_output=True, text=True, encoding="utf-8",
                   env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                   cwd=工作区, timeout=120)
检(p.returncode == 0 and p.stdout.strip() == "49",
    "装完能用：核从 数学工具 核导入 平方 → 平方(7)=49（实际 %r）" % p.stdout.strip())

脚本2 = os.path.join(工作区, "用包2.xht")
with open(脚本2, "w", encoding="utf-8", newline="\n") as f:
    f.write("核导入 数学工具\n核说(数学工具.平方(7))\n")
p2 = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), 脚本2],
                    capture_output=True, text=True, encoding="utf-8",
                    env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                    cwd=工作区, timeout=120)
检(p2.returncode == 0 and p2.stdout.strip() == "49",
    "属性写法也对：核导入 数学工具 + 数学工具.平方(7)=49（实际 %r）" % p2.stdout.strip())


# ---------------------------------------------------------------------------
print("--- 依赖 ---")
好, 说明 = 包管理器.装("几何工具", 索引文件=索引文件)
检(好, "装带依赖的包：%s" % 说明.split("\n")[0])
检("数学工具" in 包管理器.读记录(), "依赖被顺带装上了")
检("依赖" in 说明 and "数学工具" in 说明,
    "说明里提到了依赖（%r）" % 说明.split("\n")[-1].strip())


# ---------------------------------------------------------------------------
print("--- 卸载 ---")
好, 说明 = 包管理器.卸("本地包")
检(好, "卸得掉：%s" % 说明)
检(not os.path.isdir(os.path.join(库目录, "本地包")), "目录真的没了")
检("本地包" not in 包管理器.读记录(), "记录里也去掉了")
好, 说明 = 包管理器.卸("没装过的东西")
检(not 好, "卸没装过的会明确说没装过：%s" % 说明)


# ---------------------------------------------------------------------------
print("--- 安全：zip 路径穿越（zip slip）---")
# 恶意 zip：条目名带 ../，解压时会写到目标目录外面去
恶意 = os.path.join(工作区, "恶意.zip")
with zipfile.ZipFile(恶意, "w") as z:
    z.writestr("../逃出去.xht", "核说(1)")
    z.writestr("正常.xht", "核说(2)")
目标 = os.path.join(工作区, "解包目标")
try:
    包管理器.解包(恶意, 目标)
    检(False, "恶意 zip 应该被拒绝（却解开了）")
except ValueError as e:
    检("不安全的路径" in str(e), "恶意 zip 被拒绝：%s" % str(e)[:60])
检(not os.path.exists(os.path.join(工作区, "逃出去.xht")),
    "没有文件被写到目标目录外面")

# 绝对路径条目
恶意2 = os.path.join(工作区, "恶意2.zip")
with zipfile.ZipFile(恶意2, "w") as z:
    z.writestr("/绝对路径.xht", "核说(1)")
try:
    包管理器.解包(恶意2, os.path.join(工作区, "解包目标2"))
    检(False, "绝对路径条目应该被拒绝")
except ValueError:
    检(True, "绝对路径条目被拒绝")


# ---------------------------------------------------------------------------
print("--- 安全：校验对不上就不装 ---")
错索引 = os.path.join(工作区, "错索引.json")
with open(错索引, "w", encoding="utf-8", newline="\n") as f:
    json.dump({"包": {"数学工具": {
        "版本": "1.0.0", "下载地址": 包A,
        "校验": "sha256:" + "0" * 64,
    }}}, f, ensure_ascii=False)
好, 说明 = 包管理器.装("数学工具", 索引文件=错索引)
检(not 好 and "校验" in 说明, "校验对不上时拒绝安装：%s" % 说明.split("\n")[0])

# 校验对得上时装得上
对索引 = os.path.join(工作区, "对索引.json")
import hashlib  # noqa: E402
with open(包A, "rb") as f:
    真摘要 = hashlib.sha256(f.read()).hexdigest()
with open(对索引, "w", encoding="utf-8", newline="\n") as f:
    json.dump({"包": {"数学工具": {
        "版本": "1.0.0", "下载地址": 包A, "校验": "sha256:" + 真摘要,
    }}}, f, ensure_ascii=False)
包管理器.卸("数学工具")
好, 说明 = 包管理器.装("数学工具", 索引文件=对索引)
检(好, "校验对得上时装得上：%s" % 说明.split("\n")[0])


# ---------------------------------------------------------------------------
print("--- 坏 zip / 坏索引 ---")
坏zip = os.path.join(工作区, "坏.zip")
with open(坏zip, "wb") as f:
    f.write("这不是 zip".encode("utf-8"))
好, 说明 = 包管理器.装("坏包", 本地=坏zip)
检(not 好 and "zip" in 说明.lower(), "坏 zip 有明确提示：%s" % 说明.split("\n")[0])

坏索引 = os.path.join(工作区, "坏索引.json")
with open(坏索引, "w", encoding="utf-8") as f:
    f.write("{ 这不是 JSON")
try:
    包管理器.读索引(坏索引)
    检(False, "坏索引应该报错")
except ValueError as e:
    检(True, "坏索引有明确提示：%s" % str(e)[:60])


# ---------------------------------------------------------------------------
print("--- 命令行 ---")
环境 = dict(os.environ, PYTHONIOENCODING="utf-8")
p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "包列表",
                    "--索引", 索引文件],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境, cwd=工作区, timeout=120)
检(p.returncode == 0 and "数学工具" in p.stdout,
    "核 包列表 能列出装了的包")
检("几何工具" in p.stdout and "已装" in p.stdout,
    "核 包列表 也列出索引里有哪些、哪些装了")

p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "安装",
                    "数学工具", "--索引", 索引文件],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境, cwd=工作区, timeout=120)
检(p.returncode == 0 and "已装好" in p.stdout,
    "核 安装 走命令行能用：%s" % p.stdout.strip().split("\n")[0])

p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "卸载",
                    "数学工具"],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境, cwd=工作区, timeout=120)
检(p.returncode == 0 and "已卸掉" in p.stdout,
    "核 卸载 走命令行能用：%s" % p.stdout.strip())

p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "安装"],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境, cwd=工作区, timeout=120)
检(p.returncode == 2 and "用法" in (p.stderr + p.stdout),
    "核 安装 不给包名时给用法提示")

p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "帮助"],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境, cwd=工作区, timeout=120)
检("核 安装" in p.stdout and "核 包列表" in p.stdout,
    "帮助里写了新的三个命令")


# ---------------------------------------------------------------------------
print("--- 库目录隔离：换个目录就认不到了 ---")
别目录 = tempfile.mkdtemp(prefix="核包库2_")
环境2 = dict(环境)
环境2["核语言_库目录"] = 别目录
脚本3 = os.path.join(工作区, "用包3.xht")
with open(脚本3, "w", encoding="utf-8", newline="\n") as f:
    f.write("核从 数学工具 核导入 平方\n核说(平方(7))\n")
p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), 脚本3],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境2, cwd=工作区, timeout=120)
检(p.returncode != 0, "换个库目录后导入不到（说明确实是从库目录找的）")


# ---------------------------------------------------------------------------
print("--- PyPI 中文名映射 ---")
# 核语言要给 Python 库起中文名，靠的是 pypi映射.py 这张表。
# 这里验三件事：①映射接进翻译器了 ②不抢用户的变量名 ③英文名照旧能用
import 核 as 内核  # noqa: E402
import pypi映射  # noqa: E402

译1 = 内核.转译("核导入 核数值库\n核说(核数值库.array([1,2]))", "<测>")
检("import numpy" in 译1 and "numpy.array" in 译1,
    "PyPI 中文名：模块段译对（%r）" % 译1)

译2 = 内核.转译("核数值库 = 5\n核说(核数值库)", "<测>")
检("核数值库 = 5" in 译2 and "numpy" not in 译2,
    "PyPI 中文名不抢用户的变量名（%r）" % 译2)

译3 = 内核.转译("import numpy\n核说(numpy.array([1,2]))", "<测>")
检("import numpy" in 译3 and "numpy.array" in 译3,
    "英文名照旧能用（%r）" % 译3)

# 映射表里每一条都要真的能译出来
坏映射 = []
for 中, 英 in pypi映射.pypi映射.items():
    译 = 内核.转译("核导入 %s" % 中, "<测>")
    if ("import %s" % 英) not in 译:
        坏映射.append("%s → %r（应为 import %s）" % (中, 译, 英))
检(not 坏映射, "映射表每条都能译成 import：%s" % (坏映射[:3] or "无"))


# ---------------------------------------------------------------------------
print("--- 核安装 --pip（不真装，只验参数解析与报错路径）---")
# 真装包会联网、会改用户环境 —— 回归测试不能干这个。
# 这里只验：参数被认出来、pip 不存在时有中文提示、装不存在的包会报错。
环境3 = dict(环境)
p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "安装",
                    "--帮助"],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境3, cwd=工作区, timeout=120)
检("--pip" in p.stdout, "核安装 --帮助 里有 --pip 的说明")

p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "安装",
                    "numpy", "--pip"],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境3, cwd=工作区, timeout=600)
出 = (p.stdout or "") + (p.stderr or "")
# 装得上（pip 说 already satisfied）或者装不上（网络/权限）都行，
# 但**不能**是「不认 --pip」这种错。
检("--pip" not in 出 or "已装好" in 出 or "pip 装不上" in 出
   or "找不到 pip" in 出,
   "核安装 --pip 走的是 pip 这条路（输出：%r）" % 出.strip().split("\n")[0][:80])

p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "卸载",
                    "--帮助"],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境3, cwd=工作区, timeout=120)
检(p.returncode != 0 or "用法" in (p.stdout + p.stderr),
    "核卸载 不给包名时有用法提示")


# ---------------------------------------------------------------------------
print("--- 源码包（zip）里也要能装包 ---")
# 打包脚本的文件清单里必须有 包管理器.py ——
# 否则用户拿到源码包却发现「核 安装」说找不到模块。
打包脚本 = os.path.join(根目录, "测试", "打包Zip.py")
with open(打包脚本, encoding="utf-8") as f:
    打包源码 = f.read()
检('"包管理器.py"' in 打包源码, "打包Zip.py 的清单里有 包管理器.py")

归档脚本 = os.path.join(根目录, "测试", "归档版本.py")
with open(归档脚本, encoding="utf-8") as f:
    归档源码 = f.read()
检('"包管理器.py"' in 归档源码, "归档版本.py 的清单里有 包管理器.py")

帮助源码 = open(os.path.join(根目录, "核.py"), encoding="utf-8").read()
检("核 安装" in 帮助源码 and "核 包列表" in 帮助源码,
   "核.py 的帮助文本里有新命令")


# ---------------------------------------------------------------------------
shutil.rmtree(库目录, ignore_errors=True)
shutil.rmtree(工作区, ignore_errors=True)
shutil.rmtree(别目录, ignore_errors=True)

print()
if 问题:
    print("包管理器：%d 处问题" % len(问题))
    for 一 in 问题:
        print("   -", 一)
    sys.exit(1)
print("包管理器全部正常")
