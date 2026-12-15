using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace TeamWallpaper
{
    public enum Position
    {
        DWPOS_CENTER = 0, DWPOS_TILE = 1, DWPOS_STRETCH = 2,
        DWPOS_FIT = 3, DWPOS_FILL = 4, DWPOS_SPAN = 5
    }

    [StructLayout(LayoutKind.Sequential)]
    internal struct MonitorRect { public int Left, Top, Right, Bottom; }

    // Порядок методов повторяет объявление IDesktopWallpaper в Windows SDK.
    [ComImport, Guid("B92B56A9-8B55-4E14-9A89-0199BBB6F93B")]
    [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IDesktopWallpaper
    {
        void SetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorId,
                          [MarshalAs(UnmanagedType.LPWStr)] string path);
        void GetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorId,
                          [MarshalAs(UnmanagedType.LPWStr)] out string path);
        void GetMonitorDevicePathAt(uint index, [MarshalAs(UnmanagedType.LPWStr)] out string id);
        void GetMonitorDevicePathCount(out uint count);
        [PreserveSig] int GetMonitorRECT([MarshalAs(UnmanagedType.LPWStr)] string id, out MonitorRect rect);
        void SetBackgroundColor(uint color);
        void GetBackgroundColor(out uint color);
        void SetPosition(Position position);
        void GetPosition(out Position position);
    }

    [ComImport, Guid("C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD")]
    internal class DesktopWallpaperClass { }

    public sealed class Display
    {
        public string Id;
        public int X, Y, Width, Height, Scale;
    }

    public sealed class Desktop
    {
        private readonly IDesktopWallpaper desktop = (IDesktopWallpaper)new DesktopWallpaperClass();

        private IEnumerable<Display> Connected()
        {
            uint count;
            desktop.GetMonitorDevicePathCount(out count);
            for (uint index = 0; index < count; index++)
            {
                string id;
                MonitorRect rect;
                desktop.GetMonitorDevicePathAt(index, out id);
                int status = desktop.GetMonitorRECT(id, out rect);
                Marshal.ThrowExceptionForHR(status);
                if (status != 0) continue; // S_FALSE обозначает отключённый монитор.
                yield return new Display {
                    Id = id, X = rect.Left, Y = rect.Top,
                    Width = rect.Right - rect.Left, Height = rect.Bottom - rect.Top
                };
            }
        }

        public string[] MonitorIds()
        {
            var ids = new List<string>();
            foreach (var display in Connected()) ids.Add(display.Id);
            return ids.ToArray();
        }

        [DllImport("user32.dll")]
        public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
        [DllImport("user32.dll")]
        private static extern IntPtr MonitorFromRect(ref MonitorRect rect, uint flags);
        [DllImport("shcore.dll")]
        private static extern int GetScaleFactorForMonitor(IntPtr monitor, out int scale);

        public Display[] Screens()
        {
            IntPtr previous = SetThreadDpiAwarenessContext(new IntPtr(-4));
            if (previous == IntPtr.Zero) throw new InvalidOperationException("Не определён масштаб координат.");
            try
            {
                var screens = new List<Display>();
                foreach (var display in Connected())
                {
                    var rect = new MonitorRect {
                        Left = display.X, Top = display.Y, Right = display.X + display.Width,
                        Bottom = display.Y + display.Height
                    };
                    IntPtr monitor = MonitorFromRect(ref rect, 0);
                    if (monitor == IntPtr.Zero || GetScaleFactorForMonitor(monitor, out display.Scale) != 0)
                        throw new InvalidOperationException("Не определён масштаб монитора.");
                    screens.Add(display);
                }
                return screens.ToArray();
            }
            finally { SetThreadDpiAwarenessContext(previous); }
        }

        public string GetPath(string id)
        {
            string path;
            desktop.GetWallpaper(id, out path);
            return path;
        }

        public Position GetPosition()
        {
            Position position;
            desktop.GetPosition(out position);
            return position;
        }

        public void SetPosition(Position position) { desktop.SetPosition(position); }
        public void SetPath(string id, string path) { desktop.SetWallpaper(id, path); }
        public void SetCommonPath(string path) { desktop.SetWallpaper(null, path); }
    }
}
