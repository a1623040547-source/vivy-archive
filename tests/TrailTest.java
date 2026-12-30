package dev.vivy.archive;

import java.util.List;

final class TrailTest {
    public static void main(String[] edges) {
        for (String edge : edges) {
            String[] ids = edge.split(":");
            ReadingTrail original = new ReadingTrail();
            original.open(ids[0], 170);
            original.open(ids[1], 890);
            original.remember(300);
            ReadingTrail restored = new ReadingTrail();
            restored.restore(original.indexTop(), original.chapters(), original.offsets(), id -> true);
            assert restored.chapter().equals(ids[1]) && restored.top() == 300;
            restored.back();
            assert restored.chapter().equals(ids[0]) && restored.top() == 890;
            restored.back();
            assert restored.chapter() == null && restored.top() == 170;
            restored.restore(original.indexTop(), original.chapters(), original.offsets(), ids[0]::equals);
            assert restored.chapter().equals(ids[0]) && restored.top() == 890;
            original.contents();
            assert original.chapter() == null && original.top() == 170;
        }
        ReadingTrail trail = new ReadingTrail();
        for (int i = 0; i < 100; i++) trail.open("link" + i, 42 + i);
        assert trail.chapters().size() == 32;
        for (int i = 0; i < 32; i++) trail.back();
        assert trail.chapter() == null && trail.top() == 42;
        trail.restore(17, List.of("expired"), List.of(), id -> true);
        assert trail.chapter() == null && trail.top() == 17;
        System.out.println("PASS related reading and restore for " + edges.length + " links");
    }
}
