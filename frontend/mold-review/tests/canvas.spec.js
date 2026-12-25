import {test, expect} from '@playwright/test';
import {mkdtemp, readFile, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn, execFileSync} from 'node:child_process';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '../../..');
const archive = join(root, 'skills/mold/scripts/mold.pyz');
const example = name => resolve(here, '../examples', name);

async function serve(state) {
  const child = spawn('python3', [archive, 'review', 'serve', '--state-dir', state, '--port', '0'], {cwd: root, stdio: ['ignore', 'pipe', 'inherit']});
  const line = await new Promise((done, fail) => {
    const timer = setTimeout(() => fail(Error('server did not start')), 10000);
    child.stdout.once('data', data => {
      clearTimeout(timer);
      done(JSON.parse(data.toString()));
    });
  });
  return {state, child, ...line};
}

async function serveExample(name) {
  const state = await mkdtemp(join(tmpdir(), 'mold-canvas-'));
  execFileSync('python3', [archive, 'review', 'publish', '--state-dir', state, '--input', example(name)], {cwd: root});
  return serve(state);
}

async function serveDocument(document) {
  const state = await mkdtemp(test.info().outputPath('mold-canvas-'));
  const input = join(state, 'revision.json');
  await writeFile(input, JSON.stringify(document));
  execFileSync('python3', [archive, 'review', 'publish', '--state-dir', state, '--input', input], {cwd: root});
  return serve(state);
}

function poll(state) {
  return JSON.parse(execFileSync('python3', [archive, 'review', 'poll', '--state-dir', state, '--after', '0', '--timeout', '0'], {cwd: root}).toString());
}

const tab = (page, name) => page.getByRole('button', {name, exact: true});
// A submit fsyncs while it holds the server lock, so wait for its response, not a fixed time budget.
const submitResponse = page => page.waitForResponse(res => res.url().endsWith('/api/submit') && res.request().method() === 'POST');

test('sketch example renders ledger, placement, diagram, trail, and revisions', async ({page}) => {
  const s = await serveExample('02-sketch.json');
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await page.goto(s.url);
    await expect(page.getByText('goal · light tier · sketch')).toBeVisible();
    await expect(page.locator('h1 em')).toHaveText('file-only');
    const ledger = page.getByRole('region',{name:'Ledger'});
    await expect(ledger.getByText('decided', {exact: true})).toBeVisible();
    await expect(ledger.locator('code', {hasText: '.cheese/db/store.sqlite'})).toBeVisible();
    await expect(page.getByRole('region',{name:'Placement'})).toContainText('Store.query(kind, **where)');
    await expect(page.getByRole('heading', {name: 'Write path'})).toBeVisible();
    await expect(page.locator('.diagram svg')).toBeVisible();
    await page.getByRole('button', {name: 'Add note on diagram › Write path'}).click();
    await page.getByLabel('Note text').fill('Confirm the lock file path matches the placement block.');
    await page.getByRole('button', {name: 'queue note'}).click();
    await expect(page.locator('.mc-queue')).toContainText('diagram › Write path');
    await expect(page.getByRole('region',{name:'Gates'})).toHaveCount(0);
    await expect(page.getByText('F-2 · WAL + writer lock')).toBeVisible();
    await expect(page.getByText('waits on F-3')).toBeVisible();
    await page.getByRole('button', {name: 'revisions'}).click();
    await expect(page.getByRole('dialog', {name: 'Revisions'})).toContainText('r3 · sketch');
    await tab(page, 'gates').click();
    await expect(page.getByRole('heading', {name: 'Gates · 7 of 17 met'})).toBeVisible();
    await expect(page.getByRole('region',{name:'Ledger'})).toHaveCount(0);
    await expect(tab(page, 'decision map')).toBeDisabled();
    expect(errors).toEqual([]);
  } finally {
    s.child.kill();
  }
});

test('evidence leads into each fork and the ledger decisions read as EARS requirements', async ({page}) => {
  const s = await serveExample('02-sketch.json');
  try {
    await page.goto(s.url);
    const conversation = page.getByRole('complementary', {name: 'Conversation'});
    const lead = 'Based on F-1 one SQLite file and F-2 one writer lock must guard every write, the next question is:';
    await expect(conversation.locator('.mc-fork-basis')).toHaveText(lead);
    await expect(conversation.locator('.mc-fork-basis code')).toHaveText(['F-1', 'F-2']);
    await expect(conversation.getByRole('group', {name: 'Which shape does the public interface take?'})).toHaveAccessibleDescription(lead);
    const ledger = page.getByRole('region', {name: 'Ledger'});
    await expect(ledger).toContainText('WHEN two agents write at once THE store SHALL serialize the writes');
    await expect(ledger).toContainText('THE store SHALL import only the Python standard library.');
    await expect(page.getByRole('region', {name: 'Requirements'})).toContainText('F-3 · Which shape does the public interface take?');
  } finally {
    s.child.kill();
  }
});

test('a ledger item shows its step beside the id and keeps its facts behind a toggle', async ({page}) => {
  const s = await serveExample('01-bounds.json');
  try {
    await page.goto(s.url);
    const ledger = page.getByRole('region', {name: 'Ledger'});
    const item = ledger.locator('span', {has: page.locator('.ec-chip', {hasText: /^AD-1$/})}).last();
    await expect(item.locator('.ec-chip').nth(0)).toHaveText('AD-1');
    await expect(item.locator('.ec-chip').nth(1)).toHaveText('step 2');
    await expect(ledger.getByText('step 4')).toBeVisible();
    await expect(ledger.getByText('blast radius')).toBeHidden();
    await ledger.getByText('facts', {exact: true}).click();
    await expect(ledger.getByText('blast radius')).toBeVisible();
    await expect(ledger).toContainText('the store module only');
  } finally {
    s.child.kill();
  }
});

