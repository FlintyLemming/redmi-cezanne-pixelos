#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Extract stock MIUI 14 V14.0.5.0.SJNCNXM DTB/DTBO prebuilts and vendor blobs
(merged with 64-bit Android 17 MTK IMS/Hotword files from rosemary-vendor)
without requiring root/sudo.
"""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

EXPECTED_PREBUILTS = {
    "prebuilt/dtb/mt6885.dtb": (
        198101,
        "4863a2350631f941112771a084e6fa6d0cfb408f49838f977939b2e82c107229",
    ),
    "prebuilt/dtbo.img": (
        96432,
        "e0c7a1133703393a9d99f9ae96aabb02540113dd34691be03908f1e126512222",
    ),
    "prebuilt/recovery_dtbo.img": (
        92735,
        "e9291f6176c6e60854926886eee00ea49188281f359f6f24196d2e6686371cd7",
    ),
}

SPARSE_MAGIC = b"\x3a\xff\x26\xed"

REQUIRED_ROSEMARY_PATHS = (
    "system/framework/mediatek-ims-base.jar",
    "system/framework/mediatek-telephony-base.jar",
    "system_ext/bin/vtservice",
    "system_ext/etc/init/init.vtservice.rc",
    "system_ext/etc/permissions/com.android.hotwordenrollment.common.util.xml",
    "system_ext/etc/sysconfig/com.mediatek.ims.config.xml",
    "system_ext/framework/com.android.hotwordenrollment.common.util.jar",
    "system_ext/framework/mediatek-ims-extension-plugin.jar",
    "system_ext/lib64/libimsma.so",
    "system_ext/lib64/libsink-mtk.so",
    "system_ext/priv-app/ImsService/ImsService.apk",
    "system_ext/priv-app/MtkGbaService/MtkGbaService.apk",
    "system_ext/priv-app/MtkTelephonyAssist/MtkTelephonyAssist.apk",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_miui_images_dir(miui_dir: Path) -> Path:
    if (miui_dir / "boot.img").is_file() and (miui_dir / "dtbo.img").is_file():
        return miui_dir
    sub = miui_dir / "images"
    if (sub / "boot.img").is_file() and (sub / "dtbo.img").is_file():
        return sub
    raise FileNotFoundError(
        f"Could not locate boot.img & dtbo.img under {miui_dir} (or {sub}). "
        "Pass the unpacked MIUI 14 V14.0.5.0.SJNCNXM Fastboot package directory."
    )


def resolve_rosemary_prop_dir(rosemary_dir: Path) -> Path:
    prop = rosemary_dir / "proprietary"
    if (prop / "system_ext").is_dir():
        return prop
    if (rosemary_dir / "system_ext").is_dir():
        return rosemary_dir
    raise FileNotFoundError(
        f"Could not locate proprietary/system_ext under {rosemary_dir}. "
        "Clone https://github.com/TheMuppets/proprietary_vendor_xiaomi_rosemary (branch lineage-24.0)."
    )


def find_tool(name: str, src_root: Path) -> str | None:
    candidates = [
        src_root / "out/host/linux-x86/bin" / name,
    ]
    for c in candidates:
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    found = shutil.which(name)
    if found:
        return found
    for sbin in ("/usr/sbin", "/sbin", "/usr/local/sbin", "/usr/local/bin"):
        p = Path(sbin) / name
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return None


def verify_prebuilt(path: Path, rel_key: str, skip_verify: bool) -> None:
    expected_size, expected_sha = EXPECTED_PREBUILTS[rel_key]
    actual_size = path.stat().st_size
    actual_sha = sha256_file(path)
    if not skip_verify and (actual_size != expected_size or actual_sha != expected_sha):
        raise RuntimeError(
            f"SHA-256 / size mismatch for {rel_key}:\n"
            f"  expected: {expected_size} B, {expected_sha}\n"
            f"  actual:   {actual_size} B, {actual_sha}\n"
            "Ensure you supplied stock MIUI 14 V14.0.5.0.SJNCNXM images "
            "(or pass --skip-sha-check if intentionally testing another stock base)."
        )
    print(f"[PREBUILT:OK] {rel_key} ({actual_size} B, sha256={actual_sha[:16]}...)")


def extract_stock_prebuilts(
    src_root: Path,
    miui_images: Path,
    device_out_dir: Path,
    skip_verify: bool,
) -> None:
    unpack_bootimg = src_root / "system/tools/mkbootimg/unpack_bootimg.py"
    if not unpack_bootimg.is_file():
        raise FileNotFoundError(
            f"Missing AOSP unpack_bootimg.py at {unpack_bootimg}. "
            "Make sure --src points to a synced PixelOS 17 source tree."
        )

    boot_img = miui_images / "boot.img"
    dtbo_img = miui_images / "dtbo.img"
    recovery_img = miui_images / "recovery.img"
    for req in (boot_img, dtbo_img, recovery_img):
        if not req.is_file():
            raise FileNotFoundError(f"Missing required stock MIUI image: {req}")

    with tempfile.TemporaryDirectory(prefix="cezanne_bootimg_") as tmp:
        tmp_path = Path(tmp)
        boot_out = tmp_path / "boot"
        rec_out = tmp_path / "recovery"

        subprocess.run(
            [sys.executable, str(unpack_bootimg), "--boot_img", str(boot_img), "--out", str(boot_out)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            [sys.executable, str(unpack_bootimg), "--boot_img", str(recovery_img), "--out", str(rec_out)],
            check=True,
            stdout=subprocess.DEVNULL,
        )

        dtb_src = boot_out / "dtb"
        rec_dtbo_src = rec_out / "recovery_dtbo"
        if not dtb_src.is_file():
            raise RuntimeError(f"unpack_bootimg did not produce 'dtb' from {boot_img}")
        if not rec_dtbo_src.is_file():
            raise RuntimeError(f"unpack_bootimg did not produce 'recovery_dtbo' from {recovery_img}")

        dtb_dst = device_out_dir / "prebuilt/dtb/mt6885.dtb"
        dtbo_dst = device_out_dir / "prebuilt/dtbo.img"
        rec_dtbo_dst = device_out_dir / "prebuilt/recovery_dtbo.img"

        dtb_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dtb_src, dtb_dst)
        shutil.copy2(dtbo_img, dtbo_dst)
        shutil.copy2(rec_dtbo_src, rec_dtbo_dst)

        for dst, key in (
            (dtb_dst, "prebuilt/dtb/mt6885.dtb"),
            (dtbo_dst, "prebuilt/dtbo.img"),
            (rec_dtbo_dst, "prebuilt/recovery_dtbo.img"),
        ):
            dst.chmod(0o644)
            verify_prebuilt(dst, key, skip_verify)


def unpack_super_and_extract_miui(
    src_root: Path,
    miui_images: Path,
    work_dir: Path,
) -> Path:
    super_img = miui_images / "super.img"
    part_dir = work_dir / "partitions"
    ext_dir = work_dir / "extracted"

    if (ext_dir / "vendor/build.prop").is_file() and (
        ext_dir / "system/lib64/libstagefright_bufferqueue_helper.so"
    ).is_file():
        print(f"[MIUI:REUSE] Using already-extracted MIUI tree at {ext_dir}")
        return ext_dir

    # Reuse already-unpacked vendor.img/system.img if user placed them under miui_images/partitions
    if (miui_images / "partitions/vendor.img").is_file() and (
        miui_images / "partitions/system.img"
    ).is_file():
        part_dir = miui_images / "partitions"
        print(f"[SUPER:REUSE] Using existing unpacked partitions in {part_dir}")
    else:
        if not super_img.is_file():
            raise FileNotFoundError(
                f"Missing {super_img} (and no --extracted-miui provided). "
                "Provide stock MIUI V14.0.5.0.SJNCNXM super.img or pass --extracted-miui."
            )
        part_dir.mkdir(parents=True, exist_ok=True)
        lpunpack = find_tool("lpunpack", src_root)
        if not lpunpack:
            raise RuntimeError(
                "Missing 'lpunpack' tool. Build it inside your PixelOS tree without sudo via:\n"
                "  source build/envsetup.sh && lunch custom_cezanne-cp2a-userdebug && m simg2img lpunpack debugfs\n"
                "or pass --extracted-miui <dir> if you already extracted vendor/ and system/."
            )

        with super_img.open("rb") as f:
            magic = f.read(4)

        raw_super = super_img
        if magic == SPARSE_MAGIC:
            simg2img = find_tool("simg2img", src_root)
            if not simg2img:
                raise RuntimeError(
                    "super.img is Android sparse, but 'simg2img' was not found. "
                    "Install android-sdk-libsparse-utils or run 'm simg2img lpunpack'."
                )
            raw_super = work_dir / "super.raw.img"
            if not raw_super.is_file():
                print(f"[SUPER] Unsparsing {super_img} -> {raw_super} ...")
                subprocess.run([simg2img, str(super_img), str(raw_super)], check=True)

        print(f"[SUPER] Unpacking logical partitions with {lpunpack} ...")
        subprocess.run([lpunpack, str(raw_super), str(part_dir)], check=True)
        if raw_super != super_img and raw_super.is_file():
            raw_super.unlink()

    vendor_img = part_dir / "vendor.img"
    system_img = part_dir / "system.img"
    if not vendor_img.is_file() or not system_img.is_file():
        raise FileNotFoundError(
            f"Expected vendor.img and system.img in {part_dir} after lpunpack."
        )

    debugfs = find_tool("debugfs", src_root)
    if not debugfs:
        raise RuntimeError(
            "Missing 'debugfs' (from e2fsprogs) for zero-sudo ext4 extraction. "
            "Install e2fsprogs or pass --extracted-miui <dir>."
        )

    vendor_out = ext_dir / "vendor"
    sys_media_out = ext_dir / "system/media/audio"
    sys_lib64_out = ext_dir / "system/lib64"
    vendor_out.mkdir(parents=True, exist_ok=True)
    sys_media_out.mkdir(parents=True, exist_ok=True)
    sys_lib64_out.mkdir(parents=True, exist_ok=True)

    print(f"[EXT4] Extracting vendor.img -> {vendor_out} (zero-sudo via debugfs) ...")
    subprocess.run(
        [debugfs, "-R", f"rdump / {vendor_out}", str(vendor_img)],
        check=True,
    )

    print(f"[EXT4] Extracting pop-up sounds & compat lib from system.img ...")
    subprocess.run(
        [debugfs, "-R", f"rdump /system/media/audio/ui {sys_media_out}", str(system_img)],
        check=True,
    )
    subprocess.run(
        [
            debugfs,
            "-R",
            f"dump /system/lib64/libstagefright_bufferqueue_helper.so "
            f"{sys_lib64_out / 'libstagefright_bufferqueue_helper.so'}",
            str(system_img),
        ],
        check=True,
    )

    # Ensure readable permissions on extracted files (stock build.prop can be 0600)
    for root_d, dirs, files in os.walk(ext_dir):
        for d in dirs:
            p = Path(root_d) / d
            if not p.is_symlink():
                p.chmod(p.stat().st_mode | 0o755)
        for fn in files:
            p = Path(root_d) / fn
            if not p.is_symlink():
                p.chmod(p.stat().st_mode | 0o444)

    return ext_dir


def build_merged_dump(miui_ext: Path, rosemary_prop: Path, merged_dir: Path) -> None:
    if merged_dir.exists():
        shutil.rmtree(merged_dir)

    for req in REQUIRED_ROSEMARY_PATHS:
        if not (rosemary_prop / req).is_file():
            raise FileNotFoundError(
                f"Missing expected Pacman/IMS file in rosemary-vendor: {rosemary_prop / req}"
            )

    (merged_dir / "system/lib64").mkdir(parents=True, exist_ok=True)
    (merged_dir / "system/framework").mkdir(parents=True, exist_ok=True)

    # MIUI 14 V14.0.5.0.SJNCNXM partitions and targeted system files
    miui_vendor = miui_ext / "vendor"
    miui_media = miui_ext / "system/media"
    miui_bq = miui_ext / "system/lib64/libstagefright_bufferqueue_helper.so"
    for req in (miui_vendor, miui_media, miui_bq):
        if not req.exists():
            raise FileNotFoundError(f"Missing expected MIUI extracted path: {req}")

    os.symlink(miui_vendor.resolve(), merged_dir / "vendor")
    os.symlink(miui_media.resolve(), merged_dir / "system/media")
    os.symlink(miui_bq.resolve(), merged_dir / "system/lib64/libstagefright_bufferqueue_helper.so")

    for opt in ("product", "odm"):
        opt_src = miui_ext / opt
        if opt_src.is_dir():
            os.symlink(opt_src.resolve(), merged_dir / opt)
        else:
            (merged_dir / opt).mkdir(parents=True, exist_ok=True)

    # 31 Pacman 64-bit Android 17 IMS/VT & HotwordEnrollment files from rosemary-vendor
    os.symlink((rosemary_prop / "system_ext").resolve(), merged_dir / "system_ext")
    for jar in ("mediatek-ims-base.jar", "mediatek-telephony-base.jar"):
        os.symlink(
            (rosemary_prop / "system/framework" / jar).resolve(),
            merged_dir / "system/framework" / jar,
        )

    print(f"[MERGED:OK] Built merged extraction tree at {merged_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--src",
        required=True,
        type=Path,
        help="Path to the synced PixelOS 17 source root (after running apply_patches.py --apply)",
    )
    parser.add_argument(
        "--miui",
        required=True,
        type=Path,
        help="Path to unpacked stock MIUI 14 V14.0.5.0.SJNCNXM Fastboot dir (or its images/ subdir)",
    )
    parser.add_argument(
        "--rosemary-vendor",
        type=Path,
        help="Path to TheMuppets/proprietary_vendor_xiaomi_rosemary (branch lineage-24.0)",
    )
    parser.add_argument(
        "--extracted-miui",
        type=Path,
        help="Optional path to an already-extracted MIUI V14.0.5.0 directory (skips super.img unpack)",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help="Working directory for unpacked partitions and merged symlinks (default: <miui>/../cezanne-blob-work)",
    )
    parser.add_argument(
        "--device-out",
        type=Path,
        default=None,
        help="Override device/xiaomi/cezanne target dir for prebuilt DTB/DTBO output (default: <src>/device/xiaomi/cezanne)",
    )
    parser.add_argument(
        "--prebuilts-only",
        action="store_true",
        help="Only extract and SHA-256 verify stock prebuilt DTB, DTBO, and recovery_dtbo",
    )
    parser.add_argument(
        "--no-extract",
        action="store_true",
        help="Prepare prebuilts and merged dump tree, but do not invoke extract-files.py",
    )
    parser.add_argument(
        "--skip-sha-check",
        action="store_true",
        help="Skip strict V14.0.5.0.SJNCNXM SHA-256 verification on extracted DTB/DTBO prebuilts",
    )
    args = parser.parse_args()

    src_root = args.src.resolve(strict=True)
    miui_images = resolve_miui_images_dir(args.miui.resolve(strict=True))
    device_dir = (
        args.device_out.resolve()
        if args.device_out is not None
        else (src_root / "device/xiaomi/cezanne")
    )

    # Step 1: Extract stock V14.0.5.0 DTB / DTBO / recovery_dtbo prebuilts
    extract_stock_prebuilts(src_root, miui_images, device_dir, args.skip_sha_check)

    if args.prebuilts_only:
        print("PREBUILTS_OK")
        return 0

    if args.rosemary_vendor is None:
        parser.error("--rosemary-vendor is required unless --prebuilts-only is set")

    rosemary_prop = resolve_rosemary_prop_dir(args.rosemary_vendor.resolve(strict=True))
    work_dir = (
        args.work_dir.resolve()
        if args.work_dir is not None
        else (miui_images.parent / "cezanne-blob-work")
    )
    work_dir.mkdir(parents=True, exist_ok=True)

    # Step 2: Obtain extracted MIUI partitions (vendor + targeted system files)
    if args.extracted_miui is not None:
        miui_ext = args.extracted_miui.resolve(strict=True)
    else:
        miui_ext = unpack_super_and_extract_miui(src_root, miui_images, work_dir)

    # Step 3: Build merged symlink tree (1,483 MIUI + 31 Pacman/Hotword files)
    merged_dir = work_dir / "merged"
    build_merged_dump(miui_ext, rosemary_prop, merged_dir)

    if args.no_extract:
        print(f"MERGED_READY ({merged_dir})")
        return 0

    # Step 4: Invoke device/xiaomi/cezanne/extract-files.py
    extract_py = device_dir / "extract-files.py"
    if not extract_py.is_file():
        raise FileNotFoundError(
            f"Missing {extract_py}. Run scripts/apply_patches.py --root {src_root} --apply first."
        )

    print(f"[EXTRACT] Running {extract_py} {merged_dir} ...")
    subprocess.run([str(extract_py), str(merged_dir)], cwd=str(device_dir), check=True)
    print("PREPARE_STOCK_BLOBS_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
