# -*- coding: utf-8 -*-
"""一键跑完全部回归测试。

打包前会自动调用它（见 测试/打包Qt.py）。任何一项不过就返回 1，
避免把有问题的版本打成 exe 发出去。

用法：python 测试/跑全部.py          # 全量（界面测试在后台离屏跑）
       python 测试/跑全部.py --快    # 只跑 13 项核心回归
       python 测试/跑全部.py --前台  # 界面测试用真实窗口（会弹到前台）
"""

import hashlib
import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import tempfile

根目录 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def 目录指纹():
    """把源码树里「测试绝不该改动」的文件做一遍指纹。

    为什么要有这个：测试里只要有人对当前文档按下保存，而那个文档又恰好
    是从例子目录打开的，就会把仓库里的示例文件写掉。真的发生过 ——
    实测 测试/冒烟Qt.py 每次都刷新 例子/01_你好.xht 的 mtime。
    单独看「文件内容没变」是看不出来的，只有内容碰巧被改坏时才暴露，
    那时已经查不出是谁干的。所以在这里留一道闸：跑完对一遍指纹。
    """
    结果 = {}
    目标 = [os.path.join(根目录, "例子")]
    for 名 in os.listdir(根目录):
        全 = os.path.join(根目录, 名)
        if os.path.isfile(全) and 名.rsplit(".", 1)[-1].lower() in (
            "py", "md", "json", "txt", "cmd",
        ):
            目标.append(全)
    for 项 in 目标:
        if os.path.isfile(项):
            文件集 = [项]
        else:
            # __pycache__ / 未定义.txt 之类的运行产物不用管，只看 .xht
            文件集 = [
                os.path.join(目录, 名)
                for 目录, _, 名们 in os.walk(项)
                for 名 in 名们
                if 名.endswith(".xht")
            ]
        for 全 in 文件集:
            try:
                with open(全, "rb") as f:
                    结果[全] = hashlib.md5(f.read()).hexdigest()
            except OSError:
                continue
    return 结果


