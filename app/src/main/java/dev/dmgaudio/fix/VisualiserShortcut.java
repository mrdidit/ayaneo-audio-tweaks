package dev.dmgaudio.fix;

/**
 * The user's own button, or two buttons together, that open the visualiser from anywhere. The
 * volume bar's service sees the controller's buttons for it and passes every one on untouched, so
 * the game gets them as before. It works only while that service runs.
 */
final class VisualiserShortcut {
    /** In EqPrefs.FILE: the buttons' key codes, "102,103"; empty or missing for none. */
    static final String KEY = "visualiser_shortcut";
    static final int MOST = 2;
    /** The app is asking for the buttons now: pressing them opens nothing. */
    static volatile boolean capturing;

    private VisualiserShortcut() { }

    /** A controller's own buttons and its D-pad; never a volume, Back, Home or power key. */
    static boolean allowed(int code) { return (code >= 96 && code <= 110) || (code >= 19 && code <= 22) || (code >= 188 && code <= 203); }

    /** The stored buttons in rising order; none when what is stored is not one or two different allowed buttons. */
    static int[] parse(String saved) {
        if (saved == null || saved.isEmpty()) return new int[0];
        String[] parts = saved.split(",");
        if (parts.length > MOST) return new int[0];
        int[] codes = new int[parts.length];
        try {
            for (int i = 0; i < parts.length; i++) codes[i] = Integer.parseInt(parts[i].trim());
        } catch (NumberFormatException other) {
            return new int[0];
        }
        java.util.Arrays.sort(codes);
        for (int i = 0; i < codes.length; i++) {
            if (!allowed(codes[i]) || (i > 0 && codes[i] == codes[i - 1])) return new int[0];
        }
        return codes;
    }

    /** What is stored for these buttons; "" for none, too many, or one that is not allowed. */
    static String store(java.util.Collection<Integer> pressed) {
        java.util.TreeSet<Integer> codes = new java.util.TreeSet<>(pressed);
        if (codes.isEmpty() || codes.size() > MOST) return "";
        StringBuilder text = new StringBuilder();
        for (int code : codes) {
            if (!allowed(code)) return "";
            if (text.length() > 0) text.append(',');
            text.append(code);
        }
        return text.toString();
    }

    static String name(int code) {
        switch (code) {
            case 19: return "Up";
            case 20: return "Down";
            case 21: return "Left";
            case 22: return "Right";
            case 96: return "A";
            case 97: return "B";
            case 99: return "X";
            case 100: return "Y";
            case 102: return "L1";
            case 103: return "R1";
            case 104: return "L2";
            case 105: return "R2";
            case 106: return "L3";
            case 107: return "R3";
            case 108: return "Start";
            case 109: return "Select";
            case 110: return "Mode";
            default: return "Button " + code;
        }
    }

    /** "L1 + R1"; "" for none. */
    static String label(int[] codes) {
        StringBuilder text = new StringBuilder();
        for (int code : codes) text.append(text.length() > 0 ? " + " : "").append(name(code));
        return text.toString();
    }

    /** The buttons held now are exactly the stored ones. */
    static boolean complete(java.util.Set<Integer> held, int[] codes) {
        if (codes.length == 0 || held.size() != codes.length) return false;
        for (int code : codes) if (!held.contains(code)) return false;
        return true;
    }
}
