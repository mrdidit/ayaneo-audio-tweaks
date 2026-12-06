package dev.dmgaudio.fix;

import android.graphics.Rect;
import android.view.KeyEvent;
import android.view.View;
import android.view.Window;
import android.widget.HorizontalScrollView;
import android.widget.ScrollView;

/**
 * Gamepad rules shared by the main window and every dialog.
 *
 * The D-pad moves one step and never jumps: left and right stay in the row they
 * started in, and the page menu and the page are separate areas unless free
 * navigation is switched on. Y explains the control in focus. Sounds follow what
 * actually happened: a blip for a move, a thud when there is nothing that way.
 */
final class Pad {
    interface Host {
        /** Whether the view belongs to the page menu. Windows without a menu answer false. */
        boolean inMenu(View view);
        /** The menu entry of the page on screen, or null in a window without a menu. */
        View menuEntry();
        void explain(String title, String text);
    }

    private Pad() { }

    static boolean isHeld(View view) {
        return (view instanceof HoldSlider && ((HoldSlider) view).isHeld())
                || (view instanceof BandSlider && ((BandSlider) view).isHeld());
    }

    /** True when the event has been dealt with and must not be dispatched again. */
    static boolean dispatch(Window window, KeyEvent event, Host host) {
        int code = event.getKeyCode();
        if (code == KeyEvent.KEYCODE_BUTTON_Y) {
            if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0 && Options.hints) {
                String[] found = Help.find(window.getCurrentFocus());
                if (found != null) host.explain(found[0], found[1]);
                else Sfx.play(Sfx.BUMP);
            }
            return true;
        }
        int direction = code == KeyEvent.KEYCODE_DPAD_UP ? View.FOCUS_UP : code == KeyEvent.KEYCODE_DPAD_DOWN ? View.FOCUS_DOWN
                : code == KeyEvent.KEYCODE_DPAD_LEFT ? View.FOCUS_LEFT : code == KeyEvent.KEYCODE_DPAD_RIGHT ? View.FOCUS_RIGHT : 0;
        if (direction == 0 || event.getAction() != KeyEvent.ACTION_DOWN) return false;
        boolean first = event.getRepeatCount() == 0;
        View before = window.getCurrentFocus();
        // The view in focus and the lists around it come first: a held slider changes, a list scrolls or steps on.
        boolean handled = window.superDispatchKeyEvent(event);
        View after = window.getCurrentFocus();
        if (after != before) {
            if (before == null || after == null || allowed(before, after, direction, host)) {
                // A list picks the nearest control, which may be off to one side.
                View straight = sideways(direction) || shareSpan(before, after, false) ? null
                        : inColumn(window, before, direction, host);
                if (straight != null && straight != after) straight.requestFocus(direction);
                Sfx.play(Sfx.MOVE);
            } else {
                before.requestFocus();
                if (first) Sfx.play(Sfx.BUMP);
            }
            return true;
        }
        if (handled) return true;
        // Nothing took the key, so this is a step to the next control. Android would take that step after
        // this method returns; it is taken here instead, so that the rules above decide where it may go.
        if (before == null) {
            if (window.getDecorView().restoreDefaultFocus()) Sfx.play(Sfx.MOVE);
            return true;
        }
        View next = before.focusSearch(direction);
        if (!sideways(direction) && (next == null || next == before || !shareSpan(before, next, false))) {
            // Up and down go to the control straight above or below when there is one in view.
            View straight = inColumn(window, before, direction, host);
            if (straight != null) next = straight;
        }
        if (next != null && next != before && !allowed(before, next, direction, host)) next = null;
        // From the page, the way into the menu always lands on the page's own entry.
        if (next != null && host.inMenu(next) && !host.inMenu(before) && host.menuEntry() != null) next = host.menuEntry();
        if (next != null && next != before && next.requestFocus(direction)) Sfx.play(Sfx.MOVE);
        else if (first) Sfx.play(Sfx.BUMP);
        return true;
    }

    private static boolean sideways(int direction) {
        return direction == View.FOCUS_LEFT || direction == View.FOCUS_RIGHT;
    }

    /** Whether one D-pad step may take focus from one view to another. */
    private static boolean allowed(View from, View to, int direction, Host host) {
        boolean fromMenu = host.inMenu(from);
        if (fromMenu != host.inMenu(to)) return Options.freeNavigation && sideways(direction);
        return fromMenu || !sideways(direction) || shareSpan(from, to, true);
    }

    private static Rect onScreen(View view) {
        int[] at = new int[2];
        view.getLocationOnScreen(at);
        return new Rect(at[0], at[1], at[0] + view.getWidth(), at[1] + view.getHeight());
    }

    /** Whether two views share any height on screen, as neighbours in one row do, or any width, as in one column. */
    private static boolean shareSpan(View first, View second, boolean row) {
        Rect a = onScreen(first), b = onScreen(second);
        return row ? a.top < b.bottom && b.top < a.bottom : a.left < b.right && b.left < a.right;
    }

    /** The nearest control in view that lies straight above or below, in the same area; null when there is none. */
    private static View inColumn(Window window, View from, int direction, Host host) {
        Rect a = onScreen(from);
        Rect shown = new Rect();
        View best = null;
        int nearest = Integer.MAX_VALUE;
        for (View candidate : window.getDecorView().getFocusables(direction)) {
            if (candidate == from || candidate instanceof ScrollView || candidate instanceof HorizontalScrollView
                    || host.inMenu(candidate) != host.inMenu(from) || !candidate.getGlobalVisibleRect(shown)) continue;
            Rect b = onScreen(candidate);
            if (a.left >= b.right || b.left >= a.right) continue;
            int distance = direction == View.FOCUS_UP ? a.top - b.bottom : b.top - a.bottom;
            // A few pixels of overlap are allowed for: boxes with a shadow edge touch their neighbours.
            if (distance < -8 || distance >= nearest) continue;
            nearest = distance;
            best = candidate;
        }
        return best;
    }
}