test('a basis joins three items, marks a hedged one, and drops malformed entries', async ({page}) => {
  const s = await serveDocument({questions: [
    {id: 'F-1', prompt: 'Three reasons', basis: [
      {ref: 'ev-1', text: 'the `web` app times out'},
      {text: 'no ref here'},
      {ref: 'ev-3', text: 'the queue drops jobs', confidence: 'speculating'},
      {ref: 'ev-4'},
      'ev-5',
    ], options: [{id: 'a', label: 'A'}]},
    {id: 'F-2', prompt: 'No reasons', basis: [{ref: 'ev-9', text: ' '}], options: [{id: 'b', label: 'B'}]},
  ]});
  try {
    await page.goto(s.url);
    const conversation = page.getByRole('complementary', {name: 'Conversation'});
    await expect(conversation.locator('.mc-fork-basis')).toHaveCount(1);
    await expect(conversation.locator('.mc-fork-basis')).toHaveText('Based on ev-1 the web app times out, no ref here, and ev-3 the queue drops jobs (speculating), the next question is:');
    await expect(conversation.locator('.mc-fork-basis code')).toHaveText(['ev-1', 'web', 'ev-3']);
    await expect(conversation.getByRole('group', {name: 'No reasons'})).not.toHaveAttribute('aria-describedby');
  } finally {
    s.child.kill();
  }
});

test('annotate mode pins numbered notes and explore mode hides them', async ({page, request}) => {
  const s = await serveExample('02-sketch.json');
  try {
    await page.goto(s.url);
    const ledger = page.getByRole('region',{name:'Ledger'});
    await ledger.getByRole('button').filter({hasText: 'serialize the writes through one writer lock file'}).click();
    await page.getByLabel('Note text').fill('a');
    await page.getByRole('button', {name: 'queue note'}).click();
    await expect(ledger.getByLabel('note 1')).toBeVisible();
    const queue = page.locator('.mc-queue');
    await expect(queue).toContainText('queued · 1');
    await expect(queue).toContainText('ledger › F-2');
    await expect(page.getByRole('button', {name: 'send to agent · 1'})).toBeVisible();

    await page.getByRole('button', {name: 'Add note on diagram › Write path'}).click();
    await page.getByLabel('Note text').fill('b');
    const savedBoth = page.waitForResponse(res => res.url().endsWith('/api/autosave')
      && res.request().postData()?.includes('2. b (diagram') && res.ok());
    await page.getByRole('button', {name: 'queue note'}).click();
    await expect(queue).toContainText('queued · 2');
    await savedBoth;
    await expect.poll(async () => {
      const review = await request.get(`${new URL(s.url).origin}/api/review`, {headers: {'X-Mold-Token': s.token}}).then(r => r.json());
      return review.working?.[review.revision.number]?.annotations;
    }).toBe('1. a (ledger › F-2)\n2. b (diagram › Write path)');

    await page.getByRole('button', {name: 'explore'}).click();
    await expect(ledger.getByLabel('note 1')).toHaveCount(0);
    await expect(page.getByRole('button', {name: /^Add note on /})).toHaveCount(0);
    await ledger.getByText('Shape of the public interface').click();
    await expect(page.getByLabel('Note text')).toHaveCount(0);

    await page.getByRole('button', {name: 'annotate'}).click();
    await page.getByRole('button', {name: 'Remove note 1'}).click();
    await page.getByRole('button', {name: 'Remove note 1'}).click();
    await expect(queue).toHaveCount(0);
  } finally {
    s.child.kill();
  }
});

test('switching to explore mode closes an open pin editor, inline and block', async ({page}) => {
  const s = await serveExample('02-sketch.json');
  try {
    await page.goto(s.url);
    const ledger = page.getByRole('region',{name:'Ledger'});
    await ledger.getByRole('button').filter({hasText: 'serialize the writes through one writer lock file'}).click();
    await expect(page.getByLabel('Note text')).toBeVisible();
    await page.getByRole('button', {name: 'explore'}).click();
    await expect(page.getByLabel('Note text')).toHaveCount(0);

    await page.getByRole('button', {name: 'annotate'}).click();
    await page.getByRole('button', {name: 'Add note on diagram › Write path'}).click();
    await expect(page.getByLabel('Note text')).toBeVisible();
    await page.getByRole('button', {name: 'explore'}).click();
    await expect(page.getByLabel('Note text')).toHaveCount(0);

    await page.getByRole('button', {name: 'annotate'}).click();
    await expect(page.getByLabel('Note text')).toHaveCount(0);
  } finally {
    s.child.kill();
  }
});

test('send then send & end use distinct operation ids so the second submit is not rejected', async ({page, request}) => {
  const s = await serveExample('02-sketch.json');
  try {
    await page.goto(s.url);
    await page.locator('fieldset.question').getByRole('radio').first().check();
    const sent = submitResponse(page);
    await page.getByRole('button', {name: /^send to agent/}).click();
    expect((await sent).ok()).toBeTruthy();
    await expect(page.getByText(/Submitted/)).toBeVisible();
    const origin = new URL(s.url).origin;
    const second = await request.post(`${origin}/api/submit`, {
      headers: {'X-Mold-Token': s.token, 'Content-Type': 'application/json', Origin: origin},
      data: {revision: 1, operation_id: 'browser-1-end', feedback: {answers: {}, notes: '', end_session: true}},
    });
    expect(second.ok()).toBeTruthy();
    const first = poll(s.state);
    expect(first.operation_id).toBe('browser-1');
    const secondSubmission = JSON.parse(execFileSync('python3', [archive, 'review', 'poll', '--state-dir', s.state, '--after', '1', '--timeout', '0'], {cwd: root}).toString());
    expect(secondSubmission.operation_id).toBe('browser-1-end');
    expect(secondSubmission.feedback.end_session).toBe(true);
  } finally {
    s.child.kill();
  }
});

