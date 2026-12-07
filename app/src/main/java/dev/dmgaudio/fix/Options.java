package dev.dmgaudio.fix;

import android.content.Context;
import android.content.SharedPreferences;

/** The choices on the Settings page that are not the theme. Loaded once, before any screen is built. */
final class Options {
    private static final String FILE = "options";
    /** Blips for moving, sliders, apply and cancel. */
    static boolean sounds = true;
    /** Y, or a long press on the touch screen, explains a control. */
    static boolean hints = true;
    /** Left and right also cross between the page menu and the page. Off keeps the two apart. */
    static boolean freeNavigation;

    private Options() { }

    static void load(Context context) {
        SharedPreferences stored = context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
        sounds = stored.getBoolean("sounds", true);
        hints = stored.getBoolean("hints", true);
        freeNavigation = stored.getBoolean("free_navigation", false);
    }

    static void save(Context context) {
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE).edit().putBoolean("sounds", sounds)
                .putBoolean("hints", hints).putBoolean("free_navigation", freeNavigation).apply();
    }
}
