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

「校验」对远程包默认必需：安装时必须对上，对不上拒绝安装并说明；
本地离线 zip 可以不写。明文 http:// 默认拒绝，确需内网明文时设置
`核语言_允许明文HTTP=1`。「下载地址」支持 https:// 和本地路径。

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
3. **默认强制 sha256 校验**：远程包没有校验、格式不是 64 位十六进制，
   或对不上就拒装；只有本地离线 zip 允许省略。明文 http:// 默认拒绝，
   HTTPS 被重定向到 HTTP 或其他非 HTTP(S) 协议也拒绝。
4. **不执行任何东西**：安装过程只是搬文件，不跑包里的代码。
5. **索引是纯 JSON**：不执行索引里的任何内容。

命令行怎么用
------------
    核 安装 <包名> [选项]
    核 卸载 <包名>
    核 包列表
"""
import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
import tempfile
import zipfile

import 库路径
from 异常边界 import 可恢复异常

#: 索引文件名（放在库目录里，也可以用 --索引 指定别的）
索引文件名 = "索引.json"

#: 已装包的记录文件：{包名: {版本, 安装时间, 来源}}
记录文件名 = "已装.json"

#: 默认只允许 HTTPS。内网/离线环境确实需要明文 HTTP 时，由用户显式设置
#: `核语言_允许明文HTTP=1`；默认不静默降级，避免索引被中间人替换。
允许明文HTTP = os.environ.get("核语言_允许明文HTTP", "").strip() == "1"

#: 远程包默认必须带 sha256。没有校验的远程包可以被中间人整包替换，
#: 而安装后 `.xht` 会在本机被导入执行；离线/自建包可用
#: `核语言_允许无校验包=1` 显式放宽。
允许无校验远程包 = os.environ.get("核语言_允许无校验包", "").strip() == "1"

#: Windows 保留设备名：这些名字（无论带不带扩展名、大小写如何）都不能
#: 作为普通文件/目录名创建。包名和 zip 条目都要拦。
_Windows设备名 = frozenset({
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
})


def _是Windows设备名(名):
    基 = 名.rstrip(" .").split(".")[0].strip().upper()
    return 基 in _Windows设备名


def _允许明文HTTP():
    """运行时重新读环境变量；模块级变量保留给测试/调用方显式覆盖。"""
    return 允许明文HTTP or os.environ.get("核语言_允许明文HTTP", "").strip() == "1"


def _允许无校验远程包():
    return 允许无校验远程包 or os.environ.get("核语言_允许无校验包", "").strip() == "1"


#: 解压出来的总字节上限（防 zip 炸弹）。100 MB 足够装几十个纯文本包了。
解压上限 = 100 * 1024 * 1024

#: 单个文件的大小上限
单文件上限 = 20 * 1024 * 1024

#: 下载时的字节上限。纯文本 .xht 包解压后也就几十 MB，
#: zip 本身到不了这个数；超过就当异常处理 —— 否则 `响应.read()`
#: 会把整个响应塞进内存，一个几 GB 的地址直接吃光内存。
下载上限 = 50 * 1024 * 1024


# ---------------------------------------------------------------------------
# 目录
# ---------------------------------------------------------------------------

def 库目录():
    """库目录：装好的包放这儿（策略统一在 库路径.库目录）。"""
    return 库路径.库目录()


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
    except 可恢复异常 as e:
        raise ValueError("索引文件读不出来（%s）：%s" % (路径, e))
    if not isinstance(原, dict):
        raise ValueError("索引文件格式不对（%s）：顶层必须是对象" % 路径)
    包们 = 原.get("包", 原)
    if not isinstance(包们, dict):
        raise ValueError("索引文件格式不对（%s）：「包」必须是对象" % 路径)
    return 包们


def _写JSON原子(路径, 数据):
    """把 JSON 原子写进 `路径`。

    临时名由 `mkstemp` 唯一生成，不再固定成 `路径 + ".tmp"`：
    用户如果恰好有一个 `已装.json.tmp`，固定名会先把它截断，
    哪怕后面的替换失败也已经把用户文件毁了。
    """
    目标目录 = os.path.dirname(路径) or "."
    _确保目录(目标目录)
    临时 = None
    try:
        文件号, 临时 = tempfile.mkstemp(
            prefix="." + os.path.basename(路径) + ".",
            suffix=".tmp", dir=目标目录,
        )
        with os.fdopen(文件号, "w", encoding="utf-8", newline="\n") as f:
            json.dump(数据, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(临时, 路径)
        临时 = None
    except 可恢复异常:
        # 写一半失败（磁盘满 / 索引目录只读 / 数据里混进不可序列化对象）
        # 只清理这次自己生成的临时文件，不碰用户原有的同名文件。
        if 临时 is not None:
            try:
                os.remove(临时)
            except OSError:
                pass
        raise


def 写索引(包们, 路径=None):
    路径 = 索引路径(路径)
    _写JSON原子(路径, {"包": 包们})


def _记录文件损坏(路径):
    try:
        with open(路径, encoding="utf-8-sig") as f:
            原 = json.load(f)
    except FileNotFoundError:
        return False
    except 可恢复异常:  # noqa: BLE001 - 读不出来或 JSON 坏了都算损坏
        return True
    return not isinstance(原, dict)


def _备份损坏记录(路径):
    """把损坏的已装.json 挪到旁边，返回备份路径；备份失败返回 None。"""
    备 = 路径 + ".损坏"
    序 = 2
    while os.path.lexists(备):
        备 = "%s.%d" % (路径 + ".损坏", 序)
        序 += 1
    try:
        os.replace(路径, 备)
        return 备
    except OSError:
        try:
            with open(路径, "rb") as 源, open(备, "xb") as 目:
                shutil.copyfileobj(源, 目)
            return 备
        except OSError:
            return None


#: 同一进程内先串行化记录读改写；跨进程再由 `.lock` 文件锁兜底。
_记录互斥 = threading.RLock()


@contextlib.contextmanager
def _记录文件锁(路径, 超时=5.0):
    """跨进程排它锁：锁在 `记录路径 + '.lock'` 上，不锁记录文件本身。

    记录文件用 `os.replace` 原子替换，锁它会让另一进程锁住一个已被
    换走的 inode；单独的锁文件一直存在，Windows 用 msvcrt 锁 1 字节，
    其它平台用 fcntl.flock，拿不到就短暂重试到超时。
    """
    锁路径 = 路径 + ".lock"
    _确保目录(os.path.dirname(锁路径) or ".")
    截止 = time.time() + max(0.0, 超时)
    文件 = open(锁路径, "a+b")
    try:
        if os.fstat(文件.fileno()).st_size == 0:
            文件.write(b"\0")
            文件.flush()
        文件.seek(0)
        if os.name == "nt":
            import msvcrt
            while True:
                try:
                    msvcrt.locking(文件.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.time() >= 截止:
                        raise TimeoutError("等待已装记录文件锁超时：%s" % 锁路径)
                    time.sleep(0.05)
            try:
                yield
            finally:
                文件.seek(0)
                try:
                    msvcrt.locking(文件.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        else:
            import fcntl
            while True:
                try:
                    fcntl.flock(文件.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)  # type: ignore[attr-defined]
                    break
                except OSError:
                    if time.time() >= 截止:
                        raise TimeoutError("等待已装记录文件锁超时：%s" % 锁路径)
                    time.sleep(0.05)
            try:
                yield
            finally:
                try:
                    fcntl.flock(文件.fileno(), fcntl.LOCK_UN)  # type: ignore[attr-defined]
                except OSError:
                    pass
    finally:
        文件.close()


@contextlib.contextmanager
def _记录事务():
    路径 = 记录路径()
    with _记录互斥:
        with _记录文件锁(路径):
            yield 路径


def _读记录文件(路径):
    try:
        with open(路径, encoding="utf-8-sig") as f:
            原 = json.load(f)
    except FileNotFoundError:
        return {}
    except 可恢复异常:  # noqa: BLE001 - 读不出来或 JSON 坏了都算损坏
        return {}
    return 原 if isinstance(原, dict) else {}


def 读记录():
    """读「装了什么」的记录。损坏时返回 {}，下次写记录前会备份原文件。"""
    return _读记录文件(记录路径())


def _写记录文件(路径, 记录):
    路径 = 路径 or 记录路径()
    # 每次落盘前现查原文件是否损坏，不再依赖模块级 `_上次损坏记录`：
    # 上一位调用者读坏了跟当前写入没读坏是两回事，全局状态还会串进程/线程。
    if _记录文件损坏(路径):
        _备份损坏记录(路径)
    _写JSON原子(路径, 记录)


def 写记录(记录):
    路径 = 记录路径()
    with _记录事务():
        _写记录文件(路径, 记录)


def 改记录(修改):
    """在跨进程锁内完成「读记录 → 修改函数(记录) → 写记录」，避免并发丢更新。"""
    with _记录事务() as 路径:
        记录 = _读记录文件(路径)
        修改(记录)
        _写记录文件(路径, 记录)


def _确保目录(路径):
    if 路径 and not os.path.isdir(路径):
        os.makedirs(路径, exist_ok=True)


def _是链接或联接(路径):
    """这个路径本身是不是符号链接 / Windows 目录联接（junction）？

    为什么必须单独判：`shutil.rmtree` 只对**符号链接**有保护，对
    Windows 的目录联接会把它当普通目录，**穿过链接去删目标目录里的
    内容**。库目录里的一个包名如果被换成了指向别处的联接，
    `卸()` 的 rmtree 就会删到库目录以外的文件 —— 这是不可逆的数据事故。

    这里判的是「路径本身」，不是它指向的目标：`os.path.islink` 对
    符号链接为真；3.12 起有 `os.path.isjunction`；更老的 Python 退回
    读 Windows 的重解析点属性（FILE_ATTRIBUTE_REPARSE_POINT）。
    """
    try:
        if os.path.islink(路径):
            return True
    except OSError:
        pass
    判 = getattr(os.path, "isjunction", None)
    if 判 is not None:
        try:
            return bool(判(路径))
        except OSError:
            return False
    try:
        return bool(
            getattr(os.lstat(路径), "st_file_attributes", 0) & 0x400)
    except (OSError, AttributeError):
        return False


def _删链接本身(路径):
    """只删链接/联接这个「门」，绝不跟进去删目标里的东西。

    Windows 的目录联接要用 `os.rmdir` 删（RemoveDirectory 只摘掉
    重解析点，目标目录原样保留 —— 实测：删完联接后目标里的文件还在）。
    符号链接按平台不同，`os.remove` / `os.unlink` 可能才是对的，所以
    三个动作依次试，全失败就放弃（留给调用方报「删不掉」，绝不强删）。
    """
    for 动作 in (os.rmdir, os.remove, os.unlink):
        try:
            动作(路径)
            return True
        except OSError:
            continue
    return False


def _删目录树(路径):
    """删一个目录树；遇到链接/目录联接只删链接本身。

    统一入口：装包失败清半成品、删旧版本备份、卸载，都走这里。
    直接用 `shutil.rmtree` 会在目录联接上删到目标目录里去。
    """
    if not os.path.lexists(路径):
        return
    if _是链接或联接(路径):
        _删链接本身(路径)
        return
    shutil.rmtree(路径, ignore_errors=True)


def 安全包名(包名):
    """包名必须是**一个**普通路径段，不能带目录。

    为什么必须拦：包名会拼成 `库目录/包名`，然后被 `os.replace` 覆盖、
    被 `shutil.rmtree` 删除。下面这些名字都不是「一个包」：

        卸载 ..             → rmtree(库目录/..) —— 把库目录的**上一级**删了
        卸载 ../文档         → 同上，删到库目录外面
        卸载 C:\\Windows     → os.path.join 直接返回这个绝对路径
        安装 甲/../../乙      → 装到库目录外面去

    包名来自两处：命令行参数，以及项目里的 `核依赖.txt`
    （那是别人随项目一起给的、用户会无脑执行 `核 安装 --依赖` 的文件）。
    后者等于「别人写的脚本能删你硬盘上的目录」，所以必须在这里挡住。
    """
    if not 包名 or not isinstance(包名, str):
        return False
    if 包名 in (".", ".."):
        return False
    if "/" in 包名 or "\\" in 包名:
        return False
    if ":" in 包名:            # 盘符 / NTFS 数据流（`a:b`）
        return False
    # 换行/制表等控制字符在 Windows 路径里不合法，来自
    # `核依赖.txt` 时还可能把一行拆成两个包名，必须在拼路径前拒绝。
    if any(ord(字) < 32 for 字 in 包名):
        return False
    名 = 包名.strip()
    if 名 != 包名 or 名.endswith("."):   # Windows 会悄悄去掉结尾的点
        return False
    # 包管理器自己在库目录里放的记录/索引文件不能当包名：
    # `装 已装.json` 会先把记录文件挪到 .旧，再把包目录放到记录路径上，
    # 之后 写记录 直接撞目录，已装清单就丢了。Windows 不区分大小写，
    # 这里统一按小写比较。
    if 名.lower() in (记录文件名.lower(), 索引文件名.lower(), "__pycache__"):
        return False
    # Windows 设备名：叫 CON 的目录建不出来，报错还很难懂
    if _是Windows设备名(名):
        return False
    return True


# ---------------------------------------------------------------------------
# 下载
# ---------------------------------------------------------------------------

def 下载(url, 目标=None):
    """把 url 下载到本地文件，返回本地路径。

    支持 https:// 和本地路径（本地路径直接复制，这样离线也能装，
    也能装自己写的包）。明文 http:// 默认拒绝，确需内网明文时
    设置 `核语言_允许明文HTTP=1`。

    目标文件也是用户数据：无论网络/复制在哪一步失败，都不能先把
    用户原有的目标文件截断。所有内容先写同目录的唯一临时文件，
    完整成功后才 `os.replace` 到目标；失败只删自己的临时文件。
    """
    if url.startswith("http://") and not _允许明文HTTP():
        raise RuntimeError(
            "出于安全考虑，默认只允许 https:// 下载包；"
            "确需明文 HTTP 时设置环境变量 核语言_允许明文HTTP=1"
        )
    if url.startswith(("https://", "http://")):
        import urllib.request

        临时 = None
        文件号 = None
        输出 = 目标
        try:
            目标目录 = (os.path.dirname(os.path.abspath(输出))
                        if 输出 is not None else tempfile.gettempdir())
            if 输出 is not None:
                前缀 = "." + os.path.basename(输出) + "."
                后缀 = ".下载中"
            else:
                前缀 = "核安装_"
                后缀 = ".zip"
            文件号, 临时 = tempfile.mkstemp(
                prefix=前缀, suffix=后缀, dir=目标目录)
            # 边读边写，不把整个响应读进内存；顺便卡住「无穷大响应」。
            # fdopen 接管文件号后，异常路径不能再 close 同一个 fd。
            with urllib.request.urlopen(url, timeout=60) as 响应:
                最终地址 = 响应.geturl() if hasattr(响应, "geturl") else url
                # 不能只看初始 URL，也不能只盯 http://：服务端可以 302 到
                # ftp://、file:// 或别的协议，urllib 会照跟。这里统一按
                # 最终地址的 scheme 判定，只放行 http/https；其中明文
                # HTTP 仍要用户显式允许。
                最终 = str(最终地址 or url).strip()
                try:
                    方案 = urlsplit(最终).scheme.lower()
                except ValueError:
                    方案 = ""
                if 方案 not in ("http", "https"):
                    raise RuntimeError(
                        "下载被重定向到不支持的协议（%s），已拒绝" % 最终)
                if 方案 == "http" and not _允许明文HTTP():
                    raise RuntimeError(
                        "下载被重定向到明文 HTTP（%s），已拒绝；"
                        "确需内网明文时设置 核语言_允许明文HTTP=1" % 最终
                    )
                with os.fdopen(文件号, "wb") as f:
                    文件号 = None
                    已收 = 0
                    while True:
                        块 = 响应.read(1024 * 256)
                        if not 块:
                            break
                        已收 += len(块)
                        if 已收 > 下载上限:
                            raise RuntimeError(
                                "包超过 %d MB，已停止下载（%s）"
                                % (下载上限 // 1048576, url))
                        f.write(块)
                    f.flush()
                    os.fsync(f.fileno())
            if 输出 is not None:
                os.replace(临时, 输出)
            else:
                输出 = 临时
            临时 = None
            return 输出
        except 可恢复异常 as e:
            if 文件号 is not None:
                try:
                    os.close(文件号)
                except OSError:
                    pass
            # 只清自己生成的临时文件；用户原有的目标文件一个字节没动。
            if 临时 is not None:
                try:
                    os.remove(临时)
                except OSError:
                    pass
            if isinstance(e, RuntimeError):
                raise
            raise RuntimeError("下载失败：%s（%s）" % (url, e))

    # 本地路径
    源 = os.path.abspath(url)
    if not os.path.isfile(源):
        raise RuntimeError("找不到文件：%s" % 源)
    if 目标 is None:
        文件号, 输出 = tempfile.mkstemp(prefix="核安装_", suffix=".zip")
        os.close(文件号)
    else:
        输出 = 目标
    临时 = None
    try:
        if 目标 is not None:
            目标目录 = os.path.dirname(os.path.abspath(输出))
            前缀 = "." + os.path.basename(输出) + "."
            if not os.path.isdir(目标目录):
                raise OSError("目标目录不存在：%s" % 目标目录)
            文件号, 临时 = tempfile.mkstemp(
                prefix=前缀, suffix=".复制中", dir=目标目录)
            os.close(文件号)
        else:
            # mkstemp 先占一个唯一名字，copy2 再写进去，避免两个进程
            # 同时复制到同一个临时名。
            临时 = 输出
        shutil.copy2(源, 临时)
        if 目标 is not None:
            os.replace(临时, 输出)
            临时 = None
        return 输出
    except 可恢复异常:
        if 临时 is not None:
            try:
                os.remove(临时)
            except OSError:
                pass
        raise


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

    还要挡住 Windows 路径归一化带来的绕过：段名结尾的空格/点会被系统
    悄悄剥掉，于是 `.. /evil.xht`、`.../evil.xht` 在字符串上看着不是
    `..`，真正落盘时却可能变成上级目录；NTFS 备用数据流、控制字符同理。

    返回 True 表示安全。
    """
    if not 名 or 名.startswith(("/", "\\")):
        return False
    if any(ord(字) < 32 for 字 in 名):
        return False
    if ":" in 名.split("/")[0] and len(名.split("/")[0]) == 2:
        return False        # 盘符开头（C:）
    # Windows 文件名里不允许出现这几个字符，这里照样拒：
    # 其中 `名字:流名` 是 NTFS 的**备用数据流**写法 —— 解出来会得到一个
    # 在资源管理器里看不见的文件（内容还在磁盘上，却谁也找不到），
    # 而 `*` `?` 这类带通配符的名字在 Windows 上写入会直接报错。
    # Linux 上打的包偶尔会带这些字符，与其解一半报错，不如整包拒掉。
    if any(字 in 名 for 字 in '<>:"|?*'):
        return False
    规范 = 名.replace("\\", "/")
    段们 = 规范.split("/")
    for 序, 段 in enumerate(段们):
        if 段 == "":
            # 只有结尾那个目录斜杠带来的空段可以接受
            if 序 == len(段们) - 1 and 规范.endswith("/") and 序 > 0:
                continue
            return False
        if 段 == ".":
            continue
        if 段 == "..":
            return False
        # Windows 会剥掉段尾的空格和点：`.. `→`..`、`...`→空。
        # `foo.`/`foo ` 这类名字在 Windows 上本身也建不出来，整包拒绝。
        if 段 != 段.rstrip(" ."):
            return False
        # `CON`、`NUL.xht`、`子/COM1` 在 Windows 上会撞保留设备名，
        # 要么写入失败，要么重定向到设备；不能只靠落盘报错。
        if _是Windows设备名(段):
            return False
    return True


