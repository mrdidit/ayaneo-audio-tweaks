package dev.dmgaudio.fix;

import java.util.Arrays;

/** One complete ten-band setting: the gains and the preamp choice. Plain Java. */
final class EqSpec {
    static final int BANDS = 10;
    /** Band gains in half decibels, -12..12. */
    final int[] gains = new int[BANDS];
    boolean manual;
    /** Manual preamp in half decibels, -48..0. Kept while Auto is selected. */
    int preamp;

    EqSpec copy() {
        EqSpec other = new EqSpec();
        other.set(this);
        return other;
    }

    void set(EqSpec other) {
        System.arraycopy(other.gains, 0, gains, 0, BANDS);
        manual = other.manual;
        preamp = other.preamp;
    }

    String mode() { return manual ? "manual" : "auto"; }

    /** True when applying this changes nothing: no band moved and no manual level reduction. */
    boolean isFlat() {
        for (int gain : gains) if (gain != 0) return false;
        return !manual || preamp == 0;
    }

    /** True when both produce the same sound: a manual level kept while Auto is selected does not count. */
    boolean sameSound(EqSpec other) {
        return other != null && manual == other.manual && Arrays.equals(gains, other.gains)
                && (!manual || preamp == other.preamp);
    }

    /** "auto;0;0,0,-2,..." */
    String encode() {
        StringBuilder text = new StringBuilder(mode()).append(';').append(preamp).append(';');
        for (int band = 0; band < BANDS; band++) {
            if (band > 0) text.append(',');
            text.append(gains[band]);
        }
        return text.toString();
    }

    /** The setting written by {@link #encode}, or null when the text is anything else. */
    static EqSpec decode(String text) {
        if (text == null) return null;
        String[] parts = text.split(";", -1);
        if (parts.length != 3 || (!"auto".equals(parts[0]) && !"manual".equals(parts[0]))) return null;
        String[] values = parts[2].split(",", -1);
        if (values.length != BANDS) return null;
        EqSpec spec = new EqSpec();
        spec.manual = "manual".equals(parts[0]);
        try {
            spec.preamp = whole(parts[1], -48, 0);
            for (int band = 0; band < BANDS; band++) spec.gains[band] = whole(values[band], -12, 12);
        } catch (NumberFormatException invalid) {
            return null;
        }
        return spec;
    }

    private static int whole(String text, int minimum, int maximum) {
        // Only the canonical spelling: no plus sign, spaces, leading zeros or "-0".
        int value = Integer.parseInt(text);
        if (value < minimum || value > maximum || !String.valueOf(value).equals(text)) throw new NumberFormatException();
        return value;
    }

    @Override public boolean equals(Object other) {
        if (!(other instanceof EqSpec)) return false;
        EqSpec spec = (EqSpec) other;
        return manual == spec.manual && preamp == spec.preamp && Arrays.equals(gains, spec.gains);
    }

    @Override public int hashCode() { return Arrays.hashCode(gains) * 31 + preamp * 2 + (manual ? 1 : 0); }
}
