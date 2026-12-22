# DSA Visualizer

Step through data-structure and algorithm runs one frame at a time. Built with Next.js, React and TypeScript; there is no backend, everything runs in the browser.

**59 algorithms and data structures**

| Category | What is in it |
|---|---|
| Sorting | bubble, selection, insertion, quick (median-of-three, three-way), merge, heap, shell, counting, radix |
| Searching | linear, binary, jump, exponential, interpolation, lower / upper bound |
| Data structures | stack, queue, linked list (with cycle detection), min / max heap, hash table (chaining and linear probing with tombstones), trie, union-find |
| Trees | binary search tree, AVL tree (rotations shown), inorder / preorder / postorder / level-order traversal |
| Graphs | BFS, DFS, Dijkstra, Bellman-Ford, Floyd-Warshall, Kruskal, Prim, topological sort, cycle detection, connected components, bipartite check, strongly connected components |
| Dynamic programming | Fibonacci, LCS, edit distance, 0/1 knapsack, coin change, LIS, Kadane |
| Backtracking | N-Queens, Tower of Hanoi, subsets, permutations |
| Strings and patterns | KMP, Rabin-Karp, balanced brackets, longest palindrome, sliding window, two pointers |

Each page has editable input, a step player (play, pause, scrub, speed), the final result, and a complexity note.

## Run it

```bash
npm install
npm run dev        # http://localhost:3000
```

Other scripts: `npm test`, `npm run lint`, `npm run typecheck`, `npm run build`.

## How it is built

Every algorithm lives in `lib/` as plain TypeScript and returns two things: its real result and the list of frames that explain it. The UI only draws frames. That split means the tests check the *result* against a reference implementation, independent of the drawing.

`lib/registry.ts` lists every algorithm with its input fields, complexity and a function that parses the input and runs it. The page is generic over that list, so adding an algorithm means writing the function and one registry entry.

## Edge cases and tests

`npm test` runs about 430 tests (Vitest). Besides known answers they compare against reference implementations on seeded random inputs (sorting vs `Array.sort`, searches vs `includes`, Dijkstra vs a plain Bellman-Ford, Kruskal vs Prim, knapsack and coin change vs brute force, hash tables vs `Map`, AVL balance checked after every insert and delete, and so on).

Cases covered include empty and single-element input, duplicates, negatives, all-equal and already-sorted or reversed input, unsorted input to binary search, decimals given to counting and radix sort, disconnected graphs, unreachable nodes, self-loops and parallel edges, negative edges and negative cycles, directed versus undirected input, tombstones in the probing hash table, trie pruning, and invalid or hostile input (the page shows a message instead of throwing). Deep inputs (3,000-element sorted array for quick sort, 20,000-node path for DFS, 3,000 sorted BST inserts) check that nothing recurses until the stack overflows.

## Limits

Inputs are capped (60 numbers, 26 graph nodes, 80 characters of text, 8 queens, 6 disks) so a run always finishes quickly and the frame list stays small. Frames are capped at 4,000 per run.

Fibonacci stops at 70 because doubles are exact only up to there. Counting sort refuses a value range over 100,000.

## Note on the earlier version

This project started as a single-file Streamlit app. It was rebuilt in Next.js, and the algorithm set was widened a lot.
