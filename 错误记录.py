# -*- coding: utf-8 -*-
"""统一的异常诊断记录（纯 Python、零第三方依赖）。

以前各模块里大量宽泛 `except Exception: pass`，出错时界面照常运行、
日志里却什么也没有 —— 用户说「刚才还好好的，怎么没反应」时无从查起。
这里提供一个有界的环形记录：

* 内存里保留最近 `上限` 条（默认 200），每条含时间、来源、异常类型、
  消息、抛出位置（最后的栈帧）；
* 同步追加到配置目录下的 `错误记录.jsonl`，文件超过 `上限` 行时自动
  裁到最近 `上限` 条（先读入再原子替换，避免越写越大）；
* 记录本身失败必须静默（写日志不能再抛异常拖垮主流程）。

用法：
    import 错误记录
    错误记录.记录("运行收尾", e)          # 在 except 块里
    错误记录.记录("外部库探测", 说明="探测超时")
"""

import json
import os
import threading
import time
import traceback

from 异常边界 import 可恢复异常

上限 = 200
_锁 = threading.Lock()
_内存 = []


def _记录文件路径():
    try:
        import 配置
        os.makedirs(配置.配置目录(), exist_ok=True)
        return os.path.join(配置.配置目录(), "错误记录.jsonl")
    except 可恢复异常:  # 配置模块不可用或目录不可写时退回用户目录
        try:
            return os.path.join(os.path.expanduser("~"), ".核工坊_错误记录.jsonl")
        except 可恢复异常:
            return None


def _异常信息(异常):
    if 异常 is None:
        return "", "", ""
    类型 = type(异常).__name__
    消息 = str(异常)
    位置 = ""
    try:
        帧们 = traceback.extract_tb(异常.__traceback__)
        if 帧们:
            帧 = 帧们[-1]
            位置 = "%s:%s:%s" % (帧.filename, 帧.lineno, 帧.name)
    except 可恢复异常:
        pass
    return 类型, 消息[:500], 位置


def _整理消息(消息, 说明):
    if not 消息 and 说明:
        return str(说明)[:500]
    if 说明 and 消息:
        return ("%s：%s" % (说明, 消息))[:500]
    return 消息


def _推导错误码(异常, 显式):
    码 = str(显式 or "")
    if 码 or 异常 is None:
        return 码
    try:
        import 诊断代码
        return 诊断代码.错误码(异常)
    except 可恢复异常:
        return ""


def 记录(来源, 异常=None, 说明="", 详情=None, 错误码=""):
    """记录一条异常/异常情况，返回记录字典（失败时返回 None，绝不抛出）。"""
    try:
        类型, 消息, 位置 = _异常信息(异常)
        消息 = _整理消息(消息, 说明)
        条目 = {
            "时间": time.strftime("%Y-%m-%d %H:%M:%S"),
            "来源": str(来源 or "未知")[:80],
            "异常类型": 类型,
            "消息": 消息,
            "位置": 位置,
            "详情": str(详情)[:1000] if 详情 else "",
            "错误码": _推导错误码(异常, 错误码),
        }
        with _锁:
            _内存.append(条目)
            del _内存[:-上限]
            路径 = _记录文件路径()
            if 路径:
                try:
                    with open(路径, "a", encoding="utf-8") as f:
                        f.write(json.dumps(条目, ensure_ascii=False) + "\n")
                    if (len(_内存) == 1 or len(_内存) >= 上限
                            or os.path.getsize(路径) > 上限 * 600):
                        _裁剪文件(路径)
                except OSError:
                    pass
        return 条目
    except Exception:  # noqa: BLE001 - 记录失败不能再抛
        return None


def _裁剪文件(路径):
    try:
        with open(路径, encoding="utf-8", errors="replace") as f:
            行们 = f.readlines()
        if len(行们) <= 上限:
            return
        保留 = 行们[-上限:]
        临时 = 路径 + ".tmp"
        with open(临时, "w", encoding="utf-8") as f:
            f.writelines(保留)
        os.replace(临时, 路径)
    except OSError:
        pass


def 取最近(条数=20):
    """返回最近 `条数` 条记录的拷贝（新→旧）。"""
    try:
        数量 = max(1, int(条数))
    except (TypeError, ValueError):
        数量 = 20
    with _锁:
        return list(reversed(_内存[-数量:]))


def 清空():
    """清掉内存中的最近记录（文件保留，供测试/排障用）。"""
    with _锁:
        _内存.clear()


def 格式化(条目):
    码 = 条目.get("错误码") or ""
    前缀 = "[%s] " % 码 if 码 else ""
    行 = "%s[%s] %s %s" % (前缀, 条目.get("时间", ""), 条目.get("来源", ""),
                          条目.get("异常类型", ""))
    消息 = 条目.get("消息") or ""
    位置 = 条目.get("位置") or ""
    if 消息:
        行 += "：" + 消息
    if 位置:
        行 += "（%s）" % 位置
    return 行