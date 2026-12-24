package dev.dmgaudio.fix;

/**
 * The seasonal themes' light snowfall over the header card (his words, 2026-12-24: sprinkles in the
 * theme's colours, light, about 20 seconds: a slow start, heavier, slowly back to slow, and stop).
 *
 * Plain arithmetic, no state: where each sprinkle is follows from its number and the time since the
 * page appeared. A sprinkle only ever starts at the top edge and falls to the bottom, so none
 * appears or vanishes in mid-air; how many may start depends on the moment it starts.
 */
final class Snow {
    /**
     * New sprinkles start during this long; with the longest fall after it the card is empty again
     * at about 20 seconds. The most that fall at once is about MOST.
     */
    static final long SPAN_MS = 13000;
    /** 18 and 3 in 0.11.3: "very light", "we can do more" (2026-12-24). */
    static final int MOST = 36, FEWEST = 5;
    /** One sprinkle's fall takes between FALL_MS and FALL_MS + 6 x 450 ms. */
    static final long FALL_MS = 4200;

    private Snow() { }

    static long fall(int flake) { return FALL_MS + (flake * 37 % 7) * 450L; }

    private static long offset(int flake) { return Math.floorMod(flake * 2654435761L, fall(flake)); }

    /** How many sprinkles may start at this moment: few, then many in the middle, then few. */
    static int allowed(long startMs) {
        if (startMs < 0 || startMs >= SPAN_MS) return 0;
        double swell = Math.sin(Math.PI * startMs / SPAN_MS);
        return FEWEST + (int) Math.round((MOST - FEWEST) * swell * swell);
    }

    /** When the fall this sprinkle is in at {@code nowMs} began, or -1 when it is not falling. */
    static long started(int flake, long nowMs) {
        long fall = fall(flake);
        long start = Math.floorDiv(nowMs + offset(flake), fall) * fall - offset(flake);
        return nowMs >= 0 && start >= 0 && flake < allowed(start) ? start : -1;
    }

    /** The row a falling sprinkle is in, from -1 (just above the card) to {@code rows} (just below it). */
    static int row(int flake, long nowMs, int rows) {
        long start = started(flake, nowMs);
        return (int) ((nowMs - start) * (rows + 2) / fall(flake)) - 1;
    }

    /** Its column: one place per fall, with a step to the side every third row. */
    static int column(int flake, long nowMs, int rows, int columns) {
        long start = started(flake, nowMs);
        int base = (int) Math.floorMod((start / 97 + 1) * 31L + flake * 7919L, (long) Math.max(1, columns));
        int sway = Math.floorMod(row(flake, nowMs, rows) / 3 + flake, 3) - 1;
        return Math.max(0, Math.min(Math.max(1, columns) - 1, base + sway));
    }

    /** Which of the theme's sprinkle colours it has, for as many as there are. */
    static int colour(int flake, int colours) { return Math.floorMod(flake * 5 + flake / 3, Math.max(1, colours)); }

    /** Nothing falls any more: every sprinkle that started has reached the bottom. */
    static boolean over(long nowMs) { return nowMs >= SPAN_MS + FALL_MS + 6 * 450L; }
}
