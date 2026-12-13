# MINI EntryNav2 原生车况监测与 6 ECU 诊断套件（`MINI-EntryNav2-MINIStats`）

**语言 / Language：** [简体中文](README.md) | [English](README.en.md)

> **如果这个项目对你有帮助或启发，欢迎点击右上角点个 Star ⭐ 支持一下！**
>
> **姊妹项目（三套原生插件已在 2021 MINI F56 JCW 同车长期稳定共存）**：
> - **[MINI EntryNav2 CarPlay → 原厂光学 MOST HUD（`mini-entrynav2-carplay-hud`）](https://github.com/cerary/mini-entrynav2-carplay-hud)**：将 iPhone CarPlay 实时导航矢量引导投射到原厂光学风挡抬头显示。
> - **[MINI EntryNav2 JCW 全景运动仪表（`MINI-EntryNav2-JCW-Gauge`）](https://github.com/cerary/MINI-EntryNav2-JCW-Gauge)**：通过原厂 CDS 总线在 1280×480 圆屏上原生渲染同心圆运动仪表（26+ 项实时驾驶数据）。
>
> **原创声明与非商业许可**：本项目全部纯 C / C++98 源码（`mini_stats_worker` 后台诊断守护进程、`libMiniStatsApp.so` 原生中控插件、1280×480 软件渲染管线、EntryNav2 `HeaderAndDetail` 原生滚动列表适配、F56 常用中文故障码词典与主机测试套件）均由作者**从零独立原创编写**，采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 授权，仅限个人学习、技术研究与非商业自用，**严禁任何商业用途**。

专为 **MINI F56 JCW（EntryNav2 ARMv7 Linux 3.12.25，1280×480 中控圆屏）** 打造的纯车内 **MOST 原生车况监测与多模块诊断套件**。无需外接 OBD 蓝牙/Wi-Fi 盒子、不占 OBD-II 接口、不拉任何外接线束，挂入原厂 **「MINI 互联驾驶 / OnlineServices」** 菜单，全程使用原车 iDrive 旋钮、触屏与 `OPTION` 键盲操。

> **🚗 车型适配与使用前置条件（请先阅读）**：
> - 本项目所有 UDS / OBD-II DID 采集定义、B48 + 爱信 8AT 参数换算、`<toolbarHmiState>` 弧形栏安全边界（`x = 4..1100`）、原生 `HeaderAndDetail` 滚动故障码卡片与 139 条 F56 中文码词典，**均基于 2021 款中规 MINI F56 JCW（EntryNav2 固件 `202005181837`，`eglibc 2.15`）实车开发与验证**。
> - 本项目所有运行库提取、离线交叉链接与车机部署操作，**均以“你的 EntryNav2 主机已通过 ENET 开通 `root` SSH 登录权限”为绝对前提**；**出于主机厂版权、系统安全与合规原因，本仓库不提供任何开通/解锁车机 SSH `root` 权限的方法、工具、密钥或刷机教程**。
> - 本仓库仅包含纯源码、自绘单色图标、离线构建脚本、主机单测与部署模板，**不包含任何原厂闭源二进制库（`runtime.tar` / `libvmost*` / `libAppFramework.A.so` / `libCoreFramework.A.so`）或私有调试端 APK**。

---

## 一、实车中控实拍（2021 MINI F56 JCW · EntryNav2）

> 以下均为 **2021 款中规 MINI F56 JCW 实车中控圆屏** 直接拍摄画面（纯 MOST 总线 `0x06/0xF0` 实时数据，未插任何外接 OBD 盒子）。

<p align="center">
  <img src="docs/images/real_01_engine_overview.jpg" alt="实车实拍 01 · 机舱核心总览" width="46%" /><br/>
  <sub><b>图标 1 · 机舱核心总览</b>：B48 1001 RPM · 机油压力 2.47 bar · 高压直喷油轨 350.0 bar · 12V 13.90 V · 6/6 ECU 在线</sub>
</p>

| 图标 2 · 燃油、氧传感与年检排放 8/8 就绪 | 图标 3 · 全车 6 模块 UDS 体检完成（4.69s） |
| :---: | :---: |
| ![实车实拍 02 · 燃油与排放就绪](docs/images/real_02_fuel_emissions.jpg) | ![实车实拍 03 · 全车 6 模块 UDS 体检](docs/images/real_03_ecu_health.jpg) |

<p align="center">
  <img src="docs/images/real_04_interlock_console.jpg" alt="实车实拍 04 · 旋钮操作台与怠速清码互锁" width="52%" /><br/>
  <sub><b>图标 4 · 旋钮操作台与清码安全互锁</b>：实车怠速 706 RPM 时自动触发 <code>已锁定 · 禁止清码</code>，必须先熄火通电（0 RPM）才允许进入二级确认</sub>
</p>

---

## 二、全功能界面图鉴（3:4 竖版代码实渲染）

> 注：海报 P01–P03 中的 4 幅 `State 10` 中控画布由车机同源 C++98 渲染器（[plugin-app/src/stats_draw.cpp](plugin-app/src/stats_draw.cpp)）直接编译输出并叠加原厂 `63×54` 单色图标；P04–P05 中的 `State 14 / 15 / 16` 为按 [stats_app_resources.py](plugin-app/toolchain/stats_app_resources.py) 与 EntryNav2 `Spec_A4A.pbw` 布局规范还原的离线 1:1 渲染预览。

| 01 · 全功能封面与核心架构 | 02 · 实时车况：机舱核心 & 燃油排放 |
| :---: | :---: |
| ![P01 全功能封面](docs/images/poster_01_cover.png) | ![P02 机舱核心与燃油排放](docs/images/poster_02_telemetry.png) |

| 03 · 全车 6 ECU 体检 & 清码互锁看板 | 04 · 原厂旋钮操作台 & 二级安全清码确认 |
| :---: | :---: |
| ![P03 全车6ECU与互锁看板](docs/images/poster_03_ecu_interlock.png) | ![P04 原厂操作台与二级清码](docs/images/poster_04_console_confirm.png) |

<p align="center">
  <img src="docs/images/poster_05_dtc_detail_flow.png" alt="P05 原生两行卡片故障码明细与全交互导图" width="52%" />
</p>

---

## 三、核心架构与车规级安全设计

### 1. 纯 MOST 进程隔离架构（`mini_stats_worker` + `MiniStatsApp`）
- **严格隔离总线与 HMI 渲染进程**：车机 `HmiMain3D` 进程内的 `libMiniStatsApp.so` **零链接 `libvmostclient` / `libcds`**，仅通过非阻塞 `AF_UNIX` 套接字（`/tmp/mini_stats.sock`，单次上限 `≤ 25 ms`）与独立后台守护进程 `mini_stats_worker` 通信，杜绝阻塞车机 UI 主线程。
- **纯 MOST `0x06/0xF0` 通道直连**：`mini_stats_worker` 通过原厂 `libvmostclient.so.1` / `libvmost.so.1` 直连整车诊断路由网关，不占用 OBD-II 物理接口，不影响无线 CarPlay、原厂导航、HUD 或 JCW 仪表。
- **退出即零后台、零总线流量**：切出应用经 `350 ms` 切页防抖确认后自动发送 `SET_PAGE NONE`，`mini_stats_worker` 立即停止所有 MOST 轮询并进入静默待机（**0 CPU 唤醒 / 0 MOST 发包**）；进 4S 店或接入 ISTA/诊断仪前，也可在操作台直接取消勾选 `MOST 自动轮询` 一键静音。

### 2. 4 套实时监测画布（`State 10 · <toolbarHmiState>`）
依托 EntryNav2 原厂左侧弧形图标栏（`58011..58015`），前 4 个图标绑定 `selectAction`，旋转 iDrive 旋钮经过即无闪烁切换单画布（`FNV-1a` 哈希脏检查 + 持久化复用 `zlib` 流）；第 5 个设置滑块图标刻意不绑 `selectAction`，防止滚动经过误跳页：

| 视图 | 刷新节拍 | 核心内容 |
| :--- | :---: | :--- |
| **图标 1 · 机舱核心** | `2 Hz` | 涡轮相对增压（绝压−大气压解算）、机油压力、高压直喷油轨、12V 电压（20 段 LED 条）；中央 F56 俯视热态环 + 6 ECU 状态徽章；右侧 2×4 高频热管理（机油温/水温/IAT/三元催化/AFR λ/点火提前角/ST·LT 修正/MAF 负荷） |
| **图标 2 · 燃油 · 排放** | `1 Hz` | 目标空燃比 λ (`01 44`)、前宽域氧电流 (`01 34`)、后氧电压 (`01 15`)、瞬时喷油速率、排气流量、EVAP 碳罐吹扫、节气门/双路油门踏板 D·E、实际与摩擦扭矩；中栏 **OBD 年检 8 项排放就绪状态（Mode 01 Readiness）**；右栏适配汽油 RON、ECU 底层里程、清码后里程/暖机数及 DME/8AT 硬件号 |
| **图标 3 · 全车 6 ECU** | 按需 / `1 Hz` | 一键 `UDS 19 02 AF` 批量扫描白名单 6 大核心控制器（`DME 0x12 / EGS 0x18 / DSC 0x29 / BDC 0x40 / KOMBI 0x60 / HU 0x63`，约 `4.4 s`），三色分级（0 码绿 / 历史码橙 / 活跃码红），展示响应延迟、UDS 会话与前 3 条故障码及 `+N` 溢出提示 |
| **图标 4 · 清码与控制** | `1 Hz` | 实时安全互锁状态看板（车速 `0 km/h` + 转速 `0 RPM` + MOST 通道）、目标 ECU 摘要与上次清码 `N → 0` 复读回执 |

### 3. 3 套原厂 RHMI 交互页（`State 14 / 15 / 16`）
- **`State 14` · 原厂旋钮操作台（`<hmiState id="14">`）**：纯原生垂直列表控件，集成实时互锁状态、清码回执、全车扫描、目标模块循环切换、直达 `State 16` 明细、触发单模块清码、MOST 轮询总开关与纯内存 RAM 快照导出（`/tmp/mini_stats_last.txt`，零闪存写入）。
- **`State 15` · 二级安全清码确认（`<hmiState id="15">`）**：无法通过普通导航直达，仅在后台独立线程实时复核互锁通过并签发 **15 秒一次性令牌** 后由 `focusEvent 95` 弹出；严格遵循 BMW/MINI 单模块 **`14 FF FF FF`** 规范（严禁 `0xDF` 广播清码、严禁 `0x27`/`0x2E`/`10 02` 写入），清码后自动复读核验并自动回跳原页面刷新（清 `DME` 时自动额外提示年检排放就绪重置风险）。
- **`State 16` · 原生滚动故障码明细（`<hmiState id="16">`）**：直调 EntryNav2 原厂 `<raListModel id="550" modelType="HeaderAndDetail"/>`（规则 `#74` → `LT_Button_A4A_2Row_3Text_CurDyn`），**不受行车 Speedlock 截断**：
  - 每条故障码渲染为上下两行三段原厂卡片（第一行左 `序号 · 6 位十六进制码`、第一行右 `亮灯 / 当前 / 历史 · 状态字节`、第二行通栏中文释义）。
  - 单 ECU 支持最多 **32 条** 故障码，内置 **139 条 F56 / B38 / B48 / 爱信 8AT / DSC / BDC / KOMBI / HU 常用中文故障码词典**（编译期只读 `.rodata` 静态升序表，二分查找 0 堆占用）；未收录码如实展示原始 6 位代码与状态字节，绝不猜测误导。
  - 仅在进入页面或哈希变化时单次推送 `bmw::DataTableBase` 并立即调用 `clear()` 释放，旋钮连续滚动全程由 `HmiMain3D` 原生渲染管线接管，**插件端 0 CPU / 0 IPC / 0 MOST 开销**。

### 4. 防变砖与车机保护纪律
- **120 秒启动崩溃自熔断**：内置 `app-guard`，若 `HmiMain3D` 在启动后 120 秒内连续异常重启 3 次，插件下次开机自动静默退出；也可通过创建 `/var/local/data/MiniStatsApp/app.disable` 免卸载停用。
- **不改原厂服务、零日志落盘**：`systemd` 模板统一 `StandardOutput=null` / `StandardError=null`，运行期零日志文件写入根分区或持久存储。

---

## 四、仓库目录结构

```text
MINI-EntryNav2-MINIStats/
├── build.sh                               # 7 阶段全自动主机测试 + ARMv7 交叉构建与符号审计脚本
├── LICENSE                                # PolyForm Noncommercial License 1.0.0
├── README.md / README.en.md               # 中英双语说明文档
├── docs/images/                           # 5 张 3:4 全功能代码实渲染海报
├── include/ & src/                        # 纯 C 后台 MOST 诊断守护进程 (mini_stats_worker)
├── tests/                                 # C 单元测试 + 编译产物安全审计 (check_worker_safety.py)
├── plugin-app/
│   ├── src/                               # C++98 EntryNav2 PluginApp (libMiniStatsApp.so)
│   │   ├── bmw_framework.hpp              # 离线逆向核验的 PluginApp / DataTableBase / Variant ABI
│   │   ├── mini_stats_app.cpp             # RHMI 控制器、异步互锁线程与脏检查缓存
│   │   ├── stats_draw.cpp / stats_png.hpp # 1280×480 抗锯齿软件渲染器与持久化 zlib 编码器
│   │   ├── stats_dtc_dict.hpp             # 139 条 F56 高频中文 DTC 只读静态词典
│   │   └── stats_client.hpp / stats_ids.hpp / stats_storage.hpp
│   ├── res/                               # 63×54 单色图标生成脚本与字形图集/俯视图离线生成脚本
│   ├── toolchain/                         # RHMI 资源打包 (stats_app_resources.py) + Zig 交叉链接审核
│   ├── package/                           # PluginApp install.sh / uninstall.sh
│   └── tests/                             # C++98 宿主端集成单测、XML 1:1 校验与离线渲染测试
├── systemd/                               # RAM 临时版与持久化版 systemd unit 模板
└── deploy/                                # try-ram.sh (纯内存试用) / install.sh / uninstall.sh
```

---

## 五、离线交叉编译（macOS / Linux + Zig）

### 1. 构建前置条件
- `zig`（推荐 `0.15+`，目标 `arm-linux-gnueabihf.2.15`, `-mcpu=cortex_a15+neon`）
- `llvm-readelf` 与 `llvm-ifs`（用于对照车机原厂库离线生成 `.ifs` 存根并校验 100% 强导入符号）
- `python3` + `Pillow`（用于生成中文字形图集 `stats_atlas.inc` 并离线提取车机俯视图至本地 `build/gen/`）
- **你自行从自己 EntryNav2 车机提取的 `runtime.tar`**（以及解包后的 `libvmostclient.so.1.6.0` / `libvmost.so.1.6.0`；**本仓库不提供**）

### 2. 一键全流程测试与交叉编译
```bash
# 指定本地提取的 runtime.tar 与 vmost 运行库目录
export RUNTIME_TAR=/path/to/your/runtime.tar
export RUNTIME_LIB=/path/to/your/runtime/usr/local/lib

bash build.sh
```
`build.sh` 会按顺序完成全部 **7 个阶段**：
1. C 语言后台守护进程主机单测（`-Wall -Wextra -Werror`）；
2. 宿主机 Mock 守护进程 + `--ctl` 两步清码端到端冒烟测试；
3. Zig 交叉编译 ARMv7 hard-float `build/mini_stats_worker` 并执行安全审计（零根分区写入/零禁用调用）；
4. 离线生成本地字形图集与车模俯视图至 `build/gen/`（不入库）；
5. C++98 `MiniStatsApp` 宿主集成单测（含 139 条词典校验、32 码解析、`State 16` 脏检查与清码回跳）；
6. Zig + `llvm-ifs` 交叉编译 `libMiniStatsApp.so`，校验全部 **85 项强导入符号（含 23 个 BMW 符号）** 对照 `runtime.tar` **0 缺失**，并打包 `build/MiniStatsApp.tar`；
7. RHMI XML 1:1 `raAction` 校验与 `fake-root` 离线安装/卸载回环测试。

---

## 六、车机部署（只读 /tmp 内存先行）

> **⚠️ 安全铁律**：
> - 首次验证务必先用 **`/tmp` 内存模式** 测试后台进程；
> - 任何涉及 `/` 根分区 `mount -o remount,rw /` 的持久化写入，写完必须执行 `sync && mount -o remount,ro /` 并核验 `grep ' / ' /proc/mounts` 已恢复 `ro` 后再重启或熄火。

### 1. 纯内存试用后台守护进程（不改任何持久文件，重启自动还原）
```sh
# 在车机 SSH 中执行（假设已将 build/mini_stats_worker、systemd/ 与 deploy/ 传至 /tmp/mini-stats）
cd /tmp/mini-stats
sh deploy/try-ram.sh

# 只读检查后台状态
/tmp/mini_stats_worker --ctl "PING"
/tmp/mini_stats_worker --ctl "GET_SNAPSHOT"
```

### 2. 持久化安装（守护进程 + `MiniStatsApp` 原生中控插件）
```sh
cd /tmp/mini-stats
sh deploy/install.sh
# 确认 / 已恢复只读挂载后再重启车机
grep ' / ' /proc/mounts
```
重启车机后，进入中控 **「MINI 互联驾驶 → 应用 → MINI Stats」** 即可使用。

### 3. 完整卸载
```sh
sh deploy/uninstall.sh          # 保留 /var/local/data/MiniStatsApp
sh deploy/uninstall.sh --purge  # 同时清除插件数据目录
```

---

## 七、原创版权声明与非商业开源许可

- **版权声明**：`Copyright (c) 2026 cerary. All rights reserved.`
- **原创性说明**：本仓库中的所有 C / C++98 源码、单色图标与构建测试脚本均为作者**独立原创编写**；链接与本地离线构建所需的车机系统库与资源文件属于原厂系统（本仓库不包含、不分发）。
- **开源许可协议**：本项目采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 授权：
  - ✅ **允许**：个人学习、技术研究、代码审阅、自车非商业使用与非商业二次开发（须保留原作者版权声明与完整 `LICENSE`）。
  - ❌ **严禁商用**：禁止任何个人或商业机构将本项目源码或编译产物用于**任何商业用途**（包括收费刷机/安装、硬件/软件盒子打包售卖或商业集成）。

> **喜欢这个项目的话，别忘了点一个 Star ⭐，你的支持是持续打磨 MINI EntryNav2 原生生态的最大动力！**
