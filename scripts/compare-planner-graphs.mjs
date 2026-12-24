/**
 * Compare two offline planner inputs without giving either tool the historical diff.
 * Run with Node 22.18+ and ckb / code-review-graph on PATH:
 *   node scripts/compare-planner-graphs.mjs CKB_ROOT CRG_ROOT probes.json
 * Use clean copies of the same Git tree. In the first, run ckb init --no-activate
 * and scip-python index --project-name easy-cheese. In the other, run
 * code-review-graph build --repo .  Rebuild both if the source changes.
 * Input: {"criteria":[{"criterion":"AC-1","text":"Render the notes"}],
 *         "symbols":["src/example.py::render"]}. Use top-level Python functions.
 */
import { execFile } from 'node:child_process';
import { access, readFile, realpath } from 'node:fs/promises';
import { join, relative } from 'node:path';
import { promisify } from 'node:util';

const run = promisify(execFile);
const stop = new Set('when then shall system that this with from into only whose than runs'.split(' '));

export function terms(text) {
	const words = text.toLowerCase().match(/[a-z_][a-z_0-9]{3,}/g) ?? [];
	const unique = [...new Set(words.filter(word => !stop.has(word)))];
	const rest = unique.slice(2).sort((a, b) => b.length - a.length);
	return [...unique.slice(0, 2), ...rest.slice(0, 1)];
}

export function candidates(lists) {
	const symbols = new Set();
	const files = new Set();
	for (let rank = 0; rank < Math.max(0, ...lists.map(list => list.length)); rank++) {
		for (const list of lists) {
			const hit = list[rank];
			if (!hit) continue;
			symbols.add(hit);
			files.add(hit.split('::')[0]);
		}
	}
	return { symbols: [...symbols].slice(0, 5), files: [...files].slice(0, 5) };
}

async function query(root, tool, ...args) {
	const { stdout } = await run(tool, args, { cwd: root, timeout: 60000, maxBuffer: 8 * 1024 ** 2 });
	const data = JSON.parse(stdout);
	if (data.error || (data.status && data.status !== 'ok')) {
		throw new Error(`${tool} ${args[0]}: ${data.error ?? data.status}`);
	}
	return data;
}

const sorted = values => [...new Set(values)].sort();

export function graphEdges(root, target, edges, tests) {
	const callers = edges.filter(edge => edge.target === target && edge.target_resolution !== 'unresolved');
	const linked = tests.filter(test => !test.inferred_by);
	return {
		callers: sorted(callers.map(edge => relative(root, edge.source))),
		tests: sorted(linked.filter(test => !test.indirect).map(test => relative(root, test.file_path))),
		indirectTests: sorted(linked.filter(test => test.indirect).map(test => relative(root, test.file_path))),
		unresolved: edges.length - callers.length,
		inferredTests: tests.length - linked.length,
	};
}

async function expandGraph(root, target) {
	const get = pattern => query(root, 'code-review-graph', 'query', pattern, target, '--repo', '.');
	const calls = await get('callers_of');
	const refs = await get('references_to');
	const tests = await get('tests_for');
	const result = graphEdges(root, target, calls.edges, tests.results);
	const uses = graphEdges(root, target, refs.edges, []);
	return {
		...result,
		files: sorted([...result.callers, ...uses.callers].map(id => id.split('::')[0]).concat(result.tests)),
		unresolvedReferences: uses.unresolved,
		omitted: { callers: calls.results_omitted, references: refs.results_omitted, tests: tests.results_omitted },
	};
}

export function ckbCallers(nodes) {
	return sorted(nodes.filter(node => node.role === 'caller')
		.map(node => `${node.location.path}::${node.name.replaceAll('#', '.')}`));
}

