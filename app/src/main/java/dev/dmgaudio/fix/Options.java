package dev.dmgaudio.fix;

import android.content.Context;
import android.content.SharedPreferences;

/** The choices on the Settings page that are not the theme. Loaded once, before any screen is built. */
final class Options {
    private static final String FILE = "options";
    /** Blips for moving, sliders, apply and cancel. Off until the person switches them on. */
    static boolean sounds;
    /** Y, or a long press on the touch screen, explains a control. */
    static boolean hints = true;
    /** Left and right also cross between the page menu and the page (the default). Off keeps the two apart. */
    static boolean freeNavigation = true;

    private Options() { }

    static void load(Context context) {
        SharedPreferences stored = context.getSharedPreferences(FILE, Context.MODE_PRIVATE);
        sounds = stored.getBoolean("sounds", false);
        hints = stored.getBoolean("hints", true);
        freeNavigation = stored.getBoolean("free_navigation", true);
    }

    static void save(Context context) {
        context.getSharedPreferences(FILE, Context.MODE_PRIVATE).edit().putBoolean("sounds", sounds)
                .putBoolean("hints", hints).putBoolean("free_navigation", freeNavigation).apply();
    }
}
