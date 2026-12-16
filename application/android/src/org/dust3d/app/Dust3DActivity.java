// Dust3D Android activity.
// Extends Qt's QtActivity to keep the 3D workspace full-screen and awake while modeling.
package org.dust3d.app;

import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;

import org.qtproject.qt.android.bindings.QtActivity;

public class Dust3DActivity extends QtActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        // Mark the dark AppTheme as the custom theme so QtActivityBase does not replace it.
        setTheme(R.style.AppTheme);
        super.onCreate(savedInstanceState);

        // Mesh generation, UV unwrapping, and export can run for minutes; never dim mid-task.
        Window window = getWindow();
        if (window != null) {
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
        applyImmersiveMode();
        // Qt installs its content view during startup; apply again once the decor view exists.
        if (window != null) {
            window.getDecorView().post(this::applyImmersiveMode);
        }
    }

    @Override
    public void onResume() {
        super.onResume();
        applyImmersiveMode();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            applyImmersiveMode();
        }
    }

    /**
     * Sticky immersive mode: hide the status and navigation bars so the 3D viewports
     * use the full display. A swipe from the screen edge reveals the system bars briefly.
     */
    private void applyImmersiveMode() {
        Window window = getWindow();
        if (window == null) {
            return;
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            WindowInsetsController controller = window.getInsetsController();
            if (controller != null) {
                controller.setSystemBarsBehavior(
                        WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                controller.hide(WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars());
            }
        } else {
            View decorView = window.getDecorView();
            decorView.setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                            | View.SYSTEM_UI_FLAG_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }
}
