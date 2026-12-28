/*
 * The app's own thin layer over libprojectM's C interface, for dev.dmgaudio.fix.VisualiserEngine.
 * projectM (LGPL 2.1) stays its own library file, libprojectM-4.so; this file only calls it.
 * Every call but pcm runs on the thread that owns the OpenGL ES context.
 */
#include <jni.h>
#include <stdbool.h>
#include <stdint.h>
#include <projectM-4/projectM.h>

#define ENGINE(handle) ((projectm_handle) (intptr_t) (handle))
#define EXPORT JNIEXPORT __attribute__((visibility("default")))

EXPORT jlong JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_create(JNIEnv *env, jclass type, jint width, jint height, jint fps) {
    (void) env; (void) type;
    projectm_handle engine = projectm_create();
    if (!engine) return 0;
    projectm_set_window_size(engine, (size_t) width, (size_t) height);
    projectm_set_fps(engine, fps);
    /* The app picks the preset; the engine never moves on by itself. */
    projectm_set_preset_locked(engine, true);
    projectm_set_hard_cut_enabled(engine, false);
    projectm_set_mesh_size(engine, 48, 32);
    /* A change of preset blends over this long. */
    projectm_set_soft_cut_duration(engine, 1.5);
    return (jlong) (intptr_t) engine;
}

EXPORT void JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_resize(JNIEnv *env, jclass type, jlong handle, jint width, jint height) {
    (void) env; (void) type;
    if (handle && width > 0 && height > 0) projectm_set_window_size(ENGINE(handle), (size_t) width, (size_t) height);
}

EXPORT void JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_render(JNIEnv *env, jclass type, jlong handle) {
    (void) env; (void) type;
    if (handle) projectm_opengl_render_frame(ENGINE(handle));
}

/* Mono 16-bit samples; called from the thread that reads the sound. */
EXPORT void JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_pcm(JNIEnv *env, jclass type, jlong handle, jshortArray samples, jint count) {
    (void) type;
    if (!handle || !samples || count <= 0 || count > (*env)->GetArrayLength(env, samples)) return;
    jshort *data = (*env)->GetShortArrayElements(env, samples, NULL);
    if (!data) return;
    projectm_pcm_add_int16(ENGINE(handle), data, (unsigned int) count, PROJECTM_MONO);
    (*env)->ReleaseShortArrayElements(env, samples, data, JNI_ABORT);
}

EXPORT void JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_preset(JNIEnv *env, jclass type, jlong handle, jstring text, jboolean smooth) {
    (void) type;
    if (!handle || !text) return;
    const char *data = (*env)->GetStringUTFChars(env, text, NULL);
    if (!data) return;
    projectm_load_preset_data(ENGINE(handle), data, smooth);
    (*env)->ReleaseStringUTFChars(env, text, data);
}

/* One folder of picture files that presets may name. */
EXPORT void JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_textures(JNIEnv *env, jclass type, jlong handle, jstring folder) {
    (void) type;
    if (!handle || !folder) return;
    const char *path = (*env)->GetStringUTFChars(env, folder, NULL);
    if (!path) return;
    const char *paths[1] = {path};
    projectm_set_texture_search_paths(ENGINE(handle), paths, 1);
    (*env)->ReleaseStringUTFChars(env, folder, path);
}

/* The user's settings, which may change while it runs. */
EXPORT void JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_tune(JNIEnv *env, jclass type, jlong handle, jint fps, jfloat beat, jdouble blend) {
    (void) env; (void) type;
    if (!handle) return;
    projectm_set_fps(ENGINE(handle), fps);
    projectm_set_beat_sensitivity(ENGINE(handle), beat);
    projectm_set_soft_cut_duration(ENGINE(handle), blend > 0 ? blend : 0.1);
}

/* The engine asks for a new preset on a strong beat; the app, which picks every preset, is told at its next look. */
static volatile int cut_asked;

static void switch_asked(bool is_hard_cut, void *user_data) {
    (void) user_data;
    if (is_hard_cut) cut_asked = 1;
}

/*
 * The picture's settings: mesh size and aspect correction (both taken up by the next preset), and
 * "Change on beats". With that off the preset stays locked, as before. With it on the engine may
 * ask on a beat, never by its own timer (a year), and no sooner than `seconds` after a change.
 */
EXPORT void JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_look(JNIEnv *env, jclass type, jlong handle, jint mesh_width, jint mesh_height,
                                                                jboolean aspect, jboolean cuts, jfloat sensitivity, jdouble seconds) {
    (void) env; (void) type;
    if (!handle || mesh_width < 8 || mesh_height < 8) return;
    projectm_set_mesh_size(ENGINE(handle), (size_t) mesh_width, (size_t) mesh_height);
    projectm_set_aspect_correction(ENGINE(handle), aspect);
    projectm_set_preset_switch_requested_event_callback(ENGINE(handle), switch_asked, NULL);
    projectm_set_preset_duration(ENGINE(handle), 31536000.0);
    projectm_set_hard_cut_sensitivity(ENGINE(handle), sensitivity);
    projectm_set_hard_cut_duration(ENGINE(handle), seconds);
    projectm_set_hard_cut_enabled(ENGINE(handle), cuts);
    projectm_set_preset_locked(ENGINE(handle), !cuts);
    cut_asked = 0;
}

/* Whether the engine asked for a change on a beat since the last call. */
EXPORT jboolean JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_cut(JNIEnv *env, jclass type, jlong handle) {
    (void) env; (void) type; (void) handle;
    int asked = cut_asked;
    cut_asked = 0;
    return asked != 0;
}

EXPORT void JNICALL Java_dev_dmgaudio_fix_VisualiserEngine_destroy(JNIEnv *env, jclass type, jlong handle) {
    (void) env; (void) type;
    if (handle) projectm_destroy(ENGINE(handle));
}
