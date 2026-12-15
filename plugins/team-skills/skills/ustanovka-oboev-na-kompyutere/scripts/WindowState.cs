using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

namespace TeamWallpaper
{
    // Описываем видимые окна без их заголовков и содержимого.
    public sealed class WindowState
    {
        public string Key;
        public bool Minimized;

        [StructLayout(LayoutKind.Sequential)]
        private struct Rect { public int Left, Top, Right, Bottom; }
        private delegate bool Callback(IntPtr window, IntPtr param);

        [DllImport("user32.dll")] private static extern bool EnumWindows(Callback callback, IntPtr param);
        [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr hwnd);
        [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr hwnd);
        [DllImport("user32.dll")] private static extern bool IsZoomed(IntPtr hwnd);
        [DllImport("user32.dll")] private static extern bool GetWindowRect(IntPtr hwnd, out Rect rect);
        [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassName(IntPtr hwnd, StringBuilder name, int length);
        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out int value, int size);

        public static WindowState[] Read()
        {
            var states = new List<WindowState>();
            string stage = "EnumWindows";
            bool ok = EnumWindows(delegate(IntPtr window, IntPtr param)
            {
                if (!IsWindowVisible(window)) return true;
                var kind = new StringBuilder(256);
                stage = "GetClassName";
                if (GetClassName(window, kind, kind.Capacity) == 0) return false;
                switch (kind.ToString())
                {
                    case "Progman": case "WorkerW":
                    case "Shell_TrayWnd": case "Shell_SecondaryTrayWnd": return true;
                }
                int cloaked;
                int status = DwmGetWindowAttribute(window, 14, out cloaked, sizeof(int));
                if (status != 0) {
                    stage = "DwmGetWindowAttribute " + status.ToString("X8");
                    return false;
                }
                if (cloaked != 0) return true;
                uint pid;
                Rect rect;
                stage = "GetWindowThreadProcessId / GetWindowRect";
                if (GetWindowThreadProcessId(window, out pid) == 0 || !GetWindowRect(window, out rect))
                    return false;
                bool minimized = IsIconic(window);
                if (!minimized && (rect.Right <= rect.Left || rect.Bottom <= rect.Top)) return true;
                states.Add(new WindowState {
                    Minimized = minimized,
                    Key = String.Join("/", pid, window.ToInt64(), minimized, IsZoomed(window),
                                      rect.Left, rect.Top, rect.Right, rect.Bottom)
                });
                return true;
            }, IntPtr.Zero);
            if (!ok) throw new InvalidOperationException("Не удалось полностью проверить окна. " + stage);
            return states.ToArray();
        }
    }
}
