"""Independent actions and semantic checks for the remaining resource dialogs."""
POSITIVE = 'Enter a positive integer.'
WORKER_RANGE = 'Enter an integer between 1 and 128.'
INPUT, LOGS, OUTPUT = '<input-directory>', '<log-directory>', '<extraction-directory>'
CHILD, ALIAS = '<input-child>', '<input-alias>'
FORMATS_ALL = 'JPG,PNG,APNG,BMP,HEIC,HEIF,AVIF,WEBP,TIFF,GIF,JP2,J2K,JXL,PSD,PSB,NEF,DNG,CR2,CR3,ARW,RAF,ORF,RW2,PEF,SRW,H264,H265,AV1,VP9,VP8,MPEG2,MPEG4,VC1,MJPEG,OTHER_VIDEO'
ALIASES = 'jpeg,TIF,x264,X265,av01,VP90,NEF,PSD'
CANONICAL_ALIASES = 'JPG,TIFF,PSD,NEF,H264,H265,AV1,VP9'


def cases():
    rows = []
    def add(name, dialog, actions=(), *, seeded=False, close='ok', model=None, loads=None):
        rows.append({'name': name, 'dialog': dialog, 'actions': list(actions), 'seeded': seeded,
                     'close': close, 'model': model, 'loads': loads if loads is not None else (
                         [0xfffffff8 if seeded else 0] if dialog == 'overlay' else [])})
    def text(cid, value): return {'kind': 'text', 'id': cid, 'value': value}
    def click(cid): return {'kind': 'click', 'id': cid}
    def validate(error, focus=None, cid=1): return {'kind': 'validate', 'id': cid, 'error': error, 'focus': focus}
    def combo(cid, value): return {'kind': 'combo', 'id': cid, 'value': value}
    def nested(cid, title, actions=(), close='ok'):
        return {'kind': 'nested', 'id': cid, 'title': title, 'actions': list(actions), 'close': close}
    def browse(cid, prompt, accept): return {'kind': 'browse', 'id': cid, 'prompt': prompt, 'accept': accept}

    for seeded in (False, True):
        add('submit-cancel-' + str(int(seeded)), 'database-submit', [text(1036, 'edited Ж')], seeded=seeded, close='cancel')
    add('submit-original', 'database-submit', model={'source': 0, 'quality': 'Q90', 'notes': 'fixture'})
    add('submit-edited', 'database-submit', [click(1032), text(1033, 'Editor new 图像'), text(1025, '75'), text(1036, 'notes Ω')],
        model={'source': 1, 'user_software': 'Editor new 图像', 'quality': '75', 'notes': 'notes Ω'})
    add('submit-unknown', 'database-submit', [click(1035)], model={'source': 2})
    add('submit-missing-software-partial', 'database-submit', [text(1025, '17'),
        validate('You indicated that this file is processed. Please enter software name.')], seeded=True, close='cancel',
        model={'source': 1, 'quality': '17', 'user_software': ''})
    add('submit-space-software', 'database-submit', [text(1033, ' ')], seeded=True, model={'source': 1, 'user_software': ' '})

    add('terms-exit', 'terms', close='cancel', model={'agreed': False})
    add('terms-agree', 'terms', [click(1005)], model={'agreed': True})
    add('terms-error-exit', 'terms', [validate('You need to agree to the terms or else click EXIT')], close='cancel', model={'agreed': False})
    add('terms-seeded-toggle-exit', 'terms', [click(1005)], seeded=True, close='cancel', model={'agreed': True})
    add('terms-seeded-toggle-error-exit', 'terms', [click(1005), validate('You need to agree to the terms or else click EXIT')],
        seeded=True, close='cancel', model={'agreed': False})
    add('note-default', 'note', model={'coach_off': True})
    add('note-enable', 'note', [click(1013)], model={'coach_off': False})
    add('note-seeded', 'note', seeded=True, model={'coach_off': False})
    add('note-cancel-edited', 'note', [click(1013)], close='cancel', model={'coach_off': True})

    for seeded in (False, True):
        add('overlay-initial-' + str(int(seeded)), 'overlay', seeded=seeded,
            model={'offset': 0xfffffff8 if seeded else 0, 'length': 4 if seeded else 0, 'apply': False})
        add('overlay-edits-cancel-' + str(int(seeded)), 'overlay',
            [text(1018, '0x20'), text(1019, 'FF 00'), text(1023, '2'), click(1024)], seeded=seeded, close='cancel')
    add('overlay-load-cancel', 'overlay', [text(1018, '0x20'), text(1019, 'A5'), text(1023, '1'), click(1021)],
        close='cancel', loads=[0, 32], model={'offset': 32, 'length': 1, 'replacement_hex': 'A5'})
    add('overlay-apply', 'overlay', [text(1018, 'ffffffff'), text(1019, '01 02'), text(1023, '2'), click(1024)],
        close='apply', model={'offset': 0xffffffff, 'length': 2, 'apply': True, 'enabled': True})
    for name, value, expected in [('empty', '', 0), ('invalid', 'xyz', 0), ('prefix', '0x20garbage', 32),
                                   ('overflow', '100000000', 0xffffffff), ('negative', '-1', 0xffffffff)]:
        add('overlay-hex-' + name, 'overlay', [text(1018, value)], model={'offset': expected})
    add('overlay-invalid-load-partial', 'overlay', [text(1018, '10'), text(1019, '7F'), text(1023, 'invalid'),
        validate(POSITIVE, cid=1021)], close='cancel', loads=[0, 16], model={'offset': 16, 'length': 0, 'replacement_hex': '7F'})

    add('batch-default-cancel', 'batch', close='cancel', model={'workers': 1, 'minimum_value': 2048, 'maximum_value': 200, 'formats': '*'})
    add('batch-missing-directories', 'batch', [validate('Select input, log and extraction directories.')], close='cancel')
    add('batch-seeded-ok', 'batch', seeded=True,
        model={'source_directory': INPUT, 'log_directory': LOGS, 'extraction_directory': OUTPUT, 'workers': 128, 'formats': 'JPG,PNG'})
    for value in ('0', '129', '4294967295'):
        add('batch-workers-' + value, 'batch', [text(1132, value), validate(WORKER_RANGE, 1132)], seeded=True,
            close='cancel', model={'workers': int(value)})
    add('batch-workers-empty', 'batch', [text(1132, ''), validate(POSITIVE, 1132)], seeded=True, close='cancel', model={'workers': 128})
    add('batch-minimum-invalid', 'batch', [text(1132, '2'), text(1142, 'invalid'), validate(POSITIVE, 1142)],
        seeded=True, close='cancel', model={'workers': 2, 'minimum_value': 1})
    add('batch-maximum-invalid', 'batch', [text(1142, '17'), text(1141, ''), validate(POSITIVE, 1141)],
        seeded=True, close='cancel', model={'minimum_value': 17, 'maximum_value': 200})
    add('batch-invalid-unit', 'batch', [combo(1143, -1), validate('Select a valid export size unit for both limits.')],
        seeded=True, close='cancel', model={'minimum_unit': -1})
    add('batch-range-order', 'batch', [text(1142, '201'), combo(1143, 2), validate('Minimum extracted file size cannot exceed the maximum.')],
        seeded=True, close='cancel', model={'minimum_value': 201, 'minimum_unit': 2})
    add('batch-unlimited', 'batch', [text(1142, '4294967295'), combo(1143, 3), text(1141, '0')], seeded=True,
        model={'minimum_value': 0xffffffff, 'maximum_value': 0, 'minimum_unit': 3})
    overlap = 'Input and extraction directories must not overlap (including junctions and symbolic links). Choose an independent output folder.'
    for name, path in [('same', INPUT), ('child', CHILD), ('alias', ALIAS)]:
        add('batch-overlap-' + name, 'batch', [text(1130, path), validate(overlap)], seeded=True, close='cancel')
    add('batch-repair-enable', 'batch', [click(1140), text(1129, '')], seeded=True, model={'repair_existing': True, 'log_directory': ''})
    add('batch-repair-disable', 'batch', [click(1140), click(1140)], seeded=True, model={'repair_existing': False})
    add('batch-repair-missing', 'batch', [click(1140), validate('JPEG Repair requires an input JPG folder and an extraction destination.')],
        close='cancel', model={'repair_existing': True})
    add('batch-repair-ignores-range', 'batch', [click(1140)], seeded=True, model={'repair_existing': True})
    add('batch-formats-cancel', 'batch', [nested(1134, 'Recovery Formats', [click(1137)], 'cancel')], seeded=True, model={'formats': 'JPG,PNG'})
    add('batch-formats-accept', 'batch', [nested(1134, 'Recovery Formats', [click(1137)])], seeded=True, model={'formats': FORMATS_ALL})
    add('batch-video-cancel', 'batch', [nested(1156, 'Video Export Range', [text(1157, '17')], 'cancel')], seeded=True, model={'video_minimum_value': 2048})
    add('batch-video-accept', 'batch', [nested(1156, 'Video Export Range', [text(1157, '17'), combo(1159, 1), text(1158, '0')])],
        seeded=True, model={'video_minimum_value': 17, 'video_minimum_unit': 1, 'video_maximum_value': 0})
    for cid, prompt in [(1126, 'Select input image folder'), (1127, 'Select output log folder'), (1131, 'Select extracted image destination')]:
        for accepted in (False, True):
            add('batch-browse-' + str(cid) + '-' + str(int(accepted)), 'batch', [browse(cid, prompt, accepted)], seeded=True)

    add('formats-all', 'formats', model={'selection': '*'})
    add('formats-aliases', 'formats', seeded=True, model={'selection': CANONICAL_ALIASES})
    add('formats-aliases-cancel', 'formats', [click(1137)], seeded=True, close='cancel', model={'selection': ALIASES})
    add('formats-explicit-all', 'formats', [click(1136), click(1137)], model={'selection': FORMATS_ALL})
    add('formats-clear-error', 'formats', [click(1138), validate('Select at least one format or choose All formats.')],
        seeded=True, close='cancel', model={'selection': ALIASES})
    for cid in range(1150, 1156): add('formats-group-' + str(cid), 'formats', [click(cid)], seeded=True)
    add('formats-check-click', 'formats', [{'kind': 'list-mouse', 'id': 1135, 'row': 1, 'checkbox': True}], seeded=True)
    add('formats-text-click', 'formats', [{'kind': 'list-mouse', 'id': 1135, 'row': 1, 'checkbox': False}],
        seeded=True, model={'selection': CANONICAL_ALIASES})
    add('formats-space', 'formats', [{'kind': 'list-key', 'id': 1135, 'row': 1, 'key': 32}], seeded=True)
    add('formats-accessible-action', 'formats', [{'kind': 'accessible-action', 'id': 1135, 'row': 1}], seeded=True,
        model={'selection': 'JPG,PNG,TIFF,PSD,NEF,H264,H265,AV1,VP9'})
    add('formats-accessible-action-twice', 'formats', [{'kind': 'accessible-action', 'id': 1135, 'row': 1}]*2,
        seeded=True, model={'selection': CANONICAL_ALIASES})
    return rows


CASES = cases()
