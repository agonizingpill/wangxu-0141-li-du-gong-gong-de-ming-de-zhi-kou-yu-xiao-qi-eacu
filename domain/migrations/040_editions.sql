CREATE TABLE editions_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    edition INTEGER NOT NULL CHECK (edition BETWEEN 1 AND 10000),
    effective TEXT NOT NULL CHECK(length(effective) BETWEEN 1 AND 400),
    approver TEXT NOT NULL CHECK(length(approver) BETWEEN 1 AND 400),
    effective_on TEXT NOT NULL,
    approved_terms INTEGER NOT NULL CHECK (approved_terms BETWEEN 1 AND 10000),
    aliases_ref TEXT NOT NULL,
    aliases_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES editions_revisions (ref, revision),
    FOREIGN KEY (aliases_ref,aliases_revision) REFERENCES aliases_revisions (ref, revision)
);
CREATE INDEX editions_unwithdrawn_reference ON editions_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX editions_by_timestamp ON editions_revisions (recorded_at, ref, revision);
CREATE VIEW editions_current AS
    SELECT r.* FROM editions_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM editions_revisions AS v WHERE v.ref=r.ref
    );


CREATE TABLE address_edition_members (
    edition TEXT NOT NULL,
    edition_rev INTEGER NOT NULL,
    alias TEXT NOT NULL,
    alias_revision INTEGER NOT NULL,
    PRIMARY KEY (edition,edition_rev,alias),
    FOREIGN KEY(edition,edition_rev) REFERENCES editions_revisions(ref,revision),
    FOREIGN KEY(alias,alias_revision) REFERENCES aliases_revisions(ref,revision)
);
CREATE INDEX version_address_members ON address_edition_members(alias,alias_revision);