test('send and end submits pins and an end_session flag', async ({page}) => {
  const s = await serveExample('02-sketch.json');
  try {
    await page.goto(s.url);
    await page.getByRole('region',{name:'Placement'}).getByRole('button').filter({hasText: 'Store.open(path)'}).click();
    await page.getByLabel('Note text').fill('query should return an iterator, not a list.');
    await page.getByRole('button', {name: 'queue note'}).click();
    await page.locator('fieldset.question').getByRole('radio').first().check();
    const sent = submitResponse(page);
    await page.getByRole('button', {name: 'send & end'}).click();
    expect((await sent).ok()).toBeTruthy();
    await expect(page.getByText(/Submitted/)).toBeVisible();
    const submitted = poll(s.state);
    expect(submitted.feedback.end_session).toBe(true);
    expect(submitted.operation_id).toBe('browser-1-end');
    expect(submitted.feedback.answers).toEqual({'F-3': {selected: ['facade'], other: '', selection_mode: 'single'}});
    expect(submitted.feedback.pins.map(pin => [pin.anchor, pin.text])).toEqual([['placement › public', 'query should return an iterator, not a list.']]);
    expect(submitted.feedback.annotations).toBe('1. query should return an iterator, not a list. (placement › public)');
  } finally {
    s.child.kill();
  }
});

test('decision map example opens on the decision map view', async ({page}) => {
  const s = await serveExample('03-decision-map.json');
  try {
    await page.goto(s.url);
    await expect(tab(page, 'decision map')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByRole('heading', {name: 'Blocked'})).toBeVisible();
    await expect(page.getByText('[BLOCKED]')).toBeVisible();
    await expect(page.getByText('no agent listening · feedback waits for the next poll')).toBeVisible();
    const decisionMap = page.locator('[aria-label="Decision map"]');
    await decisionMap.getByRole('button').filter({hasText: 'Schema migration when a kind changes shape'}).click();
    await page.getByLabel('Note text').fill('Confirm the migration story before locking this in.');
    await page.getByRole('button', {name: 'queue note'}).click();
    await expect(decisionMap.getByLabel('note 1')).toBeVisible();
    const queue = page.locator('.mc-queue');
    await expect(queue).toContainText('decision map › F-4');
    await tab(page, 'all').click();
    await expect(page.getByRole('heading', {name: 'Blocked'})).toHaveCount(0);
    await expect(page.getByRole('region',{name:'Ledger'})).toBeVisible();
  } finally {
    s.child.kill();
  }
});

test('malformed agent field types still render the question and rail', async ({page}) => {
  const s = await serveDocument({
    goal: 42,
    goal_emphasis: 7,
    trail: 'not-an-array',
    revisions: {label: 'r1'},
    artifacts: 'nope',
    ledger: 'nope',
    placement: {rows: 'nope'},
    gates: {items: 'nope'},
    decision_map: {settled: 'nope', open: 'nope', verdict: {lines: 'nope'}},
    questions: [{id: 'q-1', prompt: 'Pick one', selection_mode: 'single', options: [{id: 'a', label: 'A'}]}],
  });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await page.goto(s.url);
    await expect(page.getByText('Pick one')).toBeVisible();
    expect(errors).toEqual([]);
  } finally {
    s.child.kill();
  }
});


test('requirements remain beside shapes and only agent-settled forks unlock', async ({page}) => {
  const state = await mkdtemp(join(tmpdir(), 'mold-requirements-'));
  const input = join(state, 'revision.json');
  const document = {
    goal: 'Shape the full specification',
    requirements: [
      {id: 'R-1', text: 'WHEN the review opens THE SYSTEM SHALL retain the complete settled requirement text.', status: 'settled'},
      {id: 'R-2', text: 'WHEN a fork is open THE SYSTEM SHALL show the complete draft requirement text.', status: 'draft', fork_ids: ['F-1', 'F-3']},
      {id: 'R-3', text: 'WHEN another fork is independent THE SYSTEM SHALL keep its draft requirement visible.', status: 'draft', fork_ids: ['F-2']},
    ],
    questions: [
      {id: 'F-1', prompt: 'Choose storage', options: [{id: 'sqlite', label: 'SQLite'}]},
      {id: 'F-2', prompt: 'Choose display', options: [{id: 'plain', label: 'Plain text'}]},
      {id: 'F-3', prompt: 'Choose migration', depends_on: ['F-1'], options: [{id: 'migrate', label: 'Migrate'}]},
    ],
  };
  await writeFile(input, JSON.stringify(document));
  execFileSync('python3', [archive, 'review', 'publish', '--state-dir', state, '--input', input], {cwd: root});
  const s = await serve(state);
  try {
    await page.goto(s.url);
    const requirements = page.getByRole('region', {name: 'Requirements'});
    const conversation = page.getByRole('complementary', {name: 'Conversation'});
    await expect(requirements).toBeVisible();
    for (const requirement of document.requirements) {
      await expect(requirements.getByText(requirement.text)).toBeVisible();
    }
    await expect(requirements.getByText('settled', {exact: true})).toHaveCount(1);
    await expect(requirements.getByText('draft', {exact: true})).toHaveCount(2);
    await expect(requirements.locator('.mc-requirement-head strong')).toHaveText(['R-2', 'R-3', 'R-1']);
    await expect(requirements).toContainText('Choose storage');
    await expect(requirements).toContainText('F-3 · Choose migration · waiting for F-1');
    await tab(page, 'diagram').click();
    await expect(requirements.getByText(document.requirements[0].text)).toBeVisible();
    await tab(page, 'all').click();
    const boxes = await Promise.all([requirements.boundingBox(), conversation.boundingBox()]);
    expect(boxes[0].x + boxes[0].width).toBeLessThanOrEqual(boxes[1].x);
    const migration = conversation.getByRole('group', {name: 'Choose migration'});
    await expect(migration.getByRole('radio', {name: 'Migrate'})).toBeDisabled();
    await conversation.getByRole('radio', {name: 'SQLite'}).check();
    await expect(migration.getByRole('radio', {name: 'Migrate'})).toBeDisabled();
    await conversation.getByRole('radio', {name: 'Plain text'}).check();
    const sent = submitResponse(page);
    await page.getByRole('button', {name: 'Send to agent'}).click();
    await sent;
    expect(poll(state).feedback.answers).toEqual({
      'F-1': {selected: ['sqlite'], other: '', selection_mode: 'single'},
      'F-2': {selected: ['plain'], other: '', selection_mode: 'single'},
    });
    await expect(migration.getByRole('radio', {name: 'Migrate'})).toBeDisabled();
    document.questions = document.questions.filter(question => question.id !== 'F-1');
    document.settled_fork_ids = ['F-1'];
    await writeFile(input, JSON.stringify(document));
    execFileSync('python3', [archive, 'review', 'publish', '--state-dir', state, '--input', input, '--base-revision', '1'], {cwd: root});
    await page.getByRole('button', {name: /new revision available/i}).click();
    await expect(migration.getByRole('radio', {name: 'Migrate'})).toBeEnabled();
    await expect(requirements).toContainText('F-1 · settled');
    await expect(requirements).not.toContainText('unresolved reference');
    for (const requirement of document.requirements) {
      await expect(requirements.getByText(requirement.text)).toBeVisible();
    }
  } finally {
    s.child.kill();
  }
});


