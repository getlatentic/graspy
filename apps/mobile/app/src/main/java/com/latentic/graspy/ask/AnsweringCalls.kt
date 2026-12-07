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
 * What the tutor never read or never finished answering, after the last reply of the right kind: a question is
 * read once any reply follows it, an answer is saved only once a reply completes (one kept as stopped, after a
 * stop or a failure, did not). A note the app wrote is no reply. A path the learner chose that the app has
 * already added, as a note after it says, is not sent again, nor its words; the message's other answers are.
 * As the web reads them (lib/tutor-turn.ts).
 */
fun unansweredIn(messages: List<ChatMessage>): Unanswered {
    val texts = learnersAfter(messages) { it.kind == MessageKind.TUTOR }
        .filterNot { (_, added) -> added }
        .map { (message, _) -> message.content }
    val calls = learnersAfter(messages) { it.kind == MessageKind.TUTOR && !it.metadata.stopped }
        .flatMap { (message, added) -> answeringCallsOf(message).filterNot { added && it.toolName() == ANSWER_PATH } }
    return Unanswered(texts, calls)
}

/** The learner's messages after the last reply [isReply] takes, each with whether the app noted its path added. */
private fun learnersAfter(messages: List<ChatMessage>, isReply: (ChatMessage) -> Boolean): List<Pair<ChatMessage, Boolean>> {
    val since = messages.drop(messages.indexOfLast(isReply) + 1)
    return since.mapIndexedNotNull { index, message ->
        if (message.kind == MessageKind.LEARNER) message to pathAdded(since, index) else null
    }
}

/** Whether the learner's message at [index] chose a path and the app noted it added, before their next message. */
private fun pathAdded(since: List<ChatMessage>, index: Int): Boolean {
    if (answeringCallsOf(since[index]).none { it.toolName() == ANSWER_PATH }) return false
    return since.drop(index + 1).takeWhile { it.kind != MessageKind.LEARNER }.any { it.kind == MessageKind.DONE }
}
