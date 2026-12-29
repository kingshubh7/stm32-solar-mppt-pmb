package com.antigem.stm32solarpmb;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.Window;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import java.io.File;
import java.io.FileInputStream;
import java.io.OutputStream;

public class MainActivity extends Activity {
    private static final int REQ_SAVE_DOC = 1042;
    private WebView webView;
    private String pendingSaveRel = null;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Window w = getWindow();
        if (Build.VERSION.SDK_INT >= 21) {
            w.setStatusBarColor(Color.parseColor("#131b24"));
            w.setNavigationBarColor(Color.parseColor("#131b24"));
        }
        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#0b1016"));
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        webView.addJavascriptInterface(new ShareBridge(), "AndroidShare");
        webView.setWebViewClient(new WebViewClient());
        setContentView(webView);
        webView.loadUrl("file:///android_asset/app.html");
    }

    private void launchShare(String relPath, String fileName, String mime) {
        Uri uri = Uri.parse("content://" + ShareProvider.AUTHORITY + "/" + relPath);
        Intent send = new Intent(Intent.ACTION_SEND);
        send.setType(mime != null && !mime.isEmpty() ? mime : "application/octet-stream");
        send.putExtra(Intent.EXTRA_STREAM, uri);
        send.putExtra(Intent.EXTRA_SUBJECT, fileName);
        send.setClipData(ClipData.newRawUri(fileName, uri));
        send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        Intent chooser = Intent.createChooser(send, "Share " + fileName);
        chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startActivity(chooser);
    }

    public class ShareBridge {
        @JavascriptInterface
        public void shareAsset(final String relPath, final String mime) {
            runOnUiThread(() -> {
                try {
                    File f = ShareProvider.materializeAsset(MainActivity.this, relPath);
                    launchShare(relPath, f.getName(), mime);
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Share error: " + e.getMessage(), Toast.LENGTH_LONG).show();
                }
            });
        }

        @JavascriptInterface
        public void shareTextFile(final String fileName, final String content, final String mime) {
            runOnUiThread(() -> {
                try {
                    File f = ShareProvider.writeExport(MainActivity.this, fileName, content);
                    launchShare("exports/" + f.getName(), f.getName(), mime);
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Export error: " + e.getMessage(), Toast.LENGTH_LONG).show();
                }
            });
        }

        @JavascriptInterface
        public void saveAsset(final String relPath, final String mime) {
            runOnUiThread(() -> {
                try {
                    String name = new File(relPath).getName();
                    pendingSaveRel = relPath;
                    Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType(mime != null && !mime.isEmpty() ? mime : "application/octet-stream");
                    intent.putExtra(Intent.EXTRA_TITLE, name);
                    startActivityForResult(intent, REQ_SAVE_DOC);
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Save error: " + e.getMessage(), Toast.LENGTH_LONG).show();
                }
            });
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req == REQ_SAVE_DOC && res == RESULT_OK && data != null && data.getData() != null && pendingSaveRel != null) {
            Uri dst = data.getData();
            String rel = pendingSaveRel;
            pendingSaveRel = null;
            try {
                File src = ShareProvider.materializeAsset(this, rel);
                try (FileInputStream in = new FileInputStream(src);
                     OutputStream out = getContentResolver().openOutputStream(dst)) {
                    if (out == null) throw new Exception("Output stream null");
                    byte[] buf = new byte[16384];
                    int n;
                    while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
                }
                Toast.makeText(this, "Saved " + src.getName(), Toast.LENGTH_SHORT).show();
            } catch (Exception e) {
                Toast.makeText(this, "Save failed: " + e.getMessage(), Toast.LENGTH_LONG).show();
            }
        }
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }
}
