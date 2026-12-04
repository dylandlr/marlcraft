PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE messages (
    id INTEGER PRIMARY KEY,
    sender TEXT NOT NULL,
    recipient TEXT,
    body TEXT NOT NULL CHECK (length(body) BETWEEN 1 AND 240),
    reply_to INTEGER REFERENCES messages(id),
    sent_at TEXT NOT NULL,
    CHECK (recipient IS NULL OR sender <> recipient)
);

CREATE TABLE reads (
    agent TEXT NOT NULL,
    message_id INTEGER NOT NULL REFERENCES messages(id),
    read_at TEXT NOT NULL,
    PRIMARY KEY (agent, message_id)
);

CREATE INDEX messages_inbox ON messages (recipient, id);
