# -*- coding: utf-8 -*-
"""Qt 版打包入口。"""
import os
import sys
from 异常边界 import 可恢复异常

这里 = os.path.dirname(os.path.abspath(__file__))
if 这里 not in sys.path:
    sys.path.insert(0, 这里)

def 主():
    基 = getattr(sys, '_MEIPASS', 这里)
    for 子 in ('', '素材'):
        目录 = os.path.join(基, 子) if 子 else 基
        if os.path.isdir(目录) and 目录 not in sys.path:
            sys.path.insert(0, 目录)
    参数 = sys.argv[1:]
    if 参数 and 参数[0] == '--自检界面':
        目录 = 参数[1] if len(参数) > 1 else '.'
        # 自检必须**正常退出进程**，不能把异常交给 PyInstaller 引导器
        # （它会弹模态错误框，在无人点击的 CI 上表现为永久卡死）。
        # 这里是**极少数必须一网打尽的边界**：自检的任何异常（含 MemoryError
        # 等非可恢复异常）都不能交给 PyInstaller 引导器弹框卡死 CI。
        # 已登记在 异常边界.宽异常白名单（附理由），由 测试/质量门禁.py 校验。
        try:
            return _自检(目录)
        except Exception as e:  # noqa: BLE001 - 见上方说明与白名单登记
            _写自检进度(目录, '自检异常退出：%s: %s' % (type(e).__name__, e))
            return 2
    if 参数 and 参数[0] == '--内核':
        # 作为解释器运行用户程序：exe 自带内核，目标机器无需 Python
        # 必须走 主入口()，它内部会调 准备输出()/准备输入()。
        # 直接调 命令行() 会绕过这两个：exe 里 stdin 是 gbk，
        # 用户中文输入会变成乱码（「小明」→「灏忔槑」）；
        # stdout 也保持系统编码，管道读取时同样是乱码。
        import 核
        sys.argv = ['核'] + 参数[1:]
        return 核.主入口()
    import 核工坊Qt
    # 双击 .xht / 选中多个文件「打开方式 → 核工坊」时，系统把路径作为
    # argv 传进来；以前这里直接 启动() 不带参数，参数被无声丢掉，
    # 打包版只能先开窗口再手动打开文件（Tk 旧版一直是带参数启动的）。
    return 核工坊Qt.启动(参数)

def _不覆盖的名字(目录, 名):
    """自检产物不覆盖同目录下用户已有的同名文件。

    正常打包自检会先把输出目录清空，所以第一次仍用固定名；
    只有用户手工把 --自检界面 指到已有文件的目录时才加序号。
    """
    import os as _os
    路径 = _os.path.join(目录, 名)
    if not _os.path.exists(路径):
        return 路径
    基, 后 = _os.path.splitext(名)
    序 = 2
    while True:
        候选 = _os.path.join(目录, "%s_%d%s" % (基, 序, 后))
        if not _os.path.exists(候选):
            return 候选
        序 += 1


def _取应用():
    from PySide6.QtWidgets import QApplication
    应用 = QApplication.instance()
    return 应用 if 应用 is not None else QApplication([])


def _自检样式svg数(窗):
    """当前主题 QSS 里引用到的 .svg 数，路径拼错时能暴露。"""
    try:
        import 主题 as _主题
        _等宽 = None
        _字体方法 = getattr(窗, "等宽字体名", None)
        if callable(_字体方法):
            _等宽 = _字体方法()
        样式 = _主题.生成样式(窗.主题, 窗.字号, _等宽)
        return 样式.count(".svg")
    except 可恢复异常:  # noqa: BLE001 - 自检不能因为它整个挂
        return 0


def _自检基础报告(窗, 基):
    from PySide6.QtWidgets import QLabel as _QLabel
    import 核
    return {
        '运行方式': 'Qt 打包 exe',
        '界面版本': 核.版本,
        '顶行': 窗.顶行.项目名.text(),
        '竖条按钮': list(窗.竖条.钮们),
        '竖条图标齐全': all(not b.icon().isNull() for b in 窗.竖条.钮们.values()),
        '竖条有设置': '设置' in 窗.竖条.钮们,
        '顶行有设置': any('设置' in c.toolTip() for c in 窗.顶行.findChildren(_QLabel)),
        '标签数': 窗.标签栏.count(),
        '图标存在': os.path.exists(os.path.join(基, '素材', '核图标.ico')),
        '界面素材齐全': all(
            os.path.exists(os.path.join(基, '素材', _名))
            for _名 in ('关闭_深.svg', '关闭_浅.svg',
                        '关闭_深_悬停.svg', '关闭_浅_悬停.svg')),
        '主题引用关闭图标': _自检样式svg数(窗),
        '对照表行数': len(窗.对照.toPlainText().splitlines()),
        '启动字号': 窗.字号,
    }


def _自检字号(窗, 应用, 报告):
    try:
        _编 = 窗.当前
        _原字号 = 窗.字号
        窗.设字号(10)
        应用.processEvents()
        _小 = _编.fontMetrics().height()
        窗.设字号(20)
        应用.processEvents()
        _大 = _编.fontMetrics().height()
        报告['字号行高_10pt'] = _小
        报告['字号行高_20pt'] = _大
        报告['字号真的生效'] = bool(_大 > _小)
        报告['行号跟随字号'] = bool(
            _编.行号.fontMetrics().height() == _大)
        窗.设字号(_原字号)
        应用.processEvents()
        报告['恢复后字号'] = 窗.字号
    except 可恢复异常 as e:
        报告['字号检查失败'] = str(e)


