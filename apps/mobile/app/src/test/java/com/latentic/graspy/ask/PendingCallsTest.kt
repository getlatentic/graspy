package com.latentic.graspy.ask

import com.latentic.graspy.mcp.ANSWER_DETAILS
import com.latentic.graspy.mcp.ANSWER_PATH
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Test

/** What the next message carries of the cards' calls: each tap once, each card's latest answer last. */
class PendingCallsTest {
    private val pending = PendingCalls()

    private fun call(name: String, n: Int) = buildJsonObject {
        put("jsonrpc", "2.0")
        put("id", n)
        put("method", "tools/call")
        put("params", buildJsonObject {
            put("name", name)
            put("arguments", buildJsonObject { put("n", n) })
        })
    }

    @Test
    fun `a card answered again is its later answer, the latest last, and another card answer stays`() {
        val first = call(ANSWER_PATH, 1)
        val again = call(ANSWER_PATH, 2)
        val otherCard = call(ANSWER_PATH, 3)
        val tap = call("answer_practice", 4)

        pending.called("card-a", first)
        pending.called("card-b", otherCard)
        pending.called("card-a", again)
        pending.called("card-c", tap)
        pending.called("card-c", buildJsonObject { put("id", 5); put("params", tap["params"]!!) })

        assertEquals(listOf(tap, otherCard, again), pending.take())
    }

    @Test
    fun `nothing waits once taken`() {
        pending.called("card-a", call(ANSWER_DETAILS, 1))
        pending.take()

        assertEquals(emptyList<JsonObject>(), pending.take())
    }
}
