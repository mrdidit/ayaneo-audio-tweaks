package dev.dmgaudio.fix;

import android.view.View;
import android.view.ViewParent;

import java.util.WeakHashMap;

/** What each control is for, shown when Y is pressed on it. */
final class Help {
    private static final WeakHashMap<View, String[]> TEXTS = new WeakHashMap<>();

    private Help() { }

    static void set(View view, String title, String text) {
        if (view != null) TEXTS.put(view, new String[]{title, text});
    }

    /** The explanation of this control, or of the nearest group around it; null when there is none. */
    static String[] find(View view) {
        while (view != null) {
            String[] found = TEXTS.get(view);
            if (found != null) return found;
            ViewParent parent = view.getParent();
            view = parent instanceof View ? (View) parent : null;
        }
        return null;
    }
}
