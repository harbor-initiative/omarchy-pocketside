// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
// pocketside-camera: the phone's camera for PipeWire. Standard input carries frames: one kind byte, a 4-byte
// big-endian length, the body. V: one H.264 packet, a settings packet or one whole picture.
// N: a new stream, decoder and picture forgotten. T: one byte 0..3, quarter turns clockwise. D: dark until the
// next V after an N. Pictures are decoded on the graphics chip and kept as upright YUY2 in memory, so a turn can
// be made again without decoding; the turn and the fit into 1280x720 happen in the one copy into PipeWire's buffer.
// Standard output: one line per event, flushed by each write, never waits for a reader. No file is ever written.
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <time.h>
#include <unistd.h>
#include <pipewire/pipewire.h>
#include <spa/param/video/format-utils.h>
#include <spa/param/buffers.h>
#include <libavcodec/avcodec.h>
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersink.h>
#include <libavfilter/buffersrc.h>
#include <libavutil/hwcontext.h>
#include <libavutil/opt.h>
#include <va/va.h>
#include <va/va_drm.h>

enum {
  W = 1280, H = 720, STRIDE = W * 2, SIZE = STRIDE * H,
  MAX_BODY = 4 << 20,                   // a body longer than this ends the program
  BEAT_MS = 33,                         // housekeeping and the dark picture's 30 a second while looked at
  LIVE_MS = 1000,                       // dark after this long without a picture
  STATS_MS = 10000,
  ASKED_MS = 300,                       // dark for this long before a signal ends the program
  STUCK_MS = 500,                       // a buffer that a client keeps longer than this is taken back
  DARK_Y = 24, DARK_C = 128,            // the one dark grey, everywhere
};

static struct {
  struct pw_main_loop *loop; struct pw_context *ctx; struct pw_core *core; struct pw_stream *stream;
  struct spa_hook core_hook, stream_hook;
  struct spa_source *in, *beat, *again;
  bool quit, ending, looked, live, stopped, chip_said, chip_bad;
  int code, turn;
  int64_t last, kick_t, stats_t;                       // kick_t: when the driver was last triggered
  int64_t end_t, unlooked_t, asked;                    // end of input; the last client let go; a signal asked to end
  long decoded, sent, dropped;
  // input frame being read
  int stage, hn; uint8_t head[5];
  char kind; uint32_t len, got; uint8_t turn_byte; AVPacket *pkt;
  // decoder and pictures
  AVBufferRef *chip; AVCodecContext *dec;
  AVFilterGraph *graph; AVFilterContext *src, *sink; int in_w, in_h, in_odd;
  AVFrame *recv, *raw, *pic;            // raw: newest decoded picture, on the chip; pic: last one, upright, in memory
  bool fresh;                           // raw is not yet in pic
  // PipeWire's buffers, each with its count of clients that read it and when it was last free for a picture
  struct { struct pw_buffer *b; struct spa_meta_busy *busy; int64_t seen; } buf[16]; int bufs;
} c;
enum { HEAD, BODY };

static int64_t now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000LL + t.tv_nsec / 1000000; }

// One line on standard output. The descriptor is non-blocking: a reader that is gone or slow misses the line.
static void say(const char *fmt, ...) {
  char b[128]; va_list ap; va_start(ap, fmt);
  int n = vsnprintf(b, sizeof b - 1, fmt, ap); va_end(ap);
  if (n < 0) return;
  if (n > (int)sizeof b - 2) n = sizeof b - 2;
  b[n] = '\n'; (void)!write(1, b, n + 1);
}
static void finish(int code) {
  if (!c.quit) { c.quit = true; c.code = code; }
  if (c.loop) pw_main_loop_quit(c.loop);
}
static void bad_input(void) { say("bad input"); finish(4); }
static void chip_no(void) { if (!c.chip_said) { c.chip_said = true; say("chip no"); } }
static void set_live(bool on) { if (c.live != on) { c.live = on; say(on ? "live" : "dark"); } }
static void kick(void) {
  if (c.looked && c.stream && pw_stream_is_driving(c.stream)) { c.kick_t = now(); pw_stream_trigger_process(c.stream); }
}

