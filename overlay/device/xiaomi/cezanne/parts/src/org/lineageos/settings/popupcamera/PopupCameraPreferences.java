/*
 * SPDX-FileCopyrightText: The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

package org.lineageos.settings.popupcamera;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.preference.PreferenceManager;

public class PopupCameraPreferences {

    private static final String LED_EFFECT_KEY = "popup_led_effect";
    private static final boolean LED_EFFECT_DEFAULT_VALUE = true;
    private static final String LED_COLOR_KEY = "popup_led_color";
    private static final String LED_COLOR_DEFAULT_VALUE = "7";
    private static final String SOUND_EFFECT_KEY = "popup_sound_effect";
    private static final String SOUND_EFFECT_DEFAULT_VALUE = "0";

    private final SharedPreferences mSharedPrefs;

    public PopupCameraPreferences(Context context) {
        mSharedPrefs = PreferenceManager.getDefaultSharedPreferences(context);
    }

    public String getSoundEffect() {
        return mSharedPrefs.getString(SOUND_EFFECT_KEY, SOUND_EFFECT_DEFAULT_VALUE);
    }

    public boolean isLedAllowed() {
        return mSharedPrefs.getBoolean(LED_EFFECT_KEY, LED_EFFECT_DEFAULT_VALUE);
    }

    public String getLEDColor() {
        return mSharedPrefs.getString(LED_COLOR_KEY, LED_COLOR_DEFAULT_VALUE);
    }
}
