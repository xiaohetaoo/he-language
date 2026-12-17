# AI 提示词：提交 核工坊 到 Microsoft Store

> **给谁看**：另一个 AI 执行者。
> **项目路径**：`D:\dsh\dsh5`
> **版本**：0.6.0（2026-12-17 发布到 GitHub）
> **任务**：把 核工坊 打成 MSIX 并提交到 Microsoft Store。

---

## 一、先搞清楚你能做什么

微软商店提交分成两段：

| 段 | 内容 | 你能做吗 |
|---|---|---|
| **A. 本地准备** | 打 MSIX、签名、验证包完整性 | ✅ **能做，全部做完** |
| **B. 网页提交** | 登录 Partner Center、上传包、填列表、点提交 | ⚠️ **看你的能力** |

**如果**你有浏览器操作能力（能打开网页、点击、填表）→ 阶段 B 也做。
**如果**没有 → 阶段 B 只输出一份清单给用户，**不要假装做了**。

---

## 二、铁律（违反即失败）

### 🔴 1. Identity Name 没填真实值 → 立刻停

商店的 `Identity Name` 必须是 Partner Center 给的**真实值**
（形如 `0E3B96CF.609877AA4824A`）。项目里的 `商店素材/identity.json`
当前是占位值 `待填.待填`。

**用占位值打的包能装、能跑，但传到商店必然被拒。**

检查方法：

```powershell
cd D:\dsh\dsh5
py -3 -c "import json;d=json.load(open(r'商店素材/identity.json',encoding='utf-8'));print(d['IdentityName'])"
```

看到 `待填.待填` → **停下来，报告**：
「Identity Name 还是占位值，需要用户去 Partner Center → 产品标识 复制真实值填进 identity.json 的第 8 行」。

**不要**自己编一个、**不要**用「核核工具箱」的
（`0E3B96CF.609877AA4824A` 是另一个应用的专属 ID，用了会提交失败）。

### 🔴 2. 证书私钥绝对不能上传

以下文件**不许**打包、不许上传、不许提交到 git：

```
*.pfx  *.p12  *.cer  *.pvk
商店素材/证书/
```

它们已被 `.gitignore` 挡住。**如果你发现要传这些，立刻停。**

> 例外：`.cer`（公钥）可以在本地用于验证，但不进商店包。

### 🔴 3. 不要用自签名证书提交商店

项目里有一张本地测试证书（`CN=NuclearWorkshop`，指纹 `2D493C4D…`）。
**它只能本地装包测试，不能提交商店** —— 微软要求受信任的代码签名证书。

正式提交必须用**商业代码签名证书**，且证书的 Subject 必须和
`identity.json` 里的 `Publisher` **完全一致**。

### 🔴 4. 版本号不能退

商店要求新提交的版本号**大于**上一次。核工坊**从未提交过**，
所以 `0.6.0` 是首次，可以用。但如果你以后重做，
必须先确认「上一次提交的版本号」。

### 🔴 5. 每一步都要「确认真的做到了」

- `makeappx pack` 返回 0 ≠ 包能用 → 要解包 + 跑 exe
- 上传成功 ≠ 商店接受 → 要看 Partner Center 的报错

### 🔴 6. 失败最多重试 2 次

还失败就**停**，写清楚报错。

---

## 三、阶段 A：本地准备（必做）

### A.1 环境检查

```powershell
cd D:\dsh\dsh5

# 工作区必须干净
git status --porcelain

# 版本号
Select-String -Path 核.py -Pattern '^版本 = '

# 打包工具在不在
Test-Path "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\makeappx.exe"

# 素材齐不齐（会自动生成 identity.json 模板）
py -3 测试\打包MSIX.py --自检
```

**期望**：
- 工作区输出为空
- `版本 = "0.6.0"`
- makeappx 存在 → `True`
- 自检 → `素材自检：全部齐全 ✅`

### A.2 打 onedir 版（MSIX 用它，不用 onefile）

```powershell
py -3 -u 测试\打包Qt.py --目录 --跳过测试 *> "$env:TEMP\onedir.txt"
Get-Content "$env:TEMP\onedir.txt" -Encoding UTF8 | Select-String "打包完成|自检通过|EXIT="
```

**期望**：`打包完成：...dist\核工坊Qt\核工坊Qt.exe`、`自检通过`、`EXIT=0`

> ⏱ **约 15 分钟**。脚本会先跑一遍回归，别以为卡住了。
>
> **为什么用 onedir 不用 onefile**：
> onefile 每次启动要把 112 MB 解压到 `%TEMP%`（实测 3~5 秒）。
> MSIX 本身就是安装包，onedir 启动快得多。

检查产物：

```powershell
Test-Path "dist\核工坊Qt\核工坊Qt.exe"
(Get-ChildItem "dist\核工坊Qt" -Recurse -File).Count    # 期望 2600+
```

### A.3 打 MSIX

```powershell
py -3 测试\打包MSIX.py *> "$env:TEMP\msix.txt"
Get-Content "$env:TEMP\msix.txt" -Encoding UTF8 | Select-String "已生成|失败|EXIT="
```

