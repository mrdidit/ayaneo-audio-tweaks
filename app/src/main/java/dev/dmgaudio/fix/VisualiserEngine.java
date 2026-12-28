package dev.dmgaudio.fix;

/**
 * projectM, the open MilkDrop engine, behind the app's own thin native layer (libayavis.so, from
 * tools/native/visualiser.c). projectM itself is LGPL 2.1 and stays its own library file,
 * libprojectM-4.so, built unchanged by tools/build_visualiser.py.
 *
 * Every call here runs on the thread that owns the OpenGL ES 3 context.
 */
final class VisualiserEngine {
    /** A trial: only on these device profiles, as the backend names them. */
    static final String[] TRIAL_DEVICES = {"dmg"};
    /** Stored by the app once it has seen the device, in EqPrefs.FILE; the overlay service reads it. */
    static final String TRIAL = "visualiser_trial";

    private static Boolean loaded;

    private VisualiserEngine() { }

    static boolean onTrial(String device) {
        for (String name : TRIAL_DEVICES) if (name.equals(device)) return true;
        return false;
    }

    /** False where the libraries are missing or do not load: the button is then not offered. */
    static synchronized boolean load() {
        if (loaded != null) return loaded;
        try {
            System.loadLibrary("projectM-4");
            System.loadLibrary("ayavis");
            loaded = true;
        } catch (UnsatisfiedLinkError | SecurityException missing) {
            android.util.Log.w("AudioTweaks", "Visualiser engine unavailable", missing);
            loaded = false;
        }
        return loaded;
    }

    /** 0 when the engine could not be made. */
    static native long create(int width, int height, int fps);
    static native void resize(long engine, int width, int height);
    static native void render(long engine);
    /** Mono 16-bit samples at 48 kHz. */
    static native void pcm(long engine, short[] samples, int count);
    /** The text of a .milk preset. */
    static native void preset(long engine, String text, boolean smooth);
    /** A folder of picture files that presets may name. */
    static native void textures(long engine, String folder);
    /** Pictures a second, beat sensitivity (1 is the engine's own) and the blend between presets in seconds. */
    static native void tune(long engine, int fps, float beat, double blend);
    /**
     * Mesh size and aspect correction, taken up by the next preset, and "Change on beats": how much
     * louder a beat must be (the engine's own is 2) and the shortest time between two changes.
     */
    static native void look(long engine, int meshWidth, int meshHeight, boolean aspect, boolean cuts, float cutSensitivity, double cutSeconds);
    /** Whether the engine asked for a change on a beat since the last call. */
    static native boolean cut(long engine);
    static native void destroy(long engine);
}
