-- Tournaments, series and tournament matches (docs/casting_plan.md, section 4), as versioned JSON documents: `kind` is tournament / series / match, `id` TR{n} / TS{n} / TM{n}
-- (numbered by `counters`), the columns are what the lists are read by, `data` is the whole document. Every write names the version it replaces (`version`), so two writes
-- at once (two Ready presses, an edit and a start) cannot both win.
CREATE TABLE tournament_docs (
    kind TEXT NOT NULL,
    id TEXT NOT NULL,
    tournament_id TEXT NOT NULL DEFAULT '',
    account_a TEXT NOT NULL DEFAULT '',
    account_b TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (kind, id)
);
CREATE INDEX tournament_docs_by_tournament ON tournament_docs (kind, tournament_id);
CREATE INDEX tournament_docs_by_a ON tournament_docs (kind, account_a);
CREATE INDEX tournament_docs_by_b ON tournament_docs (kind, account_b);
