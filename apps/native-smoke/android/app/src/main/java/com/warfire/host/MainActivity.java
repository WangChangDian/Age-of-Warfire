package com.warfire.host;

import android.app.Activity;
import android.os.Bundle;
import android.view.WindowManager;

import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;
import androidx.fragment.app.FragmentActivity;

import org.godotengine.godot.Godot;
import org.godotengine.godot.GodotFragment;
import org.godotengine.godot.GodotHost;

import uts.sdk.modules.godotRuntime.WarfireRuntimeBridge;

/**
 * Minimal host activity used to validate the embedded Godot Android runtime.
 *
 * <p>Only one Godot engine instance is supported per Android process. The activity locks to
 * sensor landscape and handles configuration changes to avoid recreating the engine.</p>
 */
public class MainActivity extends FragmentActivity implements GodotHost {
    private GodotFragment godotFragment;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        WarfireRuntimeBridge.initialize(getApplicationContext());
        String launchMode = getIntent().getStringExtra("warfire_mode");
        String launchConfig = getIntent().getStringExtra("warfire_match_config");
        String launchTicket = getIntent().getStringExtra("warfire_ticket");
        if (launchMode != null && launchConfig != null && launchTicket != null) {
            String code = WarfireRuntimeBridge.validateLaunch(launchMode, launchConfig, launchTicket);
            if ("OK".equals(code)) {
                WarfireRuntimeBridge.beginLaunch(launchMode);
            }
        }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        enterFullscreen();
        setContentView(R.layout.activity_main);

        Object existing = getSupportFragmentManager()
            .findFragmentById(R.id.godot_fragment_container);
        if (existing instanceof GodotFragment) {
            godotFragment = (GodotFragment) existing;
        } else {
            godotFragment = new GodotFragment();
            getSupportFragmentManager()
                .beginTransaction()
                .replace(R.id.godot_fragment_container, godotFragment)
                .commitNowAllowingStateLoss();
        }
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            enterFullscreen();
        }
    }

    private void enterFullscreen() {
        WindowCompat.setDecorFitsSystemWindows(getWindow(), false);
        WindowInsetsControllerCompat controller = WindowCompat.getInsetsController(
            getWindow(),
            getWindow().getDecorView()
        );
        controller.hide(WindowInsetsCompat.Type.systemBars());
        controller.setSystemBarsBehavior(
            WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        );
    }

    @Override
    public Activity getActivity() {
        return this;
    }

    @Override
    public Godot getGodot() {
        return godotFragment != null ? godotFragment.getGodot() : null;
    }
}
