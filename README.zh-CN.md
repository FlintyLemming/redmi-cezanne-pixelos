# 红米 K30 至尊纪念版（`cezanne`）— PixelOS 17（Android 17）

[English](README.md) | **简体中文**

面向 **红米 K30 至尊纪念版（Redmi K30 Ultra，代号 `cezanne`，联发科天玑 1000+ / MT6889Z）** 的 **PixelOS 17（`seventeen` 分支 / Android 17）** 源码适配仓库，基于官方国行 **MIUI 14（`V14.0.5.0.SJNCNXM`）** 底包适配。

本仓库仅包含构建所需的本地清单、平台与内核补丁、设备树源码覆盖层及自动化补丁/底包提取脚本，**不包含**完整的 PixelOS 源码树，也**不分发**任何小米闭源二进制（Vendor Blobs、底层固件、预编译 DTB、DTBO 或 `recovery_dtbo`）。任何人拉取本仓库并准备一份官方原厂 `V14.0.5.0.SJNCNXM` 线刷包以及引用的 64 位 Android 17 联发科 IMS 依赖仓库后，均可从零复现编译出可刷入使用的 PixelOS 17 刷机包。

---

## 刷机包下载

已编译验证的完整刷机包、配套 Fastboot 镜像（`boot`、`dtbo`、`recovery`、`vbmeta`、`vbmeta_system`、`vbmeta_vendor`）及 `SHA256SUMS.txt` 校验文件托管在 SourceForge：

- **SourceForge 下载页**：https://sourceforge.net/projects/redmi-cezanne-pixelos/files/

---

## 主要适配与修复内容

### 1. Linux 4.14.357-openela 内核适配 Android 17 与 MIUI 14 底包（`patches/device/kernel__xiaomi__mt6885.patch`）

- **非 GKI 4.14 内核的 Android 17 兼容改造**
  - 反向移植 Android 17 `zygote_next` 所需的 `CAP_CHECKPOINT_RESTORE`（`CAP_LAST_CAP = 40`）。
  - 修复 BPF BTF 零大小 `DATASEC` 与 `bpf_map_mmap()` 的 `FMODE_WRITE` 校验，移除写死进程名的 `5.10.253` 伪 `uname` 覆写（改由干净的 `ro.bpf.kver_override=5.10.239` 接管），隐藏 UAPI 头文件中的 `struct sched_param` 冲突。
  - 完整支持 PixelOS 17 的 `LLVM=1 LLVM_IAS=1` 与 Clang 12（`r416183b`）无源码污染构建。
- **MIUI 14（`V14.0.5.0.SJNCNXM`）Android 12 固件与硬件对齐**
  - 移植 Android 12 GM30 电量计/燃料计 ABI、相机 ISP（`ISP_SET_VIR_CQCNT` / `ION_IMPORT`/`FREE`）、FDVT/RSC/DPE ABI、Android 12 CCU 驱动与原厂 M4U 端口配置、联发科 vdec 寄存器枚举/LAT 中断/共享 IRQ 标志，以及 `audio_ipi` Android 12 场景路由（`FM_ADSP`、`PHONE_CALL_SUB`、`BLE`）。
  - 修复 ION `dma_buf` CPU 访问互斥锁死锁与重复解锁问题，开启 USB ConfigFS NCM 与 UVC 功能，并为熄屏 Doze 阶段的非活跃 CRTC PQ 更新增加保护以消除 DSI 关闭 CMDQ 超时。
  - 在 `mtk_crtc_first_enable_ddp_config()` 中还原原厂 `V14.0.5.0` 的 `OVL_ALL_LAYER_OFF`（`keep_first_layer=1`）、`EVENT_CMD_EOF` 清理与 `mtk_crtc_set_dirty()`，彻底消除开机动画退出阶段释放 `fbmem` 时因残留 LK OVL 图层引起的彩色横纹花屏。

### 2. 光学屏下指纹（UDFPS）与显示细节优化（`patches/platform/frameworks__base.patch`、`overlay/device/xiaomi/cezanne/{udfps,rro_overlays,vendor.prop}`）

