-- The subjects of a class, as the first learner of it was shown them (the subjects card the tutor
-- offers a new learner): listed once by the model and kept, so every later learner of the class
-- sees the same list and none waits for it. `class_key` names a class of the education catalogue
-- (its system and level), so no row is about a learner and no more rows exist than classes do.
CREATE TABLE class_subjects (
    class_key TEXT PRIMARY KEY,
    subjects TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
