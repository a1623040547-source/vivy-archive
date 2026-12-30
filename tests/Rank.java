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
                    case "exact": if (terms.contains(r[1])) terms.exact(r[2], r[1]); break;
                    case "concept": if (terms.contains(r[1])) terms.concept(r[2]); break;
                    case "pair": terms.pair(r[1], r[2], r[3]); break;
                    default: throw new AssertionError(r[0]);
                }
            }
            System.out.println(String.join(" ", terms.ranked()));
        }
    }
}
