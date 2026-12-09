"""The tutor's tools that a resumed turn may call again: each only reads, or hands the app an action to
carry out, and changes nothing the server keeps."""

READ_ONLY_TOOLS = frozenset(
    {
        "calculate",
        "open_subject",
        "open_topic",
        "add_topic",
        "change_subjects",
        "rebuild_plan",
        "give_practice",
        "give_passage",
        "give_choice",
        "ask_about_you",
        "set_details",
        "set_language",
        "load_skill",
        "set_todo",
    }
)

# What a turn does besides its tools while the learner waits, shown as the tutor thinking. A resumed
# turn does it again, as it does a read-only tool.
FIRST_STEP_ACTIVITY = "first_step"
RESUMABLE = READ_ONLY_TOOLS | {FIRST_STEP_ACTIVITY}
