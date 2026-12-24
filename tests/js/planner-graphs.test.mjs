import assert from 'node:assert/strict';
import { test } from 'node:test';
import { candidates, ckbCallers, graphEdges, terms } from '../../scripts/compare-planner-graphs.mjs';

test('use the same bounded queries for both indexes, retaining a literal identifier', () => {
	assert.deepEqual(terms('WHEN a checkpoint replaces notes THE SYSTEM SHALL set notes_revision_number.'),
		['checkpoint', 'replaces', 'notes_revision_number']);
});

test('interleave results by rank and spend the file budget only once per path', () => {
	const hits = candidates([
		['a.py::one', 'a.py::two', 'c.py::three', 'd.py::four'],
		['b.py::one', 'a.py::one', 'e.py::three', 'f.py::four'],
	]);
	assert.deepEqual(hits.symbols, ['a.py::one', 'b.py::one', 'a.py::two', 'c.py::three', 'e.py::three']);
	assert.deepEqual(hits.files, ['a.py', 'b.py', 'c.py', 'e.py', 'd.py']);
});

test('a same-name unresolved call or a guessed test is not a resolved caller or test', () => {
	const target = '/repo/api.py::target';
	const caller = { source: '/repo/client.py::run', target };
	const result = graphEdges('/repo', target, [
		caller, caller, { source: '/repo/other.py::run', target: 'target', target_resolution: 'unresolved' },
	], [
		{ file_path: '/repo/test_api.py' },
		{ file_path: '/repo/test_client.py', indirect: true },
		{ file_path: '/repo/test_unrelated.py', inferred_by: 'naming_convention' },
	]);
	assert.deepEqual(result.callers, ['client.py::run']);
	assert.deepEqual(result.tests, ['test_api.py']);
	assert.deepEqual(result.indirectTests, ['test_client.py']);
	assert.equal(result.unresolved, 1);
	assert.equal(result.inferredTests, 1);
});

test('compare CKB methods with the same qualified names as code-review-graph', () => {
	const nodes = [
		{ role: 'root', name: 'save' },
		{ role: 'caller', name: 'Store#put', location: { path: 'cache.py' } },
	];
	assert.deepEqual(ckbCallers(nodes), ['cache.py::Store.put']);
});
