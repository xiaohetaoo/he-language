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
        return _自检(目录)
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


def _自检(输出目录):
    import json, time
    from PySide6.QtWidgets import QLabel as _QLabel
    import 核工坊Qt, 核
    基 = getattr(sys, '_MEIPASS', 这里)
    os.makedirs(输出目录, exist_ok=True)
    应用 = _取应用()
    窗 = 核工坊Qt.主窗()
    窗.show()

    def _样式里的svg数():
        """当前主题的 QSS 里引用了几个 .svg。正常是 4（深/浅 × 悬停）。

        为什么不用 `'关闭图标' in 样式`：那样只看字符串，不看路径对不对。
        数 `.svg` 的 url() 能确认真拼进了 QSS。
        """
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

    import time as _t
    截止 = _t.time() + 3.0
    while _t.time() < 截止:
        应用.processEvents()
        _t.sleep(0.02)
    报告 = {
        '运行方式': 'Qt 打包 exe',
        '界面版本': 核.版本,
        '顶行': 窗.顶行.项目名.text(),
        '竖条按钮': list(窗.竖条.钮们),
        # 栏钮 现在是 QToolButton（为了 :checked 生效），图标走 icon()，
        # 不再有 QLabel.pixmap() —— 旧写法在打包自检里会直接 AttributeError。
        '竖条图标齐全': all(not b.icon().isNull() for b in 窗.竖条.钮们.values()),
        '竖条有设置': '设置' in 窗.竖条.钮们,
        '顶行有设置': any('设置' in c.toolTip() for c in 窗.顶行.findChildren(_QLabel)),
        '标签数': 窗.标签栏.count(),
        '图标存在': os.path.exists(os.path.join(基, '素材', '核图标.ico')),
        # **界面素材（SVG）也必须齐**。
        #
        # 0.3.9 起标签栏关闭按钮改用 `素材/关闭_{深,浅}[_悬停].svg`，
        # 由 `主题.生成样式()` 拼成 QSS 的 `image: url(...)`。
        # 缺了不会报错，只是关闭 X **画不出来**（空白）。
        #
        # 以前自检只验 `核图标.ico`，所以「包缺 SVG」能顺利通过自检 ——
        # 用户装完发现标签关不掉（看不到 X）。这里补上，缺了当场失败。
        '界面素材齐全': all(
            os.path.exists(os.path.join(基, '素材', _名))
            for _名 in ('关闭_深.svg', '关闭_浅.svg',
                        '关闭_深_悬停.svg', '关闭_浅_悬停.svg')),
        # 再让主题真解析一次：QSS 里确实有 4 个 .svg 的 url()。
        # 路径拼错（比如反斜杠被 QSS 吃掉）在这条就能暴露。
        '主题引用关闭图标': _样式里的svg数(),
        '对照表行数': len(窗.对照.toPlainText().splitlines()),
        '启动字号': 窗.字号,
    }
    # 字号必须真的改变渲染尺寸（QSS 优先级坑）：
    # 打包后如果 QSS 里的 font-size 占位符没被替换，
    # 行高会恒等于 16，用户改字号看不到任何变化。
    try:
        _编 = 窗.当前
        # 记住**原来的**字号，检查完还原它。以前一律写死恢复成 12：
        # 用户配置里是 14 的话，跑一次打包自检就把人家的字号改小了。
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
    # 0.0.12 起：帮助与版本控制是运行时 import 的，静态分析扫不到，
    # 打包时若漏了 --hidden-import，这里就会暴露出来（ModuleNotFoundError）。
    for _名, _模块 in (('帮助窗口', None), ('版本控制', None),
                       ('版本控制窗口', None)):
        try:
            __import__(_名)
            报告['模块_' + _名] = True
        except 可恢复异常 as e:
            报告['模块_' + _名] = '导入失败：%s' % e
    try:
        import 版本控制
        # 用主窗的真实项目目录判断（打包版会自动上移一级，见 _默认项目目录）
        _项目 = 窗.项目目录
        报告['版本控制_探测目录'] = _项目
        报告['版本控制可用'] = bool(版本控制.状态(_项目).get('可用'))
    except 可恢复异常 as e:
        报告['版本控制可用'] = '检查失败：%s' % e
    try:
        import 帮助窗口
        # 版本历史读的是项目目录里的 版本/，和用户实际点开时一致
        报告['读到归档版本数'] = len(帮助窗口.已归档版本(窗.项目目录))
    except 可恢复异常 as e:
        报告['读到归档版本数'] = '失败：%s' % e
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
    try:
        窗.grab().save(_不覆盖的名字(输出目录, '自检_Qt.png'))
    except 可恢复异常 as e:
        报告['截图失败'] = str(e)
    报告路径 = _不覆盖的名字(输出目录, '自检报告.json')
    with open(报告路径, 'w', encoding='utf-8') as f:
        json.dump(报告, f, ensure_ascii=False, indent=2)
    print(json.dumps(报告, ensure_ascii=False, indent=2))
    应用.quit()
    return 0

if __name__ == '__main__':
    sys.exit(主())
