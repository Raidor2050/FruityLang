package com.fruitylang.app;

import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.media.MediaMuxer;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.util.zip.Deflater;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Songs as files: WAV from the band itself, M4A by the phone's own encoder, a zip of all the parts. */
final class Exporter {
    private final MainActivity app;
    private final File box;
    private volatile Thread busy;
    private volatile boolean stop;
    private volatile float from, share, encoded;  // of the whole: what is done, and what this step is worth
    private volatile String made = "", state = "";

    Exporter(MainActivity app) {
        this.app = app;
        box = folder(app);
        clean();
    }
    static File folder(Context c) { File f = new File(c.getCacheDir(), "files"); f.mkdirs(); return f; }
    private void clean() { File[] all = box.listFiles(); if (all != null) for (File f : all) f.delete(); }

    void bounce(String text, String name, String kind, String tracks) {
        cancel();
        try { if (busy != null) busy.join(4000); } catch (InterruptedException ignored) { }
        clean();
        stop = false; made = ""; state = ""; from = 0; encoded = 0; share = kind.equals("m4a") ? .85f : 1;
        busy = new Thread(() -> {
            try {
                File out = new File(box, tidy(name) + (kind.equals("stems") ? ".zip" : "." + kind));
                if (kind.equals("stems")) parts(text, tidy(name), tracks.split(","), out);
                else {
                    File wav = new File(box, "take.tmp");
                    render(text, wav, kind.equals("m4a") ? 16 : 24, -1);
                    if (kind.equals("m4a")) { from = share; share = 0; encode(wav, out); wav.delete(); }
                    else if (!wav.renameTo(out)) throw new IOException("rename");
                }
                made = out.getPath();
            } catch (IOException | RuntimeException e) {
                android.util.Log.w("FruityLang", "export", e);
                clean();
                state = stop ? "-1" : "-2";
            }
        }, "export");
        busy.start();
    }
    String progress() {
        if (!state.isEmpty()) return state + "|";
        if (!made.isEmpty()) return "1|" + made;
        return Math.min(.99f, from + share * Math.max(0, Core.progress()) + encoded) + "|";
    }
    void cancel() { stop = true; if (busy != null && busy.isAlive()) Core.cancel(); }

