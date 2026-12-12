"""Zero-dependency ISO/IEC 18004 QR Code (ECC Level M, Versions 1-9, Byte mode) SVG generator."""
from typing import List, Optional, Tuple


# GF(256) with primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 (0x11D)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> List[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, c in enumerate(poly):
            nxt[j] ^= c
            nxt[j + 1] ^= _gf_mul(c, root)
        poly = nxt
    return poly


def _rs_encode(data: List[int], ecc_len: int) -> List[int]:
    gen = _rs_generator(ecc_len)
    rem = [0] * ecc_len
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        if factor != 0:
            for i in range(ecc_len):
                rem[i] ^= _gf_mul(gen[i + 1], factor)
    return rem


# Version specs for ECC Level M:
# version -> (size, align_coords, blocks: list of (count, data_cw, ecc_cw))
_VERSION_SPECS = {
    1: (21, [], [(1, 16, 10)]),
    2: (25, [6, 18], [(1, 28, 16)]),
    3: (29, [6, 22], [(1, 44, 26)]),
    4: (33, [6, 26], [(2, 32, 18)]),
    5: (37, [6, 30], [(2, 43, 24)]),
    6: (41, [6, 34], [(4, 27, 16)]),
    7: (45, [6, 22, 38], [(4, 31, 18)]),
    8: (49, [6, 24, 42], [(2, 38, 22), (2, 39, 22)]),
    9: (53, [6, 26, 46], [(3, 36, 22), (2, 37, 22)]),
}


def _bch_format_info(mask: int) -> int:
    # ECC Level M = 00
    data = (0b00 << 3) | mask
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    return ((data << 10) | rem) ^ 0x5412


def _bch_version_info(version: int) -> int:
    rem = version << 12
    for i in range(5, -1, -1):
        if rem & (1 << (i + 12)):
            rem ^= 0x1F25 << i
    return (version << 12) | rem


def _encode_data_bits(payload: bytes, version: int) -> List[int]:
    _, _, block_specs = _VERSION_SPECS[version]
    total_data_cw = sum(cnt * dcw for cnt, dcw, _ in block_specs)
    total_bits = total_data_cw * 8

    bits: List[int] = []

    def append_bits(val: int, length: int) -> None:
        for shift in range(length - 1, -1, -1):
            bits.append((val >> shift) & 1)

    # Byte mode indicator (0100) + 8-bit length (valid for versions 1-9)
    append_bits(0b0100, 4)
    append_bits(len(payload), 8)
    for b in payload:
        append_bits(b, 8)

    # Terminator (up to 4 zero bits)
    term_len = min(4, total_bits - len(bits))
    append_bits(0, term_len)

    # Pad to byte boundary
    while len(bits) % 8 != 0:
        bits.append(0)

    # Convert to bytes
    data_cw = []
    for i in range(0, len(bits), 8):
        byte = 0
        for b in bits[i : i + 8]:
            byte = (byte << 1) | b
        data_cw.append(byte)

    # Pad codewords 0xEC, 0x11 alternating
    pad_bytes = [0xEC, 0x11]
    pad_idx = 0
    while len(data_cw) < total_data_cw:
        data_cw.append(pad_bytes[pad_idx % 2])
        pad_idx += 1

    # Split into blocks and compute RS ECC
    data_blocks: List[List[int]] = []
    ecc_blocks: List[List[int]] = []
    offset = 0
    for cnt, dcw, ecw in block_specs:
        for _ in range(cnt):
            blk = data_cw[offset : offset + dcw]
            offset += dcw
            data_blocks.append(blk)
            ecc_blocks.append(_rs_encode(blk, ecw))

    # Interleave data codewords, then ECC codewords
    interleaved: List[int] = []
    max_data = max(len(b) for b in data_blocks)
    for i in range(max_data):
        for blk in data_blocks:
            if i < len(blk):
                interleaved.append(blk[i])
    max_ecc = max(len(b) for b in ecc_blocks)
    for i in range(max_ecc):
        for blk in ecc_blocks:
            if i < len(blk):
                interleaved.append(blk[i])

    out_bits: List[int] = []
    for byte in interleaved:
        for shift in range(7, -1, -1):
            out_bits.append((byte >> shift) & 1)
    return out_bits


def _build_base_matrix(version: int) -> Tuple[List[List[Optional[bool]]], List[List[bool]]]:
    size, align_coords, _ = _VERSION_SPECS[version]
    grid: List[List[Optional[bool]]] = [[None] * size for _ in range(size)]
    is_func: List[List[bool]] = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, val: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = val
            is_func[r][c] = True

    # Finder patterns + separators
    def draw_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_func(r, c, in_outer and (on_border or in_center))

    draw_finder(0, 0)
    draw_finder(0, size - 7)
    draw_finder(size - 7, 0)

    # Alignment patterns
    for ar in align_coords:
        for ac in align_coords:
            if (ar == 6 and ac == 6) or (ar == 6 and ac == size - 7) or (ar == size - 7 and ac == 6):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = max(abs(dr), abs(dc)) != 1
                    set_func(ar + dr, ac + dc, val)

    # Timing patterns
    for i in range(8, size - 8):
        val = (i % 2) == 0
        if not is_func[6][i]:
            set_func(6, i, val)
        if not is_func[i][6]:
            set_func(i, 6, val)

    # Reserve format info cells (values filled per mask later)
    for i in range(9):
        if i != 6:
            set_func(8, i, False)
            set_func(i, 8, False)
    for i in range(8):
        set_func(8, size - 1 - i, False)
        set_func(size - 1 - i, 8, False)

    # Dark module
    set_func(4 * version + 9, 8, True)

    # Version info for V >= 7
    if version >= 7:
        vinfo = _bch_version_info(version)
        for i in range(18):
            bit = bool((vinfo >> i) & 1)
            a = size - 11 + (i % 3)
            b = i // 3
            set_func(a, b, bit)
            set_func(b, a, bit)

    return grid, is_func


