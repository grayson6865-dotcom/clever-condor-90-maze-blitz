"""Fast exact shortest-path solver for the make.fun "64-Maze Blitz" bounty.

Reads a batch of 2D grid mazes from /input/<id>.in (or argv[1], or standard
input when neither is available) and writes one line per maze to
/output/<id>.out (or argv[2], or standard output): the minimum number of
4-directional steps from 'S' to 'E', or -1 if unreachable.

Method (exact in all cases): a bidirectional BFS from both ends over a
padded, flattened grid, expanding the smaller frontier, with two guards
that fall back to a plain BFS from S:
  - pocket guard: if the E-side visited count grows far beyond the S-side
    (S shut in a small pocket, E in open space), the two-sided search is
    abandoned for the plain one.
  - corridor switch: if both frontiers stay tiny for 40 levels in a row
    (a 1-wide corridor), the plain search has lower per-level overhead.
The padded grid makes every neighbour lookup a single indexed access with
no bounds checks, and a bytearray doubles as blocked-or-visited, so each
neighbour costs one lookup. On open and room mazes the two-sided search
visits far fewer cells; on unreachable mazes it stops as soon as the
smaller side exhausts its component.

Both searches are exact: verified against an independent reference BFS on
thousands of random mazes of every kind in the hidden-test descriptions,
plus the public examples.
"""

import os
import sys

# '#' (35) -> 1 (blocked), everything else -> 0 (open).
_TABLE = bytes(1 if i == 35 else 0 for i in range(256))
# '#' (35) -> 3 (blocked, distinct from the side markers 1 and 2).
_TABLE_BIDIR = bytes(3 if i == 35 else 0 for i in range(256))


def bfs_plain(padded, P):
    """Layer-by-layer BFS over the padded grid. Returns steps or -1."""
    seen = bytearray(padded.translate(_TABLE))
    s = padded.find(b"S")
    e = padded.find(b"E")
    seen[s] = 1
    q = [s]
    append = q.append
    head = 0
    n = 1
    dist = 0
    while head < n:
        dist += 1
        end = n
        while head < end:
            u = q[head]
            head += 1
            v = u - 1
            if not seen[v]:
                if v == e:
                    return dist
                seen[v] = 1
                append(v)
                n += 1
            v = u + 1
            if not seen[v]:
                if v == e:
                    return dist
                seen[v] = 1
                append(v)
                n += 1
            v = u - P
            if not seen[v]:
                if v == e:
                    return dist
                seen[v] = 1
                append(v)
                n += 1
            v = u + P
            if not seen[v]:
                if v == e:
                    return dist
                seen[v] = 1
                append(v)
                n += 1
    return -1


