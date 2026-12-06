package dev.dmgaudio.fix;

/**
 * The sample music for listening to the Speaker EQ without starting a game or a player.
 *
 * It is made here from numbers, in the manner of 1990s sound-card music: a two-operator FM bass
 * with a sine under it, an FM electric piano, an FM lead with an echo, a bell arpeggio and drums.
 * The tune is the app's own. It is eight bars in A minor that loop without a seam, and it is
 * written so that every band of the equaliser has something to work on: the bass line and the
 * kick sit at 41 to 130 Hz, the piano and lead in the middle, the bells and hi-hats at the top.
 *
 * This class is plain Java with no Android in it, so the test suite renders the same samples.
 */
final class Tune {
    static final int RATE = 48000;
    /** One sixteenth note, in samples: 112.5 beats a minute. */
    private static final int STEP = 6400;
    private static final int BAR = 16;
    private static final int BARS = 8;
    /** Length of the loop in frames; a frame is one left and one right sample. */
    static final int FRAMES = STEP * BAR * BARS;
    /** The loudest sample, as a fraction of full scale: room for the equaliser to boost. */
    static final double PEAK = 0.56;

    // MIDI note numbers. Chords are three notes around middle C; the bass plays the root.
    private static final int[][] CHORDS = {
            {57, 60, 64}, {53, 57, 60}, {55, 60, 64}, {55, 59, 62},   // Am  F  C  G
            {57, 60, 64}, {53, 57, 60}, {57, 62, 65}, {56, 59, 64}};  // Am  F  Dm E
    private static final int[] ROOTS = {33, 29, 36, 31, 33, 29, 38, 28};
    // Step in the bar, length in steps, semitones above the root.
    private static final int[][] BASS = {
            {0, 2, 0}, {3, 1, 0}, {4, 2, 12}, {6, 2, 0}, {8, 2, 0}, {10, 1, 12}, {11, 1, 0}, {12, 2, 7}, {14, 2, 12}};
    private static final int[] STABS = {0, 3, 6, 10, 12};
    // The melody: step in the bar, length in steps, note.
    private static final int[][][] LEAD = {
            {{0, 3, 76}, {3, 3, 81}, {6, 2, 79}, {8, 4, 76}, {12, 2, 72}, {14, 2, 74}},
            {{0, 6, 72}, {6, 2, 69}, {8, 3, 72}, {11, 3, 77}, {14, 2, 76}},
            {{0, 3, 79}, {3, 3, 76}, {6, 2, 72}, {8, 4, 74}, {12, 4, 76}},
            {{0, 6, 74}, {6, 2, 71}, {8, 2, 74}, {10, 2, 79}, {12, 4, 74}},
            {{0, 3, 81}, {3, 3, 84}, {6, 2, 81}, {8, 2, 79}, {10, 2, 76}, {12, 2, 79}, {14, 2, 81}},
            {{0, 4, 77}, {4, 2, 81}, {6, 2, 84}, {8, 6, 81}, {14, 2, 77}},
            {{0, 3, 77}, {3, 3, 74}, {6, 2, 77}, {8, 4, 81}, {12, 2, 79}, {14, 2, 77}},
            {{0, 6, 76}, {6, 2, 80}, {8, 4, 83}, {12, 2, 80}, {14, 2, 76}}};
    private static final int[] KICKS = {0, 7, 8, 14};
    private static final int[] SNARES = {4, 12};

    /**
     * What the tune is raised by on the Media path. The factory tuning of the Pocket DMG plays
     * that path below the others: its calibration has a -4 dB gain block there, and a -6 dB
     * pregain in its filter stage, that Primary and ULL do not have. The 4 dB are given back
     * here; more would leave no room under full scale. Not used once the Media volume tweak
     * has removed both reductions.
     */
    static final double MEDIA_GAIN_DB = 4.0;

    private Tune() { }

