package app.vivy.android;

import android.content.ContextWrapper;
import java.io.*;
import java.util.zip.GZIPOutputStream;
import org.json.*;

/** Run with app_process in an empty, isolated temporary directory. */
public final class EditionProbe extends ContextWrapper {
    private final File root;
    EditionProbe(File root) { super(null); this.root=root; }
    @Override public File getNoBackupFilesDir() { return root; }
    static void check(boolean ok) { if(!ok) throw new AssertionError(); }
    static byte[] encode(JSONObject obj) throws Exception {
        ByteArrayOutputStream buf=new ByteArrayOutputStream();
        try(GZIPOutputStream out=new GZIPOutputStream(buf)) { out.write(obj.toString().getBytes("UTF-8")); }
        return buf.toByteArray();
    }
    public static void main(String[] args) throws Exception {
        File dir=new File(args[0]);
        check(dir.isDirectory() && dir.list().length==0);
        EditionProbe host=new EditionProbe(dir);
        ArchiveBook original=new ArchiveBook(host);
        String v=original.index.getString("version");
        String key="@book/cookbook/"+v+"/experiment";
        check("declined".equals(ArchiveReview.record(host,key,"",1)));
        check(ArchiveReview.candidates(host).length()==0);
        check("recorded".equals(ArchiveReview.record(host,key,"helpful",2)));
        check("recorded".equals(ArchiveReview.record(host,key,"irrelevant",3)));
        check(ArchiveReview.candidates(host).length()==1);
        check("irrelevant".equals(ArchiveReview.candidates(host).getJSONObject(0).getString("label")));
        JSONObject next=ArchiveEdition.load(host);
        next.getJSONObject("catalog.json").put("version","2.0.0");
        check("updated".equals(ArchiveEdition.accept(host,encode(next))));
        ArchiveCatalog active=new ArchiveCatalog(new ArchiveBook(host));
        check(active.lookup(key).getString("status").equals("edition_changed"));
        check("stale_reference".equals(ArchiveReview.record(host,key,"helpful",4)));
        check(ArchiveReview.candidates(host).getJSONObject(0).getString("reference").equals(key));
        System.out.println(ArchiveReview.candidates(host).toString());
        check("cleared".equals(ArchiveReview.record(host,"@clear","clear",5)));
        check(ArchiveReview.candidates(host).length()==0);
        check("edition_changed".equals(ArchiveEdition.rollback(host,v)));
        // Simulate interruption after the new backup and before replacing the active edition.
        File stranded=new File(dir,"archive.cookbook.previous.30000000000");
        try(FileOutputStream out=new FileOutputStream(stranded)) { out.write(encode(next)); }
        check("restored".equals(ArchiveEdition.rollback(host,"2.0.0")));
        check("unavailable".equals(ArchiveEdition.rollback(host,v)));
        JSONObject mock=ArchiveEdition.load(host);
        mock.getJSONObject("catalog.json").put("id","fixture");
        ArchiveCatalog both=new ArchiveCatalog(new ArchiveBook(host),new ArchiveBook(mock));
        check(both.lookup("@catalog").getJSONArray("books").length()==2);
        check(both.lookup("@search/sqlite").getJSONArray("results").length()==2);
        check(both.lookup(key+"/method").getString("book").equals("cookbook"));
        check(both.lookup(key.replace("cookbook","fixture")).getString("book").equals("fixture"));
        check(new ArchiveCatalog(original).lookup(key.replace("cookbook","fixture")).getString("status").equals("no_match"));
        check(new ArchiveCatalog().lookup("@catalog").getJSONArray("books").length()==0);
        check(both.lookup("@search/zzzz000").getString("status").equals("no_match"));
        check(both.lookup(key+"ZZZ").getString("status").equals("no_match"));
        check("recorded".equals(ArchiveReview.record(host,"@book/cookbook/"+v+"/evaluation","irrelevant",10)));
        System.out.println("review="+ArchiveReview.candidates(host).toString());
        System.out.println("PASS version pin, rollback, stale action, scoped lookup and missing knowledge");
    }
}