测试集 = [
    ("内核自测", "自测.py"),
    ("对照表自检", "自检对照表.py"),
    ("Qt 功能自测", "自测Qt.py"),
    ("逐项验证（菜单/对话框/运行）", "逐项验证Qt.py"),
    ("输入自测（吞字）", "输入自测.py"),
    ("界面可见性审查", "审查可见性.py"),
    ("冒烟（真实运行程序）", "冒烟Qt.py"),
    ("窗口缩放与边缘判定", "查缩放.py"),
    # —— 以下为 0.0.11 代码审查新增 ——
    ("高亮与翻译一致性", "查高亮一致.py"),
    ("自动配对括号行为", "查配对.py"),
    ("Tab / Shift+Tab 缩进行为", "查缩进.py"),
    ("查找与替换行为", "查替换.py"),
    ("拖放引用管理", "查拖放.py"),
    ("切换注释行为", "查注释切换.py"),
    ("菜单动作不泄漏", "查菜单泄漏.py"),
    # —— 以下为 0.0.12 帮助 / 折叠 / 版本控制 ——
    ("帮助功能", "查帮助.py"),
    ("代码折叠", "查折叠.py"),
    ("版本控制接入", "查版本控制.py"),
    ("git 查询并发上限", "查版本控制并发.py"),
    # —— 以下为 0.0.13 问题清单修复新增 ——
    ("语法高亮优先级", "查高亮.py"),
    ("命令行入口", "查命令行.py"),
    ("配置原子写", "查配置.py"),
    ("赋值绑定识别", "查绑定.py"),
    ("中文引号折叠边界", "查引号.py"),
    ("保存行尾保真（CRLF/LF）", "查行尾.py"),
    # —— 以下为破坏性 bug 审查新增（数据绝不能悄悄消失）——
    ("破坏性回归", "查破坏性.py"),
    ("内核病态输入", "查内核极端.py"),
    ("语法差分（核语言 vs Python）", "查语法差分.py"),
    ("包管理器（安装/导入/卸载/安全）", "查包管理器.py"),
    ("PyPI 中文名映射", "查PyPI映射.py"),
    ("新功能（依赖声明/补语言/静态检查/编译）", "查新功能.py"),
    ("作用域（绑定名按作用域区分）", "查作用域.py"),
    ("并列抛出与异常括号", "查抛出.py"),
    ("未使用的变量", "查未使用.py"),
    ("打包版挂载本机库", "查外部库.py"),
    ("标准库中文别名", "查模块别名.py"),
    ("match/case 匹配", "查匹配.py"),
    ("格式化（保守版）", "查格式化.py"),
    ("后台任务信号生命周期", "查后台任务.py"),
    ("启动导入轻量性", "查启动导入.py"),
    ("文件清单一致性", "清单一致性.py"),
    # —— 2026-12-17：维护性护栏（拆分后的依赖方向 / 清单 / 窄接口）——
    ("维护性护栏", "查维护性.py"),
    ("占位文字对齐（像素级）", "查占位对齐.py"),
    ("缩进三处口径一致", "查缩进口径.py"),
    ("导出为 Python", "查导出.py"),
    # —— 以下为 0.1.6 跨行括号折叠与只读 diff 视图 ——
    ("版本控制面板与 diff", "查版本面板.py"),
    ("主题对比度", "查对比度.py"),
    # —— 以下为 0.2.9 后续审查新增：引用过期 / diff 全宽 / 清单落点 ——
    ("对话框与面板健壮性", "查健壮性.py"),
    ("已修改标记双向同步", "查已改.py"),
    # —— 以下为 0.1.9 标准库（核数学库 / 核随机库）——
    ("标准库（核数学库 / 核随机库）", "查标准库.py"),
    # —— 以下为 0.2.2 方头括号【】——
    ("方头括号（【】→[]）", "查方头括号.py"),
    # —— 以下为 0.2.3 扩展标准库（时间 / 路径 / 系统 / JSON / 网络）——
    ("扩展标准库（时间/路径/系统/JSON/网络）", "查扩展库.py"),
    # —— 以下为 0.3.2 静态检查误报预算（数字字面量 / 跨行串 / 核在）——
    ("静态检查误报预算", "查静态检查.py"),
    # —— 以下为 0.3.8 维护性：Qt/Tk 共用纯逻辑 ——
    ("界面共用纯逻辑", "查界面核心.py"),
    # —— 以下为 2026-12-13：回归默认后台离屏，不弹窗抢焦点 ——
    ("测试安静性（默认不弹窗）", "查测试安静.py"),
    ("链接防护（符号链接/目录联接）", "查链接防护.py"),
    # —— 2026-12-16：编辑器补全 / 项目查找面板 / 报错定位 / 大纲 / 标签会话 ——
    ("增强功能（补全/项目查找/报错定位/大纲/标签会话）", "查增强功能.py"),
]

#: `--快` 模式只跑这一组核心回归，用于改一行代码后快速确认没有碰坏
#: 内核、界面纯逻辑、配置、后台任务和版本控制；**默认仍是全量**，
#: 打包前的 `打包Qt.py` 也不带参数，因此不会误用快速集发版。
#: 这里按脚本名而不是索引登记，测试集重排时不会串位；新增测试默认
#: 只进全量，确认它足够快且覆盖核心路径后再决定是否加入。
快测脚本 = {
    "自测.py",
    "自检对照表.py",
    "查高亮一致.py",
    "查配对.py",
    "查缩进.py",
    "查替换.py",
    "查注释切换.py",
    "查配置.py",
    "查行尾.py",
    "查链接防护.py",
    "查界面核心.py",
    "查后台任务.py",
    "查启动导入.py",
    "查版本控制并发.py",
    # 结构护栏和清单登记很快，放进快测集，改完模块立刻能发现漏登记/破接口
    "清单一致性.py",
    "查维护性.py",
}

