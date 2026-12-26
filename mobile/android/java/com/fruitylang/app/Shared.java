package com.fruitylang.app;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/** Lends one finished file to the app you share it with. Nobody else can read anything here. */
public final class Shared extends ContentProvider {
    static Uri uri(String name) { return new Uri.Builder().scheme("content").authority("com.fruitylang.app.files").appendPath(name).build(); }

    private File file(Uri at) throws FileNotFoundException {
        String name = at.getLastPathSegment();
        File f = name == null || name.contains("/") || name.contains("..") ? null : new File(Exporter.folder(getContext()), name);
        if (f == null || !f.isFile()) throw new FileNotFoundException();
        return f;
    }
    @Override public boolean onCreate() { return true; }
    @Override public String getType(Uri at) { String name = at.getLastPathSegment(); return name == null ? null : Exporter.mime(name); }
    @Override
    public ParcelFileDescriptor openFile(Uri at, String mode) throws FileNotFoundException {
        if (!"r".equals(mode)) throw new FileNotFoundException("read only");
        return ParcelFileDescriptor.open(file(at), ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override
    public Cursor query(Uri at, String[] want, String a, String[] b, String c) {
        File f;
        try { f = file(at); } catch (FileNotFoundException e) { return null; }
        if (want == null) want = new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
        Object[] row = new Object[want.length];
        for (int i = 0; i < want.length; i++) row[i] = OpenableColumns.DISPLAY_NAME.equals(want[i]) ? f.getName() : OpenableColumns.SIZE.equals(want[i]) ? (Object) f.length() : null;
        MatrixCursor out = new MatrixCursor(want, 1);
        out.addRow(row);
        return out;
    }
    @Override public Uri insert(Uri at, ContentValues v) { return null; }
    @Override public int delete(Uri at, String a, String[] b) { return 0; }
    @Override public int update(Uri at, ContentValues v, String a, String[] b) { return 0; }
}