    /** A copy of the samples, louder by so many decibels. Nothing is pushed past full scale. */
    static short[] louder(short[] samples, double decibels) {
        double gain = Math.pow(10, decibels / 20);
        short[] copy = new short[samples.length];
        for (int index = 0; index < samples.length; index++) {
            copy[index] = (short) Math.max(-32767, Math.min(32767, Math.round(samples[index] * gain)));
        }
        return copy;
    }

    private static double hertz(int note) { return 440 * Math.pow(2, (note - 69) / 12.0); }

    /** The loop as 16-bit samples, left and right in turn. The same every time. */
    static short[] render() {
        double[] left = new double[FRAMES], right = new double[FRAMES];
        int[] noise = {625341585};
        for (int bar = 0; bar < BARS; bar++) {
            int start = bar * BAR * STEP;
            for (int[] note : BASS) bass(left, right, start + note[0] * STEP, note[1] * STEP, hertz(ROOTS[bar] + note[2]));
            for (int stab : STABS) {
                for (int voice = 0; voice < 3; voice++) {
                    piano(left, right, start + stab * STEP, hertz(CHORDS[bar][voice]), voice);
                }
            }
            for (int[] note : LEAD[bar]) lead(left, right, start + note[0] * STEP, note[1] * STEP, hertz(note[2]));
            // Bells two octaves above the chord: every other sixteenth at first, all of them in the second half.
            for (int step = 0; step < BAR; step += bar < 4 ? 2 : 1) {
                int[] order = {0, 1, 2, 1};
                bell(left, right, start + step * STEP, hertz(CHORDS[bar][order[step % 4]] + 24), step % 4 < 2);
            }
            for (int kick : KICKS) kick(left, right, start + kick * STEP);
            // One more kick leads into the repeat.
            if (bar == BARS - 1) kick(left, right, start + 15 * STEP);
            for (int snare : SNARES) snare(left, right, start + snare * STEP, noise);
            for (int step = 0; step < BAR; step += 2) hat(left, right, start + step * STEP, step % 4 == 2 ? .9 : .55, .022, noise);
            hat(left, right, start + 14 * STEP + STEP, .5, .09, noise); // An open one before the bar line.
        }
        double loudest = 1e-9;
        for (int index = 0; index < FRAMES; index++) {
            loudest = Math.max(loudest, Math.max(Math.abs(left[index]), Math.abs(right[index])));
        }
        short[] samples = new short[FRAMES * 2];
        double scale = PEAK * 32767 / loudest;
        for (int index = 0; index < FRAMES; index++) {
            samples[index * 2] = (short) Math.round(left[index] * scale);
            samples[index * 2 + 1] = (short) Math.round(right[index] * scale);
        }
        return samples;
    }

    /** Adds one sample; what runs past the end comes round to the beginning, so the loop has no seam. */
    private static void add(double[] left, double[] right, int at, double value, double pan) {
        int index = at % FRAMES;
        left[index] += value * Math.min(1, 1 - pan);
        right[index] += value * Math.min(1, 1 + pan);
    }

    private static double edge(int index, int length, int attack, int release) {
        return Math.min(1, Math.min(index / (double) attack, (length - 1 - index) / (double) release));
    }

    private static void bass(double[] left, double[] right, int at, int length, double hertz) {
        int sounding = length - STEP / 5; // A short gap between notes keeps the line bouncing.
        for (int index = 0; index < sounding; index++) {
            double time = index / (double) RATE, turn = 2 * Math.PI * hertz * time;
            double bite = 0.6 + 2.6 * Math.exp(-time / 0.07);
            double tone = 0.30 * Math.sin(turn + bite * Math.sin(turn)) + 0.17 * Math.sin(turn);
            add(left, right, at + index, tone * edge(index, sounding, 96, 720) * (0.75 + 0.25 * Math.exp(-time / 0.2)), 0);
        }
    }

