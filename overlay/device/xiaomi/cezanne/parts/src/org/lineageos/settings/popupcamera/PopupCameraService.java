/*
 * SPDX-FileCopyrightText: The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

package org.lineageos.settings.popupcamera;

import android.annotation.NonNull;
import android.app.AlertDialog;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.res.Resources;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.hardware.camera2.CameraManager;
import android.media.AudioAttributes;
import android.media.SoundPool;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.RemoteException;
import android.os.SystemClock;
import android.os.UserHandle;
import android.util.Log;
import android.view.WindowManager;

import org.lineageos.settings.R;
import org.lineageos.settings.utils.FileUtils;

import vendor.xiaomi.hardware.motor.V1_0.IMotor;
import vendor.xiaomi.hardware.motor.V1_0.IMotorCallback;
import vendor.xiaomi.hardware.motor.V1_0.MotorEvent;

import java.util.NoSuchElementException;

public class PopupCameraService extends Service implements Handler.Callback {

    private static final String TAG = "PopupCameraService";
    private static final boolean DEBUG = false;

    private int[] mSounds;
    private boolean mMotorBusy = false;
    private boolean mMotorPoppedUp = false;
    private long mClosedEvent;
    private long mOpenEvent;

    private final Handler mHandler = new Handler(Looper.getMainLooper(), this);
    private IMotor mMotor = null;
    private IMotorCallback mMotorStatusCallback;
    private boolean mMotorCalibrating = false;
    private boolean mErrorDialogShowing;
    private final Object mLock = new Object();
    private PopupCameraPreferences mPopupCameraPreferences;
    private SensorManager mSensorManager;
    private Sensor mFreeFallSensor;
    private SoundPool mSoundPool;

    private final CameraManager.AvailabilityCallback mAvailabilityCallback =
            new CameraManager.AvailabilityCallback() {
                @Override
                public void onCameraClosed(@NonNull String cameraId) {
                    super.onCameraClosed(cameraId);
                    if (cameraId.equals(Constants.FRONT_CAMERA_ID)) {
                        Log.i(TAG, "onCameraClosed: id=" + cameraId);
                        mClosedEvent = SystemClock.elapsedRealtime();
                        if (SystemClock.elapsedRealtime() - mOpenEvent
                                        < Constants.CAMERA_EVENT_DELAY_TIME
                                && mHandler.hasMessages(Constants.MSG_CAMERA_OPEN)) {
                            mHandler.removeMessages(Constants.MSG_CAMERA_OPEN);
                        }
                        mHandler.removeMessages(Constants.MSG_CAMERA_CLOSED);
                        mHandler.sendEmptyMessageDelayed(
                                Constants.MSG_CAMERA_CLOSED, Constants.CAMERA_EVENT_DELAY_TIME);
                    }
                }

                @Override
                public void onCameraOpened(@NonNull String cameraId, @NonNull String packageId) {
                    super.onCameraOpened(cameraId, packageId);
                    if (cameraId.equals(Constants.FRONT_CAMERA_ID)) {
                        Log.i(TAG, "onCameraOpened: id=" + cameraId + ", pkg=" + packageId);
                        mOpenEvent = SystemClock.elapsedRealtime();
                        if (SystemClock.elapsedRealtime() - mClosedEvent
                                        < Constants.CAMERA_EVENT_DELAY_TIME
                                && mHandler.hasMessages(Constants.MSG_CAMERA_CLOSED)) {
                            mHandler.removeMessages(Constants.MSG_CAMERA_CLOSED);
                        }
                        mHandler.removeMessages(Constants.MSG_CAMERA_OPEN);
                        mHandler.sendEmptyMessageDelayed(
                                Constants.MSG_CAMERA_OPEN, Constants.CAMERA_EVENT_DELAY_TIME);
                    }
                }
            };

    private final BroadcastReceiver mShutdownReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (Intent.ACTION_SHUTDOWN.equals(intent.getAction())) {
                Log.i(TAG, "Shutdown received, retracting popup camera if extended");
                updateMotor(Constants.CLOSE_CAMERA_STATE);
            }
        }
    };

    private final SensorEventListener mFreeFallListener = new SensorEventListener() {
        @Override
        public void onSensorChanged(SensorEvent event) {
            if (event.values[0] == 2.0f) {
                try {
                    if (mMotor != null) {
                        mMotor.takebackMotorShortly();
                    }
                    if (mSensorManager != null && mFreeFallSensor != null) {
                        mSensorManager.unregisterListener(mFreeFallListener, mFreeFallSensor);
                    }
                } catch (RemoteException e) {
                    Log.e(TAG, "Failed to take back motor on free-fall", e);
                }
                goBackHome();
            }
        }

        @Override
        public void onAccuracyChanged(Sensor sensor, int accuracy) {}
    };

    @Override
    public void onCreate() {
        CameraManager cameraManager = getSystemService(CameraManager.class);
        if (cameraManager != null) {
            cameraManager.registerAvailabilityCallback(mAvailabilityCallback, null);
        }
        mSensorManager = getSystemService(SensorManager.class);
        if (mSensorManager != null) {
            mFreeFallSensor = mSensorManager.getDefaultSensor(Constants.FREE_FALL_SENSOR_ID);
        }
        try {
            mPopupCameraPreferences = new PopupCameraPreferences(this);
        } catch (IllegalStateException e) {
            Log.w(TAG, "Preferences unavailable before unlock", e);
        }

        mSoundPool = new SoundPool.Builder()
                .setMaxStreams(1)
                .setAudioAttributes(
                        new AudioAttributes.Builder()
                                .setUsage(AudioAttributes.USAGE_ASSISTANCE_SONIFICATION)
                                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                                .setFlags(AudioAttributes.FLAG_AUDIBILITY_ENFORCED)
                                .build())
                .build();
        String[] soundNames = getResources().getStringArray(R.array.popupcamera_effects_names);
        mSounds = new int[soundNames.length];
        for (int i = 0; i < soundNames.length; i++) {
            mSounds[i] = mSoundPool.load(Constants.POPUP_SOUND_PATH + soundNames[i], 1);
        }

        registerReceiver(mShutdownReceiver, new IntentFilter(Intent.ACTION_SHUTDOWN),
                Context.RECEIVER_NOT_EXPORTED);

        connectMotorHal(true);
    }

    private boolean connectMotorHal(boolean retractIfExtended) {
        try {
            mMotor = IMotor.getService();
            if (mMotor == null) {
                Log.e(TAG, "Motor HAL service returned null");
                return false;
            }
            int status = mMotor.getMotorStatus();
            Log.i(TAG, "Connected to motor HAL, status=" + status);
            if (retractIfExtended
                    && (status == Constants.MOTOR_STATUS_POPUP_OK
                            || status == Constants.MOTOR_STATUS_PRESSED
                            || status == Constants.MOTOR_STATUS_TAKEBACK_JAMMED)) {
                mMotor.takebackMotor(1);
                mMotorPoppedUp = false;
                Thread.sleep(1200);
            } else if (status == Constants.MOTOR_STATUS_POPUP_OK) {
                mMotorPoppedUp = true;
            }
            mMotorStatusCallback = new MotorStatusCallback();
            mMotor.setMotorCallback(mMotorStatusCallback);
            return true;
        } catch (InterruptedException | RemoteException | NoSuchElementException e) {
            Log.e(TAG, "Failed to connect to motor HAL", e);
            mMotor = null;
            return false;
        }
    }

    private final class MotorStatusCallback extends IMotorCallback.Stub {
        @Override
        public void onNotify(MotorEvent event) {
            int status = event.vaalue;
            int cookie = event.cookie;
            Log.i(TAG, "onNotify: cookie=" + cookie + ", status=" + status);
            synchronized (mLock) {
                if (status == Constants.MOTOR_STATUS_CALIB_OK
                        || status == Constants.MOTOR_STATUS_CALIB_ERROR) {
                    mMotorCalibrating = false;
                    showCalibrationResult(status);
                } else if (status == Constants.MOTOR_STATUS_PRESSED) {
                    updateMotor(Constants.CLOSE_CAMERA_STATE);
                    goBackHome();
                } else if (status == Constants.MOTOR_STATUS_POPUP_JAMMED
                        || status == Constants.MOTOR_STATUS_TAKEBACK_JAMMED) {
                    showErrorDialog();
                }
            }
        }
    }

    protected void calibrateMotor() {
        synchronized (mLock) {
            if (mMotorCalibrating) {
                return;
            }
            if (mMotor == null && !connectMotorHal(false)) {
                return;
            }
            try {
                mMotorCalibrating = true;
                mMotor.calibration();
            } catch (RemoteException e) {
                Log.e(TAG, "Failed to trigger motor calibration", e);
                mMotorCalibrating = false;
            }
            mHandler.postDelayed(() -> mMotorCalibrating = false, 7000);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (DEBUG) Log.d(TAG, "Starting service");
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        if (DEBUG) Log.d(TAG, "Destroying service");
        try {
            unregisterReceiver(mShutdownReceiver);
        } catch (IllegalArgumentException e) {
            // Receiver was not registered.
        }
        if (mSoundPool != null) {
            mSoundPool.release();
            mSoundPool = null;
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void updateMotor(String cameraState) {
        if (mMotor == null && !connectMotorHal(false)) {
            return;
        }
        final Runnable r = () -> {
            mMotorBusy = true;
            try {
                if (mMotor == null && !connectMotorHal(false)) {
                    mMotorBusy = false;
                    return;
                }
                int status = mMotor.getMotorStatus();
                Log.i(TAG, "updateMotor: status=" + status + ", cameraState=" + cameraState
                        + ", poppedUp=" + mMotorPoppedUp);
                boolean isMotorError = status == Constants.MOTOR_STATUS_POPUP_JAMMED
                        || status == Constants.MOTOR_STATUS_TAKEBACK_JAMMED
                        || status == Constants.MOTOR_STATUS_CALIB_ERROR
                        || status == Constants.MOTOR_STATUS_REQUEST_CALIB;
                boolean shouldRetract = status == Constants.MOTOR_STATUS_POPUP_OK
                        || status == Constants.MOTOR_STATUS_PRESSED
                        || (mMotorPoppedUp && !isMotorError
                                && status != Constants.MOTOR_STATUS_TAKEBACK_OK);
                if (cameraState.equals(Constants.OPEN_CAMERA_STATE)
                        && (status == Constants.MOTOR_STATUS_TAKEBACK_OK
                                || status == Constants.MOTOR_STATUS_CALIB_OK)) {
                    lightUp();
                    playSoundEffect(Constants.OPEN_CAMERA_STATE);
                    mMotor.popupMotor(1);
                    mMotorPoppedUp = true;
                    if (mSensorManager != null && mFreeFallSensor != null) {
                        mSensorManager.registerListener(mFreeFallListener, mFreeFallSensor,
                                SensorManager.SENSOR_DELAY_NORMAL);
                    }
                } else if (cameraState.equals(Constants.CLOSE_CAMERA_STATE) && shouldRetract) {
                    lightUp();
                    playSoundEffect(Constants.CLOSE_CAMERA_STATE);
                    mMotor.takebackMotor(1);
                    mMotorPoppedUp = false;
                    if (mSensorManager != null && mFreeFallSensor != null) {
                        mSensorManager.unregisterListener(mFreeFallListener, mFreeFallSensor);
                    }
                } else {
                    mMotorBusy = false;
                    if (status == Constants.MOTOR_STATUS_TAKEBACK_OK) {
                        mMotorPoppedUp = false;
                    }
                    if (isMotorError) {
                        Log.w(TAG, "updateMotor: motor error status=" + status
                                + " for state=" + cameraState);
                        showErrorDialog();
                    } else {
                        Log.w(TAG, "updateMotor: ignoring status=" + status
                                + " for state=" + cameraState);
                    }
                    return;
                }
            } catch (RemoteException e) {
                Log.e(TAG, "Failed to update motor state", e);
                mMotor = null;
            }
            mHandler.postDelayed(() -> mMotorBusy = false, 1200);
        };

        if (mMotorBusy) {
            mHandler.postDelayed(new Runnable() {
                @Override
                public void run() {
                    if (mMotorBusy) {
                        mHandler.postDelayed(this, 100);
                    } else {
                        mHandler.post(r);
                    }
                }
            }, 100);
        } else {
            mHandler.post(r);
        }
    }

    private void lightUp() {
        if (mPopupCameraPreferences == null) {
            try {
                mPopupCameraPreferences = new PopupCameraPreferences(this);
            } catch (IllegalStateException e) {
                return;
            }
        }
        if (mPopupCameraPreferences.isLedAllowed()) {
            int ledColor = Integer.parseInt(mPopupCameraPreferences.getLEDColor());
            if ((ledColor & 4) != 0) {
                FileUtils.writeLine(Constants.RED_LED_PATH, "1");
                FileUtils.writeLine(Constants.RED_RIGHT_LED_PATH, "1");
            }
            if ((ledColor & 2) != 0) {
                FileUtils.writeLine(Constants.GREEN_LED_PATH, "1");
                FileUtils.writeLine(Constants.GREEN_RIGHT_LED_PATH, "1");
            }
            if ((ledColor & 1) != 0) {
                FileUtils.writeLine(Constants.BLUE_LED_PATH, "1");
                FileUtils.writeLine(Constants.BLUE_RIGHT_LED_PATH, "1");
            }

            mHandler.postDelayed(() -> {
                FileUtils.writeLine(Constants.RED_LED_PATH, "0");
                FileUtils.writeLine(Constants.GREEN_LED_PATH, "0");
                FileUtils.writeLine(Constants.BLUE_LED_PATH, "0");
                FileUtils.writeLine(Constants.RED_RIGHT_LED_PATH, "0");
                FileUtils.writeLine(Constants.GREEN_RIGHT_LED_PATH, "0");
                FileUtils.writeLine(Constants.BLUE_RIGHT_LED_PATH, "0");
            }, 2300);
        }
    }

    private void showCalibrationResult(int status) {
        if (mErrorDialogShowing) {
            return;
        }
        mErrorDialogShowing = true;
        mHandler.post(() -> {
            Resources res = getResources();
            int dialogMessageResId = mMotorCalibrating
                    ? R.string.popup_camera_calibrate_running
                    : (status == Constants.MOTOR_STATUS_CALIB_OK
                            ? R.string.popup_camera_calibrate_success
                            : R.string.popup_camera_calibrate_failed);
            AlertDialog alertDialog = new AlertDialog.Builder(this, R.style.SystemAlertDialogTheme)
                    .setMessage(res.getString(dialogMessageResId))
                    .setPositiveButton(android.R.string.ok, null)
                    .create();
            if (alertDialog.getWindow() != null) {
                alertDialog.getWindow().setType(WindowManager.LayoutParams.TYPE_KEYGUARD_DIALOG);
            }
            alertDialog.setCancelable(false);
            alertDialog.setCanceledOnTouchOutside(false);
            alertDialog.setOnDismissListener(d -> mErrorDialogShowing = false);
            alertDialog.show();
        });
    }

    private void showErrorDialog() {
        if (mErrorDialogShowing) {
            return;
        }
        mErrorDialogShowing = true;
        goBackHome();
        mHandler.post(() -> {
            Resources res = getResources();
            AlertDialog alertDialog = new AlertDialog.Builder(this, R.style.SystemAlertDialogTheme)
                    .setTitle(res.getString(R.string.popup_camera_tip))
                    .setMessage(res.getString(R.string.popup_camera_popup_failed_calibrate))
                    .setPositiveButton(res.getString(R.string.popup_camera_calibrate_now),
                            (dialog, which) -> calibrateMotor())
                    .setNegativeButton(res.getString(android.R.string.cancel), null)
                    .create();
            if (alertDialog.getWindow() != null) {
                alertDialog.getWindow().setType(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY);
            }
            alertDialog.setCanceledOnTouchOutside(false);
            alertDialog.setOnDismissListener(d -> mErrorDialogShowing = false);
            alertDialog.show();
        });
    }

    private void playSoundEffect(String state) {
        if (mPopupCameraPreferences == null || mSoundPool == null) {
            return;
        }
        int soundEffect = Integer.parseInt(mPopupCameraPreferences.getSoundEffect());
        if (soundEffect != -1) {
            if (state.equals(Constants.CLOSE_CAMERA_STATE)) {
                soundEffect++;
            }
            if (soundEffect >= 0 && soundEffect < mSounds.length) {
                mSoundPool.play(mSounds[soundEffect], 1.0f, 1.0f, 0, 0, 1.0f);
            }
        }
    }

    public void goBackHome() {
        Intent homeIntent = new Intent(Intent.ACTION_MAIN);
        homeIntent.addCategory(Intent.CATEGORY_HOME);
        homeIntent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivityAsUser(homeIntent, null, UserHandle.CURRENT);
    }

    @Override
    public boolean handleMessage(Message msg) {
        switch (msg.what) {
            case Constants.MSG_CAMERA_CLOSED:
                updateMotor(Constants.CLOSE_CAMERA_STATE);
                break;
            case Constants.MSG_CAMERA_OPEN:
                updateMotor(Constants.OPEN_CAMERA_STATE);
                break;
        }
        return true;
    }
}