test('declared settlement does not unlock an open prerequisite', async ({page}) => {
  const state = await mkdtemp(join(tmpdir(), 'mold-open-prerequisite-'));
  const input = join(state, 'revision.json');
  const document = {
    settled_fork_ids: ['F-1'],
    questions: [
      {id: 'F-1', prompt: 'Open prerequisite', options: [{id: 'keep', label: 'Keep open'}]},
      {id: 'F-2', prompt: 'Dependent fork', depends_on: ['F-1'], options: [{id: 'go', label: 'Go'}]},
    ],
  };
  await writeFile(input, JSON.stringify(document));
  execFileSync('python3', [archive, 'review', 'publish', '--state-dir', state, '--input', input], {cwd: root});
  const s = await serve(state);
  try {
    await page.goto(s.url);
    const conversation = page.getByRole('complementary', {name: 'Conversation'});
    const dependent = conversation.getByRole('group', {name: 'Dependent fork'});
    await expect(dependent).toContainText('waiting for F-1');
    await expect(dependent.getByRole('radio', {name: 'Go'})).toBeDisabled();
    await conversation.getByRole('radio', {name: 'Keep open'}).check();
    const sent = submitResponse(page);
    await page.getByRole('button', {name: 'Send to agent'}).click();
    await sent;
    expect(poll(state).feedback.answers).toEqual({'F-1': {selected: ['keep'], other: '', selection_mode: 'single'}});
    document.questions = document.questions.filter(question => question.id !== 'F-1');
    await writeFile(input, JSON.stringify(document));
    execFileSync('python3', [archive, 'review', 'publish', '--state-dir', state, '--input', input, '--base-revision', '1'], {cwd: root});
    await page.getByRole('button', {name: /new revision available/i}).click();
    await expect(dependent.getByRole('radio', {name: 'Go'})).toBeEnabled();
  } finally {
    s.child.kill();
  }
});

test('narrow requirements and conversation never overlap, even with a long list', async ({page}) => {
  const requirements = Array.from({length: 24}, (_, index) => ({
    id: `R-${index + 1}`,
    text: `WHEN event ${index + 1} occurs THE SYSTEM SHALL keep its full requirement text visible in the page flow.`,
    status: index % 2 ? 'draft' : 'settled',
  }));
  const s = await serveDocument({requirements, questions: [{id: 'F-1', prompt: 'Choose one', options: [{id: 'a', label: 'A'}]}]});
  try {
    await page.setViewportSize({width: 390, height: 844});
    await page.goto(s.url);
    const pane = page.getByRole('region', {name: 'Requirements'});
    const conversation = page.getByRole('complementary', {name: 'Conversation'});
    await expect(pane.getByText(requirements[0].text)).toBeVisible();
    await expect(conversation).toHaveCSS('position', 'static');
    const [paneBox, conversationBox] = await Promise.all([pane.boundingBox(), conversation.boundingBox()]);
    expect(paneBox.y + paneBox.height).toBeLessThanOrEqual(conversationBox.y);
    expect(await nestedScrollPanes(page)).toEqual([]);
    await expectReachableByPageScroll(page, pane.getByText(requirements[23].text));
    await tab(page, 'diagram').click();
    await conversation.getByRole('radio', {name: 'A'}).check();
    const sent = submitResponse(page);
    await page.getByRole('button', {name: 'Send to agent'}).click();
    await sent;
    await expect(page.getByText(/Submitted/)).toBeVisible();
    const [paneAfter, conversationAfter] = await Promise.all([pane.boundingBox(), conversation.boundingBox()]);
    expect(paneAfter.y + paneAfter.height).toBeLessThanOrEqual(conversationAfter.y);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  } finally {
    s.child.kill();
  }
});

test('short phone keeps a requirement and a whole question card usable under a long goal', async ({page}) => {
  const s = await serveDocument({
    goal: 'Give the agent CLI a file-only database: no server, one directory, safe under concurrent agent writes.',
    summary: 'Three shapes survive the shape check. A facade keeps the crust to two exports; per-entity repositories add one export per kind.',
    requirements: Array.from({length: 6}, (_, index) => ({
      id: `R-${index + 1}`,
      text: `WHEN event ${index + 1} occurs THE SYSTEM SHALL keep its full requirement text visible.`,
      status: index < 3 ? 'settled' : 'draft',
    })),
    questions: [{id: 'F-1', prompt: 'Which shape does the public interface take?', options: [
      {id: 'facade', label: 'Store facade', tradeoff: 'two exports, one lock owner'},
      {id: 'repos', label: 'Repository per entity', tradeoff: 'one export per kind'},
      {id: 'raw', label: 'Raw sqlite3 connection', tradeoff: 'every caller owns the lock'},
    ]}],
  });
  try {
    await page.setViewportSize({width: 375, height: 667});
    await page.goto(s.url);
    const pane = page.getByRole('region', {name: 'Requirements'});
    const shapes = page.locator('section.mc-shapes');
    const conversation = page.getByRole('complementary', {name: 'Conversation'});
    await expect(conversation.getByRole('group', {name: 'Which shape does the public interface take?'})).toBeAttached();
    const [paneBox, shapesBox, conversationBox] = await Promise.all([pane.boundingBox(), shapes.boundingBox(), conversation.boundingBox()]);
    expect(paneBox.y + paneBox.height).toBeLessThanOrEqual(shapesBox.y);
    expect(shapesBox.y + shapesBox.height).toBeLessThanOrEqual(conversationBox.y);
    expect(await nestedScrollPanes(page)).toEqual([]);
    await conversation.getByRole('radio', {name: /Raw sqlite3 connection/}).check({timeout: 5000});
    const sent = submitResponse(page);
    await page.getByRole('button', {name: 'Send to agent'}).click();
    await sent;
    expect(poll(s.state).feedback.answers['F-1'].selected).toEqual(['raw']);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  } finally {
    s.child.kill();
  }
});

