CREATE TABLE aliases_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    spoken TEXT NOT NULL CHECK(length(spoken) BETWEEN 1 AND 400),
    locale TEXT NOT NULL CHECK(length(locale) BETWEEN 1 AND 400),
    reviewed INTEGER NOT NULL CHECK (reviewed IN (0,1)),
    evidence TEXT NOT NULL CHECK(length(evidence) BETWEEN 1 AND 400),
    key TEXT NOT NULL,
    review_state TEXT NOT NULL,
    roads_ref TEXT NOT NULL,
    roads_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES aliases_revisions (ref, revision),
    FOREIGN KEY (roads_ref,roads_revision) REFERENCES roads_revisions (ref, revision)
);
CREATE INDEX aliases_unwithdrawn_reference ON aliases_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX aliases_by_timestamp ON aliases_revisions (recorded_at, ref, revision);
CREATE VIEW aliases_current AS
    SELECT r.* FROM aliases_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM aliases_revisions AS v WHERE v.ref=r.ref
    );
