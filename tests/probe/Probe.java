package dev.vivy.probe;

import android.app.Activity;
import android.content.*;
import android.os.*;
import org.json.JSONObject;
import java.util.UUID;

public final class Probe extends Activity implements ServiceConnection {
    private final String nonce = UUID.randomUUID().toString();
    private String[] queries = {"专业知识来源","反例实验","关联索引","模型预评估","recent notes slow to open",
        "play a record","decision","provenance","experiment","representation","index","evaluation","personalization","release","",
        "experiment/replay","decision/replay","最近五条笔记打开很慢","给列表加索引后回调次数少了，手机会更快吗",
        "@profile", "provenance/method", "absent/method"};
    private String[] expected = {"provenance","experiment","index","evaluation","decision","no_match"};
    private int n;
    private Messenger service;
    private long start;

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        Intent intent = new Intent("app.vivy.action.ROUTINE_V1").setClassName("dev.vivy.archive","dev.vivy.archive.Lookup");
        start = SystemClock.elapsedRealtime();
        if (!bindIsolatedService(intent, BIND_AUTO_CREATE, "test" + nonce.replace("-", ""), getMainExecutor(), this))
            done("disabled");
    }

    private void done(String status) {
        android.util.Log.i("ArchiveProbe", status);
        finish();
    }

    @Override public void onServiceConnected(ComponentName name, IBinder binder) {
        service = new Messenger(binder);
        send();
    }
    @Override public void onServiceDisconnected(ComponentName name) { done("FAIL disconnected"); }

    private void send() {
        try {
            Message msg = Message.obtain(null, 1);
            Bundle data = msg.getData();
            data.putString("nonce", nonce);
            data.putString("entry", "cookbook");
            data.putString("stdin", queries[n]);
            msg.replyTo = new Messenger(new Handler(Looper.getMainLooper(), this::receive));
            service.send(msg);
        } catch (RemoteException e) { done("FAIL send"); }
    }

    private boolean receive(Message message) {
        try {
            Bundle b = message.getData();
            String output = b.getString("output");
            JSONObject result = new JSONObject(output);
            boolean valid = nonce.equals(b.getString("nonce")) && message.what == 1 && "ok".equals(b.getString("status"))
                && output.getBytes("UTF-8").length <= 4096 && !output.contains("PrivateSample") && !result.has("body");
            if (n < 5) valid &= expected[n].equals(result.getJSONArray("units").getJSONObject(0).getString("id"));
            else if (n == 5) valid &= "no_match".equals(result.getString("status"));
            else if (n == 14) valid &= "empty_query".equals(result.getString("status"));
            else if (n == 15) valid &= result.getJSONObject("reproduction").getJSONArray("cases").length() == 2;
            else if (n == 16) valid &= "no_match".equals(result.getString("status"));
            else if (n == 19) valid &= "off".equals(result.getString("status"));
            else if (n == 20) valid &= "method-v1".equals(result.getString("strategy"))
                && new JSONObject(result.getString("payload")).has("method") && !result.has("evidence");
            else if (n == 21) valid &= "no_match".equals(result.getString("status"));
            else if (n >= 17) valid &= "experiment".equals(result.getJSONArray("units").getJSONObject(n == 17 ? 1 : 0).getString("id"));
            else valid &= queries[n].equals(result.getString("id")) && result.getJSONArray("evidence").length() > 0;
            if (n == 4) valid &= "experiment".equals(result.getJSONArray("units").getJSONObject(1).getString("id"));
            if (!valid) throw new Exception(output);
            android.util.Log.i("ArchiveProbe", "PASS " + n + " bytes=" + output.getBytes("UTF-8").length +
                " ms=" + (SystemClock.elapsedRealtime()-start));
            start = SystemClock.elapsedRealtime();
            if (++n < queries.length) send();
            else { unbindService(this); done("PASS all"); }
        } catch (Exception e) { done("FAIL " + n + " " + e); }
        return true;
    }
}
