package com.latentic.graspy.ask

import com.latentic.graspy.mcp.ANSWER_PATH
import com.latentic.graspy.mcp.isAnsweringTool
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/** The tool a tools/call request names. */
fun JsonObject.toolName(): String? = ((this["params"] as? JsonObject)?.get("name") as? JsonPrimitive)?.contentOrNull

private fun JsonObject.answersACard(): Boolean = toolName()?.let(::isAnsweringTool) == true

/** The answering calls a message carries, in the order the views made them. */
fun answeringCallsOf(message: ChatMessage): List<JsonObject> = message.metadata.appCalls.filter { it.answersACard() }

/**
 * The calls a turn sends: the taps, then the answers of messages whose turns failed, then the message's own
 * answer last. The server keeps the newest calls past its cap and takes the last answer of a card as its
 * answer, so an answer is never dropped for a tap. The web sends them in this order (lib/answering-calls.ts).
 */
fun callsToSend(own: List<JsonObject>, failedAnswers: List<JsonObject>): List<JsonObject> {
    val (answers, taps) = own.partition { it.answersACard() }
    return taps + failedAnswers + answers
}

/** What the tutor never read: the questions, and the cards' answers those messages carried. */
data class Unanswered(val texts: List<String> = emptyList(), val calls: List<JsonObject> = emptyList())

/**
 * Questions whose turns failed, so the tutor never read them. The server saves a card's answer only with a
 * reply, so the next message carries those answers again. A note the app wrote is not an answer: it can come
 * before the tutor's reply. A path the learner chose that the app has already added, as its note says, is
 * not asked again. As the web reads them (lib/tutor-turn.ts).
 */
fun unansweredIn(messages: List<ChatMessage>): Unanswered {
    val answered = messages.indexOfLast { it.kind == MessageKind.TUTOR }
    val since = messages.drop(answered + 1)
    val missed = since.filterIndexed { index, message ->
        message.kind == MessageKind.LEARNER && !(addsPath(message) && since.getOrNull(index + 1)?.kind == MessageKind.DONE)
    }
    return Unanswered(missed.map { it.content }, missed.flatMap(::answeringCallsOf))
}

private fun addsPath(message: ChatMessage) = answeringCallsOf(message).any { it.toolName() == ANSWER_PATH }
