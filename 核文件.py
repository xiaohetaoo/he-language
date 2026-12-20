# -*- coding: utf-8 -*-
"""核语言源码文件读写：编码探测、原子写与失败说明。

从 ``核.py`` 的第五节抽出来，让内核的转译器、命令行入口与文件 I/O
分开维护。这里不导入 ``核``，也不导入 Qt/Tk；``核.py`` 在原来的位置
重新导出这些名字，旧调用方（``核.写源码文件`` 等）不需要改。

约定：
  · 编辑器内部一律用 LF；写盘前按调用方给的行尾转换。
  · 写盘是原子替换（同目录临时文件 + ``os.replace``），不截断用户文件。
  · 读源码按 BOM / UTF-8 / GBK 系依次探测，并返回可回写的编码名。
"""

import os
import tempfile


#: 读源码时会依次尝试的编码。顺序有意义：UTF-8-sig 必须排在 UTF-8 前面，
#: 否则 BOM 会被当成正文留在第一行（`x = 1` 前面多一个不可见字符）。
#: gb18030 排在 gbk 之后：它是 GBK 的超集，能解出 gbk 解不了的
#: 四字节中文（如 𠀀 这类扩展区汉字）。gbk 能解的先按 gbk 标，
#: 保存时仍按原编码写回，不会把普通 GBK 文件悄悄标成 gb18030。
读编码顺序 = ("utf-8-sig", "utf-8", "gbk", "gb18030")


def _保存失败说明(错误, 路径):
    """把「保存失败」底下的 OSError 翻成一句人话。

    以前一律 `"保存失败：%s" % e`，用户看到的是
    `[WinError 5] 拒绝访问。: 'D:\\…\\a.xht.核工坊.tmp' -> 'D:\\…\\a.xht'`
    —— 那串临时文件名和英文 Errno 对他没有任何用处，他需要知道的是
    「为什么写不进去、我该关掉什么」。按 errno 分类给结论。
    """
    import errno as _errno

    号 = getattr(错误, "errno", None)
    if 号 in (_errno.EACCES, _errno.EPERM):
        return (
            "保存失败：「%s」写不进去 —— 文件是只读的，或者正被别的程序"
            "占用（开着它的编辑器/预览器/杀毒扫描）。\n"
            "        先关掉占用它的程序；只读的话在文件属性里去掉「只读」。"
            % 路径
        )
    if 号 == _errno.ENOSPC:
        return "保存失败：磁盘空间不够了，腾出空间再存（%s）。" % 路径
    if 号 == _errno.EROFS:
        return "保存失败：「%s」在只读磁盘/光盘上，写不进去。" % 路径
    if 号 in (_errno.EBUSY, _errno.ETXTBSY):
        return "保存失败：「%s」正被占用，关掉那个程序再存。" % 路径
    if 号 in (_errno.ENOENT, _errno.ENOTDIR):
        return "保存失败：「%s」所在的文件夹不见了（被删掉或移走了）。" % 路径
    if 号 in (_errno.EISDIR,):
        return "保存失败：「%s」是文件夹，不能当文件名用。" % 路径
    if 号 in (_errno.ENAMETOOLONG,):
        return "保存失败：文件名太长，换个短一点的名字（%s）。" % 路径
    return "保存失败：%s" % 错误


def 读失败说明(错误, 路径):
    """把读取失败的 OSError/解码错误翻成一句中文（单行，给状态栏用）。

    打开文件失败最常看到的两种原文：
        `[Errno 13] Permission denied: 'D:\\…\\a.xht'`
        `'utf-8' codec can't decode byte 0xd6 in position 0`
    前者要告诉用户「被谁挡着」，后者要告诉用户「这不是乱码文件，
    是编码没认出来」—— 都不是把 Errno 原样抛给用户能解决的。
    """
    import errno as _errno

    if not (路径 or "").strip():
        return "没有给文件路径，读不了。"
    if isinstance(错误, UnicodeDecodeError):
        return ("「%s」的编码认不出来（不是 UTF-8 / GBK 系）：可能是 UTF-16、"
                "二进制文件，或文件头坏了。" % 路径)
    号 = getattr(错误, "errno", None)
    if 号 in (_errno.EACCES, _errno.EPERM):
        return ("「%s」没有读取权限：文件被别的程序占用、被系统锁住，"
                "或者设了访问限制。" % 路径)
    if 号 in (_errno.ENOENT, _errno.ENOTDIR):
        return "「%s」不存在了（可能刚被删掉或移走）。" % 路径
    if 号 == _errno.EISDIR:
        return "「%s」是文件夹，不是文件。" % 路径
    if 号 in (_errno.EBUSY, _errno.ETXTBSY):
        return "「%s」正被别的程序占用，先关掉它。" % 路径
    if 号 == _errno.EIO:
        return "「%s」读取出错：磁盘/网络盘可能有硬件问题。" % 路径
    return "「%s」读不了：%s" % (路径, 错误)