def _建目录记(目录, 记录):
    """确保目录存在，并把本次新建的各级目录按「深→浅」记进记录。

    记录用于写盘失败时回滚：只删本次新建的空目录，不碰调用方原有的目录。
    """
    if os.path.isdir(目录):
        return
    待建 = []
    当前 = os.path.abspath(目录)
    while 当前 and not os.path.exists(当前):
        待建.append(当前)
        父 = os.path.dirname(当前)
        if 父 == 当前:
            break
        当前 = 父
    记录.extend(待建)
    _确保目录(目录)


def 解包(zip路径, 目标目录):
    """把 zip 解到目标目录。

    三道防线：
    1. 条目名不许带 `..` 或绝对路径（zip slip）
    2. 单文件不超过 20 MB
    3. 解出来总量不超过 100 MB（zip 炸弹）

    先整份校验、再统一写盘：以前边校验边写，坏条目排在后面时会把
    前面已经写出的文件留在目标目录里（解到一半的脏目录）。写盘阶段
    失败（磁盘满、权限、条目冲突等）同样回滚已写文件和本次新建的目录。
    """
    已建目录: list[str] = []
    目标绝对 = os.path.abspath(目标目录)
    # 目标目录本身若是符号链接/目录联接，即使它看起来是空目录也不能写：
    # listdir 会顺着链接看到目标空目录，解出来的文件会落到目标目录之外，
    # 失败回滚时还会删到链接另一头的文件。
    if os.path.lexists(目标绝对) and _是链接或联接(目标绝对):
        raise ValueError(
            "目标目录是链接/目录联接，拒绝解包：%s" % 目标目录)
    _确保目录(目标目录)
    if not os.path.isdir(目标绝对):
        raise ValueError("目标路径不是目录，拒绝解包：%s" % 目标目录)
    # 解包只在全新/空目录里进行：目标里已有文件/目录/链接时，
    # 写盘可能覆盖并把原内容冲掉，后续失败回滚还会把被覆盖的文件删掉；
    # 目录里的符号链接也可能把写入引到目标目录之外。
    # 生产路径 装() 用的都是 mkdtemp 新建的空暂存目录，这里拒绝非空目标。
    if os.listdir(目标绝对):
        raise ValueError(
            "目标目录不是空的，拒绝解包（避免覆盖已有文件）：%s" % 目标目录)
    总字节 = 0
    写入: list[str] = []
    计划 = []

    def _回滚():
        for 路 in reversed(写入):
            try:
                os.remove(路)
            except OSError:
                pass
        for 目录 in sorted(set(已建目录),
                           key=lambda p: os.path.normpath(p).count(os.sep),
                           reverse=True):
            try:
                os.rmdir(目录)
            except OSError:
                pass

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
                # 目录条目（`包/`、`./`）末尾的斜杠代表文件夹，不是文件
                是目录项 = 名.replace("\\", "/").endswith("/")
                if 落点 == 目标绝对:
                    if 是目录项:
                        continue
                    raise ValueError("包里有不安全的路径，已拒绝安装：%s" % 名)
                计划.append((信息, 名, 落点, 是目录项))
            for 信息, 名, 落点, 是目录项 in 计划:
                if 是目录项:
                    _建目录记(落点, 已建目录)
                    continue
                _建目录记(os.path.dirname(落点), 已建目录)
                # 先登记再打开写：复制中途失败（磁盘满/中断）时文件已经
                # 创建出来，只有提前进 写入 才能让 _回滚 把半截文件删掉。
                写入.append(落点)
                with z.open(信息) as 源, open(落点, "wb") as 目标:
                    shutil.copyfileobj(源, 目标)
    except zipfile.BadZipFile:
        _回滚()
        raise ValueError("这不是一个有效的 zip 文件")
    except 可恢复异常:
        _回滚()
        raise
    return 写入