for (const viewport of [{width: 375, height: 667}, {width: 844, height: 390}]) {
  test(`phone shape content keeps a usable height at ${viewport.width}x${viewport.height}`, async ({page}) => {
    const s = await serveDocument({
      requirements: [{id: 'R-1', text: 'THE SYSTEM SHALL keep the shape content usable.', status: 'draft', fork_ids: ['F-1']}],
      questions: [{id: 'F-1', prompt: 'Choose one', options: [{id: 'a', label: 'A'}]}],
    });
    try {
      await page.setViewportSize(viewport);
      await page.goto(s.url);
      await expect(page.getByRole('region', {name: 'Requirements'})).toBeAttached();
      const stack = page.locator('.mc-shapes > .mc-stack');
      await stack.scrollIntoViewIfNeeded();
      expect(await stack.evaluate(element => element.clientHeight)).toBeGreaterThanOrEqual(160);
      // Two boundingBox calls are two round trips; a late layout or scroll between them mixes coordinates, so read both rects in one frame and retry until they settle.
      await expect.poll(() => page.evaluate(() => {
        const shapes = document.querySelector('section.mc-shapes').getBoundingClientRect();
        const conversation = document.querySelector('aside[aria-label="Conversation"]').getBoundingClientRect();
        return conversation.y - (shapes.y + shapes.height);
      })).toBeGreaterThanOrEqual(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    } finally {
      s.child.kill();
    }
  });
}

test('invalid dependencies report errors and restored waiting answers never submit', async ({page, request}) => {
  const s = await serveDocument({
    requirements: [{id: 'R-1', text: 'WHEN dependencies fail THE SYSTEM SHALL show the invalid state.', status: 'draft', fork_ids: ['F-1', 'missing']}],
    questions: [
      {id: 'F-1', prompt: 'Waiting fork', depends_on: ['F-2'], options: [{id: 'a', label: 'A'}]},
      {id: 'F-2', prompt: 'Cycle fork', depends_on: ['F-1'], options: [{id: 'b', label: 'B'}]},
      {id: 'F-3', prompt: 'Missing fork', depends_on: ['absent'], options: [{id: 'c', label: 'C'}]},
      {id: 'F-4', prompt: 'Malformed fork', depends_on: 'F-1', options: [{id: 'd', label: 'D'}]},
      {id: 'F-5', prompt: 'Independent fork', options: [{id: 'e', label: 'E'}]},
    ],
  });
  try {
    const origin = new URL(s.url).origin;
    const response = await request.post(`${origin}/api/autosave`, {
      headers: {'X-Mold-Token': s.token, 'Content-Type': 'application/json', Origin: origin},
      data: {revision: 1, generation: 0, feedback: {answers: {'F-1': {selected: ['a'], other: ''}, 'F-3': {selected: ['c'], other: ''}}}},
    });
    expect(response.status()).toBe(200);
    await page.goto(s.url);
    const conversation = page.getByRole('complementary', {name: 'Conversation'});
    await expect(conversation.getByRole('group', {name: 'Waiting fork'})).toContainText('waiting for F-2');
    await expect(conversation.getByRole('group', {name: 'Cycle fork'})).toContainText('waiting for F-1');
    for (const prompt of ['Missing fork', 'Malformed fork']) {
      await expect(conversation.getByRole('group', {name: prompt})).toContainText('dependency error');
    }
    const pane = page.getByRole('region', {name: 'Requirements'});
    await expect(pane).toContainText('unresolved reference');
    await expect(pane).toContainText('F-1 · Waiting fork · waiting for F-2');
    for (const name of ['Waiting fork', 'Cycle fork', 'Missing fork', 'Malformed fork']) {
      await expect(conversation.getByRole('group', {name}).getByRole('radio').first()).toBeDisabled();
    }
    await expect(conversation.getByRole('radio', {name: 'A a', exact: true})).not.toBeChecked();
    await expect(conversation.getByRole('radio', {name: 'C c', exact: true})).not.toBeChecked();
    await conversation.getByRole('radio', {name: 'E'}).check();
    const sent = submitResponse(page);
    await page.getByRole('button', {name: 'Send to agent'}).click();
    await sent;
    expect(poll(s.state).feedback.answers).toEqual({'F-5': {selected: ['e'], other: '', selection_mode: 'single'}});
  } finally {
    s.child.kill();
  }
});

test('malformed requirement records preserve valid requirements and feedback', async ({page}) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const s = await serveDocument({
    requirements: [null, false, 'invalid', {id: {}, text: {}, status: {}, fork_ids: [{}]},
      {id: 'R-2', text: 'THE SYSTEM SHALL ignore non-string fork links.', status: 'draft', fork_ids: [{}, 'F-1']},
      {id: 'R-3', text: 'THE SYSTEM SHALL drop an unknown status.', status: 'bogus'},
      {id: 'R-1', text: 'THE SYSTEM SHALL preserve valid requirements.', status: 'settled'}],
    questions: [{id: 'F-1', prompt: 'Choose one', options: [{id: 'a', label: 'A'}]}],
  });
  try {
    await page.goto(s.url);
    const pane = page.getByRole('region', {name: 'Requirements'});
    await expect(pane).toContainText('THE SYSTEM SHALL preserve valid requirements.');
    await expect(pane).toContainText('F-1 · Choose one');
    await expect(pane.locator('.mc-requirement-fork')).toHaveCount(1);
    await expect(pane).not.toContainText('THE SYSTEM SHALL drop an unknown status.');
    await page.getByRole('radio', {name: 'A a', exact: true}).check();
    const sent = submitResponse(page);
    await page.getByRole('button', {name: 'Send to agent'}).click();
    await sent;
    expect(poll(s.state).feedback.answers['F-1'].selected).toEqual(['a']);
    expect(errors).toEqual([]);
  } finally {
    s.child.kill();
  }
});

