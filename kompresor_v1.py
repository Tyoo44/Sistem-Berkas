import os
import sys
import time
import struct
import zlib
import heapq
import subprocess
from collections import Counter
import webview

MAGIC = b"DCT1"
_B2S = [format(i, "08b") for i in range(256)]


def build_container(algo_id, name, orig_size, crc, payload):
    nb = name.encode("utf-8")
    head = MAGIC + bytes([algo_id]) + struct.pack(">H", len(nb)) + nb
    head += struct.pack(">QI", orig_size, crc)
    return head + payload


def parse_container(blob):
    if blob[:4] != MAGIC:
        raise ValueError("Bukan berkas .dct yang valid!")
    algo_id = blob[4]
    nl = struct.unpack(">H", blob[5:7])[0]
    name = blob[7:7 + nl].decode("utf-8")
    pos = 7 + nl
    orig, crc = struct.unpack(">QI", blob[pos:pos + 12])
    return algo_id, name, orig, crc, blob[pos + 12:]


def bits_to_bytes(bits):
    out = bytearray()
    step = 8 * 4096
    for i in range(0, len(bits), step):
        chunk = bits[i:i + step]
        out += int(chunk, 2).to_bytes(len(chunk) // 8, "big")
    return bytes(out)


def bytes_to_bits(b):
    return "".join(map(_B2S.__getitem__, b))


# ---------- RLE ----------
def rle_compress(data):
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        b = data[i]
        j = i + 1
        while j < n and data[j] == b and j - i < 255:
            j += 1
        out += bytes([j - i, b])
        i = j
    return bytes(out)


def rle_decompress(comp):
    out = bytearray()
    for i in range(0, len(comp), 2):
        out += bytes([comp[i + 1]]) * comp[i]
    return bytes(out)


# ---------- Huffman ----------
def huff_codes(freq):
    if not freq:
        return {}
    if len(freq) == 1:
        return {next(iter(freq)): "0"}
    heap = [(f, i, s) for i, (s, f) in enumerate(sorted(freq.items()))]
    heapq.heapify(heap)
    c = len(heap)
    while len(heap) > 1:
        f1, _, a = heapq.heappop(heap)
        f2, _, b = heapq.heappop(heap)
        heapq.heappush(heap, (f1 + f2, c, (a, b)))
        c += 1
    codes, stack = {}, [(heap[0][2], "")]
    while stack:
        node, p = stack.pop()
        if isinstance(node, tuple):
            stack.append((node[0], p + "0"))
            stack.append((node[1], p + "1"))
        else:
            codes[node] = p
    return codes


def huff_compress(data):
    freq = Counter(data)
    codes = huff_codes(freq)
    header = struct.pack(">H", len(freq)) + b"".join(
        struct.pack(">BI", s, f) for s, f in sorted(freq.items())
    )
    tbl = [codes.get(i, "") for i in range(256)]
    bits = "".join(map(tbl.__getitem__, data))
    pad = (-len(bits)) % 8
    bits += "0" * pad
    return header + bytes([pad]) + bits_to_bytes(bits)


def huff_decompress(payload):
    n = struct.unpack(">H", payload[:2])[0]
    pos, freq = 2, {}
    for _ in range(n):
        s, f = struct.unpack(">BI", payload[pos:pos + 5])
        freq[s] = f
        pos += 5
    pad = payload[pos]
    pos += 1
    total = sum(freq.values())
    inv = {v: k for k, v in huff_codes(freq).items()}
    bits = bytes_to_bits(payload[pos:])
    if pad:
        bits = bits[:-pad]
    out, cur = bytearray(), ""
    for ch in bits:
        cur += ch
        s = inv.get(cur)
        if s is not None:
            out.append(s)
            cur = ""
            if len(out) == total:
                break
    return bytes(out)


# ---------- LZ77 (LZSS) ----------
WINDOW, MAXLEN = 4096, 18


def lz_compress(data):
    n, i = len(data), 0
    out, buf = bytearray(), bytearray()
    table, flags, fbit = {}, 0, 0
    while i < n:
        best_len, best_off = 0, 0
        if i + 3 <= n:
            cands = table.get(data[i:i + 3])
            if cands:
                maxl = min(MAXLEN, n - i)
                for p in reversed(cands):
                    off = i - p
                    if off > WINDOW:
                        break
                    l = 3
                    while l < maxl and data[p + l] == data[i + l]:
                        l += 1
                    if l > best_len:
                        best_len, best_off = l, off
                        if l == maxl:
                            break
        if best_len >= 3:
            flags |= 1 << fbit
            buf += (((best_off - 1) << 4) | (best_len - 3)).to_bytes(2, "big")
            step = best_len
        else:
            buf.append(data[i])
            step = 1
        for j in range(i, i + step):
            if j + 3 <= n:
                lst = table.setdefault(data[j:j + 3], [])
                lst.append(j)
                if len(lst) > 32:
                    del lst[0]
        i += step
        fbit += 1
        if fbit == 8:
            out.append(flags)
            out += buf
            flags, fbit, buf = 0, 0, bytearray()
    if fbit:
        out.append(flags)
        out += buf
    return bytes(out)


def lz_decompress(comp):
    out, i, n = bytearray(), 0, len(comp)
    while i < n:
        flags = comp[i]
        i += 1
        for b in range(8):
            if i >= n:
                break
            if (flags >> b) & 1:
                code = int.from_bytes(comp[i:i + 2], "big")
                i += 2
                off, ln = (code >> 4) + 1, (code & 15) + 3
                start = len(out) - off
                for k in range(ln):
                    out.append(out[start + k])
            else:
                out.append(comp[i])
                i += 1
    return bytes(out)


ALGOS = {
    "RLE": (1, rle_compress, rle_decompress),
    "Huffman": (2, huff_compress, huff_decompress),
    "LZ77": (3, lz_compress, lz_decompress),
}
BY_ID = {v[0]: (k, v[2]) for k, v in ALGOS.items()}


def analyze_bytes(data):
    if not data:
        return []
    total = len(data)
    freq = Counter(data)
    codes = huff_codes(freq)
    rows = []
    for sym, count in freq.most_common(120):
        if sym == 32:
            label = "' ' (Spasi)"
        elif sym == 10:
            label = "\\n (Newline)"
        elif sym == 13:
            label = "\\r (Return)"
        elif sym == 9:
            label = "\\t (Tab)"
        elif 33 <= sym <= 126:
            label = f"'{chr(sym)}'"
        else:
            label = "Non-Printable"
        code = codes.get(sym, "-")
        rows.append({
            "symbol": label,
            "dec_hex": f"{sym} (0x{sym:02X})",
            "freq": count,
            "weight": f"{(count / total * 100):.2f}%",
            "code": code,
            "bits": len(code) if code != "-" else 0
        })
    return rows


class DesktopAPI:
    def __init__(self):
        self.src_path = None
        self.last_out = None

    def pick_file(self):
        result = webview.windows[0].create_file_dialog(webview.OPEN_DIALOG)
        if result and len(result) > 0:
            path = result[0]
            self.src_path = path
            return {
                "ok": True,
                "path": path,
                "name": os.path.basename(path),
                "size": os.path.getsize(path)
            }
        return {"ok": False}

    def compress(self, algo):
        if not self.src_path or not os.path.exists(self.src_path):
            return {"ok": False, "error": "Pilih berkas target terlebih dahulu!"}
        if algo not in ALGOS:
            return {"ok": False, "error": f"Algoritma {algo} tidak dikenal."}
        try:
            with open(self.src_path, "rb") as f:
                data = f.read()
            aid, comp_fn, _ = ALGOS[algo]
            crc_val = zlib.crc32(data)
            t0 = time.perf_counter()
            payload = comp_fn(data)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            blob = build_container(aid, os.path.basename(self.src_path), len(data), crc_val, payload)
            out_path = self.src_path + ".dct"
            with open(out_path, "wb") as f:
                f.write(blob)
            self.last_out = out_path
            table = analyze_bytes(data)
            return {
                "ok": True,
                "algo": algo,
                "out_path": out_path,
                "out_name": os.path.basename(out_path),
                "in_size": len(data),
                "out_size": len(blob),
                "time_ms": round(dt_ms, 2),
                "crc32": f"{crc_val:08x}",
                "table": table,
                "unique_symbols": len(Counter(data))
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def decompress(self):
        if not self.src_path or not os.path.exists(self.src_path):
            return {"ok": False, "error": "Pilih berkas .dct terlebih dahulu!"}
        try:
            with open(self.src_path, "rb") as f:
                blob = f.read()
            aid, orig_name, orig_size, expected_crc, payload = parse_container(blob)
            if aid not in BY_ID:
                return {"ok": False, "error": "ID algoritma pada header tidak dikenali!"}
            algo_name, dec_fn = BY_ID[aid]
            t0 = time.perf_counter()
            restored = dec_fn(payload)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            actual_crc = zlib.crc32(restored)
            if len(restored) != orig_size or actual_crc != expected_crc:
                return {"ok": False, "error": "Verifikasi CRC32 GAGAL! Data berkas korup."}
            out_path = os.path.join(os.path.dirname(self.src_path), "restored_" + orig_name)
            with open(out_path, "wb") as f:
                f.write(restored)
            self.last_out = out_path
            table = analyze_bytes(restored)
            return {
                "ok": True,
                "algo": algo_name,
                "out_path": out_path,
                "out_name": os.path.basename(out_path),
                "in_size": len(blob),
                "out_size": len(restored),
                "time_ms": round(dt_ms, 2),
                "crc32": f"{actual_crc:08x}",
                "table": table,
                "unique_symbols": len(Counter(restored))
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_folder(self):
        target = os.path.dirname(self.last_out or self.src_path or os.getcwd())
        if not os.path.exists(target):
            target = os.getcwd()
        if sys.platform.startswith("win"):
            os.startfile(target)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
        return {"ok": True}

    def reset_state(self):
        self.src_path = None
        self.last_out = None
        return {"ok": True}


if __name__ == "__main__":
    api = DesktopAPI()
    html_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
    webview.create_window(
        "Kompresor Studio — Multi-Algorithm Data Compression Suite",
        url=html_file,
        js_api=api,
        width=1240,
        height=780,
        min_size=(1020, 660)
    )
    webview.start()