package dev.dmgaudio.fix;

/**
 * The little street scene on the Settings page: a coffee shop, two tables outside, a guest, and a
 * waitress who brings a cup, over and over. This class only decides which square has which shade;
 * {@link KofiView} paints the squares in the colours of the theme. It knows nothing of Android, so
 * the pictures can be made and checked on any machine.
 */
final class KofiScene {
    /** The scene is this many squares high. Its width is whatever the card allows. */
    static final int HEIGHT = 36;
    /** The narrowest scene that still has the guest's table in it. */
    static final int MIN_WIDTH = 112;
    /** Shades, darkest to lightest. CLEAR lets the card show. */
    static final byte CLEAR = 0, LINE = 1, DIM = 2, MID = 3, LIT = 4, PALE = 5;
    /** One step of the animation, in milliseconds. */
    static final int TICK_MS = 130;

    private static final int GROUND = 32;
    private static final int SHOP = 2, SHOP_WIDTH = 60, DOOR = SHOP + 39, DOOR_WIDTH = 13;
    private static final int WAIT = 6, SERVE = 6, REST = 16;

    // One letter per square: k line, d dim, m mid, a lit, t pale, a dot for nothing.
    private static final String[] SIGN = {
        "t..t..tt......tttt.ttt",
        "t.t..t..t.....t.....t.",
        "tt...t..t.ttt.ttt...t.",
        "t.t..t..t.....t.....t.",
        "t..t..tt......t....ttt",
    };
    private static final String[] SIGN_CUP = {
        ".m.m.",
        "aaaa.",
        "aaaaa",
        "aaaa.",
        ".aa..",
    };
    private static final String[] WAITRESS = {
        ".mm......",
        "mmmmmm...",
        "mmmmttt..",
        ".mmtktt..",
        ".mmtttt..",
        "...tt....",
        "..aaaa...",
        ".aaaaaa..",
        ".aataaa..",
        ".atttta..",
        ".atttta..",
        ".atttta..",
        "aatttaaa.",
        "aaaaaaaa.",
        "aaaaaaaa.",
    };
    private static final String[][] LEGS = {
        {
            "..t..t...",
            "..t..t...",
            ".t....t..",
            ".t....t..",
            "mm....mm.",
        }, {
            "...tt....",
            "...tt....",
            "...tt....",
            "...tt....",
            "..mmm....",
        }, {
            "..t.t....",
            "..t.t....",
            "..t.t....",
            "..t.t....",
            ".mm.mm...",
        },
    };
    private static final String[] GUEST = {
        "..mmmm..",
        ".mmmmmm.",
        ".tttmmm.",
        ".tktmmm.",
        ".ttttm..",
        "..tt....",
        ".aaaaa..",
        "aaaaaaa.",
        "aaaaaaa.",
        "aaaaaaa.",
        "aaaaaaa.",
        "aaaaaaa.",
        ".aaaaaa.",
        ".aaaaaa.",
        "kkkkkkk.",
        "kk......",
        "kk......",
        "kk......",
        "kk......",
        "ttt.....",
    };
    private static final String[] CUP = {
        "ttt.",
        "tttt",
        "ttt.",
    };
    private static final String[][] STEAM = {
        {
            ".m.",
            "m..",
            ".m.",
        }, {
            "m..",
            ".m.",
            "m..",
        },
    };
    private static final String[] HEART = {
        ".a.a.",
        "aaaaa",
        "aaaaa",
        ".aaa.",
        "..a..",
    };
    private static final String[] CLOUD = {
        "...kkkk.....",
        ".kkkkkkkk...",
        "kkkkkkkkkkkk",
    };

    private KofiScene() { }

    /** Where the guest's table stands in a scene of this width. */
    private static int table(int width) {
        return width >= 170 ? width * 62 / 100 : width - 22;
    }

    /** The left edge of the waitress when she stands at the guest's table. */
    private static int stop(int width) {
        return table(width) - 18;
    }

    /** How many steps she needs from the door to the table. */
    private static int walk(int width) {
        return Math.max(1, (stop(width) - DOOR - 1) / 2);
    }

    /** After this many steps the scene starts again. */
    static int period(int width) {
        width = Math.max(width, MIN_WIDTH);
        return WAIT + 2 + walk(width) + SERVE + walk(width) + 2 + REST;
    }

