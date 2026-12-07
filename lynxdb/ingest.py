#!/usr/bin/env python3
"""Load the OTel-logs Parquet parts into LynxDB, one row group per request.

LynxDB reads a Parquet body natively (POST /api/v1/ingest), but it keeps the
whole body in a file under its data directory while it loads it, as one unit
that becomes visible at the end. A 41 GB part sent whole would need its own
size again in free disk, ingest.max_body_size raised to 41 GB, and would show
no progress for the length of the load. So each row group goes as a Parquet
file of its own: its column chunks are copied as they are, without decoding,
behind a footer that describes that row group alone. A body is then about
25 MB, under the default ingest.max_body_size of 100 MB, and every answer
counts the rows of one row group, which gives the progress of the load.

Stdlib only: the footer is read and written with a small Thrift compact
protocol codec below. Usage:

    ingest.py --url http://127.0.0.1:3100 --index otel_logs [--workers N] part_000.parquet ...

Prints a progress line every --progress seconds: rows stored, the rate over
the last interval and overall, and the projected end. A request that fails
or is refused stops the load with the server's message (no retry); a row
that was not stored (failed or expired) fails it too.
"""
import argparse
import http.client
import json
import os
import queue
import struct
import sys
import threading
import time
import urllib.parse

# --- Thrift compact protocol ------------------------------------------------
# A struct decodes to a list of [field id, type, value]; a list to
# (element type, [values]). Encoding gives back the same bytes for an
# unchanged value.

STOP, TRUE, FALSE, BYTE, I16, I32, I64, DOUBLE, BINARY, LIST, SET, MAP, STRUCT = range(13)


class Reader:
    def __init__(self, buf):
        self.buf, self.pos = buf, 0

    def byte(self):
        b = self.buf[self.pos]
        self.pos += 1
        return b

    def varint(self):
        shift = result = 0
        while True:
            b = self.byte()
            result |= (b & 0x7F) << shift
            if not b & 0x80:
                return result
            shift += 7

    def zigzag(self):
        n = self.varint()
        return (n >> 1) ^ -(n & 1)

    def value(self, t):
        if t in (TRUE, FALSE):
            # Only inside a list or map; a field carries its bool in its type.
            return self.byte() == TRUE
        if t == BYTE:
            return self.byte()
        if t in (I16, I32, I64):
            return self.zigzag()
        if t == DOUBLE:
            v = self.buf[self.pos:self.pos + 8]
            self.pos += 8
            return bytes(v)
        if t == BINARY:
            n = self.varint()
            v = self.buf[self.pos:self.pos + n]
            self.pos += n
            return bytes(v)
        if t in (LIST, SET):
            h = self.byte()
            n, et = h >> 4, h & 0x0F
            if n == 15:
                n = self.varint()
            return (et, [self.value(et) for _ in range(n)])
        if t == MAP:
            n = self.varint()
            if n == 0:
                return (0, 0, [])
            kv = self.byte()
            kt, vt = kv >> 4, kv & 0x0F
            return (kt, vt, [(self.value(kt), self.value(vt)) for _ in range(n)])
        if t == STRUCT:
            return self.struct()
        raise ValueError(f"thrift: unknown type {t}")

    def struct(self):
        fields, last = [], 0
        while True:
            h = self.byte()
            t = h & 0x0F
            if t == STOP:
                return fields
            delta = h >> 4
            fid = last + delta if delta else self.zigzag()
            last = fid
            v = (t == TRUE) if t in (TRUE, FALSE) else self.value(t)
            fields.append([fid, t, v])


class Writer:
    def __init__(self):
        self.out = bytearray()

    def varint(self, n):
        while True:
            b = n & 0x7F
            n >>= 7
            if n:
                self.out.append(b | 0x80)
            else:
                self.out.append(b)
                return

    def zigzag(self, n):
        self.varint((n << 1) ^ (n >> 63))

    def value(self, t, v):
        if t in (TRUE, FALSE):
            self.out.append(TRUE if v else FALSE)
        elif t == BYTE:
            self.out.append(v & 0xFF)
        elif t in (I16, I32, I64):
            self.zigzag(v)
        elif t == DOUBLE:
            self.out += v
        elif t == BINARY:
            self.varint(len(v))
            self.out += v
        elif t in (LIST, SET):
            et, items = v
            if len(items) < 15:
                self.out.append(len(items) << 4 | et)
            else:
                self.out.append(0xF0 | et)
                self.varint(len(items))
            for item in items:
                self.value(et, item)
        elif t == MAP:
            kt, vt, items = v
            self.varint(len(items))
            if items:
                self.out.append(kt << 4 | vt)
                for k, val in items:
                    self.value(kt, k)
                    self.value(vt, val)
        elif t == STRUCT:
            self.struct(v)
        else:
            raise ValueError(f"thrift: unknown type {t}")

    def struct(self, fields):
        last = 0
        for fid, t, v in fields:
            ft = (TRUE if v else FALSE) if t in (TRUE, FALSE) else t
            delta = fid - last
            if 0 < delta <= 15:
                self.out.append(delta << 4 | ft)
            else:
                self.out.append(ft)
                self.zigzag(fid)
            last = fid
            if t not in (TRUE, FALSE):
                self.value(t, v)
        self.out.append(STOP)