    private static void piano(double[] left, double[] right, int at, double hertz, int voice) {
        int length = STEP * 5;
        double pan = (voice - 1) * 0.35;
        for (int index = 0; index < length; index++) {
            double time = index / (double) RATE, turn = 2 * Math.PI * hertz * time;
            double tine = 1.4 * Math.exp(-time / 0.25);
            double tone = Math.sin(turn + tine * Math.sin(turn) + 0.6 * Math.exp(-time / 0.05) * Math.sin(14 * turn));
            add(left, right, at + index, 0.095 * tone * Math.exp(-time / 0.32) * edge(index, length, 48, 2400), pan);
        }
    }

    private static void lead(double[] left, double[] right, int at, int length, double hertz) {
        int sounding = length - STEP / 8;
        double phase = 0;
        for (int index = 0; index < sounding; index++) {
            double time = index / (double) RATE;
            // The vibrato comes in once a note has been held for a moment.
            double waver = 1 + 0.004 * Math.min(1, Math.max(0, (time - 0.16) / 0.15)) * Math.sin(2 * Math.PI * 5.6 * time);
            phase += 2 * Math.PI * hertz * waver / RATE;
            double tone = Math.sin(phase + (1.3 + 0.9 * Math.exp(-time / 0.1)) * Math.sin(2 * phase));
            double value = 0.15 * tone * edge(index, sounding, 240, 1900);
            add(left, right, at + index, value, 0);
            // Two echoes, three sixteenths apart, one to each side.
            add(left, right, at + index + 3 * STEP, value * 0.30, -0.6);
            add(left, right, at + index + 6 * STEP, value * 0.12, 0.6);
        }
    }

    private static void bell(double[] left, double[] right, int at, double hertz, boolean leftSide) {
        int length = STEP * 3;
        for (int index = 0; index < length; index++) {
            double time = index / (double) RATE, turn = 2 * Math.PI * hertz * time;
            double tone = Math.sin(turn + 1.8 * Math.exp(-time / 0.12) * Math.sin(3.5 * turn));
            add(left, right, at + index, 0.07 * tone * Math.exp(-time / 0.11) * edge(index, length, 24, 1200), leftSide ? -0.5 : 0.5);
        }
    }

    private static void kick(double[] left, double[] right, int at) {
        int length = RATE * 3 / 10;
        double phase = 0;
        for (int index = 0; index < length; index++) {
            double time = index / (double) RATE;
            phase += 2 * Math.PI * (46 + 120 * Math.exp(-time / 0.028)) / RATE;
            add(left, right, at + index, 0.42 * Math.sin(phase) * Math.exp(-time / 0.11) * edge(index, length, 24, 1400), 0);
        }
    }

    private static double hiss(int[] noise) {
        noise[0] = noise[0] * 1664525 + 1013904223;
        return (noise[0] >> 8) / 8388608.0;
    }

    private static void snare(double[] left, double[] right, int at, int[] noise) {
        int length = RATE / 5;
        double before = 0;
        for (int index = 0; index < length; index++) {
            double time = index / (double) RATE, now = hiss(noise);
            double rattle = 0.6 * now - 0.4 * before; // Less of the lowest noise.
            before = now;
            double value = 0.30 * rattle * Math.exp(-time / 0.07) + 0.16 * Math.sin(2 * Math.PI * 186 * time) * Math.exp(-time / 0.045);
            add(left, right, at + index, value * edge(index, length, 12, 900), 0.1);
        }
    }

    private static void hat(double[] left, double[] right, int at, double level, double decay, int[] noise) {
        int length = (int) (RATE * decay * 5);
        double before = 0, earlier = 0;
        for (int index = 0; index < length; index++) {
            double time = index / (double) RATE, now = hiss(noise);
            double sizzle = now - 2 * before + earlier; // Only the top of the noise.
            earlier = before;
            before = now;
            add(left, right, at + index, 0.075 * level * sizzle * Math.exp(-time / decay) * edge(index, length, 6, 300), 0.3);
        }
    }
}