def _apply_format_info(grid: List[List[Optional[bool]]], size: int, mask: int) -> None:
    fmt = _bch_format_info(mask)
    # Bit 14 is placed at (8,0) / (size-1, 8), bit 0 at (0,8) / (8, size-1)
    bits = [bool((fmt >> i) & 1) for i in range(15)]

    # Around top-left finder
    for i in range(6):
        grid[8][i] = bits[14 - i]
    grid[8][7] = bits[8]
    grid[8][8] = bits[7]
    grid[7][8] = bits[6]
    for i in range(6):
        grid[5 - i][8] = bits[5 - i]

    # Bottom-left and top-right
    for i in range(7):
        grid[size - 1 - i][8] = bits[14 - i]
    for i in range(8):
        grid[8][size - 8 + i] = bits[7 - i]


def _mask_bit(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5:
        return ((r * c) % 2 + (r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2 + (r * c) % 3) % 2) == 0
    return (((r + c) % 2 + (r * c) % 3) % 2) == 0


def _penalty(grid: List[List[bool]]) -> int:
    size = len(grid)
    score = 0
    # Rule 1: runs of 5+ same color
    for r in range(size):
        run_len = 1
        for c in range(1, size):
            if grid[r][c] == grid[r][c - 1]:
                run_len += 1
            else:
                if run_len >= 5:
                    score += 3 + (run_len - 5)
                run_len = 1
        if run_len >= 5:
            score += 3 + (run_len - 5)
    for c in range(size):
        run_len = 1
        for r in range(1, size):
            if grid[r][c] == grid[r - 1][c]:
                run_len += 1
            else:
                if run_len >= 5:
                    score += 3 + (run_len - 5)
                run_len = 1
        if run_len >= 5:
            score += 3 + (run_len - 5)
    # Rule 2: 2x2 blocks
    for r in range(size - 1):
        for c in range(size - 1):
            v = grid[r][c]
            if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                score += 3
    # Rule 4: dark/light balance
    dark = sum(1 for row in grid for cell in row if cell)
    pct = (dark * 100) / (size * size)
    score += int(abs(pct - 50) // 5) * 10
    return score


def make_qr_matrix(text: str) -> List[List[bool]]:
    payload = text.encode("utf-8")
    version = None
    for v, (_, _, specs) in _VERSION_SPECS.items():
        cap = sum(cnt * dcw for cnt, dcw, _ in specs)
        # 4-bit mode + 8-bit count = 12 bits => overhead 2 bytes
        if len(payload) + 2 <= cap:
            version = v
            break
    if version is None:
        raise ValueError("URL too long for QR code.")

    size = _VERSION_SPECS[version][0]
    bits = _encode_data_bits(payload, version)
    base_grid, is_func = _build_base_matrix(version)

    # Place data bits in standard zig-zag order
    bit_idx = 0
    upward = True
    c = size - 1
    while c >= 1:
        if c == 6:
            c -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for col in (c, c - 1):
                if not is_func[r][col]:
                    val = bool(bits[bit_idx]) if bit_idx < len(bits) else False
                    bit_idx += 1
                    base_grid[r][col] = val
        upward = not upward
        c -= 2

    best_grid: Optional[List[List[bool]]] = None
    best_score = 10**9
    for mask in range(8):
        cand: List[List[bool]] = [
            [
                bool(base_grid[r][c]) ^ (_mask_bit(mask, r, c) if not is_func[r][c] else False)
                for c in range(size)
            ]
            for r in range(size)
        ]
        _apply_format_info(cand, size, mask)  # type: ignore[arg-type]
        sc = _penalty(cand)
        if sc < best_score:
            best_score = sc
            best_grid = cand

    assert best_grid is not None
    return best_grid


def make_qr_svg(text: str, quiet: int = 4) -> str:
    matrix = make_qr_matrix(text)
    n = len(matrix)
    total = n + quiet * 2
    rects = []
    for r, row in enumerate(matrix):
        for c, dark in enumerate(row):
            if dark:
                rects.append(f'<rect x="{c + quiet}" y="{r + quiet}" width="1" height="1"/>')
    path_rects = "".join(rects)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" '
        f'shape-rendering="crispEdges">'
        f'<rect width="100%" height="100%" fill="#ffffff"/>'
        f'<g fill="#090912">{path_rects}</g>'
        f"</svg>"
    )
