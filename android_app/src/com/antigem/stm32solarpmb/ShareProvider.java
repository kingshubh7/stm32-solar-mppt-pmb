package com.antigem.stm32solarpmb;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

public class ShareProvider extends ContentProvider {
    public static final String AUTHORITY = "com.antigem.stm32solarpmb.shareprovider";

    public static File materializeAsset(Context ctx, String relPath) throws Exception {
        if (relPath == null || relPath.contains("..") || relPath.startsWith("/")) {
            throw new SecurityException("Invalid asset path");
        }
        File outFile = new File(new File(ctx.getCacheDir(), "shared"), relPath);
        if (relPath.startsWith("exports/") && outFile.exists()) return outFile;
        File parent = outFile.getParentFile();
        if (parent != null && !parent.exists()) parent.mkdirs();
        try (InputStream in = ctx.getAssets().open("files/" + relPath);
             FileOutputStream out = new FileOutputStream(outFile)) {
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
        }
        return outFile;
    }

    public static File writeExport(Context ctx, String fileName, String content) throws Exception {
        if (fileName == null || fileName.contains("..") || fileName.contains("/") || fileName.contains("\\")) {
            throw new SecurityException("Invalid export filename");
        }
        File dir = new File(new File(ctx.getCacheDir(), "shared"), "exports");
        if (!dir.exists()) dir.mkdirs();
        File outFile = new File(dir, fileName);
        try (FileOutputStream out = new FileOutputStream(outFile)) {
            out.write(content.getBytes(StandardCharsets.UTF_8));
        }
        return outFile;
    }

    @Override public boolean onCreate() { return true; }

    @Override
    public String getType(Uri uri) {
        String p = uri.getPath();
        if (p == null) return "application/octet-stream";
        if (p.endsWith(".zip")) return "application/zip";
        if (p.endsWith(".svg")) return "image/svg+xml";
        if (p.endsWith(".csv")) return "text/csv";
        if (p.endsWith(".json")) return "application/json";
        if (p.endsWith(".md") || p.endsWith(".txt")) return "text/markdown";
        return "application/octet-stream";
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String sel, String[] selArgs, String sortOrder) {
        String rel = uri.getPath();
        if (rel == null) return null;
        if (rel.startsWith("/")) rel = rel.substring(1);
        try {
            File f = materializeAsset(getContext(), rel);
            String[] cols = (projection != null && projection.length > 0)
                    ? projection : new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
            MatrixCursor c = new MatrixCursor(cols, 1);
            Object[] row = new Object[cols.length];
            for (int i = 0; i < cols.length; i++) {
                if (OpenableColumns.DISPLAY_NAME.equals(cols[i])) row[i] = f.getName();
                else if (OpenableColumns.SIZE.equals(cols[i])) row[i] = f.length();
            }
            c.addRow(row);
            return c;
        } catch (Exception e) { return null; }
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        String rel = uri.getPath();
        if (rel == null) throw new FileNotFoundException("Empty URI");
        if (rel.startsWith("/")) rel = rel.substring(1);
        try {
            return ParcelFileDescriptor.open(materializeAsset(getContext(), rel), ParcelFileDescriptor.MODE_READ_ONLY);
        } catch (Exception e) { throw new FileNotFoundException(e.getMessage()); }
    }

    @Override public Uri insert(Uri u, ContentValues v) { return null; }
    @Override public int delete(Uri u, String s, String[] a) { return 0; }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) { return 0; }
}
