package dev.dmgaudio.fix;

/**
 * The picture of the app's mark, five mixing-desk faders, for any position of their caps.
 *
 * At rest the mark is the launcher icon ({@link Ui.Mark#ROWS}). While the app waits for the
 * device the caps travel up and down as a wave, one square at a time, so that work in progress
 * can be seen from any page. Plain Java, so the test suite draws the same pictures.
 */
final class Faders {
    static final int COLUMNS = 19, ROWS = 15, COUNT = 5;
    /** The row of the centre line a fader is lit from. */
    private static final int CENTRE = 7;
    /** The top row of each cap in the launcher icon. A cap is two rows high. */
    static final int[] REST = {4, 9, 2, 10, 6};
    /** One trip of a cap, top to bottom and back; each fader is two steps behind the one before it. */
    private static final int[] WAVE = {2, 3, 5, 8, 10, 11, 10, 8, 5, 3};

    private Faders() { }

    /** Where the caps are at a step of the wave. */
    static int[] caps(int step) {
        int[] caps = new int[COUNT];
        for (int fader = 0; fader < COUNT; fader++) {
            caps[fader] = WAVE[Math.floorMod(step - fader * 2, WAVE.length)];
        }
        return caps;
    }

    /** One letter per square: O cap, S lit track, B unlit track, a dot for nothing. */
    static String[] rows(int[] caps) {
        char[][] grid = new char[ROWS][COLUMNS];
        for (char[] row : grid) java.util.Arrays.fill(row, '.');
        for (int fader = 0; fader < COUNT; fader++) {
            int middle = 1 + fader * 4, cap = Math.max(0, Math.min(ROWS - 2, caps[fader]));
            for (int row = 0; row < ROWS; row++) {
                boolean lit = cap + 1 < CENTRE ? row > cap + 1 && row <= CENTRE : row >= CENTRE && row < cap;
                grid[row][middle] = lit ? 'S' : 'B';
            }
            for (int row = cap; row < cap + 2; row++) {
                for (int column = middle - 1; column <= middle + 1; column++) grid[row][column] = 'O';
            }
        }
        String[] rows = new String[ROWS];
        for (int row = 0; row < ROWS; row++) rows[row] = new String(grid[row]);
        return rows;
    }
}