# ---------------------------------------------------------------------------
# 安装
# ---------------------------------------------------------------------------

def _移目录(源, 目标):
    """把 源 整个目录搬到 目标（目标必须还不存在）。

    `os.replace` 只在**同一个卷**上能搬目录：库里在 C:、临时目录在 D:
    （或库目录被 `核语言_库目录` 指到别的盘）时它抛 WinError 17。
    那时退回 `shutil.move` —— 它会退化成「复制 + 删源」，慢但能成。
    """
    try:
        os.replace(源, 目标)
        return
    except OSError:
        pass
    shutil.move(源, 目标)


def _删中间文件(路径):
    """删掉下载/复制出来的中间 zip。删不掉就算了（Windows 上可能被占用）。

    抽成一个函数是因为「装成功」和「校验失败早退」两条路都要删 ——
    以前只有前一条路的 finally 里删，校验失败那条一直在漏
    `%TEMP%\核安装_*.zip`。
    """
    if not 路径:
        return
    try:
        os.remove(路径)
    except OSError:
        pass


def 装(包名, 版本=None, 本地=None, 索引文件=None, 装依赖=True):
    """装一个包。返回 (成功, 说明文字)。

    `本地` 是本地 zip 路径 —— 给了它就不看索引。
    """
    try:
        return _装(包名, 版本, 本地, 索引文件, 装依赖)
    except 可恢复异常 as e:
        return False, "安装失败：%s" % e


