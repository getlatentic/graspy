package com.latentic.graspy.mcp

/**
 * The tools a card's view answers its card with (apps/server/src/app/agent/details_answer.py and path_answer.py).
 * The server checks the answer when the view calls; the message the view sends after it carries the call, and
 * that turn checks it again and saves it. An answer is never kept for later: unsent, it is sent with the next
 * message instead.
 */
const val ANSWER_DETAILS = "answer_details"
const val ANSWER_PATH = "answer_path"

fun isAnsweringTool(name: String): Boolean = name == ANSWER_DETAILS || name == ANSWER_PATH
