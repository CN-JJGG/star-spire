using System.IO;
using System.Windows;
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
            Browser.Source = new Uri(url);
            core.NavigationCompleted += (_, args) => Splash.Visibility = Visibility.Collapsed;
        }
        catch (Exception error)
        {
            Splash.Text = "WebView2 运行时不可用：" + error.Message;
            Splash.TextWrapping = TextWrapping.Wrap;
        }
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