// ---- decoder ----
static enum AVPixelFormat pick(AVCodecContext *x, const enum AVPixelFormat *f) {
  (void)x;
  for (; *f != AV_PIX_FMT_NONE; f++) if (*f == AV_PIX_FMT_VAAPI) return *f;
  c.chip_bad = true; return AV_PIX_FMT_NONE;
}
static bool open_decoder(void) {
  if (!c.chip && av_hwdevice_ctx_create(&c.chip, AV_HWDEVICE_TYPE_VAAPI, NULL, NULL, 0) < 0) return false;
  const AVCodec *k = avcodec_find_decoder(AV_CODEC_ID_H264);
  if (!k) return false;
  c.dec = avcodec_alloc_context3(k); if (!c.dec) return false;
  c.dec->hw_device_ctx = av_buffer_ref(c.chip); c.dec->get_format = pick;
  c.dec->flags |= AV_CODEC_FLAG_LOW_DELAY; c.dec->thread_count = 1;
  if (avcodec_open2(c.dec, k, NULL) < 0) { avcodec_free_context(&c.dec); return false; }
  return true;
}
static void close_decoder(void) {
  avfilter_graph_free(&c.graph); c.src = c.sink = NULL; c.in_w = c.in_h = 0;
  avcodec_free_context(&c.dec);
}

// Decoded pictures are scaled on the chip to the size at which they go out (even sizes) and copied to memory as
// YUY2. For a quarter turn that is the size which fits once it is turned: less to copy, and no pixel is left out by
// the turn itself, so small print stays readable.
static bool open_graph(const AVFrame *f) {
  if (f->width <= 0 || f->height <= 0) return false;
  avfilter_graph_free(&c.graph); c.src = c.sink = NULL;
  c.graph = avfilter_graph_alloc(); if (!c.graph) return false;
  c.in_w = f->width; c.in_h = f->height;
  c.in_odd = c.turn & 1;
  const int bw = c.in_odd ? H : W, bh = c.in_odd ? W : H;      // the room there is, before the turn
  int w = bw, h = bh;
  if ((int64_t)f->width * bh > (int64_t)f->height * bw) h = (int)((int64_t)f->height * bw / f->width) & ~1;
  else w = (int)((int64_t)f->width * bh / f->height) & ~1;
  if (w < 2 || h < 2) return false;
  c.src = avfilter_graph_alloc_filter(c.graph, avfilter_get_by_name("buffer"), "in");
  if (!c.src) return false;
  AVBufferSrcParameters *p = av_buffersrc_parameters_alloc();
  if (!p) return false;
  p->format = f->format; p->width = f->width; p->height = f->height; p->time_base = (AVRational){1, 1000};
  p->hw_frames_ctx = f->hw_frames_ctx;
  int r = av_buffersrc_parameters_set(c.src, p); av_free(p);
  if (r < 0 || avfilter_init_str(c.src, NULL) < 0) return false;
  if (avfilter_graph_create_filter(&c.sink, avfilter_get_by_name("buffersink"), "out", NULL, NULL, c.graph) < 0) return false;
  AVFilterInOut *o = avfilter_inout_alloc(), *i = avfilter_inout_alloc();
  if (!o || !i) { avfilter_inout_free(&o); avfilter_inout_free(&i); return false; }
  o->name = av_strdup("in"); o->filter_ctx = c.src; o->pad_idx = 0; o->next = NULL;
  i->name = av_strdup("out"); i->filter_ctx = c.sink; i->pad_idx = 0; i->next = NULL;
  char how[200];
  snprintf(how, sizeof how, "scale_vaapi=w=%d:h=%d:format=yuyv422%s,hwdownload,format=yuyv422", w, h,
    w == f->width && h == f->height ? "" : ":mode=hq");      // hq: thin strokes of letters stay whole when it shrinks
  bool ok = avfilter_graph_parse_ptr(c.graph, how, &i, &o, NULL) >= 0 && avfilter_graph_config(c.graph, NULL) >= 0;
  avfilter_inout_free(&i); avfilter_inout_free(&o);
  return ok;
}
// newest decoded picture -> upright YUY2 in c.pic
static bool convert(void) {
  if (!c.graph || c.raw->width != c.in_w || c.raw->height != c.in_h || (c.turn & 1) != c.in_odd) {
    if (!open_graph(c.raw)) { avfilter_graph_free(&c.graph); c.src = c.sink = NULL; return false; }   // tried anew at the next
  }
  if (av_buffersrc_add_frame_flags(c.src, c.raw, AV_BUFFERSRC_FLAG_KEEP_REF) < 0) return false;
  av_frame_unref(c.pic);
  if (av_buffersink_get_frame(c.sink, c.pic) < 0) return false;
  c.fresh = false;
  return true;
}

