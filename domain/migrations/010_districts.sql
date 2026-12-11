CREATE TABLE districts_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ward TEXT NOT NULL CHECK(length(ward) BETWEEN 1 AND 400),
    postcode TEXT NOT NULL CHECK(length(postcode) BETWEEN 1 AND 400),
    boundaries TEXT NOT NULL CHECK(length(boundaries) BETWEEN 1 AND 400),
    display TEXT NOT NULL,
    hamlet_ok INTEGER NOT NULL CHECK (hamlet_ok IN (0,1)),
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES districts_revisions (ref, revision)
);
CREATE INDEX districts_unwithdrawn_reference ON districts_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX districts_by_timestamp ON districts_revisions (recorded_at, ref, revision);
CREATE VIEW districts_current AS
    SELECT r.* FROM districts_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM districts_revisions AS v WHERE v.ref=r.ref
    );
