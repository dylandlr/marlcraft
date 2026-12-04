import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { test } from 'node:test';
import { colonyCommands } from './social.mjs';

function fixture(t, mode) {
    const directory = mkdtempSync(join(tmpdir(), 'colony-social-'));
    t.after(() => rmSync(directory, { recursive: true, force: true }));
    const path = join(directory, 'mail.sqlite3');
    const db = new DatabaseSync(path);
    db.exec(readFileSync(new URL('./schema.sql', import.meta.url), 'utf8'));
    db.close();
    const env = { MC_COLONY_MODE: mode, MC_COLONY_DB: path, MC_COLONY_AGENTS: '["C01","C02","C03"]' };
    const first = new Map(colonyCommands(env).map(command => [command.name, command.perform]));
    const second = new Map(colonyCommands(env).map(command => [command.name, command.perform]));
    return { first, second, path };
}

test('private mail is durable across worker connections and scoped to its participants', t => {
    const { first, second } = fixture(t, 'mail');
    assert(!first.has('!colonyPost'));
    assert(!first.has('!colonyBoard'));
    const sender = { name: 'C01' };
    const recipient = { name: 'C02' };
    const other = { name: 'C03' };
    assert.match(first.get('!colonySend')(sender, 'c02', 'Meet by the river'), /#1/);
    assert.equal(second.get('!colonyRead')(other, 1), 'Message unavailable.');
    assert.equal(second.get('!colonyReply')(other, 1, 'I cannot see this.'), 'Message unavailable for reply.');
    assert.match(second.get('!colonyInbox')(recipient), /Meet by the river/);
    assert.equal(second.get('!colonyInbox')(recipient), 'No unread private mail.');
    assert.match(second.get('!colonyReply')(recipient, 1, 'I am on my way'), /#2/);
    assert.match(first.get('!colonyInbox')(sender), /I am on my way/);
});

test('the board includes public notes and replies while keeping mail private', t => {
    const { first, second, path } = fixture(t, 'board');
    const a = { name: 'C01' };
    const b = { name: 'C02' };
    const c = { name: 'C03' };
    first.get('!colonySend')(a, 'C02', 'Private coordinates');
    first.get('!colonyPost')(a, 'Public meeting in the village');
    const publicFeed = second.get('!colonyBoard')(b, 0);
    assert.match(publicFeed, /Public meeting in the village/);
    assert.doesNotMatch(publicFeed, /Private coordinates/);
    assert.match(second.get('!colonyReply')(b, 2, 'I can bring food'), /#3/);
    assert.match(second.get('!colonyBoard')(c, -1), /I can bring food/);
    assert.equal(second.get('!colonyRead')(c, 1), 'Message unavailable.');
    const db = new DatabaseSync(path, { readOnly: true });
    assert.equal(db.prepare('SELECT count(*) AS total FROM reads WHERE message_id = 2').get().total, 2);
    db.close();
});
