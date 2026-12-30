package dev.vivy.archive;

import android.content.res.AssetManager;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

final class Book {
    final JSONObject index;
    final JSONObject titles;
    private final AssetManager assets;

    Book(AssetManager assets) throws Exception {
        this.assets = assets;
        index = read("catalog.json");
        titles = index.getJSONObject("titles");
    }

    private JSONObject read(String file) throws Exception {
        try (InputStream in = assets.open(file); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] bytes = new byte[2048];
            for (int n; (n = in.read(bytes)) != -1;) out.write(bytes, 0, n);
            return new JSONObject(out.toString("UTF-8"));
        }
    }

    JSONObject page(String id) throws Exception {
        if (!titles.has(id)) throw new IllegalArgumentException();
        return read(id + ".page");
    }

    String query(String input) throws Exception {
        String q = input.trim().toLowerCase(Locale.ROOT);
        if (q.isEmpty()) return "{\"status\":\"empty_query\"}";
        if (q.length() > 512) return "{\"status\":\"query_too_long\"}";
        if (q.endsWith("/replay")) {
            String id = q.substring(0, q.length() - 7);
            if (!titles.has(id) || !read(id + ".card").has("replay"))
                return "{\"status\":\"no_match\"}";
            return limited(read(id + ".replay").put("status", "found"));
        }
        if (titles.has(q)) {
            JSONObject card = read(q + ".card");
            card.put("incoming", index.getJSONObject("incoming").getJSONArray(q));
            return limited(card.put("status","found"));
        }
        Terms search = new Terms(q);
        JSONObject terms = index.getJSONObject("terms");
        for (Iterator<String> i = terms.keys(); i.hasNext();) {
            String term = i.next();
            if (!search.contains(term)) continue;
            JSONArray ids = terms.getJSONArray(term);
            for (int j = 0; j < ids.length(); j++) search.exact(ids.getString(j), term);
        }
        JSONObject concepts = index.getJSONObject("concepts");
        for (Iterator<String> i = concepts.keys(); i.hasNext();) {
            String name = i.next();
            JSONArray labels = concepts.getJSONArray(name);
            for (int j = 0; j < labels.length(); j++) {
                if (search.contains(labels.getString(j))) {
                    search.concept(name);
                    break;
                }
            }
        }
        JSONArray matches = index.getJSONArray("matches");
        for (int j = 0; j < matches.length(); j++) {
            JSONArray pair = matches.getJSONArray(j);
            search.pair(pair.getString(0), pair.getString(1), pair.getString(2));
        }
        List<String> ids = search.ranked();
        JSONArray candidates = new JSONArray();
        for (String id : ids)
            candidates.put(new JSONObject().put("id",id).put("title",titles.getString(id)));
        return limited(new JSONObject().put("book",index.getString("id")).put("version",index.getString("version"))
            .put("status",ids.isEmpty() ? "no_match" : "candidates").put("units",candidates));
    }

    private static String limited(JSONObject value) {
        String json = value.toString();
        return json.getBytes(StandardCharsets.UTF_8).length <= 4096 ? json : "{\"status\":\"over_budget\"}";
    }
}
