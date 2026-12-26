package com.fruitylang.app;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.graphics.Insets;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.window.OnBackInvokedDispatcher;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

/** One window with the page in it (assets/app), the sound, and the phone's own manners. */
public final class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";  // nobody's address: kept for pages inside apps
    private static final String SITE = "https://raidor2050.github.io/FruityLang/";
    private static final int KEEP = 7;

    private WebView web;
    private Bridge bridge;
    private AudioManager audio;
    private AudioFocusRequest focus;
    private boolean ours;  // do others keep quiet for us?
    private String keeping;

    private final BroadcastReceiver unplugged = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) { tell("silenced()"); }
    };

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        audio = (AudioManager) getSystemService(AUDIO_SERVICE);
        setVolumeControlStream(AudioManager.STREAM_MUSIC);
        focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
                .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                .setOnAudioFocusChangeListener(change -> {
                    if (change == AudioManager.AUDIOFOCUS_LOSS || change == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT) { ours = false; tell("silenced()"); }
                }).build();
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        else getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        if (Build.VERSION.SDK_INT >= 28) {
            WindowManager.LayoutParams look = getWindow().getAttributes();
            look.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
            getWindow().setAttributes(look);
        }
        if (Build.VERSION.SDK_INT >= 33) getOnBackInvokedDispatcher().registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::back);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(unplugged, new IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY), Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(unplugged, new IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY));
        bridge = new Bridge(this);
        show();
    }

    private void show() {
        web = new WebView(this);
        web.setBackgroundColor(Color.BLACK);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setHapticFeedbackEnabled(false);
        web.setLongClickable(false);
        web.setVerticalScrollBarEnabled(false);
        web.setRendererPriorityPolicy(WebView.RENDERER_PRIORITY_IMPORTANT, true);
        WebSettings set = web.getSettings();
        set.setJavaScriptEnabled(true);
        set.setDomStorageEnabled(true);
        set.setAllowFileAccess(false);
        set.setAllowContentAccess(false);
        set.setTextZoom(100);
        set.setSupportZoom(false);
        web.setWebViewClient(new Pages());
        web.addJavascriptInterface(bridge, "Flang");
        web.setOnApplyWindowInsetsListener((v, in) -> { edges(in); return in; });
        setContentView(web, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        WebView.setWebContentsDebuggingEnabled((getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0);
        web.loadUrl("https://" + HOST + "/index.html");
    }

    /** Only what is packed into the app is ever shown here; every other address goes to the browser. */
    private final class Pages extends WebViewClient {
        private final Map<String, String> kinds = new HashMap<>();
        Pages() {
            kinds.put("html", "text/html"); kinds.put("js", "text/javascript"); kinds.put("css", "text/css");
            kinds.put("json", "application/json"); kinds.put("woff2", "font/woff2"); kinds.put("txt", "text/plain");
        }
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest ask) {
            Uri at = ask.getUrl();
            if (!HOST.equals(at.getHost())) return null;
            String path = at.getPath() == null ? "" : at.getPath().substring(1), kind = kinds.get(path.substring(path.lastIndexOf('.') + 1));
            try {
                if (kind == null || path.contains("..")) throw new IOException();
                return new WebResourceResponse(kind, kind.equals("font/woff2") ? null : "utf-8", 200, "OK", Collections.singletonMap("Cache-Control", "no-store"), getAssets().open("app/" + path));
            } catch (IOException gone) {
                return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", null, new ByteArrayInputStream(new byte[0]));
            }
        }
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest ask) {
            if (HOST.equals(ask.getUrl().getHost())) return false;
            browse(ask.getUrl().toString());
            return true;
        }
        @Override public void onPageFinished(WebView v, String url) { v.requestApplyInsets(); }
        /** The page's process was taken away (too little memory): start it again. The song is saved. */
        @Override
        public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail why) {
            Core.stop();
            ((ViewGroup) v.getParent()).removeView(v);
            v.destroy();
            show();
            return true;
        }
    }

    private void edges(WindowInsets in) {
        float d = getResources().getDisplayMetrics().density;
        int t, b, l, r, keys;
        if (Build.VERSION.SDK_INT >= 30) {
            Insets bars = in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            t = bars.top; b = bars.bottom; l = bars.left; r = bars.right;
            keys = in.getInsets(WindowInsets.Type.ime()).bottom;
        } else {
            t = in.getSystemWindowInsetTop(); l = in.getSystemWindowInsetLeft(); r = in.getSystemWindowInsetRight();
            keys = in.getSystemWindowInsetBottom(); b = Math.min(keys, in.getStableInsetBottom());
        }
        tell("insets(" + t / d + "," + b / d + "," + l / d + "," + r / d + "," + keys / d + ")");
    }

    void tell(String js) { runOnUiThread(() -> { if (web != null) web.evaluateJavascript("try{window.up!==0&&" + js + "}catch(e){}", null); }); }
    void say(String text) { tell("UI.say(" + org.json.JSONObject.quote(text) + ")"); }
    void drawn() { runOnUiThread(() -> { if (web != null) web.requestApplyInsets(); }); }

    /** Music plays: the screen stays on, and other apps keep quiet. */
    void awake(boolean on) {
        runOnUiThread(() -> {
            if (on) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            if (on && !ours) ours = audio.requestAudioFocus(focus) == AudioManager.AUDIOFOCUS_REQUEST_GRANTED;
        });
    }
    void browse(String url) {
        if (!url.startsWith(SITE)) return;
        try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (RuntimeException none) { say("There is no browser on this phone"); }
    }
    private void back() { web.evaluateJavascript("window.back?back():false", said -> { if (!"true".equals(said)) moveTaskToBack(true); }); }
    @SuppressWarnings("deprecation") @Override public void onBackPressed() { back(); }

    // ── saving a file where the user says (Android 9 and older) ──
    void ask(String file, String name, String mime) {
        keeping = file;
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(mime).putExtra(Intent.EXTRA_TITLE, name), KEEP);
    }
    @Override
    protected void onActivityResult(int code, int result, Intent got) {
        super.onActivityResult(code, result, got);
        if (code == KEEP && result == RESULT_OK && got != null && got.getData() != null && keeping != null) {
            final String from = keeping;
            final Uri to = got.getData();
            new Thread(() -> say(Exporter.pour(this, from, to) ? "Saved" : "That didn't work. Is the phone full?")).start();
        }
        keeping = null;
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        if (!Core.start()) say("The speaker is busy. Close other sound apps and come back");
    }
    @Override
    protected void onPause() {
        super.onPause();
        tell("paused()");
        if (ours) { audio.abandonAudioFocusRequest(focus); ours = false; }
    }
    @Override
    protected void onStop() {
        super.onStop();
        Core.stop();
        Core.rest();
        web.onPause();
    }
    @Override
    protected void onDestroy() {
        unregisterReceiver(unplugged);
        Core.rest();
        web.destroy();
        web = null;
        super.onDestroy();
    }
}
