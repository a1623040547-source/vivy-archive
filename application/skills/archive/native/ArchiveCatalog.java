package app.vivy.android;

import org.json.*;
import java.util.*;

/** Only enabled, compatible public editions belong in a lookup session. */
final class ArchiveCatalog {
    private final Map<String,ArchiveBook> books = new LinkedHashMap<>();

    ArchiveCatalog(ArchiveBook... enabled) throws Exception {
        for (ArchiveBook b : enabled) {
            String key = b.index.getString("id");
            if (!key.matches("[a-z][a-z0-9_-]{0,63}") || books.put(key,b)!=null)
                throw new IllegalArgumentException("Duplicate or invalid book");
        }
    }

    private static JSONObject source(ArchiveBook b) throws Exception {
        return new JSONObject().put("book",b.index.getString("id")).put("version",b.index.getString("version"));
    }

    JSONObject lookup(String query) throws Exception {
        JSONObject result = resolve(query);
        if (result.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8).length>4096)
            return new JSONObject().put("status","over_budget");
        return result;
    }

    private JSONObject resolve(String query) throws Exception {
        String q=query.trim();
        if (q.length()>512) return new JSONObject().put("status","query_too_long");
        if (q.equals("@catalog")) {
            JSONArray list=new JSONArray();
            for (ArchiveBook b : books.values()) list.put(source(b).put("title",b.index.getString("title"))
                .put("chapters",b.titles.length()));
            return new JSONObject().put("status","catalog").put("books",list);
        }
        if (q.startsWith("@book/")) {
            String[] path=q.split("/",4);
            ArchiveBook b=path.length==4 ? books.get(path[1]) : null;
            if (b==null || !path[3].matches("[a-z][a-z0-9_-]{0,63}(/(method|replay))?"))
                return new JSONObject().put("status","no_match");
            if (!path[2].equals(b.index.getString("version"))) return source(b).put("status","edition_changed");
            if (!b.titles.has(path[3].split("/")[0])) return source(b).put("status","no_match");
            return new JSONObject(b.query(path[3])).put("book",path[1]).put("version",path[2]);
        }
        if (q.startsWith("@search/")) {
            String term=q.substring(8).trim();
            JSONArray results=new JSONArray();
            if (!term.isEmpty() && !term.startsWith("@")) for (ArchiveBook b : books.values()) {
                JSONObject result=new JSONObject(b.query(term));
                if ("candidates".equals(result.optString("status"))) results.put(result);
                else if ("found".equals(result.optString("status")) && b.titles.has(term))
                    results.put(source(b).put("units",new JSONArray().put(new JSONObject()
                        .put("id",term).put("title",b.titles.getString(term)))));
                if (results.length()==3) break;
            }
            return new JSONObject().put("status",results.length()==0?"no_match":"candidates").put("results",results);
        }
        ArchiveBook primary=books.get("cookbook");
        if (primary==null || (q.startsWith("@") && !q.startsWith("@profile")))
            return new JSONObject().put("status","no_match");
        return new JSONObject(primary.query(q));
    }
}