    /**
     * The picture at one step: {@link #HEIGHT} rows of {@code width} shades, row after row.
     * A width below {@link #MIN_WIDTH} is drawn as that width; the right part is then cut off.
     */
    static byte[] frame(int width, long step) {
        int w = Math.max(width, MIN_WIDTH);
        byte[] grid = new byte[w * HEIGHT];
        int tick = (int) Math.floorMod(step, (long) period(w));
        int walk = walk(w), table = table(w), stop = stop(w);
        int out = WAIT + 2, served = out + walk, back = served + SERVE, home = back + walk;

        // Sky: one slow cloud between the shop and the right edge.
        int sky = w - (SHOP + SHOP_WIDTH + 4);
        if (sky > 24) sprite(grid, w, SHOP + SHOP_WIDTH + 4 + (int) Math.floorMod(step / 5, (long) sky), 3, CLOUD, false);
        // Pavement.
        fill(grid, w, 0, GROUND, w, 1, LINE);
        for (int y = GROUND + 1; y < HEIGHT; y++) {
            for (int x = 0; x < w; x++) if ((x + 3 * y) % 7 == 0) grid[y * w + x] = LINE;
        }

        // The shop: sign, awning, wall, window, door.
        fill(grid, w, SHOP + 10, 1, 40, 9, MID);
        fill(grid, w, SHOP + 11, 2, 38, 7, LINE);
        sprite(grid, w, SHOP + 15, 3, SIGN_CUP, false);
        sprite(grid, w, SHOP + 23, 3, SIGN, false);
        fill(grid, w, SHOP + 2, 15, SHOP_WIDTH - 4, GROUND - 15, DIM);
        for (int y = 17; y < GROUND; y += 3) {
            for (int x = SHOP + 4 + (y % 2) * 3; x < SHOP + SHOP_WIDTH - 4; x += 7) fill(grid, w, x, y, 2, 1, LINE);
        }
        for (int x = 0; x < SHOP_WIDTH; x++) {
            byte shade = (x / 4) % 2 == 0 ? LIT : PALE;
            fill(grid, w, SHOP + x, 10, 1, 4, shade);
            if (x % 4 == 1 || x % 4 == 2) grid[14 * w + SHOP + x] = shade;
        }
        fill(grid, w, SHOP + 6, 17, 26, 10, MID);
        fill(grid, w, SHOP + 7, 18, 24, 8, CLEAR);
        fill(grid, w, SHOP + 7, 23, 24, 1, MID);
        for (int cup = 0; cup < 3; cup++) {
            fill(grid, w, SHOP + 10 + cup * 7, 21, 3, 2, PALE);
            grid[21 * w + SHOP + 13 + cup * 7] = PALE;
        }
        grid[19 * w + SHOP + 27] = PALE;
        grid[20 * w + SHOP + 28] = PALE;
        fill(grid, w, SHOP + 5, 27, 28, 1, PALE);
        // The lamp beside the door glows in turns.
        fill(grid, w, SHOP + 54, 17, 3, 1, MID);
        fill(grid, w, SHOP + 54, 18, 3, 3, step / 6 % 2 == 0 ? PALE : LIT);

        int at = tick < out ? DOOR + 1 : tick < served ? DOOR + 1 + (tick - out) * 2
                : tick < back ? stop : tick < home ? Math.max(DOOR + 1, stop - (tick - back) * 2) : DOOR + 1;
        boolean outside = tick >= out && tick < home;
        boolean open = tick >= WAIT && tick < home + 2;
        fill(grid, w, DOOR, 16, DOOR_WIDTH, GROUND - 16, MID);
        fill(grid, w, DOOR + 1, 17, DOOR_WIDTH - 2, GROUND - 17, open ? CLEAR : LINE);
        if (open) {
            fill(grid, w, DOOR + 1, 17, 2, GROUND - 17, LINE);
        } else {
            fill(grid, w, DOOR + 3, 19, DOOR_WIDTH - 6, 5, CLEAR);
            grid[25 * w + DOOR + DOOR_WIDTH - 3] = PALE;
        }

        // The tables: the guest's has a parasol, the other one waits for somebody.
        if (w >= 170) {
            int other = Math.min(w - 13, w * 88 / 100);
            chair(grid, w, other - 10, false);
            chair(grid, w, other + 10, true);
            tableAt(grid, w, other);
        }
        fill(grid, w, table, 9, 1, 15, MID);
        for (int row = 0; row < 6; row++) {
            int half = new int[]{2, 5, 8, 10, 11, 11}[row];
            for (int x = table - half; x <= table + half; x++) {
                if (row == 5 && Math.floorMod(x - table, 4) >= 2) continue;
                grid[(3 + row) * w + x] = Math.floorMod(x - table + 2, 8) < 4 ? LIT : PALE;
            }
        }
        grid[2 * w + table] = MID;
        chair(grid, w, table + 11, true);
        tableAt(grid, w, table);

        // The guest, who drinks once the cup is there.
        boolean cup = tick >= served + 3;
        int since = tick - (served + 3);
        boolean sip = cup && since >= 5 && since % 9 < 3;
        int guest = table + 4;
        sprite(grid, w, guest, GROUND - GUEST.length, GUEST, false);
        if (sip) {
            fill(grid, w, guest - 1, 19, 2, 1, LIT);
            fill(grid, w, guest - 2, 17, 2, 2, PALE);
            sprite(grid, w, guest - 4, 15, CUP, true);
        } else {
            fill(grid, w, guest - 2, 22, 3, 1, PALE);
            fill(grid, w, guest - 1, 21, 2, 1, LIT);
            if (cup) {
                sprite(grid, w, table - 4, 21, CUP, false);
                sprite(grid, w, table - 4, 17, STEAM[(int) (step / 3 % 2)], false);
            }
        }
        // A heart rises beside the guest, clear of the parasol.
        if (cup && since >= 6 && since < 24) sprite(grid, w, guest + 10, 13 - (since - 6) / 3, HEART, false);

        // The waitress: out with the cup, a moment at the table, back with the empty tray.
        if (outside) {
            boolean returning = tick >= back;
            boolean standing = tick >= served && tick < back;
            int top = GROUND - WAITRESS.length - 5;
            sprite(grid, w, at, top, WAITRESS, returning);
            sprite(grid, w, at, top + WAITRESS.length, LEGS[standing ? 2 : tick % 2], returning);
            if (returning) {
                fill(grid, w, at - 4, top + 9, 6, 1, PALE);
            } else {
                fill(grid, w, at + 6, top + 8, 2, 1, PALE);
                fill(grid, w, at + 7, top + 9, 6, 1, PALE);
                if (!cup) sprite(grid, w, at + 9, top + 6, CUP, false);
            }
        }

        if (w == width) return grid;
        byte[] cut = new byte[width * HEIGHT];
        for (int y = 0; y < HEIGHT; y++) System.arraycopy(grid, y * w, cut, y * width, width);
        return cut;
    }

