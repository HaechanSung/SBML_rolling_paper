"""의존성 없는 QR 코드 생성기 (byte mode, 오류정정 레벨 M, 버전 1~10).

URL 정도 길이(최대 213바이트)면 충분합니다. pip 설치 없이 표준 라이브러리만 사용.
"""

import struct
import zlib

# ---------------------------------------------------------------- 테이블
# version -> (블록당 EC 코드워드, [(블록 수, 블록당 데이터 코드워드), ...])
EC_TABLE_M = {
    1: (10, [(1, 16)]),
    2: (16, [(1, 28)]),
    3: (26, [(1, 44)]),
    4: (18, [(2, 32)]),
    5: (24, [(2, 43)]),
    6: (16, [(4, 27)]),
    7: (18, [(4, 31)]),
    8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}

ALIGN_POS = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30],
    6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}

FORMAT_EC_BITS = 0b00  # 레벨 M

# ---------------------------------------------------------------- GF(256)
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_generator(n):
    g = [1]
    for i in range(n):
        new = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            new[j] ^= c
            new[j + 1] ^= _gf_mul(c, _EXP[i])
        g = new
    return g


def _rs_encode(data, n):
    gen = _rs_generator(n)
    res = list(data) + [0] * n
    for i in range(len(data)):
        c = res[i]
        if c:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], c)
    return res[len(data):]


# ---------------------------------------------------------------- 인코딩
def _cc_bits(version):
    return 8 if version < 10 else 16


def _pick_version(nbytes):
    for v in range(1, 11):
        ecw, groups = EC_TABLE_M[v]
        total_data = sum(cnt * sz for cnt, sz in groups)
        capacity = (total_data * 8 - 4 - _cc_bits(v)) // 8
        if nbytes <= capacity:
            return v
    raise ValueError("데이터가 너무 깁니다 (버전 10/레벨 M 한계 213바이트 초과)")


