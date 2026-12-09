# Redmi K30 Ultra (`cezanne`) — PixelOS 17 (Android 17)

**English** | [简体中文](README.zh-CN.md)

Build sources, patches, and adaptation overlays for **PixelOS 17 (`seventeen` / Android 17)** on **Xiaomi Redmi K30 Ultra (`cezanne`, MediaTek Dimensity 1000+ / MT6889Z)**, adapted to the **MIUI 14 (`V14.0.5.0.SJNCNXM`)** stock firmware base.

This repository contains only the local manifest, platform and kernel patches, device tree source overlays, and automated patch/blob-preparation scripts. It does **not** mirror the full PixelOS source tree, nor does it redistribute any Xiaomi proprietary binaries (vendor blobs, firmware images, prebuilt DTB, DTBO, or `recovery_dtbo`). Anyone can clone this repository, supply their own stock `V14.0.5.0.SJNCNXM` Fastboot package plus the referenced 64-bit Android 17 MediaTek IMS donor repository, and reproduce a working flashable ROM from scratch.

---

## Downloads

Prebuilt flashable ROM packages, companion Fastboot images (`boot`, `dtbo`, `recovery`, `vbmeta`, `vbmeta_system`, `vbmeta_vendor`), and `SHA256SUMS.txt` are hosted on SourceForge:

- **SourceForge Files**: https://sourceforge.net/projects/redmi-cezanne-pixelos/files/

---

## Key Adaptations & Fixes

### 1. Linux 4.14.357-openela Kernel Bringup for Android 17 & MIUI 14 (`patches/device/kernel__xiaomi__mt6885.patch`)

- **Android 17 Compatibility on Non-GKI 4.14**
  - Backports `CAP_CHECKPOINT_RESTORE` (`CAP_LAST_CAP = 40`) required by Android 17 `zygote_next`.
  - Fixes BPF BTF size-0 `DATASEC` handling and enforces `FMODE_WRITE` in `bpf_map_mmap()`, removes the hardcoded per-comm `5.10.253` fake `uname` override (in favor of clean `ro.bpf.kver_override=5.10.239`), and hides `struct sched_param` in UAPI headers.
  - Supports PixelOS 17 `LLVM=1 LLVM_IAS=1` and Clang 12 (`r416183b`) builds without mutating `srctree`.
- **MIUI 14 (`V14.0.5.0.SJNCNXM`) Android 12 Firmware & Hardware Parity**
  - Ports Android 12 GM30 battery/fuelgauged ABI, Camera ISP (`ISP_SET_VIR_CQCNT`, `ION_IMPORT`/`FREE`), FDVT/RSC/DPE ABI, Android 12 CCU driver & stock M4U port config, MediaTek vdec register enum / LAT ISR / shared IRQ flags, and `audio_ipi` Android 12 scenes (`FM_ADSP`, `PHONE_CALL_SUB`, `BLE`).
  - Fixes ION `dma_buf` CPU access mutex deadlock and double-unlocks, enables USB ConfigFS NCM & UVC functions, and guards doze PQ updates on inactive CRTC to eliminate DSI disable CMDQ timeouts.
  - Restores stock `V14.0.5.0` `OVL_ALL_LAYER_OFF` (`keep_first_layer=1`), `EVENT_CMD_EOF` clear, and `mtk_crtc_set_dirty()` in `mtk_crtc_first_enable_ddp_config()`, eliminating the boot-animation exit scanline glitch caused by untouched LK OVL layers during `fbmem` release.

### 2. Optical UDFPS & Display Polish (`patches/platform/frameworks__base.patch`, `overlay/device/xiaomi/cezanne/{udfps,rro_overlays,vendor.prop}`)

