"""Small ctypes wrapper around the Win32 calls the harness needs.

Only messages the system marshals across processes are used (WM_GETTEXT,
WM_SETTEXT, BM_CLICK, CB_*), so ARC and the emulator are driven through their
own windows and are never modified or injected into.
"""
import ctypes
import time
from ctypes import wintypes as wt

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_ENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

WM_CLOSE = 0x0010
WM_GETTEXT = 0x000D
WM_GETTEXTLENGTH = 0x000E
WM_SETTEXT = 0x000C
WM_COMMAND = 0x0111
BM_CLICK = 0x00F5
CB_GETCURSEL = 0x0147
CB_SETCURSEL = 0x014E
CB_GETLBTEXT = 0x0148
CB_FINDSTRINGEXACT = 0x0158
CBN_SELCHANGE = 0x0001
SMTO_ABORTIFHUNG = 0x0002

_user32.EnumWindows.argtypes = [_ENUMPROC, wt.LPARAM]
_user32.EnumWindows.restype = wt.BOOL
_user32.EnumChildWindows.argtypes = [wt.HWND, _ENUMPROC, wt.LPARAM]
_user32.EnumChildWindows.restype = wt.BOOL
_user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
_user32.GetWindowThreadProcessId.restype = wt.DWORD
_user32.GetWindowTextLengthW.argtypes = [wt.HWND]
_user32.GetWindowTextLengthW.restype = ctypes.c_int
_user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
_user32.GetWindowTextW.restype = ctypes.c_int
_user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
_user32.GetClassNameW.restype = ctypes.c_int
_user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
_user32.GetWindowRect.restype = wt.BOOL
_user32.IsWindowVisible.argtypes = [wt.HWND]
_user32.IsWindowVisible.restype = wt.BOOL
_user32.IsWindowEnabled.argtypes = [wt.HWND]
_user32.IsWindowEnabled.restype = wt.BOOL
_user32.IsHungAppWindow.argtypes = [wt.HWND]
_user32.IsHungAppWindow.restype = wt.BOOL
_user32.GetDlgCtrlID.argtypes = [wt.HWND]
_user32.GetDlgCtrlID.restype = ctypes.c_int
_user32.GetParent.argtypes = [wt.HWND]
_user32.GetParent.restype = wt.HWND
_user32.SendMessageTimeoutW.argtypes = [
    wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT,
    ctypes.POINTER(ctypes.c_size_t),
]
_user32.SendMessageTimeoutW.restype = ctypes.c_size_t


def windows_of_pid(pid):
    """Top-level window handles belonging to a process."""
    found = []

    def _cb(hwnd, _lparam):
        owner = wt.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            found.append(hwnd)
        return True

    _user32.EnumWindows(_ENUMPROC(_cb), 0)
    return found


def children(hwnd):
    """All descendant window handles, in enumeration order."""
    found = []

    def _cb(child, _lparam):
        found.append(child)
        return True

    _user32.EnumChildWindows(hwnd, _ENUMPROC(_cb), 0)
    return found


def visible(hwnd):
    return bool(_user32.IsWindowVisible(hwnd))


def enabled(hwnd):
    return bool(_user32.IsWindowEnabled(hwnd))


def hung(hwnd):
    """True if Windows considers the window's thread not responding."""
    return bool(_user32.IsHungAppWindow(hwnd))


def text(hwnd):
    length = _user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 2)
    _user32.GetWindowTextW(hwnd, buf, length + 2)
    return buf.value


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def rect(hwnd):
    r = wt.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return (r.left, r.top, r.right, r.bottom)


def send(hwnd, msg, wparam=0, lparam=0, timeout_ms=3000):
    """SendMessage with a timeout. Returns None if the window did not answer."""
    result = ctypes.c_size_t()
    ok = _user32.SendMessageTimeoutW(
        hwnd, msg, wparam, lparam, SMTO_ABORTIFHUNG, timeout_ms, ctypes.byref(result)
    )
    return result.value if ok else None


