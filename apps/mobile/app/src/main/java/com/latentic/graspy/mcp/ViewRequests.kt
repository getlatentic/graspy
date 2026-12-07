package com.latentic.graspy.mcp

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/** As long as a message the learner types (TutorClient.MAX_MESSAGE). */
const val MAX_VIEW_MESSAGE = 2000

/** As the server takes it (apps/server/src/app/agent/model_context.py). */
const val MAX_CONTEXT = 1000

const val MESSAGES_PER_WINDOW = 5
const val CONTEXTS_PER_WINDOW = 20
private const val WINDOW_MS = 10_000L

/** A view's request the host will not take as sent; [code] is its JSON-RPC error. */
class ViewRequestRefused(message: String, val code: Int) : Exception(message)

private const val INVALID_REQUEST = -32600
private const val INVALID_PARAMS = -32602

private fun refused(why: String) = ViewRequestRefused(why, INVALID_PARAMS)

/** The text of a view's content blocks: text alone, as the host declares it takes. */
private fun textOf(content: JsonArray): String = content.joinToString("\n") { block ->
    val body = block as? JsonObject
    val text = body?.get("text") as? JsonPrimitive
    if (body?.string("type") != "text" || text == null || !text.isString) {
        throw refused("The host takes text blocks only, not ${body?.string("type")}")
    }
    text.content
}

private fun JsonObject.blocks(): JsonArray = this["content"] as? JsonArray ?: JsonArray(emptyList())

/** A view's ui/message as the learner's next message: some text, no longer than a message. */
fun messageText(params: JsonObject): String {
    val text = textOf(params.blocks()).trim()
    if (text.isEmpty()) throw refused("A message needs some text")
    if (text.length > MAX_VIEW_MESSAGE) throw refused("A message holds at most $MAX_VIEW_MESSAGE characters")
    return text
}

/** A view's ui/update-model-context as one text: its text blocks, then its structured content as JSON. Empty clears what the view kept. */
fun contextText(params: JsonObject): String {
    val structured = params["structuredContent"] as? JsonObject
    val text = listOfNotNull(textOf(params.blocks()).trim(), structured?.toString()).filter { it.isNotEmpty() }.joinToString("\n")
    if (text.length > MAX_CONTEXT) throw refused("The context holds at most $MAX_CONTEXT characters")
    return text
}

/** At most [limit] requests in any window: a view past it is refused until the window moves on. */
class RateLimit(private val limit: Int, private val now: () -> Long = System::currentTimeMillis) {
    private val times = ArrayDeque<Long>()

    @Synchronized
    fun take() {
        val at = now()
        while (times.isNotEmpty() && at - times.first() >= WINDOW_MS) times.removeFirst()
        if (times.size >= limit) throw ViewRequestRefused("Too many requests from this view; try again shortly", INVALID_REQUEST)
        times.addLast(at)
    }
}
