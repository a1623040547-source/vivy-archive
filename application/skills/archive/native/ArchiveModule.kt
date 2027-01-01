package app.vivy.android

import android.content.Intent
import org.json.JSONObject

internal class ArchiveModule : SkillModule, SkillPages {
    override val id = "archive"
    override val routes = setOf(id)
    override val actions = setOf("lookup","refresh_book","restore_book","review_chapter")

    override fun launchActivity(host: Main, route: String): Boolean {
        if (route != id) return false
        host.startActivity(Intent(host, ArchiveReader::class.java))
        return true
    }

    override fun execute(guide: SkillGuide, request: JSONObject) {
        val host = guide.host
        if (request.optString("action") == "review_chapter") {
            val key = request.optString("query")
            val clear = key == "@clear"
            if (!clear && !key.matches(Regex("@book/cookbook/[0-9.]{5,17}/[a-z][a-z0-9_-]{0,63}")))
                return guide.fail("invalid_reference")
            val yes = guide.t("Helpful","有帮助")
            val no = guide.t("Not relevant","不相关")
            val choices = if (clear) emptyList() else listOf(SkillChoice(yes,""), SkillChoice(no,""))
            guide.ask(if (clear) guide.t("Clear chapter ratings?","清除章节评价？") else
                guide.t("Rate this chapter","评价此章节"),
                if (clear) guide.t("Your practice notes will stay.","将保留你的练习笔记。") else
                key.removePrefix("@book/") + guide.t(" · Saved only on this device."," · 仅保存在本机。"),
                if (clear) guide.t("Clear","清除") else "", choices) { choice ->
                val label = when {
                    clear && choice == ":action" -> "clear"
                    !clear && choice == yes -> "helpful"
                    !clear && choice == no -> "irrelevant"
                    else -> return@ask guide.fail("declined")
                }
                host.io.execute work@{
                    if (!guide.current()) return@work
                    val result = runCatching { ArchiveReview.record(host,key,label,System.currentTimeMillis()) }
                        .getOrDefault("unavailable")
                    host.runOnUiThread {
                        if (result!="cleared" && result!="recorded") guide.fail(result)
                        else guide.finish(JSONObject().put("ok",true).put("data",JSONObject().put("status",result)))
                    }
                }
            }
            return
        }
        if (request.optString("action") == "restore_book") {
            val expected=request.optString("version")
            if (!expected.matches(Regex("[0-9]{1,5}([.][0-9]{1,5}){2}"))) return guide.fail("invalid_edition")
            guide.ask("Restore previous book", "Replace Cookbook $expected with its previous offline edition? Notes stay private.", "Restore") {
                host.io.execute work@{
                    if (!guide.current()) return@work
                    val result=runCatching { ArchiveEdition.rollback(host,expected) }.getOrDefault("unavailable")
                    host.runOnUiThread {
                        if (result!="restored") guide.fail(result)
                        else guide.finish(JSONObject().put("ok",true).put("data",JSONObject().put("edition",result)))
                    }
                }
            }
            return
        }
        if (request.optString("action") == "refresh_book") {
            guide.confirm("Update book", "Check for new public chapters. Your notes stay on this device.", "Check") {
                host.io.execute work@{
                    if (!guide.current()) return@work
                    val result = runCatching { ArchiveEdition.refresh(host) { guide.current() } }.getOrNull()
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
        val consent=settings.getLong("offerRevision",0L)
        val edition=ArchiveEdition.generation
        fun enabled() = settings.getBoolean("offer", false) && settings.getLong("offerRevision",0L)==consent &&
            edition==ArchiveEdition.generation
        val practice=query.startsWith("@practice/")
        if(practice && !query.matches(Regex("@practice/[a-z][a-z0-9_-]{0,63}/[0-9.]{5,17}/[a-z][a-z0-9_-]{0,63}")))
            return guide.fail("invalid_reference")
        val key=if(practice) "@book/"+query.substringAfter('/')+"/method" else query
        if (!enabled()) return guide.fail("disabled")
        host.io.execute {
            val result = runCatching { ArchiveCatalog(ArchiveBook(host)).lookup(key) }.getOrNull()
            host.runOnUiThread {
                if (!enabled()) guide.fail("disabled")
                else if (result == null) guide.fail("unavailable")
                else if(practice && result.optString("status")=="found") {
                    guide.readingOnce(query.substringAfter('/'),::enabled) { ref ->
                        if(ref!=null)result.put("presentation",JSONObject().put("role",ref.role)
                            .put("revision",ref.revision).put("format",ref.format).put("purpose","reading"))
                        guide.finish(JSONObject().put("ok",true).put("data",result))
                    }
                } else guide.finish(JSONObject().put("ok",true).put("data",result))
            }
        }
    }
}