def _send_buffer(hwnd, msg, wparam, buf, timeout_ms):
    result = ctypes.c_size_t()
    ok = _user32.SendMessageTimeoutW(
        hwnd, msg, wparam, ctypes.addressof(buf), SMTO_ABORTIFHUNG,
        timeout_ms, ctypes.byref(result),
    )
    return result.value if ok else None


def control_text(hwnd, timeout_ms=2000, max_chars=4_000_000):
    """Text of a control via WM_GETTEXT (works for large edit controls)."""
    length = send(hwnd, WM_GETTEXTLENGTH, timeout_ms=timeout_ms)
    if length is None:
        return None
    size = min(int(length) + 2, max_chars)
    buf = ctypes.create_unicode_buffer(size)
    if _send_buffer(hwnd, WM_GETTEXT, size, buf, timeout_ms) is None:
        return None
    return buf.value


def set_control_text(hwnd, value, timeout_ms=2000):
    buf = ctypes.create_unicode_buffer(value)
    return _send_buffer(hwnd, WM_SETTEXT, 0, buf, timeout_ms)


def click(hwnd, timeout_ms=3000):
    """BM_CLICK on a button or check box."""
    return send(hwnd, BM_CLICK, timeout_ms=timeout_ms)


def click_client(hwnd, x, y, timeout_ms=2000):
    """Left-click at client coordinates using mouse messages.

    Used for controls that have no BM_CLICK behaviour, such as the emulator's
    owner-drawn EZ-B / Video tabs. WM_LBUTTONDOWN/UP carry only coordinates, no
    pointer, so the target process reads no memory that belongs to us.
    """
    lparam = ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)
    for msg, wparam in ((0x0200, 0), (0x0201, 1), (0x0202, 0)):
        if send(hwnd, msg, wparam, lparam, timeout_ms=timeout_ms) is None:
            return False
        time.sleep(0.05)
    return True


def post_close(hwnd):
    _user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    return bool(_user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))


def combo_select(hwnd, item_text, timeout_ms=2000):
    """Select an item in a combo box and notify the owner of the change.

    CB_SETCURSEL alone does not raise a change event in WinForms, so the
    CBN_SELCHANGE notification is sent to the parent as well. Returns the
    selected index, or -1 if the item was not found.
    """
    buf = ctypes.create_unicode_buffer(item_text)
    index = _send_buffer(hwnd, CB_FINDSTRINGEXACT, 0, buf, timeout_ms)
    if index is None or index < 0:
        return -1
    send(hwnd, CB_SETCURSEL, index, timeout_ms=timeout_ms)
    parent = _user32.GetParent(hwnd)
    ctrl_id = _user32.GetDlgCtrlID(hwnd)
    wparam = (ctrl_id & 0xFFFF) | (CBN_SELCHANGE << 16)
    send(parent, WM_COMMAND, wparam, hwnd, timeout_ms=timeout_ms)
    return index


def combo_selected_text(hwnd, timeout_ms=2000):
    index = send(hwnd, CB_GETCURSEL, timeout_ms=timeout_ms)
    if index is None or index < 0:
        return None
    buf = ctypes.create_unicode_buffer(256)
    if _send_buffer(hwnd, CB_GETLBTEXT, index, buf, timeout_ms) is None:
        return None
    return buf.value


def wait_for(predicate, timeout_s, poll_s=0.25, description="condition"):
    """Poll until predicate() is truthy. Returns its value or None."""
    deadline = time.monotonic() + timeout_s
    while True:
        value = predicate()
        if value:
            return value
        if time.monotonic() >= deadline:
            return None
        time.sleep(poll_s)


def describe(hwnd):
    r = rect(hwnd) or (0, 0, 0, 0)
    return "hwnd=%d class=%s text=%r rect=%s" % (
        hwnd, class_name(hwnd), text(hwnd)[:60], r
    )