// A dense review: three forks with long option text and a long basis, six requirements, and three diagrams.
function denseDocument({requirements = true, artifacts = true} = {}) {
  const tradeoff = n => `Option ${n} keeps the retry count with the job record, so a crash loses nothing; it costs one schema migration and one more write for each attempt, and every reader must accept the new column before rollout. Old workers ignore it, which is safe, but the dashboards read the old field until a later release moves them.`;
  const basis = 'ev-2: workers crash about once a week and lose their in-memory state, so any count kept only in memory resets; F-1: jobs stay in Postgres as the single source of truth, so a column on the jobs table is cheap to add and to read back after a restart.';
  const document = {
    goal: 'Give the agent CLI a file-only database: no server, one directory, safe under concurrent agent writes, and simple to back up.',
    questions: [1, 2, 3].map(f => ({
      id: `F-${f}`,
      prompt: `Fork ${f}: where does the retry count live?`,
      meta: 'Decides whether a job keeps its retry count after a worker crash',
      basis: [{ref: 'ev-2', text: basis}],
      options: ['a', 'b', 'c'].map(o => ({id: `f${f}${o}`, label: `Fork ${f} option ${o}`, tradeoff: tradeoff(`${f}${o}`)})),
    })),
  };
  if (requirements) {
    document.requirements = Array.from({length: 6}, (_, index) => ({
      id: `R-${index + 1}`,
      text: `WHEN event ${index + 1} occurs THE SYSTEM SHALL keep its full requirement text visible.`,
      status: index < 3 ? 'settled' : 'draft',
      fork_ids: [`F-${(index % 3) + 1}`],
    }));
  }
  if (artifacts) {
    document.artifacts = [1, 2, 3].map(n => ({id: `d-${n}`, type: 'mermaid', title: `Diagram ${n}`, source: `graph TD; A${n}-->B${n}; B${n}-->C${n}; C${n}-->D${n}`}));
  }
  return document;
}

// The page is the only vertical scroller: no layout pane clips its content behind an inner scroll bar.
// Only content widgets (diagrams, embeds, code, tables, terminals) and text fields may scroll by design.
async function nestedScrollPanes(page) {
  return page.evaluate(() => {
    const allowed = '.ec-diagram, .ec-embed, .ec-callout pre, .ec-term, .ec-code, .ec-table-wrap, .ec-dist, pre, textarea';
    return [...document.querySelectorAll('.mc-shell, .mc-shell *')]
      .filter(node => getComputedStyle(node).overflowY !== 'visible')
      .filter(node => node.scrollHeight > node.clientHeight + 1)
      .filter(node => !node.closest(allowed))
      .map(node => `${node.className} ${node.clientHeight}/${node.scrollHeight}`);
  });
}

// Scroll the page (never an inner pane) to each target and require the whole target inside the viewport.
async function expectReachableByPageScroll(page, locator) {
  const count = await locator.count();
  expect(count).toBeGreaterThan(0);
  for (let index = 0; index < count; index += 1) {
    const target = locator.nth(index);
    await target.evaluate(node => window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY - 8));
    const fit = await target.evaluate(node => {
      const box = node.getBoundingClientRect();
      return {top: box.top, bottom: box.bottom, height: window.innerHeight};
    });
    expect(fit.top, `target ${index} top`).toBeGreaterThanOrEqual(0);
    expect(Math.min(fit.bottom, fit.height) - fit.top, `target ${index} visible height`).toBeGreaterThan(0);
  }
}

for (const viewport of [{width: 1280, height: 640}, {width: 1440, height: 900}]) {
  test(`desktop page scrolls to every fork option, diagram, and the composer at ${viewport.width}x${viewport.height}`, async ({page}) => {
    const s = await serveDocument(denseDocument());
    try {
      await page.setViewportSize(viewport);
      await page.goto(s.url);
      const conversation = page.getByRole('complementary', {name: 'Conversation'});
      await expect(conversation.getByRole('group', {name: 'Fork 3: where does the retry count live?'})).toBeAttached();
      await tab(page, 'diagram').click();
      await expect(page.getByRole('heading', {name: 'Diagram 3'})).toBeAttached();
      expect(await nestedScrollPanes(page)).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollHeight > window.innerHeight)).toBe(true);
      await expectReachableByPageScroll(page, conversation.locator('.ec-option'));
      await expectReachableByPageScroll(page, page.locator('section.mc-shapes .ec-panel'));
      await expectReachableByPageScroll(page, page.getByRole('textbox', {name: 'Message the agent'}));
      // One whole fork card fits the viewport height or the page scrolls past it, so no fork hides behind a short pane.
      const fork = conversation.locator('.mc-question').first();
      await fork.evaluate(node => window.scrollTo(0, node.getBoundingClientRect().bottom + window.scrollY - window.innerHeight));
      expect(await fork.evaluate(node => node.getBoundingClientRect().bottom), 'fork card bottom reachable in the viewport').toBeLessThanOrEqual(viewport.height + 1);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    } finally {
      s.child.kill();
    }
  });
}