- **HWC-Atomic Zero-Flicker Optical UDFPS**
  - Renames SystemUI's framework dim layer to `hbm_overlay` (matched directly by stock `hwcomposer.mt6885.so` to trigger TE-synchronized DRM CRTC `HBM_ENABLE`), fixes double-alpha squaring, syncs dim visibility strictly to optical finger touch, and removes premature hide races.
  - Updates `udfps/UdfpsHandler.cpp` to drop async `disp_param` writes and wait on `/sys/class/drm/card0-DSI-1/fod_ui_ready` (`POLLPRI` + `eventfd` cancel wakeup) before asserting Goodix `COMMAND_NIT`, paired with the stock `j10` dimming LUT (`0,235..255,36`) and `pixel_pitch=64.35`.
  - Bypasses the `libgf_hal.so` MiFxTunnel HIDL registration UAF (`goodix::registerHwbinderService`) in `extract-files.py`.
- **BootAnimation Format & MT6885 SurfaceFlinger Guards**
  - Requests `EGL_ALPHA_SIZE, 8` in `BootAnimation::getEglConfig()` and `PIXEL_FORMAT_RGBA_8888` in `createSurface()` (preserving `eOpaque`) so Mali `r32p1` picks standard `RGBA_8888` instead of accidental 10-bit `RGBA_1010102` AFBC.
  - Adds verified MT6885 Android 12 HWC SurfaceFlinger guards (`debug.sf.auto_latch_unsignaled=0`, `debug.sf.disable_client_composition_cache=1`).

### 3. Motorized Pop-Up Front Camera, Multi-Lens Camera & Dedicated Macro Mode (`patches/platform/packages__apps__Aperture.patch`, `overlay/device/xiaomi/cezanne/{parts,rro_overlays/ApertureOverlayCezanne}`)

- **Motorized Pop-Up Camera (`XiaomiParts`)**
  - Modernized `PopupCameraService` for Android 17 & Soong with hardened motor retraction/logging, permission handling, enforcing motor SELinux rules, and stock pop-up audio cues.
- **Native Dedicated Macro Mode in Aperture**
  - Extends LineageOS Aperture with an RRO-configurable dedicated Macro camera mode (`config_macroCameraId=3`) and multilingual labels (`en`, `zh-rCN`, `zh-rHK`, `zh-rTW`), alongside auxiliary lens exposure and 1080p60 video support in `ApertureOverlayCezanne`.
- **MT6885 Camera HAL Binary Fixups (`extract-files.py`)**
  - Targeted 24-instruction lookahead `GraphicBuffer` allocation fixup (`0x100 -> 0xd30`) in `libcam.halisp.so`, `libcam.isptuning.so`, and `libmtkcam_3rdparty.customer.so`, plus `libmtkcam_featurepolicy.so` fixup.

### 4. Hardware Codec2, Sensors, Connectivity & Android 17 Enforcing Bringup (`overlay/device/xiaomi/cezanne/`)

- **Hardware Video/Audio Codec2 (`19` codecs)**
  - `extract-files.py` patches `libcodec2_hidl@1.2-v31.so` (`blob_fixup_codec2_drop_dummy_work`) to safely drop Android 17 empty-worklets `FLAG_DROP_FRAME` dummy works before stock MTK decoders dereference `worklets.front()`.
  - Cleans arm64 Codec2 seccomp policies for Android 17 `crash_dump` compatibility.
- **All 33 Hardware MTK/SCP Sensors & Auto-Brightness**
  - Enables `ro.vendor.mtk.sensor.support=yes`, sets `config_autoBrightnessAdjustmentMaxGamma=300%` and exact IEEE-754 float32 brightness bounds matching `mRawBacklight`, and adds Treble-clean sensor / CIT sensor SELinux policies.
- **64-bit Android 17 MTK IMS, Connectivity & Enforcing SELinux**
  - Uses 64-bit Android 17 MediaTek IMS/VT blobs (Pacman `B4.1-260813-0941` via `TheMuppets/proprietary_vendor_xiaomi_rosemary@lineage-24.0`) with `apktool_patch` (`blob-patches/0001..0002`) on `ImsService.apk` for VoLTE/VoWiFi/DSDS 5G NR.
  - AIDL USB Gadget (`sys.usb.configfs=2`), NXP SN100U NFC & eSE (`/dev/p73` `0660 nfc:nfc`), FCM 7 VINTF manifest, FBE v2 fstab, and full enforcing Android 17 SELinux policies.