def _准备写入路径(路径, 编码):
    if not 路径:
        return None, (False, 编码 or "utf-8", "", "保存失败：没有给文件名。")
    if os.path.islink(路径):
        路径 = os.path.realpath(路径)
    if os.path.isdir(路径):
        return None, (False, 编码 or "utf-8", "", "保存失败：「%s」是文件夹，不能当文件名用。" % 路径)
    if 路径.endswith((".", " ")):
        return None, (False, 编码 or "utf-8", "",
                      "保存失败：文件名结尾不能是点或空格（Windows 会把它悄悄吃掉）。")
    return 路径, None


def _编码出文本(出文, 编码):
    def _编码(用="utf-8"):
        try:
            return 出文.encode(用), 用, ""
        except (LookupError, UnicodeEncodeError):
            return 出文.encode("utf-8"), "utf-8", 用

    数据, 实编码, 换编码 = _编码(编码 or "utf-8")
    bom表 = {
        "utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff",
        "utf-32-le": b"\xff\xfe\x00\x00", "utf-32-be": b"\x00\x00\xfe\xff",
    }
    if 实编码 in bom表:
        数据 = bom表[实编码] + 数据
    return 数据, 实编码, 换编码


def _原子写字节(路径, 数据):
    目录 = os.path.dirname(os.path.abspath(路径))
    if 目录 and not os.path.isdir(目录):
        os.makedirs(目录, exist_ok=True)
    文件号, 临时 = tempfile.mkstemp(
        prefix=".核工坊-", suffix=".tmp", dir=目录 or None)
    try:
        with os.fdopen(文件号, "wb") as f:
            f.write(数据)
            f.flush()
            os.fsync(f.fileno())
        os.replace(临时, 路径)
        临时 = ""
    finally:
        if 临时:
            try:
                os.remove(临时)
            except OSError:
                pass


def 写源码文件(路径, 文本, 编码="utf-8", 行尾="\n"):
    """原子写一份源码/文本文件，按指定编码与行尾。

    返回 (成功, 实际编码, 被换掉的编码, 错误消息)：
      · 成功时后两项分别是 "" 与 ""（"被换掉的编码" 非空表示原编码存不下）；
      · 失败时 成功=False，错误消息是一句中文。
    """
    路径, 错误 = _准备写入路径(路径, 编码)
    if 错误 is not None:
        return 错误
    出文 = (文本 or "").replace("\r\n", "\n").replace("\r", "\n")
    if 行尾 and 行尾 != "\n":
        出文 = 出文.replace("\n", 行尾)
    数据, 实编码, 换编码 = _编码出文本(出文, 编码)
    try:
        _原子写字节(路径, 数据)
        return True, 实编码, 换编码, ""
    except (OSError, ValueError) as e:
        return False, 实编码, 换编码, _保存失败说明(e, 路径)
