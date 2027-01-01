# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""A small pure-Python QR Code encoder (ISO/IEC 18004), byte mode, versions 1-40, error correction L/M/Q/H.

No system package or external program is used. `matrix(text)` returns the module matrix as rows of booleans (true
is a dark module); `encode(text)` returns rows of "0"/"1" including the quiet zone; `ansi(rows)` renders rows as
half-block terminal text. Payloads are UTF-8 bytes, which is identical to ASCII for every Pocketside QR.
"""

ECC_LEVELS = {"L": 0, "M": 1, "Q": 2, "H": 3}
_ECC_FORMAT_BITS = (1, 0, 3, 2)

# ISO/IEC 18004 tables indexed [ecc][version]. Error correction codewords per block and number of blocks.
_ECC_CODEWORDS_PER_BLOCK = (
    (-1, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26,
     28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28,
     28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
    (-1, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30, 28, 30, 30, 30, 30,
     28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (-1, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28, 30, 24, 30, 30, 30,
     30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
)
_NUM_ERROR_CORRECTION_BLOCKS = (
    (-1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16,
     17, 18, 19, 19, 20, 21, 22, 24, 25),
    (-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28,
     29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
    (-1, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20, 23, 23, 25, 27, 29, 34, 34, 35, 38,
     40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68),
    (-1, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25, 25, 34, 30, 32, 35, 37, 40, 42,
     45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81),
)


def _ecc_index(ecc):
    try:
        return ECC_LEVELS[str(ecc).upper()]
    except KeyError:
        raise ValueError(f"unknown error correction level: {ecc!r}") from None


def _raw_data_modules(ver):
    """Number of data modules (including remainder bits) in a plain symbol of this version."""
    result = (16 * ver + 128) * ver + 64
    if ver >= 2:
        num_align = ver // 7 + 2
        result -= (25 * num_align - 10) * num_align - 55
        if ver >= 7:
            result -= 36
    return result


def _num_raw_codewords(ver):
    return _raw_data_modules(ver) // 8


def _num_data_codewords(ver, ecc):
    e = _ecc_index(ecc)
    return _num_raw_codewords(ver) - _ECC_CODEWORDS_PER_BLOCK[e][ver] * _NUM_ERROR_CORRECTION_BLOCKS[e][ver]


def _alignment_positions(ver):
    if ver == 1:
        return []
    num_align = ver // 7 + 2
    step = 26 if ver == 32 else (ver * 4 + num_align * 2 + 1) // (num_align * 2 - 2) * 2
    result = [6]
    pos = ver * 4 + 10
    for _ in range(num_align - 1):
        result.insert(1, pos)
        pos -= step
    return result


# Galois field GF(2^8), primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 (0x11D).
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_v = 1
for _i in range(255):
    _GF_EXP[_i] = _v
    _GF_LOG[_v] = _i
    _v <<= 1
    if _v & 0x100:
        _v ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_divisor(degree):
    result = [0] * degree
    result[-1] = 1
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_mul(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_mul(root, 2)
    return result


def _rs_remainder(data, divisor):
    result = [0] * len(divisor)
    for b in data:
        factor = b ^ result[0]
        result = result[1:] + [0]
        for i, coef in enumerate(divisor):
            result[i] ^= _gf_mul(coef, factor)
    return result


def _encode_codewords(data, ver, ecc):
    """Return the final interleaved data + error correction codewords (list of ints 0-255)."""
    e = _ecc_index(ecc)
    num_blocks = _NUM_ERROR_CORRECTION_BLOCKS[e][ver]
    ecc_len = _ECC_CODEWORDS_PER_BLOCK[e][ver]
    raw_codewords = _num_raw_codewords(ver)
    num_short_blocks = num_blocks - raw_codewords % num_blocks
    short_block_len = raw_codewords // num_blocks
    num_data = _num_data_codewords(ver, ecc)

    # Split the data codewords into blocks, the last blocks getting one extra data byte.
    blocks = []
    offset = 0
    for i in range(num_blocks):
        dlen = short_block_len - ecc_len + (0 if i < num_short_blocks else 1)
        blocks.append(list(data[offset:offset + dlen]))
        offset += dlen
    if offset != num_data:
        raise AssertionError("block split misaligned")

    divisor = _rs_divisor(ecc_len)
    ecc_blocks = [_rs_remainder(block, divisor) for block in blocks]

    result = []
    max_data_len = max(len(b) for b in blocks)
    for i in range(max_data_len):
        for block in blocks:
            if i < len(block):
                result.append(block[i])
    for i in range(ecc_len):
        for block in ecc_blocks:
            result.append(block[i])
    return result


def _append_bits(buf, value, length):
    for i in range(length - 1, -1, -1):
        buf.append((value >> i) & 1)


def _data_codewords(text, ecc):
    data = text.encode("utf-8") if isinstance(text, str) else bytes(text)
    if len(data) > 0xFFFF:
        raise ValueError("text too long for a QR code")
    ecc = str(ecc).upper()
    if ecc not in ECC_LEVELS:
        raise ValueError(f"unknown error correction level: {ecc!r}")
    version = None
    for ver in range(1, 41):
        cc_bits = 8 if ver <= 9 else 16
        capacity = _num_data_codewords(ver, ecc) * 8 - 4 - cc_bits
        if len(data) * 8 <= capacity:
            version = ver
            break
    if version is None:
        raise ValueError("text too long for a QR code")
    cc_bits = 8 if version <= 9 else 16
    capacity_bits = _num_data_codewords(version, ecc) * 8
    bits = []
    _append_bits(bits, 0b0100, 4)                 # byte mode
    _append_bits(bits, len(data), cc_bits)
    for b in data:
        _append_bits(bits, b, 8)
    # Terminator (up to 4 zero bits), byte alignment, then alternating pad codewords.
    for _ in range(min(4, capacity_bits - len(bits))):
        bits.append(0)
    while len(bits) % 8:
        bits.append(0)
    pad = (0xEC, 0x11)
    pi = 0
    while len(bits) < capacity_bits:
        _append_bits(bits, pad[pi & 1], 8)
        pi += 1
    codewords = []
    for i in range(0, len(bits), 8):
        b = 0
        for bit in bits[i:i + 8]:
            b = (b << 1) | bit
        codewords.append(b)
    return version, _encode_codewords(codewords, version, ecc)


class _Symbol:
    def __init__(self, version, ecc):
        self.version = version
        self.ecc = ecc
        self.size = version * 4 + 17
        self.modules = [[False] * self.size for _ in range(self.size)]
        self.function = [[False] * self.size for _ in range(self.size)]

    def set_function(self, x, y, dark):
        if 0 <= x < self.size and 0 <= y < self.size:
            self.modules[y][x] = bool(dark)
            self.function[y][x] = True

    def draw_finder(self, cx, cy):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                dist = max(abs(dx), abs(dy))
                self.set_function(cx + dx, cy + dy, dist != 2 and dist != 4)

    def draw_alignment(self, cx, cy):
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                dist = max(abs(dx), abs(dy))
                self.set_function(cx + dx, cy + dy, dist != 1)

    def draw_format_bits(self, mask):
        e = _ecc_index(self.ecc)
        data = _ECC_FORMAT_BITS[e] << 3 | mask
        rem = data
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = (data << 10 | rem) ^ 0x5412
        for i in range(6):
            self.set_function(8, i, (bits >> i) & 1)
        self.set_function(8, 7, (bits >> 6) & 1)
        self.set_function(8, 8, (bits >> 7) & 1)
        self.set_function(7, 8, (bits >> 8) & 1)
        for i in range(9, 15):
            self.set_function(14 - i, 8, (bits >> i) & 1)
        for i in range(8):
            self.set_function(self.size - 1 - i, 8, (bits >> i) & 1)
        for i in range(8, 15):
            self.set_function(8, self.size - 15 + i, (bits >> i) & 1)
        self.set_function(8, self.size - 8, True)

    def draw_version_bits(self):
        if self.version < 7:
            return
        rem = self.version
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        bits = self.version << 12 | rem
        for i in range(18):
            bit = (bits >> i) & 1
            a = self.size - 11 + i % 3
            b = i // 3
            self.set_function(a, b, bit)
            self.set_function(b, a, bit)

    def draw_function_patterns(self):
        for i in range(self.size):
            self.set_function(6, i, i % 2 == 0)
            self.set_function(i, 6, i % 2 == 0)
        self.draw_finder(3, 3)
        self.draw_finder(self.size - 4, 3)
        self.draw_finder(3, self.size - 4)
        positions = _alignment_positions(self.version)
        n = len(positions)
        for i in range(n):
            for j in range(n):
                if (i == 0 and j == 0) or (i == 0 and j == n - 1) or (i == n - 1 and j == 0):
                    continue
                self.draw_alignment(positions[i], positions[j])
        self.draw_format_bits(0)
        self.draw_version_bits()

    def draw_codewords(self, codewords):
        bit_len = len(codewords) * 8
        i = 0
        right = self.size - 1
        while right >= 1:
            if right == 6:
                right = 5
            for vert in range(self.size):
                for j in range(2):
                    x = right - j
                    upward = ((right + 1) & 2) == 0
                    y = self.size - 1 - vert if upward else vert
                    if not self.function[y][x] and i < bit_len:
                        self.modules[y][x] = bool((codewords[i >> 3] >> (7 - (i & 7))) & 1)
                        i += 1
            right -= 2

    @staticmethod
    def _mask_bit(mask, x, y):
        if mask == 0:
            return (x + y) % 2 == 0
        if mask == 1:
            return y % 2 == 0
        if mask == 2:
            return x % 3 == 0
        if mask == 3:
            return (x + y) % 3 == 0
        if mask == 4:
            return (x // 3 + y // 2) % 2 == 0
        if mask == 5:
            return x * y % 2 + x * y % 3 == 0
        if mask == 6:
            return (x * y % 2 + x * y % 3) % 2 == 0
        return ((x + y) % 2 + x * y % 3) % 2 == 0

    def apply_mask(self, mask):
        for y in range(self.size):
            for x in range(self.size):
                if not self.function[y][x] and self._mask_bit(mask, x, y):
                    self.modules[y][x] = not self.modules[y][x]

    def penalty(self):
        size = self.size
        mods = self.modules
        score = 0
        # N1: runs of 5 or more same-colored modules in a row or column.
        for horizontal in (True, False):
            for a in range(size):
                run_color = False
                run_len = 0
                for b in range(size):
                    color = mods[a][b] if horizontal else mods[b][a]
                    if run_len > 0 and color == run_color:
                        run_len += 1
                        if run_len == 5:
                            score += 3
                        elif run_len > 5:
                            score += 1
                    else:
                        run_color = color
                        run_len = 1
        # N2: 2x2 blocks of one color.
        for y in range(size - 1):
            row0, row1 = mods[y], mods[y + 1]
            for x in range(size - 1):
                c = row0[x]
                if c == row0[x + 1] == row1[x] == row1[x + 1]:
                    score += 3
        # N3: finder-like 1:1:3:1:1 pattern with 4 light modules on either side.
        pat_a = (False, False, False, False, True, False, True, True, True, False, True)
        pat_b = (True, False, True, True, True, False, True, False, False, False, False)
        for horizontal in (True, False):
            for a in range(size):
                line = [mods[a][b] if horizontal else mods[b][a] for b in range(size)]
                for i in range(size - 10):
                    window = tuple(line[i:i + 11])
                    if window == pat_a or window == pat_b:
                        score += 40
        # N4: deviation from 50% dark modules.
        dark = sum(sum(1 for c in row if c) for row in mods)
        total = size * size
        score += (abs(dark * 20 - total * 10) // total) * 10
        return score

    def finish(self, codewords):
        self.draw_function_patterns()
        self.draw_codewords(codewords)
        best_mask = 0
        best_penalty = None
        for mask in range(8):
            self.apply_mask(mask)
            self.draw_format_bits(mask)
            p = self.penalty()
            if best_penalty is None or p < best_penalty:
                best_penalty = p
                best_mask = mask
            self.apply_mask(mask)          # undo (XOR twice)
        self.apply_mask(best_mask)
        self.draw_format_bits(best_mask)
        return self.modules


def _symbol(text, ecc="M"):
    version, codewords = _data_codewords(text, ecc)
    sym = _Symbol(version, str(ecc).upper())
    return sym.finish(codewords)


def matrix(text, ecc="M", border=0):
    """QR module matrix as rows of booleans (True is dark). `border` adds that many quiet-zone modules."""
    if border < 0:
        raise ValueError("border must not be negative")
    mods = _symbol(text, ecc)
    if border:
        size = len(mods)
        width = size + 2 * border
        quiet = [False] * width
        out = [quiet[:] for _ in range(border)]
        for row in mods:
            out.append([False] * border + list(row) + [False] * border)
        out.extend([quiet[:] for _ in range(border)])
        return out
    return [list(row) for row in mods]


def encode(text, ecc="M", border=4):
    """QR matrix as rows of "0"/"1" strings, including a quiet zone of `border` modules (default 4)."""
    return ["".join("1" if cell else "0" for cell in row) for row in matrix(text, ecc, border)]


def ansi(rows):
    """Render rows (strings of "0"/"1" or booleans) as terminal half-block text, two module rows per line.

    Dark modules are drawn as black blocks on a white background, so the code stays scannable on both light and dark
    terminal themes. The quiet zone is whatever the rows already include.
    """
    normalized = [[(c is True or c == "1" or c == 1) for c in row] for row in rows]
    if not normalized:
        return ""
    width = max(len(row) for row in normalized)
    for row in normalized:
        row.extend([False] * (width - len(row)))
    lines = []
    for y in range(0, len(normalized), 2):
        top = normalized[y]
        bottom = normalized[y + 1] if y + 1 < len(normalized) else [False] * width
        chars = []
        for x in range(width):
            t, b = top[x], bottom[x]
            if t and b:
                chars.append("█")
            elif t:
                chars.append("▀")
            elif b:
                chars.append("▄")
            else:
                chars.append(" ")
        lines.append("\x1b[30;47m" + "".join(chars) + "\x1b[0m")
    return "\n".join(lines)


def validate_matrix(rows, size=None):
    """Return True when rows is a square matrix of "0"/"1" rows (optionally of the given side length)."""
    if not isinstance(rows, (list, tuple)) or not rows:
        return False
    if size is None:
        size = len(rows)
    if len(rows) != size:
        return False
    for row in rows:
        if not isinstance(row, (list, tuple, str)) or len(row) != size:
            return False
        if not all(c in ("0", "1", 0, 1) for c in row):
            return False
    return True