def field(fields, fid):
    for f in fields:
        if f[0] == fid:
            return f
    return None


# --- Parquet: one row group as a file of its own ----------------------------
# Field ids of parquet.thrift.
FMD_NUM_ROWS, FMD_ROW_GROUPS = 3, 4
RG_COLUMNS, RG_NUM_ROWS, RG_FILE_OFFSET, RG_TOTAL_COMPRESSED, RG_ORDINAL = 1, 3, 5, 6, 7
CC_FILE_OFFSET, CC_META = 2, 3
CC_PAGE_INDEXES = (4, 5, 6, 7)  # offset index and column index: not copied
CMD_TOTAL_COMPRESSED = 7
CMD_DATA_PAGE, CMD_INDEX_PAGE, CMD_DICT_PAGE = 9, 10, 11
CMD_BLOOM = (14, 15)  # bloom filter offset and length: not copied
MAGIC = b"PAR1"


class Part:
    """A Parquet file and its footer, read once."""

    def __init__(self, path):
        self.path = path
        self.size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(self.size - 8)
            tail = f.read(8)
            if tail[4:] != MAGIC:
                raise ValueError(f"{path}: not a Parquet file")
            n = struct.unpack("<I", tail[:4])[0]
            f.seek(self.size - 8 - n)
            self.meta = Reader(f.read(n)).struct()
        self.groups = field(self.meta, FMD_ROW_GROUPS)[2][1]
        self.rows = field(self.meta, FMD_NUM_ROWS)[2]

    def group_rows(self, i):
        return field(self.groups[i], RG_NUM_ROWS)[2]

    def body(self, fd, i):
        """Row group i as the bytes of a Parquet file holding it alone."""
        rg = [list(f) for f in self.groups[i]]
        columns = field(rg, RG_COLUMNS)
        out = bytearray(MAGIC)
        new_columns = []
        first = None
        for cc in columns[2][1]:
            cc = [list(f) for f in cc if f[0] not in CC_PAGE_INDEXES]
            meta = field(cc, CC_META)
            md = [list(f) for f in meta[2] if f[0] not in CMD_BLOOM]
            meta[2] = md
            starts = [field(md, k)[2] for k in (CMD_DICT_PAGE, CMD_DATA_PAGE, CMD_INDEX_PAGE)
                      if field(md, k) is not None and field(md, k)[2] > 0]
            start = min(starts)
            length = field(md, CMD_TOTAL_COMPRESSED)[2]
            delta = len(out) - start
            out += os.pread(fd, length, start)
            for k in (CMD_DICT_PAGE, CMD_DATA_PAGE, CMD_INDEX_PAGE):
                f = field(md, k)
                if f is not None and f[2] > 0:
                    f[2] += delta
            f = field(cc, CC_FILE_OFFSET)
            if f is not None and f[2] > 0:
                f[2] += delta
            if first is None:
                first = start + delta
            new_columns.append(cc)
        columns[2] = (STRUCT, new_columns)
        f = field(rg, RG_FILE_OFFSET)
        if f is not None:
            f[2] = first
        f = field(rg, RG_ORDINAL)
        if f is not None:
            f[2] = 0
        meta = [list(f) for f in self.meta]
        field(meta, FMD_NUM_ROWS)[2] = field(rg, RG_NUM_ROWS)[2]
        field(meta, FMD_ROW_GROUPS)[2] = (STRUCT, [rg])
        w = Writer()
        w.struct(meta)
        out += w.out
        out += struct.pack("<I", len(w.out)) + MAGIC
        return bytes(out)


# --- Loading -----------------------------------------------------------------

def post(url, index, body, timeout):
    """POST one Parquet body; returns the answer's data object.

    No retry: LynxDB has no back-pressure answer on this route (no 429; 503
    only while it shuts down), so a refused or failed request ends the load
    with the server's message.
    """
    u = urllib.parse.urlsplit(url)
    conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
    try:
        conn.request("POST", f"/api/v1/ingest?index={urllib.parse.quote(index)}", body=body,
                     headers={"Content-Type": "application/vnd.apache.parquet",
                              "Content-Length": str(len(body))})
        r = conn.getresponse()
        text = r.read()
    except (ConnectionError, http.client.HTTPException, OSError) as e:
        raise RuntimeError(f"request failed: {e}") from e
    finally:
        conn.close()
    if r.status != 200:
        raise RuntimeError(f"HTTP {r.status}: {text[:500].decode('utf-8', 'replace')}")
    return json.loads(text)["data"]


