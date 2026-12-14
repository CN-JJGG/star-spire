using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Windows;
using System.Windows.Interop;
using Microsoft.Win32;
using Microsoft.Web.WebView2.Core;

namespace StarSpire.Host;

/// <summary>只开窗：WebView2 载 http://127.0.0.1:&lt;port&gt;/，后端由 Program 起停。</summary>
public partial class MainWindow : Window
{
    private readonly string url;

    public MainWindow(string backendUrl)
    {
        url = backendUrl;
        InitializeComponent();
        Loaded += OnLoaded;
        Activated += (_, _) => SendAudioFocus();
        Deactivated += (_, _) => SendAudioFocus();
    }

    private async void OnLoaded(object sender, RoutedEventArgs e)
    {
        try
        {
            var environment = await CoreWebView2Environment.CreateAsync(null, ProfileFolder());
            await Browser.EnsureCoreWebView2Async(environment);
            var core = Browser.CoreWebView2;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreDevToolsEnabled = true;
            core.Settings.IsZoomControlEnabled = false;
            // 页面外链交由系统浏览器打开；外壳自身不导航离开本地页面（AGENTS §15.3-4）。
            core.NewWindowRequested += (_, args) =>
            {
                args.Handled = true;
                OpenExternal(args.Uri);
            };
            core.NavigationStarting += (_, args) =>
            {
                if (!args.Uri.StartsWith("http://127.0.0.1:", StringComparison.Ordinal))
                {
                    args.Cancel = true;
                    OpenExternal(args.Uri);
                }
            };
            core.WebMessageReceived += (_, args) =>
            {
                // The page asks for the initial state after installing its message listener.
                if (!Uri.TryCreate(args.Source, UriKind.Absolute, out var source) ||
                    source.GetLeftPart(UriPartial.Authority) != new Uri(url).GetLeftPart(UriPartial.Authority)) return;
                if (args.WebMessageAsJson == "\"audio-focus-ready\"") SendAudioFocus();
                else if (args.WebMessageAsJson == "\"close-window\"") Dispatcher.BeginInvoke((Action)Close);
                else HandleSettingsMessage(args.WebMessageAsJson);
            };
            core.NavigationCompleted += (_, args) =>
            {
                LauncherServer.Log("webview", args.IsSuccess ? $"Loaded {core.Source}" : $"Navigation failed: {args.WebErrorStatus}");
                Splash.Visibility = Visibility.Collapsed;
            };
            Browser.Source = new Uri(url);
        }
        catch (Exception error)
        {
            LauncherServer.Log("webview", error.ToString());
            Splash.Text = "WebView2 运行时不可用：" + error.Message;
            Splash.TextWrapping = TextWrapping.Wrap;
        }
    }

    private static readonly HashSet<string> Resolutions = new()
    {
        "1024x768", "1280x720", "1280x800", "1366x768", "1600x900",
        "1920x1080", "2560x1440", "3840x2160"
    };

    private void HandleSettingsMessage(string json)
    {
        using var message = JsonDocument.Parse(json);
        var root = message.RootElement;
        if (root.ValueKind != JsonValueKind.Object ||
            !root.TryGetProperty("type", out var type) || type.ValueKind != JsonValueKind.String ||
            !root.TryGetProperty("id", out var id) || id.ValueKind != JsonValueKind.Number ||
            !id.TryGetInt32(out int requestId)) return;

        if (type.ValueEquals("install-folder-pick"))
        {
            var initial = root.TryGetProperty("initial", out var folder) && folder.ValueKind == JsonValueKind.String
                ? folder.GetString() : null;
            Browser.CoreWebView2.PostWebMessageAsJson(JsonSerializer.Serialize(new
            {
                type = "install-folder-opened", id = requestId
            }));
            // Open the modal dialog after the WebView2 callback has returned.
            Dispatcher.BeginInvoke((Action)(() => PickInstallFolder(requestId, initial)));
            return;
        }

        if (!type.ValueEquals("display-apply")) return;
        bool ok = false;
        try
        {
            var mode = root.GetProperty("mode").GetString();
            var resolution = root.GetProperty("resolution").GetString();
            if (mode is "windowed" or "borderless" or "fullscreen" &&
                resolution is not null && Resolutions.Contains(resolution))
            {
                SetDisplayGeometry(mode, resolution);
                ok = true;
            }
        }
        catch (Exception error)
        {
            LauncherServer.Log("webview", $"Display settings: {error.Message}");
        }
        Browser.CoreWebView2.PostWebMessageAsJson(JsonSerializer.Serialize(new
        {
            type = "display-applied", id = requestId, ok
        }));
    }

