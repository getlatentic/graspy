package com.latentic.graspy.mcp

import com.latentic.graspy.plan.LearnerPlan
import com.latentic.graspy.plan.LearnerRecord
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okhttp3.HttpUrl.Companion.toHttpUrl
import org.junit.Assert.assertEquals
import org.junit.Test

/** A card's answer is checked now with the learner's context, as the web's host sends it; a tap may be kept. */
class ViewCallTest {
    private val learner = buildJsonObject { put("planLanguage", "Spanish") }
    private val heard = mutableListOf<String>()

    private val server = object : ViewServer {
        override suspend fun view(uri: String) = throw UnsupportedOperationException()

        override suspend fun call(name: String, arguments: JsonObject): JsonObject {
            heard += "call $name"
            return JsonObject(emptyMap())
        }

        override suspend fun answer(name: String, arguments: JsonObject, learner: JsonObject): JsonObject {
            heard += "answer $name with $learner"
            return JsonObject(emptyMap())
        }

        override suspend fun openToolView(name: String, arguments: JsonObject) = throw UnsupportedOperationException()
    }

    @Test
    fun `answers go with the learner's context, taps by the outbox`() = runBlocking {
        for (name in listOf(ANSWER_DETAILS, ANSWER_PATH, "answer_practice")) server.viewCall(name, JsonObject(emptyMap())) { learner }

        assertEquals(
            listOf("answer $ANSWER_DETAILS with $learner", "answer $ANSWER_PATH with $learner", "call answer_practice"),
            heard,
        )
    }

    @Test
    fun `the learner's context rides as the call's _meta`() = runBlocking {
        val server = FakeGraspyServer(LearnerPlan(planId = "plan-1"), LearnerRecord())
        val meta = buildJsonObject { put("learner", learner) }

        McpClient(server.calls, "https://api.graspy.test/mcp".toHttpUrl()).callTool("lesson_progress", JsonObject(emptyMap()), meta)

        assertEquals(meta, server.toolParams.single()["_meta"])
    }
}
