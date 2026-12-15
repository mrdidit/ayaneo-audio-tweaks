package dev.dmgaudio.fix;

/** What the themed volume bar does with a key and what it shows; no Android state, so it is testable. */
final class VolumeBar {
    static final int IGNORE = 0, RAISE = 1, LOWER = 2, SWALLOW = 3;
    // android.view.KeyEvent's values, written out so this class runs in host tests.
    static final int KEY_VOLUME_UP = 24, KEY_VOLUME_DOWN = 25, KEY_DOWN = 0, KEY_UP = 1;
    /** The bar stays this long after the last step. */
    static final long SHOWN_MS = 1500;
    /** A held key: Android hands the service one press, so the steps while holding are the bar's own. */
    static final long REPEAT_FIRST_MS = 400, REPEAT_MS = 110;
    /** A hold never runs on without a release for longer than the whole range twice over. */
    static final int REPEAT_LIMIT = 30;
    // An entry for a service Android's accessibility manager does not know is removed from its
    // list at once (S2 Pro, 2026-12-15), and it learns of services only at installs, updates and
    // boot. The entry is written only when the service is known; a short wait covers an install
    // that has only just finished. Not known after that: only a restart helps.
    static final long KNOWN_POLL_MS = 100;
    static final long KNOWN_LIMIT_MS = 3000;
    // Set by the app once it has seen that this device is one the bar is offered on. Without it
    // the service switches itself off when Android starts it.
    static final String OFFERED = "offered";

    static final String PREFS = "volume_bar", POSITION = "position", WANTED = "wanted";
    static final String[] POSITIONS = {"top", "bottom", "left", "right"};
    static final String[] POSITION_LABELS = {"Top", "Bottom", "Left", "Right"};

    private VolumeBar() { }

    /**
     * Android hands the service every key press; only volume up and down are acted on, and only
     * while media volume is what they change. A first press moves one step. Its repeats and its
     * release are swallowed with it, and only then: a key whose press went on to Android (a call,
     * ringing, a refusal, a key already down when the service started) keeps going to Android
     * whole. Every other key is passed on untouched.
     */
    static int action(int keyCode, int keyAction, int repeatCount, boolean mediaVolumeIsTarget, boolean pressTaken) {
        if (keyCode != KEY_VOLUME_UP && keyCode != KEY_VOLUME_DOWN) return IGNORE;
        if (keyAction == KEY_UP) return pressTaken ? SWALLOW : IGNORE;
        if (keyAction != KEY_DOWN) return IGNORE;
        if (repeatCount > 0) return pressTaken ? SWALLOW : IGNORE;
        if (!mediaVolumeIsTarget) return IGNORE;
        return keyCode == KEY_VOLUME_UP ? RAISE : LOWER;
    }

    /**
     * Whether a held key takes another step: not past either end, not without limit, and never
     * with the screen off. Android stops handing keys to the service then, so the release of a
     * key held while the screen goes off would never arrive.
     */
    static boolean repeats(int direction, int step, int max, int repeatsSoFar, boolean screenInteractive,
                           int stepLeftByTheBar) {
        if (!screenInteractive) return false;
        // Something else moved the volume meanwhile (another app, a headset's own buttons, a
        // route change with its own step): the hold ends rather than stepping on from there.
        if (step != stepLeftByTheBar) return false;
        if (repeatsSoFar >= REPEAT_LIMIT) return false;
        return direction == RAISE ? step < max : direction == LOWER && step > 0;
    }

    static String validPosition(String position) {
        for (String known : POSITIONS) if (known.equals(position)) return known;
        return POSITIONS[0];
    }

    static boolean upright(String position) {
        return "left".equals(position) || "right".equals(position);
    }

    /**
     * The bar carries no text but one number: the current step, inside that step's own block
     * (step 1 in the first block, the top step in the last). Muted shows no number and no lit
     * block: the empty bar says it. -1 then.
     */
    /**
     * The bar's long side in pixels, made to fit its blocks exactly, so the space after the last
     * block equals the space before the first. unit is the pixel grid (frame, gap and shadow are
     * one unit each; two units of padding all round, plus the shadow on the far side).
     */
    static int exactLength(int wanted, int unit, int max) {
        int blocks = Math.max(1, max);
        int block = Math.max(unit, (wanted - EDGES * unit - unit * (blocks - 1)) / blocks);
        return EDGES * unit + block * blocks + unit * (blocks - 1);
    }

    /** Near side: frame and two units of padding. Far side: the same and the shadow. */
    static final int NEAR = 3, FAR = 4, EDGES = NEAR + FAR;

    static int numberedBlock(int step, int max) {
        if (step <= 0) return -1;
        return Math.min(step, Math.max(1, max)) - 1;
    }

    static String blockNumber(int step, int max) {
        return String.valueOf(Math.max(0, Math.min(step, Math.max(1, max))));
    }

    /** Whether this app's service is in Android's list of enabled accessibility services. */
    static boolean listed(String current, String component) {
        if (current == null) return false;
        for (String entry : current.split(":")) if (entry.equals(component)) return true;
        return false;
    }
}
