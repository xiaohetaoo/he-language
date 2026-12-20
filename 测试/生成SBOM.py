# -*- coding: utf-8 -*-
"""生成 CycloneDX 1.5 软件物料清单（SBOM）。

用法：
    python 测试/生成SBOM.py                    # 写到 dist/核语言-<版本>-sbom.json
    python 测试/生成SBOM.py --输出 路径.json

只依赖标准库，不引入额外工具；运行时依赖从 requirements.txt 单一来源读取，
并附带核心源码树 SHA-256，方便发布物与源码快照对账。
"""

import datetime
import hashlib
import json
import os
import sys
import uuid

这里 = os.path.dirname(os.path.abspath(__file__))
根目录 = os.path.dirname(这里)
for _路 in (根目录, 这里):
    if _路 not in sys.path:
        sys.path.insert(0, _路)

import 文件清单  # noqa: E402
import 核  # noqa: E402


def _解析钉死依赖(路径):
    """读 requirements 文件 → [(名, 版本), ...]；忽略注释、空行与 -r。"""
    项们 = []
    with open(路径, encoding="utf-8") as f:
        for 原行 in f:
            行 = 原行.strip()
            if not 行 or 行.startswith("#") or 行.startswith("-r"):
                continue
            if "==" not in 行:
                raise ValueError("依赖未钉死版本：%s（%s）" % (行, 路径))
            名, 版本 = 行.split("==", 1)
            项们.append((名.strip(), 版本.split(";")[0].strip()))
    return 项们


def 源码指纹():
    """核心源码树内容指纹：路径 + 字节逐一喂给 SHA-256。"""
    哈希 = hashlib.sha256()
    for 名 in sorted(文件清单.核心代码):
        哈希.update(名.encode("utf-8"))
        哈希.update(b"\0")
        with open(os.path.join(根目录, 名), "rb") as f:
            哈希.update(f.read())
        哈希.update(b"\0")
    return 哈希.hexdigest()


def 构造清单(版本=None, 运行依赖=None, 指纹=None, 时间戳=None):
    """构造 CycloneDX 1.5 JSON 字典（纯函数，测试可直接调用）。"""
    版本 = 版本 or 核.版本
    运行依赖 = (运行依赖 if 运行依赖 is not None
                else _解析钉死依赖(os.path.join(根目录, "requirements.txt")))
    指纹 = 指纹 if 指纹 is not None else 源码指纹()
    if 时间戳 is None:
        秒 = os.environ.get("SOURCE_DATE_EPOCH")
        if 秒 and 秒.isdigit():
            时刻 = datetime.datetime.fromtimestamp(int(秒), datetime.timezone.utc)
        else:
            时刻 = datetime.datetime.now(datetime.timezone.utc)
        时间戳 = 时刻.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    序列种子 = "he-language:%s:%s" % (版本, 指纹)
    组件们 = []
    for 名, 版本号 in 运行依赖:
        purl名 = 名.lower().replace("_", "-")
        组件们.append({
            "type": "library",
            "bom-ref": "pypi:%s@%s" % (purl名, 版本号),
            "name": 名,
            "version": 版本号,
            "purl": "pkg:pypi/%s@%s" % (purl名, 版本号),
            "scope": "required",
            "properties": [{"name": "dependency:kind", "value": "runtime"}],
        })
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": "urn:uuid:%s" % uuid.uuid5(uuid.NAMESPACE_URL, 序列种子),
        "version": 1,
        "metadata": {
            "timestamp": 时间戳,
            "tools": [{
                "vendor": "he-language",
                "name": "核语言 SBOM 生成器",
                "version": 版本,
            }],
            "component": {
                "type": "application",
                "bom-ref": "he-language@%s" % 版本,
                "name": "he-language",
                "version": 版本,
            },
            "properties": [
                {"name": "source:core_sha256", "value": 指纹},
                {"name": "source:core_files", "value": str(len(文件清单.核心代码))},
                {"name": "runtime:python", "value": "3.12"},
            ],
        },
        "components": 组件们,
    }


def 写SBOM(输出路径, **参数):
    """生成 SBOM 并原子写入 `输出路径`，返回写出的字典。"""
    清单 = 构造清单(**参数)
    父 = os.path.dirname(os.path.abspath(输出路径))
    os.makedirs(父, exist_ok=True)
    临时 = 输出路径 + ".tmp"
    try:
        with open(临时, "w", encoding="utf-8", newline="\n") as f:
            json.dump(清单, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(临时, 输出路径)
    finally:
        if os.path.exists(临时):
            try:
                os.remove(临时)
            except OSError:
                pass
    return 清单


def _输出路径(argv):
    if "--输出" in argv:
        位置 = argv.index("--输出")
        if 位置 + 1 >= len(argv):
            raise SystemExit("--输出 后面要跟文件路径")
        return argv[位置 + 1]
    return os.path.join(根目录, "dist", "核语言-%s-sbom.json" % 核.版本)


def 主(argv=None):
    参数 = list(sys.argv[1:] if argv is None else argv)
    输出 = _输出路径(参数)
    清单 = 写SBOM(输出)
    print("已生成 SBOM：%s" % 输出)
    print("版本 %s，运行时组件 %d 个，核心源码指纹 %s"
          % (清单["metadata"]["component"]["version"],
             len(清单["components"]),
             清单["metadata"]["properties"][0]["value"][:16]))
    return 0


if __name__ == "__main__":
    raise SystemExit(主())