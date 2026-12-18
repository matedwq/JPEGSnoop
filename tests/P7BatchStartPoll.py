"""Bounded, single-enumeration polling of the ordinary Batch analysis view.

Only the start poll may observe a temporarily absent/empty view. The strict
completion read, process exit, output, diagnostic and replay gates are unchanged.
"""
import ctypes as C


def poll_batch_start_text(api, frame):
    views = [h for h in api.collect(api.enumchild, frame)
             if api.iswindow(h) and api.visible(h)
             and api.txt(api.klass, h).upper() == 'RICHEDIT50W'
             and api.controlid(h) == 59648]
    assert len(views) <= 1, ('analysis view count', len(views))
    if not views:
        return 'missing', ''
    view = views[0]
    length = api.message(view, 0x000E)
    assert 0 <= length < 4 * 1024 * 1024, ('analysis text length', length)
    if length == 0:
        return 'empty', ''
    buf = C.create_unicode_buffer(length + 2)
    copied = api.message(view, 0x000D, len(buf), C.addressof(buf))
    assert 0 <= copied <= length + 1, ('analysis text copied', copied, length)
    if copied == 0:
        return 'empty', ''
    return 'text', buf.value
