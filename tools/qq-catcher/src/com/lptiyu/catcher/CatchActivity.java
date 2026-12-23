package com.lptiyu.catcher;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;

/** 接收 QQ 授权后回跳的 auth://tauth.qq.com/#access_token=... 并向上报。 */
public class CatchActivity extends Activity {
    static final String REPORT = "http://[HOST]:[PORT]/cb";   // 可改成你的回调地址；留占位则只显示
    TextView out;

    @Override protected void onCreate(Bundle s) {
        super.onCreate(s);
        ScrollView sv = new ScrollView(this);
        out = new TextView(this);
        out.setTextSize(12);
        out.setPadding(24, 24, 24, 24);
        sv.addView(out);
        setContentView(sv);
        handle(getIntent());
    }

    @Override protected void onNewIntent(android.content.Intent i) {
        super.onNewIntent(i);
        handle(i);
    }

    private void handle(android.content.Intent i) {
        if (i == null || i.getData() == null) { out.setText("没有收到回调数据"); return; }
        String raw = i.getData().toString();
        String frag = i.getData().getFragment();
        String q = i.getData().getQuery();
        String blob = frag != null ? frag : (q != null ? q : "");
        String token = pick(blob, "access_token");
        String openid = pick(blob, "openid");
        StringBuilder sb = new StringBuilder();
        sb.append("回调: ").append(raw).append("\n\n");
        sb.append("access_token: ").append(token).append("\n");
        sb.append("openid: ").append(openid).append("\n");
        if (openid == null && token != null) {
            String me = get("https://graph.qq.com/oauth2.0/me?access_token=" + enc(token));
            sb.append("me: ").append(me).append("\n");
            openid = pick(me, "openid");
            sb.append("openid(from me): ").append(openid).append("\n");
        }
        out.setText(sb.toString());
        if (token != null) {
            ClipData cd = ClipData.newPlainText("qq", token + " " + (openid == null ? "" : openid));
            ((ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE)).setPrimaryClip(cd);
            out.append("\n已复制到剪贴板\n");
        }
        final String t = token, o = openid;
        if (t != null && REPORT != null && !REPORT.contains("[HOST]")) {
            new Thread(() -> {
                String r = post(REPORT, "access_token=" + enc(t) + "&openid=" + enc(o == null ? "" : o));
                new Handler(Looper.getMainLooper()).post(() -> out.append("\n上报: " + r + "\n"));
            }).start();
        }
    }

    static String pick(String src, String key) {
        if (src == null) return null;
        for (String part : src.split("[&#?]")) {
            int eq = part.indexOf('=');
            if (eq > 0 && part.substring(0, eq).equals(key)) return part.substring(eq + 1);
        }
        return null;
    }

    static String enc(String s) { try { return URLEncoder.encode(s, "UTF-8"); } catch (Exception e) { return s; } }

    static String get(String u) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
            c.setConnectTimeout(8000); c.setReadTimeout(8000);
            BufferedReader br = new BufferedReader(new InputStreamReader(c.getInputStream()));
            StringBuilder b = new StringBuilder(); String l;
            while ((l = br.readLine()) != null) b.append(l);
            return b.toString();
        } catch (Exception e) { return "ERR " + e; }
    }

    static String post(String u, String body) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(u).openConnection();
            c.setRequestMethod("POST"); c.setDoOutput(true);
            c.setConnectTimeout(8000); c.setReadTimeout(20000);
            c.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
            OutputStream os = c.getOutputStream(); os.write(body.getBytes("UTF-8")); os.flush(); os.close();
            BufferedReader br = new BufferedReader(new InputStreamReader(c.getInputStream()));
            StringBuilder b = new StringBuilder(); String l;
            while ((l = br.readLine()) != null) b.append(l);
            return b.toString();
        } catch (Exception e) { return "ERR " + e; }
    }
}