def _装(包名, 版本, 本地, 索引文件, 装依赖):
    目录 = 库目录()
    # 包名要先验 —— 它会被拼成 `库目录/包名`，然后被覆盖、被 rmtree
    if not 安全包名(包名):
        return False, (
            "包名「%s」不能当文件夹名用。\n"
            "        包名只能是一段普通名字，不能带 / \\ : 或者 ..\n"
            "        （装好之后它就是 库目录 下的一个文件夹）" % 包名)
    _确保目录(目录)

    校验 = None
    简介 = ""
    下载的 = None      # 下载/复制到临时目录的 zip —— 装完要删掉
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
        校验文本 = str(校验).strip() if 校验 else ""
        if 校验文本.lower().startswith("sha256:"):
            校验文本 = 校验文本[7:].strip()
        if 校验文本 and not (
            len(校验文本) == 64
            and all(c in "0123456789abcdefABCDEF" for c in 校验文本)
        ):
            return False, (
                "索引里「%s」的「校验」格式不对：应为 64 位十六进制 sha256"
                "（可带 sha256: 前缀）。" % 包名
            )
        if 下载地址.startswith(("http://", "https://")) and not 校验 and not _允许无校验远程包():
            return False, (
                "远程包「%s」没有写「校验」；为避免被中间人整包替换，"
                "默认拒绝安装。\n"
                "        请在索引里补 sha256，或确认来源可信后设置 "
                "核语言_允许无校验包=1。"
                % 包名
            )
        if 版本 and 版本 != 可用版本:
            # 指定了别的版本，但索引里只有这一个 —— 说清楚，不瞎猜。
            # 不能只在有「校验」时才检查：本地下载地址或无校验包会跳过
            # 这段校验，以前会把 `--版本 9` 静默装成可用版本，记录里却写着 9。
            #
            # 这里以前有一段死代码：`if str(校验).startswith("sha256:")` 里
            # 去算一个**根本不存在**的文件的摘要（占位符忘了删），
            # 结果抛 FileNotFoundError → 被 `装` 的 except 接住 →
            # 用户看到的是「安装失败：[Errno 2] No such file…」，
            # 而不是下面这句真正有用的提示。
            return False, (
                "索引里「%s」只有版本 %s，没有 %s。"
                % (包名, 可用版本, 版本))
        zip路径 = 下载(下载地址)
        下载的 = zip路径
        来源 = 下载地址

    # 校验
    if 校验:
        # 校验失败**也要**把下载下来的 zip 删掉（P1 类小坑，本轮修）：
        # 以前删中间文件的 finally 只包住了后面「解包 → 搬目录」那一段，
        # 校验这颗早退直接 return，`%TEMP%\核安装_xxxx.zip` 就留在那儿了 ——
        # 校验对不上是**会反复发生**的（索引写错、网络中间被改），
        # 每失败一次留一个，永远没人清。
        try:
            实际 = 文件摘要(zip路径)
            期望 = str(校验).strip()
            if 期望.lower().startswith("sha256:"):
                期望 = 期望[7:].strip()
            对得上 = 实际.lower() == 期望.lower()
        except OSError:
            _删中间文件(下载的)
            raise
        if not 对得上:
            _删中间文件(下载的)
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
        # 用户最常做的打包动作是「右键把整个文件夹压缩成 zip」—— 解出来就是
        # 一个 `包名/…` 的单层目录。若原样搬过去，装完会变成
        # `库目录/工具/工具/__init__.xht`，`核导入 工具` 立刻报
        # 「不是包 / 找不到模块」，而包管理器却显示「已装好」。
        # 这里只在「暂存里恰好只有一个目录、且没有任何文件」时下钻一层；
        # 多目录 / 混合文件的情况保持原样（那可能是作者故意的布局）。
        try:
            顶层 = os.listdir(暂存)
        except OSError:
            顶层 = []
        源目录 = 暂存
        if len(顶层) == 1 and os.path.isdir(os.path.join(暂存, 顶层[0])):
            源目录 = os.path.join(暂存, 顶层[0])
        # 包目录名：用包名本身（而不是 zip 文件名），免得下载的文件名乱
        落点 = os.path.join(目录, 包名)
        # 落点可能是个**文件**：0.2 时期允许单文件包 `库/工具.xht`，
        # 老用户手上就有这种包。此时 os.replace 目录到文件在 Windows 上
        # 直接报 WinError，装第二次就失败，还留一句看不懂的系统错误。
        # 一律先挪去备份路径（目录/文件都行），装完再统一删掉。
        #
        # 备份名不能固定 `落点 + ".旧"` 并直接删掉同名旧文件：用户可能
        # 恰好有一个叫 `包名.旧` 的包/文件，那会被当成上次的残留删掉。
        # 只有落点真的存在时才备份；备份名被占用就换一个唯一后缀。
        # 落点是指向别处的链接/目录联接时，不要「备份挪走再覆盖」：
        # 虽然 _删目录树 会安全地只删链接本身，但用户可能是拿联接指向
        # 自己正在开发的包目录（改源码立即生效）。静默把链接摘掉换成
        # 一份固定版本，会让他的后续修改白做。宁可直接说清楚，让他自己
        # 决定是先卸载联接还是换个包名。
        # 库里可能同时有同名目录（0.2 之后）和 0.2 单文件包 `库/名字.xht`。
        # 旧单文件必须一起升级掉：内核的导入查找器先找 `目录/名字.xht`
        # 再找 `目录/名字/名字.xht`，旧的 `库/名字.xht` 留着会永远抢先命中，
        # 用户以为升级了，实际跑的还是 0.2 的老代码。
        候选项们 = [x for x in (落点, 落点 + ".xht")
                    if os.path.lexists(x)]
        for 候选 in 候选项们:
            if _是链接或联接(候选):
                return False, (
                    "库目录里的「%s」是一个链接/目录联接，指向别处：\n"
                    "        %s\n"
                    "        为免覆盖你正在用的目标目录，这里拒绝安装。\n"
                    "        如果确实要换成正式版本，请先手动删除这个链接本身"
                    "（不要删它指向的目标）。" % (包名, 候选))

        旧项们 = []       # [(原路径, 备份路径)]
        try:
            for 候选 in 候选项们:
                # 备份名不能固定 `原路径 + ".旧"` 并直接删掉同名旧文件：
                # 用户可能恰好有一个叫 `包名.旧` 的包/文件，那会被当成
                # 上次的残留删掉。只有原路径真的存在时才备份；备份名被
                # 占用就换一个唯一后缀。
                备份 = 候选 + ".旧"
                基 = 备份
                序号 = 1
                while os.path.lexists(备份):
                    备份 = "%s.%d" % (基, 序号)
                    序号 += 1
                    if 序号 > 1000:
                        raise OSError("库目录里 .旧 备份太多了，先清理一下再装。")
                os.replace(候选, 备份)
                旧项们.append((候选, 备份))
            _确保目录(os.path.dirname(落点))
            _移目录(源目录, 落点)
        except 可恢复异常:
            # 新包没搬进去 —— 把旧版本挪回来，别让用户两头落空。
            #
            # 跨盘时 `_移目录` 会退化成 shutil.move；复制到一半失败
            # （磁盘满、权限）会在落点留下**半个新包**。以前只判断
            # 「落点不存在」才还原，于是旧版本永远停在 `.旧`、落点
            # 却是坏的 —— 用户既没有旧包也没有新包。先把半成品清掉。
            try:
                if os.path.isdir(落点):
                    _删目录树(落点)
                elif os.path.lexists(落点):
                    os.remove(落点)
            except OSError:
                pass
            for 原, 备 in reversed(旧项们):
                if os.path.lexists(备) and not os.path.lexists(原):
                    try:
                        os.replace(备, 原)
                    except OSError:
                        pass
            raise
        for 原, 备 in 旧项们:
            if os.path.isdir(备) and not _是链接或联接(备):
                _删目录树(备)
            elif os.path.lexists(备):
                try:
                    os.remove(备)
                except OSError:
                    pass
    finally:
        shutil.rmtree(暂存, ignore_errors=True)
        # 下载/复制出来的 zip 是**中间文件**：不删的话 %TEMP% 里
        # 会一直堆 `核安装_xxxxxx.zip`（装一次留一个，永远没人清）。
        _删中间文件(下载的)

    # 记录：在跨进程锁内读改写，两个安装进程同时装不同包不会互相覆盖。
    def _记下新包(记录):
        记录[包名] = {
            "版本": 要装版本,
            "简介": 简介,
            "来源": 来源,
            "安装时间": _现在(),
        }

    try:
        改记录(_记下新包)
    except OSError as e:
        # 包已经搬进库目录了，不能假装整件事失败让用户重复安装；
        # 但记录没写下来，下次列表/卸载会找不到它，必须说清楚。
        return False, (
            "包文件已经装进库目录，但已装记录写不进去：%s\n"
            "        下次卸载前先把这个问题解决，否则列表里可能看不到它。" % e)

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
    except 可恢复异常:
        return ""
    条目 = 索引.get(包名)
    if not isinstance(条目, dict):
        return ""
    依赖 = 条目.get("依赖") or []
    if not isinstance(依赖, list):
        return ""
    记录 = 读记录()
    在库 = set(库目录里的包())
    行们 = []
    for 依赖名 in 依赖:
        if not isinstance(依赖名, str):
            continue
        if 依赖名 in 已装:
            continue
        if 依赖名 in 在库:
            # 库里真的有这个依赖才算到位 —— 只看已装记录的话，
            # 目录被删了/手动了记录，安装时会跳过它，装完仍缺依赖。
            # 已经装过了 —— 也要在说明里提一句，
            # 否则用户装完看到一句「已装好」，不知道依赖其实也到位了。
            行们.append("  依赖「%s」之前就装好了（%s）"
                        % (依赖名, 记录[依赖名].get("版本", "")
                           if isinstance(记录.get(依赖名), dict) else "版本不明"))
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
    if not 安全包名(包名):
        return False, "包名「%s」不能当文件夹名用。" % 包名
    目录 = 库目录()
    落点 = os.path.join(目录, 包名)
    记录 = 读记录()
    # 0.2 时期的单文件包放在 `库/工具.xht`，不是 `库/工具/`。
    # 只检查 落点 会让这种包装不上卸不掉：记录被抹了，文件还在。
    # 两个候选都可能同时残留（旧版装目录包时没清理 `.xht`），必须都清掉，
    # 否则删了目录、记录抹了，旧 `.xht` 还以孤儿身份留在库里继续被导入。
    候选 = [x for x in (落点, 落点 + ".xht") if os.path.lexists(x)]
    if 包名 not in 记录 and not 候选:
        return False, "没装过「%s」" % 包名
    有链接 = False
    for 实际 in 候选:
        if _是链接或联接(实际) or os.path.isdir(实际):
            # 链接/联接（包括断掉的）都走这里：_删目录树 只摘链接本身，
            # 不会跟进去删目标。
            if _是链接或联接(实际):
                有链接 = True
            _删目录树(实际)
            # 删完要复查（本轮补）：rmtree(ignore_errors=True) 会把失败吞掉，
            # 于是「文件正被占用 / 没权限」时目录还在，记录却被抹了 ——
            # 用户看到「已卸掉」，`核 列表` 里也没了，可包文件还在库里：
            # `核导入` 仍然成功，下次安装还报「已经装过」。两处口径对不上。
            #
            # 复查用 lexists 而不是 isdir：断掉的符号链接/目录联接 isdir()
            # 返回 False，删失败也会被当成成功，留下一个仍然能被导入的链接。
            if os.path.lexists(实际):
                return False, (
                    "「%s」的目录或链接删不掉（可能正被别的程序占用，或者没有权限）：\n"
                    "        %s\n"
                    "        关掉占用它的程序后再试一次。" % (包名, 实际))
        else:
            # 0.2 时期的单文件包（库/工具.xht）：不是目录，rmtree 不适用，
            # 以前会跳过删除却把记录抹掉，留下一个仍然能被导入的包。
            try:
                os.remove(实际)
            except OSError as e:
                return False, "「%s」的文件删不掉：%s" % (包名, e)
            if os.path.exists(实际):
                return False, "「%s」的文件删不掉（可能正被占用）" % 包名

    def _去掉记录(当前记录):
        当前记录.pop(包名, None)

    try:
        改记录(_去掉记录)
    except OSError as e:
        return False, (
            "「%s」的文件已经删掉，但已装记录写不进去：%s\n"
            "        列表里可能还会显示它，重启或修好权限后再确认为好。" % (包名, e))
    return True, (
        "已卸掉「%s」（它是指向别处的链接/目录联接，只删了链接本身，"
        "目标目录没动）" % 包名 if 有链接
        else "已卸掉「%s」" % 包名)


