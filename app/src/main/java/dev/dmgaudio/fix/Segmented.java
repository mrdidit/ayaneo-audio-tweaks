package dev.dmgaudio.fix;

import android.content.Context;
import android.widget.RadioButton;
import android.widget.RadioGroup;

/**
 * A row of mutually exclusive choices, shown side by side instead of hidden in
 * a drop-down. The selected position is plain state, so it can be read and set
 * before the choices have been laid out.
 */
final class Segmented extends RadioGroup {
    interface Listener { void onSelected(int position); }
    private RadioButton[] choices;
    private Listener listener;
    private int selected;
    private boolean syncing;

    Segmented(Context context, String... labels) {
        super(context);
        setOrientation(HORIZONTAL);
        int padding = Ui.dp(context, 4);
        setPadding(padding, padding, padding, padding);
        setBackground(Ui.box(context, Ui.WELL, Ui.STROKE));
        choices = new RadioButton[labels.length];
        for (int index = 0; index < labels.length; index++) {
            choices[index] = Ui.segment(context, labels[index]);
            addView(choices[index], new LayoutParams(0, -2, 1));
        }
        sync();
        setOnCheckedChangeListener((group, id) -> {
            if (syncing) return;
            for (int index = 0; index < choices.length; index++) {
                if (choices[index].getId() == id && choices[index].isChecked() && selected != index) {
                    selected = index;
                    if (listener != null) listener.onSelected(index);
                }
            }
        });
    }

    void setListener(Listener listener) { this.listener = listener; }

    int getSelectedItemPosition() { return selected; }

    /** Selects a choice and tells the listener when the position changed. */
    void setSelection(int position) {
        if (choices != null && (position < 0 || position >= choices.length)) return;
        boolean changed = position != selected;
        selected = position;
        sync();
        if (changed && listener != null) listener.onSelected(position);
    }

    private void sync() {
        if (choices == null) return;
        syncing = true;
        check(choices[selected].getId());
        syncing = false;
    }

    @Override public void setEnabled(boolean enabled) {
        super.setEnabled(enabled);
        if (choices != null) for (RadioButton choice : choices) choice.setEnabled(enabled);
    }
}