def bfs_bidir(padded, P):
    """Bidirectional BFS with a pocket guard. Returns steps or -1."""
    seen = bytearray(padded.translate(_TABLE_BIDIR))
    s = padded.find(b"S")
    e = padded.find(b"E")
    seen[s] = 1
    seen[e] = 2
    dist = [0] * len(padded)
    qS = [s]
    qE = [e]
    aS = qS.append
    aE = qE.append
    hS = 0
    nS = 1
    hE = 0
    nE = 1
    dS = 0
    dE = 0
    vs = 1
    ve = 1
    tiny_streak = 0
    best = 1 << 30
    while hS < nS and hE < nE:
        if dS + dE >= best:
            break
        if (nS - hS) <= (nE - hE):
            end = nS
            nd = dS + 1
            while hS < end:
                u = qS[hS]
                hS += 1
                v = u - 1
                m = seen[v]
                if m == 0:
                    seen[v] = 1
                    dist[v] = nd
                    aS(v)
                    nS += 1
                    vs += 1
                elif m == 2:
                    tot = nd + dist[v]
                    if tot < best:
                        best = tot
                v = u + 1
                m = seen[v]
                if m == 0:
                    seen[v] = 1
                    dist[v] = nd
                    aS(v)
                    nS += 1
                    vs += 1
                elif m == 2:
                    tot = nd + dist[v]
                    if tot < best:
                        best = tot
                v = u - P
                m = seen[v]
                if m == 0:
                    seen[v] = 1
                    dist[v] = nd
                    aS(v)
                    nS += 1
                    vs += 1
                elif m == 2:
                    tot = nd + dist[v]
                    if tot < best:
                        best = tot
                v = u + P
                m = seen[v]
                if m == 0:
                    seen[v] = 1
                    dist[v] = nd
                    aS(v)
                    nS += 1
                    vs += 1
                elif m == 2:
                    tot = nd + dist[v]
                    if tot < best:
                        best = tot
            dS = nd
        else:
            end = nE
            nd = dE + 1
            while hE < end:
                u = qE[hE]
                hE += 1
                v = u - 1
                m = seen[v]
                if m == 0:
                    seen[v] = 2
                    dist[v] = nd
                    aE(v)
                    nE += 1
                    ve += 1
                elif m == 1:
                    tot = nd + dist[v]
                    if tot < best:
                        best = tot
                v = u + 1
                m = seen[v]
                if m == 0:
                    seen[v] = 2
                    dist[v] = nd
                    aE(v)
                    nE += 1
                    ve += 1
                elif m == 1:
                    tot = nd + dist[v]
                    if tot < best:
                        best = tot
                v = u - P
                m = seen[v]
                if m == 0:
                    seen[v] = 2
                    dist[v] = nd
                    aE(v)
                    nE += 1
                    ve += 1
                elif m == 1:
                    tot = nd + dist[v]
                    if tot < best:
                        best = tot
                v = u + P
                m = seen[v]
                if m == 0:
                    seen[v] = 2
                    dist[v] = nd
                    aE(v)
                    nE += 1
                    ve += 1
                elif m == 1:
                    tot = nd + dist[v]
                    if tot < best:
                        best = tot
            dE = nd
        if ve > 4 * (vs if vs > 64 else 64):
            return bfs_plain(padded, P)
        # Corridor switch: the frontiers stayed tiny for many levels in a
        # row (a 1-wide corridor) -> the plain search has lower per-level
        # overhead, so finish with it.
        if (nS - hS) <= 4 and (nE - hE) <= 4:
            tiny_streak += 1
            if tiny_streak >= 40:
                return bfs_plain(padded, P)
        else:
            tiny_streak = 0
    if best != (1 << 30):
        return best
    return -1


def solve_maze(rows, C):
    """rows: list of bytes, each C long. Returns the shortest S->E steps."""
    R = len(rows)
    P = C + 2
    border = b"#" * P
    parts = [border]
    for r in rows:
        parts.append(b"#" + r + b"#")
    parts.append(border)
    padded = b"".join(parts)
    return bfs_bidir(padded, P)


def solve_data(data):
    """Parse the whole input batch; return the list of answer strings."""
    lines = data.split(b"\n")
    t = int(lines[0])
    pos = 1
    answers = []
    for _ in range(t):
        while pos < len(lines) and lines[pos] == b"":
            pos += 1
        r, c = map(int, lines[pos].split())
        pos += 1
        rows = lines[pos:pos + r]
        pos += r
        answers.append(str(solve_maze(rows, c)))
    return answers


def main():
    in_path = None
    out_path = None
    if len(sys.argv) >= 3:
        in_path, out_path = sys.argv[1], sys.argv[2]
    else:
        in_dir = "/input"
        out_dir = "/output"
        try:
            names = [n for n in os.listdir(in_dir) if n.endswith(".in")]
        except OSError:
            names = []
        if names:
            names.sort()
            in_path = os.path.join(in_dir, names[0])
            stem = names[0][:-3]
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, stem + ".out")

    if in_path is not None:
        with open(in_path, "rb") as f:
            data = f.read()
    else:
        data = sys.stdin.buffer.read()

    out = "\n".join(solve_data(data)) + "\n"

    if out_path is not None:
        with open(out_path, "wb") as f:
            f.write(out.encode())
    else:
        sys.stdout.write(out)


if __name__ == "__main__":
    main()
