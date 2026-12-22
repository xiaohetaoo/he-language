# -*- coding: utf-8 -*-
"""可恢复异常边界：把散落各处的宽泛 `except Exception` 收成一份白名单。

设计原则
--------
1. 业务代码只捕获**这里明确列出的可恢复异常**，不再一网打尽所有 `Exception`；
   这样编程错误（如把 `TypeError` 写错位置的 bug）不会被悄悄吞掉。
2. 仍必须“任何异常都不能拖垮用户流程”的极少数边界，集中在 `宽异常白名单`
   中列明文件与理由，并由 `测试/质量门禁.py` 统一校验。
3. 纯逻辑模块只依赖本文件，不引入 Qt / 界面代码，可被 `--快` 测试复用。
"""

#: 业务代码允许统一捕获的可恢复异常（标准库内可预期的失败类别）。
可恢复异常 = (
    OSError,
    EOFError,
    ImportError,
    LookupError,          # KeyError / IndexError 的基类
    ValueError,
    TypeError,
    UnicodeError,
    AttributeError,
    NameError,
    RuntimeError,         # 含 RecursionError
    ArithmeticError,      # 含 ZeroDivisionError / OverflowError
    AssertionError,
    SyntaxError,
    StopIteration,
    StopAsyncIteration,
)

#: 允许保留 `except Exception` 的集中边界（文件名 -> 理由）。
宽异常白名单 = {
    "错误记录.py": "诊断记录器自身失败绝不能再抛异常拖垮主流程；集中在记录器收口",
    "核运行.py": "用户程序顶层执行边界：任何用户抛出的异常都要转成诊断输出，SystemExit/KeyboardInterrupt 已单独处理",
    "核命令行.py": "交互模式逐段 exec 用户代码的边界：要把用户代码抛出的任意异常显示出来并继续交互",
    "_启动Qt.py": "打包版 --自检界面 的总兜底：异常若抛给 PyInstaller 无窗口引导器会弹模态框，无人点击时进程永久卡死（2026-12-22 CI 实测卡 180 秒），必须转成退出码",
}