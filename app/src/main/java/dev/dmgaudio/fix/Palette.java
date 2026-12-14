package dev.dmgaudio.fix;

/**
 * A colour theme: the fifteen colours every screen is drawn from.
 *
 * The first theme is the original look. The others keep its light and dark
 * steps (each colour has the same luminance as its counterpart there, so text
 * stays as readable) and change the hue. Colours are 0xRRGGBB.
 */
final class Palette {
    final String id;
    final String name;
    final int background, surface, surfaceHigh, stroke, text, muted, faint, accent;
    final int accentDim, onAccent, warning, danger, idle, shadow, well;

    private Palette(String id, String name,
                    int background, int surface, int surfaceHigh, int stroke, int text, int muted, int faint, int accent,
                    int accentDim, int onAccent, int warning, int danger, int idle, int shadow, int well) {
        this.id = id;
        this.name = name;
        this.background = opaque(background);
        this.surface = opaque(surface);
        this.surfaceHigh = opaque(surfaceHigh);
        this.stroke = opaque(stroke);
        this.text = opaque(text);
        this.muted = opaque(muted);
        this.faint = opaque(faint);
        this.accent = opaque(accent);
        this.accentDim = opaque(accentDim);
        this.onAccent = opaque(onAccent);
        this.warning = opaque(warning);
        this.danger = opaque(danger);
        this.idle = opaque(idle);
        this.shadow = opaque(shadow);
        this.well = opaque(well);
    }

    /**
     * In the order the theme picker shows them. The id is what is stored and says what the theme
     * looks like; the name is what the user sees, and is never a colour word.
     */
    static final Palette[] ALL = {
        new Palette("classic", "Dot Matrix",
                0x071108, 0x0D210F, 0x18381A, 0x306230, 0xE0F0B2, 0x96B468, 0x5C7E42, 0x9BBC0F,
                0x3C5C18, 0x0F280F, 0xF6BE4A, 0xF07058, 0x4A683E, 0x020703, 0x09170A),
        new Palette("amber", "Terminal",
                0x130E08, 0x261B0F, 0x402E1B, 0x6E5235, 0xFBE7C4, 0xC9A474, 0x8D7049, 0xFF9618,
                0x724B1E, 0x2F2010, 0xFFEC82, 0xFF6858, 0x735C45, 0x080603, 0x1A130B),
        new Palette("rust", "Forge",
                0x170C09, 0x2D1711, 0x4B281F, 0x7E4A3C, 0xFFE0CF, 0xDC9B7F, 0x9D6851, 0xE2602C,
                0x863F23, 0x1A0D09, 0xFACC50, 0xFF749C, 0x7F574C, 0x090503, 0x20100D),
        new Palette("cocoa", "Woodgrain",
                0x120E0B, 0x231C16, 0x3B2F26, 0x665445, 0xFEE6C6, 0xBDA790, 0x85715E, 0xD29A60,
                0x744A1E, 0x2B2119, 0xFACE5A, 0xF06854, 0x6D5E52, 0x070604, 0x18130F),
        new Palette("captain", "Captain",
                0x180B12, 0x2F1423, 0x4E233B, 0x824266, 0xFFDEEE, 0xEA8DBE, 0xA85C84, 0xFF64AC,
                0x96275B, 0x3B162B, 0xFAC454, 0xFF5C48, 0x82516C, 0x0A0508, 0x210E18),
        new Palette("pocket", "Pocket",
                0x0E0F0D, 0x1D1D19, 0x31322B, 0x57594E, 0xE8EBD8, 0xA8AC99, 0x737669, 0xC4CCA8,
                0x4F5737, 0x23241E, 0xF6BE4A, 0xF07058, 0x606158, 0x050605, 0x141512),
        new Palette("ice", "Glacier",
                0x081015, 0x101F29, 0x1D3444, 0x385B74, 0xC6F0FE, 0x78B2CE, 0x4C7B92, 0x54C8F0,
                0x1D5A6E, 0x122532, 0xF6BE4A, 0xF07058, 0x486477, 0x030709, 0x0B151D),
        new Palette("grape", "Nebula",
                0x120C1A, 0x241733, 0x3C2853, 0x684A8A, 0xEEE5FF, 0xBF99F5, 0x8665B3, 0xB286FF,
                0x6531BE, 0x2C1B40, 0xF6BE4A, 0xF07058, 0x6D5787, 0x07050A, 0x191023),
    };

    /**
     * Text colour choices below Themes (owner, 2026-12-11): stored ids, then what the user sees. Tinted
     * is the default ("very nice, did the job"); the white text of 0.7.0 and earlier is White.
     */
    static final String[] TEXT_MODES = {"tinted", "theme", "contrast"};
    static final String[] TEXT_MODE_NAMES = {"Tinted", "White", "High contrast"};
    static final String DEFAULT_TEXT_MODE = "tinted";

    /**
     * Text, muted and faint for a text colour choice. Theme: the theme's own. Tinted: drawn toward the
     * theme's accent, softer than white. High contrast: white text, and lighter secondary text.
     */
    int[] textColours(String mode) {
        if ("tinted".equals(mode)) {
            return new int[]{mix(text, accent, 0.35f), mix(muted, accent, 0.3f), mix(faint, accent, 0.25f)};
        }
        if ("contrast".equals(mode)) {
            return new int[]{0xFFFFFFFF, mix(muted, 0xFFFFFFFF, 0.45f), mix(faint, 0xFFFFFFFF, 0.3f)};
        }
        return new int[]{text, muted, faint};
    }

    /** WCAG contrast ratio of two opaque colours, 1 to 21. */
    static double contrast(int first, int second) {
        double a = luminance(first), b = luminance(second);
        return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    }

    private static double luminance(int color) {
        double sum = 0;
        double[] weights = {0.0722, 0.7152, 0.2126}; // Blue, green, red.
        for (int index = 0; index < 3; index++) {
            double channel = ((color >> (8 * index)) & 0xFF) / 255.0;
            channel = channel <= 0.03928 ? channel / 12.92 : Math.pow((channel + 0.055) / 1.055, 2.4);
            sum += weights[index] * channel;
        }
        return sum;
    }

    /** The theme with this id, or the original look for an id that is unknown or missing. */
    static Palette byId(String id) {
        for (Palette palette : ALL) {
            if (palette.id.equals(id)) return palette;
        }
        return ALL[0];
    }

    private static int opaque(int rgb) { return 0xFF000000 | rgb; }

    /** A colour between two others: 0 gives the first, 1 the second. */
    static int mix(int from, int to, float amount) {
        int result = 0xFF000000;
        for (int shift = 0; shift <= 16; shift += 8) {
            int a = (from >> shift) & 0xFF;
            int b = (to >> shift) & 0xFF;
            result |= (Math.round(a + (b - a) * amount) & 0xFF) << shift;
        }
        return result;
    }

    /** The same colour, see-through: alpha 0 is clear, 255 solid. */
    static int alpha(int color, int alpha) { return (color & 0x00FFFFFF) | (alpha << 24); }
}
