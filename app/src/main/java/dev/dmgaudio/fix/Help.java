package dev.dmgaudio.fix;

import android.app.Activity;
import android.content.Context;
import android.content.ContextWrapper;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewParent;

import java.util.WeakHashMap;

/** What each control is for, shown when Y is pressed on it, or when it is held down on the touch screen. */
final class Help {
    /** The window that shows an explanation: the main activity. */
    interface Shower { void explain(String title, String text); }

    private static final WeakHashMap<View, String[]> TEXTS = new WeakHashMap<>();

    /** A long press opens the same explanation as Y, for touch users. Sliders never see one: they keep the touch. */
    private static final View.OnLongClickListener LONG_PRESS = view -> {
        // Held A on a gamepad keeps its old meaning: the control is pressed as usual.
        if (!Options.hints || !view.isInTouchMode()) return false;
        String[] found = find(view);
        Shower shower = shower(view.getContext());
        if (found == null || shower == null) return false;
        shower.explain(found[0], found[1]);
        return true;
    };

    private Help() { }

    static void set(View view, String title, String text) {
        if (view == null) return;
        TEXTS.put(view, new String[]{title, text});
        holdToExplain(view);
    }

    /** The view itself, and the controls inside a group whose explanation they share, open it on a long press. */
    private static void holdToExplain(View view) {
        if (view.isFocusable() || view.isClickable()) view.setOnLongClickListener(LONG_PRESS);
        if (!(view instanceof ViewGroup)) return;
        ViewGroup group = (ViewGroup) view;
        for (int index = 0; index < group.getChildCount(); index++) {
            View child = group.getChildAt(index);
            if (!TEXTS.containsKey(child) && child.isClickable()) child.setOnLongClickListener(LONG_PRESS);
        }
    }

    private static Shower shower(Context context) {
        while (context instanceof ContextWrapper) {
            if (context instanceof Shower) return (Shower) context;
            if (context instanceof Activity) return null;
            context = ((ContextWrapper) context).getBaseContext();
        }
        return null;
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
