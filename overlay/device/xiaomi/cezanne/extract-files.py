#!/usr/bin/env -S PYTHONPATH=../../../tools/extract-utils python3
#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

import struct

from extract_utils.fixups_blob import (
    BlobFixupCtx,
    File,
    blob_fixup,
    blob_fixups_user_type,
)
from extract_utils.fixups_lib import (
    lib_fixups,
    lib_fixups_user_type,
)
from extract_utils.main import (
    ExtractUtils,
    ExtractUtilsModule,
)
from extract_utils.tools import (
    llvm_objdump_path,
)
from extract_utils.utils import (
    run_cmd,
)

namespace_imports = [
    'device/xiaomi/cezanne',
    'hardware/mediatek',
    'hardware/mediatek/libmtkperf_client',
    'hardware/xiaomi',
    'vendor/xiaomi/cezanne',
]


def blob_fixup_graphic_buffer_size(
    ctx: BlobFixupCtx,
    file: File,
    file_path: str,
    *args,
    **kwargs,
):
    """Patch AArch64 `mov w0, #0x100` -> `mov w0, #0xd30` ONLY when followed by
    a GraphicBuffer constructor call within the next 24 instructions.

    Prevents corrupting unrelated 256-byte allocations such as
    ISP_MGR_G2C::apply_P2 in libcam.isptuning.so.
    """
    lines = run_cmd(
        [
            llvm_objdump_path,
            '--disassemble-all',
            file_path,
        ]
    ).splitlines()

    offsets_to_patch = []
    for i, raw in enumerate(lines):
        parts = raw.split(maxsplit=5)
        if len(parts) != 6:
            continue
        offset, _, instruction, register, value, _ = parts
        if instruction == 'mov' and register[:-1] == 'w0' and value == '#0x100':
            window = '\n'.join(lines[i + 1 : i + 25])
            if '_ZN7android13GraphicBufferC' in window:
                offsets_to_patch.append(int(offset[:-1], 16))

    if not offsets_to_patch:
        raise RuntimeError(f'No GraphicBuffer allocation sites found in {file_path}')

    with open(file_path, 'rb+') as f:
        for off in offsets_to_patch:
            f.seek(off)
            f.write(b'\x00\xa6\x81\x52')  # AArch64 mov w0, #0xd30


