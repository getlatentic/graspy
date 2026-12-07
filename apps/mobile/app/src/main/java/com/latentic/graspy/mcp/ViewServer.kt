package com.latentic.graspy.mcp

import kotlinx.serialization.json.JsonObject

/** Where views and their tools come from, as the learner reaches them. */
interface ViewServer {
    suspend fun view(uri: String): UiView

    /** A view's own call; kept to send later while the server cannot be reached. */
    suspend fun call(name: String, arguments: JsonObject): JsonObject

    /**
     * A card's answer ([isAnsweringTool]), checked now against [learner], the context the learner's turns
     * carry, as the turn will check it; never kept to send later. Where cards are not answered, refused.
     */
    suspend fun answer(name: String, arguments: JsonObject, learner: JsonObject): JsonObject =
        throw McpRefusal("$name is not answered here")

    suspend fun openToolView(name: String, arguments: JsonObject): ViewCard
}

/** A view's tools/call as the host makes it: a card's answer is checked now against [learner], any other call
 * may be kept to send later. */
suspend fun ViewServer.viewCall(name: String, arguments: JsonObject, learner: () -> JsonObject): JsonObject =
    if (isAnsweringTool(name)) answer(name, arguments, learner()) else call(name, arguments)
