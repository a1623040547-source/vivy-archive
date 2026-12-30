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

    private static boolean matches(String text, String term) {
        if (term.charAt(0) < 128 && term.charAt(term.length()-1) < 128) return (" " + text + " ").contains(" " + term + " ");
        return text.contains(term);
    }

    String query(String input) throws Exception {
        String q = input.trim().toLowerCase(Locale.ROOT);
        if (q.isEmpty()) return "{\"status\":\"empty_query\"}";
        if (q.length() > 512) return "{\"status\":\"query_too_long\"}";
        if (titles.has(q)) {
            JSONObject card = read(q + ".card");
            card.put("incoming", index.getJSONObject("incoming").getJSONArray(q));
            return limited(card.put("status","found"));
        }
        q = q.replaceAll("[\\p{P}\\s]+", " ");
        JSONObject terms = index.getJSONObject("terms");
        Map<String,Integer> scores = new LinkedHashMap<>();
        for (Iterator<String> i = terms.keys(); i.hasNext();) {
            String term = i.next();
            if (!matches(q, term)) continue;
            JSONArray ids = terms.getJSONArray(term);
            for (int j = 0; j < ids.length(); j++)
                scores.merge(ids.getString(j), term.length(), Integer::sum);
        }
        List<String> ids = new ArrayList<>(scores.keySet());
        ids.sort(Comparator.comparingInt((String id) -> scores.get(id)).reversed());
        JSONArray candidates = new JSONArray();
        for (String id : ids.subList(0, Math.min(3, ids.size())))
            candidates.put(new JSONObject().put("id",id).put("title",titles.getString(id)));
        return limited(new JSONObject().put("book",index.getString("id")).put("version",index.getString("version"))
            .put("status",ids.isEmpty() ? "no_match" : "candidates").put("units",candidates));
    }

    private static String limited(JSONObject value) {
        String json = value.toString();
        return json.getBytes(StandardCharsets.UTF_8).length <= 4096 ? json : "{\"status\":\"over_budget\"}";
    }
}
