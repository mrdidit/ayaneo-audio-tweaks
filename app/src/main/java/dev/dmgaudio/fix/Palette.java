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
    /** The colour of the small spaced captions: the accent, or a seasonal theme's second highlight. */
    final int second;
    /** How the rows of a volume bar or strip are coloured: 0 = all in the accent; else one of the kinds below. */
    final int rowKind;
    private final int[] rowColours;
    private final int[] caps;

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
        this.second = this.accent;
        this.rowKind = 0;
        this.rowColours = new int[]{this.accent};
        this.caps = new int[0];
    }

    /** A seasonal theme: the fifteen colours, a second highlight (0 for none), its rows' colours and its logo's. */
    private Palette(String id, String name, int rowKind, int second, int[] rows, int[] caps,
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
        this.second = second == 0 ? this.accent : opaque(second);
        this.rowKind = rowKind;
        this.rowColours = new int[rows.length];
        for (int index = 0; index < rows.length; index++) this.rowColours[index] = opaque(rows[index]);
        this.caps = new int[caps.length];
        for (int index = 0; index < caps.length; index++) this.caps[index] = opaque(caps[index]);
    }

    /**
     * Row kinds of the seasonal themes: one colour per row, for the small solid blocks of the EQ's
     * spectrum bars and faders (the volume bar has pictures, Festive.block). STRIPES: the colours
     * repeat in order from the bottom. TOPPED: the first colour, the top lit row in the second.
     * TREE (green, trunk, star, three baubles): trunk at the bottom, star on the top lit row, a
     * bauble on every third row. SANTA (coat, fur, buckle): the fifth row is the buckle's gold, the
     * top lit row the fur. GINGER (biscuit, icing, two buttons): a button on every third row, icing
     * on top. FADE: from the first colour at the foot to the second at the full height.
     */
    static final int STRIPES = 1, TOPPED = 2, TREE = 3, SANTA = 4, GINGER = 5, FADE = 6;

    /**
     * The colour of a lit row: {@code index} counts from 0 at the bottom, {@code lit} rows are lit
     * of {@code max}. The accent for an ordinary theme.
     */
    int rowColour(int index, int lit, int max) {
        boolean top = index == lit - 1 && index > 0;
        switch (rowKind) {
            case STRIPES: return rowColours[Math.floorMod(index, rowColours.length)];
            case TOPPED: return top ? rowColours[1] : rowColours[0];
            case TREE:
                if (index == 0) return rowColours[1];
                if (top) return rowColours[2];
                return (index + 1) % 3 == 0 ? rowColours[3 + ((index + 1) / 3 - 1) % 3] : rowColours[0];
            case SANTA: return top ? rowColours[1] : index == 4 ? rowColours[2] : rowColours[0];
            case GINGER: return top ? rowColours[1] : (index + 1) % 3 == 0 ? rowColours[2 + ((index + 1) / 3 - 1) % 2] : rowColours[0];
            case FADE: return mix(rowColours[0], rowColours[1], max <= 1 ? 0f : Math.max(0f, Math.min(1f, index / (float) (max - 1))));
            default: return accent;
        }
    }

    /**
     * The colour of a lit block of a spectrum bar: {@code index} from 0 at the bottom, {@code lit}
     * of {@code max} lit, in bar {@code column} from 0 at the left. Four themes have bars of their
     * own (his picks, 2026-12-24 15:31): a fade that is tied to the place on screen, not to the bar's
     * height, and a cap on every bar's top lit block, also on a bar one block high. The others take
     * the rows of {@link #rowColour}.
     */
    int barColour(int index, int lit, int max, int column) {
        int[] fade = eqFade();
        if (fade == null) return rowColour(index, lit, max);
        if (index == lit - 1) return capColour(column);
        // Santa Claus: red, with a belt across the fifth row, dark and gold (the buckle) in turn from bar to bar.
        if (rowKind == SANTA) return index == 4 ? (column % 2 != 0 ? opaque(0x4A4852) : rowColours[2]) : rowColours[0];
        return fade(fade, max <= 1 ? 0f : index / (float) (max - 1));
    }

    /** The colour of a bar's top lit block, which its falling peak dot takes too; 0 where a theme has no cap of its own. */
    int capColour(int column) {
        switch (id) {
            case "snow": return opaque(0xF4FAFF);
            case "santa": return rowColours[1];
            case "wine": return opaque(0xE8B04A);
            case "nephew": return opaque(caps[Math.floorMod(column, caps.length)]);
            default: return 0;
        }
    }

    /** The colours a theme's spectrum bars fade through from the bottom to the top, or null. */
    private int[] eqFade() {
        switch (id) {
            case "snow": return new int[]{opaque(0x3C5F96), opaque(0x8EC2F2), opaque(0xCFE6FF)};
            case "wine": return new int[]{opaque(0x6A1832), opaque(0xC93C5E), opaque(0xE46A86)};
            case "nephew": case "santa": return new int[]{rowColours[0], rowColours[1]};
            default: return null;
        }
    }

    private static final float WINE_FADER_FROM = 0.2f;

    /** Straight mixes from one colour to the next, t from 0 to 1 over them all. */
    private static int fade(int[] colours, float t) {
        float at = Math.max(0f, Math.min(1f, t)) * (colours.length - 1);
        int from = Math.min(colours.length - 2, (int) at);
        return mix(colours[from], colours[from + 1], at - from);
    }

    /**
     * The colour of an EQ fader's lit segment, counted from 0 at the centre line outward, of
     * {@code half} segments to either end: the rows without a foot or a top piece.
     */
    int faderColour(int index, int half) {
        if (rowKind == TOPPED) {
            // Snowfall and Mulled Wine: the bars' fade outward over the fader's whole throw, no cap (the fader has its own).
            int[] fade = eqFade();
            // Mulled Wine's deepest wine is too close to the card's colour for a lit segment (1.5 to 1), so
            // its faders begin a little way up the fade, where a segment shows (2 to 1 and more).
            float from = "wine".equals(id) ? WINE_FADER_FROM : 0f;
            if (fade != null) return fade(fade, from + (1f - from) * (half <= 1 ? 0f : index / (float) (half - 1)));
        }
        switch (rowKind) {
            case 0: return accent;
            case TOPPED: return rowColours[0];
            case TREE: return rowColour(index + 1, Integer.MAX_VALUE, half + 1);
            default: return rowColour(index, Integer.MAX_VALUE, half);
        }
    }

    boolean seasonal() { return rowKind != 0; }

    /**
     * The colours the rail's five fader caps take in turn, or null for an ordinary theme, whose
     * caps keep the text colour. A pair is lightened a little, so a cap stands out from its track.
     */
    int[] capColours() {
        if (rowKind == 0) return null;
        int[] out = caps.clone();
        if (out.length == 2) for (int index = 0; index < 2; index++) out[index] = mix(out[index], 0xFFFFFFFF, 0.25f);
        return out;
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
     * Seasonal themes (2026-12-24), shown behind "Seasonal themes" in the theme picker and never
     * among the eight above. Colours from the Christmas mockups, adjusted where the readability
     * rules asked (tests/test_palette.py): Santa Claus and Mulled Wine have a lighter accent,
     * Candy Cane a darker text on buttons, and four state colours moved apart.
     */
    static final Palette[] SEASONAL = {
        new Palette("candy", "Candy Cane", STRIPES, 0xF7F2EC, new int[]{0xF2444F, 0xF7F2EC}, new int[]{0xF2444F, 0xF7F2EC},
                0x170A0C, 0x2D1216, 0x4B2026, 0x823F48, 0xFFECE8, 0xE49A9E, 0xA5646A, 0xF2444F,
                0x8E2430, 0x371217, 0xFFD24A, 0xFF8A5C, 0x7F5258, 0x090405, 0x200D10),
        new Palette("lights", "Fairy Lights", STRIPES, 0, new int[]{0xF0524A, 0xFFC94A, 0x4CC76A, 0x4AA8F5}, new int[]{0xF0524A, 0xFFC94A, 0x4CC76A, 0x4AA8F5},
                0x0B0E18, 0x151B2E, 0x25304C, 0x46557E, 0xFFF1D6, 0xB3B6CF, 0x777C9C, 0xFFC94A,
                0x7A5A1C, 0x2A2110, 0xFFF1B0, 0xF0524A, 0x5A6180, 0x040509, 0x0F1322),
        new Palette("snow", "Snowfall", TOPPED, 0x8EC2F2, new int[]{0x8EC2F2, 0xF4FAFF}, new int[]{0xF4FAFF, 0x8EC2F2},
                0x070C1A, 0x0F1830, 0x1B2A4E, 0x3A5186, 0xF2F8FF, 0x9DB8DE, 0x627CA6, 0xD6EAFF,
                0x3C5F96, 0x14213C, 0xF6BE4A, 0xF07058, 0x53688E, 0x03050C, 0x0A1124),
        new Palette("tree", "Christmas Tree", TREE, 0xF6C445, new int[]{0x3DBE62, 0x8A5A2E, 0xF6C445, 0xF0524A, 0x4AA8F5, 0xF6C445}, new int[]{0x3DBE62, 0xF6C445},
                0x08110B, 0x102015, 0x1C3725, 0x3A6344, 0xF0F4DC, 0x9DB790, 0x637E5C, 0x3DBE62,
                0x1F5E34, 0x0D2916, 0xF6C445, 0xF0524A, 0x4E6853, 0x030705, 0x0B170E),
        new Palette("santa", "Santa Claus", SANTA, 0xF4C24A, new int[]{0xE8262E, 0xFFF6EE, 0xF4C24A}, new int[]{0xE8262E, 0xFFF6EE},
                0x1A0707, 0x330E0E, 0x551A19, 0x94393A, 0xFFF6EE, 0xF0A8A0, 0xB06A66, 0xEE4B51,
                0x961A22, 0x3D0E10, 0xFFE08A, 0xFF9A4A, 0x86504E, 0x0A0303, 0x240A0A),
        new Palette("ginger", "Gingerbread", GINGER, 0xFFF3E0, new int[]{0xD98E45, 0xFFF3E0, 0xF0524A, 0x4CC76A}, new int[]{0xD98E45, 0xFFF3E0},
                0x140D07, 0x27190D, 0x412A17, 0x71502F, 0xFFF3E0, 0xD3A877, 0x94724C, 0xD98E45,
                0x7A4A1C, 0x2E1C0C, 0xFFE08A, 0xF04E58, 0x77603F, 0x080503, 0x1B120A),
        new Palette("nephew", "Eau de Nephew", FADE, 0, new int[]{0xFF3E9A, 0xFFC2DF}, new int[]{0xF0524A, 0xFF9A3C, 0xFFD84A, 0x4CC76A, 0x4AA8F5, 0xB286FF},
                0x180B12, 0x2F1423, 0x4E233B, 0x824266, 0xFFDEEE, 0xEA8DBE, 0xA85C84, 0xFF64AC,
                0x96275B, 0x3B162B, 0xFAC454, 0xFF5C48, 0x82516C, 0x0A0508, 0x210E18),
        new Palette("wine", "Mulled Wine", TOPPED, 0xE8B04A, new int[]{0xC93C5E, 0xFF9A3C}, new int[]{0xC93C5E, 0xE8B04A},
                0x160810, 0x2B101D, 0x481C30, 0x7C3852, 0xFFE6D8, 0xD9939E, 0x9C5E6C, 0xD15775,
                0x7E2140, 0x2C0D18, 0xE8B04A, 0xFF6E5A, 0x7A4E5C, 0x090306, 0x1E0B15),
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
        for (Palette palette : SEASONAL) {
            if (palette.id.equals(id)) return palette;
        }
        return ALL[0];
    }

    static int opaque(int rgb) { return 0xFF000000 | rgb; }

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