async function expandCkb(root, id) {
	const get = (command, option) => query(root, 'ckb', command, id, option, '--depth=1', '--format=json');
	const graph = await get('callgraph', '--direction=callers');
	const impact = await get('impact', '--include-tests');
	const { direct, tests = [], ...coverage } = impact.consumerFiles;
	return {
		callers: ckbCallers(graph.nodes),
		files: sorted([...direct, ...tests]),
		tests: sorted(tests),
		coverage,
		truncated: Boolean(graph.truncated || impact.truncated),
	};
}

async function search(root, tool, word, limit) {
	if (tool === 'ckb') {
		const data = await query(root, tool, 'search', word, '--format=json', '--limit', String(limit));
		const hits = data.symbols.filter(row => row.kind === 'function' && row.location.path.endsWith('.py'));
		if (hits.some(row => !row.stableId.startsWith('scip-python '))) {
			throw new Error(`Expected SCIP results for ${word}; check the Python index`);
		}
		return hits.map(row => ({ symbol: `${row.location.path}::${row.name}`, id: row.stableId }));
	}
	const data = await query(root, tool, 'search', word, '--limit', String(limit), '--repo', '.');
	return data.results.filter(row => ['Function', 'Test'].includes(row.kind) && row.file_path.endsWith('.py'))
		.map(row => ({ symbol: `${relative(root, row.file_path)}::${row.name}`, id: row.qualified_name }));
}

async function probe(root, tool, { criteria, symbols }) {
	// Serialize queries within one database. Parallel CKB opens can contend for its SQLite lock.
	const cache = new Map();
	const discovery = [];
	for (const { criterion, text } of criteria) {
		const words = terms(text);
		for (const word of words) {
			if (!cache.has(word)) {
				const hits = await search(root, tool, word, 20);
				cache.set(word, hits.map(hit => hit.symbol));
			}
		}
		discovery.push({ criterion, words, ...candidates(words.map(word => cache.get(word))) });
	}
	const expansion = [];
	for (const symbol of symbols) {
		if (!/^[^:]+\.py::[a-zA-Z_]\w*$/.test(symbol)) throw new Error(`Invalid symbol: ${symbol}`);
		const hits = await search(root, tool, symbol.split('::')[1], 100);
		const exact = hits.filter(hit => hit.symbol === symbol);
		if (exact.length !== 1) {
			expansion.push({ symbol, unavailable: exact.length ? 'ambiguous' : 'not found in top 100' });
			continue;
		}
		const id = exact[0].id;
		const expand = tool === 'ckb' ? expandCkb : expandGraph;
		expansion.push({ symbol, ...await expand(root, id) });
	}
	return { discovery, expansion };
}

async function snapshot(root) {
	const extras = await run('git', ['ls-files', '--others', '--exclude-standard'], { cwd: root });
	if (extras.stdout) throw new Error(`Untracked input in ${root}`);
	await run('git', ['diff', '--quiet'], { cwd: root });
	const { stdout } = await run('git', ['write-tree'], { cwd: root });
	return stdout.trim();
}

if (import.meta.main) {
	const [first, second, input] = process.argv.slice(2);
	const [ckbRoot, graphRoot] = await Promise.all([realpath(first), realpath(second)]);
	await access(join(ckbRoot, 'index.scip'));
	await access(join(graphRoot, '.code-review-graph', 'graph.db'));
	const tree = await snapshot(ckbRoot);
	if (graphRoot === ckbRoot || tree !== await snapshot(graphRoot)) {
		throw new Error('Use separate copies of the same Git tree');
	}
	const probes = JSON.parse(await readFile(input, 'utf8'));
	if (!Array.isArray(probes.criteria) || !Array.isArray(probes.symbols)
		|| !probes.criteria.every(row => typeof row?.criterion === 'string' && typeof row.text === 'string')
		|| !probes.symbols.every(symbol => typeof symbol === 'string')) {
		throw new Error('Expected criteria with criterion and text fields, and an array of symbol names');
	}
	const [ckb, graph] = await Promise.all([
		probe(ckbRoot, 'ckb', probes),
		probe(graphRoot, 'code-review-graph', probes),
	]);
	console.log(JSON.stringify({ tree, ckb, graph }, null, 2));
}