def 读源码(路径, 返回编码=False, 严格=False):
    """读源码。`返回编码=True` 时返回 (文本, 实际用的编码)。

    `严格=True`：几种候选编码都解不出来时**抛 UnicodeDecodeError**，
    而不是用替换符（U+FFFD）假装读到了。
    给「在项目中查找」这类需要「命中就是真命中」的场景用（P1-13）：
    带替换符的文本里搜「苹果」永远搜不到，还会让人以为文件里没有。
    默认 False 保持老行为 —— 打开文件时用替换符读出来，
    至少用户还能看到大半内容，比打不开强。

    为什么要把编码也告诉调用方：核工坊打开一个 GBK 文件、改一个字、保存，
    以前一律按 UTF-8 写回 —— 文件编码被**静默**改掉了。用别的工具
    （记事本以外的编辑器、批处理脚本、老项目里的其他文件）再打开就乱码。
    编辑器记住原编码、保存时按原编码写回，才不会悄悄改掉用户文件的编码。

    返回的编码名可直接传给 `open(..., encoding=…)`：
      · 有 BOM 的 UTF-8 → `utf-8-sig`（写回时会重新带上 BOM）
      · 无 BOM 的 UTF-8 → `utf-8`
      · GBK 系        → `gbk` / `gb18030`
      · 带 BOM 的 UTF-16/32 → 显式字节序（`utf-16-le` / `utf-16-be` /
        `utf-32-le` / `utf-32-be`）。**保存时请走 写源码文件**：它按这个名字
        补回同样的 BOM；直接 open(encoding=…) 会丢掉 BOM，或（旧的
        `"utf-16"`）把 BE 文件写成 LE。

    注意不能直接用 `utf-8-sig` 试探无 BOM 文件：Python 的 utf-8-sig 解码器
    对**没有** BOM 的字节序列也能成功解码（BOM 是可选的），于是所有
    UTF-8 文件都会被标成 `utf-8-sig`，保存时全部凭空多出一个 BOM。
    所以先按字节判 BOM，再决定用哪个解码器。
    """
    if not 路径:
        # 与 写源码文件 对称：空路径要抛 OSError（调用方按 OSError 兜），
        # 而不是让 open("") 抛一句没有文件名的 FileNotFoundError。
        import errno as _errno

        raise OSError(_errno.ENOENT, "没有给文件路径", 路径)
    with open(路径, "rb") as f:
        数据 = f.read()
    # —— UTF-16 / UTF-32 先认 BOM ——
    # 记事本的「Unicode」「Unicode big endian」存出来就是这两种，
    # 中文 Windows 上初学者很容易选到。以前只认 UTF-8 BOM，这类文件
    # 会掉进 GBK / 替换符分支，读出来每隔一个字符夹一个 NUL，
    # 编译时报一句英文 `source code string cannot contain null bytes`，
    # 用户完全不知道是「编码选错了」。
    # UTF-32 的 BOM 以 FF FE 开头，必须排在 UTF-16 前面判。
    for BOM, 编码 in (
        (b"\xff\xfe\x00\x00", "utf-32-le"),
        (b"\x00\x00\xfe\xff", "utf-32-be"),
        (b"\xff\xfe", "utf-16-le"),
        (b"\xfe\xff", "utf-16-be"),
    ):
        if 数据.startswith(BOM):
            try:
                文本 = 数据[len(BOM):].decode(编码)
            except UnicodeDecodeError:
                # 别 break：FF FE 既是 UTF-32LE 的 BOM 也是 UTF-16LE 的，
                # 按 UTF-32 解不开时还要让下面的 UTF-16 再试一次。
                continue
            # 返回**带字节序**的名字：保存时 写源码文件 会按它补回同样的 BOM。
            # 以前一律返回 "utf-16"，写盘永远变成 LE —— 一个「Unicode
            # big endian」的文件存一次字节序就被翻转了。
            return (文本, 编码) if 返回编码 else 文本
    有BOM = 数据.startswith(b"\xef\xbb\xbf")
    顺序 = ("utf-8-sig",) if 有BOM else ("utf-8", "gbk", "gb18030")
    for 编码 in 顺序:
        try:
            文本 = 数据.decode(编码)
            return (文本, 编码) if 返回编码 else 文本
        except UnicodeDecodeError:
            continue
    if 严格:
        raise UnicodeDecodeError(
            "utf-8", 数据, 0, max(0, min(len(数据), 1)),
            "既不是 UTF-8 也不是 GBK，无法安全读取",
        )
    文本 = 数据.decode("utf-8", errors="replace")
    return (文本, "utf-8") if 返回编码 else 文本