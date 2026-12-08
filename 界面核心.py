# -*- coding: utf-8 -*-
"""两套界面共用的纯逻辑。

这里的函数不碰 Qt/Tk 控件，只处理路径、磁盘签名和行尾。
放这里的目的：Qt 版和 Tk 版以前各写一份「规范路径 / 取磁盘签名 /
认行尾」，改一处漏一处的风险已经实际发生过。纯逻辑先收拢到一处，
界面层只负责把结果画出来；以后要改比较口径，只动这个文件。

不属于这里的东西：弹窗、状态栏文字、控件布局 —— 那些仍然留在各自
界面里，避免把两套 UI 的生命周期绑在一起。
"""

import os


#: 界面上「能当文本打开」的后缀。
#: 项目树、拖放、打开对话框、快速打开都从这里取，避免各写一份：
#: 加一个后缀时漏掉一处，就会出现「树里看得见、对话框里打不开」。
可打开后缀 = (".xht", ".py", ".txt", ".md", ".json")

#: 项目树/项目内查找/快速打开共同不显示的条目。
#: 构建目录、打包入口、界面自己的配置和 F9 生成的未定义清单都不是
#: 用户的项目源码；一套界面显示、另一套隐藏，会让人以为文件丢了。
项目隐藏项 = (
    "__pycache__", "build", "dist", "build_v001", "release",
    "_启动Qt.py", "工坊配置.json", "未定义.txt",
)


def 规范路径(路径):
    """返回用于比较「是不是同一个文件」的规范路径；非法输入返回 None。

    abspath 负责把相对路径、`..` 展开；normcase 在 Windows 上抹平
    大小写和斜杠。两者缺一不可 —— 只 normcase 原始字符串时，
    `a.xht` 与 `D:\\项目\\a.xht` 会被当成两个文件，同一个文件能开出
    两个标签，后保存的把先保存的覆盖掉。
    """
    try:
        return os.path.normcase(os.path.abspath(路径))
    except (TypeError, ValueError):
        return None


def 取磁盘签名(路径):
    """返回 (mtime_ns, 文件大小)；文件不存在/无权限/路径非法时返回 None。

    只比 mtime 秒级精度不够：同一秒内被外部改写看不出来。mtime_ns
    加 size 是两套界面保存前判断「磁盘是否被别人改过」的共同口径。
    """
    try:
        状 = os.stat(路径)
    except (OSError, TypeError, ValueError):
        return None
    return (状.st_mtime_ns, 状.st_size)


def 认行尾(内容):
    """这份文本原本更像 CRLF 还是 LF；编辑器内部一律 LF，写盘时再还原。"""
    return "\r\n" if "\r\n" in (内容 or "") else "\n"
