package dev.dmgaudio.fix;

/**
 * The response of the ten speaker EQ bands, from the filter shapes the native
 * helper writes (RBJ low shelf, eight peaks with Q 0.7, high shelf, at the
 * 48 kHz speaker rate). Plain Java, so the test suite runs the same numbers.
 */
final class EqResponse {
    static final double[] FREQUENCIES = {31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000};
    static final double SAMPLE_RATE = 48000;
    /** The Curve peak sweep: from 1 Hz to just below half the speaker rate. */
    private static final double SWEEP_LOW = 1, SWEEP_HIGH = 23990;
    private static final int SWEEP_POINTS = 2400;

    private EqResponse() { }

    /** Normalised b0, b1, b2, a1, a2 for one band, as in tools/eq_generate_fixtures.py. */
    static double[] design(int band, double gainDb) {
        double a = Math.pow(10, gainDb / 40);
        double omega = 2 * Math.PI * FREQUENCIES[band] / SAMPLE_RATE;
        double c = Math.cos(omega);
        double[] b;
        double[] den;
        if (band > 0 && band < FREQUENCIES.length - 1) {
            double alpha = Math.sin(omega) / (2 * .7);
            b = new double[]{1 + alpha * a, -2 * c, 1 - alpha * a};
            den = new double[]{1 + alpha / a, -2 * c, 1 - alpha / a};
        } else {
            double alpha = Math.sin(omega) / Math.sqrt(2);
            double beta = 2 * Math.sqrt(a) * alpha;
            if (band == 0) {
                b = new double[]{a * ((a + 1) - (a - 1) * c + beta), 2 * a * ((a - 1) - (a + 1) * c),
                        a * ((a + 1) - (a - 1) * c - beta)};
                den = new double[]{(a + 1) + (a - 1) * c + beta, -2 * ((a - 1) + (a + 1) * c),
                        (a + 1) + (a - 1) * c - beta};
            } else {
                b = new double[]{a * ((a + 1) + (a - 1) * c + beta), -2 * a * ((a - 1) + (a + 1) * c),
                        a * ((a + 1) + (a - 1) * c - beta)};
                den = new double[]{(a + 1) - (a - 1) * c + beta, 2 * ((a - 1) - (a + 1) * c),
                        (a + 1) - (a - 1) * c - beta};
            }
        }
        return new double[]{b[0] / den[0], b[1] / den[0], b[2] / den[0], den[1] / den[0], den[2] / den[0]};
    }

    /** Gain in decibels of one designed band at a frequency. */
    static double gainDb(double[] c, double frequency) {
        double w = 2 * Math.PI * frequency / SAMPLE_RATE;
        double cos1 = Math.cos(w);
        double cos2 = Math.cos(2 * w);
        double numerator = c[0] * c[0] + c[1] * c[1] + c[2] * c[2]
                + 2 * (c[0] * c[1] + c[1] * c[2]) * cos1 + 2 * c[0] * c[2] * cos2;
        double denominator = 1 + c[3] * c[3] + c[4] * c[4]
                + 2 * (c[3] + c[3] * c[4]) * cos1 + 2 * c[4] * cos2;
        return 10 * Math.log10(Math.max(1e-12, numerator / denominator));
    }

    /** The combined gain of all bands at one frequency. */
    static double totalDb(double[][] designs, double frequency) {
        double total = 0;
        for (double[] c : designs) if (c != null) total += gainDb(c, frequency);
        return total;
    }

    static double[][] designs(int[] gainsHalfDb) {
        double[][] designs = new double[FREQUENCIES.length][];
        for (int band = 0; band < FREQUENCIES.length && band < gainsHalfDb.length; band++) {
            if (gainsHalfDb[band] != 0) designs[band] = design(band, gainsHalfDb[band] / 2.0);
        }
        return designs;
    }

    /**
     * The highest point of the combined curve in decibels, 0 or more: a dense
     * logarithmic sweep, then the best point refined between its neighbours.
     */
    static double peakDb(int[] gainsHalfDb) {
        double[][] designs = designs(gainsHalfDb);
        boolean any = false;
        for (double[] c : designs) any |= c != null;
        if (!any) return 0;
        double ratio = Math.log(SWEEP_HIGH / SWEEP_LOW);
        int best = 0;
        double bestDb = -1e9;
        for (int point = 0; point < SWEEP_POINTS; point++) {
            double db = totalDb(designs, SWEEP_LOW * Math.exp(ratio * point / (SWEEP_POINTS - 1)));
            if (db > bestDb) { bestDb = db; best = point; }
        }
        // Golden-section search on log frequency between the neighbouring sweep points.
        double low = Math.log(SWEEP_LOW) + ratio * Math.max(0, best - 1) / (SWEEP_POINTS - 1);
        double high = Math.log(SWEEP_LOW) + ratio * Math.min(SWEEP_POINTS - 1, best + 1) / (SWEEP_POINTS - 1);
        double golden = (Math.sqrt(5) - 1) / 2;
        for (int step = 0; step < 60; step++) {
            double left = high - golden * (high - low), right = low + golden * (high - low);
            if (totalDb(designs, Math.exp(left)) >= totalDb(designs, Math.exp(right))) high = right; else low = left;
            bestDb = Math.max(bestDb, Math.max(totalDb(designs, Math.exp(left)), totalDb(designs, Math.exp(right))));
        }
        return Math.max(0, bestDb);
    }

    /**
     * The Curve peak preamp in half decibels, -48..0: the peak rounded up to the
     * next 0.5 dB, so the curve never rises above 0 dB. A curve that only cuts costs nothing.
     */
    static int peakCutHalfDb(int[] gainsHalfDb) {
        double peak = peakDb(gainsHalfDb);
        // A peak a hair over a half-dB step (filter rounding) does not cost another step.
        int steps = (int) Math.ceil(peak * 2 - 1e-6);
        return -Math.max(0, Math.min(48, steps));
    }
}
