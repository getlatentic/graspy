package com.latentic.graspy.ask

import com.latentic.graspy.mcp.ANSWER_PATH
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

/** What goes beside the learner's words, in the data part the server reads (apps/server/src/app/agent/app_tools.py). */
class TutorRequestTest {
    private val server = MockWebServer().apply { start() }
    private val client = TutorClient(OkHttpClient(), server.url("/a2a"))

    @After
    fun stop() = server.shutdown()

    private fun partsOf(turn: TutorTurn): List<JsonObject> {
        server.enqueue(MockResponse().setResponseCode(400))
        assertThrows(TutorUnreachable::class.java) { runBlocking { client.ask(turn, object : TurnListener {}) } }
        val body = Json.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        return body["params"]!!.jsonObject["message"]!!.jsonObject["parts"]!!.jsonArray.map { it.jsonObject }
    }

    @Test
    fun `calls, unanswered questions and the cards' context go in one data part`() {
        val path = buildJsonObject {
            put("jsonrpc", "2.0")
            put("id", 1)
            put("method", "tools/call")
            put("params", buildJsonObject {
                put("name", ANSWER_PATH)
                put("arguments", buildJsonObject {})
            })
        }

        val parts = partsOf(TutorTurn("Next", null, buildJsonObject {}, listOf(path), listOf("Add to my plan"), "On question 2"))

        assertEquals(buildJsonObject { put("text", "Next") }, parts[0])
        val beside = buildJsonObject {
            put("appCalls", buildJsonArray { add(path) })
            put("unanswered", buildJsonArray { add(JsonPrimitive("Add to my plan")) })
            put("modelContext", "On question 2")
        }
        assertEquals(buildJsonObject { put("data", beside) }, parts[1])
    }

    @Test
    fun `a message with nothing beside it is its words alone`() {
        assertEquals(1, partsOf(TutorTurn("Next", null, buildJsonObject {})).size)
    }
}
