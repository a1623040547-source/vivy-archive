package app.vivy.android

import android.content.Intent
import org.json.JSONObject

internal class ArchiveModule : SkillModule, SkillPages {
    override val id = "archive"
    override val routes = setOf(id)
    override val actions = setOf("lookup","refresh_book")

    override fun launchActivity(host: Main, route: String): Boolean {
        if (route != id) return false
        host.startActivity(Intent(host, ArchiveReader::class.java))
        return true
    }

    override fun execute(guide: SkillGuide, request: JSONObject) {
        val host = guide.host
        if (request.optString("action") == "refresh_book") {
            guide.confirm("Update book", "Check for new public chapters. Your notes stay on this device.", "Check") {
                host.io.execute {
                    val result = runCatching { ArchiveEdition.refresh(host) }.getOrNull()
                    host.runOnUiThread {
                        if (result == null) guide.fail("edition_unavailable")
                        else guide.finish(JSONObject().put("ok",true).put("data",JSONObject().put("edition",result)))
                    }
                }
            }
            return
        }
        val query = request.optString("query").trim()
        if (request.optString("action") != "lookup" || query.length !in 1..512) return guide.fail("invalid_query")
        val settings = host.getSharedPreferences("archive.practice", 0)
        fun enabled() = settings.getBoolean("offer", false)
        if (!enabled()) return guide.fail("disabled")
        host.io.execute {
            val result = runCatching { JSONObject(ArchiveBook(host).query(query)) }.getOrNull()
            host.runOnUiThread {
                if (!enabled()) guide.fail("disabled")
                else if (result == null) guide.fail("unavailable")
                else guide.finish(JSONObject().put("ok",true).put("data",result))
            }
        }
    }
}
