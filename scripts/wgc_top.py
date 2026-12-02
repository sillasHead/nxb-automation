"""Diagnóstico: captura a janela de topo inteira do BlueStacks (moldura incluída) via Windows Graphics Capture."""
import sys, threading
sys.path.insert(0, '.')
import cv2
from windows_capture import WindowsCapture
from nxb.window import find_window
out = []; ev = threading.Event()
w = find_window()
cap = WindowsCapture(cursor_capture=False, draw_border=False, window_hwnd=w.top)
@cap.event
def on_frame_arrived(frame, ctl):
    out.append(frame.convert_to_bgr().frame_buffer.copy()); ctl.stop()
@cap.event
def on_closed(): ev.set()
c = cap.start_free_threaded(); ev.wait(3)
cv2.imwrite(sys.argv[1] if len(sys.argv) > 1 else 'logs/top.png', out[0]); print(out[0].shape)
