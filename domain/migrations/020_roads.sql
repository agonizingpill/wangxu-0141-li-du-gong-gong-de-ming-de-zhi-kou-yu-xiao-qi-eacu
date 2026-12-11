CREATE TABLE roads_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    official TEXT NOT NULL CHECK(length(official) BETWEEN 1 AND 400),
    first_no INTEGER NOT NULL CHECK (first_no BETWEEN 1 AND 100000),
    last_no INTEGER NOT NULL CHECK (last_no BETWEEN 1 AND 100000),
    parity TEXT NOT NULL CHECK(length(parity) BETWEEN 1 AND 400),
    numbering TEXT NOT NULL,
    door_count INTEGER NOT NULL CHECK (door_count BETWEEN 1 AND 100000),
    districts_ref TEXT NOT NULL,
    districts_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES roads_revisions (ref, revision),
    FOREIGN KEY (districts_ref,districts_revision) REFERENCES districts_revisions (ref, revision)
);
CREATE INDEX roads_unwithdrawn_reference ON roads_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX roads_by_timestamp ON roads_revisions (recorded_at, ref, revision);
CREATE VIEW roads_current AS
    SELECT r.* FROM roads_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM roads_revisions AS v WHERE v.ref=r.ref
    );
