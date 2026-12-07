package com.latentic.graspy.ask

import com.latentic.graspy.mcp.MAX_CONTEXT

/** What a send takes of the cards' contexts: the text, and how far it reaches. */
data class PendingContext(val text: String, val upTo: Long)

/**
 * What the chat's cards last asked to keep in the tutor's context (ui/update-model-context), by the message
 * that holds each card: a card's update replaces its last. They wait for the learner's next message in the
 * card's thread and are forgotten once that message is answered. As the web keeps them (ui-apps/model-contexts.ts).
 */
class ModelContexts {
    private class Kept(val threadId: String, val text: String, val seq: Long)

    // In the order kept, so the first is the oldest.
    private val byCard = LinkedHashMap<String, Kept>()
    private var seq = 0L

    @Synchronized
    fun keep(threadId: String, cardId: String, text: String) {
        byCard.remove(cardId)
        if (text.isEmpty()) return
        seq += 1
        byCard[cardId] = Kept(threadId, text, seq)
        if (byCard.size > MAX_CARDS) byCard.remove(byCard.keys.first())
    }

    /** The thread's cards' contexts, the latest last, as one text the server takes whole. */
    @Synchronized
    fun pending(threadId: String): PendingContext {
        var text = ""
        for (entry in byCard.values.filter { it.threadId == threadId }.asReversed()) {
            val next = if (text.isEmpty()) entry.text else "${entry.text}\n\n$text"
            if (next.length > MAX_CONTEXT) break
            text = next
        }
        return PendingContext(text, seq)
    }

    /** Forgets what a send took of the thread's contexts; an update made since stays. */
    @Synchronized
    fun sent(threadId: String, pending: PendingContext) {
        byCard.values.removeAll { it.threadId == threadId && it.seq <= pending.upTo }
    }

    private companion object {
        // One for each card on screen that keeps one; past this the oldest card's is dropped.
        const val MAX_CARDS = 8
    }
}