// Pictures that came out of the decoder. Only the newest is kept; the one before it is dropped unless it went out.
static void drain(void) {
  for (;;) {
    if (avcodec_receive_frame(c.dec, c.recv) < 0) { av_frame_unref(c.recv); break; }
    if (c.stopped) { av_frame_unref(c.recv); continue; }
    c.decoded++;
    if (c.fresh) c.dropped++;
    av_frame_unref(c.raw); av_frame_move_ref(c.raw, c.recv);
    c.fresh = true; c.last = now();
    set_live(true);
    kick();
  }
}
// A whole packet goes to the decoder as it is: no parser. A settings packet (SPS, PPS) gets no picture and is
// kept by the decoder for the picture after it.
static void decode_packet(AVPacket *p) {
  if (c.stopped) return;
  if (!c.dec) {
    if (c.chip_said) return;                       // the chip failed: nothing more is tried until an N
    c.chip_bad = false;
    if (!open_decoder()) { chip_no(); return; }
  }
  for (int tries = 0; tries < 8; tries++) {
    int r = avcodec_send_packet(c.dec, p);
    drain();
    if (r != AVERROR(EAGAIN)) break;               // EAGAIN: the pictures had to come out first; send again
  }
  if (c.chip_bad) chip_no();
}

// ---- pictures out ----
static void dark(uint8_t *d) {                       // the first row, then the same row copied down
  for (int i = 0; i < STRIDE; i += 4) { d[i] = DARK_Y; d[i + 1] = DARK_C; d[i + 2] = DARK_Y; d[i + 3] = DARK_C; }
  for (int r = 1; r < H; r++) memcpy(d + r * STRIDE, d, STRIDE);
}

