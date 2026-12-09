/*
 * SPDX-FileCopyrightText: The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

#define LOG_TAG "UdfpsHandler.xiaomi_cezanne"

#include <aidl/android/hardware/biometrics/fingerprint/BnFingerprint.h>
#include <android-base/logging.h>
#include <android-base/unique_fd.h>

#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <fcntl.h>
#include <mutex>
#include <poll.h>
#include <sys/eventfd.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <atomic>

#include "UdfpsHandler.h"
#include "xiaomi_touch.h"

#define COMMAND_NIT 10
#define PARAM_NIT_FOD 1
#define PARAM_NIT_NONE 0

#define FOD_STATUS_OFF 0
#define FOD_STATUS_ON 1

#define TOUCH_DEV_PATH "/dev/xiaomi-touch"
#define TOUCH_MAGIC 'T'
#define TOUCH_IOC_SET_CUR_VALUE _IO(TOUCH_MAGIC, SET_CUR_VALUE)

#define FOD_UI_READY_PATH "/sys/class/drm/card0-DSI-1/fod_ui_ready"
#define FOD_UI_READY_TIMEOUT_MS 120

using ::aidl::android::hardware::biometrics::fingerprint::AcquiredInfo;

namespace {

bool readFodUiReady(int fd) {
    if (lseek(fd, 0, SEEK_SET) < 0) {
        return false;
    }
    char buf[16] = {};
    const ssize_t n = read(fd, buf, sizeof(buf) - 1);
    if (n <= 0) {
        return false;
    }
    buf[n] = '\0';
    return (std::strtol(buf, nullptr, 0) & 1) != 0;
}

}  // namespace

class XiaomiCezanneUdfpsHandler : public UdfpsHandler {
  public:
    void init(fingerprint_device_t* device) override {
        mDevice = device;
        mTouchFd = android::base::unique_fd(open(TOUCH_DEV_PATH, O_RDWR | O_CLOEXEC));
        if (!mTouchFd.ok()) {
            LOG(WARNING) << "Failed to open " << TOUCH_DEV_PATH;
        }
        mFodUiReadyFd = android::base::unique_fd(open(FOD_UI_READY_PATH, O_RDONLY | O_CLOEXEC));
        if (!mFodUiReadyFd.ok()) {
            LOG(WARNING) << "Failed to open " << FOD_UI_READY_PATH;
        }
        mCancelEventFd = android::base::unique_fd(eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC));
        if (!mCancelEventFd.ok()) {
            LOG(WARNING) << "Failed to create cancel eventfd";
        }
    }

    void onFingerDown(uint32_t /*x*/, uint32_t /*y*/, float /*minor*/, float /*major*/) override {
        LOG(DEBUG) << __func__;
        setFingerDown(true);
    }

    void onFingerUp() override {
        LOG(DEBUG) << __func__;
        setFingerDown(false);
    }

    void onAcquired(int32_t result, int32_t vendorCode) override {
        LOG(DEBUG) << __func__ << " result: " << result << " vendorCode: " << vendorCode;
        if (static_cast<AcquiredInfo>(result) == AcquiredInfo::GOOD) {
            setFingerDown(false);
        } else if (vendorCode == 21 || vendorCode == 23) {
            // vendorCode 21: waiting for auth; 23: waiting for enroll
            setFodStatus(FOD_STATUS_ON);
        }
    }

    void onAuthenticationSucceeded() override {
        LOG(DEBUG) << __func__;
        setFingerDown(false);
        setFodStatus(FOD_STATUS_OFF);
    }

    void onAuthenticationFailed() override {
        LOG(DEBUG) << __func__;
        setFingerDown(false);
    }

    void cancel() override {
        LOG(DEBUG) << __func__;
        setFingerDown(false);
        setFodStatus(FOD_STATUS_OFF);
    }

  private:
    fingerprint_device_t* mDevice = nullptr;
    android::base::unique_fd mTouchFd;
    android::base::unique_fd mFodUiReadyFd;
    android::base::unique_fd mCancelEventFd;
    std::mutex mNitMutex;
    std::atomic<bool> mNitEnabled{false};
    std::atomic<bool> mFingerDown{false};
    std::atomic<uint64_t> mPressSeq{0};

    void setFodStatus(int value) {
        if (!mTouchFd.ok()) {
            return;
        }
        int arg[VALUE_TYPE_SIZE] = {Touch_Fod_Enable, value};
        ioctl(mTouchFd.get(), TOUCH_IOC_SET_CUR_VALUE, &arg);
    }

    void setNitLocked(bool enable) {
        if (!mDevice) {
            return;
        }
        if (mNitEnabled.exchange(enable) == enable) {
            return;
        }
        mDevice->extCmd(mDevice, COMMAND_NIT, enable ? PARAM_NIT_FOD : PARAM_NIT_NONE);
    }

    void notifyWaiter() {
        if (!mCancelEventFd.ok()) {
            return;
        }
        const uint64_t one = 1;
        if (write(mCancelEventFd.get(), &one, sizeof(one)) < 0 && errno != EAGAIN) {
            LOG(WARNING) << "Failed to signal cancel eventfd: errno=" << errno;
        }
    }

    void waitForFodUiReady(uint64_t seq) {
        int fd = mFodUiReadyFd.get();
        android::base::unique_fd localFd;
        if (fd < 0) {
            localFd = android::base::unique_fd(open(FOD_UI_READY_PATH, O_RDONLY | O_CLOEXEC));
            fd = localFd.get();
            if (fd < 0) {
                LOG(WARNING) << "Failed to open " << FOD_UI_READY_PATH;
                return;
            }
        }

        const auto deadline = std::chrono::steady_clock::now() +
                              std::chrono::milliseconds(FOD_UI_READY_TIMEOUT_MS);
        while (mFingerDown.load() && mPressSeq.load() == seq) {
            // kernfs requires lseek(0)+read() before poll(POLLPRI|POLLERR) to arm the event
            // counter and handle the fast path where HBM is already active.
            if (readFodUiReady(fd)) {
                return;
            }
            const auto now = std::chrono::steady_clock::now();
            if (now >= deadline) {
                LOG(WARNING) << "Timed out waiting for fod_ui_ready after "
                             << FOD_UI_READY_TIMEOUT_MS << " ms";
                return;
            }
            const int remainingMs = static_cast<int>(
                    std::chrono::duration_cast<std::chrono::milliseconds>(deadline - now).count());
            struct pollfd pfds[2] = {
                    {.fd = fd, .events = POLLPRI | POLLERR, .revents = 0},
                    {.fd = mCancelEventFd.get(), .events = POLLIN, .revents = 0},
            };
            const nfds_t nfds = mCancelEventFd.ok() ? 2 : 1;
            const int ret = poll(pfds, nfds, remainingMs > 0 ? remainingMs : 1);
            if (ret < 0) {
                if (errno == EINTR) {
                    continue;
                }
                LOG(WARNING) << "poll(fod_ui_ready) failed: errno=" << errno;
                return;
            }
            if (nfds == 2 && (pfds[1].revents & POLLIN)) {
                uint64_t dummy = 0;
                while (read(mCancelEventFd.get(), &dummy, sizeof(dummy)) > 0) {
                }
            }
        }
    }

    void setFingerDown(bool pressed) {
        if (pressed) {
            uint64_t seq;
            {
                std::lock_guard<std::mutex> lock(mNitMutex);
                seq = ++mPressSeq;
                mFingerDown.store(true);
            }
            setFodStatus(FOD_STATUS_ON);
            // HBM is driven atomically by hwcomposer.mt6885 + mtk_drm_crtc via the SystemUI
            // "hbm_overlay" layer; wait for fod_ui_ready bit 0 before triggering Goodix capture.
            waitForFodUiReady(seq);
            std::lock_guard<std::mutex> lock(mNitMutex);
            if (mFingerDown.load() && mPressSeq.load() == seq) {
                setNitLocked(true);
            }
        } else {
            std::lock_guard<std::mutex> lock(mNitMutex);
            ++mPressSeq;
            mFingerDown.store(false);
            notifyWaiter();
            setNitLocked(false);
        }
    }
};

static UdfpsHandler* create() {
    return new XiaomiCezanneUdfpsHandler();
}

static void destroy(UdfpsHandler* handler) {
    delete handler;
}

extern "C" UdfpsHandlerFactory UDFPS_HANDLER_FACTORY = {
    .create = create,
    .destroy = destroy,
};
