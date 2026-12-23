package com.lptiyu.catcher;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.ViewGroup;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebResourceRequest;
import android.content.ActivityNotFoundException;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/** 打开乐跑(QQ 互联 appid 1105660458) 的移动授权页，让系统里的 QQ 授权后把 token 回传到 CatchActivity。 */
public class MainActivity extends Activity {
    static final String APPID = "1105660458";
    static final String AUTHORIZE = "https://graph.qq.com/oauth2.0/m_authorize?response_type=token&client_id="
            + APPID + "&display=mobile&scope=get_user_info&redirect_uri=auth%3A%2F%2Ftauth.qq.com%2F";
    WebView web;

    @Override protected void onCreate(Bundle s) {
        super.onCreate(s);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        TextView tip = new TextView(this);
        tip.setText("① 下面页面点“授权并登录”，会跳进 QQ ② QQ 里同意授权 ③ 回到本页即完成");
        tip.setPadding(24, 24, 24, 8);
        root.addView(tip, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        final EditText url = new EditText(this);
        url.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        url.setText(AUTHORIZE);
        url.setTextSize(9);
        root.addView(url, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        Button go = new Button(this);
        go.setText("打开授权页");
        root.addView(go);

        web = new WebView(this);
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setUseWideViewPort(true);
        ws.setLoadWithOverviewMode(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, String u) { return route(u); }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return route(r.getUrl().toString()); }
        });
        root.addView(web, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        go.setOnClickListener(v -> web.loadUrl(url.getText().toString()));
        setContentView(root);
        web.loadUrl(AUTHORIZE);
    }

    /** WebView 自己处理不了 auth:// / mqq 协议，转交给 QQ 或本应用的捕获页。 */
    boolean route(String u) {
        if (u == null) return false;
        if (u.startsWith("auth://tauth.qq.com")) {
            Intent it = new Intent(this, CatchActivity.class);
            it.setData(Uri.parse(u));
            startActivity(it);
            return true;
        }
        if (u.startsWith("auth://") || u.startsWith("mqq") || u.startsWith("mqqopensdkapi")) {
            Intent it = new Intent(Intent.ACTION_VIEW, Uri.parse(u));
            it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            it.setPackage("com.tencent.mobileqq");
            try { startActivity(it); }
            catch (ActivityNotFoundException e) {
                it.setPackage(null);
                try { startActivity(it); } catch (ActivityNotFoundException e2) { }
            }
            return true;
        }
        return false;
    }

    @Override protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        startActivity(i.setClass(this, CatchActivity.class));
    }
}