static int xmap[W], ymap[H], roff[W];
// The upright picture turned by c.turn quarter turns clockwise, fitted into 1280x720 and centred, dark around it.
static void draw(uint8_t *d) {
  const AVFrame *p = c.pic;
  const int sw = p->width, sh = p->height, sl = p->linesize[0], t = c.turn;
  const uint8_t *s = p->data[0];
  if (t == 0 && sw == W && sh == H) { for (int r = 0; r < H; r++) memcpy(d + r * STRIDE, s + r * sl, STRIDE); return; }
  if (t == 2 && sw == W && sh == H) {              // half turn: rows upside down; a pair's two lumas swap, its colour stays
    for (int r = 0; r < H; r++) {
      const uint8_t *q = s + (H - 1 - r) * sl; uint8_t *o = d + r * STRIDE;
      for (int k = 0; k < W / 2; k++, o += 4) { const uint8_t *m = q + (W / 2 - 1 - k) * 4; o[0] = m[2]; o[1] = m[1]; o[2] = m[0]; o[3] = m[3]; }
    }
    return;
  }
  const bool odd = t & 1;
  const int rw = odd ? sh : sw, rh = odd ? sw : sh;     // the turned picture
  int ow, oh;
  if ((int64_t)rw * H <= (int64_t)W * rh) { oh = H; ow = (int)((int64_t)rw * H / rh) & ~1; }
  else { ow = W; oh = (int)((int64_t)rh * W / rw); }
  if (ow < 2) ow = 2;
  if (oh < 1) oh = 1;
  const int x0 = ((W - ow) / 2) & ~1, y0 = (H - oh) / 2;      // x0 even: pixel pairs stay pairs
  dark(d);
  // sample at the centre of each output pixel; a sample is a pixel of the source
  for (int u = 0; u < ow; u++) xmap[u] = (int)(((int64_t)(2 * u + 1) * rw) / (2 * ow));
  for (int v = 0; v < oh; v++) ymap[v] = (int)(((int64_t)(2 * v + 1) * rh) / (2 * oh));
  if (odd) {
    // A quarter turn: along an output row the source column is fixed, so the source row only depends on the output
    // column. Both pixels of a pair share the column; each has its own row. Same output as the general loop below.
    for (int u = 0; u < ow; u++) roff[u] = (t == 1 ? sh - 1 - xmap[u] : xmap[u]) * sl;
    for (int v = 0; v < oh; v++) {
      const int x = t == 1 ? ymap[v] : sw - 1 - ymap[v];
      const uint8_t *base = s + (x & ~1) * 2, lo = (x & 1) * 2;   // the macro pixel of x: Y0 U Y1 V
      uint8_t *o = d + (y0 + v) * STRIDE + x0 * 2;
      for (int u = 0; u < ow; u += 2, o += 4) {
        const uint8_t *m0 = base + roff[u], *m1 = base + roff[u + 1];
        o[0] = m0[lo]; o[1] = m0[1]; o[2] = m1[lo]; o[3] = m0[3];   // the pair's colour is that of its first pixel
      }
    }
    return;
  }
  // Rows in blocks of 16: for a turn, the source pixels of neighbouring output rows share cache lines, so the block
  // goes column by column. The output is the same as one row at a time (only the order of the reads changes).
  for (int v0 = 0; v0 < oh; v0 += 16) {
    const int v1 = v0 + 16 < oh ? v0 + 16 : oh;
    for (int u = 0; u < ow; u += 2) {
      for (int v = v0; v < v1; v++) {
        uint8_t *o = d + (y0 + v) * STRIDE + x0 * 2 + u * 2;
        for (int j = 0; j < 2; j++) {
          int X = xmap[u + j], Y = ymap[v], x, y;
          switch (t) {
            case 0: x = X; y = Y; break;
            case 1: x = Y; y = sh - 1 - X; break;
            case 2: x = sw - 1 - X; y = sh - 1 - Y; break;
            default: x = sw - 1 - Y; y = X; break;
          }
          const uint8_t *m = s + y * sl + (x & ~1) * 2;    // the macro pixel of x: Y0 U Y1 V
          o[j * 2] = m[(x & 1) * 2];
          if (j == 0) { o[1] = m[1]; o[3] = m[3]; }        // the pair's colour is that of its first pixel
        }
      }
    }
  }
}

// The picture that is held is made again from the one on the chip when it needs another size.
static void set_turn(int t) {
  if ((t & 1) != (c.turn & 1) && c.raw->buf[0]) c.fresh = true;
  c.turn = t; kick();
}
static void go_dark(void) { c.stopped = true; av_frame_unref(c.raw); av_frame_unref(c.pic); c.fresh = false; set_live(false); kick(); }
static void new_stream(void) {
  av_frame_unref(c.raw); av_frame_unref(c.pic); c.fresh = false;
  close_decoder();
  c.stopped = false; c.chip_said = false;
  set_live(false); kick();
}

