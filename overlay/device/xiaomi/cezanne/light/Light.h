/*
 * SPDX-FileCopyrightText: The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

#pragma once

#include <aidl/android/hardware/light/BnLights.h>
#include <mutex>
#include <string>
#include <vector>

namespace aidl::android::hardware::light {

enum led_type {
    BACKLIGHT,
    RED,
    GREEN,
    BLUE,
    WHITE,
};

class Lights : public BnLights {
  public:
    Lights();

    ndk::ScopedAStatus setLightState(int id, const HwLightState& state) override;
    ndk::ScopedAStatus getLights(std::vector<HwLight>* types) override;

  private:
    void setSpeakerLightLocked(const HwLightState& state);
    void handleSpeakerBatteryLocked();
    void handleBacklight(const HwLightState& state);

    bool setLedBreath(led_type led, uint32_t value);
    bool setLedBrightness(led_type led, uint32_t value);

    bool IsLit(uint32_t color);
    uint32_t RgbaToBrightness(uint32_t color);
    bool WriteToFile(const std::string& path, uint32_t content);

    std::mutex mLock;
    bool mWhiteLed = false;
    HwLightState mNotification{};
    HwLightState mBattery{};
};

}  // namespace aidl::android::hardware::light
