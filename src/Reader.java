package dev.vivy.archive;

import android.app.Activity;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.*;

public final class Reader extends Activity {
    private static final int INK = 0xff1b252b, MUTED = 0xff515c64, RED = 0xff9a3925;
    private Book book;
    private final ReadingTrail trail = new ReadingTrail();
    private final Map<String, Book> library = new LinkedHashMap<>();
    private int libraryTop;
    private String contentsAnchor;
    private int contentsInset;
    private int volume;
    private LinearLayout page;
    private ScrollView scroll;
    private SharedPreferences local;
    private boolean handlingBack, accessPage;
    private ViewTreeObserver.OnPreDrawListener restorePosition;
    private Runnable backHandler;

    private void installBackHandler() {
        if (android.os.Build.VERSION.SDK_INT < 33) return;
        android.window.OnBackInvokedCallback callback = this::returnToPrevious;
        backHandler = () -> {
            if (!handlingBack) getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(callback);
            else getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback);
        };
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        installBackHandler();
        scroll = new ScrollView(this);
        scroll.setBackgroundColor(0xffffffff);
        scroll.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets;
        });
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(24), dp(18), dp(24), dp(48));
        scroll.addView(page);
        setContentView(scroll);
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            int bars = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            getWindow().getInsetsController().setSystemBarsAppearance(bars, bars);
        }
        try {
            addBook(new Book(getAssets()));
            String[] files = getAssets().list("cookbooks");
            if (files != null) for (String file : files) {
                if (!file.endsWith(".gz")) continue;
                try (java.io.InputStream in = new java.util.zip.GZIPInputStream(
                        getAssets().open("cookbooks/" + file));
                     java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream()) {
                    byte[] chunk = new byte[8192];
                    for (int n; (n = in.read(chunk)) > 0;) {
                        if (bytes.size() + n > 1048576) throw new java.io.IOException();
                        bytes.write(chunk, 0, n);
                    }
                    addBook(new Book(new JSONObject(bytes.toString("UTF-8"))));
                } catch (Exception unavailable) {
                    android.util.Log.w("Archive", "Skipped invalid bundled edition");
                }
            }
            if (state != null) {
                libraryTop = state.getInt("libraryTop");
                String key = state.getString("bookId", "cookbook");
                if (library.containsKey(key)) openBook(key);
            }
            if (book != null && state.getString("edition", book.index.optString("version"))
                    .equals(book.index.optString("version"))) {
                accessPage = state.getBoolean("accessPage");
                contentsAnchor = state.getString("contentsAnchor");
                contentsInset = state.getInt("contentsInset");
                if (state.containsKey("chapters")) {
                    trail.restore(state.getInt("atIndex"), state.getStringArrayList("chapters"),
                        state.getIntegerArrayList("offsets"), book.titles::has);
                } else {
                    String id = state.getString("current");
                    if (id == null) trail.remember(state.getInt("top"));
                    else if (book.titles.has(id)) {
                        trail.open(id, state.getInt("atIndex"));
                        trail.remember(state.getInt("top"));
                    } else trail.remember(state.getInt("atIndex"));
                }
            }
            render(false);
        } catch (Exception e) {
            line("This edition could not be opened.", 19, INK);
        }
    }

    private void addBook(Book entry) throws Exception {
        String key = entry.index.getString("id");
        if (!key.matches("[a-z][a-z0-9_-]{0,63}") || entry.titles.length() == 0
                || entry.index.getString("title").trim().isEmpty()
                || entry.index.getString("version").isEmpty()) return;
        library.putIfAbsent(key, entry);
    }

    private void openBook(String key) {
        book = library.get(key);
        volume = new ArrayList<>(library.keySet()).indexOf(key) + 1;
        local = getSharedPreferences("practice" + ("cookbook".equals(key) ? "" : "." + key), MODE_PRIVATE);
        trail.contents();
        trail.remember(0);
    }

    private String bookmark() {
        return "position." + book.index.optString("version") + "." + trail.chapter();
    }

    private TextView prose;
    private int restoredProseTop = -1;

    // A pixel offset is exact only until text reflows. Keep a character and its
    // distance from the viewport edge, scoped to the existing edition bookmark.
    private void rememberChapter() {
        if (book == null || trail.chapter() == null || restorePosition != null) return;
        int top = scroll.getScrollY();
        String key = bookmark();
        if (top == restoredProseTop) {
            if (top != local.getInt(key, -1)) local.edit().putInt(key, top).apply();
            return;
        }
        SharedPreferences.Editor edit = local.edit().putInt(key, top)
            .remove(key + ".char").remove(key + ".gap");
        if (prose != null && prose.getLayout() != null) {
            android.text.Layout layout = prose.getLayout();
            int y = top - prose.getTop() - prose.getTotalPaddingTop();
            if (y >= 0 && y < layout.getHeight()) {
                int line = layout.getLineForVertical(y);
                if (layout.getLineTop(line) < y && line + 1 < layout.getLineCount()) line++;
                edit.putInt(key + ".char", layout.getLineStart(line))
                    .putInt(key + ".gap", layout.getLineTop(line) - y);
            }
        }
        edit.apply();
    }

    private int readingTop() {
        int top = trail.top();
        if (prose == null || prose.getLayout() == null || trail.chapter() == null) return top;
        String key = bookmark();
        int at = local.getInt(key + ".char", -1);
        if (top != local.getInt(key, -1) || at < 0 || at >= prose.length()) return top;
        android.text.Layout layout = prose.getLayout();
        restoredProseTop = prose.getTop() + prose.getTotalPaddingTop()
            + layout.getLineTop(layout.getLineForOffset(at)) - local.getInt(key + ".gap", 0);
        return restoredProseTop;
    }

    @Override protected void onPause() {
        rememberChapter();
        super.onPause();
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putInt("libraryTop", book == null && restorePosition == null ? scroll.getScrollY() : libraryTop);
        state.putString("bookId", book == null ? "" : book.index.optString("id"));
        if (book == null) return;
        state.putString("edition", book.index.optString("version"));
        if (!accessPage && restorePosition == null) trail.remember(scroll.getScrollY());
        // The cover and summary above the contents reflow with font size.
        if (!accessPage && trail.chapter() == null) {
            if (restorePosition == null) {
                int top = scroll.getScrollY();
                for (int i = 0; i < page.getChildCount(); i++) {
                    View row = page.getChildAt(i);
                    if (row.getTag() instanceof String && row.getTop() <= top && top <= row.getBottom()) {
                        contentsAnchor = (String) row.getTag();
                        contentsInset = top - row.getTop();
                        break;
                    }
                }
            }
            state.putString("contentsAnchor", contentsAnchor);
            state.putInt("contentsInset", contentsInset);
        }
        state.putBoolean("accessPage", accessPage);
        state.putInt("atIndex", trail.indexTop());
        state.putStringArrayList("chapters", trail.chapters());
        state.putIntegerArrayList("offsets", trail.offsets());
    }

    @Override public void onBackPressed() {
        if (!handlingBack) super.onBackPressed();
        else returnToPrevious();
    }

    private void returnToPrevious() {
        rememberChapter();
        if (accessPage) accessPage = false;
        else if (trail.chapter() != null) trail.back();
        else book = null;
        render(false);
    }

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    private TextView line(String text, int size, int color) {
        TextView v = new TextView(this);
        v.setText(text);
        v.setTextColor(color);
        v.setTextSize(size);
        v.setLineSpacing(0, 1.16f);
        v.setPadding(0, dp(5), 0, dp(5));
        if (size >= 24) v.setTypeface(Typeface.SERIF);
        page.addView(v);
        return v;
    }

    private void rule() {
        View v = new View(this);
        v.setBackgroundColor(0xffd6d2c9);
        page.addView(v, -1, dp(1));
    }

    private TextView link(CharSequence text, Runnable action) {
        TextView v = line("", 16, INK);
        v.setText(text);
        v.setMinHeight(dp(54));
        v.setGravity(Gravity.CENTER_VERTICAL);
        android.util.TypedValue value = new android.util.TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackground, value, true);
        v.setBackgroundResource(value.resourceId);
        v.setOnClickListener(x -> action.run());
        rule();
        return v;
    }

    private void show(String id) {
        accessPage = false;
        rememberChapter();
        if (id == null) trail.contents();
        else {
            trail.open(id, scroll.getScrollY());
            trail.remember(local.getInt(bookmark(), 0));
        }
        render(false);
    }

    private void render(boolean atNote) {
        String id = trail.chapter();
        if (handlingBack != (book != null)) {
            handlingBack = book != null;
            if (backHandler != null) backHandler.run();
        }
        prose = null;
        restoredProseTop = -1;
        page.removeAllViews();
        try {
            page.setTag(book == null ? "archive-reader/library" :
                id == null ? "archive-reader/book" : "archive-reader/chapter");
            if (book == null) library();
            else if (accessPage) access();
            else if (id == null) contents();
            else chapter(id);
        } catch (Exception e) {
            line("This section is unavailable.", 17, INK);
            link("Back to contents", () -> show(null));
        }
        ViewTreeObserver observer = scroll.getViewTreeObserver();
        if (restorePosition != null) observer.removeOnPreDrawListener(restorePosition);
        restorePosition = () -> {
            scroll.getViewTreeObserver().removeOnPreDrawListener(restorePosition);
            restorePosition = null;
            int top = book == null ? libraryTop : accessPage ? 0 : atNote ? page.getHeight() : readingTop();
            if (contentsAnchor != null && book != null && !accessPage && id == null) {
                View row = page.findViewWithTag(contentsAnchor);
                if (row != null && row != page) {
                    top = row.getTop() + (contentsInset < row.getHeight() ? contentsInset : 0);
                }
            }
            contentsAnchor = null;
            scroll.scrollTo(0, top);
            return true;
        };
        observer.addOnPreDrawListener(restorePosition);
    }

    private static final int[] JACKETS = {RED, 0xff264f53, 0xff594366, 0xff344965};

    private void cover() throws JSONException {
        LinearLayout jacket = new LinearLayout(this);
        jacket.setOrientation(LinearLayout.VERTICAL);
        jacket.setBackgroundColor(JACKETS[(volume - 1) % JACKETS.length]);
        jacket.setPadding(dp(22), dp(20), dp(22), dp(22));
        page.addView(jacket);
        TextView imprint = new TextView(this);
        imprint.setText("ARCHIVE");
        imprint.setTextColor(0xfffffaf2);
        imprint.setTextSize(12);
        imprint.setLetterSpacing(0.12f);
        LinearLayout marks = new LinearLayout(this);
        marks.addView(imprint, new LinearLayout.LayoutParams(0, -2, 1));
        TextView volume = new TextView(this);
        volume.setText(String.format(Locale.ROOT, "VOL. %02d", this.volume));
        volume.setTextSize(12);
        volume.setLetterSpacing(0.12f);
        volume.setTextColor(0xfffffaf2);
        marks.addView(volume);
        jacket.addView(marks);
        jacket.addView(new View(this) {
            final Paint ink = new Paint(Paint.ANTI_ALIAS_FLAG);
            final Path leaves = new Path();

            @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
                ink.setStyle(Paint.Style.STROKE);
                ink.setColor(0xfffff8ec);
                ink.setStrokeWidth(dp(1));
                leaves.reset();
                for (int n = 0; n < 8; n++) {
                    float edge = dp(21 + 8 * n);
                    leaves.moveTo(0, edge);
                    leaves.quadTo(w * .25f, dp(6 * n), w / 2f, dp(83));
                    leaves.quadTo(w * .75f, dp(6 * n), w, edge);
                }
            }

            @Override protected void onDraw(Canvas canvas) {
                canvas.drawPath(leaves, ink);
            }
        }, -1, dp(102));
        TextView title = new TextView(this);
        title.setText(book.index.getString("title"));
        title.setTextColor(0xfffffaf2);
        title.setTypeface(Typeface.SERIF);
        title.setLetterSpacing(-0.035f);
        title.setTextSize(34);
        title.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_BALANCED);
        title.setAccessibilityHeading(true);
        jacket.addView(title);
    }

    private TextView destination(CharSequence label, Runnable action) {
        TextView item = link(label, action);
        item.setPadding(0, dp(14), 0, dp(14));
        android.graphics.drawable.ShapeDrawable arrow = new android.graphics.drawable.ShapeDrawable(
            new android.graphics.drawable.shapes.Shape() {
                @Override public void draw(Canvas canvas, Paint paint) {
                    paint.setStyle(Paint.Style.STROKE);
                    paint.setStrokeWidth(dp(2));
                    paint.setColor(MUTED);
                    canvas.drawLine(dp(4), dp(3), dp(9), dp(8), paint);
                    canvas.drawLine(dp(9), dp(8), dp(4), dp(13), paint);
                }
            });
        arrow.setBounds(0, 0, dp(12), dp(16));
        item.setCompoundDrawablePadding(dp(12));
        item.setCompoundDrawablesRelative(null, null, arrow, null);
        return item;
    }

    private void library() throws Exception {
        TextView heading = line("Archive", 22, INK);
        heading.setTypeface(Typeface.SERIF, Typeface.BOLD);
        heading.setGravity(Gravity.CENTER);
        heading.setAccessibilityHeading(true);
        heading.setPadding(0, 0, 0, dp(32));
        LinearLayout shelf = new LinearLayout(this) {
            int lastWidth;
            @Override protected void onMeasure(int w, int h) {
                int width = MeasureSpec.getSize(w);
                if (width > 0 && lastWidth != width) {
                    lastWidth = width;
                    arrange(this, width);
                }
                super.onMeasure(w, h);
            }
        };
        shelf.setOrientation(LinearLayout.VERTICAL);
        page.addView(shelf, -1, -2);
    }

    private void arrange(LinearLayout shelf, int available) {
        if (available <= 0 || shelf.getParent() != page) return;
        shelf.removeAllViews();
        final int columns = 3;
        int gap = Math.min(dp(12), available / 10);
        int width = Math.min(dp(204), (available - 2 * gap) / columns);
        int n = 0;
        LinearLayout row = null;
        for (String key : library.keySet()) {
            if (n % columns == 0) {
                row = new LinearLayout(this);
                LinearLayout.LayoutParams line = new LinearLayout.LayoutParams(
                    columns * (width + gap) - gap, -2);
                line.gravity = Gravity.CENTER_HORIZONTAL;
                if (n > 0) line.topMargin = dp(24);
                shelf.addView(row, line);
            }
            LinearLayout.LayoutParams cell = new LinearLayout.LayoutParams(width, -2);
            if (n % columns != 0) cell.setMarginStart(gap);
            row.addView(jacket(key, n++, width), cell);
        }
    }

    private View jacket(String key, int index, int width) {
        String name = library.get(key).index.optString("title");
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(LinearLayout.VERTICAL);
        view.setContentDescription(name);
        view.setFocusable(true);
        view.setMinimumHeight(width * 3 / 2);
        view.setElevation(dp(3));
        int pad = Math.round(width * .09f);
        view.setPadding(pad, pad, pad, pad);
        view.setBackgroundColor(JACKETS[index % JACKETS.length]);
        android.util.TypedValue ripple = new android.util.TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackground, ripple, true);
        view.setForeground(getDrawable(ripple.resourceId));
        view.setOnClickListener(v -> {
            libraryTop = scroll.getScrollY();
            openBook(key);
            render(false);
        });
        TextView number = new TextView(this);
        number.setText(String.format(Locale.ROOT, "VOL. %02d", index + 1));
        number.setTextColor(0xfffff8ec);
        number.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, Math.min(dp(11), width * .10f));
        number.setLetterSpacing(.11f);
        number.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        view.addView(number);
        View leaves = new View(this) {
            final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
            final Path fan = new Path();
            @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
                paint.setStyle(Paint.Style.STROKE);
                paint.setColor(0xfffff8ec);
                paint.setStrokeWidth(w / 175f);
                float unit = w / 260f, top = (h - 104 * unit) / 2;
                fan.reset();
                for (int i = 0; i < 8; i++) {
                    float edge = top + (18 + i * 10) * unit;
                    float crest = top + (-10 + i * 9) * unit;
                    fan.moveTo(0, edge);
                    fan.quadTo(w * .25f, crest, w / 2f, top + 100 * unit);
                    fan.quadTo(w * .75f, crest, w, edge);
                }
            }
            @Override protected void onDraw(Canvas canvas) { canvas.drawPath(fan, paint); }
        };
        view.addView(leaves, new LinearLayout.LayoutParams(-1, width / 3, 1));
        TextView title = new TextView(this);
        title.setText(name);
        title.setTextColor(0xfffff8ec);
        title.setTypeface(Typeface.SERIF);
        title.setLetterSpacing(-.035f);
        title.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_BALANCED);
        title.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        title.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, Math.min(width * .145f,
            android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP,
                23, getResources().getDisplayMetrics())));
        view.addView(title);
        return view;
    }

    private void contents() throws Exception {
        link("‹   Archive", this::returnToPrevious);
        ((LinearLayout.LayoutParams) page.getChildAt(1).getLayoutParams()).bottomMargin = dp(16);
        cover();
        line(book.index.getString("summary"), 16, INK).setPadding(0, dp(14), 0, dp(8));
        line("Edition " + book.index.getString("version") + "   ·   " +
            book.titles.length() + " chapters", 13, MUTED);
        line("Contents", 24, INK).setPadding(0, dp(24), 0, dp(12));
        rule();
        int i = 0;
        for (Iterator<String> keys = book.titles.keys(); keys.hasNext();) {
            String id = keys.next();
            android.text.SpannableString row = new android.text.SpannableString(
                String.format(Locale.ROOT, "%02d    %s", ++i, book.titles.getString(id)));
            row.setSpan(new android.text.style.ForegroundColorSpan(RED), 0, 2, 0);
            row.setSpan(new android.text.style.TypefaceSpan("serif"), 0, 2, 0);
            row.setSpan(new android.text.style.StyleSpan(Typeface.ITALIC), 0, 2, 0);
            TextView item = destination("", () -> show(id));
            int offset = Math.round(android.text.Layout.getDesiredWidth(row, 0, 6, item.getPaint()));
            row.setSpan(new android.text.style.LeadingMarginSpan.Standard(0, offset), 0, row.length(), 0);
            item.setTag(id);
            item.setText(row);
        }
        if (!"cookbook".equals(book.index.optString("id"))) return;
        line("Access", 24, INK).setPadding(0, dp(24), 0, dp(12));
        rule();
        destination("Offer this book to agents · " + (offered() ? "On" : "Off"), () -> {
            trail.remember(scroll.getScrollY());
            accessPage = true;
            render(false);
        });
    }

    private boolean offered() {
        return getPackageManager().getComponentEnabledSetting(new ComponentName(this, Lookup.class))
            == PackageManager.COMPONENT_ENABLED_STATE_ENABLED;
    }

    private void access() throws JSONException {
        link("‹   Contents", this::returnToPrevious);
        line("READ-ONLY LOOKUP", 13, RED).setPadding(0, dp(24), 0, dp(8));
        line(book.index.getString("title"), 31, INK).setAccessibilityHeading(true);
        rule();
        Switch enable = new Switch(this);
        enable.setText("Offer this book to agents");
        enable.setTextSize(16);
        enable.setTextColor(INK);
        enable.setMinHeight(dp(56));
        int[][] states = {{android.R.attr.state_checked}, {}};
        enable.setThumbTintList(new android.content.res.ColorStateList(states, new int[]{RED, MUTED}));
        enable.setTrackTintList(new android.content.res.ColorStateList(states, new int[]{0xffdfad9c, 0xffc6ccd0}));
        ComponentName service = new ComponentName(this, Lookup.class);
        PackageManager pm = getPackageManager();
        enable.setChecked(offered());
        page.addView(enable);
        rule();
        TextView detail = line(accessDescription(enable.isChecked()), 16, INK);
        line("Practice notes stay on this device.", 14, MUTED);
        enable.setOnCheckedChangeListener((v, checked) -> {
            pm.setComponentEnabledSetting(service, checked ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED :
                PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP);
            detail.setText(accessDescription(checked));
        });
    }

    private String accessDescription(boolean enabled) {
        return enabled ? "Agents can look up public chapters. Turn this off to stop new requests."
            : "Reading works offline. Turn this on to let agents look up public chapters.";
    }

    private void chapter(String id) throws Exception {
        JSONObject u = book.page(id);
        link("‹   Contents", () -> show(null));
        line(u.getString("title"), 31, INK).setAccessibilityHeading(true);
        prose = line(u.getString("body"), 18, INK);
        prose.setTypeface(Typeface.SERIF);
        JSONArray steps = u.getJSONArray("diagram");
        for (int i = 0; i < steps.length(); i++) {
            TextView v = line((i == 0 ? "" : "↓\n") + steps.getString(i), 16, RED);
            v.setBackgroundColor(0xfff3ede3);
            v.setGravity(Gravity.CENTER);
        }
        String[] fields = {"when","avoid","method","verify"};
        String[] labels = {"When to use it","Limits","Method","Check"};
        for (int i = 0; i < fields.length; i++) {
            line("\n" + labels[i], 16, RED).setTypeface(Typeface.DEFAULT_BOLD);
            line(u.getString(fields[i]), 16, INK);
        }
        line("\nSOURCES", 13, RED);
        JSONArray sources = u.getJSONArray("evidence");
        for (int i = 0; i < sources.length(); i++) {
            JSONObject source = sources.getJSONObject(i);
            Uri uri = Uri.parse(source.getString("url"));
            link(source.getString("title") + "  ↗", () -> {
                try { startActivity(new Intent(Intent.ACTION_VIEW, uri)); }
                catch (ActivityNotFoundException e) { Toast.makeText(this, uri.toString(), Toast.LENGTH_LONG).show(); }
            });
        }
        line("\nRELATED READING", 13, RED);
        for (int i = 0; i < u.getJSONArray("related").length(); i++) {
            String target = u.getJSONArray("related").getString(i);
            link(book.titles.getString(target), () -> show(target));
        }
        line("\nPRIVATE PRACTICE", 13, RED);
        if (local.contains(id)) {
            line(local.getString(id, ""), 16, INK);
            line("Recorded against edition " + local.getString(id + ".edition", ""), 14, MUTED);
        }
        link(local.contains(id) ? "Edit note" : "Add a practice note", () -> edit(id));
    }

    private void edit(String id) {
        android.app.AlertDialog.Builder dialog = new android.app.AlertDialog.Builder(this);
        LinearLayout editor = new LinearLayout(dialog.getContext());
        editor.setOrientation(LinearLayout.VERTICAL);
        editor.setPadding(dp(24), dp(22), dp(24), dp(4));
        TextView title = new TextView(dialog.getContext());
        title.setText("Private practice");
        title.setTextColor(INK);
        title.setTypeface(Typeface.SERIF);
        title.setTextSize(23);
        title.setAccessibilityHeading(true);
        editor.addView(title);
        TextView chapter = new TextView(dialog.getContext());
        chapter.setText(book.titles.optString(id));
        chapter.setTextColor(MUTED);
        chapter.setTextSize(14);
        chapter.setPadding(0, dp(5), 0, dp(14));
        editor.addView(chapter);
        EditText note = new EditText(dialog.getContext());
        note.setTextSize(17);
        note.setTextColor(INK);
        note.setHintTextColor(MUTED);
        note.setGravity(Gravity.TOP | Gravity.START);
        note.setMinLines(3);
        note.setMaxLines(5);
        note.setPadding(0, dp(8), 0, dp(12));
        editor.addView(note);
        note.setHint("Where did this work or fail?");
        String original = local.getString(id, "");
        note.setText(original);
        note.setSelection(note.length());
        android.app.AlertDialog window = dialog.setView(editor)
            .setPositiveButton("Save", (d, w) -> {
                String value = note.getText().toString().trim();
                if (!value.isEmpty()) {
                    local.edit().putString(id, value).putString(id + ".edition", book.index.optString("version")).apply();
                    render(true);
                }
            }).setNegativeButton("Cancel", null)
            .setNeutralButton(local.contains(id) ? "Remove" : null, (d, w) -> {
                local.edit().remove(id).remove(id + ".edition").apply();
                render(true);
            }).create();
        window.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE
            | WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE);
        window.show();
        note.requestFocus();
        Button save = window.getButton(DialogInterface.BUTTON_POSITIVE);
        save.setEnabled(false);
        note.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(android.text.Editable text) {
                String value = text.toString().trim();
                save.setEnabled(!value.isEmpty() && !value.equals(original));
            }
        });
        window.getButton(DialogInterface.BUTTON_NEGATIVE).setTextColor(INK);
        window.getButton(DialogInterface.BUTTON_NEUTRAL).setTextColor(MUTED);
    }
}