// ---- input: framed, read a piece at a time, never waits ----
static void frame_done(void);
static void header(void) {
  const uint8_t *h = c.head;
  uint32_t len = (uint32_t)h[1] << 24 | (uint32_t)h[2] << 16 | (uint32_t)h[3] << 8 | h[4];
  char k = (char)h[0];
  if (k != 'V' && k != 'N' && k != 'T' && k != 'D') { bad_input(); return; }
  if (len > MAX_BODY) { bad_input(); return; }
  if (k == 'T' && len != 1) { bad_input(); return; }
  c.kind = k; c.len = len; c.got = 0;
  if (k == 'V' && len) {
    av_packet_unref(c.pkt);
    if (av_new_packet(c.pkt, (int)len) < 0) c.kind = 'S';     // out of memory: this one is skipped
  }
  if (len == 0) frame_done();
  else c.stage = BODY;
}
static void frame_done(void) {
  c.stage = HEAD; c.hn = 0;
  switch (c.kind) {
    case 'V': if (c.len) decode_packet(c.pkt); av_packet_unref(c.pkt); break;
    case 'N': new_stream(); break;
    case 'T': if (c.turn_byte > 3) bad_input(); else set_turn(c.turn_byte); break;
    case 'D': go_dark(); break;
    default: break;                                          // 'S': a body that was skipped
  }
}
static void parse(const uint8_t *p, size_t n) {
  while (n && !c.quit) {
    if (c.stage == HEAD) {
      size_t k = (size_t)(5 - c.hn) < n ? (size_t)(5 - c.hn) : n;
      memcpy(c.head + c.hn, p, k); c.hn += (int)k; p += k; n -= k;
      if (c.hn == 5) header();
    } else {
      size_t left = c.len - c.got, k = left < n ? left : n;
      if (c.kind == 'V') memcpy(c.pkt->data + c.got, p, k);
      else if (c.kind == 'T') c.turn_byte = p[0];
      c.got += (uint32_t)k; p += k; n -= k;
      if (c.got == c.len) frame_done();
    }
  }
}
static void on_input(void *d, int fd, uint32_t mask) {
  static uint8_t b[64 << 10];
  ssize_t n = read(0, b, sizeof b);
  if (n > 0) { parse(b, (size_t)n); return; }
  if (n < 0 && (errno == EAGAIN || errno == EINTR)) return;
  // the input has ended (the service has gone, or closed it): dark at once. A client that looks goes on with dark
  // pictures; this program ends 2 s after the last client let go, at once when none was there.
  pw_loop_destroy_source(pw_main_loop_get_loop(c.loop), c.in); c.in = NULL;
  c.ending = true; c.end_t = now();
  set_live(false); kick();
  if (!c.looked) finish(0);
}