def 列(索引文件=None):
    """列出装了的包。返回 [(包名, 版本, 简介), …]。

    记录文件里可能残留已手动删掉目录/文件的旧条目；只有库目录里真的存在
    才列出来，否则 `核 包列表` 会把不存在的包说成已安装。
    """
    记录 = 读记录()
    在库 = {os.path.normcase(名) for 名 in 库目录里的包()}
    结果 = []
    for 名, 信息 in sorted(记录.items()):
        if os.path.normcase(名) not in 在库:
            continue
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
    try:
        名单 = os.listdir(目录)
    except OSError:
        return []
    名字们 = []
    for 名 in 名单:
        全 = os.path.join(目录, 名)
        if os.path.isdir(全):
            if 名 != "__pycache__":
                名字们.append(名)
        elif 名.lower().endswith(".xht") and os.path.isfile(全):
            # 0.2 时期的单文件包 `库/工具.xht` 也是装着：卸载和依赖状态
            # 都认它，这里不认的话「包列表」会把它报成孤儿/缺失。
            名字们.append(名[:-4])
    return sorted(set(名字们))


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

    **优先「当前这个解释器 + -m pip」**：以前先 `shutil.which("pip")`，
    而 PATH 上的 pip.exe 可能属于另一个 Python（机器上装了 3.10 和 3.12）。
    那样 pip 会高高兴兴报「Successfully installed numpy」，
    但装进的是另一个解释器的 site-packages —— 回来 `核导入 核数值库`
    照样 ModuleNotFoundError，而 pip 的输出里看不出任何异常。

    打包成 exe（`sys.frozen`）时 sys.executable 是那个 exe，`-m pip`
    跑不起来，才退回 PATH 上的 pip。
    """
    import importlib.util
    import shutil

    if not getattr(sys, "frozen", False) and sys.executable:
        try:
            if importlib.util.find_spec("pip") is not None:
                return [sys.executable, "-m", "pip"]
        except 可恢复异常:  # noqa: BLE001 - 探测失败就退回 PATH
            pass

    for 名 in ("pip", "pip3"):
        路 = shutil.which(名)
        if 路:
            return [路]
    py = shutil.which("py")
    if py:
        return [py, "-m", "pip"]
    return None


def 在虚拟环境():
    """当前解释器是不是跑在 venv / virtualenv 里。"""
    return bool(getattr(sys, "base_prefix", sys.prefix) != sys.prefix
                or hasattr(sys, "real_prefix"))


def 装PyPI(包名, 升级=False, 超时=900):
    """用 pip 装一个包。返回 (成功, 说明文字)。

    默认加 `--user`：装到当前用户目录，不用管理员权限。
    **venv 里不能加** —— pip 会直接拒绝（`--user is not supported
    in a virtual environment`），所以那边什么都不加。
    """
    # 包名最后一道防线：**绝不能以 - 开头**。
    #
    # pip 会把 `-r`、`--index-url=...` 这种当成自己的选项，而不是包名：
    # 一个手滑（或从别处粘贴来的命令）就能让 pip 去另一个索引源装东西，
    # 而回显里看起来只是「装了个包」。调用方（核.py 的 CLI）已经拦过一次，
    # 这里再拦一次，因为 装PyPI 也可能被别的入口直接调用。
    if not 包名 or 包名.startswith("-"):
        return False, (
            "包名不合法：「%s」。包名不能为空、也不能以 - 开头（那会被 pip "
            "当成选项）。" % 包名)

    # 导入名 → 发行包名（yaml → PyYAML、scipy.stats → scipy）。
    # pip 认的是发行包名：照导入名装，装到的可能是废弃占位包，
    # 或者直接报「找不到版本」。调用方（核.py）已经换过一次，
    # 这里再换一次，保证别的入口直接调 装PyPI 也不会错。
    try:
        import pypi映射

        包名 = pypi映射.安装名(包名) or 包名
    except 可恢复异常:  # noqa: BLE001 - 映射表不在也要能装包
        pass

    # 标准库先拦一道：`核 安装 re --pip` / `核 安装 json --pip` 以前会真的
    # 去 PyPI 找一个叫 re、json 的包，报
    # 「Could not find a version that satisfies the requirement re」——
    # 用户以为是自己网络不行，其实这些包**根本不需要装**（Python 自带）。
    # 判据复用 pypi映射.是标准库（按 sys.stdlib_module_names 判，见那边的说明）。
    try:
        import pypi映射

        if pypi映射.是标准库(包名):
            return False, (
                "「%s」是 Python 自带的标准库，不用装 —— 直接 "
                "`import %s`（核语言里写 `核导入 …`，若有中文名）就能用。"
                % (包名, 包名))
    except 可恢复异常:  # noqa: BLE001 - 映射表不在也要能装包
        pass

    命令 = pip命令()
    if 命令 is None:
        return False, (
            "找不到 pip。装 Python 库要用 pip ——\n"
            "        试试：py -3 -m pip install %s" % 包名)

    基础 = 命令 + ["install"]
    if 升级:
        基础.append("--upgrade")
    基础.append(包名)
    # `--user` 放在包名**前面**（pip 对位置不挑，但这个顺序更常见）
    用户级 = 基础[:-1] + ["--user", 包名]

    def 跑(参数):
        try:
            return subprocess.run(
                参数, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=超时,
                # GUI 里装 pip 包不能闪控制台窗口
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)), None
        except subprocess.TimeoutExpired:
            return None, "pip 装超时（>%d 秒），多半是在下载大包" % 超时
        except OSError as e:
            return None, "调 pip 失败：%s" % e

    参数们 = [基础] if 在虚拟环境() else [用户级, 基础]
    结果, 错 = 跑(参数们[0])
    if 结果 is None:
        return False, 错
    出 = (结果.stdout or "") + (结果.stderr or "")
    # `--user` 不是处处可用：venv 里不行，**关掉了 user site-packages
    # 的 Python 也不行**（`Can not perform a '--user' install.
    # User site-packages are disabled for this Python.`）。
    # 这种情况原样把 pip 的报错甩给用户，看着像「装不了」，其实只是参数不合。
    # 去掉 --user 再试一次，让 pip 装到它自己认为对的地方。
    if (结果.returncode != 0 and len(参数们) > 1
            and "Can not perform a '--user' install" in 出):
        结果, 错 = 跑(参数们[1])
        if 结果 is None:
            return False, 错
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
    # 同 装PyPI：`-y`、`-r` 之类会被 pip 当成自己的选项，
    # 而不是包名 —— 一个手滑就能让它去读 requirements 文件。
    if not 包名 or 包名.startswith("-"):
        return False, (
            "包名不合法：「%s」。包名不能为空、也不能以 - 开头（那会被 pip "
            "当成选项）。" % 包名)
    # 与 装PyPI 同口径：卸载也得用发行包名（yaml → PyYAML），
    # 否则 `pip uninstall yaml` 卸不掉真正装上的 PyYAML。
    try:
        import pypi映射

        包名 = pypi映射.安装名(包名) or 包名
    except 可恢复异常:  # noqa: BLE001
        pass
    命令 = pip命令()
    if 命令 is None:
        return False, "找不到 pip，卸不了。"
    try:
        结果 = subprocess.run(
            命令 + ["uninstall", "--yes", 包名], capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=超时,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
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
    在库 = set(库目录里的包())
    行们 = []
    失败 = []
    for 包名, 版本 in 条目们:
        已装版本 = ""
        if 包名 in 记录 and isinstance(记录[包名], dict):
            已装版本 = str(记录[包名].get("版本", ""))
        if 包名 not in 在库:
            # 记录写着版本、目录却不在（被手工删了或库被清过）时不能跳过，
            # 否则反复提示「已经是 1.0.0，跳过」，一运行却找不到包。
            if 版本:
                已装版本 = ""
        if 包名 in 在库 and 版本 and 已装版本 and 依赖声明.比较版本(已装版本, 版本) >= 0:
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
    # 记录文件丢了/被手改过时，包目录还在 —— 那些包其实是"装着"的。
    # 只看记录会报"缺 X"，用户去装又会得到"已经装过"，自相矛盾。
    在库 = set(库目录里的包())
    缺 = []
    for 包名, 版本 in 条目们:
        已装版本 = ""
        if 包名 in 记录 and isinstance(记录[包名], dict):
            已装版本 = str(记录[包名].get("版本", ""))
        if 包名 not in 在库:
            # 只有记录、库里没包：实际没装（记录可能是删目录后留下的）。
            if 已装版本 and 版本 and 依赖声明.比较版本(已装版本, 版本) < 0:
                缺.append("%s（要 %s，记录 %s，但库里找不到）" % (包名, 版本, 已装版本))
            else:
                缺.append(包名)
            continue
        if not 已装版本:
            # 目录/单文件在、版本不明：算装上了，但版本对不对没法判断
            continue
        if 版本 and 依赖声明.比较版本(已装版本, 版本) < 0:
            缺.append("%s（要 %s，现在 %s）" % (包名, 版本, 已装版本))
    return 条目们, 缺