def _encode_data(payload, version):
    ecw, groups = EC_TABLE_M[version]
    total_data = sum(cnt * sz for cnt, sz in groups)

    bits = []

    def put(value, length):
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    put(0b0100, 4)                      # byte 모드
    put(len(payload), _cc_bits(version))
    for b in payload:
        put(b, 8)

    # 종료자 + 바이트 정렬
    put(0, min(4, total_data * 8 - len(bits)))
    while len(bits) % 8:
        bits.append(0)

    codewords = [int("".join(str(b) for b in bits[i:i + 8]), 2) for i in range(0, len(bits), 8)]
    pad = [0xEC, 0x11]
    while len(codewords) < total_data:
        codewords.append(pad[(len(codewords) - len(bits) // 8) % 2])

    # 블록 분할 → EC 계산
    blocks, ecblocks = [], []
    pos = 0
    for cnt, sz in groups:
        for _ in range(cnt):
            blk = codewords[pos:pos + sz]
            pos += sz
            blocks.append(blk)
            ecblocks.append(_rs_encode(blk, ecw))

    # 인터리빙
    out = []
    for i in range(max(len(b) for b in blocks)):
        for b in blocks:
            if i < len(b):
                out.append(b[i])
    for i in range(ecw):
        for b in ecblocks:
            out.append(b[i])

    final = []
    for c in out:
        for i in range(7, -1, -1):
            final.append((c >> i) & 1)
    return final


# ---------------------------------------------------------------- 매트릭스
def _size(version):
    return version * 4 + 17


def _new_matrix(version):
    n = _size(version)
    mat = [[0] * n for _ in range(n)]
    fixed = [[False] * n for _ in range(n)]

    def place_finder(r, c):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                rr, cc = r + dr, c + dc
                if not (0 <= rr < n and 0 <= cc < n):
                    continue
                inner = 2 <= dr <= 4 and 2 <= dc <= 4
                ring = dr in (0, 6) or dc in (0, 6)
                mat[rr][cc] = 1 if (inner or (ring and 0 <= dr <= 6 and 0 <= dc <= 6)) else 0
                fixed[rr][cc] = True

    place_finder(0, 0)
    place_finder(0, n - 7)
    place_finder(n - 7, 0)

    # 타이밍 패턴
    for i in range(8, n - 8):
        bit = 1 if i % 2 == 0 else 0
        mat[6][i] = bit
        fixed[6][i] = True
        mat[i][6] = bit
        fixed[i][6] = True

    # 정렬 패턴
    pos = ALIGN_POS[version]
    for r in pos:
        for c in pos:
            if (r < 9 and c < 9) or (r < 9 and c > n - 10) or (r > n - 10 and c < 9):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    mat[r + dr][c + dc] = 1 if (max(abs(dr), abs(dc)) != 1) else 0
                    fixed[r + dr][c + dc] = True

    # 다크 모듈
    mat[n - 8][8] = 1
    fixed[n - 8][8] = True

    # 포맷 정보 영역 예약
    for i in range(9):
        if not fixed[8][i]:
            fixed[8][i] = True
        if not fixed[i][8]:
            fixed[i][8] = True
    for i in range(8):
        fixed[8][n - 1 - i] = True
        fixed[n - 1 - i][8] = True

    # 버전 정보 영역 예약 (v7 이상)
    if version >= 7:
        for i in range(6):
            for j in range(3):
                fixed[n - 11 + j][i] = True
                fixed[i][n - 11 + j] = True

    return mat, fixed


def _place_data(mat, fixed, bits):
    n = len(mat)
    idx = 0
    col = n - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n - 1, -1, -1) if upward else range(n)
        for r in rows:
            for c in (col, col - 1):
                if fixed[r][c]:
                    continue
                mat[r][c] = bits[idx] if idx < len(bits) else 0
                idx += 1
        upward = not upward
        col -= 2


_MASKS = [
    lambda i, j: (i + j) % 2 == 0,
    lambda i, j: i % 2 == 0,
    lambda i, j: j % 3 == 0,
    lambda i, j: (i + j) % 3 == 0,
    lambda i, j: (i // 2 + j // 3) % 2 == 0,
    lambda i, j: (i * j) % 2 + (i * j) % 3 == 0,
    lambda i, j: ((i * j) % 2 + (i * j) % 3) % 2 == 0,
    lambda i, j: ((i + j) % 2 + (i * j) % 3) % 2 == 0,
]


def _apply_mask(mat, fixed, k):
    n = len(mat)
    out = [row[:] for row in mat]
    f = _MASKS[k]
    for i in range(n):
        for j in range(n):
            if not fixed[i][j] and f(i, j):
                out[i][j] ^= 1
    return out


def _bch_format(data):
    v = data << 10
    g = 0b10100110111
    for i in range(4, -1, -1):
        if v & (1 << (i + 10)):
            v ^= g << i
    return ((data << 10) | v) ^ 0b101010000010010


def _bch_version(version):
    v = version << 12
    g = 0b1111100100101
    for i in range(5, -1, -1):
        if v & (1 << (i + 12)):
            v ^= g << i
    return (version << 12) | v


def _place_format(mat, mask):
    n = len(mat)
    bits = _bch_format((FORMAT_EC_BITS << 3) | mask)
    for i in range(15):
        b = (bits >> i) & 1
        if i < 6:
            mat[i][8] = b
        elif i == 6:
            mat[7][8] = b
        elif i == 7:
            mat[8][8] = b
        elif i == 8:
            mat[8][7] = b
        else:
            mat[8][14 - i] = b
    for i in range(15):
        b = (bits >> i) & 1
        if i < 8:
            mat[8][n - 1 - i] = b
        else:
            mat[n - 15 + i][8] = b
    mat[n - 8][8] = 1


def _place_version(mat, version):
    if version < 7:
        return
    n = len(mat)
    bits = _bch_version(version)
    for i in range(18):
        b = (bits >> i) & 1
        r, c = i // 3, i % 3
        mat[n - 11 + c][r] = b
        mat[r][n - 11 + c] = b


def _penalty(mat):
    n = len(mat)
    score = 0
    # 규칙 1: 같은 색 연속
    for line in list(mat) + [list(col) for col in zip(*mat)]:
        run, prev = 1, line[0]
        for v in line[1:]:
            if v == prev:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run, prev = 1, v
        if run >= 5:
            score += 3 + (run - 5)
    # 규칙 2: 2x2 블록
    for i in range(n - 1):
        for j in range(n - 1):
            if mat[i][j] == mat[i][j + 1] == mat[i + 1][j] == mat[i + 1][j + 1]:
                score += 3
    # 규칙 3: 1:1:3:1:1 패턴
    pat1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    pat2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
    for line in list(mat) + [list(col) for col in zip(*mat)]:
        for i in range(n - 10):
            seg = line[i:i + 11]
            if seg == pat1 or seg == pat2:
                score += 40
    # 규칙 4: 흑백 비율
    dark = sum(sum(row) for row in mat)
    pct = dark * 100 // (n * n)
    score += 10 * (min(abs(pct - 50) // 5, 10))
    return score


def encode(text):
    """문자열 -> QR 모듈 매트릭스(0/1 2차원 리스트)."""
    payload = text.encode("utf-8")
    version = _pick_version(len(payload))
    bits = _encode_data(payload, version)
    base, fixed = _new_matrix(version)
    _place_data(base, fixed, bits)

    best, best_score = None, None
    for k in range(8):
        cand = _apply_mask(base, fixed, k)
        _place_format(cand, k)
        _place_version(cand, version)
        s = _penalty(cand)
        if best_score is None or s < best_score:
            best, best_score = cand, s
    return best


# ---------------------------------------------------------------- 출력
def to_svg(matrix, scale=8, border=4, fg="#111111", bg="#ffffff"):
    n = len(matrix)
    size = (n + border * 2) * scale
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {n + border * 2} {n + border * 2}" shape-rendering="crispEdges">',
        f'<rect width="100%" height="100%" fill="{bg}"/>',
        f'<path fill="{fg}" d="',
    ]
    d = []
    for r in range(n):
        for c in range(n):
            if matrix[r][c]:
                d.append(f"M{c + border} {r + border}h1v1h-1z")
    parts.append("".join(d))
    parts.append('"/></svg>')
    return "".join(parts)


def to_png(matrix, path, scale=8, border=4):
    n = len(matrix)
    side = (n + border * 2) * scale
    row_bytes = bytearray()
    raw = bytearray()
    for r in range(-border, n + border):
        row_bytes.clear()
        for c in range(-border, n + border):
            dark = 0 <= r < n and 0 <= c < n and matrix[r][c]
            row_bytes.extend(b"\x00" * scale if dark else b"\xff" * scale)
        for _ in range(scale):
            raw.append(0)
            raw.extend(row_bytes)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


if __name__ == "__main__":
    import sys
    m = encode(sys.argv[1] if len(sys.argv) > 1 else "https://example.com")
    for row in m:
        print("".join("██" if v else "  " for v in row))