// ---- the camera ----
static void connect_stream(void);
static void on_state(void *d, enum pw_stream_state old, enum pw_stream_state s, const char *error) {
  (void)d; (void)old; (void)error;
  bool looked = s == PW_STREAM_STATE_STREAMING;
  if (looked != c.looked) {
    c.looked = looked; say(looked ? "looked 1" : "looked 0");
    if (looked) { c.stats_t = now(); for (int i = 0; i < c.bufs; i++) c.buf[i].seen = c.stats_t; kick(); }
    else c.unlooked_t = now();
  }
  if (!c.quit && (s == PW_STREAM_STATE_ERROR || s == PW_STREAM_STATE_UNCONNECTED)) {
    struct timespec t = {0, 300000000}; pw_loop_update_timer(pw_main_loop_get_loop(c.loop), c.again, &t, NULL, false);
  }
}
static void on_param(void *d, uint32_t id, const struct spa_pod *param) {
  (void)d;
  if (id != SPA_PARAM_Format || !param) return;
  uint8_t b[1024]; struct spa_pod_builder p = SPA_POD_BUILDER_INIT(b, sizeof b);
  const struct spa_pod *q[1] = { spa_pod_builder_add_object(&p, SPA_TYPE_OBJECT_ParamBuffers, SPA_PARAM_Buffers,
    SPA_PARAM_BUFFERS_buffers, SPA_POD_CHOICE_RANGE_Int(3, 2, 8), SPA_PARAM_BUFFERS_blocks, SPA_POD_Int(1),
    SPA_PARAM_BUFFERS_size, SPA_POD_Int(SIZE), SPA_PARAM_BUFFERS_stride, SPA_POD_Int(STRIDE),
    SPA_PARAM_BUFFERS_dataType, SPA_POD_CHOICE_FLAGS_Int((1 << SPA_DATA_MemFd) | (1 << SPA_DATA_MemPtr))) };
  pw_stream_update_params(c.stream, q, 1);
}
static void on_add_buffer(void *d, struct pw_buffer *b) {
  (void)d;
  if (c.bufs >= (int)SPA_N_ELEMENTS(c.buf)) return;
  c.buf[c.bufs].b = b; c.buf[c.bufs].seen = now();
  c.buf[c.bufs++].busy = spa_buffer_find_meta_data(b->buffer, SPA_META_Busy, sizeof(struct spa_meta_busy));
}
static void on_remove_buffer(void *d, struct pw_buffer *b) {
  (void)d;
  for (int i = 0; i < c.bufs; i++) if (c.buf[i].b == b) { c.buf[i] = c.buf[--c.bufs]; return; }
}
// A client counts itself in while it reads a buffer. One that is killed, or stands still, never counts itself out,
// and PipeWire would keep that buffer back for ever: with every buffer gone all other clients see a frozen picture.
// So a buffer kept for half a second is taken back; the worst that can follow is one torn picture in that client.
static void take_back(int64_t t) {
  for (int i = 0; i < c.bufs; i++) {
    if (!c.buf[i].busy) continue;
    int32_t n = (int32_t)__atomic_load_n(&c.buf[i].busy->count, __ATOMIC_SEQ_CST);
    if (n >= 0 && (n == 0 || t - c.buf[i].seen <= STUCK_MS)) continue;       // below 0: counted out after it was taken back
    __atomic_store_n(&c.buf[i].busy->count, 0, __ATOMIC_SEQ_CST);
    c.buf[i].seen = t;
  }
}
static void on_process(void *d) {
  (void)d;
  int64_t t = now();
  take_back(t);
  struct pw_buffer *b = NULL;
  for (int i = 0; !b && i < SPA_MAX(c.bufs, 1); i++) b = pw_stream_dequeue_buffer(c.stream);   // one still read: the next
  if (!b) return;
  for (int i = 0; i < c.bufs; i++) if (c.buf[i].b == b) c.buf[i].seen = t;
  struct spa_data *s = &b->buffer->datas[0];
  if (s->data && s->maxsize >= SIZE) {
    if (c.live && c.fresh && !convert()) { c.fresh = false; chip_no(); set_live(false); }
    if (c.live && c.pic->data[0]) draw(s->data); else dark(s->data);   // every buffer is written whole
    s->chunk->offset = 0; s->chunk->stride = STRIDE; s->chunk->size = SIZE; c.sent++;
  } else {
    s->chunk->size = 0;
  }
  pw_stream_queue_buffer(c.stream, b);
}
static const struct pw_stream_events stream_events = { PW_VERSION_STREAM_EVENTS,
  .state_changed = on_state, .param_changed = on_param,
  .add_buffer = on_add_buffer, .remove_buffer = on_remove_buffer, .process = on_process };

static void on_core_error(void *d, uint32_t id, int seq, int res, const char *m) {
  (void)d; (void)seq; (void)res; (void)m;
  if (id == PW_ID_CORE) { say("gone"); finish(3); }             // PipeWire ended
}
static const struct pw_core_events core_events = { PW_VERSION_CORE_EVENTS, .error = on_core_error };