---

## Repository Structure

```text
.
├── local_manifests/
│   └── cezanne.xml              # Local manifest pinning LineageOS MTK/Xiaomi HALs & mt6875 kernel base
├── patches/                     # 3 total patches (2 platform + 1 kernel)
│   ├── platform/                # PixelOS / LineageOS platform patches (frameworks/base, Aperture)
│   └── device/                  # Kernel patch for kernel/xiaomi/mt6885 (19 commits)
├── overlay/
│   └── device/xiaomi/cezanne/   # Complete PixelOS 17 device tree (185 files, 0 Xiaomi proprietary binaries)
├── scripts/
│   ├── apply_patches.py         # Preflight (--check), apply (--apply), and revert (--revert) helper script
│   └── prepare_stock_blobs.py   # Zero-sudo stock MIUI DTB/DTBO + vendor/IMS blob extraction script
├── UPSTREAMS.json               # Exact verified upstream URLs, base commit SHAs, and donor metadata
├── README.md                    # Documentation (English)
├── README.zh-CN.md              # Documentation (简体中文)
├── LICENSE                      # Apache-2.0 License
├── NOTICE                       # Upstream attributions & zero-binary disclaimer
└── LICENSES/                    # Full Apache-2.0 and GPL-2.0 license texts
```

### Patch & Overlay Inventory

- **Platform Patches (`patches/platform/`, 2 repos)**

  | Target Repository | Patch File | Summary |
  | --- | --- | --- |
  | `frameworks/base` | `frameworks__base.patch` | HWC-atomic `hbm_overlay` UDFPS dim layer synced to finger touch (fixing double-alpha/flicker) & `BootAnimation` `RGBA_8888` EGL/surface format |
  | `packages/apps/Aperture` | `packages__apps__Aperture.patch` | RRO-configurable dedicated Macro camera mode (`config_macroCameraId`) with multilingual UI labels |

- **Kernel Patch (`patches/device/`, 1 repo)**

  | Target Repository | Patch File | Summary |
  | --- | --- | --- |
  | `kernel/xiaomi/mt6885` | `kernel__xiaomi__mt6885.patch` | 19 commits on `mt6873-dev/android_kernel_xiaomi_mt6875@2ad22b387`: Android 17 BPF & `CAP_CHECKPOINT_RESTORE=40`, LLVM=1/Clang 12, A12 GM30 battery/ISP/CCU/FDVT/RSC/DPE/vdec/audio_ipi, ION deadlock fix, USB NCM/UVC, doze PQ/DSI guard, and stock `V14.0.5.0` `OVL_ALL_LAYER_OFF` LK handoff |

- **Source Overlay (`overlay/device/xiaomi/cezanne/`, 185 files)**
  - Complete `cezanne` PixelOS 17 device tree: `BoardConfig.mk`, `device.mk`, `custom_cezanne.mk`, `extract-files.py` (with all ELF, `GraphicBuffer`, `libgf_hal`, `libmtkcam_featurepolicy`, `ImsService`, and `libcodec2_hidl@1.2-v31` fixups), `proprietary-files.txt`, `blob-patches/`, `configs/`, `libinit/`, `light/`, `parts/` (including LineageOS Apache-2.0 `clear_speaker_sound.mp3`), `power/`, `recovery/`, `releasetools/`, `rootdir/`, `rro_overlays/`, `sepolicy/`, `udfps/`, `vibrator/`, VINTF manifests, and `*.prop`.
  - Excludes all 3 stock MIUI binary images (`prebuilt/dtb/mt6885.dtb`, `prebuilt/dtbo.img`, `prebuilt/recovery_dtbo.img`), which `scripts/prepare_stock_blobs.py` extracts and SHA-256 verifies directly from your stock MIUI `V14.0.5.0.SJNCNXM` package.

---

## Building from Source

### 0. Prerequisites