def _自检模块导入(报告):
    for _名 in ('帮助窗口', '版本控制', '版本控制窗口'):
        try:
            __import__(_名)
            报告['模块_' + _名] = True
        except 可恢复异常 as e:
            报告['模块_' + _名] = '导入失败：%s' % e


def _自检版本控制(窗, 报告):
    try:
        import 版本控制
        _项目 = 窗.项目目录
        报告['版本控制_探测目录'] = _项目
        报告['版本控制可用'] = bool(版本控制.状态(_项目).get('可用'))
    except 可恢复异常 as e:
        报告['版本控制可用'] = '检查失败：%s' % e
    try:
        import 帮助窗口
        报告['读到归档版本数'] = len(帮助窗口.已归档版本(窗.项目目录))
    except 可恢复异常 as e:
        报告['读到归档版本数'] = '失败：%s' % e


def _自检文档折叠(窗, 应用, 报告):
    try:
        窗.打开说明文档()
        应用.processEvents()
        报告['打开说明文档'] = 窗.标签栏.count() > 1
    except 可恢复异常 as e:
        报告['打开说明文档'] = '失败：%s' % e
    try:
        _编2 = 窗.当前
        _编2.置文本('核定义 f()：\n    核说(1)\n核说(2)\n')
        _块 = _编2.document().findBlockByNumber(0)
        报告['折叠可用'] = bool(_编2.可折叠(_块))
        if _编2.可折叠(_块):
            _编2.切换折叠(_块)
            应用.processEvents()
            报告['折叠真的生效'] = not _编2.document().findBlockByNumber(1).isVisible()
            _编2.全部展开()
    except 可恢复异常 as e:
        报告['折叠可用'] = '失败：%s' % e


def _自检收尾(窗, 输出目录, 报告):
    import json
    try:
        窗.grab().save(_不覆盖的名字(输出目录, '自检_Qt.png'))
    except 可恢复异常 as e:
        报告['截图失败'] = str(e)
    报告路径 = _不覆盖的名字(输出目录, '自检报告.json')
    with open(报告路径, 'w', encoding='utf-8') as f:
        json.dump(报告, f, ensure_ascii=False, indent=2)
    # **打印只是顺手输出，报告早已写进文件**。绝不能因为打印失败抛异常：
    # windowed 程序的 stdout 编码可能是 cp1252（未设 PYTHONIOENCODING 时），
    # 中文 json 一 encode 就 UnicodeEncodeError；异常抛到顶层后 PyInstaller
    # 的无窗口引导器会弹模态「Fatal Error」框等点击 —— 在 CI 上无人点击，
    # 进程一直挂到超时（2026-12-22 CI 实测：报告已生成、进程卡死 180 秒）。
    try:
        print(json.dumps(报告, ensure_ascii=False, indent=2))
    except 可恢复异常:   # UnicodeError / AttributeError（stdout 为 None）等
        pass


def _写自检进度(输出目录, 步骤):
    """自检每步都往磁盘写一个进度文件 —— **即使之后卡死也能读到卡在哪步**。

    为什么要落盘而不是 print：打包版是 windowed（runw.exe），没有控制台，
    stdout 可能是 None 或管道；进程一旦被 modal 对话框或后台线程拖住，
    管道里什么也读不到。写文件不依赖这些，超时后仍能读出来。
    """
    try:
        with open(os.path.join(输出目录, '自检进度.txt'), 'w',
                  encoding='utf-8') as _f:
            _f.write(步骤 + '\n')
    except OSError:
        pass


def _自检(输出目录):
    import time as _t
    os.makedirs(输出目录, exist_ok=True)
    _写自检进度(输出目录, '1/7 导入核工坊Qt')
    import 核工坊Qt
    基 = getattr(sys, '_MEIPASS', 这里)
    _写自检进度(输出目录, '2/7 创建 QApplication')
    应用 = _取应用()
    _写自检进度(输出目录, '3/7 构造主窗')
    窗 = 核工坊Qt.主窗()
    _写自检进度(输出目录, '4/7 显示主窗与等待 3 秒')
    窗.show()
    截止 = _t.time() + 3.0
    while _t.time() < 截止:
        应用.processEvents()
        _t.sleep(0.02)
    _写自检进度(输出目录, '5/7 基础报告与字号检查')
    报告 = _自检基础报告(窗, 基)
    _自检字号(窗, 应用, 报告)
    _写自检进度(输出目录, '6/7 模块导入/版本控制/折叠检查')
    _自检模块导入(报告)
    _自检版本控制(窗, 报告)
    _自检文档折叠(窗, 应用, 报告)
    _写自检进度(输出目录, '7/7 写报告并退出')
    _自检收尾(窗, 输出目录, 报告)
    _写自检进度(输出目录, '已完成，退出中')
    应用.quit()
    return 0


if __name__ == '__main__':
    sys.exit(主())
