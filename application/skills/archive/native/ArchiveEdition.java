package app.vivy.android;

import android.content.Context;
import java.io.*;
import java.util.Base64;
import java.util.zip.GZIPInputStream;
import org.json.JSONObject;

final class ArchiveEdition {
    static JSONObject load(Context context) throws Exception {
        byte[] bytes = Base64.getDecoder().decode(ArchiveSeed.DATA);
        try (GZIPInputStream in = new GZIPInputStream(new ByteArrayInputStream(bytes));
             ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            for (int n; (n = in.read(buffer)) != -1;) out.write(buffer, 0, n);
            return new JSONObject(out.toString("UTF-8"));
        }
    }
}
