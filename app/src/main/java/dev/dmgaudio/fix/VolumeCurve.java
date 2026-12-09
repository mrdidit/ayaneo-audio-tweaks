package dev.dmgaudio.fix;

/**
 * Keep shape for the custom volume curve editor. No Android, so the tests run it on the PC.
 *
 * Levels are in quarter decibels and rise strictly from the first step to the last. The first
 * and the last step are the anchors. Moving one step rescales the steps between it and each
 * anchor in proportion, so the curve keeps its shape: lowering the top step by some decibels
 * lowers every step above the first by its share of that, and the first step stays where it is.
 */
final class VolumeCurve {
    private VolumeCurve() { }

    /** The lowest and highest level a step can take with Keep shape on, leaving a quarter decibel per step. */
    static int lowest(int[] base, int step, int floor) {
        return step == 0 ? floor : base[0] + step;
    }

    static int highest(int[] base, int step) {
        int last = base.length - 1;
        return step == last ? 0 : base[last] - (last - step);
    }

    /**
     * The curve after step {@code step} of {@code base} moves to {@code wanted}. base is the curve
     * as it was when this step was picked up, so repeated small moves do not add up rounding.
     */
    static int[] reshape(int[] base, int step, int wanted, int floor) {
        int last = base.length - 1;
        int[] result = base.clone();
        if (last < 1 || step < 0 || step > last) return result;
        wanted = Math.max(lowest(base, step, floor), Math.min(highest(base, step), wanted));
        result[step] = wanted;
        // Below the step: from the first step, which stays, to the step's new level.
        for (int index = 1; index < step; index++) {
            result[index] = scale(base[index], base[0], base[step], result[0], wanted);
        }
        // Above it: from the step's new level to the last step, which stays.
        for (int index = Math.max(1, step + 1); index < last; index++) {
            result[index] = scale(base[index], base[step], base[last], wanted, result[last]);
        }
        // Rounding may let two neighbours meet: keep a quarter decibel between them, anchors fixed.
        for (int index = 1; index < last; index++) {
            if (index != step) result[index] = Math.max(result[index], result[index - 1] + 1);
        }
        for (int index = last - 1; index > 0; index--) {
            if (index != step) result[index] = Math.min(result[index], result[index + 1] - 1);
        }
        return result;
    }

    private static int scale(int value, int from, int to, int newFrom, int newTo) {
        if (to == from) return newFrom;
        return (int) Math.round(newFrom + (value - from) * (double) (newTo - newFrom) / (to - from));
    }
}
