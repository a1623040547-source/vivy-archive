package dev.vivy.archive;

import java.util.*;

/** Lexical signals from the published index. Never read a chapter to rank it. */
final class Terms {
    private String query;
    private final Set<String> matched = new HashSet<>();
    private final Map<String,Integer> scores = new LinkedHashMap<>();

    Terms(String text) {
        query = " " + text.toLowerCase(Locale.ROOT).replaceAll("[^\\p{L}\\p{N}]+", " ") + " ";
    }

    boolean contains(String term) {
        if (term.charAt(0) < 128 && term.charAt(term.length()-1) < 128)
            return query.contains(" " + term + " ");
        return query.contains(term);
    }

    void exact(String id, String term) {
        scores.merge(id, term.length(), Integer::sum);
    }

    // Only mask compounds for broad inference. Exact aliases were checked first.
    void mask(String compound) {
        if (query.contains(compound)) query = query.replace(compound, " ");
    }

    void concept(String name) { matched.add(name); }

    void match(String id, String[] concepts) {
        for (String name : concepts) if (!matched.contains(name)) return;
        scores.putIfAbsent(id, 1);
    }

    List<String> ranked() {
        List<String> ids = new ArrayList<>(scores.keySet());
        ids.sort(Comparator.comparingInt((String id) -> scores.get(id)).reversed());
        return ids.subList(0, Math.min(3, ids.size()));
    }
}
