"""Owner-authorized exact Windows Shell icon disposition for P7 only.

This is not pixel equality, a crop, a tolerance, or a product renderer change.
Only the complete previously observed folder (18 pixels) or folder and
two JPEG glyphs (32 pixels) representations may differ in verified system
file dialogs on x64 / 96 DPI. Every other byte must match. Full raw captures
and exact control contracts remain mandatory.
"""
import hashlib
import struct

POLICY = 'OWNER_ACCEPTED_LITERAL_SHELL_ICON_VARIANTS_V2_2026_12_18'
PRIMARY_MODES = ('shell-control-a', 'shell-control-b', 'document', 'batch-complete',
    'batch-stop', 'edit-new', 'edit-open', 'edit-close', 'edit-save-as', 'file-drop',
    'failed-open', 'edit-modeless-owner', 'batch-drop-complete', 'batch-drop-stop')
PREPARATION_MODES = PRIMARY_MODES[2:]
PREPARATION = ('open-2-initial',)
HEADER = b'P7DSK001' + struct.pack('<III', 1024, 768, 0x10000003)
SIZE = len(HEADER) + 1024 * 768 * 3
# Retained runs 50116944713, 50233948871 (inverted), 50239541969.
# Coordinates and both literal RGB triples, from the last native log.
VARIANTS = (
    (206, 141, (244, 177, 7), (245, 178, 7)),
    (207, 141, (243, 177, 8), (244, 178, 8)),
    (202, 142, (246, 189, 35), (247, 189, 35)),
    (206, 142, (243, 177, 9), (244, 178, 9)),
    (208, 142, (242, 176, 12), (243, 177, 12)),
    (209, 142, (243, 186, 42), (243, 186, 43)),
    (202, 143, (244, 178, 7), (245, 179, 7)),
    (205, 143, (242, 177, 10), (243, 178, 10)),
    (208, 143, (240, 175, 14), (241, 176, 14)),
    (216, 143, (237, 182, 51), (237, 182, 52)),
    (204, 144, (242, 176, 11), (243, 177, 11)),
    (217, 144, (253, 217, 116), (254, 217, 117)),
    (202, 152, (253, 218, 118), (254, 218, 119)),
    (203, 153, (236, 181, 56), (236, 181, 57)),
    (210, 153, (227, 166, 37), (228, 167, 37)),
    (213, 153, (225, 164, 41), (226, 165, 41)),
    (214, 153, (224, 164, 42), (225, 165, 42)),
    (216, 153, (227, 169, 57), (227, 170, 58)),
    (236, 243, (138, 135, 133), (138, 136, 134)),
    (244, 243, (138, 135, 133), (138, 136, 134)),
    (245, 244, (138, 136, 132), (138, 136, 133)),
    (246, 245, (138, 136, 132), (138, 136, 133)),
    (247, 246, (128, 128, 125), (129, 128, 125)),
    (236, 258, (138, 135, 133), (138, 136, 133)),
    (247, 258, (138, 135, 133), (138, 136, 133)),
    (236, 271, (138, 135, 133), (138, 136, 134)),
    (244, 271, (138, 135, 133), (138, 136, 134)),
    (245, 272, (138, 136, 132), (138, 136, 133)),
    (246, 273, (138, 136, 132), (138, 136, 133)),
    (247, 274, (128, 128, 125), (129, 128, 125)),
    (236, 286, (138, 135, 133), (138, 136, 133)),
    (247, 286, (138, 135, 133), (138, 136, 133)),
)


def identity(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def allowed_scope(scope, mode, state):
    if scope == 'primary':
        return (mode in PRIMARY_MODES and type(state) is str and bool(state)
                and state.endswith(('-initial', '-filename')))
    return scope == 'preparation' and mode in PREPARATION_MODES and state in PREPARATION


def match(arch, dpi, scope, mode, state, a, b, controls_equal, shell_dialog=False):
    if (arch != 'x64' or dpi != 96 or controls_equal is not True
            or shell_dialog is not True or not allowed_scope(scope, mode, state)):
        return None
    if (type(a) is not bytes or type(b) is not bytes or a == b
            or len(a) != SIZE or len(b) != SIZE or a[:20] != HEADER or b[:20] != HEADER):
        return None
    # The folder-only template is exactly the first 18 tuples, observed in
    # six real Document dialog captures in run 50243525530. It is not an
    # arbitrary subset of the 32-pixel template or a per-channel tolerance.
    for template in (VARIANTS[:18], VARIANTS):
        channels = sum(x != y for _, _, left, right in template for x, y in zip(left, right))
        for direction in (0, 1):
            changed = bytearray(a)
            for x, y, low, high in template:
                left, right = (low, high) if direction == 0 else (high, low)
                offset = 20 + (y * 1024 + x) * 3
                if a[offset:offset+3] != bytes(left) or b[offset:offset+3] != bytes(right):
                    break
                changed[offset:offset+3] = bytes(right)
            else:
                # Every other RGB byte and the complete header must be equal.
                if changed == b:
                    return {'policy': POLICY, 'arch': arch, 'dpi': dpi, 'scope': scope,
                            'mode': mode, 'state': state, 'direction': direction,
                            'changed_pixels': len(template), 'changed_channels': channels, 'max_channel_delta': 1,
                            'complete_RGB_equal': False, 'complete_controls_equal': True,
                            'system_shell_dialog': True,
                            'original': identity(a), 'native': identity(b)}
    return None


def verify_records(rows, arch, scope):
    assert type(rows) is list and scope in ('primary', 'preparation')
    assert len(rows) <= ((268 if scope == 'primary' else 12) if arch == 'x64' else 0)
    assert len({(r['mode'], r['state']) for r in rows}) == len(rows)
    for row in rows:
        assert set(row) == {'policy', 'arch', 'dpi', 'scope', 'mode', 'state', 'direction',
                            'changed_pixels', 'changed_channels', 'max_channel_delta',
                            'complete_RGB_equal', 'complete_controls_equal', 'system_shell_dialog', 'original', 'native'}
        assert row['policy'] == POLICY and row['arch'] == arch == 'x64' and row['dpi'] == 96
        assert row['scope'] == scope and allowed_scope(scope, row['mode'], row['state'])
        assert type(row['direction']) is int and row['direction'] in (0, 1)
        assert (row['changed_pixels'], row['changed_channels'], row['max_channel_delta']) in ((18, 32, 1), (32, 50, 1))
        assert row['complete_RGB_equal'] is False and row['complete_controls_equal'] is True
        assert row['system_shell_dialog'] is True and row['original'] != row['native']
        for key in ('original', 'native'):
            entry = row[key]
            assert set(entry) == {'bytes', 'sha256'} and entry['bytes'] == SIZE
            assert len(entry['sha256']) == 64 and all(c in '0123456789abcdef' for c in entry['sha256'])
    return len(rows)
