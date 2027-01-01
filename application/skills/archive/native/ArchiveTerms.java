package app.vivy.android;

import java.util.*;
import java.util.regex.Pattern;

/** Resolve explicit terms before inferring a topic from co-occurring concepts. */
final class ArchiveTerms {
    private static final Pattern BOUNDARY = Pattern.compile(
        "[,，。.!?！？;；\\n]+|\\b(?:but|whereas|however|while)\\b|但是|但|而是|却");
    private static final Pattern NEGATION = Pattern.compile(
        "\\b(?:no|never|not(?! only)|[a-z]+n['’]t)\\b|没有?|并非|毫无|不(?!仅|但|过)");
    // A negated knowledge predicate leaves its complement open. A second
    // negation in that complement can still deny the symptom.
    private static final Pattern UNCERTAINTY = Pattern.compile(
        "\\s*(?:(?:know|understand|explain|determine|identify|tell|sure|certain|clear|clue|idea)\\b"
        + "|(?:能|弄)?(?:知道|清楚|明白|理解|确定|了解|懂|确认|解释))");
    // Interrogative complements can introduce an asserted event after the
    // uncertainty predicate. They cannot erase a later denial of that event.
    private static final Pattern QUESTION = Pattern.compile(
        "\\b(?:why|how|what|which|whether)\\b|为何|为什么|怎么|何时|哪个|是否|是不是");
    private static final Pattern COORDINATOR = Pattern.compile("\\band\\b|而且|并且");
    private static final Pattern SPACE = Pattern.compile("[^\\p{L}\\p{N}]+");

    private final List<String> clauses = new ArrayList<>();
    private final Map<String,BitSet> matched = new HashMap<>();
    private final Map<String,Integer> scores = new LinkedHashMap<>();

    private final Set<String> excerpt = new HashSet<>();
    private String quoted;
    private boolean ambiguous;

    ArchiveTerms(String text) {
        String lower = text.toLowerCase(Locale.ROOT);
        String normalized = SPACE.matcher(lower).replaceAll(" ").trim();
        for (String token : normalized.split(" ")) excerpt.add(" " + token + " ");
        for (String part : BOUNDARY.split(lower)) {
            // A negation ends one inference window. A new conjunct can assert a
            // different fact. Preserve ordinary noun lists in affirmative clauses.
            if (NEGATION.matcher(part).find()) {
                for (String conjunct : COORDINATOR.split(part)) {
                    var negation = NEGATION.matcher(conjunct);
                    int begin = 0, end = conjunct.length();
                    while (negation.find()) {
                        int start = negation.end();
                        boolean uncertain = UNCERTAINTY.matcher(conjunct).region(start, end).lookingAt();
                        var question = QUESTION.matcher(conjunct).region(start, end);
                        // A bare determiner negates its noun (no delay). Only
                        // a knowledge noun can introduce a question here.
                        if ((uncertain || !negation.group().equals("no")) && question.find()
                                && question.start() - start <= 16) {
                            // Keep the question, not the denied assertion before it.
                            if (!uncertain) {
                                addClause(conjunct.substring(begin, negation.start()));
                                begin = question.end();
                            }
                            negation.region(question.end(), end);
                            continue;
                        }
                        if (uncertain) continue;
                        end = negation.start();
                        break;
                    }
                    addClause(conjunct.substring(begin, end));
                }
            } else addClause(part);
        }
    }

    private void addClause(String part) {
        if (!part.trim().isEmpty()) clauses.add(" " + SPACE.matcher(part).replaceAll(" ") + " ");
    }

    private String needle(String term) {
        return term.charAt(0) < 128 && term.charAt(term.length()-1) < 128 ? " " + term + " " : term;
    }

    // A substantial excerpt of one field may be quoted out of order. Do not
    // infer a citation from a single shared word or join fragments across fields.
    void field(String id, String words) {
        if (excerpt.size() < 3 || ambiguous) return;
        String field = " " + words + " ";
        for (String token : excerpt) if (!field.contains(token)) return;
        int count = 1;
        for (int i = 0; i < words.length(); i++) if (words.charAt(i) == ' ') count++;
        if (excerpt.size() * 2 < count) return;
        if (quoted != null && !quoted.equals(id)) ambiguous = true;
        quoted = id;
    }

    void exact(String id, String term) {
        String word = needle(term);
        for (String clause : clauses) {
            if (!clause.contains(word)) continue;
            scores.merge(id, term.length(), Integer::sum);
            return;
        }
    }

    void mask(String compound) {
        for (int i = 0; i < clauses.size(); i++) {
            String clause = clauses.get(i);
            if (clause.contains(compound)) clauses.set(i, clause.replace(compound, " "));
        }
    }

    void concept(String name, String term) {
        String word = needle(term);
        for (int i = 0; i < clauses.size(); i++) {
            if (clauses.get(i).contains(word)) matched.computeIfAbsent(name, k -> new BitSet()).set(i);
        }
    }

    void match(String id, String[] concepts) {
        BitSet common = null;
        for (String name : concepts) {
            BitSet hits = matched.get(name);
            if (hits == null) return;
            if (common == null) common = (BitSet) hits.clone();
            else common.and(hits);
            if (common.isEmpty()) return;
        }
        scores.putIfAbsent(id, 1);
    }

    List<String> ranked() {
        if (!ambiguous && quoted != null) return Collections.singletonList(quoted);
        List<String> ids = new ArrayList<>(scores.keySet());
        ids.sort(Comparator.comparingInt((String id) -> scores.get(id)).reversed());
        return ids.subList(0, Math.min(3, ids.size()));
    }
}