- **Build Host**: Linux x86_64 (Ubuntu 24.04 LTS recommended), 64 GB+ RAM recommended (or add swap), and **400 GB+** free disk space.
- **Required Packages** (Ubuntu / Debian):
  ```bash
  sudo apt update && sudo apt install -y \
      android-sdk-libsparse-utils bc bison build-essential ccache curl \
      device-tree-compiler e2fsprogs erofs-utils flex g++-multilib gcc-multilib \
      git git-lfs gnupg gperf imagemagick lib32ncurses-dev lib32readline-dev \
      lib32z1-dev libelf-dev liblz4-tool libncurses6 libssl-dev libxml2 \
      libxml2-utils lzop pngcrush python3 python-is-python3 rsync schedtool \
      squashfs-tools unzip xsltproc zip zlib1g-dev cpio lz4
  ```
- Install [`repo`](https://gerrit.googlesource.com/git-repo), configure `git config --global user.name` / `user.email`, and run `git lfs install`.
- **Required Stock Inputs**:
  1. Official Xiaomi Redmi K30 Ultra MIUI 14 Fastboot package (`.tgz`) for **`V14.0.5.0.SJNCNXM`** (unpacked so `images/{boot.img,dtbo.img,recovery.img,super.img}` are available).
  2. External 64-bit Android 17 MTK IMS donor repository (`TheMuppets/proprietary_vendor_xiaomi_rosemary`, branch `lineage-24.0`, tested commit `c9ac48f57ae7992c5d9f2ca6cc114557d7c54dac`).

### 1. Clone This Repo & Sync PixelOS 17 Source

```bash
# Clone this adaptation repository
git clone https://github.com/FlintyLemming/redmi-cezanne-pixelos.git ~/redmi-cezanne-pixelos

# Clone the 64-bit MTK IMS blob donor repository (31 system_ext / framework files)
git clone --depth=1 -b lineage-24.0 \
    https://github.com/TheMuppets/proprietary_vendor_xiaomi_rosemary.git \
    ~/rosemary-vendor

# Initialize PixelOS 17 source tree (--depth=1 saves disk space and bandwidth)
mkdir -p ~/pixelos-cezanne && cd ~/pixelos-cezanne
repo init -u https://github.com/PixelOS-AOSP/android_manifest.git -b seventeen --git-lfs --depth=1

# Copy the Redmi K30 Ultra local manifest
mkdir -p .repo/local_manifests
cp ~/redmi-cezanne-pixelos/local_manifests/cezanne.xml .repo/local_manifests/cezanne.xml

# Sync sources (if android.googlesource.com rate-limits anonymous fetches, retry with -j4)
repo sync -c --no-clone-bundle --no-tags --optimized-fetch --prune -j$(nproc)
```

> Note: `local_manifests/cezanne.xml` pins `hardware/mediatek`, `device/mediatek/sepolicy_vndr`, `hardware/xiaomi`, and `kernel/xiaomi/mt6885` (`mt6873-dev/android_kernel_xiaomi_mt6875`) to their exact tested commits so all patches apply cleanly. `prebuilts/clang/kernel/linux-x86/clang-r416183b` is already provided by PixelOS's upstream manifest. See [`UPSTREAMS.json`](UPSTREAMS.json) for full revision details.

### 2. Apply Platform & Kernel Patches + Device Tree Overlay

```bash
# Dry-run preflight check (verifies all 3 patches and 185 overlay files)
python3 ~/redmi-cezanne-pixelos/scripts/apply_patches.py --root ~/pixelos-cezanne --check

# Apply after PREFLIGHT_PASS
python3 ~/redmi-cezanne-pixelos/scripts/apply_patches.py --root ~/pixelos-cezanne --apply
```

> To cleanly undo all applied patches and overlays later, run `python3 ~/redmi-cezanne-pixelos/scripts/apply_patches.py --root ~/pixelos-cezanne --revert`.

### 3. Extract Stock DTB/DTBO Prebuilts & Vendor Blobs (Zero-Sudo)

Unpack your stock MIUI 14 `V14.0.5.0.SJNCNXM` Fastboot `.tgz` to e.g. `~/miui-cezanne-v14.0.5.0/`.

If `lpunpack` is not installed on your host `PATH`, build AOSP's host unpack tools once (no root required):

```bash
cd ~/pixelos-cezanne
source build/envsetup.sh
lunch custom_cezanne-cp2a-userdebug
m simg2img lpunpack debugfs
```

Then run `scripts/prepare_stock_blobs.py` to extract & SHA-256 verify `prebuilt/dtb/mt6885.dtb`, `prebuilt/dtbo.img`, and `prebuilt/recovery_dtbo.img`, unpack `super.img` without sudo, merge the 1,483 stock MIUI files with the 31 Pacman/rosemary 64-bit IMS/Hotword files, and invoke `device/xiaomi/cezanne/extract-files.py`:

```bash
python3 ~/redmi-cezanne-pixelos/scripts/prepare_stock_blobs.py \
    --src ~/pixelos-cezanne \
    --miui ~/miui-cezanne-v14.0.5.0 \
    --rosemary-vendor ~/rosemary-vendor
```

> Tip: If you already unpacked MIUI 14 `vendor/` and `system/` partitions on disk, pass `--extracted-miui /path/to/extracted` to skip unpacking `super.img`.

### 4. Build the ROM

```bash
cd ~/pixelos-cezanne

# Optional: enable ccache for faster incremental builds
export USE_CCACHE=1
export CCACHE_EXEC=/usr/bin/ccache

source build/envsetup.sh
lunch custom_cezanne-cp2a-userdebug
m pixelos
```

Build outputs are placed in `out/target/product/cezanne/`:

- Flashable OTA package: `PixelOS_cezanne-17.0-*.zip`
- Companion Fastboot images: `boot.img`, `dtbo.img`, `recovery.img`, `vbmeta.img`, `vbmeta_system.img`, `vbmeta_vendor.img`

> For long-term daily use or public distribution, consider signing builds with your own persistent `release-keys` following PixelOS / LineageOS signing documentation so future updates can be dirty-flashed without wiping data.

---

## Flashing Instructions

> These steps assume `adb` and `fastboot` are already available in your terminal and the phone's **Bootloader is unlocked**. Redmi K30 Ultra (`cezanne`) is an **A-only** device.

### Before You Start

- **Required Stock Firmware**: Your device **must** be on **MIUI 14 `V14.0.5.0.SJNCNXM`** firmware before flashing (if coming from an older MIUI version, flash the official `V14.0.5.0.SJNCNXM` Fastboot package first without relocking the bootloader).
- Back up all personal data — first-time installation requires formatting `/data`.
- Download `PixelOS_cezanne-17.0-*.zip`, all 6 companion Fastboot images (`boot.img`, `dtbo.img`, `recovery.img`, `vbmeta.img`, `vbmeta_system.img`, `vbmeta_vendor.img`), and `SHA256SUMS.txt` from SourceForge, and verify checksums before flashing.

### 1. First-Time Installation (Clean Flash)

#### Step 1: Enter Fastboot Mode

Power off the phone and hold **Volume Down + Power** (or run `adb reboot bootloader`).

#### Step 2: Flash Companion Fastboot Images

```bash
fastboot flash boot boot.img
fastboot flash dtbo dtbo.img
fastboot flash recovery recovery.img
fastboot flash --disable-verity --disable-verification vbmeta vbmeta.img
fastboot flash --disable-verity --disable-verification vbmeta_system vbmeta_system.img
fastboot flash --disable-verity --disable-verification vbmeta_vendor vbmeta_vendor.img
```

> **Note**: Newer `fastboot` versions may print `Fetching super ... FAILED (remote: 'unknown command')` before each flash because Xiaomi's bootloader does not support `fetch`. This is completely harmless as long as `Sending ... OKAY` and `Writing ... OKAY` succeed.

#### Step 3: Reboot into PixelOS Recovery

```bash
fastboot reboot recovery
```

*(If the phone does not enter recovery automatically, immediately hold **Volume Up + Power** until PixelOS Recovery appears.)*

#### Step 4: Format Data & Enter ADB Sideload

On the phone in **PixelOS Recovery**:

1. Tap **Factory reset** → **Format data/factory reset** → **Format data**.
2. Go back to the main menu, then tap **Apply update** → **Apply from ADB**.

#### Step 5: Sideload PixelOS 17

```bash
adb sideload PixelOS_cezanne-17.0-*.zip
```

PixelOS already includes full Google Apps (GApps), so no additional packages are needed. Once sideload completes, select **Reboot system now**. First boot takes about 2–4 minutes.

### 2. Updating to a Newer Build (Dirty Flash, Preserves Data)

```bash
adb reboot recovery
```

In PixelOS Recovery, tap **Apply update** → **Apply from ADB**, then run:

```bash
adb sideload PixelOS_cezanne-17.0-*.zip
```

Once sideload finishes, tap **Reboot system now**.

### 3. Returning to Stock MIUI / Unbrick

Download the official MIUI 14 **`V14.0.5.0.SJNCNXM`** Fastboot package (`.tgz`), enter Fastboot mode, and run `flash_all.bat` (Windows) or `flash_all.sh` (Linux/macOS).

> **Warning**: **NEVER** run `flash_all_lock.bat` / `flash_all_lock.sh` unless you intentionally want to relock the bootloader.

---

## Upstream Credits & Acknowledgments

This project builds directly upon the hard work of the following open-source projects and community maintainers:

1. **PixelOS**
   - [PixelOS-AOSP](https://github.com/PixelOS-AOSP) for the Android 17 (`seventeen`) ROM base and Pixel features.
2. **The LineageOS Project**
   - [LineageOS](https://github.com/LineageOS) for the Android 17 / LineageOS 24.0 platform base, `extract-utils`, Aperture camera, [`android_hardware_mediatek`](https://github.com/LineageOS/android_hardware_mediatek), [`android_device_mediatek_sepolicy_vndr`](https://github.com/LineageOS/android_device_mediatek_sepolicy_vndr), [`android_hardware_xiaomi`](https://github.com/LineageOS/android_hardware_xiaomi), [`android_device_xiaomi_rosemary`](https://github.com/LineageOS/android_device_xiaomi_rosemary), and XiaomiParts (`clear_speaker_sound.mp3`).
3. **mt6873-dev**
   - [`mt6873-dev/android_kernel_xiaomi_mt6875`](https://github.com/mt6873-dev/android_kernel_xiaomi_mt6875) (`SukiSU-Ultra` branch) for the backported Linux `4.14.357-openela` kernel base.
4. **TheMuppets & MediaTek LineageOS 24.0 Contributors**
   - [`TheMuppets/proprietary_vendor_xiaomi_rosemary`](https://github.com/TheMuppets/proprietary_vendor_xiaomi_rosemary) (`lineage-24.0` branch) for the 64-bit Android 17 MediaTek IMS/VT donor blobs used at build time.
5. **NCJFCQJ & Redmi K30 Ultra Community Maintainers**
   - [`NCJFCQJ/android_device_xiaomi_cezanne`](https://github.com/NCJFCQJ/android_device_xiaomi_cezanne) (`qpr3` branch) and prior `cezanne` community maintainers for hardware configuration references.

---

## License & Disclaimer

- This repository is licensed under the [Apache License 2.0](LICENSE). Kernel patches target a Linux kernel licensed under the [GNU General Public License v2.0](LICENSES/GPL-2.0.txt). Individual file copyright headers, SPDX identifiers, and third-party notices remain in effect; see [`NOTICE`](NOTICE).
- No Xiaomi proprietary blobs, stock MIUI images, firmware binaries, prebuilt DTB, DTBO, or `recovery_dtbo` files are included or redistributed here.
- Flash at your own risk. Always back up your personal data before modifying device partitions.
