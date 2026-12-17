# -*- coding: utf-8 -*-
"""包管理器回归：安装、导入、卸载、索引、以及几道安全防线。

**全程离线** —— 用 `file://` 和本地路径当下载源，不联网。
真联网的安装路径靠 `核.urllib` 那条（用标准库 urllib），
但回归测试不能依赖网络 —— CI 上没网、被墙、限速都会让测试假红。

用法：python 测试/查包管理器.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
sys.path.insert(0, 根目录)

from 测试工具 import 检查器, 临时目录  # noqa: E402

验 = 检查器("查包管理器")

问题 = []


def 检(条件, 说明):
    return 验.检(条件, 说明)


# ---------------------------------------------------------------------------
# 每轮都用独立的库目录，不碰用户真的库
# ---------------------------------------------------------------------------
库目录 = 临时目录(prefix="核包库_")
工作区 = 临时目录(prefix="核包工作_")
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

# 0.2 时期的单文件包是 库/工具.xht，不是 库/工具/ 目录。
# 只查目录会把它跳过、却照样抹掉记录，文件仍然能被导入。
_旧包 = "旧单文件包"
_旧路径 = os.path.join(库目录, _旧包 + ".xht")
with open(_旧路径, "w", encoding="utf-8") as f:
    f.write("核说(1)\n")
包管理器.写记录(dict(包管理器.读记录(), **{_旧包: {"版本": "0.2"}}))
好, 说明 = 包管理器.卸(_旧包)
检(好, "0.2 单文件包能卸掉：%s" % 说明)
检(not os.path.exists(_旧路径), "0.2 单文件包的 .xht 文件真的删了")
检(_旧包 not in 包管理器.读记录(), "0.2 单文件包的记录也清了")

# 目录删不掉时不能「假卸载」：rmtree(ignore_errors=True) 会把失败吞掉，
# 以前照样抹掉记录、回一句「已卸掉」—— 文件还在库里，`核导入` 仍然成功，
# 而 `核 列表` 里已经没有它了，两处口径对不上。
_占名 = "占位包"
_占点 = os.path.join(库目录, _占名)
包管理器._确保目录(_占点)
包管理器.写记录(dict(包管理器.读记录(), **{_占名: {"版本": "1.0.0"}}))
_锁 = open(os.path.join(_占点, "锁.txt"), "w")
_锁.write("占住")
_锁.flush()
好, 说明 = 包管理器.卸(_占名)
检(not 好 and "删不掉" in 说明, "目录被占用时明确报失败：%s" % 说明.split("\n")[0])
检(_占名 in 包管理器.读记录(), "删不掉时记录**不能**被抹掉")
检(os.path.isdir(_占点), "删不掉时目录当然还在")
_锁.close()
好, 说明 = 包管理器.卸(_占名)
检(好, "放开占用后能正常卸掉：%s" % 说明)
检(not os.path.isdir(_占点) and _占名 not in 包管理器.读记录(),
   "卸掉之后目录与记录一起清干净")


print("--- 安全：卸载不能穿过目录联接（junction）---")
# Windows 的目录联接不是符号链接：`os.path.islink` 返回 False，
# `shutil.rmtree` 却会把它当普通目录跟进去删目标内容。若库目录里
# 有人用联接指向自己的开发目录，一条 `核 卸载` 就能删掉源码。
_联真身 = os.path.join(工作区, "联接真身")
os.makedirs(_联真身, exist_ok=True)
_重要 = os.path.join(_联真身, "重要.txt")
with open(_重要, "w", encoding="utf-8") as f:
    f.write("不能删我")

def _建目录联接(链接, 目标):
    """建一个指向目标的目录联接/符号链接；建不了返回 False。"""
    if sys.platform == "win32":
        r = subprocess.run(
            ["cmd", "/c", "mklink", "/J", 链接, 目标],
            capture_output=True, text=True)
        return r.returncode == 0
    try:
        os.symlink(目标, 链接, target_is_directory=True)
        return True
    except OSError:
        return False

_联包 = "联接包"
_联点 = os.path.join(库目录, _联包)
if _建目录联接(_联点, _联真身):
    检(包管理器._是链接或联接(_联点), "能识别目录联接")
    检(os.path.isdir(_联点), "联接在系统眼里仍像普通目录")
    好, 说明 = 包管理器.卸(_联包)
    检(好, "带联接的包能卸掉：%s" % 说明)
    检(not os.path.lexists(_联点), "只删了联接本身，名字没了")
    检(os.path.isfile(_重要), "联接指向的目标目录内容原样还在")
else:
    print("  -- 当前系统建不了目录联接，跳过（符号链接需要额外权限）")

# 断掉的联接：目标目录被删后，链接本身还在。isdir/isfile 都返回 False，
# 旧代码会把它当成「没装过」——记录抹了、链接还留在库里。
_断真身 = os.path.join(工作区, "断联目标")
os.makedirs(_断真身, exist_ok=True)
_断包 = "断联包"
_断点 = os.path.join(库目录, _断包)
if _建目录联接(_断点, _断真身):
    os.rmdir(_断真身)          # 目标没了，联接变成断链
    检(os.path.lexists(_断点) and not os.path.isdir(_断点),
       "断链仍然存在于库目录（前提成立）")
    好, 说明 = 包管理器.卸(_断包)
    检(好 and not os.path.lexists(_断点),
       "断掉的联接也能卸掉、且只摘链接：%s" % 说明)

# 安装侧：同名位置是联接时拒绝覆盖。否则 os.replace 会把联接挪去
# `.旧`，装完再删 `.旧` —— 即便删得安全，用户「改源码立即生效」的
# 开发目录也已经悄悄换成了固定版本，后续修改白做。
_装联包 = "装联包"
_装联点 = os.path.join(库目录, _装联包)
if _建目录联接(_装联点, _联真身):
    好, 说明 = 包管理器.装(_装联包, 本地=包A)
    检(not 好 and "链接/目录联接" in 说明,
       "同名位置是联接时拒绝安装：%s" % 说明.split("\n")[0])
    检(os.path.isfile(_重要), "拒绝安装没有动联接指向的目标内容")
    包管理器._删目录树(_装联点)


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

# Windows 上不能当文件名的字符：`名字:流名` 是 NTFS 备用数据流
# （解出来是个资源管理器里看不见的文件），`*` `?` 之类写入必失败。
# Linux 上打的包偶尔真的带这些字符，整包拒掉比解一半炸掉清楚。
for _坏名 in ("b:hide", "带*星.xht", "带?问.xht", "带|竖.xht", "带<尖>.xht",
              ".. /逃.xht", ".../逃.xht", "甲/.. /乙.xht", "foo./甲.xht",
              "foo /甲.xht", "甲\\..\\乙.xht", "带\t制表.xht",
              "CON", "con.xht", "子/NUL", "包/COM1.txt", "LPT9/"):
    检(not 包管理器._安全名(_坏名), "不合法文件名被拒：%r" % _坏名)
检(包管理器._安全名("包/子/正常.xht"), "正常嵌套文件名仍然安全")
检(包管理器._安全名("包/"), "目录条目（末尾斜杠）仍然安全")
恶意3 = os.path.join(工作区, "恶意3.zip")
with zipfile.ZipFile(恶意3, "w") as z:
    z.writestr("甲.txt", "x")
    z.writestr("b:hide", "隐藏")
_目标3 = os.path.join(工作区, "解包目标3")
try:
    包管理器.解包(恶意3, _目标3)
    检(False, "带备用数据流的 zip 应该被拒绝（却解开了）")
except ValueError as e:
    检("不安全的路径" in str(e), "带备用数据流的 zip 被拒绝")
检(not os.listdir(_目标3),
   "坏条目排在后面时，前面合法的文件也不能先写出去（实际 %r）"
   % os.listdir(_目标3))

# 写盘阶段失败（不是路径校验失败）：先写出的文件和新建目录必须回滚。
冲突4 = os.path.join(工作区, "冲突4.zip")
with zipfile.ZipFile(冲突4, "w") as z:
    z.writestr("挡路", "甲")
    z.writestr("挡路/乙.xht", "乙")
_目标4 = os.path.join(工作区, "解包目标4")
try:
    包管理器.解包(冲突4, _目标4)
    检(False, "文件与同名目录冲突的 zip 应该写盘失败")
except OSError:
    检(True, "文件与同名目录冲突时写盘失败")
检((not os.path.exists(_目标4)) or not os.listdir(_目标4),
   "写盘失败后回滚已写文件并清理本次新建目录（实际 %r）"
   % (os.listdir(_目标4) if os.path.isdir(_目标4) else []))

# 目标目录非空时必须拒绝：否则会覆盖已有文件，后续失败回滚还会把原文件删掉
_非空目标 = os.path.join(工作区, "解包非空")
os.makedirs(_非空目标)
_已有文件 = os.path.join(_非空目标, "已有.xht")
with open(_已有文件, "w", encoding="utf-8", newline="\n") as _f:
    _f.write("原有内容")
_覆盖包 = os.path.join(工作区, "覆盖.zip")
with zipfile.ZipFile(_覆盖包, "w") as z:
    z.writestr("已有.xht", "覆盖内容")
    z.writestr("新文件.xht", "新")
try:
    包管理器.解包(_覆盖包, _非空目标)
    检(False, "非空目标目录应该被拒绝解包")
except ValueError as e:
    检("不是空" in str(e), "非空目标目录被拒绝：%s" % str(e)[:60])
with open(_已有文件, encoding="utf-8") as _f:
    _原样 = _f.read()
检(_原样 == "原有内容" and not os.path.exists(os.path.join(_非空目标, "新文件.xht")),
   "拒绝解包没有改动目标目录里已有的文件")

# 目标目录本身是链接/目录联接时也要拒绝（不能顺着链接写到另一头）
_链目标 = os.path.join(工作区, "解包链接目标")
_链真身 = os.path.join(工作区, "解包链接真身")
os.makedirs(_链目标); os.makedirs(_链真身)
_原链判断 = 包管理器._是链接或联接


def _认这个链接(p):
    return (os.path.abspath(p) == os.path.abspath(_链目标)
            or _原链判断(p))


try:
    包管理器._是链接或联接 = _认这个链接
    try:
        包管理器.解包(_覆盖包, _链目标)
        检(False, "目标目录是链接时应该拒绝解包")
    except ValueError as e:
        检("链接" in str(e), "目标目录是链接时被拒绝：%s" % str(e)[:60])
finally:
    包管理器._是链接或联接 = _原链判断
检(not os.listdir(_链目标) and not os.listdir(_链真身),
   "拒绝链接目标解包没有把文件写到链接里或真身里")

# 复制中途失败（磁盘满/中断）时，已经创建了一半的文件也要回滚删掉
_中断目标 = os.path.join(工作区, "解包中断")
_中断包 = os.path.join(工作区, "中断.zip")
with zipfile.ZipFile(_中断包, "w") as z:
    z.writestr("半截.xht", "内容")
_原拷贝 = 包管理器.shutil.copyfileobj


def _写一半就炸(源, 目标):
    目标.write(b"half")
    raise OSError("模拟磁盘写满")


try:
    包管理器.shutil.copyfileobj = _写一半就炸
    try:
        包管理器.解包(_中断包, _中断目标)
        检(False, "复制中途失败应该抛出 OSError")
    except OSError as e:
        检("模拟磁盘写满" in str(e), "复制中途失败原样抛出")
finally:
    包管理器.shutil.copyfileobj = _原拷贝
检((not os.path.exists(_中断目标)) or not os.listdir(_中断目标),
   "复制中途失败后半截文件被回滚删除（实际 %r）"
   % (os.listdir(_中断目标) if os.path.isdir(_中断目标) else []))


# ---------------------------------------------------------------------------
print("--- 安全：校验对不上就不装 ---")
错索引 = os.path.join(工作区, "错索引.json")
with open(错索引, "w", encoding="utf-8", newline="\n") as f:
    json.dump({"包": {"数学工具": {
        "版本": "1.0.0", "下载地址": 包A,
        "校验": "sha256:" + "0" * 64,
    }}}, f, ensure_ascii=False)
import glob as _glob  # noqa: E402
import tempfile as _tempfile  # noqa: E402

_装前残留 = set(_glob.glob(os.path.join(_tempfile.gettempdir(), "核安装_*.zip")))
好, 说明 = 包管理器.装("数学工具", 索引文件=错索引)
检(not 好 and "校验" in 说明, "校验对不上时拒绝安装：%s" % 说明.split("\n")[0])
# 校验失败也不能在 %TEMP% 里留下下载来的 zip ——
# 这条早退路径以前绕过了删中间文件的 finally，每失败一次漏一个。
_装后残留 = set(_glob.glob(os.path.join(_tempfile.gettempdir(), "核安装_*.zip")))
_新残留 = sorted(os.path.basename(x) for x in _装后残留 - _装前残留)
检(not _新残留, "校验失败后不留 核安装_*.zip（新增残留：%s）" % (_新残留[:3] or []))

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

原记录 = 包管理器.读记录()
伪记录 = dict(原记录)
伪记录["已删残留包"] = {"版本": "9.9.9", "简介": "目录已经不存在"}
包管理器.写记录(伪记录)
列名 = [项[0] for 项 in 包管理器.列()]
检("已删残留包" not in 列名 and "数学工具" in 列名,
   "列() 不把记录里残留但目录已不存在的包当成已装（实际 %r）" % 列名)
包管理器.写记录(原记录)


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
别目录 = 临时目录(prefix="核包库2_")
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
# **回归测试绝不能装包**：以前这条会真的跑 `pip install numpy` ——
# 在没装 numpy 的机器上就等于「跑一次测试，偷偷改了用户环境」（还可能联网）。
# 加 PIP_NO_INDEX=1 之后 pip 不联网、不下载：
#   · 已装过 → 「Requirement already satisfied」，退出码 0
#   · 没装过 → 「Could not find a version」，退出码非 0
# 两条都很快，且**绝不会**往 site-packages 里写东西。
环境3["PIP_NO_INDEX"] = "1"
环境3["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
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

# 标准库不能被当成 PyPI 包去装：`核 安装 re --pip` 以前真的跑 pip，
# 报的是英文的「Could not find a version…」，用户会当成网络问题。
# 现在在 装PyPI 入口直接拦住，一句「是标准库，不用装」。
p = subprocess.run([sys.executable, os.path.join(根目录, "核.py"), "安装",
                    "re", "--pip"],
                   capture_output=True, text=True, encoding="utf-8",
                   env=环境3, cwd=工作区, timeout=120)
出 = (p.stdout or "") + (p.stderr or "")
检("标准库" in 出 and "Could not find" not in 出,
   "核安装 re --pip 不跑 pip，直接说是标准库（输出：%r）"
   % 出.strip().split("\n")[0][:80])

好, 说明 = 包管理器.装PyPI("json")
检(not 好 and "标准库" in 说明,
   "装PyPI 拦标准库（返回 %r）" % (说明.strip().split("\n")[0][:60]))
好, 说明 = 包管理器.装PyPI("csv")
检(not 好 and "标准库" in 说明, "装PyPI 也拦 csv（以前漏判）")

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
# 清单的**唯一来源**是 测试/文件清单.py —— 打包Zip.py / 归档版本.py 都从
# 它派生。所以查真实来源，而不是查某个脚本里有没有那串文字
# （清单搬走之后脚本里就没有那个字面量了，但源码包照样带这个模块）。
import importlib.util as _ilu  # noqa: E402

_清单路径 = os.path.join(根目录, "测试", "文件清单.py")
_spec = _ilu.spec_from_file_location("_文件清单查", _清单路径)
_清单 = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_清单)

检("包管理器.py" in _清单.源码包清单(),
   "源码包清单里有 包管理器.py（否则用户拿到包却装不了）")
检("包管理器.py" in _清单.归档清单(),
   "归档清单里有 包管理器.py")

帮助源码 = open(os.path.join(根目录, "核命令行.py"), encoding="utf-8").read()
检("核 安装" in 帮助源码 and "核 包列表" in 帮助源码,
   "核命令行.py 的帮助文本里有新命令")


# ---------------------------------------------------------------------------
print("--- 包名不能当目录用（否则能删到库目录外面）---")
# 包名会拼成 `库目录/包名`，然后被覆盖、被 rmtree。
# 坏的包名有两处来源：命令行，和项目里的 `核依赖.txt`
# （那是别人随项目给的、用户会直接 `核 安装 --依赖` 的文件）。
检(not 包管理器.安全包名(".."), "「..」被拒")
检(not 包管理器.安全包名("../文档"), "「../文档」被拒")
检(not 包管理器.安全包名("甲/乙"), "带斜杠被拒")
检(not 包管理器.安全包名("C:\\Windows"), "带盘符被拒")
检(not 包管理器.安全包名("CON"), "Windows 设备名被拒")
检(not 包管理器.安全包名("换\n行"), "控制字符被拒")
# 库目录里已经有 已装.json / 索引.json：同名包会把清单/索引顶掉。
检(not 包管理器.安全包名(包管理器.记录文件名), "记录文件名被拒")
检(not 包管理器.安全包名(包管理器.索引文件名), "索引文件名被拒")
检(not 包管理器.安全包名(包管理器.记录文件名.upper()), "记录文件名大小写变体也被拒")
检(包管理器.安全包名("数学工具"), "正常中文包名放行")
好, 说明 = 包管理器.卸("..")
检(not 好 and "不能当文件夹名用" in 说明, "卸载「..」被拒：%s" % 说明)
检(os.path.isdir(工作区), "卸载「..」没有把上级目录删掉")
好, 说明 = 包管理器.卸("../工作区")
检(not 好, "卸载带路径的包名被拒")
# pip 会把 -y / -r 这类当成自己的选项：包名以 - 开头必须拒，否则手滑就能
# 让 pip 去读 requirements 文件、或换个索引源。
好, 说明 = 包管理器.卸PyPI("-y")
检(not 好 and "不能为空" in 说明, "pip 卸载拒收以 - 开头的包名：%s" % 说明[:60])
好, 说明 = 包管理器.装PyPI("-r")
检(not 好 and "以 - 开头" in 说明, "pip 安装拒收以 - 开头的包名：%s" % 说明[:60])
# pip 子进程不能闪黑窗（GUI 装/卸包会看到控制台窗口）
from unittest import mock  # noqa: E402
_pip捕获 = []
def _假piprun(参数, **选项):
    _pip捕获.append(选项)
    return subprocess.CompletedProcess(
        参数, 0, "Successfully installed 演示包\n", "")
with mock.patch.object(包管理器, "pip命令", return_value=["pip"]), \
        mock.patch.object(包管理器.subprocess, "run", side_effect=_假piprun):
    _好装, _ = 包管理器.装PyPI("演示包")
    _好卸, _ = 包管理器.卸PyPI("演示包")
检(_好装 and _好卸 and len(_pip捕获) >= 2
   and all(项.get("creationflags", 0)
           == getattr(subprocess, "CREATE_NO_WINDOW", 0) for 项 in _pip捕获),
   "pip 安装与卸载子进程都带无窗口标志，不闪控制台")


# ---------------------------------------------------------------------------
print("--- 写索引/记录不截断用户同名 .tmp ---")
保护索引 = os.path.join(工作区, "保护索引.json")
占位 = 保护索引 + ".tmp"
with open(占位, "w", encoding="utf-8") as f:
    f.write("用户自己的暂存内容")
包管理器.写索引({"测试包": {}}, 保护索引)
with open(占位, encoding="utf-8") as f:
    暂存 = f.read()
检(暂存 == "用户自己的暂存内容", "写索引不碰用户的 保护索引.json.tmp")
检(os.path.isfile(保护索引), "写索引本身仍然成功")


# ---------------------------------------------------------------------------
print("--- 安装不留中间文件 ---")
# 下载/复制到 %TEMP% 的 zip 必须装完就删 —— 以前每装一次留一个
# `核安装_xxxxxx.zip`，永远没人清（约定第三条：临时文件不留）。
包目录 = os.path.join(工作区, "临时包")
os.makedirs(包目录, exist_ok=True)
zip路径 = os.path.join(包目录, "数学工具.zip")
with zipfile.ZipFile(zip路径, "w") as z:
    z.writestr("数学工具.xht", "核定义 平方(甲):\n    核返回 甲 * 甲\n")
装前 = set(os.listdir(tempfile.gettempdir()))
好, 说明 = 包管理器.装("数学工具", 本地=zip路径)
装后 = set(os.listdir(tempfile.gettempdir()))
残留 = [名 for 名 in (装后 - 装前) if 名.startswith("核安装_")]
检(好, "本地 zip 装得上：%s" % 说明.split("\n")[0])
检(not 残留, "装完不留 核安装_*.zip（残留：%s）" % 残留[:3])

print()
print("== 下载目标已有文件时，失败不能截断 ==")
# 公共函数 下载(url, 目标) 以前直接 open(目标, "wb")；网络一断就会把
# 用户原有的目标文件截成 0 字节，然后 except 里再把它删掉。现在要求
# 先写同目录唯一临时文件，成功了才替换目标。
目标文件 = os.path.join(包目录, "已有目标.bin")
with open(目标文件, "wb") as f:
    f.write(b"OLD")
import urllib.request as _urllib_request  # noqa: E402

class _坏响应:
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
    def read(self, n):
        raise OSError("模拟网络断开")

_原urlopen = _urllib_request.urlopen
_urllib_request.urlopen = lambda *a, **k: _坏响应()
try:
    try:
        包管理器.下载("https://example.invalid/x.zip", 目标文件)
        _下载报错 = False
    except RuntimeError:
        _下载报错 = True
finally:
    _urllib_request.urlopen = _原urlopen
with open(目标文件, "rb") as f:
    _下载后 = f.read()
_下载残 = [名 for 名 in os.listdir(包目录) if 名.endswith(".下载中")]
检(_下载报错, "下载失败会抛 RuntimeError")
检(_下载后 == b"OLD", "下载失败不截断用户原有目标文件")
检(not _下载残, "下载失败只清自己的临时文件（残留：%s）" % _下载残[:3])
with open(os.path.join(包目录, "新源.bin"), "wb") as f:
    f.write(b"NEW")
包管理器.下载(os.path.join(包目录, "新源.bin"), 目标文件)
with open(目标文件, "rb") as f:
    _下载成功 = f.read()
检(_下载成功 == b"NEW", "下载成功后原子替换目标文件")

print()
print("== 远程下载的信任边界：默认拒绝明文 / 无校验 ==")
# 目标文件仍然不能被截断；HTTP 在下载前就应该被拒绝。
with open(目标文件, "wb") as f:
    f.write(b"OLD3")
try:
    包管理器.下载("http://example.invalid/x.zip", 目标文件)
    _明文报错 = False
except RuntimeError:
    _明文报错 = True
with open(目标文件, "rb") as f:
    _明文后 = f.read()
检(_明文报错, "默认拒绝明文 http:// 下载")
检(_明文后 == b"OLD3", "拒绝明文时不动已有目标文件")
_旧允许 = 包管理器.允许明文HTTP
_原urlopen2 = _urllib_request.urlopen
_urllib_request.urlopen = lambda *a, **k: _坏响应()
包管理器.允许明文HTTP = True
try:
    try:
        包管理器.下载("http://example.invalid/x.zip", 目标文件)
        _明文放行 = False
    except RuntimeError:
        _明文放行 = True
finally:
    包管理器.允许明文HTTP = _旧允许
    _urllib_request.urlopen = _原urlopen2
检(_明文放行, "显式允许后才会继续走网络（这里用坏响应避免真联网）")

# 环境变量必须在运行时读取，而不是只在 import 时读一次。
_旧env = os.environ.pop("核语言_允许明文HTTP", None)
_原urlopen3 = _urllib_request.urlopen
_urllib_request.urlopen = lambda *a, **k: _坏响应()
包管理器.允许明文HTTP = False
try:
    os.environ["核语言_允许明文HTTP"] = "1"
    try:
        包管理器.下载("http://example.invalid/x.zip", 目标文件)
        _env放行 = False
    except RuntimeError:
        _env放行 = True
finally:
    包管理器.允许明文HTTP = _旧允许
    _urllib_request.urlopen = _原urlopen3
    if _旧env is None:
        os.environ.pop("核语言_允许明文HTTP", None)
    else:
        os.environ["核语言_允许明文HTTP"] = _旧env
检(_env放行, "运行时设置环境变量也能放宽 HTTP")

# 初始 URL 是 HTTPS，但服务端 302 到 HTTP：也必须拒绝，不能只看开头。
class _重定向响应:
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
    def geturl(self):
        return "http://example.invalid/降级.zip"
    def read(self, n):
        return b""

with open(目标文件, "wb") as f:
    f.write(b"OLD4")
_原urlopen4 = _urllib_request.urlopen
_urllib_request.urlopen = lambda *a, **k: _重定向响应()
try:
    try:
        包管理器.下载("https://example.invalid/x.zip", 目标文件)
        _重定向报错 = False
    except RuntimeError:
        _重定向报错 = True
finally:
    _urllib_request.urlopen = _原urlopen4
with open(目标文件, "rb") as f:
    _重定向后 = f.read()
检(_重定向报错, "HTTPS 被重定向到明文 HTTP 时拒绝")
检(_重定向后 == b"OLD4", "拒绝重定向降级时不动已有目标文件")

# 不只是 http 降级：服务端 302 到 ftp/file 等非 HTTP 协议也要拒绝，
# 否则 urllib 可能把本地或外部资源当成包内容读进来。
class _协议跳转响应:
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
    def geturl(self):
        return "ftp://example.invalid/跳转.zip"
    def read(self, n):
        return b""

with open(目标文件, "wb") as f:
    f.write(b"OLD5")
_原urlopen5 = _urllib_request.urlopen
_urllib_request.urlopen = lambda *a, **k: _协议跳转响应()
try:
    try:
        包管理器.下载("https://example.invalid/x.zip", 目标文件)
        _协议报错 = False
    except RuntimeError:
        _协议报错 = True
finally:
    _urllib_request.urlopen = _原urlopen5
with open(目标文件, "rb") as f:
    _协议后 = f.read()
检(_协议报错, "HTTPS 被重定向到 ftp 等非 HTTP 协议时拒绝")
检(_协议后 == b"OLD5", "拒绝非 HTTP 协议跳转时不动已有目标文件")

_坏校验索引 = os.path.join(包目录, "坏校验索引.json")
with open(_坏校验索引, "w", encoding="utf-8") as f:
    json.dump({"包": {"坏校验": {
        "版本": "1.0",
        "下载地址": os.path.join(包目录, "根本不需要下载.zip"),
        "校验": "sha256:xyz",
    }}}, f, ensure_ascii=False)
_好, _说明 = 包管理器.装("坏校验", 索引文件=_坏校验索引)
检(not _好 and "格式" in _说明, "校验格式不对时在下载前拒绝")

_无校验索引 = os.path.join(包目录, "无校验索引.json")
with open(_无校验索引, "w", encoding="utf-8") as f:
    json.dump({"包": {"远程无校验": {
        "版本": "1.0",
        "下载地址": "https://example.invalid/x.zip",
    }}}, f, ensure_ascii=False)
_好, _说明 = 包管理器.装("远程无校验", 索引文件=_无校验索引)
检(not _好 and "校验" in _说明, "远程包没有 sha256 时默认拒装")

# 索引条目没有校验（本地下载地址或允许无校验）时，指定不存在的版本
# 也不能静默装成可用版本 —— 以前版本检查绑在 `if 校验` 里面被跳过。
_无校验版本索引 = os.path.join(包目录, "无校验版本索引.json")
with open(_无校验版本索引, "w", encoding="utf-8") as f:
    json.dump({"包": {"手动版本": {
        "版本": "1.0.0", "下载地址": 包A,
    }}}, f, ensure_ascii=False)
_好, _说明 = 包管理器.装("手动版本", 版本="9.9.9", 索引文件=_无校验版本索引)
检(not _好 and "只有版本 1.0.0" in _说明,
   "无校验条目指定错误版本也要拒绝：%s" % _说明.split("\n")[0])

print()
print("== 单文件包（0.2 时期的 库/名字.xht）也算库里的包 ==")
_单文件包 = os.path.join(库目录, "单文件包.xht")
with open(_单文件包, "w", encoding="utf-8") as f:
    f.write("核说(1)\n")
try:
    检("单文件包" in 包管理器.库目录里的包(),
       "库目录里的包认单文件 .xht 包")
    检("单文件包.xht" not in 包管理器.库目录里的包(),
       "返回的是包名，不带后缀")
finally:
    try:
        os.remove(_单文件包)
    except OSError:
        pass

print()
print("== zip 里套了一层同名目录时，装完不能变成 包/包/ ==")
# 用户最常见的打包动作：右键把整个包文件夹压缩。解出来是 `工具/工具/__init__.xht`，
# 原样搬过去会变成 库目录/工具/工具/…，导入时报「不是包」，而界面显示装好了。
套层 = os.path.join(包目录, "工具.zip")
with zipfile.ZipFile(套层, "w") as z:
    z.writestr("工具/__init__.xht", "核定义 打招呼():\n    核返回 \"你好\"\n")
    z.writestr("工具/子.xht", "核定义 加倍(甲):\n    核返回 甲 * 2\n")
好, 说明 = 包管理器.装("工具", 本地=套层)
_落 = os.path.join(库目录, "工具")
检(好 and os.path.isfile(os.path.join(_落, "__init__.xht")),
   "套层 zip 装完是 库/工具/__init__.xht（不是 库/工具/工具）：%s"
   % (os.listdir(_落) if os.path.isdir(_落) else "目录不存在"))
检(not os.path.isdir(os.path.join(_落, "工具")),
   "没有多出一层同名目录")
包管理器.卸("工具")

print()
print("== 库目录里同名位置是个文件时，仍能装成目录 ==")
# 0.2 时期允许单文件包 `库/名字.xht`，手工也常有人往库里丢个叫 `工具` 的文件。
# 目录 os.replace 到文件在 Windows 上会报 WinError，装第二次直接失败。
_同名 = os.path.join(库目录, "占用名")
with open(_同名, "w", encoding="utf-8") as f:
    f.write("核定义 旧(): 核返回 1\n")
# `.旧` 也可能是一个用户自己的包/文件；固定备份名不能把它删掉。
_同名旧 = _同名 + ".旧"
with open(_同名旧, "w", encoding="utf-8") as f:
    f.write("用户自己的 .旧 文件\n")
好, 说明 = 包管理器.装("占用名", 本地=套层)
检(好 and os.path.isdir(_同名) and os.path.isfile(os.path.join(_同名, "__init__.xht")),
   "同名文件被换成了包目录：%s" % 说明.split("\n")[0])
检(not os.path.exists(_同名 + ".旧.1"), "装完清掉自己的 .旧.1 备份")
with open(_同名旧, encoding="utf-8") as f:
    检(f.read().startswith("用户自己的"), "用户名为 .旧 的文件没有被删掉")
包管理器.卸("占用名")

print()
print("== 0.2 单文件包升级成目录包：旧 .xht 不能留下来抢先被导入 ==")
_升级包 = "升级单文件"
_升级旧 = os.path.join(库目录, _升级包 + ".xht")
with open(_升级旧, "w", encoding="utf-8") as f:
    f.write("核定义 老版本(): 核返回 1\n")
好, 说明 = 包管理器.装(_升级包, 本地=套层)
_升级点 = os.path.join(库目录, _升级包)
检(好 and os.path.isfile(os.path.join(_升级点, "__init__.xht")),
   "单文件包能升级成目录包：%s" % 说明.split("\n")[0])
检(not os.path.lexists(_升级旧),
   "升级后旧的 库/%s.xht 已移除（否则导入查找器会先命中老代码）" % _升级包)
包管理器.卸(_升级包)

# 卸包时目录和旧 .xht 同时残留：两个都得清，不能留下孤儿 .xht
_双留包 = "双留包"
_双留目录 = os.path.join(库目录, _双留包)
os.makedirs(_双留目录, exist_ok=True)
with open(os.path.join(_双留目录, "__init__.xht"), "w", encoding="utf-8") as f:
    f.write("核通过\n")
with open(os.path.join(库目录, _双留包 + ".xht"), "w", encoding="utf-8") as f:
    f.write("核通过\n")
包管理器.写记录(dict(包管理器.读记录(), **{_双留包: {"版本": "1.0"}}))
好, 说明 = 包管理器.卸(_双留包)
检(好 and not os.path.lexists(_双留目录)
   and not os.path.lexists(os.path.join(库目录, _双留包 + ".xht")),
   "目录与旧单文件同时存在时一起卸干净：%s" % 说明)

print()
print("== 换包搬到一半失败：旧包必须回来，不能只留半个新包 ==")
# 跨盘安装时 _移目录 会退化成 shutil.move；复制到一半失败（磁盘满/权限）
# 会在落点留下半成品。以前只在「落点不存在」时还原旧包，于是旧包永远
# 停在 `.旧`、落点却是坏的。现在先清半成品再还原。
包管理器.装("回滚包", 本地=套层)
_回滚点 = os.path.join(库目录, "回滚包")
_旧内容 = open(os.path.join(_回滚点, "__init__.xht"), encoding="utf-8").read()
_原移目录 = 包管理器._移目录


def _坏搬(源, 目标):
    os.makedirs(目标, exist_ok=True)
    with open(os.path.join(目标, "半个.xht"), "w", encoding="utf-8") as f:
        f.write("搬了一半\n")
    raise OSError("模拟磁盘满")


包管理器._移目录 = _坏搬
try:
    好, 说明 = 包管理器.装("回滚包", 本地=套层)
finally:
    包管理器._移目录 = _原移目录
检(not 好, "搬到一半失败要报错")
检(open(os.path.join(_回滚点, "__init__.xht"), encoding="utf-8").read() == _旧内容,
   "失败后旧包内容原样回来")
检(not os.path.exists(_回滚点 + ".旧"), "失败后不把旧包留在 .旧")
包管理器.卸("回滚包")

print()
print("== 装进来的包能按「包.子模块」导入 ==")
# 布局是 库目录/包名/包名.xht + 库目录/包名/子模块.xht。
# 以前 加载器 没有 is_package，importlib 不给包挂 __path__ ——
# `核导入 数学工具.高级` 直接报 '数学工具' is not a package，
# 包目录里躺着的 高级.xht 一辈子导入不到。
_包目录 = os.path.join(库目录, "数学工具")
_子模块 = os.path.join(_包目录, "高级.xht")
if os.path.isdir(_包目录):
    # 包目录里补一个子模块（zip 里只有入口 数学工具.xht）
    with open(_子模块, "w", encoding="utf-8") as _f:
        _f.write(
            "核定义 立方(甲):\n    核返回 甲 * 甲 * 甲\n"
            "核定义 名字():\n    核返回 __name__\n"
            "核定义 路径():\n    核返回 __file__\n"
        )
    _源 = (
        "核导入 数学工具.高级\n核说(数学工具.高级.立方(2))\n"
        "核说(数学工具.高级.名字())\n核说(数学工具.高级.路径())\n"
    )
    _文件 = os.path.join(工作区, "用子模块.xht")
    with open(_文件, "w", encoding="utf-8") as _f:
        _f.write(_源)
    _码 = subprocess.run(
        [sys.executable, os.path.join(根目录, "核.py"), _文件],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
        env=dict(os.environ, 核语言_库目录=库目录, PYTHONIOENCODING="utf-8"),
    )
    检(_码.returncode == 0 and "8" in _码.stdout,
       "包.子模块 能导入并调用（码=%d，出=%r，错=%r）"
       % (_码.returncode, _码.stdout[-80:], _码.stderr[-120:]))
    检(_码.returncode == 0
       and "数学工具.高级" in _码.stdout
       and "高级.xht" in _码.stdout,
       "包的子模块有 __name__ 与 __file__（出=%r）" % _码.stdout[-160:])
else:
    检(False, "装完没有包目录（实际 %r）" % os.listdir(库目录))


# ---------------------------------------------------------------------------
print()
print("== 版本号再离谱也不能让装依赖崩掉 ==")
# `核依赖.txt` 是手写文件，粘进一串几千位的数字完全可能。Python 3.11 起
# int() 超过 4300 位会抛 ValueError —— 以前 比较版本 直接崩，
# 整个「装依赖」跟着失败，而报错里只有一句「安装失败：Exceeds the limit…」。
import 依赖声明  # noqa: E402

检(依赖声明.比较版本("9" * 5000, "1.0") == 1, "5000 位版本号能正常比较")
检(依赖声明.比较版本("1.0.0", "1.0") == 0, "1.0.0 与 1.0 相同")
检(依赖声明.比较版本("1.10", "1.9") == 1, "1.10 大于 1.9（按数字比）")
检(依赖声明.比较版本("1.²", "2") == -1, "上标数字 '²' 不会让版本比较抛异常")

print()
print("== 配置目录被覆盖时，库目录跟到同级 ==")
# 回归：库目录() 的文档一直写着「核工坊_配置目录 的同级」，
# 但实现只认 APPDATA。测试/便携运行时把配置指到临时目录后，
# 安装仍会写进真实用户目录，隔离就不完整。这里在最后单独验证，
# 因为前面所有安装都显式设了更高优先级的 核语言_库目录。
_旧库 = os.environ.pop("核语言_库目录", None)
_旧配 = os.environ.get("核工坊_配置目录")
_临时配 = 临时目录(prefix="核包配置_", dir=工作区)
os.environ["核工坊_配置目录"] = _临时配
try:
    _期望 = os.path.join(os.path.dirname(os.path.abspath(_临时配)), "核语言库")
    检(包管理器.库目录() == _期望,
       "库目录 = 配置目录同级/核语言库（实际 %r，期望 %r）"
       % (包管理器.库目录(), _期望))
finally:
    if _旧配 is None:
        os.environ.pop("核工坊_配置目录", None)
    else:
        os.environ["核工坊_配置目录"] = _旧配
    if _旧库 is not None:
        os.environ["核语言_库目录"] = _旧库
    shutil.rmtree(_临时配, ignore_errors=True)

print()
print("== 记录还在但包里目录没了：依赖状态/装依赖不能当已装 ==")
_数学目录 = os.path.join(库目录, "数学工具")
_旧记录 = dict(包管理器.读记录())
_旧记录["数学工具"] = {"版本": "1.0.0", "简介": "测试"}
包管理器.写记录(_旧记录)
if os.path.isdir(_数学目录):
    shutil.rmtree(_数学目录)
_依赖项目 = 临时目录(prefix="核依赖项目_", dir=工作区)
with open(os.path.join(_依赖项目, 依赖声明.依赖文件名), "w",
          encoding="utf-8", newline="\n") as _f:
    _f.write("数学工具 1.0.0\n")
_条目, _缺 = 包管理器.依赖状态(_依赖项目, 索引文件=索引文件)
检(any("数学工具" in x for x in _缺),
   "目录被删后依赖状态报缺（记录里还写着 1.0.0）：%r" % (_缺,))
_好, _说明 = 包管理器.装依赖文件(_依赖项目, 索引文件=索引文件)
检(_好 and os.path.isdir(_数学目录),
   "装依赖文件不能因为旧记录跳过，要真的装回来（%s）" % _说明.split("\n")[0])
shutil.rmtree(_数学目录, ignore_errors=True)
_好, _说明 = 包管理器.装("几何工具", 索引文件=索引文件, 装依赖=True)
检(_好 and os.path.isdir(_数学目录),
   "顺带装依赖时记录在但目录没了也要补装（%s）" % _说明.split("\n")[0])

print()
print("== 已装.json 损坏时，覆盖前要先备份原内容 ==")
_记录路径 = 包管理器.记录路径()
_损坏前记录 = dict(包管理器.读记录())
_坏内容 = "{这不是合法 json"
with open(_记录路径, "w", encoding="utf-8") as _f:
    _f.write(_坏内容)
检(包管理器.读记录() == {}, "损坏的已装.json 读成空记录而不是崩溃")
包管理器.写记录({"新包": {"版本": "1.0.0"}})
_备份们 = [n for n in os.listdir(库目录)
          if n.startswith(包管理器.记录文件名 + ".损坏")]
检(bool(_备份们), "覆盖损坏记录前生成了 .损坏 备份：%r" % _备份们)
if _备份们:
    with open(os.path.join(库目录, _备份们[0]), encoding="utf-8") as _f:
        检(_f.read() == _坏内容, "备份里原样保留了损坏内容")
检("新包" in 包管理器.读记录(), "写回后新记录可读")
_备份路径 = os.path.join(库目录, _备份们[0]) if _备份们 else None
包管理器.写记录(_损坏前记录)
if _备份路径 and os.path.exists(_备份路径):
    os.remove(_备份路径)

print()
print("== 改记录在锁内读改写，并发不丢更新 ==")
包管理器.写记录({})


def _并发加键(名):
    包管理器.改记录(
        lambda 记录: (time.sleep(0.03), 记录.__setitem__(名, {"版本": "1"}))[0]
    )


_线程们 = [threading.Thread(target=_并发加键, args=("并发包%d" % i,))
         for i in range(2)]
for _t in _线程们:
    _t.start()
for _t in _线程们:
    _t.join(10)
_并发后 = 包管理器.读记录()
检("并发两路改记录都保留下来，没有后写覆盖先写（实际 %r）" % (sorted(_并发后),),
   "并发包0" in _并发后 and "并发包1" in _并发后)
检("记录锁文件保留在记录旁边",
   os.path.exists(包管理器.记录路径() + ".lock"))
包管理器.写记录(_损坏前记录)

shutil.rmtree(库目录, ignore_errors=True)
shutil.rmtree(工作区, ignore_errors=True)
shutil.rmtree(别目录, ignore_errors=True)

print()
sys.exit(验.结束())