#: 这些脚本不是回归测试，而是打包、截图、生成清单等一次性工具。
#: 新增测试必须登记进 `测试集`；新增工具必须登记到这里，二者只能选一。
#: 以前没有这道闸，测试目录里有 20 多个脚本从不被执行，也没人发现。
非回归脚本 = {
    "打包.py",
    "打包启动器.py",
    "打包Qt.py",
    "打包Zip.py",
    # —— Microsoft Store 发布材料（0.3.9 起，2026-12-08）——
    # 都是生成器/打包器，不是回归测试：
    #   生成商店图标.py   → 41 个 MSIX 图标尺寸
    #   生成商店截图.py   → 6 张 1920×1080 商店截图
    #   打包MSIX.py       → 打成 .msix 包（调 makeappx）
    "生成商店图标.py",
    "生成商店截图.py",
    "打包MSIX.py",
    "查商店素材.py",
    "发布Release.py",
    "关联文件类型.py",
    "归档版本.py",
    "截图证据.py",
    "截图专项.py",
    "截图Qt.py",
    "量启动.py",
    "量折叠.py",
    "拟名.py",
    "跑全部.py",
    "生成对照表.py",
    "生成图标.py",
    "视觉审查_补漏.py",
    "视觉审查_放大.py",
    "视觉审查_深度.py",
    "视觉审查.py",
    "文件清单.py",
    "测试工具.py",
    "验exe界面.py",
    "验exe内核.py",
}


def 检查测试登记():
    """返回测试登记问题列表；空列表表示「目录里每个脚本都有归属」。

    两类问题都要报：
    1. 测试目录里有 .py 既没登记进 `测试集`，也不在 `非回归脚本` 里；
    2. `测试集` 登记了脚本，但文件根本不存在。

    第 2 类以前只打印「跳过」就 continue，失败列表里没有它 ——
    回归仍然显示「全部通过」。这是最危险的一种假绿：测试文件被误删、
    改名或写错路径，CI 依然绿。
    """
    问题 = []
    已登记 = [脚本 for _, 脚本 in 测试集]
    for 脚本 in sorted(快测脚本 - set(已登记)):
        问题.append("快测集里的脚本没有登记进测试集：%s" % 脚本)
    for 脚本 in sorted(set(已登记)):
        if 已登记.count(脚本) > 1:
            问题.append("重复登记：%s（测试集 里出现了 %d 次）"
                        % (脚本, 已登记.count(脚本)))
        if 脚本 in 非回归脚本:
            问题.append("归属冲突：%s 同时在 测试集 和 非回归脚本 里" % 脚本)
        if not os.path.isfile(os.path.join(根目录, "测试", 脚本)):
            问题.append("登记了但文件不存在：%s" % 脚本)
    目录 = os.path.join(根目录, "测试")
    for 名 in sorted(os.listdir(目录)):
        if not 名.endswith(".py"):
            continue
        if 名 in 已登记 or 名 in 非回归脚本:
            continue
        问题.append("未登记测试脚本：%s（请登记进 测试集，或加入 非回归脚本）" % 名)
    return 问题


def 静态检查():
    """对生产模块跑 pyflakes；没装就跳过并提示，不算失败。

    pyflakes 是可选的开发依赖：普通用户只想运行核语言，不应该被迫装
    lint 工具。CI 会安装 `requirements-dev.txt`，那里有 pyflakes。
    """
    if importlib.util.find_spec("pyflakes") is None:
        print("\n--- 静态检查（pyflakes）")
        print("  -- 未安装 pyflakes，跳过（可选开发依赖）")
        return []
    模块们 = sorted(
        名 for 名 in os.listdir(根目录)
        if 名.endswith(".py") and os.path.isfile(os.path.join(根目录, 名))
    )
    print("\n--- 静态检查（pyflakes，%d 个生产模块）" % len(模块们))
    结果 = subprocess.run(
        [sys.executable, "-m", "pyflakes", *模块们],
        cwd=根目录, capture_output=True,
    )
    输出 = (结果.stdout or b"").decode("utf-8", "replace").strip()
    错误 = (结果.stderr or b"").decode("utf-8", "replace").strip()
    if 结果.returncode == 0:
        print("  ok   pyflakes 无告警")
        return []
    合并 = (输出 + "\n" + 错误).strip()
    for 行 in 合并.splitlines()[-20:]:
        安全打印("  " + 行)
    print("  !! pyflakes 发现告警，见上")
    return ["pyflakes 静态检查"]