def blob_fixup_codec2_drop_dummy_work(
    ctx: BlobFixupCtx,
    file: File,
    file_path: str,
    *args,
    **kwargs,
):
    """Short-circuit empty-worklets FLAG_DROP_FRAME dummy works in
    V1_2::utils::Component::queue (libcodec2_hidl@1.2-v31.so).

    PixelOS/LineageOS frameworks/av (commit 93c89aeb0e) periodically calls
    CCodecBufferChannel::queueDummyWork() on c2.mtk.*.decoder* after 500 ms
    without input availability, queuing a 1-item C2Work with
    input.flags == FLAG_DROP_FRAME (1), empty input.buffers, and empty worklets.
    Stock Android 12 MTK video/audio decoders unconditionally dereference
    work->worklets.front() and SIGSEGV. Dropping that dummy work before
    queue_nb returns Status::OK and runs the normal ~std::list() cleanup.
    """
    HOOK_ADDR = 0xDDB8
    CAVE_ADDR = 0x11C10  # Inside .text alignment pad (0x11c0c..0x12000) before __cfi_check
    CFI_ANCHOR_ADDR = 0x12000

    # Expected 16 bytes at 0xddb4..0xddc4:
    #   ddb4: tbz  w0, #0, 0xddf4   (36000200)
    #   ddb8: ldr  x23, [sp, #0x8]  (f94007f7)  <-- replaced with `b 0x11c10`
    #   ddbc: cmp  x23, x21         (eb1502ff)
    #   ddc0: b.eq 0xddfc           (540001e0)
    EXPECTED_HOOK_WINDOW = bytes.fromhex('00020036 f70740f9 ff0215eb e0010054')
    EXPECTED_CFI_ANCHOR = bytes.fromhex('fe0f1ff8')  # str x30, [sp, #-0x10]!
    HOOK_BRANCH = struct.pack('<I', 0x14000F96)  # b 0x11c10

    # 16-instruction (64-byte) stub at 0x11c10:
    #   11c10: ldr  x23, [sp, #0x8]       ; displaced insn (items.__end_.__next_)
    #   11c14: ldr  x8, [sp, #0x10]       ; items.__size_
    #   11c18: cmp  x8, #0x1
    #   11c1c: b.ne 0xddbc
    #   11c20: ldr  x8, [x23, #0x10]      ; work = items.front().get()
    #   11c24: cbz  x8, 0xddbc
    #   11c28: ldr  x9, [x8, #0x88]       ; work->worklets.__size_
    #   11c2c: cbnz x9, 0xddbc
    #   11c30: ldr  w9, [x8, #0x10]       ; work->input.flags
    #   11c34: cmp  w9, #0x1              ; C2FrameData::FLAG_DROP_FRAME
    #   11c38: b.ne 0xddbc
    #   11c3c: ldp  x9, x10, [x8, #0x30]  ; work->input.buffers.{__begin_, __end_}
    #   11c40: cmp  x9, x10
    #   11c44: b.ne 0xddbc
    #   11c48: mov  w0, wzr               ; Status::OK
    #   11c4c: b    0xde2c                ; normal Return<Status> + ~list() cleanup
    STUB_WORDS = (
        0xF94007F7,
        0xF9400BE8,
        0xF100051F,
        0x54FE0D01,
        0xF9400AE8,
        0xB4FE0CC8,
        0xF9404509,
        0xB5FE0C89,
        0xB9401109,
        0x7100053F,
        0x54FE0C21,
        0xA9432909,
        0xEB0A013F,
        0x54FE0BC1,
        0x2A1F03E0,
        0x17FFF078,
    )
    STUB_BYTES = struct.pack(f'<{len(STUB_WORDS)}I', *STUB_WORDS)

    with open(file_path, 'rb+') as f:
        f.seek(HOOK_ADDR - 4)
        hook_window = f.read(16)
        f.seek(CFI_ANCHOR_ADDR)
        cfi_anchor = f.read(4)
        f.seek(CAVE_ADDR)
        cave_bytes = f.read(len(STUB_BYTES))

        if cfi_anchor != EXPECTED_CFI_ANCHOR:
            raise RuntimeError(
                f'Unexpected __cfi_check anchor in {file_path}: {cfi_anchor.hex()}'
            )

        already_patched_window = (
            EXPECTED_HOOK_WINDOW[:4] + HOOK_BRANCH + EXPECTED_HOOK_WINDOW[8:]
        )
        if hook_window == already_patched_window and cave_bytes == STUB_BYTES:
            return

        if hook_window != EXPECTED_HOOK_WINDOW:
            raise RuntimeError(
                f'Unexpected Component::queue hook bytes in {file_path}: '
                f'{hook_window.hex()}'
            )
        if any(b != 0 for b in cave_bytes):
            raise RuntimeError(
                f'Non-zero bytes in .text code cave 0x{CAVE_ADDR:x} of {file_path}'
            )

        f.seek(HOOK_ADDR)
        f.write(HOOK_BRANCH)
        f.seek(CAVE_ADDR)
        f.write(STUB_BYTES)


def lib_fixup_vendor_suffix(lib: str, partition: str, *args, **kwargs):
    return f'{lib}_{partition}' if partition == 'vendor' else None


lib_fixups: lib_fixups_user_type = {
    **lib_fixups,
    ('vendor.mediatek.hardware.videotelephony@1.0',): lib_fixup_vendor_suffix,
}

