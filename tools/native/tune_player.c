/*
 * Plays the app's sample music on the speaker's ultra-low-latency path.
 *
 * Android gives that path only to a stream opened through AAudio in low-latency mode, which
 * Java cannot ask for, so this small library does it for TunePlayer.java. It holds one stream.
 * The samples come from Tune.java and are played round and round by AAudio's own thread until
 * stop is called. Nothing here reads or changes the Speaker EQ.
 *
 * Built by tools/build_tune_native.py with the Android NDK.
 */
#include <aaudio/AAudio.h>
#include <jni.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHANNELS 2

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static AAudioStream *stream;            /* Guarded by lock. */
static char summary[192];               /* Guarded by lock. */
/* The tune is kept for the life of the process: a callback of a stream that is being closed
   may still be reading it, and it is the same tune every time. A silent start passes the same
   tune with silent set, so silence is never kept in its place. */
static int16_t *tune;
static int32_t tune_frames;
static _Atomic int32_t position;
static atomic_int lost;
/* Silence without closing: a stream must not be closed while the Speaker EQ is being written to it. */
static atomic_int silent;

static aaudio_data_callback_result_t fill(AAudioStream *from, void *unused, void *audio, int32_t frames) {
    (void) from;
    (void) unused;
    int16_t *out = audio;
    int32_t at = atomic_load_explicit(&position, memory_order_relaxed);
    if (at < 0 || at >= tune_frames) at = 0;
    while (frames > 0) {
        int32_t run = tune_frames - at < frames ? tune_frames - at : frames;
        if (atomic_load_explicit(&silent, memory_order_relaxed)) memset(out, 0, (size_t) run * CHANNELS * sizeof(int16_t));
        else memcpy(out, tune + (size_t) at * CHANNELS, (size_t) run * CHANNELS * sizeof(int16_t));
        out += (size_t) run * CHANNELS;
        frames -= run;
        at += run;
        if (at == tune_frames) at = 0;
    }
    atomic_store_explicit(&position, at, memory_order_relaxed);
    return AAUDIO_CALLBACK_RESULT_CONTINUE;
}

/* The output went away under the stream, for instance when headphones were plugged in. */
static void failed(AAudioStream *from, void *unused, aaudio_result_t error) {
    (void) from;
    (void) unused;
    (void) error;
    atomic_store(&lost, 1);
}

static void close_locked(void) {
    if (stream == NULL) return;
    AAudioStream_requestStop(stream);
    AAudioStream_close(stream);
    stream = NULL;
}

