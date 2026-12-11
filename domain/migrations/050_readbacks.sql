CREATE TABLE readbacks_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    house_no INTEGER NOT NULL CHECK (house_no BETWEEN 1 AND 100000),
    incoming TEXT NOT NULL CHECK(length(incoming) BETWEEN 1 AND 400),
    purpose TEXT NOT NULL CHECK(length(purpose) BETWEEN 1 AND 400),
    delivery_form TEXT NOT NULL,
    usage TEXT NOT NULL,
    editions_ref TEXT NOT NULL,
    editions_revision INTEGER NOT NULL,
    roads_ref TEXT NOT NULL,
    roads_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES readbacks_revisions (ref, revision),
    FOREIGN KEY (editions_ref,editions_revision) REFERENCES editions_revisions (ref, revision),
    FOREIGN KEY (roads_ref,roads_revision) REFERENCES roads_revisions (ref, revision)
);
CREATE INDEX readbacks_unwithdrawn_reference ON readbacks_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX readbacks_by_timestamp ON readbacks_revisions (recorded_at, ref, revision);
CREATE VIEW readbacks_current AS
    SELECT r.* FROM readbacks_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM readbacks_revisions AS v WHERE v.ref=r.ref
    );