**期望**：`已生成：D:\dsh\dsh5\dist\核工坊-0.6.0-x64.msix（约 113 MB）`

> ⏱ 约 3~5 分钟（2660 个文件）。
>
> ⚠️ **如果报「identity.json 仍是占位值」** → 走铁律 1，停下来报告。
> 想先打一个本地测试包可以加 `--占位`，但**那个包不能提交商店**。

### A.4 验证包（不能只看返回码）

```powershell
$mk = "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\makeappx.exe"
$d = "$env:TEMP\msix_verify"
Remove-Item -Recurse -Force $d -ErrorAction SilentlyContinue
& $mk unpack /p "dist\核工坊-0.6.0-x64.msix" /d $d /o
```

**三项必须全过**：

```powershell
# ① 文件数
(Get-ChildItem $d -Recurse -File).Count          # 期望 2700+

# ② 图标 41 个
(Get-ChildItem "$d\Assets" -File).Count          # 期望 41

# ③ 解包后的 exe 真的能跑（**这条最重要**）
$env:QT_QPA_PLATFORM = "offscreen"
$p = Start-Process -FilePath "$d\核工坊Qt.exe" -ArgumentList "--自检界面" -PassThru -NoNewWindow -Wait
"退出码: $($p.ExitCode)"                          # 期望 0
Remove-Item Env:\QT_QPA_PLATFORM
```

> 第 ③ 条是「确认真的做到了」的核心：包里的文件完整、能启动。
> 只清单文件数量不够 —— 缺一个模块也会静默退出。

### A.5 检查 manifest 关键字段

```powershell
Get-Content "$d\AppxManifest.xml" -Encoding UTF8 | Select-String "Identity|Name=|Publisher=|Version=|Executable="
```

**逐项核对**：

| 字段 | 应该是什么 |
|---|---|
| `Name` | Partner Center 的真实 Identity Name（**不是** `待填.待填`） |
| `Publisher` | 商业证书的 Subject（和证书完全一致） |
| `Version` | `0.6.0.0`（**4 段**，MSIX 要求） |
| `Executable` | `核工坊Qt.exe` |
| `EntryPoint` | `Windows.FullTrustApplication` |
| `Resource Language` | `zh-CN`（界面只有中文，不要加 en-US） |

### A.6 签名

**这一步需要正式证书。** 两种方式：

```powershell
# 方式一：用证书指纹（推荐，不用 pfx 文件）
py -3 测试\打包MSIX.py --签名指纹 <证书SHA1指纹>

# 方式二：用 pfx 文件
py -3 测试\打包MSIX.py --签名 证书.pfx --密码 <密码>
```

**期望**：`签名完成`，且包里出现 `AppxSignature.p7x`（约 1600 字节）。

验证签名：

```powershell
$signtool = "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\signtool.exe"
& $signtool verify /pa /v "dist\核工坊-0.6.0-x64.msix"
```

- `Successfully verified` → 通过
- `certificate chain terminated in a root` → **自签名证书的预期现象**，
  说明用的是测试证书，**不能提交商店**
- 其他报错 → 停下来报告

### A.7 ⚠️ Publisher 必须等于证书的 Subject（最容易卡住的地方）

`identity.json` 的 `Publisher` 当前是：

```
CN=0E67E93B-4CC4-43FA-B144-173855F4BBFC
```

**这是 Partner Center 给发布者的 GUID 形式值，是对的。**

但项目里的自签名测试证书是 `CN=NuclearWorkshop` ——
**两者不一致**。后果：

| 场景 | 结果 |
|---|---|
| Manifest 声明 `CN=0E67E93B-…` + 用 `CN=NuclearWorkshop` 签名 | ❌ **装不上**（签名与身份不匹配） |
| Manifest 声明 `CN=NuclearWorkshop` + 用同名证书签名 | ✅ 能本地装（但**不能提交商店**） |
| Manifest 声明 `CN=0E67E93B-…` + 用 Subject 相同的**商业证书**签名 | ✅ 能提交商店 |

**所以你只有两条路**：

**路线 1：只验证打包流程，不测安装**

```powershell
py -3 测试\打包MSIX.py --占位        # 用 ASCII 占位 Identity
```

打出来的包能 `makeappx unpack`、能跑里面的 exe、能验证结构，
但**不能装、不能提交**。这条路用来确认「打包流程没坏」。

**路线 2：正式提交**

需要一张 Subject 为 `CN=0E67E93B-4CC4-43FA-B144-173855F4BBFC`
的商业代码签名证书。如果用户手上的证书 Subject 不是这个值，
**必须先让用户确认**：要么改证书，要么改 `identity.json` 的 Publisher
去匹配证书 —— **两者必须完全一致，一个字符都不能差**。

**不要**自己改 `Publisher` 去「凑」证书。这个值决定商店认不认这个包。

---

## 四、阶段 B：网页提交（看你的能力）

### B.1 你要提交的东西

