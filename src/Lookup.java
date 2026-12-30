package dev.vivy.archive;

import android.app.Service;
import android.content.Intent;
import android.os.*;
import java.util.UUID;

/** The isolated process can see public APK assets only. */
public final class Lookup extends Service {
    // One main-looper handler per isolated service. Keep only the published
    // catalogue, never callers' queries, chapter bodies or reply objects.
    private Book book;

    @Override public IBinder onBind(Intent intent) {
        if (!android.os.Process.isIsolated()) return null;
        return new Messenger(new Handler(Looper.getMainLooper(), this::answer)).getBinder();
    }

    private boolean answer(Message request) {
        if (request.what != 1 || request.replyTo == null) return true;
        try {
            Bundle data = request.getData();
            String nonce = data.getString("nonce");
            if (!UUID.fromString(nonce).toString().equals(nonce) ||
                    !"cookbook".equals(data.getString("entry"))) return true;
            String text = data.getString("stdin", "");
            String output;
            try {
                if (book == null) book = new Book(getAssets());
                output = book.query(text);
            } catch (Exception invalid) {
                output = "{\"status\":\"unavailable\"}";
            }
            Message reply = Message.obtain(null, 1);
            Bundle result = new Bundle();
            result.putString("nonce", nonce);
            result.putString("status", "ok");
            result.putString("output", output);
            reply.setData(result);
            request.replyTo.send(reply);
        } catch (RuntimeException | RemoteException invalidCaller) {
            // An invalid or disconnected caller gets no response.
        }
        return true;
    }
}