for (const viewport of [{width: 390, height: 844}, {width: 320, height: 640}]) {
  for (const requirements of [true, false]) {
    test(`phone ${viewport.width}x${viewport.height} ${requirements ? 'with' : 'without'} requirements uses one page scroll and no overlapping pane`, async ({page}) => {
      const s = await serveDocument(denseDocument({requirements, artifacts: requirements}));
      try {
        await page.setViewportSize(viewport);
        await page.goto(s.url);
        const conversation = page.getByRole('complementary', {name: 'Conversation'});
        await expect(conversation.getByRole('group', {name: 'Fork 3: where does the retry count live?'})).toBeAttached();
        await expect(conversation).not.toHaveCSS('position', 'fixed');
        await expect(conversation.locator('.mc-composer')).toHaveCSS('position', 'static');
        expect(await nestedScrollPanes(page)).toEqual([]);
        const panes = await page.evaluate(() => ['.mc-requirements', 'section.mc-shapes', 'aside.mc-convo']
          .map(selector => document.querySelector(selector))
          .filter(Boolean)
          .map(node => {
            const box = node.getBoundingClientRect();
            return {top: box.top + window.scrollY, bottom: box.bottom + window.scrollY};
          }));
        expect(panes.length).toBe(requirements ? 3 : 2);
        for (let index = 1; index < panes.length; index += 1) {
          expect(panes[index].top).toBeGreaterThanOrEqual(panes[index - 1].bottom);
        }
        await expectReachableByPageScroll(page, conversation.locator('.ec-option'));
        await expectReachableByPageScroll(page, page.getByRole('textbox', {name: 'Message the agent'}));
        await conversation.getByRole('radio', {name: /Fork 3 option c/}).check();
        const sent = submitResponse(page);
        await page.getByRole('button', {name: 'Send to agent'}).click();
        await sent;
        expect(poll(s.state).feedback.answers['F-3'].selected).toEqual(['f3c']);
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      } finally {
        s.child.kill();
      }
    });
  }
}

test('fork cards read at body size with separate ids, an inset legend, and gains, costs, and risks', async ({page}) => {
  const document = denseDocument({requirements: false, artifacts: false});
  document.questions[0].options[0] = {
    id: 'attempts', label: 'Column on jobs',
    gains: ['The count survives a worker crash.'],
    costs: ['One schema migration.'],
    risks: ['Old dashboards read the old field until they move.'],
  };
  const s = await serveDocument(document);
  try {
    await page.setViewportSize({width: 1440, height: 900});
    await page.goto(s.url);
    const fork = page.getByRole('group', {name: 'Fork 1: where does the retry count live?'});
    await expect(fork).toBeVisible();
    const textColor = await page.evaluate(() => getComputedStyle(document.body).color);
    const detail = fork.locator('.ec-option-detail').first();
    const style = await detail.evaluate(node => ({size: parseFloat(getComputedStyle(node).fontSize), color: getComputedStyle(node).color}));
    expect(style.size).toBeGreaterThanOrEqual(14);
    expect(style.color).toBe(textColor);
    // The option id sits in its own element, never joined to the detail text.
    await expect(fork.locator('.ec-option-id')).toHaveText(['attempts', 'f1b', 'f1c']);
    await expect(fork.locator('.ec-option-detail').first()).not.toContainText('f1b');
    await expect(fork).not.toContainText('f1b ·');
    // The legend sits inside the card, below its top border.
    const [legendTop, cardTop] = await Promise.all([fork.locator('legend').evaluate(node => node.getBoundingClientRect().top), fork.evaluate(node => node.getBoundingClientRect().top)]);
    expect(legendTop).toBeGreaterThan(cardTop);
    // Fork text holds about 45-75 characters on a line.
    const perLine = await page.evaluate(() => ['.mc-question .ec-option-detail', '.mc-fork-basis'].map(selector => {
      const node = document.querySelectorAll(selector)[1] || document.querySelector(selector);
      const context = document.createElement('canvas').getContext('2d');
      const style = getComputedStyle(node);
      context.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
      const text = node.textContent;
      return Math.round(node.clientWidth / (context.measureText(text).width / text.length));
    }));
    for (const chars of perLine) {
      expect(chars).toBeGreaterThanOrEqual(45);
      expect(chars).toBeLessThanOrEqual(75);
    }
    const points = fork.locator('label.ec-option', {hasText: 'Column on jobs'}).getByRole('listitem');
    await expect(points).toHaveText([/^✔\s*gain:\s*The count survives a worker crash\.$/, /^✘\s*cost:\s*One schema migration\.$/, /^⚠\s*risk:\s*Old dashboards read the old field until they move\.$/]);
    // The label holds phrasing content only; the radio is named by its head and described by the points.
    expect(await fork.locator('label.ec-option').locator('ul, ol, p, div').count()).toBe(0);
    const radio = fork.getByRole('radio', {name: 'Column on jobs attempts', exact: true});
    await expect(radio).toHaveAccessibleName('Column on jobs attempts');
    await expect(radio).toHaveAccessibleDescription(/gain: The count survives a worker crash\. .*cost: One schema migration\. .*risk: Old dashboards read the old field until they move\./);
    expect(await radio.evaluate(node => node.getAttribute('aria-describedby').split(' ').every(id => document.getElementById(id)))).toBe(true);
  } finally {
    s.child.kill();
  }
});


test('malformed option details do not blank the canvas or block submission', async ({page}) => {
  const document = denseDocument({requirements: false, artifacts: false});
  document.questions[0].options[0] = {id: 'fallback', label: 'Fallback', tradeoff: {invalid: true}, description: 'Use the valid description.'};
  document.questions[0].options[1] = {id: 'omitted', label: 'Omitted', tradeoff: {invalid: true}, description: '  '};
  const s = await serveDocument(document);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await page.goto(s.url);
    const fork = page.getByRole('group', {name: 'Fork 1: where does the retry count live?'});
    await expect(fork.getByText('Use the valid description.')).toBeVisible();
    await expect(fork.locator('.ec-option-detail')).toHaveCount(2);
    await fork.getByRole('radio', {name: /Fallback/}).check();
    const sent = submitResponse(page);
    await page.getByRole('button', {name: 'Send to agent'}).click();
    await sent;
    expect(poll(s.state).feedback.answers['F-1'].selected).toEqual(['fallback']);
    expect(errors).toEqual([]);
  } finally {
    s.child.kill();
  }
});