// Video/Source, one format only: YUY2 1280x720 at exactly 30 a second. A client that asks for more or less is
// refused by PipeWire, and this program goes on.
static void connect_stream(void) {
  if (c.quit) return;
  if (c.stream) { spa_hook_remove(&c.stream_hook); pw_stream_destroy(c.stream); c.stream = NULL; }
  c.bufs = 0;
  c.stream = pw_stream_new(c.core, "Pocketside camera", pw_properties_new(PW_KEY_MEDIA_CLASS, "Video/Source", PW_KEY_MEDIA_ROLE, "Camera",
    PW_KEY_NODE_NAME, "pocketside-camera", PW_KEY_NODE_DESCRIPTION, "Pocketside camera", PW_KEY_PRIORITY_SESSION, "0", PW_KEY_PRIORITY_DRIVER, "0", NULL));
  if (!c.stream) { say("gone"); finish(3); return; }
  pw_stream_add_listener(c.stream, &c.stream_hook, &stream_events, NULL);
  uint8_t b[1024]; struct spa_pod_builder p = SPA_POD_BUILDER_INIT(b, sizeof b);
  const struct spa_pod *q[1] = { spa_pod_builder_add_object(&p, SPA_TYPE_OBJECT_Format, SPA_PARAM_EnumFormat,
    SPA_FORMAT_mediaType, SPA_POD_Id(SPA_MEDIA_TYPE_video), SPA_FORMAT_mediaSubtype, SPA_POD_Id(SPA_MEDIA_SUBTYPE_raw),
    SPA_FORMAT_VIDEO_format, SPA_POD_Id(SPA_VIDEO_FORMAT_YUY2),
    SPA_FORMAT_VIDEO_size, SPA_POD_Rectangle(&SPA_RECTANGLE(W, H)),
    SPA_FORMAT_VIDEO_framerate, SPA_POD_Fraction(&SPA_FRACTION(30, 1))) };
  pw_stream_connect(c.stream, PW_DIRECTION_OUTPUT, PW_ID_ANY, PW_STREAM_FLAG_DRIVER | PW_STREAM_FLAG_MAP_BUFFERS, q, 1);
}
static void on_again(void *d, uint64_t n) { (void)d; (void)n; connect_stream(); }

// Every 33 ms: dark after 1 s, the dark picture while looked at, the end after input has ended, the stats.
static void on_beat(void *d, uint64_t n) {
  (void)d; (void)n;
  int64_t t = now();
  if (c.live && t - c.last > LIVE_MS) set_live(false);
  if (c.looked && t - c.last >= 40 && t - c.kick_t >= 30) kick();   // no new picture for a while: 30 a second still (the hold)
  if (c.asked && t - c.asked >= ASKED_MS) finish(0);
  if (c.ending) {
    if (!c.looked && t - c.unlooked_t >= 2000) finish(0);     // 2 s after the last client let go
    if (t - c.end_t >= 3600 * 1000LL) finish(0);               // an hour at most
  }
  if (c.looked && t - c.stats_t >= STATS_MS) { c.stats_t = t; say("stats decoded %ld sent %ld dropped %ld", c.decoded, c.sent, c.dropped); }
}
// Asked to end: dark first, or whoever looks would be left with the last picture. At once when nobody looks, or at the
// second signal.
static void on_signal(void *d, int s) {
  (void)d; (void)s;
  if (c.asked || !c.looked) { finish(0); return; }
  c.asked = now();
  if (c.in) { pw_loop_destroy_source(pw_main_loop_get_loop(c.loop), c.in); c.in = NULL; }
  go_dark();
}

static void cleanup(void) {
  if (c.stream) { spa_hook_remove(&c.stream_hook); pw_stream_destroy(c.stream); }
  close_decoder(); av_buffer_unref(&c.chip);
  av_frame_free(&c.recv); av_frame_free(&c.raw); av_frame_free(&c.pic); av_packet_free(&c.pkt);
  if (c.core) pw_core_disconnect(c.core);
  if (c.ctx) pw_context_destroy(c.ctx);
  if (c.loop) pw_main_loop_destroy(c.loop);
  pw_deinit();
}

