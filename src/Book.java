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
    private final JSONObject edition;

    Book(JSONObject edition) throws Exception {
        this.assets = null;
        this.edition = edition;
        index = read("catalog.json");
        titles = index.getJSONObject("titles");
    }

    Book(AssetManager assets) throws Exception {
        this.assets = assets;
        edition = null;
        index = read("catalog.json");
        titles = index.getJSONObject("titles");
    }

    private JSONObject read(String file) throws Exception {
        if (edition != null) return edition.getJSONObject(file);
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
        if (q.startsWith("@profile")) {
            if (q.matches("@profile/[0-9a-f]{64}")) {
                String strategy = read("profiles.json").optString(q.substring(9));
                if ("method-v1".equals(strategy))
                    return limited(new JSONObject().put("status", "reviewed").put("strategy", strategy));
            }
            return "{\"status\":\"off\"}";
        }
        if (q.endsWith("/method")) {
            String id = q.substring(0, q.length() - 7);
            if (!titles.has(id)) return "{\"status\":\"no_match\"}";
            return limited(read(id + ".method"));
        }
        if (q.endsWith("/replay")) {
            String id = q.substring(0, q.length() - 7);
            if (!titles.has(id)) return "{\"status\":\"no_match\"}";
            JSONObject replays = index.optJSONObject("replays");
            boolean available = replays == null
                ? read(id + ".card").has("replay") : q.equals(replays.optString(id));
            if (!available) return "{\"status\":\"no_match\"}";
            return limited(read(id + ".replay").put("status", "found"));
        }
        if (titles.has(q)) {
            JSONObject card = read(q + ".card");
            card.put("incoming", index.getJSONObject("incoming").getJSONArray(q));
            return limited(card.put("status","found"));
        }
        Terms search = new Terms(q);
        JSONObject fields = index.optJSONObject("fields");
        if (fields != null) {
            for (Iterator<String> i = fields.keys(); i.hasNext();) {
                String id = i.next();
                JSONArray values = fields.getJSONArray(id);
                for (int j = 0; j < values.length(); j++) search.field(id, values.getString(j));
            }
        }
        JSONObject terms = index.getJSONObject("terms");
        for (Iterator<String> i = terms.keys(); i.hasNext();) {
            String term = i.next();
            JSONArray ids = terms.getJSONArray(term);
            for (int j = 0; j < ids.length(); j++) search.exact(ids.getString(j), term);
        }
        JSONArray compounds = index.getJSONArray("compounds");
        for (int j = 0; j < compounds.length(); j++) search.mask(compounds.getString(j));
        JSONObject concepts = index.getJSONObject("concepts");
        for (Iterator<String> i = concepts.keys(); i.hasNext();) {
            String name = i.next();
            JSONArray labels = concepts.getJSONArray(name);
            for (int j = 0; j < labels.length(); j++) search.concept(name, labels.getString(j));
        }
        JSONArray matches = index.getJSONArray("matches");
        for (int j = 0; j < matches.length(); j++) {
            JSONArray group = matches.getJSONArray(j);
            String[] names = new String[group.length() - 1];
            for (int k = 0; k < names.length; k++) names[k] = group.getString(k + 1);
            search.match(group.getString(0), names);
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