def 安全打印(文本):
    """把子进程输出打到当前控制台，遇到编不进去的字符就降级。

    这个函数是一次真实崩溃的产物：子进程输出里混进了非 UTF-8 字节，
    `decode("utf-8", "replace")` 把它变成 U+FFFD（替换符），
    而 Windows 控制台默认 GBK 又编不出 U+FFFD —— print 直接抛
    UnicodeEncodeError。结果是：所有测试都跑完了、结果也赢了，
    却在打印汇总时崩掉，退出码非 0，**看着像回归失败**。
    回归工具的输出必须按最窄的编码假设来写：编不进去的字符降级成 ?，
    替换符本身直接丢掉（它不携带任何信息）。
    """
    if "\ufffd" in 文本:
        文本 = 文本.replace("\ufffd", "")
    编码 = getattr(sys.stdout, "encoding", None) or "gbk"
    出 = []
    for 字符 in 文本:
        try:
            字符.encode(编码)
            出.append(字符)
        except (UnicodeEncodeError, LookupError):
            出.append("?")
    try:
        print("".join(出))
    except UnicodeEncodeError:
        # 兜底：真编不出来就整个降级成 ASCII，绝不能因为打印而让回归报失败
        print("".join(出).encode("ascii", "ignore").decode("ascii"))


def 强行删(函数, 路径, _异常):
    """Windows 上 git 对象的文件是只读的，直接 rmtree 删不掉。

    参数说明（术语白话版）：`函数` 是 shutil 原本要执行的动作（删文件
    或删空目录），`路径` 是卡住的那一项。先去掉只读属性再重试一次；
    仍然失败就放弃，不让清理本身把回归判成失败。
    """
    try:
        os.chmod(路径, stat.S_IWRITE)
        函数(路径)
    except OSError:
        pass