    private void render(String text, File to, int bits, int only) throws IOException {
        if (stop || !Core.bounce(text, to.getPath(), 3, bits, only) || stop) throw new IOException("stopped");
    }
    private void parts(String text, String name, String[] tracks, File out) throws IOException {
        try (ZipOutputStream zip = new ZipOutputStream(new BufferedOutputStream(new FileOutputStream(out), 1 << 16))) {
            zip.setLevel(Deflater.BEST_SPEED);
            byte[] some = new byte[1 << 16];
            int i = 0;
            for (String t : tracks) {
                String[] who = t.split(":", 2);
                File wav = new File(box, "take.tmp");
                share = 1f / tracks.length; from = i * share;
                render(text, wav, 24, Integer.parseInt(who[0]));
                zip.putNextEntry(new ZipEntry(name + "/" + String.format(java.util.Locale.ROOT, "%02d ", ++i) + tidy(who[1]) + ".wav"));
                try (InputStream in = new FileInputStream(wav)) { for (int n; (n = in.read(some)) > 0; ) zip.write(some, 0, n); }
                zip.closeEntry();
                wav.delete();
            }
        }
    }
    /** 16-bit WAV to AAC at 256 kbit/s. */
    private void encode(File wav, File out) throws IOException {
        final int rate = 48000;
        MediaFormat f = MediaFormat.createAudioFormat(MediaFormat.MIMETYPE_AUDIO_AAC, rate, 2);
        f.setInteger(MediaFormat.KEY_BIT_RATE, 256000);
        f.setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectLC);
        f.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 16384);
        MediaCodec codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_AUDIO_AAC);
        MediaMuxer mux = null;
        boolean running = false;
        try (InputStream in = new BufferedInputStream(new FileInputStream(wav), 1 << 16)) {
            for (long left = 44; left > 0; ) left -= in.skip(left);
            codec.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
            mux = new MediaMuxer(out.getPath(), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
            codec.start();
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            byte[] some = new byte[16384];
            long frames = 0, all = Math.max(1, (wav.length() - 44) / 4);
            int track = -1;
            for (boolean fed = false, over = false; !over; ) {
                if (stop) throw new IOException("stopped");
                if (!fed) {
                    int at = codec.dequeueInputBuffer(5000);
                    if (at >= 0) {
                        ByteBuffer to = codec.getInputBuffer(at);
                        int most = Math.min(some.length, to.remaining()) & ~3, n = 0;
                        for (int k; n < most && (k = in.read(some, n, most - n)) > 0; ) n += k;
                        n &= ~3;
                        to.put(some, 0, n);
                        fed = n == 0;
                        codec.queueInputBuffer(at, 0, n, frames * 1000000L / rate, fed ? MediaCodec.BUFFER_FLAG_END_OF_STREAM : 0);
                        frames += n / 4;
                        encoded = .15f * frames / all;
                    }
                }
                for (int at; (at = codec.dequeueOutputBuffer(info, 2000)) != MediaCodec.INFO_TRY_AGAIN_LATER; ) {
                    if (at == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) { track = mux.addTrack(codec.getOutputFormat()); mux.start(); running = true; }
                    if (at < 0) continue;
                    if (info.size > 0 && running && (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0) mux.writeSampleData(track, codec.getOutputBuffer(at), info);
                    codec.releaseOutputBuffer(at, false);
                    if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) { over = true; break; }
                }
            }
            mux.stop();
            running = false;
        } finally {
            codec.release();
            if (mux != null) try { mux.release(); } catch (RuntimeException ignored) { }  // nothing was written yet
        }
    }

    String give(String name, byte[] data) {
        File out = new File(box, tidy(name));
        try (FileOutputStream to = new FileOutputStream(out)) { to.write(data); } catch (IOException e) { return ""; }
        return out.getPath();
    }
    /** A name every phone and computer takes. */
    static String tidy(String name) {
        String s = name.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]+", " ").trim();
        if (s.startsWith(".")) s = "Song" + s;
        return s.isEmpty() ? "Song" : s.length() > 80 ? s.substring(0, 40) + s.substring(s.length() - 40) : s;
    }
    static String mime(String name) {
        switch (name.substring(name.lastIndexOf('.') + 1)) {
            case "m4a": return "audio/mp4";
            case "wav": return "audio/x-wav";
            case "mid": return "audio/midi";
            case "zip": return "application/zip";
            default: return "application/octet-stream";
        }
    }
    private File ours(String path) { File f = new File(box, new File(path).getName()); return f.isFile() ? f : null; }

    void send(String path) {
        File f = ours(path);
        if (f == null) { app.say("That file is gone. Make it again"); return; }
        Uri at = Shared.uri(f.getName());
        Intent i = new Intent(Intent.ACTION_SEND).setType(mime(f.getName())).putExtra(Intent.EXTRA_STREAM, at).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        i.setClipData(ClipData.newRawUri(f.getName(), at));
        app.runOnUiThread(() -> { try { app.startActivity(Intent.createChooser(i, f.getName())); } catch (ActivityNotFoundException e) { app.say("Nothing on this phone takes it"); } });
    }
    void keep(String path) {
        File f = ours(path);
        if (f == null) { app.say("That file is gone. Make it again"); return; }
        String name = f.getName(), mime = mime(name);
        if (Build.VERSION.SDK_INT < 29) { app.runOnUiThread(() -> { try { app.ask(f.getPath(), name, mime); } catch (ActivityNotFoundException e) { app.say("There is nowhere to save it"); } }); return; }
        new Thread(() -> {
            boolean music = mime.equals("audio/mp4") || mime.equals("audio/x-wav");
            String folder = (music ? Environment.DIRECTORY_MUSIC : Environment.DIRECTORY_DOWNLOADS) + "/FruityLang";
            ContentValues v = new ContentValues();
            v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
            v.put(MediaStore.MediaColumns.MIME_TYPE, mime);
            v.put(MediaStore.MediaColumns.RELATIVE_PATH, folder);
            v.put(MediaStore.MediaColumns.IS_PENDING, 1);
            ContentResolver to = app.getContentResolver();
            Uri at = null;
            boolean ok = false;
            try {
                at = to.insert(music ? MediaStore.Audio.Media.EXTERNAL_CONTENT_URI : MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                ok = at != null && pour(app, f.getPath(), at);
                if (ok) { v.clear(); v.put(MediaStore.MediaColumns.IS_PENDING, 0); to.update(at, v, null, null); }
                else if (at != null) to.delete(at, null, null);
            } catch (RuntimeException e) {
                android.util.Log.w("FruityLang", "keep", e);
                ok = false;
            }
            app.say(ok ? "Saved in " + folder : "That didn't work. Is the phone full?");
        }).start();
    }
    static boolean pour(Context c, String from, Uri to) {
        try (InputStream in = new FileInputStream(from); OutputStream out = c.getContentResolver().openOutputStream(to)) {
            if (out == null) return false;
            byte[] some = new byte[1 << 16];
            for (int n; (n = in.read(some)) > 0; ) out.write(some, 0, n);
            return true;
        } catch (IOException | RuntimeException e) {
            return false;
        }
    }
}
