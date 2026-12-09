# Device configuration for Xiaomi Redmi K30 Ultra (`cezanne`)

PixelOS Android 17 (`seventeen`) device tree for Xiaomi Redmi K30 Ultra (`cezanne`, MediaTek Dimensity 1000+ / MT6889Z).

## Device specifications

| Spec | Value |
| :--- | :--- |
| SoC | MediaTek MT6889Z Dimensity 1000+ (7nm) |
| CPU | Octa-core (4x2.6 GHz Cortex-A77 & 4x2.0 GHz Cortex-A55) |
| GPU | Mali-G77 MC9 (`r32p1`) |
| Memory | 6 GB / 8 GB LPDDR4X |
| Storage | 128 GB / 256 GB / 512 GB UFS 2.1 |
| Battery | 4500 mAh Li-Po |
| Display | 6.67" 1080x2400 AMOLED, 120Hz, HDR10+, Optical UDFPS |
| Cameras | Rear: 64MP + 13MP + 5MP + 2MP; Front: 20MP motorized pop-up |
| Shipped Android | 10 (MIUI 12); Final stock firmware: `V14.0.5.0.SJNCNXM` (Android 12) |

## Target Base

- ROM: PixelOS 17 (`seventeen`, `android-17.0.0_r1` / LineageOS 24.0 base)
- Product: `custom_cezanne`
- Vendor blobs: Stock MIUI 14 `V14.0.5.0.SJNCNXM` + 64-bit Android 17 MTK IMS (`system_ext`)
- Kernel: Backported Linux 4.14 (`kernel/xiaomi/mt6885`, branch `seventeen`) with `ro.bpf.kver_override=5.10.239`