- **HWC 原子同步零闪烁光学屏下指纹**
  - 将 SystemUI 框架压暗层重命名为 `hbm_overlay`（直接命中原厂 `hwcomposer.mt6885.so` 的图层匹配，在同一 VSYNC/TE 周期原子触发 DRM CRTC `HBM_ENABLE`），修复双重 alpha 平方衰减并严格同步手指按下/抬起时序，彻底消除指纹解锁闪屏与高光闪烁。
  - 重写 `udfps/UdfpsHandler.cpp`：移除异步 `disp_param` 写入，改为通过 `/sys/class/drm/card0-DSI-1/fod_ui_ready`（`POLLPRI` + `eventfd` 取消唤醒）等待硬件 HBM 就绪后再发送汇顶 `COMMAND_NIT`，搭配原厂 `j10` 亮度压暗曲线（`0,235..255,36`）及 `pixel_pitch=64.35`。
  - 在 `extract-files.py` 中绕过 `libgf_hal.so` 的 `goodix::registerHwbinderService` MiFxTunnel HIDL 注册 UAF 崩溃。
- **开机动画像素格式与 MT6885 SurfaceFlinger 保护**
  - 在 `BootAnimation::getEglConfig()` 添加 `EGL_ALPHA_SIZE, 8` 并将 `createSurface()` 对齐为 `PIXEL_FORMAT_RGBA_8888`（保留 `eOpaque`），避免 Mali `r32p1` 误选 10-bit `RGBA_1010102` AFBC。
  - 启用经验证的 MT6885 Android 12 HWC SurfaceFlinger 保护属性（`debug.sf.auto_latch_unsignaled=0`、`debug.sf.disable_client_composition_cache=1`）。

### 3. 弹出式前置摄像头、多摄与独立微距模式（`patches/platform/packages__apps__Aperture.patch`、`overlay/device/xiaomi/cezanne/{parts,rro_overlays/ApertureOverlayCezanne}`）

- **升降式前置摄像头（`XiaomiParts`）**
  - 将 `PopupCameraService` 迁移至 Android 17 与 Soong 构建，加固马达收回逻辑、日志与权限处理及严格 SELinux 策略，保留原厂升降音效。
- **Aperture 相机原生独立微距模式**
  - 为 LineageOS Aperture 新增支持 RRO 配置的独立微距拍照模式（`config_macroCameraId=3`）与多语言文案（`en`、`zh-rCN`、`zh-rHK`、`zh-rTW`），并通过 `ApertureOverlayCezanne` 开放副摄镜头与 1080p60 录像。
- **MT6885 相机 HAL 二进制修补（`extract-files.py`）**
  - 对 `libcam.halisp.so`、`libcam.isptuning.so` 与 `libmtkcam_3rdparty.customer.so` 实施 24 指令窗口精准 `GraphicBuffer` 大小修补（`0x100 -> 0xd30`），并修补 `libmtkcam_featurepolicy.so`。

### 4. 硬解 Codec2、全传感器、通信与 Android 17 Enforcing 适配（`overlay/device/xiaomi/cezanne/`）

- **硬件音视频 Codec2（19 个编解码器）**
  - `extract-files.py` 通过 `blob_fixup_codec2_drop_dummy_work` 修补 `libcodec2_hidl@1.2-v31.so`，在原厂联发科解码器解引用空 `worklets.front()` 前安全丢弃 Android 17 `FLAG_DROP_FRAME` 哑任务。
  - 清理 arm64 Codec2 seccomp 策略以兼容 Android 17 `crash_dump`。
- **完整 33 颗硬件 MTK/SCP 传感器与自动亮度**
  - 补全 `ro.vendor.mtk.sensor.support=yes`，修正 `config_autoBrightnessAdjustmentMaxGamma=300%` 及与 `mRawBacklight` 精确对齐的 float32 亮度上下限，完善符合 Treble 规范的传感器 / CIT 传感器 SELinux 策略。
- **64 位 Android 17 联发科 IMS、外设与 Enforcing SELinux**
  - 接入 64 位 Android 17 联发科 IMS/VT 组件（Pacman `B4.1-260813-0941`，来自 `TheMuppets/proprietary_vendor_xiaomi_rosemary@lineage-24.0`），通过 `blob-patches/0001..0002` 对 `ImsService.apk` 应用 `apktool_patch`，支持 VoLTE/VoWiFi 与双卡 5G NR。
  - 适配 AIDL USB Gadget（`sys.usb.configfs=2`）、NXP SN100U NFC 与 eSE（`/dev/p73` `0660 nfc:nfc`）、FCM 7 VINTF 清单、FBE v2 分区挂载表及完整的 Android 17 Enforcing SELinux 策略。

