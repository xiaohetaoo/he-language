# -*- coding: utf-8 -*-
"""统一关闭协调器（工坊关闭.py）的纯逻辑单测：顺序、短路、幂等、兜底。"""

import os
import sys

根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if 根 not in sys.path:
    sys.path.insert(0, 根)

import 工坊关闭


class 记录器:
    def __init__(self):
        self.步骤 = []

    def 记(self, 名, *参数):
        self.步骤.append(名)


class 假定时器:
    def __init__(self, 名, 日志):
        self.名 = 名
        self.日志 = 日志

    def stop(self):
        self.日志.append(self.名)


class 假事件:
    def __init__(self, 日志):
        self.日志 = 日志

    def set(self):
        self.日志.append("取消事件")


class 假池:
    def __init__(self, 日志):
        self.日志 = 日志

    def 等(self, 毫秒):
        self.日志.append("检查池等:%s" % 毫秒)

    def 关闭(self, 毫秒=1000):
        self.日志.append("检查池关闭:%s" % 毫秒)


class 假编辑器:
    def __init__(self, 日志, 崩=False):
        self.日志 = 日志
        self.崩 = 崩

    def 释放资源(self):
        self.日志.append("编辑器释资源")
        if self.崩:
            raise OSError("模拟定时器已销毁")


class 假树助手:
    def __init__(self, 日志):
        self.日志 = 日志

    def _取消后台填目录(self):
        self.日志.append("项目树取消")


class 假查询器:
    def __init__(self, 日志):
        self.日志 = 日志

    def 停(self):
        self.日志.append("版本查询停")


class 假辅助窗:
    def __init__(self, 日志):
        self.日志 = 日志

    def isVisible(self):
        return True

    def close(self):
        self.日志.append("辅助窗关")


class 假主窗:
    def __init__(self, 日志, 崩=False):
        self.日志 = 日志
        self.崩 = 崩
        self._检查代 = 0
        self._检查取消 = 假事件(日志)
        self._检查池 = 假池(日志)
        self._检查中 = True
        self._版本查询 = 假查询器(日志)
        self._项目树助手 = 假树助手(日志)
        self._大纲定时器 = 假定时器("大纲定时停", 日志)
        self._轮询 = 假定时器("轮询停", 日志)
        self.文档集 = [假编辑器(日志, 崩=崩), 假编辑器(日志)]

    def _恢复缩放光标(self):
        self.日志.append("恢复光标")

    def _关掉辅助浮窗(self):
        self.日志.append("关辅助窗")

    def 停止(self, 静默=False):
        self.日志.append("停止运行:%s" % 静默)

    def _等后台收尾(self, 秒):
        self.日志.append("等后台:%s" % 秒)

    def 存配置(self):
        self.日志.append("存配置")


def 测顺序():
    日志 = []
    窗 = 假主窗(日志)
    步骤 = 工坊关闭.收尾(窗, 真退出=True)
    应有 = [
        "恢复光标", "关辅助窗", "停止运行:True", "等后台:2.5",
        "项目树取消", "大纲定时停", "轮询停", "取消事件", "检查池等:3000",
        "检查池关闭:1000", "版本查询停", "编辑器释资源", "编辑器释资源", "存配置",
    ]
    assert 日志 == 应有, 日志
    assert 窗._检查代 == 1 and 窗._检查中 is False and 窗._检查池 is None
    assert 步骤[0] == "恢复缩放光标" and 步骤[-1] == "保存配置", 步骤
    return True


def 测只存配置():
    日志 = []
    窗 = 假主窗(日志)
    工坊关闭.收尾(窗, 真退出=False)
    assert 日志 == ["存配置"], 日志
    assert 窗._检查代 == 0 and 窗._检查池 is not None
    return True


def 测某步崩了也继续():
    日志 = []
    窗 = 假主窗(日志, 崩=True)
    原记录 = 工坊关闭.错误记录.记录
    错 = []

    def 假记(位置, e, 说明=None):
        错.append((位置, str(e), 说明))

    工坊关闭.错误记录.记录 = 假记
    try:
        工坊关闭.收尾(窗, 真退出=True)
    finally:
        工坊关闭.错误记录.记录 = 原记录
    assert "存配置" in 日志 and "版本查询停" in 日志, 日志
    assert any("释放编辑器资源" == x[2] for x in 错), 错
    return True


def 测幂等():
    日志 = []
    窗 = 假主窗(日志)
    工坊关闭.收尾(窗, 真退出=True)
    次数1 = len(日志)
    工坊关闭.收尾(窗, 真退出=True)
    追加 = 日志[次数1:]
    assert "检查池等:3000" not in 追加 and "版本查询停" in 追加 and "存配置" in 追加, 追加
    assert 窗._检查代 == 2, 窗._检查代
    return True


for 名, 函数 in (
    ("收尾顺序与状态清理", 测顺序),
    ("真退出=False 只存配置", 测只存配置),
    ("单步失败隔离", 测某步崩了也继续),
    ("重复收尾幂等", 测幂等),
):
    try:
        函数()
        print("[通过]", 名)
    except Exception as e:
        print("[失败]", 名, repr(e))
        raise SystemExit(1) if __name__ == "__main__" else None
print("查关闭协调器：4 项全部通过")