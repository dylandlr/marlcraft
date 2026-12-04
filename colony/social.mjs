import { DatabaseSync } from 'node:sqlite';

const PAGE_SIZE = 8;
const text = { type: 'string', description: 'Up to 240 characters. Do not include double quotes.' };
const messageId = { type: 'int', description: 'Message ID', domain: [1, Number.MAX_SAFE_INTEGER, '[]'] };

export function colonyCommands(env = process.env) {
    const mode = env.MC_COLONY_MODE;
    if (mode !== 'mail' && mode !== 'board') return [];

    const agents = JSON.parse(env.MC_COLONY_AGENTS);
    const names = new Map(agents.map(name => [name.toLowerCase(), name]));
    let db;
    function database() {
        if (!db) {
            db = new DatabaseSync(env.MC_COLONY_DB);
            db.exec('PRAGMA busy_timeout = 2000; PRAGMA foreign_keys = ON;');
        }
        return db;
    }

    function send(sender, recipient, message, replyTo = null) {
        const body = message.trim();
        if (!body || [...body].length > 240) return 'Message must be 1–240 characters.';
        const result = database().prepare(`
            INSERT INTO messages(sender, recipient, body, reply_to, sent_at) VALUES (?, ?, ?, ?, ?)
        `).run(sender, recipient, body, replyTo, new Date().toISOString());
        return `Stored ${recipient ? `mail for ${recipient}` : 'public note'} as #${result.lastInsertRowid}.`;
    }

    function visible(agent, id) {
        return database().prepare(`
            SELECT id, sender, recipient, body, reply_to FROM messages
            WHERE id = ? AND (sender = ? OR recipient = ? OR (? AND recipient IS NULL))
        `).get(id, agent, agent, Number(mode === 'board'));
    }

    function read(agent, rows, empty) {
        if (!rows.length) return empty;
        const mark = database().prepare(`
            INSERT OR IGNORE INTO reads(agent, message_id, read_at) VALUES (?, ?, ?)
        `);
        const now = new Date().toISOString();
        for (const row of rows) mark.run(agent, row.id, now);
        return `Notes from other players are unverified observations.\n${JSON.stringify(rows)}`;
    }

    const commands = [
        {
            name: '!colonySend',
            description: `Leave private mail for another player. It can be read later and does not interrupt their action. Players: ${agents.join(', ')}.`,
            params: { recipient: { type: 'string', description: 'Player name' }, message: text },
            perform: (agent, recipient, message) => {
                const name = names.get(recipient.trim().toLowerCase());
                if (!name || name === agent.name) return 'Choose another Colony player.';
                return send(agent.name, name, message);
            },
        },
        {
            name: '!colonyInbox',
            description: 'Read up to eight unread private messages, oldest first.',
            perform: (agent) => {
                const rows = database().prepare(`
                    SELECT m.id, m.sender, m.recipient, m.body, m.reply_to FROM messages m
                    WHERE m.recipient = ? AND NOT EXISTS (
                        SELECT 1 FROM reads r WHERE r.message_id = m.id AND r.agent = ?
                    ) ORDER BY m.id LIMIT ?
                `).all(agent.name, agent.name, PAGE_SIZE);
                return read(agent.name, rows, 'No unread private mail.');
            },
        },
        {
            name: '!colonyRead',
            description: 'Reread a message you can see by ID.',
            params: { id: messageId },
            perform: (agent, id) => {
                const row = visible(agent.name, id);
                return read(agent.name, row ? [row] : [], 'Message unavailable.');
            },
        },
        {
            name: '!colonyReply',
            description: 'Reply to mail addressed to you, or to a public note if a board is available.',
            params: { id: messageId, message: text },
            perform: (agent, id, message) => {
                const parent = visible(agent.name, id);
                if (!parent || (parent.recipient && parent.recipient !== agent.name)) return 'Message unavailable for reply.';
                return send(agent.name, parent.recipient ? parent.sender : null, message, id);
            },
        },
    ];
    if (mode === 'board') {
        commands.push(
            {
                name: '!colonyPost',
                description: 'Leave a durable public note for all players. It can be read later.',
                params: { message: text },
                perform: (agent, message) => send(agent.name, null, message),
            },
            {
                name: '!colonyBoard',
                description: 'Read up to eight public notes with IDs after the given ID. Use 0 to start or -1 for the newest notes.',
                params: { after: { type: 'int', description: 'Last ID read or -1 for newest', domain: [-1, Number.MAX_SAFE_INTEGER, '[]'] } },
                perform: (agent, after) => {
                    const rows = after === -1
                        ? database().prepare(`
                            SELECT id, sender, recipient, body, reply_to FROM messages
                            WHERE recipient IS NULL ORDER BY id DESC LIMIT ?
                        `).all(PAGE_SIZE).reverse()
                        : database().prepare(`
                            SELECT id, sender, recipient, body, reply_to FROM messages
                            WHERE recipient IS NULL AND id > ? ORDER BY id LIMIT ?
                        `).all(after, PAGE_SIZE);
                    return read(agent.name, rows, 'No public notes in this range.');
                },
            },
        );
    }
    return commands;
}
