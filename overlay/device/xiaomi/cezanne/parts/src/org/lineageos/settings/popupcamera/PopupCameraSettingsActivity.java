/*
 * SPDX-FileCopyrightText: The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

package org.lineageos.settings.popupcamera;

import android.os.Bundle;

import com.android.settingslib.collapsingtoolbar.CollapsingToolbarBaseActivity;

public class PopupCameraSettingsActivity extends CollapsingToolbarBaseActivity {
    private static final String TAG_POPUPCAMERA = "popupcamera";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        getSupportFragmentManager()
                .beginTransaction()
                .replace(com.android.settingslib.collapsingtoolbar.R.id.content_frame,
                        new PopupCameraSettingsFragment(), TAG_POPUPCAMERA)
                .commit();
    }
}
