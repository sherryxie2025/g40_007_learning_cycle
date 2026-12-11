-- A3 learning-cycle schema: object-centric event log in three tables
-- (object, event, event_object), as described on slides 3 and 13 of the
-- course project deck. One cycle = the events sharing a cycle_id.

DROP TABLE IF EXISTS event_object;
DROP TABLE IF EXISTS event;
DROP TABLE IF EXISTS object;

-- Things that events touch: model/tool versions, trials, approvals,
-- publications, sites, organizations.
CREATE TABLE object (
    object_id    TEXT PRIMARY KEY,
    cycle_id     TEXT NOT NULL,
    object_type  TEXT NOT NULL CHECK (object_type IN
                 ('artifact','evaluation','approval','publication','site','organization')),
    label        TEXT NOT NULL,
    external_id  TEXT,             -- NCT id, DOI, IRB number, ...
    attributes   TEXT              -- JSON: design tier, version, derived_from, ...
);

-- One row per *candidate observation* of an event. Several sources can date
-- the same event differently; candidate_rank = 1 is the one chosen by the
-- source-precedence rule in docs/codebook.md, the others are kept so the
-- disagreement can be reported as uncertainty.
CREATE TABLE event (
    event_id        TEXT PRIMARY KEY,
    cycle_id        TEXT NOT NULL,
    event_type      TEXT NOT NULL CHECK (event_type IN
                    ('develop_validate','review','deploy_start','evaluation_end',
                     'disseminate','reassess',            -- six core types
                     'register')),                        -- auxiliary (see codebook §4)
    candidate_rank  INTEGER NOT NULL DEFAULT 1,
    status          TEXT NOT NULL CHECK (status IN ('D','u','-')),
    date_point      TEXT,          -- ISO date used for point estimates (NULL unless D)
    date_lo         TEXT,          -- earliest date consistent with the record
    date_hi         TEXT,          -- latest date consistent with the record
    precision       TEXT CHECK (precision IN ('day','month','year','bound')),
    outcome         TEXT,          -- review: approved/sent_back/denied; reassess: revise/continue/retire
    source_id       TEXT NOT NULL, -- key into config/sources.json
    source_kind     TEXT NOT NULL,
    date_basis      TEXT NOT NULL, -- what the date is anchored on
    evidence        TEXT           -- verbatim snippet the extractor matched
);

CREATE TABLE event_object (
    event_id   TEXT NOT NULL REFERENCES event(event_id),
    object_id  TEXT NOT NULL REFERENCES object(object_id),
    qualifier  TEXT NOT NULL,      -- role of the object in the event
    PRIMARY KEY (event_id, object_id, qualifier)
);