static jint start_locked(JNIEnv *env, jshortArray samples, jint frames, jint rate, jboolean muted) {
    close_locked();
    summary[0] = 0;
    if (tune == NULL || tune_frames != frames) {
        /* A different tune: the old one is left where it is, for the reason given above. */
        int16_t *copy = malloc((size_t) frames * CHANNELS * sizeof(int16_t));
        if (copy == NULL) return AAUDIO_ERROR_NO_MEMORY;
        (*env)->GetShortArrayRegion(env, samples, 0, frames * CHANNELS, copy);
        if ((*env)->ExceptionCheck(env)) {
            free(copy);
            return AAUDIO_ERROR_ILLEGAL_ARGUMENT;
        }
        tune = copy;
        tune_frames = frames;
    }
    AAudioStreamBuilder *builder = NULL;
    aaudio_result_t result = AAudio_createStreamBuilder(&builder);
    if (result != AAUDIO_OK) return result;
    AAudioStreamBuilder_setDirection(builder, AAUDIO_DIRECTION_OUTPUT);
    AAudioStreamBuilder_setSampleRate(builder, rate);
    AAudioStreamBuilder_setChannelCount(builder, CHANNELS);
    AAudioStreamBuilder_setFormat(builder, AAUDIO_FORMAT_PCM_I16);
    /* Shared, so that a game started meanwhile is not refused the path. */
    AAudioStreamBuilder_setSharingMode(builder, AAUDIO_SHARING_MODE_SHARED);
    AAudioStreamBuilder_setPerformanceMode(builder, AAUDIO_PERFORMANCE_MODE_LOW_LATENCY);
    AAudioStreamBuilder_setDataCallback(builder, fill, NULL);
    AAudioStreamBuilder_setErrorCallback(builder, failed, NULL);
    if (__builtin_available(android 28, *)) {
        AAudioStreamBuilder_setUsage(builder, AAUDIO_USAGE_GAME);
        AAudioStreamBuilder_setContentType(builder, AAUDIO_CONTENT_TYPE_SONIFICATION);
    }
    AAudioStream *opened = NULL;
    result = AAudioStreamBuilder_openStream(builder, &opened);
    AAudioStreamBuilder_delete(builder);
    if (result != AAUDIO_OK) return result;
    /* The callback copies 16-bit stereo and nothing else. */
    if (AAudioStream_getFormat(opened) != AAUDIO_FORMAT_PCM_I16 || AAudioStream_getChannelCount(opened) != CHANNELS
            || AAudioStream_getSampleRate(opened) != rate) {
        AAudioStream_close(opened);
        return AAUDIO_ERROR_INVALID_FORMAT;
    }
    atomic_store(&position, 0);
    atomic_store(&lost, 0);
    atomic_store(&silent, muted ? 1 : 0);
    result = AAudioStream_requestStart(opened);
    if (result != AAUDIO_OK) {
        AAudioStream_close(opened);
        return result;
    }
    stream = opened;
    snprintf(summary, sizeof summary, "aaudio performance=%d sharing=%d rate=%d burst=%d capacity=%d device=%d",
             (int) AAudioStream_getPerformanceMode(opened), (int) AAudioStream_getSharingMode(opened),
             (int) AAudioStream_getSampleRate(opened), (int) AAudioStream_getFramesPerBurst(opened),
             (int) AAudioStream_getBufferCapacityInFrames(opened), (int) AAudioStream_getDeviceId(opened));
    return AAUDIO_OK;
}

/* Starts the loop. Returns 0, or the negative AAudio error. */
JNIEXPORT jint JNICALL Java_dev_dmgaudio_fix_TuneNative_start(JNIEnv *env, jclass type, jshortArray samples,
                                                               jint frames, jint rate, jboolean muted) {
    (void) type;
    if (samples == NULL || frames <= 0 || frames > (1 << 24) || rate <= 0
            || (*env)->GetArrayLength(env, samples) != frames * CHANNELS) return AAUDIO_ERROR_ILLEGAL_ARGUMENT;
    pthread_mutex_lock(&lock);
    jint result = start_locked(env, samples, frames, rate, muted);
    pthread_mutex_unlock(&lock);
    return result;
}

JNIEXPORT void JNICALL Java_dev_dmgaudio_fix_TuneNative_stop(JNIEnv *env, jclass type) {
    (void) env;
    (void) type;
    pthread_mutex_lock(&lock);
    close_locked();
    pthread_mutex_unlock(&lock);
}

/* Plays silence (true) or the tune again (false); the stream stays open either way. */
JNIEXPORT void JNICALL Java_dev_dmgaudio_fix_TuneNative_mute(JNIEnv *env, jclass type, jboolean value) {
    (void) env;
    (void) type;
    atomic_store(&silent, value ? 1 : 0);
}

/* True while the stream is open and still has its output. */
JNIEXPORT jboolean JNICALL Java_dev_dmgaudio_fix_TuneNative_alive(JNIEnv *env, jclass type) {
    (void) env;
    (void) type;
    pthread_mutex_lock(&lock);
    jboolean alive = JNI_FALSE;
    if (stream != NULL && !atomic_load(&lost)) {
        aaudio_stream_state_t state = AAudioStream_getState(stream);
        alive = state == AAUDIO_STREAM_STATE_STARTING || state == AAUDIO_STREAM_STATE_STARTED;
    }
    pthread_mutex_unlock(&lock);
    return alive;
}

/* What Android gave the stream, for the diagnostics report. */
JNIEXPORT jstring JNICALL Java_dev_dmgaudio_fix_TuneNative_describe(JNIEnv *env, jclass type) {
    (void) type;
    char copy[sizeof summary];
    pthread_mutex_lock(&lock);
    memcpy(copy, summary, sizeof copy);
    pthread_mutex_unlock(&lock);
    return (*env)->NewStringUTF(env, copy);
}