    private static void tableAt(byte[] grid, int w, int centre) {
        fill(grid, w, centre - 5, 24, 11, 1, PALE);
        fill(grid, w, centre, 25, 1, GROUND - 26, MID);
        fill(grid, w, centre - 2, GROUND - 1, 5, 1, MID);
    }

    /** A chair with its back at the given column; {@code left} puts the seat on the left of the back. */
    private static void chair(byte[] grid, int w, int back, boolean left) {
        fill(grid, w, back, 19, 1, GROUND - 19, MID);
        fill(grid, w, left ? back - 4 : back, 26, 5, 1, MID);
        fill(grid, w, left ? back - 4 : back + 4, 27, 1, GROUND - 27, MID);
    }

    private static void fill(byte[] grid, int w, int x, int y, int width, int height, byte shade) {
        for (int row = Math.max(0, y); row < Math.min(HEIGHT, y + height); row++) {
            for (int column = Math.max(0, x); column < Math.min(w, x + width); column++) grid[row * w + column] = shade;
        }
    }

    private static void sprite(byte[] grid, int w, int x, int y, String[] rows, boolean mirrored) {
        for (int row = 0; row < rows.length; row++) {
            String line = rows[row];
            int at = y + row;
            if (at < 0 || at >= HEIGHT) continue;
            for (int column = 0; column < line.length(); column++) {
                char letter = line.charAt(mirrored ? line.length() - 1 - column : column);
                int to = x + column;
                if (letter == '.' || to < 0 || to >= w) continue;
                grid[at * w + to] = letter == 'k' ? LINE : letter == 'd' ? DIM : letter == 'm' ? MID : letter == 'a' ? LIT : PALE;
            }
        }
    }
}