test('unbroken summary leaves send controls inside the desktop viewport', async ({page}) => {
  const document = denseDocument({requirements: false, artifacts: false});
  document.summary = 'S'.repeat(2000);
  const s = await serveDocument(document);
  try {
    await page.setViewportSize({width: 1280, height: 640});
    await page.goto(s.url);
    const sendEnd = page.getByRole('button', {name: 'send & end'});
    await expect(sendEnd).toBeVisible();
    const bounds = await sendEnd.boundingBox();
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(1280);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1280);
  } finally {
    s.child.kill();
  }
});

test('mouse click selects a radio just above the pinned desktop composer', async ({page}) => {
  const s = await serveDocument(denseDocument({requirements: false, artifacts: false}));
  try {
    await page.setViewportSize({width: 1280, height: 640});
    await page.goto(s.url);
    await expect(page.locator('.mc-composer')).toHaveCSS('position', 'sticky');
    const fork = page.getByRole('group', {name: 'Fork 2: where does the retry count live?'});
    const radio = fork.getByRole('radio', {name: /Fork 2 option a/});
    await expect(radio).not.toBeChecked();
    const point = await radio.evaluate(node => {
      const composer = document.querySelector('.mc-composer');
      const center = () => {
        const box = node.getBoundingClientRect();
        return {x: box.left + box.width / 2, y: box.top + box.height / 2};
      };
      window.scrollBy(0, center().y - composer.getBoundingClientRect().top + 4);
      const {x, y} = center();
      return {
        x, y,
        hitsRadio: document.elementFromPoint(x, y) === node,
        cardBottom: node.closest('.ec-option').getBoundingClientRect().bottom,
        composerTop: composer.getBoundingClientRect().top,
      };
    });
    expect(point.hitsRadio).toBe(true);
    expect(point.cardBottom).toBeGreaterThan(point.composerTop);
    await page.mouse.click(point.x, point.y);
    await expect(radio).toBeChecked();
  } finally {
    s.child.kill();
  }
});

test('Tab keeps normal and tall option focus clear of the pinned desktop composer', async ({page}) => {
  const document = denseDocument({requirements: false, artifacts: false});
  document.questions[2].options[0].tradeoff = document.questions[2].options[0].tradeoff.repeat(20);
  const s = await serveDocument(document);
  try {
    await page.setViewportSize({width: 1280, height: 640});
    await page.goto(s.url);
    await expect(page.locator('.mc-composer')).toHaveCSS('position', 'sticky');
    const fork = page.getByRole('group', {name: 'Fork 1: where does the retry count live?'});
    const other = fork.getByRole('button', {name: 'other…'});
    await other.evaluate(node => window.scrollTo(0, window.scrollY + node.getBoundingClientRect().top - window.innerHeight + 28));
    await fork.getByRole('radio', {name: /Fork 1 option c/}).focus();
    await page.keyboard.press('Tab');
    await expect(other).toBeFocused();
    const geometry = await page.evaluate(() => {
      const button = document.activeElement.getBoundingClientRect();
      const composer = document.querySelector('.mc-composer').getBoundingClientRect();
      return {buttonBottom: button.bottom, composerTop: composer.top, composerBottom: composer.bottom, height: window.innerHeight};
    });
    expect(geometry.composerBottom).toBeLessThanOrEqual(geometry.height);
    expect(geometry.buttonBottom).toBeLessThanOrEqual(geometry.composerTop);
    const composerInput = page.getByRole('textbox', {name: 'Message the agent'});
    await composerInput.evaluate(node => { node.style.height = '260px'; });
    const nextRadio = page.getByRole('group', {name: 'Fork 2: where does the retry count live?'}).getByRole('radio', {name: /Fork 2 option a/});
    await nextRadio.evaluate(node => window.scrollTo(0, window.scrollY + node.getBoundingClientRect().top - window.innerHeight + 28));
    await page.keyboard.press('Tab');
    await expect(nextRadio).toBeFocused();
    const resized = await nextRadio.evaluate(node => ({
      cardBottom: node.closest('.ec-option').getBoundingClientRect().bottom,
      composerTop: document.querySelector('.mc-composer').getBoundingClientRect().top,
      composerHeight: document.querySelector('.mc-composer').getBoundingClientRect().height,
    }));
    expect(resized.composerHeight).toBeGreaterThan(260);
    expect(resized.cardBottom).toBeLessThanOrEqual(resized.composerTop);
    const tallRadio = page.getByRole('group', {name: 'Fork 3: where does the retry count live?'}).getByRole('radio', {name: /Fork 3 option a/});
    await page.getByRole('group', {name: 'Fork 2: where does the retry count live?'}).getByRole('button', {name: 'other…'}).focus();
    await tallRadio.evaluate(node => {
      const composerTop = document.querySelector('.mc-composer').getBoundingClientRect().top;
      window.scrollBy(0, node.getBoundingClientRect().top - composerTop + 28);
    });
    await page.keyboard.press('Tab');
    await expect(tallRadio).toBeFocused();
    const tall = await tallRadio.evaluate(node => ({
      radioTop: node.getBoundingClientRect().top,
      radioBottom: node.getBoundingClientRect().bottom,
      cardHeight: node.closest('.ec-option').getBoundingClientRect().height,
      composerTop: document.querySelector('.mc-composer').getBoundingClientRect().top,
    }));
    expect(tall.cardHeight).toBeGreaterThan(tall.composerTop);
    expect(tall.radioTop).toBeGreaterThanOrEqual(0);
    expect(tall.radioBottom).toBeLessThanOrEqual(tall.composerTop);
  } finally {
    s.child.kill();
  }
});
