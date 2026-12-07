package com.latentic.graspy.ask

import com.latentic.graspy.mcp.isAnsweringTool
import kotlinx.serialization.json.JsonObject

/**
 * What the cards' views did since the learner's last message, which the next carries: each tap once, and each
 * card's latest answer, by the message that holds the card. As the web's host keeps them (hooks/use-app-host.ts).
 */
class PendingCalls {
    private var taps = emptyList<JsonObject>()
    private var answers = mapOf<String, JsonObject>()

    /** A tools/call request the view of the card [cardId] made. */
    @Synchronized
    fun called(cardId: String, call: JsonObject) {
        when {
            call.toolName()?.let(::isAnsweringTool) == true -> answers = answers - cardId + (cardId to call)
            taps.none { it["params"] == call["params"] } -> taps = taps + call
        }
    }

    /** The calls for the next message, the answers last; none wait after. */
    @Synchronized
    fun take(): List<JsonObject> = (taps + answers.values).also {
        taps = emptyList()
        answers = emptyMap()
    }
}