def 主(参数=None):
    参数 = list(sys.argv[1:] if 参数 is None else 参数)
    快 = "--快" in 参数
    # 界面测试默认**离屏**：真实窗口会在跑回归时一个个弹到前台抢焦点，
    # 用户在用电脑做别的事时非常烦。离屏平台照样能渲染、取像素、量布局，
    # 回归要验的东西都在。
    #
    # 只有显式 `--前台` 才用真实窗口 —— 需要肉眼确认时再开。
    # 不写成「只在没设 QT_QPA_PLATFORM 时才设」：用户环境里可能早就设了
    # windows，那样默认还是会弹窗，和「默认安静」的口径相反。
    前台 = "--前台" in 参数
    if 前台:
        if sys.platform == "win32":
            平台 = "windows"
        elif sys.platform == "darwin":
            平台 = "cocoa"
        else:
            平台 = "xcb"
    else:
        平台 = "offscreen"
    选集 = [项 for 项 in 测试集 if 项[1] in 快测脚本] if 快 else 测试集
    print("=" * 62)
    print("核工坊 · %s回归测试" % ("快速" if 快 else "全量"))
    print("=" * 62)
    print("界面测试：%s" % ("真实窗口（--前台）" if 前台 else "后台离屏，不弹窗"))
    # **所有测试的临时文件都关在这一只笼子里，跑完整只删掉。**
    #
    # 以前每项测试各自 mkdtemp 就不管了：一次回归能在 %TEMP% 里留几十个
    # 目录，几十轮下来攒了一千多个（约定第 2 条明确要求每轮清临时文件）。
    # 各测试脚本内部的 mkdtemp 没法逐个去改（46 个脚本），但 tempfile 认
    # TEMP/TMP 环境变量，子进程会继承 —— 把整棵 temp 根指到这里，
    # 它们建的目录就全落在笼子里，最后 rmtree 一次全清。
    临时根 = tempfile.mkdtemp(prefix="核工坊回归根_")
    环境 = dict(os.environ)
    环境["PYTHONIOENCODING"] = "utf-8"
    # 所有子测试统一走同一个 Qt 平台：`--前台` 时是真窗口，
    # 否则离屏。写在父进程环境里，子脚本各自的 setdefault 不会打架。
    环境["QT_QPA_PLATFORM"] = 平台
    环境["TEMP"] = 环境["TMP"] = 环境["TMPDIR"] = 临时根
    try:
        # 把配置目录指到临时目录：测试会改界面设置并写盘，若直接写到项目里，
        # 跑一次回归就把用户真实的字号/制表宽/行号开关覆盖掉了
        # （曾经把制表宽写成 2，导致下一次自测按「应为 4」失败）。
        临时配置 = os.path.join(临时根, "配置")
        os.makedirs(临时配置, exist_ok=True)
        环境["核工坊_配置目录"] = 临时配置
        测前 = 目录指纹()
        失败项 = []
        登记问题 = 检查测试登记()
        if 登记问题:
            print("\n--- 测试登记检查")
            for 问题 in 登记问题:
                安全打印("  !! " + 问题)
            失败项.append("测试登记检查")
        else:
            print("\n--- 测试登记检查：%d 个测试 + %d 个工具脚本，均有归属"
                  % (len(测试集), len(非回归脚本)))
        for 序号, (名称, 脚本) in enumerate(选集):
            路径 = os.path.join(根目录, "测试", 脚本)
            if not os.path.exists(路径):
                print("\n--- %s：失败（找不到 %s）" % (名称, 脚本))
                失败项.append(名称)
                continue
            print("\n--- %s（%s）" % (名称, 脚本))
            # 每个测试集用独立的配置目录，避免上一项改的设置影响下一项
            环境["核工坊_配置目录"] = os.path.join(临时根, "配置_%02d" % 序号)
            os.makedirs(环境["核工坊_配置目录"], exist_ok=True)
             # **必须给超时**：任何一套测试挂住（对话框没关、子进程卡死）
            # 都会让整个回归无限等待 —— 本地看不出进度，CI 里就是
            # 跑到 6 小时上限被强杀，日志也留不下。
            # 单套正常 1~10 秒，最慢的（打包/版本控制）也就半分钟，
            # 10 分钟还没跑完一定是卡住了，直接判失败并写明是哪一套。
            try:
                结果 = subprocess.run(
                    [sys.executable, 路径], cwd=根目录, env=环境,
                    capture_output=True, timeout=600,
                )
            except subprocess.TimeoutExpired:
                print("  !! 超时（>600 秒）：%s" % 名称)
                print("     子进程可能卡在对话框或死循环上，手动跑一遍：")
                print("     py -3 测试\\%s" % 脚本)
                失败项.append(名称)
                continue
            输出 = (结果.stdout or b"").decode("utf-8", "replace")
            错误 = (结果.stderr or b"").decode("utf-8", "replace")
            # unittest 把结果写在 stderr，所以两边都要看
            合并 = (输出 + "\n" + 错误).strip()
            # 只打印尾部若干行，前面太长的细节没必要刷屏
            行 = [行 for 行 in 合并.splitlines() if 行.strip()]
            for 行 in 行[-14:]:
                安全打印("  " + 行)
            if 结果.returncode != 0:
                失败项.append(名称)
        失败项.extend(静态检查())
        测后 = 目录指纹()
    finally:
        # 不管成功失败都清笼子；清不掉也不该把回归判成失败（文件可能还被
        # 某个刚退出的子进程短暂占用），只提示一句。
        try:
            shutil.rmtree(临时根, onerror=强行删)
        except Exception:  # noqa: BLE001
            pass
        if os.path.exists(临时根):
            print("\n（提示：临时目录没能完全删掉，可手动清 %s）" % 临时根)

    print("\n--- 源码树有没有被测试写脏 ---")
    测后 = 目录指纹()
    动了 = sorted(
        全 for 全 in set(测前) | set(测后) if 测前.get(全) != 测后.get(全)
    )
    if 动了:
        失败项.append("源码树被测试改动")
        print("  !! 下列文件在跑测试期间被改动：")
        for 全 in 动了:
            print("     %s" % os.path.relpath(全, 根目录))
        print("     两种可能：①某个测试把仓库里的文件写脏了（要修测试）；")
        print("                ②跑测试的同时有人在改源码（那就重跑一遍）。")
        print("     无论哪种，这一轮的测试结果都不能作数。")
    else:
        print("  ok   例子与顶层源码文件都没被改动（%d 个文件）" % len(测前))

    print("\n" + "=" * 62)
    if 失败项:
        print("回归失败 %d 项：%s" % (len(失败项), "、".join(失败项)))
        return 1
    print("%s回归通过（%d 项测试集）" % ("快速" if 快 else "全量", len(选集)))
    return 0


if __name__ == "__main__":
    sys.exit(主())
