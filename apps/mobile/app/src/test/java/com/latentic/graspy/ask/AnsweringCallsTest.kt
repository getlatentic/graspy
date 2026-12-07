package com.latentic.graspy.ask

import com.latentic.graspy.mcp.ANSWER_DETAILS
import com.latentic.graspy.mcp.ANSWER_PATH
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Test

/** A failed turn's questions and card answers go again with the next message, in the order the web sends them. */
class AnsweringCallsTest {
    private fun call(name: String, id: Int) = buildJsonObject {
        put("jsonrpc", "2.0")
        put("id", id)
        put("method", "tools/call")
        put("params", buildJsonObject {
            put("name", name)
            put("arguments", buildJsonObject { put("n", id) })
        })
    }

    private fun message(kind: MessageKind, text: String, calls: List<JsonObject> = emptyList(), stopped: Boolean = false) =
        ChatMessage(text, "t", kind, text, 0, MessageMetadata(appCalls = calls, stopped = stopped))

    private val tap = call("answer_practice", 1)
    private val form = call(ANSWER_DETAILS, 2)
    private val path = call(ANSWER_PATH, 3)

    @Test
    fun `questions the tutor never read are sent again with the next`() {
        val messages = listOf(
            message(MessageKind.LEARNER, "a"),
            message(MessageKind.TUTOR, "b"),
            message(MessageKind.LEARNER, "c"),
            message(MessageKind.FAILED, "x"),
            message(MessageKind.LEARNER, "d"),
        )

        assertEquals(listOf("c", "d"), unansweredIn(messages).texts)
    }

    @Test
    fun `a failed turn's card answers go again, its taps do not`() {
        val messages = listOf(
            message(MessageKind.TUTOR, "Which topics?"),
            message(MessageKind.LEARNER, "Add to my plan (2)", listOf(tap, path)),
            message(MessageKind.FAILED, "x"),
            message(MessageKind.LEARNER, "Continue", listOf(form)),
            message(MessageKind.FAILED, "x"),
        )

        val unanswered = unansweredIn(messages)

        assertEquals(listOf("Add to my plan (2)", "Continue"), unanswered.texts)
        assertEquals(listOf(path, form), unanswered.calls)
    }

    @Test
    fun `a path the app has already added is not asked again, and its note is no reply`() {
        val messages = listOf(
            message(MessageKind.TUTOR, "Which topics?"),
            message(MessageKind.LEARNER, "Add to my plan (2)", listOf(path)),
            message(MessageKind.DONE, "Added 2 topics"),
            message(MessageKind.LEARNER, "and chess?"),
        )

        val unanswered = unansweredIn(messages)

        assertEquals(listOf("and chess?"), unanswered.texts)
        assertEquals(emptyList<JsonObject>(), unanswered.calls)
    }

    @Test
    fun `an answer goes again when the connection dropped after the reply began, but not its words`() {
        val messages = listOf(
            message(MessageKind.TUTOR, "About you"),
            message(MessageKind.LEARNER, "Continue", listOf(form)),
            message(MessageKind.TUTOR, "Thanks, let me", stopped = true),
            message(MessageKind.FAILED, "x"),
        )

        val unanswered = unansweredIn(messages)

        assertEquals(emptyList<String>(), unanswered.texts)
        assertEquals(listOf(form), unanswered.calls)
    }

    @Test
    fun `a message whose path the app added keeps its form answer`() {
        val messages = listOf(
            message(MessageKind.TUTOR, "Which topics?"),
            message(MessageKind.LEARNER, "Add to my plan (2)", listOf(path, form)),
            message(MessageKind.DONE, "Added 2 topics"),
        )

        val unanswered = unansweredIn(messages)

        assertEquals(emptyList<String>(), unanswered.texts)
        assertEquals(listOf(form), unanswered.calls)
    }

    @Test
    fun `taps go first, then failed answers, then the message's own answer last`() {
        val again = call(ANSWER_DETAILS, 4)

        assertEquals(listOf(tap, path, form, again), callsToSend(listOf(again, tap), listOf(path, form)))
        assertEquals(listOf(tap), callsToSend(listOf(tap), emptyList()))
    }
}