blob_fixups: blob_fixups_user_type = {
    # Pacman 64-bit Android 17 IMS blobs
    'system_ext/lib64/libimsma.so': blob_fixup()
        .replace_needed('libsink.so', 'libsink-mtk.so'),
    'system_ext/lib64/libsink-mtk.so': blob_fixup()
        .add_needed('libaudioclient_shim.so'),
    'system_ext/priv-app/ImsService/ImsService.apk': blob_fixup()
        .apktool_patch('blob-patches'),

    # Audio (V14.0.5.0 primary HAL + smartpa)
    'vendor/lib/hw/audio.primary.mt6885.so': blob_fixup()
        .replace_needed('libalsautils.so', 'libalsautils-v31.so')
        .replace_needed('libtinyxml2.so', 'libtinyxml2-v34.so')
        .add_needed('libstagefright_foundation-v33.so'),
    'vendor/lib/librt_extamp_intf.so': blob_fixup()
        .replace_needed('libtinyxml2.so', 'libtinyxml2-v34.so'),

    # Camera (V14.0.5.0 MT6885 / MT6889 ISP + GraphicBuffer layout fixups)
    (
        'vendor/lib64/libmtkcam_stdutils.so',
        'vendor/lib64/hw/android.hardware.camera.provider@2.6-impl-mediatek.so',
    ): blob_fixup()
        .replace_needed('libutils.so', 'libutils-v32.so'),
    (
        'vendor/lib64/libcam.halisp.so',
        'vendor/lib64/libcam.isptuning.so',
        'vendor/lib64/libmtkcam_3rdparty.customer.so',
    ): blob_fixup()
        .call(blob_fixup_graphic_buffer_size),
    'vendor/lib64/libmtkcam_featurepolicy.so': blob_fixup()
        .sig_replace(
            '88 2E 01 B9 E8 87 40 B9 C8 0B 00 34 88 2A 01 B9',
            '88 2E 01 B9 28 02 80 52',
        ),

    # Codec2 v1.2 (64-bit VNDK v31 stack)
    'vendor/bin/hw/android.hardware.media.c2@1.2-mediatek-64b': blob_fixup()
        .replace_needed('libavservices_minijail_vendor.so', 'libavservices_minijail.so')
        .replace_needed('libcodec2_hidl@1.0.so', 'libcodec2_hidl@1.0-v31.so')
        .replace_needed('libcodec2_hidl@1.1.so', 'libcodec2_hidl@1.1-v31.so')
        .replace_needed('libcodec2_hidl@1.2.so', 'libcodec2_hidl@1.2-v31.so')
        .replace_needed('libcodec2_vndk.so', 'libcodec2_vndk-v31.so'),
    'vendor/lib64/libcodec2_hidl@1.0-v31.so': blob_fixup()
        .replace_needed('libstagefright_bufferqueue_helper.so', 'libstagefright_bufferqueue_helper-v33.so')
        .replace_needed('libcodec2_hidl_plugin.so', 'libcodec2_hidl_plugin-v31.so')
        .replace_needed('libcodec2_vndk.so', 'libcodec2_vndk-v31.so')
        .replace_needed('libui.so', 'libui-v32.so')
        .add_needed('libbase_shim.so'),
    'vendor/lib64/libcodec2_hidl@1.1-v31.so': blob_fixup()
        .replace_needed('libstagefright_bufferqueue_helper.so', 'libstagefright_bufferqueue_helper-v33.so')
        .replace_needed('libcodec2_hidl@1.0.so', 'libcodec2_hidl@1.0-v31.so')
        .replace_needed('libcodec2_hidl_plugin.so', 'libcodec2_hidl_plugin-v31.so')
        .replace_needed('libcodec2_vndk.so', 'libcodec2_vndk-v31.so')
        .replace_needed('libui.so', 'libui-v32.so')
        .add_needed('libbase_shim.so'),
    'vendor/lib64/libcodec2_hidl@1.2-v31.so': blob_fixup()
        .replace_needed('libstagefright_bufferqueue_helper.so', 'libstagefright_bufferqueue_helper-v33.so')
        .replace_needed('libcodec2_hidl@1.0.so', 'libcodec2_hidl@1.0-v31.so')
        .replace_needed('libcodec2_hidl@1.1.so', 'libcodec2_hidl@1.1-v31.so')
        .replace_needed('libcodec2_hidl_plugin.so', 'libcodec2_hidl_plugin-v31.so')
        .replace_needed('libcodec2_vndk.so', 'libcodec2_vndk-v31.so')
        .replace_needed('libui.so', 'libui-v32.so')
        .add_needed('libbase_shim.so')
        .call(blob_fixup_codec2_drop_dummy_work),
    'vendor/lib64/libcodec2_hidl_plugin-v31.so': blob_fixup()
        .replace_needed('libcodec2_vndk.so', 'libcodec2_vndk-v31.so'),
    (
        'vendor/lib64/libcodec2_mtk_c2store.so',
        'vendor/lib64/libcodec2_vpp_qt_plugin.so',
        'vendor/lib64/libcodec2_vpp_rs_plugin.so',
        'vendor/lib64/libcodec2_soft_mtk_alacdec.so',
        'vendor/lib64/libcodec2_soft_mtk_apedec.so',
        'vendor/lib64/libcodec2_soft_mtk_imaadpcmdec.so',
        'vendor/lib64/libcodec2_soft_mtk_mp3dec.so',
        'vendor/lib64/libcodec2_soft_mtk_msadpcmdec.so',
    ): blob_fixup()
        .replace_needed('libcodec2_soft_common.so', 'libcodec2_soft_common-v31.so')
        .replace_needed('libcodec2_vndk.so', 'libcodec2_vndk-v31.so')
        .replace_needed('libstagefright_foundation.so', 'libstagefright_foundation-v33.so')
        .replace_needed('libsfplugin_ccodec_utils.so', 'libsfplugin_ccodec_utils-v31.so'),
    (
        'vendor/lib64/libcodec2_mtk_vdec.so',
        'vendor/lib64/libcodec2_mtk_venc.so',
    ): blob_fixup()
        .replace_needed('libcodec2_soft_common.so', 'libcodec2_soft_common-v31.so')
        .replace_needed('libcodec2_vndk.so', 'libcodec2_vndk-v31.so')
        .replace_needed('libformatter.so', 'libformatter_mtk.so')
        .replace_needed('libstagefright_foundation.so', 'libstagefright_foundation-v33.so')
        .replace_needed('libsfplugin_ccodec_utils.so', 'libsfplugin_ccodec_utils-v31.so')
        .replace_needed('libui.so', 'libui-v32.so'),
    'vendor/lib64/libcodec2_soft_common-v31.so': blob_fixup()
        .replace_needed('libcodec2_vndk.so', 'libcodec2_vndk-v31.so')
        .replace_needed('libstagefright_foundation.so', 'libstagefright_foundation-v33.so')
        .replace_needed('libsfplugin_ccodec_utils.so', 'libsfplugin_ccodec_utils-v31.so'),
    'vendor/lib64/libcodec2_vndk-v31.so': blob_fixup()
        .replace_needed('libui.so', 'libui-v32.so')
        .replace_needed('libstagefright_foundation.so', 'libstagefright_foundation-v33.so'),
    'vendor/lib64/libsfplugin_ccodec_utils-v31.so': blob_fixup()
        .replace_needed('libcodec2_vndk.so', 'libcodec2_vndk-v31.so'),

    # Display / Graphics / PQ
    'vendor/lib64/hw/displayfeature.default.so': blob_fixup()
        .replace_needed('libstagefright_foundation.so', 'libstagefright_foundation-v33.so'),
    'vendor/lib64/hw/hwcomposer.mt6885.so': blob_fixup()
        .add_needed('libprocessgroup_shim.so'),
    (
        'vendor/lib/hw/vendor.mediatek.hardware.pq@2.13-impl.so',
        'vendor/lib64/hw/vendor.mediatek.hardware.pq@2.13-impl.so',
    ): blob_fixup()
        .replace_needed('libtinyxml2.so', 'libtinyxml2-v34.so')
        .replace_needed('libutils.so', 'libutils-v32.so'),

    # DRM Widevine (libprotobuf-cpp-lite-3.9.1 -> -vendorcompat handled by lib_fixups while keeping stem SONAME)
    (
        'vendor/lib/mediadrm/libwvdrmengine.so',
        'vendor/lib64/mediadrm/libwvdrmengine.so',
    ): blob_fixup()
        .replace_needed('libstagefright_foundation.so', 'libstagefright_foundation-v33.so'),

    # Fingerprint (bypass MiFxTunnel HIDL registration UAF in goodix::registerHwbinderService)
    'vendor/lib64/libgf_hal.so': blob_fixup()
        .sig_replace(
            'FF 83 01 D1 FD 7B 03 A9 F5 23 00 F9 F4 4F 05 A9 FD C3 00 91 54 D0 3B D5',
            '00 00 80 D2 C0 03 5F D6',
        ),

    # GNSS
    (
        'vendor/bin/hw/android.hardware.gnss-service.mediatek',
        'vendor/lib64/hw/android.hardware.gnss-impl-mediatek.so',
    ): blob_fixup()
        .replace_needed('android.hardware.gnss-V1-ndk_platform.so', 'android.hardware.gnss-V1-ndk.so'),
    'vendor/bin/mnld': blob_fixup()
        .replace_needed('libsensorndkbridge.so', 'android.hardware.sensors@1.0-convert-shared.so')
        .replace_needed('libmnl.so', 'libmnl_mtk.so'),
    'vendor/lib64/libmnl_mtk.so': blob_fixup()
        .add_needed('libcutils.so'),

    # NFC (NXP SN100U)
    'vendor/lib64/nfc_nci.nqx.default.hw.so': blob_fixup()
        .add_needed('libbase_shim.so'),

    # NeuralNetworks / NVRAM / RIL / TEE
    'vendor/bin/hw/android.hardware.neuralnetworks@1.3-service-mtk-neuron': blob_fixup()
        .add_needed('libbase_shim.so')
        .add_needed('libprocessgroup_shim.so'),
    (
        'vendor/lib/libnvram.so',
        'vendor/lib64/libnvram.so',
        'vendor/lib/libsysenv.so',
        'vendor/lib64/libsysenv.so',
    ): blob_fixup()
        .add_needed('libbase_shim.so'),
    'vendor/bin/hw/mtkfusionrild': blob_fixup()
        .add_needed('libutils-v32.so'),
    'vendor/lib64/libmtkutils.so': blob_fixup()
        .add_needed('libprocessgroup_shim.so'),
    (
        'vendor/lib64/lib3a.ae.stat.so',
        'vendor/lib64/lib3a.flash.so',
        'vendor/lib64/lib3a.sensors.color.so',
        'vendor/lib64/lib3a.sensors.flicker.so',
        'vendor/lib64/libSQLiteModule_VER_ALL.so',
        'vendor/lib64/libaaa_ltm.so',
        'vendor/lib64/libteei_daemon_vfs.so',
    ): blob_fixup()
        .add_needed('liblog.so'),
    (
        'vendor/lib64/libalLDC.so',
        'vendor/lib64/libalhLDC.so',
    ): blob_fixup()
        .clear_symbol_version('AHardwareBuffer_allocate')
        .clear_symbol_version('AHardwareBuffer_describe')
        .clear_symbol_version('AHardwareBuffer_lock')
        .clear_symbol_version('AHardwareBuffer_release')
        .clear_symbol_version('AHardwareBuffer_unlock'),
    'vendor/lib64/libvidhance.so': blob_fixup()
        .add_needed('libcomparetf2_shim.so')
        .add_needed('libdemangle.so'),

    # Sensors
    'vendor/bin/hw/android.hardware.sensors@2.0-service.multihal-mediatek': blob_fixup()
        .add_needed('libbase_shim.so'),
    'vendor/lib64/hw/sensors.mt6885.so': blob_fixup()
        .replace_needed('libstagefright_foundation.so', 'libstagefright_foundation-v33.so'),
    (
        'vendor/lib/libaalservice.so',
        'vendor/lib64/libaalservice.so',
        'vendor/lib64/libcam.utils.sensorprovider.so',
    ): blob_fixup()
        .replace_needed('libsensorndkbridge.so', 'android.hardware.sensors@1.0-convert-shared.so'),
}  # fmt: skip

module = ExtractUtilsModule(
    'cezanne',
    'xiaomi',
    blob_fixups=blob_fixups,
    lib_fixups=lib_fixups,
    namespace_imports=namespace_imports,
)

if __name__ == '__main__':
    utils = ExtractUtils.device(module)
    utils.run()
