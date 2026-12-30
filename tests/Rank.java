package dev.vivy.archive;

import java.io.*;
import java.util.*;

/** Replay compiled postings on the desktop with the Android matcher. */
final class Rank {
    public static void main(String[] args) throws IOException {
        BufferedReader input = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        List<String[]> rules = new ArrayList<>();
        for (String line; (line = input.readLine()) != null;) {
            String[] rule = line.split("\t");
            if (!rule[0].equals("query")) {
                rules.add(rule);
                continue;
            }
            Terms terms = new Terms(rule[1]);
            for (String[] r : rules) {
                switch (r[0]) {
                    case "field": terms.field(r[1], r[2]); break;
                    case "exact": terms.exact(r[2], r[1]); break;
                    case "concept": terms.concept(r[2], r[1]); break;
                    case "mask": terms.mask(r[1]); break;
                    case "match": terms.match(r[1], Arrays.copyOfRange(r, 2, r.length)); break;
                    default: throw new AssertionError(r[0]);
                }
            }
            System.out.println(String.join(" ", terms.ranked()));
        }
    }
}
