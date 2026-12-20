# -*- coding: utf-8 -*-
"""工坊界面层共享的轻量公共工具。

这里只放不依赖主窗、也不反向导入任何界面模块的小函数，
供 `核工坊Qt.py` 与拆分后的界面助手共同使用，避免循环导入。
"""


def 还活着(对象):
    """PySide6 的包装对象还在不在？

    Python 层还拿着引用不代表底层 C++ 对象还在 —— 只要有人调过
    deleteLater（关闭文档就是这么干的），下一轮事件循环它就被销毁，
    之后读任何属性都会抛
        RuntimeError: Internal C++ object (...) already deleted
    所有「异步回调里再用旧引用」的地方都要先过这一关。
    """
    try:
        from shiboken6 import isValid
    except ImportError:       # 理论上不会发生，PySide6 一定带 shiboken6
        return True
    return isValid(对象)


_静态检查模块 = None


def 取静态检查():
    """惰性导入并缓存 `静态检查` 模块，避免启动时同步加载。"""
    global _静态检查模块
    if _静态检查模块 is None:
        import 静态检查

        _静态检查模块 = 静态检查
    return _静态检查模块