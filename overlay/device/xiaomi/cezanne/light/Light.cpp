/*
 * SPDX-FileCopyrightText: The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "Light.h"

#include <android-base/file.h>
#include <android-base/logging.h>
#include <android-base/parseint.h>
#include <android-base/strings.h>
#include <unistd.h>

using ::android::base::ParseInt;
using ::android::base::ReadFileToString;
using ::android::base::Trim;
using ::android::base::WriteStringToFile;

namespace aidl::android::hardware::light {

#define LED_PATH(led) "/sys/class/leds/" led "/"
#define LED_BRIGHTNESS 255

static const std::string led_paths[] = {
    [BACKLIGHT] = LED_PATH("lcd-backlight"),
    [RED] = LED_PATH("red"),
    [GREEN] = LED_PATH("green"),
    [BLUE] = LED_PATH("blue"),
    [WHITE] = LED_PATH("white"),
};

#define AutoHwLight(light) {.id = static_cast<int>(light), .type = light, .ordinal = 0}

static const std::vector<HwLight> kAvailableLights = {
    AutoHwLight(LightType::BACKLIGHT),
    AutoHwLight(LightType::BATTERY),
    AutoHwLight(LightType::NOTIFICATIONS),
};

Lights::Lights() {
    mWhiteLed = !access((led_paths[WHITE] + "brightness").c_str(), W_OK);
}

ndk::ScopedAStatus Lights::setLightState(int id, const HwLightState& state) {
    std::lock_guard<std::mutex> lock(mLock);
    switch (id) {
        case static_cast<int>(LightType::BACKLIGHT):
            handleBacklight(state);
            break;
        case static_cast<int>(LightType::BATTERY):
            mBattery = state;
            handleSpeakerBatteryLocked();
            break;
        case static_cast<int>(LightType::NOTIFICATIONS):
            mNotification = state;
            handleSpeakerBatteryLocked();
            break;
        default:
            return ndk::ScopedAStatus::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
    }

    return ndk::ScopedAStatus::ok();
}

ndk::ScopedAStatus Lights::getLights(std::vector<HwLight>* lights) {
    *lights = kAvailableLights;
    return ndk::ScopedAStatus::ok();
}

void Lights::handleBacklight(const HwLightState& state) {
    std::string value;
    int maxBrightness = LED_BRIGHTNESS;
    if (ReadFileToString(led_paths[BACKLIGHT] + "max_brightness", &value)) {
        int parsed = 0;
        if (ParseInt(Trim(value), &parsed) && parsed > 0) {
            maxBrightness = parsed;
        }
    }
    uint32_t sentBrightness = RgbaToBrightness(state.color);
    uint32_t brightness = sentBrightness * maxBrightness / LED_BRIGHTNESS;
    WriteToFile(led_paths[BACKLIGHT] + "brightness", brightness);
}

void Lights::setSpeakerLightLocked(const HwLightState& state) {
    uint32_t alpha = (state.color >> 24) & 0xFF;
    uint32_t red = (state.color >> 16) & 0xFF;
    uint32_t green = (state.color >> 8) & 0xFF;
    uint32_t blue = state.color & 0xFF;

    if (alpha != 0xFF) {
        red = (red * alpha) / 0xFF;
        green = (green * alpha) / 0xFF;
        blue = (blue * alpha) / 0xFF;
    }

    uint32_t blink = (state.flashOnMs != 0 && state.flashOffMs != 0) ? 1 : 0;
    bool rc = true;

    switch (state.flashMode) {
        case FlashMode::HARDWARE:
        case FlashMode::TIMED:
            if (mWhiteLed) {
                rc = setLedBreath(WHITE, blink);
            } else {
                if (red) rc = setLedBreath(RED, blink);
                if (green) rc &= setLedBreath(GREEN, blink);
                if (blue) rc &= setLedBreath(BLUE, blink);
            }
            if (rc) break;
            [[fallthrough]];
        case FlashMode::NONE:
        default:
            if (mWhiteLed) {
                setLedBrightness(WHITE, RgbaToBrightness(state.color));
            } else {
                setLedBrightness(RED, red);
                setLedBrightness(GREEN, green);
                setLedBrightness(BLUE, blue);
            }
            break;
    }
}

void Lights::handleSpeakerBatteryLocked() {
    if (IsLit(mBattery.color)) {
        setSpeakerLightLocked(mBattery);
    } else {
        setSpeakerLightLocked(mNotification);
    }
}

bool Lights::setLedBreath(led_type led, uint32_t value) {
    return WriteToFile(led_paths[led] + "blink", value);
}

bool Lights::setLedBrightness(led_type led, uint32_t value) {
    return WriteToFile(led_paths[led] + "brightness", value);
}

bool Lights::IsLit(uint32_t color) {
    return (color & 0x00ffffff) != 0;
}

uint32_t Lights::RgbaToBrightness(uint32_t color) {
    uint32_t alpha = (color >> 24) & 0xFF;
    uint32_t red = (color >> 16) & 0xFF;
    uint32_t green = (color >> 8) & 0xFF;
    uint32_t blue = color & 0xFF;

    if (alpha != 0xFF) {
        red = red * alpha / 0xFF;
        green = green * alpha / 0xFF;
        blue = blue * alpha / 0xFF;
    }

    return (77 * red + 150 * green + 29 * blue) >> 8;
}

bool Lights::WriteToFile(const std::string& path, uint32_t content) {
    return WriteStringToFile(std::to_string(content), path);
}

}  // namespace aidl::android::hardware::light
