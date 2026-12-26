package com.fruitylang.app;

import android.content.Context;
import android.os.Build;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.util.Base64;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;

/** What the page can ask for: `Flang.play(0)`. The calls come one at a time, on a thread of their own. */
final class Bridge {
    private final MainActivity app;
    private final Exporter files;
    private final File songs;
    private final Vibrator hand;
    private final float[] now = new float[64];
    private final StringBuilder line = new StringBuilder(512);

    Bridge(MainActivity app) {
        this.app = app;
        files = new Exporter(app);
        songs = new File(app.getFilesDir(), "songs");
        songs.mkdirs();
        hand = (Vibrator) app.getSystemService(Context.VIBRATOR_SERVICE);
    }

    // ── the band ──
    @JavascriptInterface public void ready() { Core.ready(); app.drawn(); }
    @JavascriptInterface public String catalog() { return Core.catalog(); }
    @JavascriptInterface public String knobs(int plugin) { return Core.knobs(plugin); }
    @JavascriptInterface public void timeline(String text, int when, double from) { Core.timeline(text, when, from); }
    @JavascriptInterface public void play(double from) { Core.play(from); }
    @JavascriptInterface public void stop() { Core.stop(); }
    @JavascriptInterface public void sound(int slot, int plugin, int preset, String knobs) { Core.sound(slot, plugin, preset, knobs); }
    @JavascriptInterface public void effect(int slot, int plugin, int preset) { Core.effect(slot, plugin, preset); }
    @JavascriptInterface public void clear(int slot) { Core.clear(slot); }
    @JavascriptInterface public void mix(int slot, int what, double v) { Core.mix(slot, what, v); }
    @JavascriptInterface public void set(int what, double v) { Core.set(what, v); }
    @JavascriptInterface public double tap(int slot, int key, double vel) { return Core.tap(slot, key, vel); }
    @JavascriptInterface public void turn(int slot, int fx, int knob, double v) { Core.turn(slot, fx, knob, v); }
    @JavascriptInterface public String read(int slot, int fx) { return Core.read(slot, fx); }
    @JavascriptInterface public String text(int slot, int fx, int knob, double v) { return Core.text(slot, fx, knob, v); }
    @JavascriptInterface public void light(int on) { Core.light(on != 0); }

    /** Where the music is and how loud everybody is, as numbers with commas; asked for on every picture. */
    @JavascriptInterface
    public String frame() {
        int n = Core.frame(now);
        line.setLength(0);
        for (int i = 0; i < n; i++) {
            if (i > 0) line.append(',');
            float v = now[i];
            if (v == (int) v) line.append((int) v);
            else line.append(Math.round(v * 10000.0) / 10000.0);
        }
        return line.toString();
    }

    // ── the phone ──
    @JavascriptInterface
    public void buzz(int ms) {
        if (hand == null || !hand.hasVibrator()) return;
        ms = Math.max(1, Math.min(60, ms));
        try {
            if (Build.VERSION.SDK_INT >= 29) hand.vibrate(VibrationEffect.createPredefined(ms < 8 ? VibrationEffect.EFFECT_TICK : ms < 18 ? VibrationEffect.EFFECT_CLICK : VibrationEffect.EFFECT_HEAVY_CLICK));
            else hand.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE));
        } catch (RuntimeException ignored) { }  // some phones say they can, and can't
    }
    @JavascriptInterface public void awake(boolean on) { app.awake(on); }
    @JavascriptInterface public void open(String url) { app.browse(url); }

    // ── songs ──
    private File song(String id) { return id.matches("[a-z0-9]{1,24}") ? new File(songs, id + ".json") : null; }

    @JavascriptInterface
    public boolean save(String id, String json) {
        File to = song(id);
        if (to == null) return false;
        File first = new File(songs, id + ".new");  // written whole before it takes the old one's place
        try (FileOutputStream out = new FileOutputStream(first)) {
            out.write(json.getBytes(StandardCharsets.UTF_8));
            out.getFD().sync();
        } catch (IOException e) {
            first.delete();
            return false;
        }
        try {
            Files.move(first.toPath(), to.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            return true;
        } catch (IOException e) {
            return false;
        }
    }
    @JavascriptInterface
    public String list() {
        JSONArray out = new JSONArray();
        File[] all = songs.listFiles((dir, name) -> name.endsWith(".json"));
        if (all != null) for (File f : all) {
            try {
                out.put(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
            } catch (IOException ignored) { }  // the others are still there
        }
        return out.toString();
    }
    @JavascriptInterface public void remove(String id) { File f = song(id); if (f != null) f.delete(); }

    // ── files ──
    @JavascriptInterface public void bounce(String text, String name, String kind, String tracks) { files.bounce(text, name, kind, tracks); }
    @JavascriptInterface public String progress() { return files.progress(); }
    @JavascriptInterface public void cancel() { files.cancel(); }
    @JavascriptInterface public String give(String name, String mime, String data) { return files.give(name, Base64.decode(data, Base64.DEFAULT)); }
    @JavascriptInterface public void send(String file) { files.send(file); }
    @JavascriptInterface public void keep(String file) { files.keep(file); }
}
