package dev.dmgaudio.fix;

import android.content.Context;
import android.graphics.Rect;
import android.view.KeyEvent;
import android.widget.SeekBar;

/**
 * A horizontal slider for use with a gamepad as well as touch.
 *
 * A plain SeekBar takes left and right as soon as it has focus, so focus can
 * never pass across it to the control on its other side. Here the D-pad moves
 * focus until the slider is picked up: press A (or Enter) to hold it, then left
 * and right change the value, and A or B lets go. Touch is unchanged.
 */
final class HoldSlider extends SeekBar {
    private boolean held;

    HoldSlider(Context context) { super(context); }

    boolean isHeld() { return held; }

    private void setHeld(boolean value) {
        if (held == value) return;
        held = value;
        Sfx.play(value ? Sfx.GRAB : Sfx.DROP);
        setSelected(value); // The handle draws itself picked up while selected.
        invalidate();
    }

    @Override public boolean onKeyDown(int code, KeyEvent event) {
        if (!isEnabled()) return super.onKeyDown(code, event);
        if (code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER
                || code == KeyEvent.KEYCODE_NUMPAD_ENTER || code == KeyEvent.KEYCODE_BUTTON_A) {
            if (event.getRepeatCount() == 0) setHeld(!held);
            return true;
        }
        if (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT) {
            // Held: the framework slider changes the value. Otherwise the press moves focus.
            if (!held) return false;
            int before = getProgress();
            boolean handled = super.onKeyDown(code, event);
            int after = getProgress();
            if (after != before) Sfx.play(after > before ? Sfx.UP : Sfx.DOWN);
            else if (event.getRepeatCount() == 0) Sfx.play(Sfx.BUMP);
            return handled;
        }
        if (held) {
            if (code == KeyEvent.KEYCODE_BUTTON_B || code == KeyEvent.KEYCODE_BACK || code == KeyEvent.KEYCODE_ESCAPE) {
                setHeld(false);
                return true;
            }
            // Up or down leaves the slider, which also lets go of it.
            if (code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN) setHeld(false);
        }
        return super.onKeyDown(code, event);
    }

    @Override public boolean onKeyUp(int code, KeyEvent event) {
        if (code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER
                || code == KeyEvent.KEYCODE_NUMPAD_ENTER || code == KeyEvent.KEYCODE_BUTTON_A) return true;
        return super.onKeyUp(code, event);
    }

    @Override protected void onFocusChanged(boolean focused, int direction, Rect previous) {
        super.onFocusChanged(focused, direction, previous);
        if (!focused) setHeld(false);
    }

    @Override public void setEnabled(boolean enabled) {
        super.setEnabled(enabled);
        if (!enabled) setHeld(false);
    }

    @Override public CharSequence getAccessibilityClassName() { return SeekBar.class.getName(); }
}
