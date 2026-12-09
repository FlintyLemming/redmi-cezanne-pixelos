#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

# Inherit from those products. Most specific first.
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)

# Display dimensions for PixelOS bootanimation resolution selection
TARGET_SCREEN_WIDTH := 1080
TARGET_SCREEN_HEIGHT := 2400

# Inherit some common PixelOS stuff.
$(call inherit-product, vendor/custom/config/common_full_phone.mk)

# Inherit from cezanne device
$(call inherit-product, device/xiaomi/cezanne/device.mk)

PRODUCT_NAME := custom_cezanne
PRODUCT_DEVICE := cezanne
PRODUCT_SYSTEM_NAME := cezanne
PRODUCT_SYSTEM_DEVICE := cezanne
PRODUCT_MANUFACTURER := Xiaomi
PRODUCT_BRAND := Redmi
PRODUCT_MODEL := M2006J10C

PRODUCT_CHARACTERISTICS := nosdcard
PRODUCT_GMS_CLIENTID_BASE := android-xiaomi

# Kernel 4.14 lacks UFFD minor-fault/WP support
PRODUCT_ENABLE_UFFD_GC := false

PRODUCT_BUILD_PROP_OVERRIDES += \
    BuildDesc="cezanne-user 12 SP1A.210812.016 V14.0.5.0.SJNCNXM release-keys" \
    BuildFingerprint=Redmi/cezanne/cezanne:12/SP1A.210812.016/V14.0.5.0.SJNCNXM:user/release-keys \
    DeviceProduct=cezanne \
    SystemName=cezanne
