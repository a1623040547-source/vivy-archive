package app.vivy.android;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Predicate;

/** Back follows related reading. Contents always returns to the original list position. */
final class ArchiveReadingTrail {
    private static final int LIMIT = 32;
    private final ArrayList<String> chapters = new ArrayList<>();
    private final ArrayList<Integer> offsets = new ArrayList<>();
    private int indexTop;

    String chapter() { return chapters.isEmpty() ? null : chapters.get(chapters.size() - 1); }
    int top() { return offsets.isEmpty() ? indexTop : offsets.get(offsets.size() - 1); }
    int indexTop() { return indexTop; }
    ArrayList<String> chapters() { return new ArrayList<>(chapters); }
    ArrayList<Integer> offsets() { return new ArrayList<>(offsets); }

    void remember(int top) {
        if (chapters.isEmpty()) indexTop = top;
        else offsets.set(offsets.size() - 1, top);
    }

    void open(String id, int fromTop) {
        remember(fromTop);
        if (chapters.size() == LIMIT) {
            chapters.remove(0);
            offsets.remove(0);
        }
        chapters.add(id);
        offsets.add(0);
    }

    void back() {
        if (!chapters.isEmpty()) {
            chapters.remove(chapters.size() - 1);
            offsets.remove(offsets.size() - 1);
        }
    }

    void contents() {
        chapters.clear();
        offsets.clear();
    }

    void restore(int index, List<String> ids, List<Integer> positions, Predicate<String> available) {
        contents();
        indexTop = index;
        if (ids == null || positions == null || ids.size() != positions.size()) return;
        for (int i = Math.max(0, ids.size() - LIMIT); i < ids.size(); i++) {
            if (available.test(ids.get(i))) {
                chapters.add(ids.get(i));
                offsets.add(positions.get(i));
            }
        }
    }
}
