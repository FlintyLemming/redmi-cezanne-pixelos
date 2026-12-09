/*
 * SPDX-FileCopyrightText: The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

package org.lineageos.settings.popupcamera;

import android.os.Bundle;

import androidx.appcompat.app.AlertDialog;
import androidx.preference.Preference;
import androidx.preference.Preference.OnPreferenceClickListener;

import com.android.settingslib.widget.SettingsBasePreferenceFragment;

import org.lineageos.settings.R;

public class PopupCameraSettingsFragment extends SettingsBasePreferenceFragment
        implements OnPreferenceClickListener {

    private static final String MOTOR_CALIBRATION_KEY = "motor_calibration";

    private final PopupCameraService mPopupCameraService = new PopupCameraService();

    @Override
    public void onCreatePreferences(Bundle savedInstanceState, String rootKey) {
        setPreferencesFromResource(R.xml.popup_settings, rootKey);

        Preference calibrationPreference = findPreference(MOTOR_CALIBRATION_KEY);
        if (calibrationPreference != null) {
            calibrationPreference.setOnPreferenceClickListener(this);
        }
    }

    @Override
    public boolean onPreferenceClick(Preference preference) {
        if (MOTOR_CALIBRATION_KEY.equals(preference.getKey())) {
            showCalibrationWarningDialog();
            return true;
        }
        return false;
    }

    private void showCalibrationWarningDialog() {
        AlertDialog alertDialog = new AlertDialog.Builder(requireActivity())
                .setTitle(R.string.popup_calibration_warning_title)
                .setMessage(R.string.popup_calibration_warning_text)
                .setPositiveButton(R.string.popup_camera_calibrate_now,
                        (dialog, which) -> {
                            mPopupCameraService.calibrateMotor();
                            dialog.cancel();
                        })
                .setNegativeButton(android.R.string.cancel, (dialog, which) -> dialog.cancel())
                .create();
        alertDialog.show();
    }
}