| 项 | 在哪 |
|---|---|
| MSIX 包 | `dist\核工坊-0.6.0-x64.msix` |
| 商店文案 | `商店素材\商店文案.md`（13 节，逐栏复制） |
| 截图 6 张 | `商店素材\截图\*.png`（1920×1080） |
| 隐私政策 URL | `https://xiaohetaoo.github.io/he-language/privacy.html`（已实测 200） |
| 支持邮箱 | 用户提供 |

### B.2 Partner Center 提交流程

```
1. 打开 https://partner.microsoft.com/dashboard
2. 用**组织账号**登录（xxx@xxx.onmicrosoft.com）
   ⚠️ 个人 MSA（@qq.com 这类）会陷入登录循环 —— 这是已知问题
3. 应用 → 核工坊 → 开始更新
4. 程序包 → 上传 dist\核工坊-0.6.0-x64.msix
5. 等「程序包验证」通过（几分钟）
6. 商店列表 → 逐节填（用 商店文案.md 的内容）：
   · 描述（长/短）
   · 产品功能（14 条）
   · 关键词（7 个）
   · 截图（6 张，按顺序上传）
   · 系统要求
   · 年龄分级（IARC 问卷，答案见文案第 6 节）
   · 定价（免费）
   · 市场（建议只选「中国」）
   · 隐私政策 URL
   · 支持联系方式
7. 审阅并提交
8. 预处理（几分钟）→ 认证（1~24 小时）→ 发布
```

### B.3 如果你做不了网页操作

**输出这份清单给用户**，并说明「我做不了网页操作，以下是你要点的步骤」：

```markdown
## 需要你在 Partner Center 手动做的事

1. 登录（组织账号）
2. 上传 `D:\dsh\dsh5\dist\核工坊-0.6.0-x64.msix`
3. 商店列表按 `商店素材\商店文案.md` 填：
   - 描述（第 2 节）
   - 产品功能 14 条（第 3 节）
   - 关键词 7 个（第 4 节）
   - 截图 6 张（`商店素材\截图\`）
   - 系统要求（第 5 节）
   - 年龄分级问卷（第 6 节，全答「否」→ 3+）
   - 定价：免费
   - 市场：中国
   - 隐私政策 URL：`https://xiaohetaoo.github.io/he-language/privacy.html`
     （**已实测 200，直接用** —— 这是 Jekyll 渲染后的地址，
     不带 `.html` 的 `/privacy` 是 404）
   - 支持邮箱：（待填）
4. 审阅并提交
```

---

## 五、必须停下来报告的 6 种情况

| 情况 | 报告什么 |
|---|---|
| Identity Name 是 `待填.待填` | 「需要用户去 Partner Center 拿真实值」 |
| 没有商业代码签名证书 | 「自签名证书不能提交商店」 |
| 隐私政策 URL 是空的 | 「需要有公开可访问的隐私政策地址」 |
| `makeappx pack` 失败 | 完整报错 + 尝试次数 |
| 解包后 exe 退出码 ≠ 0 | 完整 stdout/stderr |
| Partner Center 报错 | 完整错误文本 + 截图（如果可能） |

**不要**自己编 Identity、**不要**用自签名证书硬上、
**不要**跳过验证直接上传。

---

## 六、最终汇报格式

```markdown
# 微软商店提交报告

## ✅ 本地准备

| 项 | 结果 | 证据 |
|---|---|---|
| onedir 打包 | 完成 | dist\核工坊Qt\ 共 <N> 文件 |
| MSIX 打包 | 完成 | 核工坊-0.6.0-x64.msix（<X> MB） |
| 包结构 | <N> 文件 / 41 图标 | makeappx unpack |
| 包内 exe | 退出码 0 | --自检界面 |
| Manifest | Identity=<值> / Version=0.6.0.0 | 逐项核对 |
| 签名 | <完成/未完成> | signtool verify |

## ⚠️ 商店提交

<做了什么 / 为什么没做 / 需要用户做什么>

## 🔴 阻塞项

<必须用户提供的东西>
```

---

## 七、命令速查

```powershell
cd D:\dsh\dsh5

# 检查
git status --porcelain
py -3 测试\打包MSIX.py --自检
py -3 -c "import json;d=json.load(open(r'商店素材/identity.json',encoding='utf-8'));print(d['IdentityName'])"

# 打包
py -3 -u 测试\打包Qt.py --目录 --跳过测试      # onedir，约 15 分钟
py -3 测试\打包MSIX.py                          # MSIX，约 3~5 分钟
py -3 测试\打包MSIX.py --签名指纹 <SHA1>        # 签名

# 验证
$mk = "C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\makeappx.exe"
& $mk unpack /p "dist\核工坊-0.6.0-x64.msix" /d "$env:TEMP\v" /o
(Get-ChildItem "$env:TEMP\v" -Recurse -File).Count
(Get-ChildItem "$env:TEMP\v\Assets" -File).Count

# 商店
https://partner.microsoft.com/dashboard
```

---

## 八、最后一句

**Identity Name 和证书是硬门槛。** 这两个没有，包做得再好也提交不了。

先做阶段 A（本地准备），把能做的做完；阶段 B 缺什么就报告什么。
**不要编造值来「让它跑通」。**