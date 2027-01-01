package app.vivy.android;

import android.content.Context;
import android.util.AtomicFile;
import java.io.*;
import java.net.URL;
import java.util.Base64;
import java.util.zip.GZIPInputStream;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

/** Data only. The reader and lookup open the same complete, reviewed edition. */
final class ArchiveEdition {
    static final String SOURCE = "https://raw.githubusercontent.com/a1623040547-source/vivy-archive/dev/books/cookbook.v1.gz";

    private static AtomicFile file(Context context) {
        return new AtomicFile(new File(context.getNoBackupFilesDir(), "archive.cookbook.v1"));
    }

    private static byte[] read(InputStream in, int limit) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        for (int n; (n = in.read(buffer)) != -1;) {
            if (out.size() + n > limit) throw new IOException("Book too large");
            out.write(buffer, 0, n);
        }
        return out.toByteArray();
    }

    private static JSONObject decode(byte[] bytes) throws Exception {
        try (GZIPInputStream in = new GZIPInputStream(new ByteArrayInputStream(bytes))) {
            JSONObject data = new JSONObject(new String(read(in, 1024 * 1024), "UTF-8"));
            JSONObject index = data.getJSONObject("catalog.json");
            if (!"cookbook".equals(index.getString("id")) || index.getJSONObject("titles").length()==0)
                throw new IOException("Unknown book");
            for (java.util.Iterator<String> it=index.getJSONObject("titles").keys();it.hasNext();) {
                String id=it.next();
                JSONObject page=data.getJSONObject(id+".page");
                if (!id.equals(page.getString("id")) || !id.matches("[a-z][a-z0-9_-]{0,63}") || id.equals("offer"))
                    throw new IOException("Invalid chapter");
                data.getJSONObject(id+".card");
                data.getJSONObject(id+".method");
                org.json.JSONArray sources=page.getJSONArray("evidence");
                for(int i=0;i<sources.length();i++)
                    if(!sources.getJSONObject(i).getString("url").startsWith("https://")) throw new IOException("Invalid link");
            }
            return data;
        }
    }

    private static long version(JSONObject data) throws Exception {
        String text=data.getJSONObject("catalog.json").getString("version");
        if (!text.matches("[0-9]{1,5}([.][0-9]{1,5}){2}")) throw new IOException("Invalid edition");
        long v=0;
        for(String n:text.split("[.]")) v=v*100000+Integer.parseInt(n);
        return v;
    }

    static synchronized JSONObject load(Context context) throws Exception {
        JSONObject seed=decode(Base64.getDecoder().decode(ArchiveSeed.DATA));
        try (InputStream in=file(context).openRead()) {
            JSONObject local=decode(read(in,256*1024));
            if(version(local)>version(seed)) return local;
        } catch(Exception unavailable) { /* A missing or damaged cache must not prevent offline reading. */ }
        return seed;
    }

    static String refresh(Context context) throws Exception {
        HttpsURLConnection connection=(HttpsURLConnection)new URL(SOURCE).openConnection();
        connection.setConnectTimeout(8000);
        connection.setReadTimeout(10000);
        connection.setInstanceFollowRedirects(false);
        connection.setUseCaches(false);
        try {
            if(connection.getResponseCode()!=200) throw new IOException("Unavailable edition");
            try(InputStream in=connection.getInputStream()) {
                return accept(context,read(in,256*1024));
            }
        } finally { connection.disconnect(); }
    }

    static synchronized String accept(Context context,byte[] bytes) throws Exception {
        JSONObject latest=decode(bytes);
        JSONObject current=load(context);
        if(version(latest)<=version(current)) return "current";
        java.util.Iterator<String> ids=current.getJSONObject("catalog.json").getJSONObject("titles").keys();
        while(ids.hasNext()) if(!latest.getJSONObject("catalog.json").getJSONObject("titles").has(ids.next()))
            throw new IOException("Chapter migration required");
        AtomicFile target=file(context);
        FileOutputStream out=target.startWrite();
        try {
            out.write(bytes);
            target.finishWrite(out);
        } catch(IOException error) { target.failWrite(out); throw error; }
        return "updated";
    }
}
