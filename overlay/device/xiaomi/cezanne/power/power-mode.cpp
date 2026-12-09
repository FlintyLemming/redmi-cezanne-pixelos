/*
 * SPDX-FileCopyrightText: The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include <aidl/android/hardware/power/BnPower.h>
#include <android-base/logging.h>
#include <android-base/unique_fd.h>

#include <fcntl.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define TOUCH_DEV_PATH "/dev/xiaomi-touch"
#define TOUCH_MAGIC 'T'
#define TOUCH_IOC_SET_CUR_VALUE _IO(TOUCH_MAGIC, 0)
#define TOUCH_DOUBLETAP_MODE 14

namespace aidl {
namespace google {
namespace hardware {
namespace power {
namespace impl {
namespace pixel {

using ::aidl::android::hardware::power::Mode;

bool isDeviceSpecificModeSupported(Mode type, bool* _aidl_return) {
    switch (type) {
        case Mode::DOUBLE_TAP_TO_WAKE:
            *_aidl_return = true;
            return true;
        default:
            return false;
    }
}

bool setDeviceSpecificMode(Mode type, bool enabled) {
    switch (type) {
        case Mode::DOUBLE_TAP_TO_WAKE: {
            ::android::base::unique_fd fd(open(TOUCH_DEV_PATH, O_RDWR));
            if (!fd.ok()) {
                LOG(WARNING) << "Failed to open " << TOUCH_DEV_PATH;
                return false;
            }
            int arg[2] = {TOUCH_DOUBLETAP_MODE, enabled ? 1 : 0};
            if (ioctl(fd.get(), TOUCH_IOC_SET_CUR_VALUE, &arg) < 0) {
                LOG(WARNING) << "Failed to set double-tap mode";
                return false;
            }
            return true;
        }
        default:
            return false;
    }
}

}  // namespace pixel
}  // namespace impl
}  // namespace power
}  // namespace hardware
}  // namespace google
}  // namespace aidl
