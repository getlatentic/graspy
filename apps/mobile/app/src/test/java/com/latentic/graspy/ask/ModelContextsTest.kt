package com.latentic.graspy.ask

import com.latentic.graspy.mcp.MAX_CONTEXT
import org.junit.Assert.assertEquals
import org.junit.Test

/** The cards' contexts wait for their thread's next message, as the web keeps them. */
class ModelContextsTest {
    private val contexts = ModelContexts()

    @Test
    fun `a card's update replaces its last and goes only with its own thread`() {
        contexts.keep("t1", "m1", "first")
        contexts.keep("t1", "m1", "second")
        contexts.keep("t2", "m2", "other")

        assertEquals("second", contexts.pending("t1").text)
        assertEquals("other", contexts.pending("t2").text)
    }

    @Test
    fun `an empty update clears the card's`() {
        contexts.keep("t1", "m1", "kept")
        contexts.keep("t1", "m1", "")

        assertEquals("", contexts.pending("t1").text)
    }

    @Test
    fun `a send forgets only what it took`() {
        contexts.keep("t1", "m1", "taken")
        val taken = contexts.pending("t1")
        contexts.keep("t1", "m2", "later")
        contexts.sent(taken)

        assertEquals("later", contexts.pending("t1").text)
    }

    @Test
    fun `a card updated again while the send ran keeps its update`() {
        contexts.keep("t1", "m1", "first")
        val taken = contexts.pending("t1")
        contexts.keep("t1", "m1", "later")
        contexts.sent(taken)

        assertEquals("later", contexts.pending("t1").text)
    }

    @Test
    fun `a failed send forgets nothing`() {
        contexts.keep("t1", "m1", "kept")
        contexts.pending("t1")

        assertEquals("kept", contexts.pending("t1").text)
    }

    @Test
    fun `the latest cards fill the room the server takes, and at most eight are kept`() {
        val long = "x".repeat(MAX_CONTEXT - 10)
        contexts.keep("t1", "m1", "oldest")
        contexts.keep("t1", "m2", long)
        contexts.keep("t1", "m3", "new")

        assertEquals("$long\n\nnew", contexts.pending("t1").text)
        contexts.sent(contexts.pending("t1"))
        assertEquals("oldest", contexts.pending("t1").text)

        val many = ModelContexts()
        (1..9).forEach { many.keep("t", "m$it", "c$it") }
        assertEquals((2..9).joinToString("\n\n") { "c$it" }, many.pending("t").text)
    }
}
