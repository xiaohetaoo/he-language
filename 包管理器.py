# -*- coding: utf-8 -*-
"""包管理器：核语言的 pip 等价物。

设计目标
--------
给核语言一个「装第三方 .xht 库」的办法，命令跟 pip 一样直白：

    核 安装 包名              从默认索引装
    核 安装 包名 --版本 1.2.0  装指定版本
    核 安装 包名 --本地 文件.zip  从本地 zip 装（离线）
    核 卸载 包名
    核 包列表                 看装了什么

包长什么样
----------
一个包就是一个 **zip**，里面是若干 `.xht` 文件（可以带子目录）：

    数学工具.zip
      数学工具.xht
      几何工具.xht

装好之后放在「库目录」里（默认 `~/核语言库/`），每个包一个子目录。
`核导入 数学工具` 就能用了 —— 导入器会同时找「脚本所在目录」和「库目录」。

索引格式
--------
一个 JSON 文件，长这样：

    {
      "包": {
        "数学工具": {
          "版本": "1.0.0",
          "简介": "一堆数学小函数",
          "下载地址": "https://…/数学工具-1.0.0.zip",
          "校验": "sha256:abcd…"
        }
      }
    }

「校验」可选；有就装的时候必须对上，对不上拒绝安装并说明。
「下载地址」支持三种：https://、http://、本地路径。

为什么不做成 pip 那样复杂
------------------------
pip 要处理 wheel、依赖解析、虚拟环境、源码编译 —— 那套东西是为
「一个包可能有二进制依赖、要按平台挑版本」设计的。核语言的包就是
几个纯文本 `.xht` 文件，没有二进制、没有编译、没有依赖图。
所以这里只做三件事：**找到、下载、放到能找到的地方**。
依赖关系用「包自己声明要哪几个包」的最简形式：装之前检查，缺了就先装。

安全上做了什么
--------------
1. **zip 路径穿越**：解包时任何 `../` 或绝对路径的条目一律拒绝
   （zip slip —— 恶意 zip 能把文件写到库目录外面）。
2. **解压总量上限**：防止 zip 炸弹（解出来几个 TB 把磁盘塞满）。
3. **可选 sha256 校验**：对不上就拒装。
4. **不执行任何东西**：安装过程只是搬文件，不跑包里的代码。
5. **索引是纯 JSON**：不执行索引里的任何内容。

命令行怎么用
------------
    核 安装 <包名> [选项]
    核 卸载 <包名>
    核 包列表
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

#: 索引文件名（放在库目录里，也可以用 --索引 指定别的）
索引文件名 = "索引.json"

#: 已装包的记录文件：{包名: {版本, 安装时间, 来源}}
记录文件名 = "已装.json"

#: 解压出来的总字节上限（防 zip 炸弹）。100 MB 足够装几十个纯文本包了。
解压上限 = 100 * 1024 * 1024

#: 单个文件的大小上限
单文件上限 = 20 * 1024 * 1024


# ---------------------------------------------------------------------------
# 目录
# ---------------------------------------------------------------------------

def 库目录():
    """库目录：装好的包放这儿。

    优先看环境变量 `核语言_库目录`（测试用），
    然后看 `核工坊_配置目录` 的同级的 `核语言库`，
    最后是用户主目录下的 `核语言库`。
    """
    覆盖 = os.environ.get("核语言_库目录")
    if 覆盖:
        return os.path.abspath(覆盖)
    基 = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(基, "核语言库")


def 默认索引路径():
    return os.path.join(库目录(), 索引文件名)


def 记录路径():
    return os.path.join(库目录(), 记录文件名)


def 索引路径(指定=None):
    if 指定:
        return os.path.abspath(指定)
    return 默认索引路径()


# ---------------------------------------------------------------------------
# 索引与记录
# ---------------------------------------------------------------------------

def 读索引(路径=None):
    """读索引。读不到就返回空索引（不是错误 —— 用户可能还没配索引）。"""
    路径 = 索引路径(路径)
    try:
        with open(路径, encoding="utf-8-sig") as f:
            原 = json.load(f)
    except FileNotFoundError:
        return {}
    except Exception as e:
        raise ValueError("索引文件读不出来（%s）：%s" % (路径, e))
    if not isinstance(原, dict):
        raise ValueError("索引文件格式不对（%s）：顶层必须是对象" % 路径)
    包们 = 原.get("包", 原)
    if not isinstance(包们, dict):
        raise ValueError("索引文件格式不对（%s）：「包」必须是对象" % 路径)
    return 包们


def 写索引(包们, 路径=None):
    路径 = 索引路径(路径)
    _确保目录(os.path.dirname(路径))
    数据 = {"包": 包们}
    临时 = 路径 + ".tmp"
    with open(临时, "w", encoding="utf-8", newline="\n") as f:
        json.dump(数据, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(临时, 路径)


def 读记录():
    """读「装了什么」的记录。"""
    路径 = 记录路径()
    try:
        with open(路径, encoding="utf-8-sig") as f:
            原 = json.load(f)
    except FileNotFoundError:
        return {}
    except Exception:
        return {}
    return 原 if isinstance(原, dict) else {}


def 写记录(记录):
    路径 = 记录路径()
    _确保目录(os.path.dirname(路径))
    临时 = 路径 + ".tmp"
    with open(临时, "w", encoding="utf-8", newline="\n") as f:
        json.dump(记录, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(临时, 路径)


def _确保目录(路径):
    if 路径 and not os.path.isdir(路径):
        os.makedirs(路径, exist_ok=True)


# ---------------------------------------------------------------------------
# 下载
# ---------------------------------------------------------------------------

def 下载(url, 目标=None):
    """把 url 下载到本地文件，返回本地路径。

    支持 https://、http:// 和本地路径（本地路径直接复制，
    这样离线也能装，也能装自己写的包）。
    """
    if url.startswith(("https://", "http://")):
        import urllib.request

        临时 = 目标 or os.path.join(
            tempfile.gettempdir(), "核安装_" + os.urandom(4).hex())
        try:
            with urllib.request.urlopen(url, timeout=60) as 响应:
                数据 = 响应.read()
        except Exception as e:
            raise RuntimeError("下载失败：%s（%s）" % (url, e))
        if 目标 is None:
            目标 = 临时 + ".zip"
        with open(目标, "wb") as f:
            f.write(数据)
        return 目标

    # 本地路径
    源 = os.path.abspath(url)
    if not os.path.isfile(源):
        raise RuntimeError("找不到文件：%s" % 源)
    if 目标 is None:
        目标 = os.path.join(tempfile.gettempdir(),
                            "核安装_" + os.urandom(4).hex() + ".zip")
    shutil.copy2(源, 目标)
    return 目标


def 文件摘要(路径):
    """文件的 sha256（十六进制）。"""
    摘要 = hashlib.sha256()
    with open(路径, "rb") as f:
        while True:
            块 = f.read(1024 * 256)
            if not 块:
                break
            摘要.update(块)
    return 摘要.hexdigest()


# ---------------------------------------------------------------------------
# 解包
# ---------------------------------------------------------------------------

def _安全名(名):
    """zip 里的条目名安不安全？

    zip slip：条目名形如 `../../evil.py` 时，解压会写到目标目录外面去。
    绝对路径（盘符开头或根斜杠开头）同理。

    返回 True 表示安全。
    """
    if not 名 or 名.startswith(("/", "\\")):
        return False
    if ":" in 名.split("/")[0] and len(名.split("/")[0]) == 2:
        return False        # 盘符开头（C:）
    段们 = 名.replace("\\", "/").split("/")
    return ".." not in 段们


def 解包(zip路径, 目标目录):
    """把 zip 解到目标目录。

    三道防线：
    1. 条目名不许带 `..` 或绝对路径（zip slip）
    2. 单文件不超过 20 MB
    3. 解出来总量不超过 100 MB（zip 炸弹）
    """
    _确保目录(目标目录)
    目标绝对 = os.path.abspath(目标目录)
    总字节 = 0
    写入 = []
    try:
        with zipfile.ZipFile(zip路径) as z:
            for 信息 in z.infolist():
                名 = 信息.filename
                if not _安全名(名):
                    raise ValueError("包里有不安全的路径，已拒绝安装：%s" % 名)
                if 信息.file_size > 单文件上限:
                    raise ValueError(
                        "包里有太大的文件（%d MB），已拒绝安装：%s"
                        % (信息.file_size // 1048576, 名))
                总字节 += 信息.file_size
                if 总字节 > 解压上限:
                    raise ValueError(
                        "包解开后超过 %d MB，已拒绝安装（防压缩炸弹）"
                        % (解压上限 // 1048576))
                落点 = os.path.abspath(os.path.join(目标绝对, 名))
                # 双保险：即使 名 看起来安全，算出来的绝对路径也必须在目标里
                if os.path.commonpath([落点, 目标绝对]) != 目标绝对:
                    raise ValueError("包里有不安全的路径，已拒绝安装：%s" % 名)
                if 名.endswith("/"):
                    _确保目录(落点)
                    continue
                _确保目录(os.path.dirname(落点))
                with z.open(信息) as 源, open(落点, "wb") as 目标:
                    shutil.copyfileobj(源, 目标)
                写入.append(落点)
    except zipfile.BadZipFile:
        raise ValueError("这不是一个有效的 zip 文件")
    return 写入


# ---------------------------------------------------------------------------
# 安装
# ---------------------------------------------------------------------------

def 装(包名, 版本=None, 本地=None, 索引文件=None, 装依赖=True):
    """装一个包。返回 (成功, 说明文字)。

    `本地` 是本地 zip 路径 —— 给了它就不看索引。
    """
    try:
        return _装(包名, 版本, 本地, 索引文件, 装依赖)
    except Exception as e:
        return False, "安装失败：%s" % e


def _装(包名, 版本, 本地, 索引文件, 装依赖):
    目录 = 库目录()
    _确保目录(目录)

    校验 = None
    简介 = ""
    if 本地:
        zip路径 = os.path.abspath(本地)
        if not os.path.isfile(zip路径):
            return False, "找不到本地包文件：%s" % zip路径
        来源 = "本地：" + zip路径
        要装版本 = 版本 or "未知"
    else:
        索引 = 读索引(索引文件)
        条目 = 索引.get(包名)
        if 条目 is None:
            return False, (
                "索引里没有「%s」这个包。\n"
                "        索引位置：%s\n"
                "        往那个 JSON 里加一条就能装了。" % (包名, 索引路径(索引文件)))
        if not isinstance(条目, dict):
            return False, "索引里「%s」这一条格式不对（必须是对象）" % 包名
        下载地址 = 条目.get("下载地址")
        if not 下载地址:
            return False, "索引里「%s」没有「下载地址」" % 包名
        可用版本 = str(条目.get("版本", "1.0.0"))
        要装版本 = 版本 or 可用版本
        简介 = 条目.get("简介", "")
        校验 = 条目.get("校验")
        if 校验 and 版本 and 版本 != 可用版本:
            # 指定了别的版本，但索引里只有这一个 —— 说清楚，不瞎猜
            if str(校验).startswith("sha256:"):
                实际 = "sha256:" + 文件摘要(
                    os.path.join(tempfile.gettempdir(), "不存在"))
                del 实际
            return False, (
                "索引里「%s」只有版本 %s，没有 %s。"
                % (包名, 可用版本, 版本))
        zip路径 = 下载(下载地址)
        来源 = 下载地址

    # 校验
    if 校验:
        实际 = 文件摘要(zip路径)
        期望 = str(校验)
        if 期望.startswith("sha256:"):
            期望 = 期望[7:]
        if 实际.lower() != 期望.lower():
            return False, (
                "校验对不上，已拒绝安装。\n"
                "        期望 sha256:%s\n"
                "        实际 sha256:%s\n"
                "        （文件可能在传输途中被改了，或者索引写错了）"
                % (期望, 实际))

    # 先装到临时目录，成功了再搬过去 —— 装一半失败不会留下半个包
    暂存 = tempfile.mkdtemp(prefix="核装包_")
    try:
        解包(zip路径, 暂存)
        # 包目录名：用包名本身（而不是 zip 文件名），免得下载的文件名乱
        落点 = os.path.join(目录, 包名)
        旧的 = 落点 + ".旧"
        if os.path.isdir(落点):
            if os.path.isdir(旧的):
                shutil.rmtree(旧的, ignore_errors=True)
            os.replace(落点, 旧的)
        _确保目录(os.path.dirname(落点))
        os.replace(暂存, 落点)
        if os.path.isdir(旧的):
            shutil.rmtree(旧的, ignore_errors=True)
    finally:
        shutil.rmtree(暂存, ignore_errors=True)

    # 记录
    记录 = 读记录()
    记录[包名] = {
        "版本": 要装版本,
        "简介": 简介,
        "来源": 来源,
        "安装时间": _现在(),
    }
    写记录(记录)

    提示 = "已装好「%s」%s%s" % (
        包名, 要装版本, ("——" + 简介) if 简介 else "")
    if 装依赖:
        提示 += "\n" + _装依赖(包名, 索引文件)
    return True, 提示


def _现在():
    import datetime

    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _装依赖(包名, 索引文件, 已装=None, 深度=0):
    """装这个包声明的依赖。返回说明文字。"""
    if 深度 > 5:
        return "依赖装得太深，可能有循环依赖，已停止。"
    if 已装 is None:
        已装 = set()
    已装.add(包名)
    try:
        索引 = 读索引(索引文件)
    except Exception:
        return ""
    条目 = 索引.get(包名)
    if not isinstance(条目, dict):
        return ""
    依赖 = 条目.get("依赖") or []
    if not isinstance(依赖, list):
        return ""
    记录 = 读记录()
    行们 = []
    for 依赖名 in 依赖:
        if not isinstance(依赖名, str):
            continue
        if 依赖名 in 已装:
            continue
        if 依赖名 in 记录:
            # 已经装过了 —— 也要在说明里提一句，
            # 否则用户装完看到一句「已装好」，不知道依赖其实也到位了。
            行们.append("  依赖「%s」之前就装好了（%s）"
                        % (依赖名, 记录[依赖名].get("版本", "")
                           if isinstance(记录[依赖名], dict) else ""))
            continue
        好, 说明 = _装(依赖名, None, None, 索引文件, False)
        if 好:
            行们.append("  顺带装了依赖：%s" % 依赖名)
            行们.append(_装依赖(依赖名, 索引文件, 已装, 深度 + 1))
        else:
            行们.append("  依赖「%s」没装上：%s" % (依赖名, 说明))
    return "\n".join([x for x in 行们 if x])


def 卸(包名):
    """卸掉一个包。返回 (成功, 说明)。"""
    目录 = 库目录()
    落点 = os.path.join(目录, 包名)
    记录 = 读记录()
    if 包名 not in 记录 and not os.path.isdir(落点):
        return False, "没装过「%s」" % 包名
    if os.path.isdir(落点):
        shutil.rmtree(落点, ignore_errors=True)
    记录.pop(包名, None)
    写记录(记录)
    return True, "已卸掉「%s」" % 包名


def 列(索引文件=None):
    """列出装了的包。返回 [(包名, 版本, 简介), …]。"""
    记录 = 读记录()
    结果 = []
    for 名, 信息 in sorted(记录.items()):
        版本 = ""
        简介 = ""
        if isinstance(信息, dict):
            版本 = str(信息.get("版本", ""))
            简介 = str(信息.get("简介", ""))
        结果.append((名, 版本, 简介))
    return 结果


def 库目录里的包():
    """库目录里实际存在的包（不看记录文件）。

    记录文件可能被人手改了或丢了，但目录里的包是真的 ——
    列表要把两者对上，免得用户以为装了个不存在的包。
    """
    目录 = 库目录()
    if not os.path.isdir(目录):
        return []
    名字们 = []
    for 名 in os.listdir(目录):
        全 = os.path.join(目录, 名)
        if os.path.isdir(全) and 名 != "__pycache__":
            名字们.append(名)
    return sorted(名字们)


# ---------------------------------------------------------------------------
# PyPI 库（走 pip）
# ---------------------------------------------------------------------------
#
# 核语言自己有包管理器装 `.xht` 包，但 Python 生态那 130 个库
# （numpy / requests / pandas …）还是要靠 pip 装。
# 这里把两条路统一在 `核 安装` 一个命令下：
#
#     核 安装 numpy --pip           走 pip，装 PyPI 上的包
#     核 安装 数学工具               走 .xht 索引，装中文源码包
#     核 安装 数学工具 --本地 包.zip  离线装 .xht 包
#
# 为什么不自己实现下载
# --------------------
# PyPI 的包格式很杂：源码包（sdist）、wheel、二进制 wheel，
# 还要按平台/Python 版本挑、装依赖、解 wheel 格式……
# pip 已经把这些做对了，自己重写一遍只会更差。
# 所以这里**调 pip**，只加一层中文提示和更好的报错。


def pip命令():
    """找到 pip 的调用方式。找不到返回 None。

    Windows 上更常见的是 `py -m pip`（pip.exe 可能不在 PATH 上），
    所以两条都试。
    """
    import shutil

    候选 = shutil.which("pip")
    if 候选:
        return [候选]
    if shutil.which("py"):
        return [shutil.which("py"), "-m", "pip"]
    候选 = shutil.which("pip3")
    if 候选:
        return [候选]
    return None


def 装PyPI(包名, 升级=False, 超时=900):
    """用 pip 装一个包。返回 (成功, 说明文字)。

    默认加 `--user`：装到当前用户目录，不用管理员权限。
    """
    命令 = pip命令()
    if 命令 is None:
        return False, (
            "找不到 pip。装 Python 库要用 pip ——\n"
            "        试试：py -3 -m pip install %s" % 包名)

    参数 = 命令 + ["install", "--user"]
    if 升级:
        参数.append("--upgrade")
    参数.append(包名)

    try:
        结果 = subprocess.run(
            参数, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=超时)
    except subprocess.TimeoutExpired:
        return False, "pip 装超时（>%d 秒），多半是在下载大包" % 超时
    except OSError as e:
        return False, "调 pip 失败：%s" % e

    出 = (结果.stdout or "") + (结果.stderr or "")
    if 结果.returncode == 0:
        成功行 = ""
        for 行 in 出.splitlines():
            if "Successfully installed" in 行 or "already satisfied" in 行:
                成功行 = 行.strip()
        return True, "已装好 %s%s" % (包名, ("　（%s）" % 成功行) if 成功行 else "")
    return False, "pip 装不上：\n%s" % 出.strip()[-800:]


def 卸PyPI(包名, 超时=300):
    """用 pip 卸一个包。返回 (成功, 说明)。"""
    命令 = pip命令()
    if 命令 is None:
        return False, "找不到 pip，卸不了。"
    try:
        结果 = subprocess.run(
            命令 + ["uninstall", "--yes", 包名], capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=超时)
    except subprocess.TimeoutExpired:
        return False, "pip 卸超时"
    except OSError as e:
        return False, "调 pip 失败：%s" % e
    出 = ((结果.stdout or "") + (结果.stderr or "")).strip()
    if 结果.returncode == 0:
        return True, "已卸掉 %s" % 包名
    return False, "pip 卸不掉：\n%s" % 出[-500:]


def 装了没(包名):
    """这个 PyPI 包在当前环境里装没装？"""
    import importlib.util

    顶层 = 包名.replace("-", "_").split(".")[0]
    try:
        return importlib.util.find_spec(顶层) is not None
    except (ImportError, ValueError, ModuleNotFoundError):
        return False


def 装依赖文件(目录=None, 索引文件=None):
    """照 `核依赖.txt` 批量装。返回 (成功, 说明文字)。

    说明里逐条写清楚：装了什么、哪个没装上、为什么。
    """
    import 依赖声明

    目录 = 目录 or os.getcwd()
    路径 = 依赖声明.依赖文件路径(目录)
    if not os.path.isfile(路径):
        return False, (
            "这里没有依赖清单：%s\n"
            "        项目需要第三方 .xht 包时，在项目根目录放一个 %s，"
            "一行一个包名。" % (路径, 依赖声明.依赖文件名))

    try:
        条目们 = 依赖声明.读依赖(目录)
    except 依赖声明.依赖错误 as e:
        return False, "依赖清单读不出来：%s" % e
    if not 条目们:
        return True, "%s 里没有要装的包。" % 依赖声明.依赖文件名

    记录 = 读记录()
    行们 = []
    失败 = []
    for 包名, 版本 in 条目们:
        已装版本 = ""
        if 包名 in 记录 and isinstance(记录[包名], dict):
            已装版本 = str(记录[包名].get("版本", ""))
        if 版本 and 已装版本 and 依赖声明.比较版本(已装版本, 版本) >= 0:
            行们.append("  %s 已经是 %s，跳过" % (包名, 已装版本))
            continue
        好, 说明 = 装(包名, 版本=版本 or None, 索引文件=索引文件)
        if 好:
            行们.append("  装好 %s%s" % (包名, (" " + 版本) if 版本 else ""))
        else:
            失败.append(包名)
            行们.append("  没装上 %s：%s"
                        % (包名, 说明.split("\n")[0]))
    if 失败:
        return False, ("依赖清单里有 %d 个没装上：\n%s"
                       % (len(失败), "\n".join(行们)))
    return True, ("按 %s 装好了：\n%s"
                  % (依赖声明.依赖文件名, "\n".join(行们)))


def 依赖状态(目录=None, 索引文件=None):
    """看依赖清单的状态。返回 (清单条目, 缺哪些)。"""
    import 依赖声明

    目录 = 目录 or os.getcwd()
    路径 = 依赖声明.依赖文件路径(目录)
    if not os.path.isfile(路径):
        return [], []
    try:
        条目们 = 依赖声明.读依赖(目录)
    except 依赖声明.依赖错误:
        return [], []
    记录 = 读记录()
    缺 = []
    for 包名, 版本 in 条目们:
        已装版本 = ""
        if 包名 in 记录 and isinstance(记录[包名], dict):
            已装版本 = str(记录[包名].get("版本", ""))
        if not 已装版本:
            缺.append(包名)
        elif 版本 and 依赖声明.比较版本(已装版本, 版本) < 0:
            缺.append("%s（要 %s，现在 %s）" % (包名, 版本, 已装版本))
    return 条目们, 缺