---

## 仓库目录结构

```text
.
├── local_manifests/
│   └── cezanne.xml              # 锁定 LineageOS 联发科/小米 HAL 与 mt6875 内核基准提交的本地清单
├── patches/                     # 共 3 个补丁（2 个平台补丁 + 1 个内核补丁）
│   ├── platform/                # PixelOS / LineageOS 平台补丁（frameworks/base、Aperture）
│   └── device/                  # kernel/xiaomi/mt6885 内核补丁（19 个提交）
├── overlay/
│   └── device/xiaomi/cezanne/   # 完整 PixelOS 17 设备树（185 个文件，0 个小米闭源二进制）
├── scripts/
│   ├── apply_patches.py         # 预检（--check）、应用（--apply）、回退（--revert）辅助脚本
│   └── prepare_stock_blobs.py   # 免 sudo 提取原厂 MIUI DTB/DTBO 与合并 Vendor/IMS Blobs 脚本
├── UPSTREAMS.json               # 经实测验证的上游仓库地址、精确基准 commit 与依赖记录
├── README.md                    # 英文说明文档（默认）
├── README.zh-CN.md              # 中文说明文档
├── LICENSE                      # Apache-2.0 许可证
├── NOTICE                       # 上游归属与零闭源二进制声明
└── LICENSES/                    # Apache-2.0 与 GPL-2.0 许可证原文
```

### 补丁与覆盖层明细

- **平台补丁（`patches/platform/`，共 2 个仓库）**

  | 目标仓库 | 补丁文件名 | 修改摘要 |
  | --- | --- | --- |
  | `frameworks/base` | `frameworks__base.patch` | 光学屏下指纹 HWC 原子 `hbm_overlay` 压暗层同步（修复双重 alpha 与闪烁），以及 `BootAnimation` 请求 `RGBA_8888` EGL/Surface 格式 |
  | `packages/apps/Aperture` | `packages__apps__Aperture.patch` | 新增支持 RRO 配置的独立微距模式（`config_macroCameraId`）及多语言文案 |

- **内核补丁（`patches/device/`，共 1 个仓库）**

  | 目标仓库 | 补丁文件名 | 修改摘要 |
  | --- | --- | --- |
  | `kernel/xiaomi/mt6885` | `kernel__xiaomi__mt6885.patch` | 基于 `mt6873-dev/android_kernel_xiaomi_mt6875@2ad22b387` 的 19 个原子提交：Android 17 BPF 与 `CAP_CHECKPOINT_RESTORE=40`、LLVM=1/Clang 12、A12 GM30 电量计/ISP/CCU/FDVT/RSC/DPE/vdec/audio_ipi、ION 死锁修复、USB NCM/UVC、Doze PQ/DSI 保护及原厂 `V14.0.5.0` `OVL_ALL_LAYER_OFF` LK 交接 |

- **源码覆盖层（`overlay/device/xiaomi/cezanne/`，共 185 个文件）**
  - 完整的 `cezanne` PixelOS 17 设备树：`BoardConfig.mk`、`device.mk`、`custom_cezanne.mk`、`extract-files.py`（内置全部 ELF、`GraphicBuffer`、`libgf_hal`、`libmtkcam_featurepolicy`、`ImsService` 及 `libcodec2_hidl@1.2-v31` 修补）、`proprietary-files.txt`、`blob-patches/`、`configs/`、`libinit/`、`light/`、`parts/`（含 LineageOS Apache-2.0 `clear_speaker_sound.mp3`）、`power/`、`recovery/`、`releasetools/`、`rootdir/`、`rro_overlays/`、`sepolicy/`、`udfps/`、`vibrator/`、VINTF 清单及 `*.prop`。
  - 不包含 3 个原厂 MIUI 二进制镜像（`prebuilt/dtb/mt6885.dtb`、`prebuilt/dtbo.img`、`prebuilt/recovery_dtbo.img`），它们将在构建前由 `scripts/prepare_stock_blobs.py` 直接从用户的原厂 MIUI `V14.0.5.0.SJNCNXM` 线刷包提取并做 SHA-256 校验。

