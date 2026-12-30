package dev.vivy.archive;

import android.app.Activity;
import android.content.*;
import android.content.pm.PackageManager;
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
    private LinearLayout page;
    private ScrollView scroll;
    private SharedPreferences local;
    private boolean handlingBack;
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
        scroll.setBackgroundColor(0xfffbf9f4);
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
        local = getSharedPreferences("practice", MODE_PRIVATE);
        try {
            book = new Book(getAssets());
            if (state != null) {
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

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (restorePosition == null) trail.remember(scroll.getScrollY());
        state.putInt("atIndex", trail.indexTop());
        state.putStringArrayList("chapters", trail.chapters());
        state.putIntegerArrayList("offsets", trail.offsets());
    }

    @Override public void onBackPressed() {
        if (!handlingBack) super.onBackPressed();
        else returnToPrevious();
    }

    private void returnToPrevious() {
        trail.back();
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

    private void link(CharSequence text, Runnable action) {
        TextView v = line("", 16, INK);
        v.setText(text);
        v.setMinHeight(dp(54));
        v.setGravity(Gravity.CENTER_VERTICAL);
        android.util.TypedValue value = new android.util.TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackground, value, true);
        v.setBackgroundResource(value.resourceId);
        v.setOnClickListener(x -> action.run());
        rule();
    }

    private void show(String id) {
        if (id == null) trail.contents();
        else trail.open(id, scroll.getScrollY());
        render(false);
    }

    private void render(boolean atNote) {
        String id = trail.chapter();
        if (handlingBack != (id != null)) {
            handlingBack = id != null;
            if (backHandler != null) backHandler.run();
        }
        page.removeAllViews();
        try {
            if (id == null) contents();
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
            scroll.scrollTo(0, atNote ? page.getHeight() : trail.top());
            return true;
        };
        observer.addOnPreDrawListener(restorePosition);
    }

    private float lineWidth(String text) {
        TextView view = new TextView(this);
        view.setTextSize(16);
        return view.getPaint().measureText(text);
    }

    private void contents() throws Exception {
        line("ARCHIVE     /     VOL. 01     /     " + book.index.getString("version"), 13, RED);
        line(book.index.getString("title"), 35, INK);
        line(book.index.getString("summary"), 16, MUTED);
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
        enable.setChecked(pm.getComponentEnabledSetting(service) == PackageManager.COMPONENT_ENABLED_STATE_ENABLED);
        enable.setOnCheckedChangeListener((v, checked) ->
            pm.setComponentEnabledSetting(service, checked ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED :
                PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP));
        page.addView(enable);
        line("Only published material is shared. Practice notes stay on this device.", 14, MUTED);
        line("\nCONTENTS", 13, RED);
        rule();
        int i = 0;
        for (Iterator<String> keys = book.titles.keys(); keys.hasNext();) {
            String id = keys.next();
            android.text.SpannableString row = new android.text.SpannableString(
                String.format(Locale.ROOT, "%02d     %s", ++i, book.titles.getString(id)));
            int offset = Math.round(lineWidth(row.subSequence(0, 7).toString()));
            row.setSpan(new android.text.style.LeadingMarginSpan.Standard(0, offset), 0, row.length(), 0);
            link(row, () -> show(id));
        }
    }

    private void chapter(String id) throws Exception {
        JSONObject u = book.page(id);
        link("‹   Contents", () -> show(null));
        line(u.getString("title"), 31, INK).setAccessibilityHeading(true);
        line(u.getString("body"), 18, INK).setTypeface(Typeface.SERIF);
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