def wait(threads, every, progress):
    """Calls progress() every `every` seconds until all threads have ended.

    Every interval waits to one deadline, so a thread that has ended, whose
    join returns at once, does not cut it short.
    """
    while True:
        deadline = time.monotonic() + every
        for t in threads:
            t.join(timeout=max(0.0, deadline - time.monotonic()))
        if not any(t.is_alive() for t in threads):
            return
        progress()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--workers", type=int, default=0,
                    help="requests in flight; default: the number of CPUs")
    ap.add_argument("--progress", type=float, default=30, help="seconds between progress lines")
    ap.add_argument("--timeout", type=float, default=3600, help="seconds one request may take")
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()
    workers = args.workers or os.cpu_count() or 4

    parts = [Part(p) for p in args.files]
    total = sum(p.rows for p in parts)
    groups = sum(len(p.groups) for p in parts)
    print(f"[ingest] {len(parts)} file(s), {groups} row groups, {total} rows, {workers} requests in flight",
          flush=True)

    # Files one after another, row groups of a file in order; a bounded queue
    # keeps the bodies in memory to about two per worker.
    work = queue.Queue(maxsize=workers * 2)
    lock = threading.Lock()
    done = {"rows": 0, "accepted": 0, "failed": 0, "expired": 0, "groups": 0}
    errors = []
    stop = threading.Event()

    def producer():
        try:
            for p in parts:
                fd = os.open(p.path, os.O_RDONLY)
                try:
                    for i in range(len(p.groups)):
                        if stop.is_set():
                            return
                        work.put((p, i, p.body(fd, i)))
                finally:
                    os.close(fd)
        except Exception as e:  # noqa: BLE001 -- reported, then the load fails
            with lock:
                errors.append(f"reading {p.path}: {e}")
            stop.set()
        finally:
            for _ in range(workers):
                work.put(None)

    def worker():
        while True:
            item = work.get()
            if item is None:
                return
            p, i, body = item
            if stop.is_set():
                continue
            try:
                d = post(args.url, args.index, body, args.timeout)
            except Exception as e:  # noqa: BLE001 -- reported, then the load fails
                with lock:
                    errors.append(f"{os.path.basename(p.path)} row group {i}: {e}")
                stop.set()
                continue
            with lock:
                done["rows"] += p.group_rows(i)
                done["groups"] += 1
                for k in ("accepted", "failed", "expired"):
                    done[k] += int(d.get(k, 0))
                if d.get("accepted", 0) + d.get("expired", 0) + d.get("failed", 0) != p.group_rows(i):
                    errors.append(f"{os.path.basename(p.path)} row group {i}: {p.group_rows(i)} rows sent, "
                                  f"answer {json.dumps(d)}")

    start = time.monotonic()
    threads = [threading.Thread(target=producer, daemon=True)]
    threads += [threading.Thread(target=worker, daemon=True) for _ in range(workers)]
    for t in threads:
        t.start()

    last = {"t": start, "rows": 0}

    def line(final=False):
        now = time.monotonic()
        el = now - start
        with lock:
            d = dict(done)
        rate = d["accepted"] / el if el > 0 else 0.0
        recent = (d["accepted"] - last["rows"]) / (now - last["t"]) if now > last["t"] else 0.0
        last.update(t=now, rows=d["accepted"])
        text = (f"[ingest] {'done' if final else 'progress'}: {d['accepted']:,} of {total:,} rows stored "
                f"({100.0 * d['rows'] / total:.1f}%), {d['groups']} of {groups} row groups, {el:.0f} s, "
                f"{rate:,.0f} rows/s overall")
        if not final:
            text += f", {recent:,.0f} rows/s in the last {args.progress:g} s"
            if rate > 0:
                eta = (total - d["rows"]) / rate
                end = time.strftime("%H:%M:%S", time.localtime(time.time() + eta))
                text += f", ends in about {eta:,.0f} s (at {end})"
        print(text, flush=True)

    wait(threads[1:], args.progress, line)
    line(final=True)
    if done["failed"] or done["expired"]:
        errors.append(f"{done['failed']} rows failed and {done['expired']} expired (older than the "
                      f"server's retention); they were not stored")
    for e in errors:
        print(f"[ingest] ERROR {e}", file=sys.stderr)
    print(json.dumps({**done, "file_rows": total}), flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