---

## 从源码自行构建

### 0. 环境准备

- **编译宿主机**：Linux x86_64（推荐 Ubuntu 24.04 LTS），建议 64 GB+ 内存（或配合充足 Swap），至少 **400 GB+** 可用磁盘空间。
- **安装依赖包**（Ubuntu / Debian）：
  ```bash
  sudo apt update && sudo apt install -y \
      android-sdk-libsparse-utils bc bison build-essential ccache curl \
      device-tree-compiler e2fsprogs erofs-utils flex g++-multilib gcc-multilib \
      git git-lfs gnupg gperf imagemagick lib32ncurses-dev lib32readline-dev \
      lib32z1-dev libelf-dev liblz4-tool libncurses6 libssl-dev libxml2 \
      libxml2-utils lzop pngcrush python3 python-is-python3 rsync schedtool \
      squashfs-tools unzip xsltproc zip zlib1g-dev cpio lz4
  ```
- 安装 [`repo`](https://gerrit.googlesource.com/git-repo)，配置 `git config --global user.name` / `user.email`，并执行 `git lfs install`。
- **准备原厂底包与外部 IMS 依赖**：
  1. 官方红米 K30 至尊纪念版国行 MIUI 14 **`V14.0.5.0.SJNCNXM`** 线刷包（`.tgz`，解压后包含 `images/{boot.img,dtbo.img,recovery.img,super.img}`）。
  2. 64 位 Android 17 联发科 IMS 依赖仓库（`TheMuppets/proprietary_vendor_xiaomi_rosemary`，`lineage-24.0` 分支，实测提交 `c9ac48f57ae7992c5d9f2ca6cc114557d7c54dac`）。

### 1. 克隆本仓库并同步 PixelOS 17 源码

```bash
# 克隆本适配仓库
git clone https://github.com/FlintyLemming/redmi-cezanne-pixelos.git ~/redmi-cezanne-pixelos

# 克隆 64 位联发科 IMS 依赖仓库（提供 31 个 system_ext / framework 文件）
git clone --depth=1 -b lineage-24.0 \
    https://github.com/TheMuppets/proprietary_vendor_xiaomi_rosemary.git \
    ~/rosemary-vendor

# 初始化 PixelOS 17 源码树（--depth=1 可显著节省磁盘空间与流量）
mkdir -p ~/pixelos-cezanne && cd ~/pixelos-cezanne
repo init -u https://github.com/PixelOS-AOSP/android_manifest.git -b seventeen --git-lfs --depth=1

# 复制红米 K30 至尊纪念版 local manifest
mkdir -p .repo/local_manifests
cp ~/redmi-cezanne-pixelos/local_manifests/cezanne.xml .repo/local_manifests/cezanne.xml

# 同步源码（如遇 android.googlesource.com 匿名限流，可改用 -j4 重试）
repo sync -c --no-clone-bundle --no-tags --optimized-fetch --prune -j$(nproc)
```

> 说明：`local_manifests/cezanne.xml` 将 `hardware/mediatek`、`device/mediatek/sepolicy_vndr`、`hardware/xiaomi` 以及 `kernel/xiaomi/mt6885`（`mt6873-dev/android_kernel_xiaomi_mt6875`）锁定到实测基准提交，确保补丁零冲突应用；`prebuilts/clang/kernel/linux-x86/clang-r416183b` 已由 PixelOS 上游清单自带。完整版本信息见 [`UPSTREAMS.json`](UPSTREAMS.json)。

### 2. 应用平台/内核补丁与设备树覆盖层

```bash
# 预检（只读校验全部 3 个补丁与 185 个设备树覆盖文件）
python3 ~/redmi-cezanne-pixelos/scripts/apply_patches.py --root ~/pixelos-cezanne --check

# 确认输出 PREFLIGHT_PASS 后执行应用
python3 ~/redmi-cezanne-pixelos/scripts/apply_patches.py --root ~/pixelos-cezanne --apply
```

> 如需完整回退所有补丁与覆盖文件，执行 `python3 ~/redmi-cezanne-pixelos/scripts/apply_patches.py --root ~/pixelos-cezanne --revert` 即可。

### 3. 提取原厂 DTB/DTBO 与 Vendor Blobs（全程免 sudo）

将官方 MIUI 14 `V14.0.5.0.SJNCNXM` 线刷包解压到例如 `~/miui-cezanne-v14.0.5.0/`。

若宿主机未安装 `lpunpack`，可先在源码树内编译一次 AOSP 宿主机解包工具（无需 root）：

```bash
cd ~/pixelos-cezanne
source build/envsetup.sh
lunch custom_cezanne-cp2a-userdebug
m simg2img lpunpack debugfs
```

随后执行 `scripts/prepare_stock_blobs.py`，自动完成 `prebuilt/dtb/mt6885.dtb`、`prebuilt/dtbo.img`、`prebuilt/recovery_dtbo.img` 的提取与 SHA-256 校验、免 sudo 解包 `super.img`、合并 1,483 个原厂 MIUI 文件与 31 个 Pacman/rosemary 64 位 IMS/Hotword 文件，并调用 `device/xiaomi/cezanne/extract-files.py`：

```bash
python3 ~/redmi-cezanne-pixelos/scripts/prepare_stock_blobs.py \
    --src ~/pixelos-cezanne \
    --miui ~/miui-cezanne-v14.0.5.0 \
    --rosemary-vendor ~/rosemary-vendor
```

> 提示：若你已提前解出 MIUI 14 的 `vendor/` 与 `system/` 分区目录，可传入 `--extracted-miui /path/to/extracted` 直接跳过 `super.img` 解包。

### 4. 开始编译

```bash
cd ~/pixelos-cezanne

# 可选：启用 ccache 加速增量编译
export USE_CCACHE=1
export CCACHE_EXEC=/usr/bin/ccache

source build/envsetup.sh
lunch custom_cezanne-cp2a-userdebug
m pixelos
```

编译产物位于 `out/target/product/cezanne/`：

- 完整卡刷包：`PixelOS_cezanne-17.0-*.zip`
- 配套 Fastboot 镜像：`boot.img`、`dtbo.img`、`recovery.img`、`vbmeta.img`、`vbmeta_system.img`、`vbmeta_vendor.img`

> 如需长期日常使用或公开发布，建议参考 PixelOS / LineageOS 签名文档使用自己的持久化 `release-keys` 签名，以便后续版本可直接脏刷升级保留数据。

---

## 刷机教程

> 以下步骤假设电脑端已配置好 `adb` 和 `fastboot`，且手机 **已解锁 Bootloader**。红米 K30 至尊纪念版（`cezanne`）为 **A-only** 分区机型。

### 刷前须知

- **底包要求**：刷入前手机底层固件**必须**为 **MIUI 14 `V14.0.5.0.SJNCNXM`**（若当前处于更旧版本 MIUI，请先用官方 `V14.0.5.0.SJNCNXM` 线刷包升级底包，注意切勿回锁 BL）。
- 请提前备份全部个人数据，首次刷入必须格式化 `/data`。
- 从 SourceForge 下载 `PixelOS_cezanne-17.0-*.zip`、6 个配套 Fastboot 镜像（`boot.img`、`dtbo.img`、`recovery.img`、`vbmeta.img`、`vbmeta_system.img`、`vbmeta_vendor.img`）及 `SHA256SUMS.txt`，刷入前务必校验 SHA-256。

### 1. 首次安装（全新线刷 + 卡刷）

#### 第一步：进入 Fastboot 模式

将手机关机后长按 **音量减 + 电源键**（或在已开启 USB 调试时执行 `adb reboot bootloader`）。

#### 第二步：刷入配套 Fastboot 镜像

```bash
fastboot flash boot boot.img
fastboot flash dtbo dtbo.img
fastboot flash recovery recovery.img
fastboot flash --disable-verity --disable-verification vbmeta vbmeta.img
fastboot flash --disable-verity --disable-verification vbmeta_system vbmeta_system.img
fastboot flash --disable-verity --disable-verification vbmeta_vendor vbmeta_vendor.img
```

> **提示**：新版 `fastboot` 在每次刷入前可能会打印 `Fetching super ... FAILED (remote: 'unknown command')`，这是因为小米 Bootloader 不支持 `fetch` 指令，只要后续的 `Sending ... OKAY` 与 `Writing ... OKAY` 均成功即完全正常。

#### 第三步：重启进入 PixelOS Recovery

```bash
fastboot reboot recovery
```

*（如未自动进入 Recovery，请在重启瞬间长按 **音量加 + 电源键** 直至进入 PixelOS Recovery。）*

#### 第四步：格式化数据并进入 ADB Sideload

在手机端的 **PixelOS Recovery** 界面中：

1. 点击 **Factory reset** → **Format data/factory reset** → **Format data**。
2. 返回主菜单，点击 **Apply update** → **Apply from ADB**。

#### 第五步：Sideload 刷入 PixelOS 17

```bash
adb sideload PixelOS_cezanne-17.0-*.zip
```

PixelOS 已内置完整 Google 服务（GApps），无需额外刷入其他卡刷包。等待刷入完成后返回主菜单选择 **Reboot system now** 即可，首次开机约需 2–4 分钟。

### 2. 更新至新版本（脏刷升级，保留数据）

```bash
adb reboot recovery
```

在 PixelOS Recovery 中依次点击 **Apply update** → **Apply from ADB**，随后执行：

```bash
adb sideload PixelOS_cezanne-17.0-*.zip
```

刷入完成后点击 **Reboot system now** 即可。

### 3. 退回官方 MIUI / 救砖

下载官方 MIUI 14 **`V14.0.5.0.SJNCNXM`** 线刷包（`.tgz`），进入 Fastboot 模式后运行 `flash_all.bat`（Windows）或 `flash_all.sh`（Linux/macOS）。

> **警告**：除非你明确希望重新锁定 Bootloader，否则**绝对不要**运行 `flash_all_lock.bat` / `flash_all_lock.sh`。

---

## 上游致谢

本仓库直接基于以下开源项目与社区维护者的工作构建：

1. **PixelOS**
   - 感谢 [PixelOS-AOSP](https://github.com/PixelOS-AOSP) 提供 Android 17（`seventeen`）ROM 基础框架与 Pixel 特性。
2. **The LineageOS Project**
   - 感谢 [LineageOS](https://github.com/LineageOS) 提供 Android 17 / LineageOS 24.0 平台基础、`extract-utils`、Aperture 相机以及 [`android_hardware_mediatek`](https://github.com/LineageOS/android_hardware_mediatek)、[`android_device_mediatek_sepolicy_vndr`](https://github.com/LineageOS/android_device_mediatek_sepolicy_vndr)、[`android_hardware_xiaomi`](https://github.com/LineageOS/android_hardware_xiaomi)、[`android_device_xiaomi_rosemary`](https://github.com/LineageOS/android_device_xiaomi_rosemary) 与 XiaomiParts（`clear_speaker_sound.mp3`）。
3. **mt6873-dev**
   - 感谢 [`mt6873-dev/android_kernel_xiaomi_mt6875`](https://github.com/mt6873-dev/android_kernel_xiaomi_mt6875)（`SukiSU-Ultra` 分支）提供的 Linux `4.14.357-openela` 反向移植内核基础。
4. **TheMuppets 与联发科 LineageOS 24.0 社区维护者**
   - 感谢 [`TheMuppets/proprietary_vendor_xiaomi_rosemary`](https://github.com/TheMuppets/proprietary_vendor_xiaomi_rosemary)（`lineage-24.0` 分支）在构建期提供 64 位 Android 17 联发科 IMS/VT 依赖组件。
5. **NCJFCQJ 与红米 K30 至尊纪念版社区维护者**
   - 感谢 [`NCJFCQJ/android_device_xiaomi_cezanne`](https://github.com/NCJFCQJ/android_device_xiaomi_cezanne)（`qpr3` 分支）及过往 `cezanne` 社区维护者提供的硬件配置参考。

---

## 许可证与免责声明

- 本仓库默认采用 [Apache License 2.0](LICENSE) 开源许可；内核补丁所针对的 Linux 内核采用 [GNU General Public License v2.0](LICENSES/GPL-2.0.txt)。单个文件内的版权声明、SPDX 标识与第三方许可保持有效，详见 [`NOTICE`](NOTICE)。
- 本仓库不包含、亦不分发任何小米闭源二进制、原厂 MIUI 镜像、底层固件、预编译 DTB、DTBO 或 `recovery_dtbo` 文件。
- 刷机存在风险，修改设备分区前请务必备份重要个人数据。