// Whether the graphics chip has an H.264 decode entry point on any VA-API device.
static bool chip_check(void) {
  static const VAProfile profiles[] = {
    VAProfileH264ConstrainedBaseline, VAProfileH264Main, VAProfileH264High
  };
  char path[40];
  for (int i = 0; i < 16; i++) {
    if (i < 8) snprintf(path, sizeof path, "/dev/dri/renderD%d", 128 + i);
    else snprintf(path, sizeof path, "/dev/dri/card%d", i - 8);
    int fd = open(path, O_RDWR);
    if (fd < 0) continue;
    VADisplay d = vaGetDisplayDRM(fd);
    if (!d) { close(fd); continue; }
    int major = 0, minor = 0;
    if (vaInitialize(d, &major, &minor) != VA_STATUS_SUCCESS) { close(fd); continue; }
    bool ok = false;
    for (size_t p = 0; p < sizeof profiles / sizeof profiles[0] && !ok; p++) {
      VAEntrypoint eps[16];
      int n = 0;
      if (vaQueryConfigEntrypoints(d, profiles[p], eps, &n) == VA_STATUS_SUCCESS) {
        for (int j = 0; j < n; j++) if (eps[j] == VAEntrypointVLD) ok = true;
      }
    }
    vaTerminate(d);
    close(fd);
    if (ok) return true;
  }
  return false;
}

int main(int argc, char **argv) {
  if (argc == 2 && strcmp(argv[1], "--check") == 0) {
    printf("chip %s\n", chip_check() ? "ok" : "no");
    fflush(stdout);
    return 0;
  }
  // No PR_SET_PDEATHSIG: the end of input is how this program learns that the service has gone (see above).
  prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
  prctl(PR_SET_DUMPABLE, 0);                           // no core dump with a picture in it
  signal(SIGPIPE, SIG_IGN);                            // a standard output whose reader has gone is no reason to end
  av_log_set_level(AV_LOG_QUIET);
  fcntl(0, F_SETFL, fcntl(0, F_GETFL) | O_NONBLOCK);
  fcntl(1, F_SETFL, fcntl(1, F_GETFL) | O_NONBLOCK);
  pw_init(&argc, &argv);
  c.pkt = av_packet_alloc(); c.recv = av_frame_alloc(); c.raw = av_frame_alloc(); c.pic = av_frame_alloc();
  if (!c.pkt || !c.recv || !c.raw || !c.pic) { say("gone"); return 3; }
  c.loop = pw_main_loop_new(NULL);
  if (!c.loop) { say("gone"); return 3; }
  struct pw_loop *l = pw_main_loop_get_loop(c.loop);
  pw_loop_add_signal(l, SIGTERM, on_signal, NULL); pw_loop_add_signal(l, SIGINT, on_signal, NULL);
  c.ctx = pw_context_new(l, NULL, 0);
  c.core = c.ctx ? pw_context_connect(c.ctx, NULL, 0) : NULL;
  if (!c.core) { say("gone"); cleanup(); return 3; }
  pw_core_add_listener(c.core, &c.core_hook, &core_events, NULL);
  c.again = pw_loop_add_timer(l, on_again, NULL); c.beat = pw_loop_add_timer(l, on_beat, NULL);
  struct timespec t = {0, BEAT_MS * 1000000L}; pw_loop_update_timer(l, c.beat, &t, &t, false);
  c.in = pw_loop_add_io(l, 0, SPA_IO_IN | SPA_IO_HUP, false, on_input, NULL);
  c.stats_t = c.unlooked_t = now();
  say("looked 0"); say("dark");
  connect_stream();
  if (!c.quit) pw_main_loop_run(c.loop);        // a quit before the loop runs would be lost: do not start it
  cleanup();
  return c.code;
}