    private void PickInstallFolder(int requestId, string? initial)
    {
        string? path = null;
        bool ok = false;
        try
        {
            var dialog = new OpenFolderDialog { Title = "选择星际争霸 II 安装目录" };
            if (Directory.Exists(initial)) dialog.InitialDirectory = initial!;
            if (dialog.ShowDialog(this) == true) path = dialog.FolderName;
            ok = true;
        }
        catch (Exception error)
        {
            LauncherServer.Log("webview", $"Install folder dialog: {error.Message}");
        }
        Browser.CoreWebView2?.PostWebMessageAsJson(JsonSerializer.Serialize(new
        {
            type = "install-folder-picked", id = requestId, ok, path
        }));
    }

    private void SetDisplayGeometry(string mode, string resolution)
    {
        var handle = new WindowInteropHelper(this).Handle;
        var monitor = new MonitorInfo { Size = Marshal.SizeOf<MonitorInfo>() };
        if (!GetMonitorInfo(MonitorFromWindow(handle, 2), ref monitor))
            throw new InvalidOperationException("Could not determine monitor bounds.");

        WindowState = WindowState.Normal;
        WindowStyle = mode == "windowed" ? WindowStyle.SingleBorderWindow : WindowStyle.None;
        ResizeMode = mode == "windowed" ? ResizeMode.CanResize : ResizeMode.NoResize;

        bool fillsMonitor = mode != "windowed";
        var bounds = fillsMonitor ? monitor.Monitor : monitor.Work;
        var dimensions = resolution.Split('x');
        int requestedWidth = int.Parse(dimensions[0]);
        int requestedHeight = int.Parse(dimensions[1]);
        int availableWidth = bounds.Right - bounds.Left;
        int availableHeight = bounds.Bottom - bounds.Top;
        int width = mode == "windowed" ? Math.Min(requestedWidth, availableWidth) : availableWidth;
        int height = mode == "windowed" ? Math.Min(requestedHeight, availableHeight) : availableHeight;
        int left = bounds.Left + (availableWidth - width) / 2;
        int top = bounds.Top + (availableHeight - height) / 2;
        // Monitor bounds and SetWindowPos use the same coordinate space, including on a non-primary display.
        if (!SetWindowPos(handle, IntPtr.Zero, left, top, width, height, 0x0014))
            throw new InvalidOperationException("Could not resize launcher window.");
        MarkFullscreenWindow(handle, fillsMonitor);
        Browser.ZoomFactor = mode == "fullscreen"
            ? Math.Clamp(Math.Min((double)width / requestedWidth, (double)height / requestedHeight), 0.25, 5.0)
            : 1.0;
    }

    private static void MarkFullscreenWindow(IntPtr handle, bool fullscreen)
    {
        try
        {
            var taskbar = (ITaskbarList2)Activator.CreateInstance(
                Type.GetTypeFromCLSID(new Guid("56FDF344-FD6D-11D0-958A-006097C9A090"), true)!)!;
            try
            {
                taskbar.HrInit();
                taskbar.MarkFullscreenWindow(handle, fullscreen);
            }
            finally
            {
                Marshal.ReleaseComObject(taskbar);
            }
        }
        catch (COMException error)
        {
            LauncherServer.Log("webview", $"Taskbar notification: {error.Message}");
        }
    }

    [ComImport, Guid("602D4995-B13A-429B-A66E-1935E44F4317"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface ITaskbarList2
    {
        void HrInit();
        void AddTab(IntPtr handle);
        void DeleteTab(IntPtr handle);
        void ActivateTab(IntPtr handle);
        void SetActiveAlt(IntPtr handle);
        void MarkFullscreenWindow(IntPtr handle, [MarshalAs(UnmanagedType.Bool)] bool fullscreen);
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Rect { public int Left, Top, Right, Bottom; }

    [StructLayout(LayoutKind.Sequential)]
    private struct MonitorInfo { public int Size; public Rect Monitor, Work; public uint Flags; }

    [DllImport("user32.dll")]
    private static extern IntPtr MonitorFromWindow(IntPtr window, uint flags);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern bool GetMonitorInfo(IntPtr monitor, ref MonitorInfo info);

    [DllImport("user32.dll")]
    private static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint flags);

    private void SendAudioFocus()
    {
        Browser.CoreWebView2?.PostWebMessageAsJson(
            IsActive ? "{\"type\":\"audio-focus\",\"active\":true}" : "{\"type\":\"audio-focus\",\"active\":false}");
    }

    private static string ProfileFolder()
    {
        var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "StarSpire", "WebView2");
        Directory.CreateDirectory(folder);
        return folder;
    }

    private static void OpenExternal(string uri)
    {
        if (!uri.StartsWith("http", StringComparison.OrdinalIgnoreCase)) return;
        try
        {
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(uri) { UseShellExecute = true });
        }
        catch (Exception) { }
    }

    protected override void OnClosed(EventArgs e)
    {
        Browser.Dispose();
        base.OnClosed(e);
    }
}
