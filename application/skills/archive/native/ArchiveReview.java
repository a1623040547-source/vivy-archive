package app.vivy.android;

import android.content.Context;
import android.util.AtomicFile;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.*;

/** One explicit reader judgment per versioned chapter. No text, account, or chat is copied. */
final class ArchiveReview {
    private static AtomicFile file(Context context) {
        return new AtomicFile(new File(context.getNoBackupFilesDir(),"archive.review.v1"));
    }

    static synchronized JSONArray candidates(Context context) throws Exception {
        AtomicFile target=file(context);
        if (!target.getBaseFile().exists()) return new JSONArray();
        return new JSONArray(new String(target.readFully(),StandardCharsets.UTF_8));
    }

    static synchronized String record(Context context,String reference,String label,long now) throws Exception {
        if ("clear".equals(label)) {
            file(context).delete();
            return file(context).getBaseFile().exists()?"unavailable":"cleared";
        }
        if (!("helpful".equals(label) || "irrelevant".equals(label))) return "declined";
        ArchiveBook book=new ArchiveBook(context);
        String[] parts=reference.split("/",-1);
        if(parts.length!=4 || !parts[0].equals("@book") || !parts[1].equals(book.index.getString("id"))
                || !parts[2].equals(book.index.getString("version")) || !book.titles.has(parts[3])) return "stale_reference";
        JSONArray prior=candidates(context);
        JSONArray rows=new JSONArray().put(new JSONObject().put("reference",reference)
            .put("source","reader").put("label",label).put("time",now).put("state","candidate"));
        for(int i=0;i<prior.length() && rows.length()<64;i++) {
            JSONObject row=prior.getJSONObject(i);
            if(!reference.equals(row.getString("reference"))) rows.put(row);
        }
        AtomicFile target=file(context);
        FileOutputStream out=target.startWrite();
        try {
            out.write(rows.toString().getBytes(StandardCharsets.UTF_8));
            target.finishWrite(out);
        } catch (IOException e) { target.failWrite(out); throw e; }
        return "recorded";
    }
}
